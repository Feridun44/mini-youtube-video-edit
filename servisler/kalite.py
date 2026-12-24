"""AI Kalite Artırıcı: video analizi ve yerel AI büyütme (Real-ESRGAN + FFmpeg).

Akış: tek FFmpeg çözücü -> kareler küçük gruplarla diske -> Real-ESRGAN -> tek FFmpeg kodlayıcı.
Çözücü ve kodlayıcı video boyunca açık kalır; bu yüzden gruplar arasında kalite farkı,
kare kaybı ya da ses kayması olmaz ve video hiçbir zaman bütünüyle belleğe alınmaz.
"""
import math
import os
import re
import shutil
import subprocess
import sys
import time
from fractions import Fraction
from pathlib import Path

from . import disaaktar
from .medya import _guvenli_giris, _sinirla
from .surec import Hata, Is, arac, arac_yolu, disk_kontrol, govde

AZAMI_AI_PIKSEL = 2_100_000        # Full HD; üstünde AI hem çok yavaş hem bellek yorar
ONIZLEME_SURELERI = (0, 1, 3, 5, 10)   # 0: tek kare
HEDEFLER = {'720p': 720, '1080p': 1080, '1440p': 1440, '2160p': 2160}
OLCEKLER = {'orijinal': 1, '2x': 2, '3x': 3, '4x': 4}

# hiz: saniyede işlenen giriş pikseli (Apple M2 ölçümü). Gerçek iş bittikçe güncellenir.
MODELLER = {
    'hizli': {'ad': 'Real-ESRGAN Hızlı', 'not': 'Animasyon videosu için eğitildi, gerçek görüntüde de temiz sonuç verir.',
              'dosya': 'realesr-animevideov3-x2', 'hiz': 1_100_000},
    'kaliteli': {'ad': 'Real-ESRGAN Kaliteli', 'not': 'Genel görüntü modeli. Dokuyu daha iyi kurar, çok yavaştır.',
                 'dosya': 'realesrgan-x4plus', 'hiz': 31_000},
    'yok': {'ad': 'AI kapalı', 'not': 'Yalnızca klasik büyütme ve filtreler. AI iyileştirme değildir.', 'dosya': None, 'hiz': 20_000_000},
}

FILTRELER = {
    'gurultu': ('Gürültü azaltma', 'Kumlanmayı kareler arasında karşılaştırarak azaltır. Fazlası dokuyu siler.'),
    'sikistirma': ('Sıkıştırma izi azaltma', 'Düşük bitrate videodaki kare kare blokları yumuşatır.'),
    'titreme': ('Parlaklık titremesi azaltma', 'Kareden kareye değişen ışık seviyesini dengeler.'),
    'keskinlik': ('Akıllı keskinlik', 'Kontrasta göre keskinleştirir, beyaz kenar oluşumunu sınırlar.'),
    'detay': ('Detay belirginliği', 'Orta boy dokunun kontrastını artırır.'),
    'renk': ('Renk canlılığı', 'Soluk renkleri artırır, zaten canlı olanlara az dokunur.'),
    'kontrast': ('Kontrast', 'Açık ve koyu alanların farkını artırır.'),
    'parlaklik': ('Parlaklık', 'Orta tonları açar.'),
    'golge': ('Gölge kurtarma', 'Koyu alanları açar.'),
    'isik': ('Parlak alan kurtarma', 'Çok açık alanları kısar.'),
    'bant': ('Renk bandı azaltma', 'Gökyüzü gibi geçişlerdeki basamakları yumuşatır.'),
}

PERFORMANS = {
    'eco': ('Tasarruf', 'Düşük öncelik ve küçük parçalar. Bilgisayar rahat kalır, işlem uzar.'),
    'dengeli': ('Dengeli', 'Hız ve kalite dengesi.'),
    'azami': ('En yüksek kalite', 'Daha yavaş ve verimli kodlama kullanır.'),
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
    'oyunhareket': _profil('Hızlı oyun', 'Çok hareketli oyun kaydı; hareket izi oluşmasın diye temizlik düşüktür.', ai=75, cikti='ultra', gurultu=5, sikistirma=30, keskinlik=15),
    'eski': _profil('Eski video onarımı', 'Kumlu, soluk ve ışığı titreyen kayıtlar.', ai=75, gurultu=35, sikistirma=25, titreme=40, renk=15, kontrast=12, bant=15),
    'aivideo': _profil('AI ile üretilmiş video', 'Bulanıklığı ve ince titremeyi azaltır.', ai=85, gurultu=30, titreme=15, sikistirma=15, keskinlik=15, detay=10),
    'kurtarma': _profil('Düşük kalite kurtarma', '144p-480p, çok sıkıştırılmış videolar.', ai=85, gurultu=18, sikistirma=40, keskinlik=15, detay=10, bant=20),
    'sosyal': _profil('Sosyal medya', 'Shorts, Reels ve TikTok için 1080p.', ai=85, cikti='ultra', gurultu=10, sikistirma=25, keskinlik=20, renk=12, kontrast=8),
}

