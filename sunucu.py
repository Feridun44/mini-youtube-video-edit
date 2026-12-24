#!/usr/bin/env python3
"""Kurgu Masası yerel sunucusu: siteyi açar, linkten indirme ve AI Kalite Artırıcı isteklerini yürütür.

Kullanım: python3 sunucu.py [port]
Yalnızca bu bilgisayardan erişilir. İndirme için yt-dlp ve ffmpeg gerekir;
ikisi yoksa editörün geri kalanı yine çalışır.
"""
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

import kalite

KOK = Path(__file__).resolve().parent
KALITELER = (1080, 720, 480)
YT_ALANLAR = {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com'}
IG_ALANLAR = {'instagram.com', 'www.instagram.com', 'm.instagram.com'}
ISLER = {}
KILIT = threading.Lock()

# Finder'dan açılınca Homebrew klasörü PATH'te olmayabilir
if os.name != 'nt':
    os.environ['PATH'] = os.pathsep.join([os.environ.get('PATH', ''), '/opt/homebrew/bin', '/usr/local/bin'])


def arac_yolu(ad):
    return shutil.which(ad)


def eksik_araclar():
    return [ad for ad in ('yt-dlp', 'ffmpeg') if not arac_yolu(ad)]


def link_coz(link):
    """Linki tanır ve kimliğinden yeniden kurar; böylece liste, kanal ya da başka site indirilemez."""
    if not isinstance(link, str) or not link.strip():
        raise ValueError('Bir link yapıştır.')
    link = link.strip()
    if '://' not in link:
        link = 'https://' + link
    try:
        p = urlsplit(link)
        alan = (p.hostname or '').lower()
    except ValueError:
        raise ValueError('Link okunamadı.')
    if p.scheme not in ('http', 'https') or p.username is not None:
        raise ValueError('Link okunamadı.')
    if alan in YT_ALANLAR or alan == 'youtu.be':
        if alan == 'youtu.be':
            kimlik = p.path.strip('/')
        elif p.path == '/watch':
            kimlik = parse_qs(p.query).get('v', [''])[0]
        else:
            m = re.match(r'/(?:shorts|live|embed)/([^/]+)', p.path)
            kimlik = m.group(1) if m else ''
        if re.fullmatch(r'[A-Za-z0-9_-]{11}', kimlik):
            return 'https://www.youtube.com/watch?v=' + kimlik
        raise ValueError('Tek bir YouTube videosunun linkini yapıştır. Kanal ve oynatma listesi desteklenmez.')
    if alan in IG_ALANLAR:
        m = re.match(r'/(?:[\w.]+/)?(?:p|reels?|tv)/([A-Za-z0-9_-]+)', p.path)
        if m:
            return 'https://www.instagram.com/p/%s/' % m.group(1)
        raise ValueError('Tek bir Instagram gönderisinin ya da Reels videosunun linkini yapıştır.')
    raise ValueError('Yalnızca YouTube ve Instagram linkleri desteklenir.')


def hata_cevir(metin):
    k = metin.lower()
    if 'private' in k:
        return 'Bu içerik gizli, indirilemiyor.'
    if any(s in k for s in ('login', 'sign in', 'cookies', 'rate-limit', 'empty media response')):
        return 'Site bu içerik için giriş istiyor. Giriş gerektiren içerikler desteklenmiyor.'
    if any(s in k for s in ('unable to download webpage', 'getaddrinfo', 'timed out', 'nodename')):
        return 'Siteye bağlanılamadı. İnternetini kontrol edip yeniden dene.'
    if 'unavailable' in k or 'not available' in k or '404' in k:
        return 'İçerik bulunamadı ya da kaldırılmış.'
    if 'no video' in k:
        return 'Bu gönderide video yok.'
    if '403' in k or 'unable to extract' in k or 'requested format' in k:
        return 'Site indirmeye izin vermedi. yt-dlp programını güncelleyip yeniden dene.'
    satirlar = [s for s in metin.splitlines() if s.startswith('ERROR:')]
    return 'İndirilemedi. ' + (satirlar[-1][7:207] if satirlar else 'Yeniden dene.')


class Is:
    def __init__(self, link, tur, kalite):
        self.id = secrets.token_urlsafe(16)
        self.link, self.tur, self.kalite = link, tur, kalite
        self.durum, self.yuzde, self.hata, self.dosya = 'iniyor', 0, '', None
        self.klasor = tempfile.mkdtemp(prefix='kurgu-indir-')
        self.surec = None
        self.is_parcacigi = threading.Thread(target=self.calis, daemon=True)

    @property
    def suruyor(self):
        return self.durum in ('iniyor', 'isleniyor')

    def ozet(self):
        return {'durum': self.durum, 'yuzde': self.yuzde, 'hata': self.hata, 'ad': self.dosya.name if self.dosya else ''}

    def komut(self):
        k = [arac_yolu('yt-dlp'), '--ignore-config', '--no-playlist', '--playlist-items', '1', '--newline', '--no-colors',
             '--encoding', 'utf-8', '--windows-filenames', '--match-filters', '!is_live',
             '--ffmpeg-location', arac_yolu('ffmpeg'), '-P', self.klasor, '-o', '%(title).120B.%(ext)s',
             '--progress-template', 'download:ILERLEME|%(progress.downloaded_bytes)s|%(progress.total_bytes)s|'
                                    '%(progress.total_bytes_estimate)s|%(info.format_id)s',
             '--progress-template', 'postprocess:ISLENIYOR']
        if self.tur == 'mp3':
            k += ['-f', 'ba/b', '-x', '--audio-format', 'mp3', '--audio-quality', '0']
        else:
            # res kısa kenara bakar: dikey videoda 1080, 1080×1920 demektir
            k += ['-f', 'bv*+ba/b', '-S', 'vcodec:h264,res:%d,acodec:aac' % self.kalite,
                  '--merge-output-format', 'mp4', '--remux-video', 'mp4']
        return k + ['--', self.link]

    def satir(self, s, gorulen):
        if s.startswith('ISLENIYOR'):
            if self.durum == 'iniyor' and gorulen:
                self.durum = 'isleniyor'
        elif s.startswith('ILERLEME|'):
            _, inen, toplam, tahmin, bicim = (s.split('|') + [''] * 5)[:5]
            if bicim not in gorulen:
                gorulen.append(bicim)
            try:
                oran = min(1, float(inen) / float(toplam if toplam not in ('NA', 'None') else tahmin))
            except (ValueError, ZeroDivisionError):
                return
            # MP4'te görüntü ve ses ayrı iner: önce görüntü (%0-90), sonra ses (%90-99)
            y = oran * 99 if self.tur == 'mp3' else oran * 90 if len(gorulen) == 1 else 90 + oran * 9
            self.yuzde = max(self.yuzde, int(y))

    def calis(self):
        gunluk = []
        try:
            with KILIT:
                if self.durum == 'iptal':
                    return
                self.surec = subprocess.Popen(
                    self.komut(), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    encoding='utf-8', errors='replace', start_new_session=os.name != 'nt')
            gorulen = []
            with self.surec.stdout as cikti:
                for s in cikti:
                    self.satir(s.strip(), gorulen)
                    if s.startswith('ERROR:'):
                        gunluk.append(s)
            kod = self.surec.wait()
            dosyalar = [d for d in Path(self.klasor).iterdir() if d.suffix.lower() == '.' + self.tur]
            with KILIT:
                if self.durum == 'iptal':
                    return
                if kod == 0 and dosyalar:
                    self.dosya = max(dosyalar, key=lambda d: d.stat().st_size)
                    self.yuzde, self.durum = 100, 'bitti'
                else:
                    self.hata = hata_cevir(''.join(gunluk)) if kod else 'İndirilecek dosya çıkmadı. Canlı yayınlar desteklenmez.'
                    self.durum = 'hata'
        except OSError as e:
            self.hata, self.durum = 'İndirme başlatılamadı: %s' % e, 'hata'
        finally:
            if self.durum != 'bitti':
                shutil.rmtree(self.klasor, ignore_errors=True)

    def iptal(self):
        with KILIT:
            if not self.suruyor:
                return
            self.durum = 'iptal'
            surec = self.surec
        if surec and surec.poll() is None:
            # yt-dlp'nin başlattığı ffmpeg de kapansın
            if os.name == 'nt':
                subprocess.run(['taskkill', '/F', '/T', '/PID', str(surec.pid)], capture_output=True)
            else:
                try:
                    os.killpg(surec.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass

    def sil(self):
        self.iptal()
        if self.is_parcacigi.is_alive():
            self.is_parcacigi.join(3)
        shutil.rmtree(self.klasor, ignore_errors=True)


def temizle():
    for i in list(ISLER.values()):
        i.sil()
    ISLER.clear()
    kalite.temizle()


class Istek(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(KOK), **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        # Güncellemeden sonra tarayıcı eski sayfayı göstermesin
        if not self.path.startswith('/api/'):
            self.send_header('Cache-Control', 'no-cache')
        super().end_headers()

    def json(self, veri, kod=200):
        g = json.dumps(veri, ensure_ascii=False).encode('utf-8')
        self.send_response(kod)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(g)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(g)

    def yerel_mi(self):
        """Başka bir sitenin bu sunucuyu kullanmasını engeller."""
        port = self.server.server_address[1]
        izinli = {'localhost:%d' % port, '127.0.0.1:%d' % port}
        kaynak = self.headers.get('Origin')
        return self.headers.get('Host', '') in izinli and (kaynak is None or kaynak in {'http://' + h for h in izinli})

    def dosya_gonder(self, yol, tur, ad):
        try:
            f = open(yol, 'rb')
        except OSError:
            return self.json({'hata': 'Dosya silinmiş, yeniden oluştur.'}, 404)
        with f:
            self.send_response(200)
            self.send_header('Content-Type', tur)
            self.send_header('Content-Length', str(os.fstat(f.fileno()).st_size))
            self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(ad, safe=''))
            self.end_headers()
            try:
                shutil.copyfileobj(f, self.wfile)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def json_oku(self):
        """JSON gövdeyi okur; hatalıysa yanıtı kendisi verir ve None döndürür."""
        if self.headers.get_content_type() != 'application/json':
            return self.json({'hata': 'Geçersiz istek.'}, 415)
        try:
            veri = json.loads(self.rfile.read(max(0, min(int(self.headers.get('Content-Length', 0)), 10000))))
        except ValueError:
            veri = None
        if veri is None:
            return self.json({'hata': 'Geçersiz istek.'}, 400)
        return veri

    def is_bul(self, son=''):
        m = re.fullmatch(r'/api/indir/([\w-]+)' + son, urlsplit(self.path).path)
        return ISLER.get(m.group(1)) if m else None

    def do_GET(self):
        yol = urlsplit(self.path).path
        if not yol.startswith('/api/'):
            return super().do_GET()
        if not self.yerel_mi():
            return self.json({'hata': 'İzin yok.'}, 403)
        if yol.startswith('/api/kalite/'):
            return kalite.istek_get(self)
        if yol == '/api/durum':
            return self.json({'eksik': eksik_araclar(), 'sistem': sys.platform})
        i = self.is_bul()
        if i:
            return self.json(i.ozet())
        i = self.is_bul('/dosya')
        if not i:
            return self.json({'hata': 'İndirme bulunamadı.'}, 404)
        if i.durum != 'bitti':
            return self.json({'hata': 'Dosya hazır değil.'}, 409)
        self.dosya_gonder(i.dosya, 'audio/mpeg' if i.tur == 'mp3' else 'video/mp4', i.dosya.name)

    def do_POST(self):
        if not self.yerel_mi():
            return self.json({'hata': 'İzin yok.'}, 403)
        if self.path.startswith('/api/kalite/'):
            return kalite.istek_post(self)
        veri = self.json_oku()
        if veri is None:
            return
        i = self.is_bul('/iptal')
        if i:
            i.iptal()
            return self.json(i.ozet())
        if urlsplit(self.path).path != '/api/indir':
            return self.json({'hata': 'Bulunamadı.'}, 404)
        if not isinstance(veri, dict) or veri.get('tur') not in ('mp4', 'mp3') or veri.get('kalite') not in KALITELER:
            return self.json({'hata': 'Geçersiz istek.'}, 400)
        try:
            link = link_coz(veri.get('url'))
        except ValueError as e:
            return self.json({'hata': str(e)}, 400)
        eksik = eksik_araclar()
        if eksik:
            return self.json({'hata': 'Eksik program: ' + ', '.join(eksik)}, 503)
        with KILIT:
            if any(o.suruyor for o in ISLER.values()):
                return self.json({'hata': 'Süren bir indirme var. Bitmesini bekle ya da iptal et.'}, 409)
            eskiler = list(ISLER.values())
            ISLER.clear()
            yeni = Is(link, veri['tur'], veri['kalite'])
            ISLER[yeni.id] = yeni
        yeni.is_parcacigi.start()
        for o in eskiler:
            o.sil()
        self.json({'id': yeni.id})


def sunucu_kur(port):
    return ThreadingHTTPServer(('127.0.0.1', port), Istek)


def ana():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    try:
        srv = sunucu_kur(port)
    except OSError as e:
        sys.exit('Port %d açılamadı: %s' % (port, e))

    def kapat(*_):
        raise KeyboardInterrupt
    for ad in ('SIGTERM', 'SIGHUP'):
        if hasattr(signal, ad):
            signal.signal(getattr(signal, ad), kapat)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        temizle()


if __name__ == '__main__':
    ana()
