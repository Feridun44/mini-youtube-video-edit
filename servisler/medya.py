"""Ortak medya kütüphanesi: ffprobe bilgisi, kalite analizi, süre dolumu. Bütün sekmeler aynı kaydı kullanır."""
import json
import math
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
from fractions import Fraction
from pathlib import Path

from .surec import Hata, arac

AZAMI_SURE = 3 * 3600
BICIMLER = 'mov,matroska,webm,avi,mpegts,flv'
OMUR = 30 * 60

MEDYA = {}
KILIT = threading.Lock()


def _degisken(v):
    """Ortalama ve en küçük kare aralığı ayrışıyorsa kare hızı değişkendir."""
    try:
        a, r = Fraction(v.get('avg_frame_rate', '0/1')), Fraction(v.get('r_frame_rate', '0/1'))
        return bool(a and r and abs(a - r) / r > Fraction(1, 50))
    except (ValueError, ZeroDivisionError):
        return False


def sure_kontrol(sure):
    if sure and sure > AZAMI_SURE + 1:      # tam 3 saatlik videoda son kare sınırı biraz aşabilir
        raise Hata('En fazla %d saatlik video işlenebilir.' % (AZAMI_SURE // 3600), 'sure')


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
    r = _calistir([arac('ffprobe'), '-v', 'error', '-show_streams', '-show_format', '-of', 'json'] + _guvenli_giris(yol))
    try:
        d = json.loads(r.stdout or '{}')
    except ValueError:
        d = {}
    akislar = d.get('streams') or []
    v = next((s for s in akislar if s.get('codec_type') == 'video' and not s.get('disposition', {}).get('attached_pic')), None)
    if r.returncode or not v or not v.get('width') or not v.get('height'):
        raise Hata('Bu dosya desteklenen bir video değil ya da bozuk.', 'bozuk')
    fps = Fraction(0)
    alanlar = ['avg_frame_rate', 'r_frame_rate']
    try:    # değişken hızda ortalama, hızlı bölümlerin karelerini atardı
        if _degisken(v) and Fraction(v['r_frame_rate']) <= 60:
            alanlar.reverse()
    except (KeyError, ValueError, ZeroDivisionError):
        pass
    for alan in alanlar:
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
    sure_kontrol(sure)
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
        'renk': v.get('color_space', ''), 'kap': bicim.get('format_name', '?').split(',')[0], 'sesKanal': ses.get('channels') if ses else 0,
        'degisken': _degisken(v),
        'gecmeli': v.get('field_order', 'progressive') not in ('progressive', 'unknown'),
    }


# ---------- analiz ----------
def _sinirla(x, a=0, b=100):
    return max(a, min(b, x))


def _olc(yol, bas):
    """Bir bölümden 8 kare örnekler; her ölçümün ortalamasını verir."""
    lap = '1 -2 1 -2 4 -2 1 -2 1'
    def calis(zincir):
        r = _calistir([arac('ffmpeg'), '-v', 'error', '-ss', '%.3f' % bas] + _guvenli_giris(yol) +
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
    olcumler = [o for o in (_olc(yol, max(0, s * k - 0.2)) for k in (0.04, 0.27, 0.5, 0.73, 0.95)) if o]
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
    return {'puan': puan, 'ornek': len(olcumler)}


# ---------- kütüphane ----------
def ekle(yol, ad, kaynak='Bilgisayar', anahtar=None, sahip=None):
    """Dosyayı doğrular ve kütüphaneye alır. Dosya kendi geçici klasöründe olmalıdır; silinince klasör de gider."""
    m = {'id': secrets.token_urlsafe(16), 'yol': Path(yol), 'ad': ad, 'kaynak': kaynak, 'anahtar': anahtar, 'sahip': sahip, 'bilgi': video_bilgisi(yol),
         'analiz': None, 'son': time.time(), 'kilit': threading.Lock()}
    with KILIT:
        MEDYA[m['id']] = m
    return m


def al(kimlik):
    m = MEDYA.get(kimlik) if isinstance(kimlik, str) else None
    if not m:
        raise Hata('Video bulunamadı ya da süresi doldu. Yeniden ekle.', 'medya-yok', 404)
    m['son'] = time.time()
    return m


def anahtarla(anahtar):
    """Aynı kaynaktan daha önce alınmış video."""
    return next((m for m in list(MEDYA.values()) if m['anahtar'] == anahtar), None)


def analizli(m):
    with m['kilit']:
        if not m['analiz']:
            m['analiz'] = analiz_et(m['yol'], m['bilgi'])
    return m['analiz']


def kapak(m):
    """Videonun kendi karesinden küçük görsel."""
    y = m['yol'].parent / 'kapak.jpg'
    with m['kilit']:
        if not y.is_file():
            r = _calistir([arac('ffmpeg'), '-v', 'error', '-y', '-ss', '%.2f' % (m['bilgi']['sure'] * 0.1)] + _guvenli_giris(m['yol']) +
                          ['-frames:v', '1', '-vf', "scale='min(480,iw)':-2", str(y)])
            if r.returncode:
                raise Hata('Kapak oluşturulamadı.', 'islem')
    return y


def ozet(m):
    return {'id': m['id'], 'ad': m['ad'], 'kaynak': m['kaynak'], 'bilgi': m['bilgi'], 'analiz': m['analiz']}


def sil(m):
    with KILIT:
        MEDYA.pop(m['id'], None)
    shutil.rmtree(m['yol'].parent, ignore_errors=True)
