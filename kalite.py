"""AI Kalite Artırıcı: video analizi ve yerel AI büyütme (Real-ESRGAN + FFmpeg).

Akış: tek FFmpeg çözücü -> kareler küçük gruplarla diske -> Real-ESRGAN -> tek FFmpeg kodlayıcı.
Çözücü ve kodlayıcı video boyunca açık kalır; bu yüzden gruplar arasında kalite farkı,
kare kaybı ya da ses kayması olmaz ve video hiçbir zaman bütünüyle belleğe alınmaz.
"""
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from fractions import Fraction
from pathlib import Path
from urllib.parse import unquote, urlsplit

AZAMI_BOYUT = 4 * 1024 ** 3
AZAMI_SURE = 30 * 60
AZAMI_AI_PIKSEL = 2_100_000        # Full HD; üstünde AI hem çok yavaş hem bellek yorar
BOS_ALAN = 2 * 1024 ** 3
ONIZLEME_SURELERI = (0, 1, 3, 5)   # 0: tek kare
BICIMLER = 'mov,matroska,webm,avi,mpegts,flv'
HEDEFLER = {'720p': 720, '1080p': 1080, '1440p': 1440, '2160p': 2160}
OLCEKLER = {'orijinal': 1, '2x': 2, '3x': 3, '4x': 4}
CIKTI_KALITE = {'standart': 20, 'yuksek': 17, 'ultra': 14, 'azami': 12}
KOPYALANAN_SES = {'aac', 'mp3', 'ac3', 'eac3', 'alac'}

# hiz: saniyede işlenen giriş pikseli (Apple M2 ölçümü). Gerçek iş bittikçe güncellenir.
MODELLER = {
    'hizli': {'ad': 'Real-ESRGAN Hızlı', 'not': 'Animasyon videosu için eğitildi, gerçek görüntüde de temiz sonuç verir.',
              'dosya': 'realesr-animevideov3-x2', 'hiz': 1_100_000},
    'kaliteli': {'ad': 'Real-ESRGAN Kaliteli', 'not': 'Genel görüntü modeli. Dokuyu daha iyi kurar, çok yavaştır.',
                 'dosya': 'realesrgan-x4plus', 'hiz': 31_000},
    'yok': {'ad': 'AI kapalı', 'not': 'Yalnızca klasik büyütme ve filtreler. AI iyileştirme değildir.', 'dosya': None, 'hiz': 20_000_000},
}

FILTRELER = {
    'gurultu': 'Gürültü azaltma', 'sikistirma': 'Sıkıştırma izi azaltma', 'keskinlik': 'Akıllı keskinlik',
    'detay': 'Detay belirginliği', 'renk': 'Renk canlılığı', 'kontrast': 'Kontrast', 'parlaklik': 'Parlaklık',
    'golge': 'Gölge kurtarma', 'isik': 'Parlak alan kurtarma', 'bant': 'Renk bandı azaltma',
}


def _profil(ad, aciklama, model='hizli', cozunurluk='1080p', cikti='yuksek', ai=85, **filtre):
    return {'ad': ad, 'not': aciklama, 'ayar': {'model': model, 'cozunurluk': cozunurluk, 'cikti': cikti, 'ai': ai,
                                              'filtre': {k: filtre.get(k, 0) for k in FILTRELER}}}


PROFILLER = {
    'azami': _profil('En yüksek kalite', 'Kaliteye öncelik verir, çok uzun sürer.', model='kaliteli', cikti='azami', ai=90,
                     gurultu=15, sikistirma=25, keskinlik=15, bant=20),
    'dogal': _profil('Doğal', 'En az yapay müdahale.', ai=60, sikistirma=15, keskinlik=8),
    'sinematik': _profil('Sinematik', 'Film ve reklam görüntüleri.', ai=75, cikti='ultra', gurultu=10, sikistirma=15, detay=15,
                         kontrast=15, isik=15, bant=30),
    'animasyon': _profil('Anime ve animasyon', 'Temiz çizgi, düz renk.', ai=100, gurultu=15, sikistirma=30, renk=10, bant=35),
    'oyun': _profil('Minecraft ve oyun', 'Piksel dokusunu gürültü saymaz, kenarları korur.', ai=70, sikistirma=10, keskinlik=20, renk=8),
    'aivideo': _profil('AI ile üretilmiş video', 'Bulanıklığı ve ince titremeyi azaltır.', ai=85, gurultu=30, sikistirma=15, keskinlik=15, detay=10),
    'kurtarma': _profil('Düşük kalite kurtarma', '144p-480p, çok sıkıştırılmış videolar.', ai=85, gurultu=18, sikistirma=40, keskinlik=15, detay=10, bant=20),
    'sosyal': _profil('Sosyal medya', 'Shorts, Reels ve TikTok için 1080p.', ai=85, cikti='ultra', gurultu=10, sikistirma=25, keskinlik=20, renk=12, kontrast=8),
}