# ---------- modeller ----------
def esrgan_yolu():
    adaylar = [os.environ.get('KURGU_REALESRGAN'), shutil.which('realesrgan-ncnn-vulkan'),
               Path(__file__).resolve().parent.parent / 'realesrgan' / 'realesrgan-ncnn-vulkan',
               Path.home() / '.local' / 'realesrgan' / 'realesrgan-ncnn-vulkan']
    for a in adaylar:
        for son in ('', '.exe'):
            p = Path(str(a) + son) if a else None
            if p and p.is_file() and os.access(p, os.X_OK):
                return p.resolve()
    return None


def netlestir_yolu():
    """Sarsıntı bulanıklığı giderme programı (NAFNet, yalnız Mac). Kurulum: bulaniklik-kur.command"""
    y = Path(os.environ.get('KURGU_NAFNET') or Path.home() / '.local' / 'nafnet') / 'netlestir'
    return y if sys.platform == 'darwin' and y.is_file() and (y.parent / 'NAFNet_REDS.mlmodelc').exists() else None


def sarsinti_bilgi():
    # karoSn: 384×384 karo başına süre (Apple M2 ölçümü)
    return {'mac': sys.platform == 'darwin', 'var': bool(netlestir_yolu()), 'karoSn': 0.1}


def modeller():
    esrgan = esrgan_yolu()
    sonuc = {}
    for k, m in MODELLER.items():
        var = m['dosya'] is None or bool(esrgan and (esrgan.parent / 'models' / (m['dosya'] + '.bin')).is_file())
        sonuc[k] = {'ad': m['ad'], 'not': m['not'], 'var': var, 'hiz': m['hiz']}
    return sonuc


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
    if a.get('performans', 'dengeli') not in PERFORMANS:
        raise Hata('Geçersiz ayar: performans')
    if set(a['filtre']) - set(FILTRELER):
        raise Hata('Bilinmeyen filtre.')
    if not isinstance(a.get('sarsinti', False), bool):
        raise Hata('Geçersiz ayar: sarsıntı')
    return {'model': a['model'], 'sarsinti': a.get('sarsinti', False), 'cozunurluk': coz, 'ozel': _tam(a.get('ozel', 1080), 144, 2160, 'özel çözünürlük') if coz == 'ozel' else 0,
            'performans': a.get('performans', 'dengeli'), 'kod': disaaktar.kodlama_dogrula({**a, 'kalite': a.get('cikti', 'yuksek')}), 'ai': _tam(a.get('ai', 100), 10, 100, 'AI gücü'),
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
    if f.get('sikistirma') or f.get('gurultu') or f.get('titreme'):
        z.append('format=yuv420p')
    if f.get('sikistirma'):
        s = f['sikistirma'] / 100
        z.append('deblock=filter=%s:block=8:alpha=%.3f:beta=%.3f:gamma=%.3f:delta=%.3f' % (
            'strong' if s > 0.5 else 'weak', 0.04 + 0.1 * s, 0.02 + 0.06 * s, 0.02 + 0.06 * s, 0.02 + 0.06 * s))
    if f.get('gurultu'):
        g = f['gurultu'] / 100
        z.append('hqdn3d=%.2f:%.2f:%.2f:%.2f' % (6 * g, 5 * g, 7 * g, 6 * g))
    if f.get('titreme'):
        z.append('deflicker=size=%d:mode=am' % (3 + round(f['titreme'] / 100 * 12)))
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
def denetle(medya, ayar):
    b = medya['bilgi']
    if not modeller()[ayar['model']]['var']:
        raise Hata('Seçilen AI modeli kurulu değil. Kurulum README dosyasında; istersen "AI kapalı" seç.', 'model-yok', 503)
    if ayar['sarsinti'] and not netlestir_yolu():
        raise Hata('Sarsıntı bulanıklığı giderme kurulu değil. Kurulum README dosyasında.', 'model-yok', 503)
    if (ayar['model'] != 'yok' or ayar['sarsinti']) and b['w'] * b['h'] > AZAMI_AI_PIKSEL:
        raise Hata('AI modelleri en fazla Full HD video işler. Bu video zaten daha büyük; "AI kapalı" seçip sarsıntı gidermeyi kapatabilirsin.', 'cok-buyuk')


class Iyilestir(Is):
    TUR = 'iyilestir'

    def __init__(self, medya, ayar, bas=0.0, sure=None):
        denetle(medya, ayar)
        super().__init__(medya['ad'])
        self.medya, self.ayar, self.bas, self.sure = medya, ayar, bas, sure
        self.onizleme = sure is not None
        if self.onizleme:
            self.TUR = 'onizleme'
            # Önizleme her tarayıcıda oynasın diye H.264; görüntü işleme ayarları tam işlemle aynıdır
            self.ayar = {**ayar, 'kod': {**ayar['kod'], 'kap': 'mp4', 'codec': 'h264', 'donanim': False, 'bitrate': 0,
                                         'crf': None if ayar['kod']['crf'] is None else min(ayar['kod']['crf'], 20)}}
        self.eco = ayar['performans'] == 'eco'
        self.hazirla()

    def medyalar(self):
        return [self.medya] if self.medya else []

    def hazirla(self):
        b, ayar = self.medya['bilgi'], self.ayar
        self.w, self.h = cikti_boyutu(b['w'], b['h'], ayar)
        oran = self.w / b['w']
        self.olcek = 0 if ayar['model'] == 'yok' else 4 if ayar['model'] == 'kaliteli' else int(_sinirla(math.ceil(oran - 0.01), 2, 4))
        self.klasik = oran > 4.01 and self.olcek > 0   # modelin yetmediği kısım klasik büyütmeyle tamamlanır
        fps = Fraction(b['fpsKesir'])
        self.toplam = b['kare'] if not self.onizleme else 1 if self.sure == 0 else \
            max(1, min(round(self.sure * fps), round((b['sure'] - self.bas) * fps)))
        self.karo = 128 if self.eco else 0

    def sifirla(self):
        super().sifirla()
        if hasattr(self, 'ayar') and self.medya:
            self.hazirla()

    def ek(self):
        if not self.medya:
            return {}
        a = self.ayar
        return {'onizleme': self.onizleme, 'w': self.w, 'h': self.h, 'ai': bool(self.olcek), 'sarsinti': a['sarsinti'], 'olcek': self.olcek, 'klasik': self.klasik,
                'medya': self.medya['id'], 'bas': self.bas, 'fps': self.medya['bilgi']['fps'] if self.sure != 0 else 1, 'dosyaAdi': self.dosya_adi(),
                'model': MODELLER[a['model']]['ad'], 'filtreler': {FILTRELER[f][0]: v for f, v in a['filtre'].items() if v},
                'kap': a['kod']['kap'], 'codec': a['kod']['codec']}

    def dosya_adi(self):
        return '%s_%dp%s.%s' % (govde(self.medya['ad']), min(self.w, self.h), '_AI' if self.olcek or self.ayar['sarsinti'] else '', self.ayar['kod']['kap'])

    # -- işlem
    def aralik(self):
        if not self.onizleme:
            return []
        return ['-ss', '%.3f' % self.bas, '-t', '%.3f' % (self.sure or 0.5)]

    def cozucu(self):
        b = self.medya['bilgi']
        return self.ac([arac('ffmpeg'), '-v', 'error', '-nostdin'] + self.aralik() + _guvenli_giris(self.medya['yol']) +
                       ['-map', '0:v:0', '-an', '-sn', '-vf', kaynak_zinciri(b, self.ayar['filtre'])] +
                       (['-frames:v', '1'] if self.sure == 0 else []) + ['-f', 'rawvideo', '-pix_fmt', 'rgb24', 'pipe:1'],
                       'cozucu.log', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)

    def netlestirici(self, coz):
        """Çözülen kareleri büyütmeden önce NAFNet'ten geçirir; kare sayısı ve sırası değişmez."""
        b = self.medya['bilgi']
        p = self.ac([str(netlestir_yolu()), str(b['w']), str(b['h'])], 'netlestir.log', stdin=coz.stdout, stdout=subprocess.PIPE)
        coz.stdout.close()      # program kapanırsa çözücü de beklemeden kapansın
        return p

    def kodlayici(self):
        b, a = self.medya['bilgi'], self.ayar
        fps = '1' if self.sure == 0 else b['fpsKesir']
        # Sarsıntı giderildiyse orijinal karıştırılmaz: bulanık kenarlar geri gelirdi
        karistir = self.olcek and a['ai'] < 100 and not a['sarsinti']
        k = [arac('ffmpeg'), '-v', 'error', '-y']
        if self.olcek:
            k += ['-f', 'image2pipe', '-c:v', 'png', '-framerate', fps, '-i', 'pipe:0']
        else:
            k += ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (b['w'], b['h']), '-framerate', fps, '-i', 'pipe:0']
        k += self.aralik() + _guvenli_giris(self.medya['yol'])
        boy = 'scale=%d:%d:flags=lanczos+accurate_rnd,format=gbrp' % (self.w, self.h)
        g = '[0:v]%s' % boy
        if karistir:
            g += '[ai];[1:v:0]%s,%s[or];[ai][or]mix=inputs=2:weights=%d %d:duration=first' % (kaynak_zinciri(b, a['filtre']), boy, a['ai'], 100 - a['ai'])
        k += ['-filter_complex', g + ',' + son_zincir(a['filtre']) + '[v]', '-map', '[v]']
        if b['ses'] and self.sure != 0 and not a['kod']['sessiz']:
            k += ['-map', '1:a:0'] + disaaktar.ses_args(a['kod'], None if self.onizleme else b['ses'])
        k += ['-map_metadata', '-1'] + disaaktar.kodlama_args(a['kod'], a['performans']) + [str(self.cikti)]
        return self.ac(k, 'kodlayici.log', stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)

    def once_yap(self):
        """Önizlemede karşılaştırılacak orijinal: aynı kareler, filtresiz."""
        b = self.medya['bilgi']
        p = self.ac([arac('ffmpeg'), '-v', 'error', '-y', '-nostdin'] + self.aralik() + _guvenli_giris(self.medya['yol']) +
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
                raise Hata('AI modeli çalışmadı: ' + self.son_satir('ai.log'))
        raise Hata('Bellek yetmedi. Diğer programları kapat ya da daha düşük çözünürlük seç.', 'bellek')

    def isle(self):
        self.asama('iyilestiriliyor')
        self.cikti, self.once = self.klasor / ('sonuc.' + self.ayar['kod']['kap']), self.klasor / 'once.mp4'
        uyanik = None
        if sys.platform == 'darwin' and arac_yolu('caffeinate'):   # uzun işte Mac uyumasın
            uyanik = subprocess.Popen(['caffeinate', '-i', '-w', str(os.getpid())], start_new_session=True)
        try:
            self.boru_hatti()
        finally:
            if uyanik:
                uyanik.kill()
                uyanik.wait()
        for ad in ('g', 'c'):
            shutil.rmtree(self.klasor / ad, ignore_errors=True)
        if self.kare >= 8 and not self.ayar['sarsinti']:
            b = self.medya['bilgi']
            MODELLER[self.ayar['model']]['hiz'] = b['w'] * b['h'] * self.kare / (time.time() - self.basladi)

    def boru_hatti(self):
        b = self.medya['bilgi']
        if self.onizleme:
            self.once_yap()
        boy = b['w'] * b['h'] * 3
        grup = 1
        if self.olcek:
            grup = 4 if self.ayar['model'] == 'kaliteli' else int(_sinirla(500e6 // (boy * self.olcek ** 2 * 0.6), 4, 12 if self.eco else 48))
        coz = self.cozucu()
        net = self.netlestirici(coz) if self.ayar['sarsinti'] else None
        kareler = (net or coz).stdout
        kod = self.kodlayici()
        giris, cikis = self.klasor / 'g', self.klasor / 'c'
        giris.mkdir()
        cikis.mkdir()
        bas = b'P6\n%d %d\n255\n' % (b['w'], b['h'])
        try:
            son = False
            while not son:
                disk_kontrol(self.klasor)
                adet = 0
                while adet < grup:
                    kare = kareler.read(boy)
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
                raise Hata('Video kodlanamadı: ' + self.son_satir('kodlayici.log', str(e)))
            raise Hata('iptal')
        if net and net.wait():
            raise Hata('Sarsıntı bulanıklığı giderilemedi: ' + self.son_satir('netlestir.log'), 'islem')
        if coz.wait() or not self.kare:
            raise Hata('Video okunurken bozuk bölüme gelindi: ' + self.son_satir('cozucu.log', 'kare yok'))
        if kod.wait():
            raise Hata('Video kodlanamadı: ' + self.son_satir('kodlayici.log'))
