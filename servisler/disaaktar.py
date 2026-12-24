"""Kodlama seçenekleri ve kesme/dönüştürme işi."""
import functools
import re
import subprocess
from fractions import Fraction

from .surec import Hata, Is, arac_yolu, govde

KAPLAR = {'mp4': ('h264', 'h265', 'av1'), 'mov': ('h264', 'h265'), 'webm': ('vp9', 'av1'), 'mkv': ('h264', 'h265', 'vp9', 'av1')}
YAZILIM = {'h264': 'libx264', 'h265': 'libx265', 'vp9': 'libvpx-vp9', 'av1': 'libsvtav1'}
DONANIM = {'h264': 'h264_videotoolbox', 'h265': 'hevc_videotoolbox'}
# Aynı ad her codec'te benzer görünür kaliteye denk gelsin diye CRF değerleri ayrı
CRF = {'h264': {'kucuk': 26, 'standart': 20, 'yuksek': 17, 'ultra': 14, 'azami': 12}, 'h265': {'kucuk': 28, 'standart': 22, 'yuksek': 19, 'ultra': 16, 'azami': 14},
       'vp9': {'kucuk': 37, 'standart': 31, 'yuksek': 26, 'ultra': 21, 'azami': 17}, 'av1': {'kucuk': 38, 'standart': 31, 'yuksek': 26, 'ultra': 21, 'azami': 17}}
DONANIM_Q = {'kucuk': 45, 'standart': 60, 'yuksek': 70, 'ultra': 80, 'azami': 88}
SES_KOPYA = {'mp4': {'aac', 'mp3', 'ac3', 'eac3', 'alac'}, 'mov': {'aac', 'mp3', 'ac3', 'eac3', 'alac'}, 'webm': {'opus', 'vorbis'},
             'mkv': {'aac', 'mp3', 'ac3', 'eac3', 'alac', 'opus', 'vorbis', 'flac'}}
ORANLAR = {'16:9': (16, 9), '9:16': (9, 16), '1:1': (1, 1), '4:5': (4, 5), '21:9': (21, 9)}
MIME = {'mp4': 'video/mp4', 'mov': 'video/quicktime', 'webm': 'video/webm', 'mkv': 'video/x-matroska', 'mp3': 'audio/mpeg'}


@functools.lru_cache(maxsize=1)
def _kodlayicilar(yol):
    r = subprocess.run([yol, '-hide_banner', '-encoders'], capture_output=True, encoding='utf-8', errors='replace', timeout=30)
    return set(re.findall(r'^ V\S+ (\S+)', r.stdout, re.M))


def destek():
    y = arac_yolu('ffmpeg')
    var = _kodlayicilar(y) if y else set()
    return {'kaplar': {k: [c for c in cs if YAZILIM[c] in var] for k, cs in KAPLAR.items()}, 'donanim': [c for c, e in DONANIM.items() if e in var]}


def _sayi(x, a, b, ad):
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not a <= x <= b:   # NaN da burada elenir
        raise Hata('Geçersiz ayar: ' + ad)
    return x


def kodlama_dogrula(a):
    kap, codec, kalite, onayar = a.get('kap', 'mp4'), a.get('codec', 'h264'), a.get('kalite', 'yuksek'), a.get('onayar', 'orta')
    d = destek()
    if kap not in KAPLAR or codec not in KAPLAR[kap]:
        raise Hata('Bu biçim ve codec birlikte kullanılamaz.')
    if codec not in d['kaplar'][kap]:
        raise Hata('FFmpeg kurulumunda %s kodlayıcı yok.' % codec, 'codec-yok')
    if kalite not in CRF[codec] and kalite not in ('ozel', 'bitrate'):
        raise Hata('Geçersiz ayar: çıktı kalitesi')
    if onayar not in ('hizli', 'orta', 'yavas'):
        raise Hata('Geçersiz ayar: kodlama hızı')
    donanim = a.get('donanim') is True
    if donanim and codec not in d['donanim']:
        raise Hata('Bu codec için donanım hızlandırma yok.', 'donanim-yok')
    if donanim and kalite == 'ozel':
        raise Hata('Donanım hızlandırma CRF desteklemez. Hazır kalite ya da bitrate seç.')
    crf = int(_sayi(a.get('crf'), 8, 50, 'CRF')) if kalite == 'ozel' else CRF[codec].get(kalite)
    return {'kap': kap, 'codec': codec, 'kalite': kalite, 'crf': crf, 'onayar': onayar, 'donanim': donanim, 'sessiz': a.get('sessiz') is True,
            'bitrate': int(_sayi(a.get('bitrate'), 200, 100000, 'bitrate')) if kalite == 'bitrate' else 0}