VIDEOLAR = {}
ISLER = {}
KILIT = threading.Lock()


class Hata(Exception):
    pass


# ---------- araçlar ----------
def arac_yolu(ad):
    return shutil.which(ad)


def esrgan_yolu():
    adaylar = [os.environ.get('KURGU_REALESRGAN'), shutil.which('realesrgan-ncnn-vulkan'),
               Path(__file__).resolve().parent / 'realesrgan' / 'realesrgan-ncnn-vulkan',
               Path.home() / '.local' / 'realesrgan' / 'realesrgan-ncnn-vulkan']
    for a in adaylar:
        for son in ('', '.exe'):
            p = Path(str(a) + son) if a else None
            if p and p.is_file() and os.access(p, os.X_OK):
                return p.resolve()
    return None


def modeller():
    esrgan = esrgan_yolu()
    sonuc = {}
    for k, m in MODELLER.items():
        var = m['dosya'] is None or bool(esrgan and (esrgan.parent / 'models' / (m['dosya'] + '.bin')).is_file())
        sonuc[k] = {'ad': m['ad'], 'not': m['not'], 'var': var, 'hiz': m['hiz']}
    return sonuc


def durum():
    aktif = next((i.id for i in ISLER.values() if i.suruyor), None)
    return {'eksik': [a for a in ('ffmpeg', 'ffprobe') if not arac_yolu(a)], 'modeller': modeller(), 'profiller': PROFILLER,
            'filtreler': FILTRELER, 'azamiBoyut': AZAMI_BOYUT, 'aktif': aktif}


def _calistir(komut, sure=120):
    try:
        return subprocess.run(komut, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              encoding='utf-8', errors='replace', timeout=sure)
    except subprocess.TimeoutExpired:
        raise Hata('Video çok uzun sürede okundu, işlem durduruldu.')


def _guvenli_giris(yol):
    # Yalnız yerel dosya ve gerçek video kapları: oynatma listesi gibi biçimler başka dosya/ağ adresi açamaz
    return ['-protocol_whitelist', 'file,pipe', '-format_whitelist', BICIMLER, '-i', str(yol)]


# ---------- video bilgisi ----------
def video_bilgisi(yol):
    r = _calistir([arac_yolu('ffprobe'), '-v', 'error', '-show_streams', '-show_format', '-of', 'json'] + _guvenli_giris(yol))
    try:
        d = json.loads(r.stdout or '{}')
    except ValueError:
        d = {}
    akislar = d.get('streams') or []
    v = next((s for s in akislar if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    if r.returncode or not v or not v.get('width') or not v.get('height'):
        raise Hata('Bu dosya desteklenen bir video değil.')
    fps = Fraction(0)
    for alan in ('avg_frame_rate', 'r_frame_rate'):
        try:
            fps = Fraction(v.get(alan, '0/1'))
        except (ValueError, ZeroDivisionError):
            continue
        if 1 <= fps <= 240:
            break
    if not 1 <= fps <= 240:
        raise Hata('Videonun kare hızı okunamadı.')
    fps = fps.limit_denominator(100000)
    bicim = d.get('format', {})
    sure = float(v.get('duration') or bicim.get('duration') or 0)
    if sure <= 0:
        raise Hata('Videonun süresi okunamadı.')
    if sure > AZAMI_SURE:
        raise Hata('En fazla %d dakikalık video işlenebilir.' % (AZAMI_SURE // 60))
    w, h = v['width'], v['height']
    try:
        sar = Fraction(v.get('sample_aspect_ratio', '1:1').replace(':', '/'))
        w = round(w * sar) if sar > 0 else w
    except (ValueError, ZeroDivisionError):
        pass
    aci = next((s['rotation'] for s in v.get('side_data_list', []) if 'rotation' in s), 0)
    if round(abs(float(aci))) % 180 == 90:
        w, h = h, w
    w, h = max(2, w // 2 * 2), max(2, h // 2 * 2)
    ses = next((s for s in akislar if s.get('codec_type') == 'audio'), None)
    return {
        'w': w, 'h': h, 'fps': round(float(fps), 3), 'fpsKesir': '%d/%d' % (fps.numerator, fps.denominator), 'sure': sure,
        'kare': max(1, round(sure * fps)), 'codec': v.get('codec_name', '?'), 'ses': ses.get('codec_name') if ses else None,
        'bitrate': int(v.get('bit_rate') or bicim.get('bit_rate') or 0), 'boyut': os.path.getsize(yol),
        'hdr': v.get('color_transfer') in ('smpte2084', 'arib-std-b67'), 'matris': v.get('color_space', ''),
        'gecmeli': v.get('field_order', 'progressive') not in ('progressive', 'unknown'),
    }


# ---------- analiz ----------
def _sinirla(x, a=0, b=100):
    return max(a, min(b, x))


def _olc(yol, bas):
    """Bir bölümden 8 kare örnekler; her ölçümün ortalamasını verir."""
    lap = '1 -2 1 -2 4 -2 1 -2 1'
    def calis(zincir):
        r = _calistir([arac_yolu('ffmpeg'), '-v', 'error', '-ss', '%.3f' % bas] + _guvenli_giris(yol) +
                      ['-an', '-frames:v', '8', '-vf', zincir + ',metadata=print:file=-', '-f', 'null', '-'])
        toplam = {}
        for ad, deger in re.findall(r'^lavfi\.([\w.]+)=(-?[\d.]+)$', r.stdout, re.M):
            toplam.setdefault(ad.split('.')[-1], []).append(float(deger))
        return toplam
    m = calis('format=yuv420p,blurdetect,blockdetect,signalstats,siti')
    g = calis("format=gray,convolution='%s:%s:%s:%s':0rdiv=4,scale=16:16:flags=area,signalstats" % ((lap,) * 4))
    ort = lambda d, k: sum(d[k]) / len(d[k]) if d.get(k) else 0
    if not m.get('YAVG'):
        return None
    ti = m.get('ti', [0])[1:] or [0]
    return {'blur': ort(m, 'blur'), 'block': ort(m, 'block'), 'ylow': ort(m, 'YLOW'), 'yhigh': ort(m, 'YHIGH'), 'yavg': ort(m, 'YAVG'),
            'sat': ort(m, 'SATAVG'), 'si': ort(m, 'si'), 'ti': sum(ti) / len(ti), 'gurultu': ort(g, 'YLOW')}


def analiz_et(yol, bilgi):
    s = bilgi['sure']
    olcumler = [o for o in (_olc(yol, max(0, s * k - 0.2)) for k in (0.08, 0.5, 0.9)) if o]
    if not olcumler:
        raise Hata('Video kareleri okunamadı.')
    o = {k: sum(x[k] for x in olcumler) / len(olcumler) for k in olcumler[0]}
    bpp = bilgi['bitrate'] / (bilgi['w'] * bilgi['h'] * bilgi['fps']) if bilgi['bitrate'] else 0.1
    bulanik = _sinirla((o['blur'] - 3) * 14)
    puan = {
        'bulaniklik': bulanik,
        'keskinlik': 100 - bulanik,
        'gurultu': _sinirla(o['gurultu'] * 1.6),
        'sikistirma': _sinirla(20 * math.log2(max(1, o['block'])) + max(0, 0.08 - bpp) * 300),
        'kontrast': _sinirla((o['yhigh'] - o['ylow']) / 1.8),
        'parlaklik': _sinirla((o['yavg'] - 16) / 2.19),
        'doygunluk': _sinirla(o['sat'] * 1.6),
        'hareket': _sinirla(o['ti'] * 3),
    }
    puan = {k: round(v) for k, v in puan.items()}
    return {'puan': puan, 'ornek': len(olcumler), 'oneri': oner(bilgi, puan)}


def oner(bilgi, p):
    """Ölçümlerden AUTO ayarı. Değerler bilerek ılımlı: hiçbir filtre sonuna kadar açılmaz."""
    kisa = min(bilgi['w'], bilgi['h'])
    f = dict.fromkeys(FILTRELER, 0)
    f['gurultu'] = round(_sinirla((p['gurultu'] - 12) * 0.7, 0, 50))
    f['sikistirma'] = round(_sinirla(p['sikistirma'] * 0.7, 0, 60))
    f['keskinlik'] = round(_sinirla(p['bulaniklik'] * 0.25, 0, 25)) if p['gurultu'] < 50 else 0
    if p['kontrast'] < 45:
        f['kontrast'] = round((45 - p['kontrast']) * 0.6)
    if p['parlaklik'] < 25:
        f['golge'] = round((25 - p['parlaklik']) * 1.2)
    if p['parlaklik'] > 70:
        f['isik'] = round((p['parlaklik'] - 70) * 1.2)
    if p['doygunluk'] < 12:
        f['renk'] = round(12 - p['doygunluk'])
    f['bant'] = 20 if p['sikistirma'] > 40 else 0
    model = 'hizli'
    if bilgi['w'] * bilgi['h'] > AZAMI_AI_PIKSEL:
        model = 'yok'
    elif bilgi['w'] * bilgi['h'] * bilgi['kare'] / MODELLER['kaliteli']['hiz'] < 600:
        model = 'kaliteli'
    return {'model': model, 'cozunurluk': '1080p' if kisa < 1080 else 'orijinal', 'cikti': 'yuksek',
            'ai': 95 if kisa <= 360 else 85, 'filtre': f}


# ---------- ayarlar ----------
def _tam(x, a, b, ad):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) or not a <= x <= b:
        raise Hata('Geçersiz ayar: ' + ad)
    return int(x)


def ayar_dogrula(a):
    if not isinstance(a, dict) or not isinstance(a.get('filtre'), dict):
        raise Hata('Geçersiz ayar.')
    if a.get('model') not in MODELLER:
        raise Hata('Geçersiz ayar: model')
    coz = a.get('cozunurluk')
    if coz not in HEDEFLER and coz not in OLCEKLER and coz != 'ozel':
        raise Hata('Geçersiz ayar: çözünürlük')
    if a.get('cikti') not in CIKTI_KALITE and a.get('cikti') != 'ozel':
        raise Hata('Geçersiz ayar: çıktı kalitesi')
    if set(a['filtre']) - set(FILTRELER):
        raise Hata('Bilinmeyen filtre.')
    return {'model': a['model'], 'cozunurluk': coz, 'ozel': _tam(a.get('ozel', 1080), 144, 2160, 'özel çözünürlük') if coz == 'ozel' else 0,
            'crf': CIKTI_KALITE.get(a['cikti']) or _tam(a.get('crf'), 8, 30, 'CRF'), 'ai': _tam(a.get('ai', 100), 10, 100, 'AI gücü'),
            'filtre': {k: _tam(a['filtre'].get(k, 0), 0, 100, k) for k in FILTRELER}}


def cikti_boyutu(w, h, ayar):
    """En-boy oranını korur: hedef, videonun yönüne göre 16:9 ya da 9:16 kutuya sığdırılır."""
    if ayar['cozunurluk'] in OLCEKLER:
        k = OLCEKLER[ayar['cozunurluk']]
    else:
        kisa = ayar['ozel'] or HEDEFLER[ayar['cozunurluk']]
        k = min(kisa / min(w, h), kisa * 16 / 9 / max(w, h))
    k = min(k, max(1, 3840 / max(w, h)), max(1, 2160 / min(w, h)))   # en fazla 4K, orijinal daha büyükse orijinal
    cift = lambda x: max(2, int(round(x * k / 2)) * 2)
    return cift(w), cift(h)


# ---------- filtre zincirleri ----------
def kaynak_zinciri(b, filtre=None):
    """Kaynağı sabit kare hızlı, doğru yönlü RGB kareye çevirir; AI öncesi temizliği uygular."""
    z = ['bwdif'] if b['gecmeli'] else []
    z.append('fps=fps=%s:start_time=0' % b['fpsKesir'])
    matris = {'bt709': 'bt709', 'smpte170m': 'smpte170m', 'bt470bg': 'bt470bg', 'bt2020nc': 'bt2020'}.get(b['matris'])
    if b['hdr']:
        z.append('zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv')
        matris = 'bt709'
    matris = matris or ('bt709' if min(b['w'], b['h']) >= 720 else 'smpte170m')
    f = filtre or {}
    if f.get('sikistirma') or f.get('gurultu'):
        z.append('format=yuv420p')
    if f.get('sikistirma'):
        s = f['sikistirma'] / 100
        z.append('deblock=filter=%s:block=8:alpha=%.3f:beta=%.3f:gamma=%.3f:delta=%.3f' % (
            'strong' if s > 0.5 else 'weak', 0.04 + 0.1 * s, 0.02 + 0.06 * s, 0.02 + 0.06 * s, 0.02 + 0.06 * s))
    if f.get('gurultu'):
        g = f['gurultu'] / 100
        z.append('hqdn3d=%.2f:%.2f:%.2f:%.2f' % (6 * g, 5 * g, 7 * g, 6 * g))
    z.append('scale=%d:%d:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=%s,setsar=1,format=rgb24' % (b['w'], b['h'], matris))
    return ','.join(z)


def son_zincir(filtre):
    """AI sonrası renk, ışık ve netlik; çıktı her zaman bt709 yuv420p."""
    f = {k: v / 100 for k, v in filtre.items()}
    z = ['scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p']
    if f['golge'] or f['isik']:
        z.append("curves=master='0/0 0.25/%.3f 0.75/%.3f 1/1'" % (0.25 + 0.1 * f['golge'], 0.75 - 0.1 * f['isik']))
        z.append('scale=out_color_matrix=bt709:out_range=tv,format=yuv420p')
    if f['parlaklik'] or f['kontrast']:
        z.append('eq=gamma=%.3f:contrast=%.3f' % (1 + 0.35 * f['parlaklik'], 1 + 0.25 * f['kontrast']))
    if f['renk']:
        z.append('vibrance=intensity=%.3f' % (0.6 * f['renk']))
        z.append('scale=out_color_matrix=bt709:out_range=tv,format=yuv420p')
    if f['detay']:
        z.append('unsharp=9:9:%.3f:9:9:0' % (0.7 * f['detay']))
    if f['keskinlik']:
        z.append('cas=strength=%.3f:planes=1' % (0.8 * f['keskinlik']))
    if f['bant']:
        z.append('gradfun=strength=%.2f:radius=16' % (0.6 + 2.4 * f['bant']))
    z.append('setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709')
    return ','.join(z)


# ---------- iş ----------
class Is:
    def __init__(self, video, ayar, bas=0.0, sure=None):
        self.id = secrets.token_urlsafe(16)
        self.video, self.ayar, self.bas, self.sure = video, ayar, bas, sure
        self.onizleme = sure is not None
        b = video['bilgi']
        self.w, self.h = cikti_boyutu(b['w'], b['h'], ayar)
        oran = self.w / b['w']
        self.olcek = 0 if ayar['model'] == 'yok' else 4 if ayar['model'] == 'kaliteli' else int(_sinirla(math.ceil(oran - 0.01), 2, 4))
        self.klasik = oran > 4.01 and self.olcek > 0   # modelin yetmediği kısım klasik büyütmeyle tamamlanır
        fps = Fraction(b['fpsKesir'])
        self.toplam = b['kare'] if not self.onizleme else 1 if sure == 0 else max(1, min(round(sure * fps), round((b['sure'] - bas) * fps)))
        self.durum, self.hata, self.kare = 'suruyor', '', 0
        self.basladi, self.bitti = time.time(), None
        self.karo = 0
        self.klasor = Path(tempfile.mkdtemp(prefix='kurgu-kalite-'))
        self.cikti, self.once = self.klasor / 'sonuc.mp4', self.klasor / 'once.mp4'
        self.surecler = []
        self.kilit = threading.Lock()
        self.parcacik = threading.Thread(target=self.calis, daemon=True)

    @property
    def suruyor(self):
        return self.durum == 'suruyor'

    def ozet(self):
        gecen = (self.bitti or time.time()) - self.basladi
        hiz = self.kare / gecen if gecen > 0 else 0
        kalan = max(0, self.toplam - self.kare) / hiz if hiz and self.suruyor else None
        return {'id': self.id, 'durum': self.durum, 'hata': self.hata, 'kare': self.kare, 'toplam': max(self.toplam, self.kare), 'gecen': round(gecen, 1),
                'hiz': round(hiz, 3), 'kalan': None if kalan is None else round(kalan), 'onizleme': self.onizleme,
                'w': self.w, 'h': self.h, 'ai': bool(self.olcek), 'olcek': self.olcek, 'klasik': self.klasik, 'video': self.video['id'],
                'ad': self.dosya_adi(), 'boyut': self.cikti.stat().st_size if self.durum == 'bitti' else 0}

    def dosya_adi(self):
        return '%s_%dp%s.mp4' % (Path(self.video['ad']).stem[:80] or 'video', min(self.w, self.h), '_AI' if self.olcek else '')

    # -- süreç yönetimi
    def ac(self, komut, gunluk, **k):
        with self.kilit:
            if not self.suruyor:
                raise Hata('iptal')
            with open(self.klasor / gunluk, 'wb') as g:
                p = subprocess.Popen(komut, stderr=g, start_new_session=os.name != 'nt', **k)
            self.surecler.append(p)
            return p

    def oldur(self):
        for p in self.surecler:
            if p.poll() is None:
                p.kill()

    def iptal(self):
        with self.kilit:
            if self.suruyor:
                self.durum, self.bitti = 'iptal', time.time()
            self.oldur()

    def gunluk(self, ad):
        try:
            return (self.klasor / ad).read_text(encoding='utf-8', errors='replace')[-3000:]
        except OSError:
            return ''

    # -- işlem
    def aralik(self):
        if not self.onizleme:
            return []
        return ['-ss', '%.3f' % self.bas, '-t', '%.3f' % (self.sure or 0.5)]

    def cozucu(self):
        b = self.video['bilgi']
        return self.ac([arac_yolu('ffmpeg'), '-v', 'error', '-nostdin'] + self.aralik() + _guvenli_giris(self.video['yol']) +
                       ['-map', '0:v:0', '-an', '-sn', '-vf', kaynak_zinciri(b, self.ayar['filtre'])] +
                       (['-frames:v', '1'] if self.sure == 0 else []) + ['-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'],
                       'cozucu.log', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)

    def kodlayici(self):
        b, a = self.video['bilgi'], self.ayar
        fps = '1' if self.sure == 0 else b['fpsKesir']
        karistir = self.olcek and a['ai'] < 100
        k = [arac_yolu('ffmpeg'), '-v', 'error', '-y']
        if self.olcek:
            k += ['-f', 'image2pipe', '-c:v', 'png', '-framerate', fps, '-i', 'pipe:0']
        else:
            k += ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (b['w'], b['h']), '-framerate', fps, '-i', 'pipe:0']
        k += self.aralik() + _guvenli_giris(self.video['yol'])
        boy = 'scale=%d:%d:flags=lanczos+accurate_rnd,format=gbrp' % (self.w, self.h)
        g = '[0:v]%s' % boy
        if karistir:
            g += '[ai];[1:v:0]%s,%s[or];[ai][or]mix=inputs=2:weights=%d %d:duration=first' % (kaynak_zinciri(b, a['filtre']), boy, a['ai'], 100 - a['ai'])
        k += ['-filter_complex', g + ',' + son_zincir(a['filtre']) + '[v]', '-map', '[v]']
        if b['ses'] and self.sure != 0:
            k += ['-map', '1:a:0']
            k += ['-c:a', 'copy'] if b['ses'] in KOPYALANAN_SES and not self.onizleme else ['-c:a', 'aac', '-b:a', '256k']
        k += ['-map_metadata', '-1', '-c:v', 'libx264', '-preset', 'medium', '-crf', str(a['crf']), '-profile:v', 'high', '-pix_fmt', 'yuv420p',
              '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
              '-movflags', '+faststart', str(self.cikti)]
        return self.ac(k, 'kodlayici.log', stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)

    def once_yap(self):
        """Önizlemede karşılaştırılacak orijinal: aynı kareler, filtresiz."""
        b = self.video['bilgi']
        p = self.ac([arac_yolu('ffmpeg'), '-v', 'error', '-y', '-nostdin'] + self.aralik() + _guvenli_giris(self.video['yol']) +
                    ['-map', '0:v:0', '-an', '-vf', kaynak_zinciri(b) + ',scale=out_color_matrix=bt709:out_range=tv,format=yuv420p'] +
                    (['-frames:v', '1', '-r', '1'] if self.sure == 0 else []) +
                    ['-c:v', 'libx264', '-preset', 'fast', '-crf', '8', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                     '-movflags', '+faststart', str(self.once)], 'once.log', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        if p.wait():
            raise Hata('Önizleme için orijinal hazırlanamadı.')

    def ai_grubu(self, giris, cikis, adet):
        """Bir kare grubunu Real-ESRGAN'dan geçirir. Bellek yetmezse görüntüyü daha küçük karolarla yeniden dener."""
        esrgan = esrgan_yolu()
        ad = 'realesrgan-x4plus' if self.ayar['model'] == 'kaliteli' else 'realesr-animevideov3'
        onceki = self.kare
        for karo in [k for k in (0, 128, 64) if self.karo == 0 or (k and k <= self.karo)]:
            self.karo = karo
            p = self.ac([str(esrgan), '-i', str(giris), '-o', str(cikis), '-n', ad, '-s', str(self.olcek), '-m', str(esrgan.parent / 'models'),
                         '-t', str(karo), '-f', 'png'], 'ai.log', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
            while p.poll() is None:
                time.sleep(0.15)
                self.kare = onceki + max(0, sum(1 for _ in cikis.iterdir()) - 1)   # sonuncusu yazılıyor olabilir
            if not self.suruyor:
                raise Hata('iptal')
            gunluk = self.gunluk('ai.log')
            bellek = re.search(r'vkAllocateMemory failed|vkQueueSubmit failed|out of memory|bad_alloc|DEVICE_LOST', gunluk, re.I)
            tamam = p.returncode == 0 and all((cikis / ('%06d.png' % i)).is_file() for i in range(adet))
            if tamam and not bellek:
                self.kare = onceki + adet
                return
            self.kare = onceki
            for d in cikis.iterdir():
                d.unlink()
            if not bellek and p.returncode not in (-9, -6, -11):
                raise Hata('AI modeli çalışmadı: ' + (gunluk.strip().splitlines() or ['bilinmeyen hata'])[-1][:200])
        raise Hata('Bellek yetmedi. Diğer programları kapat ya da daha düşük çözünürlük seç.')

    def isle(self):
        b = self.video['bilgi']
        if self.onizleme:
            self.once_yap()
        boy = b['w'] * b['h'] * 3
        grup = 1
        if self.olcek:
            grup = 4 if self.ayar['model'] == 'kaliteli' else int(_sinirla(500e6 // (boy * self.olcek ** 2 * 0.6), 4, 48))
        coz, kod = self.cozucu(), self.kodlayici()
        giris, cikis = self.klasor / 'g', self.klasor / 'c'
        giris.mkdir()
        cikis.mkdir()
        bas = b'P6\n%d %d\n255\n' % (b['w'], b['h'])
        try:
            son = False
            while not son:
                if shutil.disk_usage(self.klasor).free < BOS_ALAN:
                    raise Hata('Diskte yer kalmadı. En az 2 GB boş alan gerekir.')
                adet = 0
                while adet < grup:
                    kare = coz.stdout.read(boy)
                    if len(kare) < boy:
                        son = True
                        break
                    if self.olcek:
                        (giris / ('%06d.ppm' % adet)).write_bytes(bas + kare)
                    else:
                        kod.stdin.write(kare)
                        self.kare += 1
                    adet += 1
                if not self.suruyor:
                    raise Hata('iptal')
                if self.olcek and adet:
                    self.ai_grubu(giris, cikis, adet)
                    for i in range(adet):
                        with open(cikis / ('%06d.png' % i), 'rb') as f:
                            shutil.copyfileobj(f, kod.stdin, 1 << 20)
                        (cikis / ('%06d.png' % i)).unlink()
                        (giris / ('%06d.ppm' % i)).unlink()
            kod.stdin.close()
        except (BrokenPipeError, OSError) as e:
            if self.suruyor:
                kod.wait(10)
                raise Hata('Video kodlanamadı: ' + (self.gunluk('kodlayici.log').strip().splitlines() or [str(e)])[-1][:200])
            raise Hata('iptal')
        if coz.wait() or not self.kare:
            raise Hata('Video okunurken bozuk bölüme gelindi: ' + (self.gunluk('cozucu.log').strip().splitlines() or ['kare yok'])[-1][:200])
        if kod.wait():
            raise Hata('Video kodlanamadı: ' + (self.gunluk('kodlayici.log').strip().splitlines() or ['bilinmeyen hata'])[-1][:200])

    def calis(self):
        uyanik = None
        try:
            if sys.platform == 'darwin' and shutil.which('caffeinate'):   # uzun işte Mac uyumasın
                uyanik = subprocess.Popen(['caffeinate', '-i', '-w', str(os.getpid())], start_new_session=True)
            self.isle()
            with self.kilit:
                if self.suruyor:
                    self.toplam, self.bitti, self.durum = self.kare, time.time(), 'bitti'
            if self.durum == 'bitti' and self.kare >= 8:
                b = self.video['bilgi']
                MODELLER[self.ayar['model']]['hiz'] = b['w'] * b['h'] * self.kare / (self.bitti - self.basladi)
        except Exception as e:  # iş parçacığında kaybolmasın, kullanıcıya görünsün
            with self.kilit:
                if self.suruyor:
                    self.hata = str(e) if isinstance(e, Hata) else 'Beklenmeyen hata: %s' % e
                    self.durum, self.bitti = 'hata', time.time()
        finally:
            with self.kilit:
                self.oldur()
            for p in self.surecler:
                p.wait()
                for boru in (p.stdin, p.stdout):
                    try:
                        if boru:
                            boru.close()
                    except OSError:
                        pass
            if uyanik:
                uyanik.kill()
                uyanik.wait()
            if self.durum == 'bitti':
                for ad in ('g', 'c'):
                    shutil.rmtree(self.klasor / ad, ignore_errors=True)
            else:
                shutil.rmtree(self.klasor, ignore_errors=True)

    def sil(self):
        self.iptal()
        if self.parcacik.is_alive():
            self.parcacik.join(5)
        shutil.rmtree(self.klasor, ignore_errors=True)


def video_ekle(yol, ad):
    bilgi = video_bilgisi(yol)
    v = {'id': secrets.token_urlsafe(16), 'yol': Path(yol), 'ad': ad, 'bilgi': bilgi, 'analiz': analiz_et(yol, bilgi)}
    return v


def video_sil(v):
    VIDEOLAR.pop(v['id'], None)
    shutil.rmtree(v['yol'].parent, ignore_errors=True)


def is_baslat(veri):
    if not isinstance(veri, dict):
        raise Hata('Geçersiz istek.')
    video = VIDEOLAR.get(veri.get('video')) if isinstance(veri.get('video'), str) else None
    if not video:
        raise Hata('Video bulunamadı, yeniden yükle.')
    ayar = ayar_dogrula(veri.get('ayar'))
    b = video['bilgi']
    if not modeller()[ayar['model']]['var']:
        raise Hata('Seçilen AI modeli kurulu değil.')
    if ayar['model'] != 'yok' and b['w'] * b['h'] > AZAMI_AI_PIKSEL:
        raise Hata('AI modelleri en fazla Full HD video işler. Bu video zaten daha büyük; "AI kapalı" seçebilirsin.')
    bas, sure = 0.0, None
    if veri.get('onizleme') is not None:
        o = veri['onizleme']
        if not isinstance(o, dict) or o.get('sure') not in ONIZLEME_SURELERI:
            raise Hata('Geçersiz önizleme süresi.')
        sure = o['sure']
        _tam(o.get('bas', 0), 0, AZAMI_SURE, 'önizleme başlangıcı')
        bas = max(0.0, min(float(o.get('bas', 0)), b['sure'] - max(sure, 0.5)))
    with KILIT:
        if any(i.suruyor for i in ISLER.values()):
            raise Hata('Süren bir işlem var. Bitmesini bekle ya da iptal et.')
        # Bitmiş tam video yalnızca yeni bir tam işlem başlarken silinir
        eski = [i for i in ISLER.values() if i.onizleme or sure is None or i.durum != 'bitti']
        for i in eski:
            del ISLER[i.id]
        yeni = Is(video, ayar, bas, sure)
        ISLER[yeni.id] = yeni
    for i in eski:
        i.sil()
    yeni.parcacik.start()
    return yeni


def temizle():
    for i in list(ISLER.values()):
        i.sil()
    ISLER.clear()
    for v in list(VIDEOLAR.values()):
        video_sil(v)


# ---------- HTTP (sunucu.py çağırır; Host/Origin denetimi orada yapılmıştır) ----------
def yukle(h):
    try:
        boy = int(h.headers.get('Content-Length', ''))
    except ValueError:
        return h.json({'hata': 'Geçersiz istek.'}, 411)
    h.close_connection = True
    if not 0 < boy <= AZAMI_BOYUT:
        return h.json({'hata': 'Video en fazla 4 GB olabilir.'}, 413)
    if not arac_yolu('ffmpeg') or not arac_yolu('ffprobe'):
        return h.json({'hata': 'Eksik program: FFmpeg'}, 503)
    if any(i.suruyor for i in ISLER.values()):
        return h.json({'hata': 'Süren bir işlem var. Bitmesini bekle ya da iptal et.'}, 409)
    klasor = Path(tempfile.mkdtemp(prefix='kurgu-kalite-'))
    try:
        if shutil.disk_usage(klasor).free < boy + BOS_ALAN:
            raise Hata('Diskte yeterli yer yok.')
        with open(klasor / 'kaynak', 'wb') as f:
            while boy:
                p = h.rfile.read(min(boy, 1 << 20))
                if not p:
                    raise Hata('Yükleme yarıda kaldı.')
                f.write(p)
                boy -= len(p)
        ad = re.sub(r'[\x00-\x1f/\\:*?"<>|]', '_', unquote(h.headers.get('X-Ad', 'video')))[:150]
        v = video_ekle(klasor / 'kaynak', ad)
    except Hata as e:
        shutil.rmtree(klasor, ignore_errors=True)
        return h.json({'hata': str(e)}, 400)
    except BaseException:
        shutil.rmtree(klasor, ignore_errors=True)
        raise
    with KILIT:
        eskiler = [o for o in VIDEOLAR.values() if not any(i.suruyor and i.video is o for i in ISLER.values())]
        VIDEOLAR[v['id']] = v
    for o in eskiler:
        video_sil(o)
    h.json({'id': v['id'], 'ad': v['ad'], 'bilgi': v['bilgi'], 'analiz': v['analiz']})


def istek_get(h):
    yol = urlsplit(h.path).path
    if yol == '/api/kalite/durum':
        return h.json(durum())
    m = re.fullmatch(r'/api/kalite/is/([\w-]+)(/dosya|/once)?', yol)
    i = ISLER.get(m.group(1)) if m else None
    if not i:
        return h.json({'hata': 'İşlem bulunamadı.'}, 404)
    if not m.group(2):
        return h.json(i.ozet())
    if i.durum != 'bitti':
        return h.json({'hata': 'Video hazır değil.'}, 409)
    h.dosya_gonder(i.cikti if m.group(2) == '/dosya' else i.once, 'video/mp4', i.dosya_adi())


def istek_post(h):
    yol = urlsplit(h.path).path
    if yol == '/api/kalite/yukle':
        if h.headers.get_content_type() != 'application/octet-stream':
            return h.json({'hata': 'Geçersiz istek.'}, 415)
        return yukle(h)
    veri = h.json_oku()
    if veri is None:
        return
    m = re.fullmatch(r'/api/kalite/is/([\w-]+)/iptal', yol)
    if m:
        i = ISLER.get(m.group(1))
        if not i:
            return h.json({'hata': 'İşlem bulunamadı.'}, 404)
        i.iptal()
        return h.json(i.ozet())
    if yol != '/api/kalite/baslat':
        return h.json({'hata': 'Bulunamadı.'}, 404)
    try:
        h.json(is_baslat(veri).ozet())
    except Hata as e:
        h.json({'hata': str(e)}, 400)