def kodlama_args(d, performans='dengeli'):
    c = d['codec']
    onayar = 'yavas' if performans == 'azami' else d['onayar']
    if d['donanim']:
        k = ['-c:v', DONANIM[c]] + (['-b:v', '%dk' % d['bitrate']] if d['bitrate'] else ['-q:v', str(DONANIM_Q[d['kalite']])])
    else:
        k = ['-c:v', YAZILIM[c]]
        if d['bitrate']:
            k += ['-b:v', '%dk' % d['bitrate']] + ([] if c == 'av1' else ['-maxrate', '%dk' % (d['bitrate'] * 3 // 2), '-bufsize', '%dk' % (d['bitrate'] * 2)])
        else:
            k += ['-crf', str(CRF['h264']['ultra'] if d['crf'] is None else d['crf'])] + (['-b:v', '0'] if c == 'vp9' else [])
        if c in ('h264', 'h265'):
            k += ['-preset', {'hizli': 'veryfast', 'orta': 'medium', 'yavas': 'slow'}[onayar]]
        elif c == 'vp9':
            k += ['-deadline', 'good', '-row-mt', '1', '-cpu-used', {'hizli': '5', 'orta': '3', 'yavas': '1'}[onayar]]
        else:
            k += ['-preset', {'hizli': '9', 'orta': '6', 'yavas': '4'}[onayar]]
        if c == 'h265':
            k += ['-x265-params', 'log-level=error']
    if c == 'h264':
        k += ['-profile:v', 'high']
    if c == 'h265' and d['kap'] in ('mp4', 'mov'):
        k += ['-tag:v', 'hvc1']   # QuickTime ve Safari bu etiketi ister
    k += ['-pix_fmt', 'yuv420p', '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709']
    return k + (['-movflags', '+faststart'] if d['kap'] in ('mp4', 'mov') else [])


def ses_args(d, kaynak_codec):
    """kaynak_codec None ise ses değişmiştir, kopyalanamaz."""
    if kaynak_codec in SES_KOPYA[d['kap']]:
        return ['-c:a', 'copy']
    return ['-c:a', 'libopus', '-b:a', '160k'] if d['kap'] == 'webm' else ['-c:a', 'aac', '-b:a', '256k']


# ---------- kesme ve dönüştürme ----------
def donusum_dogrula(a, b):
    if not isinstance(a, dict):
        raise Hata('Geçersiz istek.')
    bol = a.get('bolumler') or [[0, b['sure']]]
    if not isinstance(bol, list) or len(bol) > 50:
        raise Hata('En fazla 50 bölüm seçebilirsin.')
    bolumler = []
    for x in bol:
        if not isinstance(x, list) or len(x) != 2:
            raise Hata('Geçersiz bölüm.')
        s, e = float(_sayi(x[0], 0, b['sure'], 'bölüm')), min(float(_sayi(x[1], 0, b['sure'] + 1, 'bölüm')), b['sure'])
        if e - s < 1 / b['fps'] - 1e-6:
            raise Hata('Bir bölüm en az bir kare olmalı.')
        bolumler.append((s, e))
    kirp = [float(_sayi((a.get('kirp') or {}).get(k, 0), 0, 90, 'kırpma')) / 100 for k in ('ust', 'alt', 'sol', 'sag')]
    if kirp[0] + kirp[1] > 0.9 or kirp[2] + kirp[3] > 0.9:
        raise Hata('Kırpma görüntünün tamamını kaplıyor.')
    oran = a.get('oran', 'orijinal')
    if oran == 'ozel':
        oran = (_sayi(a.get('oranW'), 1, 100, 'oran'), _sayi(a.get('oranH'), 1, 100, 'oran'))
        if not 0.2 <= oran[0] / oran[1] <= 5:
            raise Hata('En-boy oranı 1:5 ile 5:1 arasında olmalı.')
    elif oran != 'orijinal' and oran not in ORANLAR:
        raise Hata('Geçersiz ayar: oran')
    renk = a.get('renk', '#000000')
    if not isinstance(renk, str) or not re.fullmatch(r'#[0-9a-fA-F]{6}', renk):
        raise Hata('Geçersiz ayar: arka plan rengi')
    if a.get('don', 0) not in (0, 90, 180, 270) or a.get('kadraj', 'sigdir') not in ('sigdir', 'doldur', 'bulanik'):
        raise Hata('Geçersiz ayar: kadraj')
    boyut = a.get('boyut', 'orijinal')
    if boyut != 'orijinal':
        boyut = int(_sayi(boyut, 144, 2160, 'boyut'))
    fps = a.get('fps', 'orijinal')
    if fps != 'orijinal':
        fps = _sayi(fps, 1, 240, 'FPS')
        if fps > b['fps'] + 0.01:
            raise Hata('FPS yalnızca düşürülebilir. Ara kare üreten bir AI modeli kurulu değil.', 'fps')
    d = {'bolumler': bolumler, 'hiz': float(_sayi(a.get('hiz', 1), 0.25, 4, 'hız')), 'don': a.get('don', 0), 'aynaY': a.get('aynaY') is True, 'aynaD': a.get('aynaD') is True,
         'kirp': kirp, 'oran': ORANLAR.get(oran, oran), 'kadraj': a.get('kadraj', 'sigdir'), 'renk': renk, 'boyut': boyut, 'fps': fps,
         'bant': [float(_sayi((a.get('bant') or {}).get(k, 0), 0, 40, 'bant')) / 100 for k in ('ust', 'alt')], 'kopya': a.get('kopya') is True}
    if d['kopya']:
        kap = a.get('kap', 'mp4')
        izin = {'mp4': {'h264', 'hevc', 'av1', 'vp9'}, 'mov': {'h264', 'hevc'}, 'webm': {'vp8', 'vp9', 'av1'}, 'mkv': None}
        if kap not in KAPLAR or (izin[kap] is not None and b['codec'] not in izin[kap]):
            raise Hata('Bu codec seçilen biçime yeniden kodlamadan konulamaz.')
        bos = donusum_dogrula({}, b)
        if any(d[k] != bos[k] for k in d if k != 'kopya'):
            raise Hata('Yeniden kodlamadan dönüştürme yalnızca hiçbir düzenleme yokken çalışır.')
        d['kod'] = {'kap': kap, 'codec': b['codec'], 'sessiz': a.get('sessiz') is True}
    else:
        d['kod'] = kodlama_dogrula(a)
    return d


def cift(x):
    return max(2, int(round(x / 2)) * 2)


def donusum_boyutu(b, d):
    """(kırpılıp döndürülmüş görüntü, çıktı çerçevesi)"""
    w, h = b['w'] * (1 - d['kirp'][2] - d['kirp'][3]), b['h'] * (1 - d['kirp'][0] - d['kirp'][1])
    if d['don'] in (90, 270):
        w, h = h, w
    if d['oran'] == 'orijinal':
        fw, fh = w, h
    else:
        o = d['oran'][0] / d['oran'][1]
        if d['kadraj'] == 'doldur':
            fw, fh = (h * o, h) if w / h > o else (w, w / o)
        else:
            fw, fh = (w, w / o) if w / h > o else (h * o, h)
    k = d['boyut'] / min(fw, fh) if d['boyut'] != 'orijinal' else 1
    k = min(k, 4096 / max(fw, fh))
    return (w, h), (cift(fw * k), cift(fh * k))


class Donustur(Is):
    TUR = 'disaaktar'

    def __init__(self, medya, d):
        super().__init__(medya['ad'])
        self.medya, self.d = medya, d
        self.w, self.h = donusum_boyutu(medya['bilgi'], d)[1]
        self.fps = Fraction(medya['bilgi']['fpsKesir']) if d['fps'] == 'orijinal' else Fraction(d['fps']).limit_denominator(1001)
        self.hesapla()

    def hesapla(self):
        self.toplam = max(1, round(sum(e - s for s, e in self.d['bolumler']) / self.d['hiz'] * self.fps))

    def sifirla(self):
        super().sifirla()
        if hasattr(self, 'fps'):
            self.hesapla()

    def medyalar(self):
        return [self.medya]

    def ek(self):
        return {'medya': self.medya['id'], 'w': self.w, 'h': self.h, 'fps': round(float(self.fps), 3), 'kap': self.d['kod']['kap'], 'codec': self.d['kod']['codec'],
                'dosyaAdi': '%s_%s.%s' % (govde(self.medya['ad']), 'kopya' if self.d['kopya'] else 'duzenlendi', self.d['kod']['kap']),
                'yenidenKodlama': not self.d['kopya']}

    def graf(self):
        from .kalite import kaynak_zinciri   # döngüsel içe aktarma olmasın
        b, d = self.medya['bilgi'], self.d
        g, ad = [], ''
        ses = bool(b['ses']) and not d['kod']['sessiz']
        zincir = kaynak_zinciri(b)
        for i, (s, e) in enumerate(d['bolumler']):
            sure = e - s
            g.append('[%d:v:0]%s,trim=duration=%.6f,setpts=PTS-STARTPTS[v%d]' % (i, zincir, sure, i))
            ad += '[v%d]' % i
            if ses:
                # Ses bölüm süresine tam eşitlenir; bölümler birleştikçe kayma birikmez
                g.append('[%d:a:0]aresample=48000:async=1:first_pts=0,apad,atrim=duration=%.6f,asetpts=PTS-STARTPTS[a%d]' % (i, sure, i))
                ad += '[a%d]' % i
        g.append('%sconcat=n=%d:v=1:a=%d[bv]%s' % (ad, len(d['bolumler']), int(ses), '[ba]' if ses else ''))
        z = []
        if any(d['kirp']):
            u, a, so, sa = d['kirp']
            z.append('crop=iw*%.5f:ih*%.5f:iw*%.5f:ih*%.5f:exact=1' % (1 - so - sa, 1 - u - a, so, u))
        z += {0: [], 90: ['transpose=1'], 180: ['hflip,vflip'], 270: ['transpose=2']}[d['don']]
        if d['aynaY']:
            z.append('hflip')
        if d['aynaD']:
            z.append('vflip')
        z.append('setpts=PTS/%.5f,fps=%s' % (d['hiz'], self.fps))
        W, H = self.w, self.h
        lan = 'flags=lanczos+accurate_rnd'
        if d['oran'] == 'orijinal':
            z.append('scale=%d:%d:%s' % (W, H, lan))
        elif d['kadraj'] == 'doldur':
            z.append('scale=%d:%d:force_original_aspect_ratio=increase:%s,crop=%d:%d' % (W, H, lan, W, H))
        else:
            sig = 'scale=%d:%d:force_original_aspect_ratio=decrease:force_divisible_by=2:%s' % (W, H, lan)
            if d['kadraj'] == 'bulanik':
                g.append('[bv]%s,split[x][y]' % ','.join(z))
                g.append('[x]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,gblur=sigma=%.1f,eq=brightness=-0.08,format=rgb24[arka]' % (W, H, W, H, max(W, H) / 60))
                g.append('[y]%s[on]' % sig)
                z = ['[arka][on]overlay=(W-w)/2:(H-h)/2:format=rgb']
            else:
                z.append('%s,pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=0x%s' % (sig, W, H, d['renk'][1:]))
        ust, alt = d['bant']
        if ust:
            z.append('drawbox=x=0:y=0:w=iw:h=%d:color=black:t=fill' % round(H * ust))
        if alt:
            z.append('drawbox=x=0:y=%d:w=iw:h=%d:color=black:t=fill' % (H - round(H * alt), round(H * alt)))
        z.append('setsar=1,scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,'
                 'setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709[v]')
        s = ','.join(z)
        g.append(s if s.startswith('[') else '[bv]' + s)
        if ses:
            h, t = d['hiz'], []
            while h < 0.5:
                t.append('atempo=0.5')
                h /= 0.5
            g.append('[ba]%s[a]' % ','.join(t + ['atempo=%.5f' % h]))
        return ';'.join(g), ses

    def isle(self):
        from .medya import _guvenli_giris
        self.asama('disaaktariliyor')
        b, d = self.medya['bilgi'], self.d
        self.cikti = self.klasor / ('sonuc.' + d['kod']['kap'])
        if d['kopya']:
            k = _guvenli_giris(self.medya['yol']) + ['-map', '0:v:0', '-c:v', 'copy', '-map_metadata', '-1']
            if b['ses'] and not d['kod']['sessiz']:
                k += ['-map', '0:a:0'] + ses_args(d['kod'], b['ses'])
            if b['codec'] == 'hevc' and d['kod']['kap'] in ('mp4', 'mov'):
                k += ['-tag:v', 'hvc1']
            return self.ffmpeg(k + [str(self.cikti)], 'kodlayici.log')
        k = []
        for s, e in d['bolumler']:
            k += ['-ss', '%.6f' % s, '-t', '%.6f' % (e - s + 0.5)] + _guvenli_giris(self.medya['yol'])
        g, ses = self.graf()
        k += ['-filter_complex', g, '-map', '[v]'] + (['-map', '[a]'] + ses_args(d['kod'], None) if ses else [])
        self.ffmpeg(k + ['-map_metadata', '-1'] + kodlama_args(d['kod']) + [str(self.cikti)], 'kodlayici.log')
