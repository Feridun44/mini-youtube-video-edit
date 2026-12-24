#!/usr/bin/env python3
"""Kurgu Masası yerel sunucusu: siteyi açar, MP4/MP3 indirme ve Linkten Video isteklerini yürütür.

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
from urllib.parse import quote, urlsplit

from servisler import isler
from servisler.kaynaklar import hata_cevir, kaynak_kisitlari, link_coz
from servisler.surec import Hata

KOK = Path(__file__).resolve().parent
KALITELER = (1080, 720, 480)
ISLER = {}
KILIT = threading.Lock()
YENI_API = re.compile(r'/api/(bilgi|media|video|jobs)(/|\?|$)')
OTURUMLAR = {}      # sayfa açılınca verilen anahtarlar; Linkten Video dosyaları bunlara aittir

# Finder'dan açılınca Homebrew klasörü PATH'te olmayabilir
if os.name != 'nt':
    os.environ['PATH'] = os.pathsep.join([os.environ.get('PATH', ''), '/opt/homebrew/bin', '/usr/local/bin'])


def arac_yolu(ad):
    return shutil.which(ad)


def eksik_araclar():
    return [ad for ad in ('yt-dlp', 'ffmpeg') if not arac_yolu(ad)]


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
        k = [arac_yolu('yt-dlp'), '--ignore-config', *kaynak_kisitlari(self.link), '--no-playlist', '--playlist-items', '1', '--newline', '--no-colors',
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
    isler.temizle()


class Istek(SimpleHTTPRequestHandler):
    # Windows kayıt defteri .js için yanlış tür verebilir; tarayıcı o zaman modülü çalıştırmaz
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}

    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(KOK), **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        # Güncellemeden sonra tarayıcı eski sayfayı göstermesin
        if not self.path.startswith('/api/'):
            self.send_header('Cache-Control', 'no-cache')
            if urlsplit(self.path).path in ('/', '/index.html') and not self.oturum():
                with KILIT:
                    while len(OTURUMLAR) >= 500:
                        OTURUMLAR.pop(next(iter(OTURUMLAR)))
                    yeni = secrets.token_urlsafe(32)
                    OTURUMLAR[yeni] = True
                self.send_header('Set-Cookie', '%s=%s; Path=/; HttpOnly; SameSite=Strict' % (self.cerez_adi(), yeni))
        super().end_headers()

    def json(self, veri, kod=200):
        g = json.dumps(veri, ensure_ascii=False).encode('utf-8')
        self.send_response(kod)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(g)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(g)

    def cerez_adi(self):
        return 'kurgu_%d' % self.server.server_address[1]

    def oturum(self):
        adaylar = re.findall(r'(?:^|;\s*)%s=([\w-]+)' % self.cerez_adi(), self.headers.get('Cookie', ''))
        return next((a for a in adaylar if a in OTURUMLAR), None)

    def linkten_video(self, islev):
        """servisler/isler.py API'sini oturum ve ortak hata biçimiyle çağırır."""
        try:
            sahip = self.oturum()
            if not sahip:
                raise Hata('Oturum bulunamadı. Sayfayı yenile.', 'oturum', 401)
            islev(self, urlsplit(self.path).path, sahip)
        except Hata as e:
            self.close_connection = True
            self.json({'hata': str(e), 'kod': e.kod}, e.durum)
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True
        except Exception as e:  # iç ayrıntı istemciye gitmez
            print('Sunucu hatası:', type(e).__name__, file=sys.stderr)
            self.json({'hata': 'Beklenmeyen bir hata oldu. Yeniden dene.', 'kod': 'beklenmeyen'}, 500)

    def yerel_mi(self):
        """Başka bir sitenin bu sunucuyu kullanmasını engeller."""
        port = self.server.server_address[1]
        izinli = {'localhost:%d' % port, '127.0.0.1:%d' % port}
        kaynak = self.headers.get('Origin')
        return self.headers.get('Host', '') in izinli and (kaynak is None or kaynak in {'http://' + h for h in izinli})

    def dosya_gonder(self, yol, tur, ad=None):
        """Dosyayı akıtır. ad verilirse indirme, verilmezse oynatma içindir; oynatıcı için Range desteklenir. Tamamı gittiyse True."""
        try:
            f = open(yol, 'rb')
        except OSError:
            self.json({'hata': 'Dosya silinmiş, yeniden oluştur.', 'kod': 'dosya-yok'}, 404)
            return False
        with f:
            boy = os.fstat(f.fileno()).st_size
            bas, son = 0, boy - 1
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
            if m and any(m.groups()):
                if m.group(1):
                    bas, son = int(m.group(1)), min(int(m.group(2) or son), son)
                else:
                    bas = max(0, boy - int(m.group(2)))
                if bas > son:
                    self.send_response(416)
                    self.send_header('Content-Range', 'bytes */%d' % boy)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return False
                self.send_response(206)
                self.send_header('Content-Range', 'bytes %d-%d/%d' % (bas, son, boy))
            else:
                self.send_response(200)
            self.send_header('Content-Type', tur)
            self.send_header('Content-Length', str(son - bas + 1))
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Cache-Control', 'no-store')
            if ad:
                self.send_header('Content-Disposition', "attachment; filename*=UTF-8''" + quote(ad, safe=''))
            self.end_headers()
            f.seek(bas)
            kalan = son - bas + 1
            try:
                while kalan > 0:
                    p = f.read(min(kalan, 1 << 18))
                    if not p:
                        return False
                    self.wfile.write(p)
                    kalan -= len(p)
            except (BrokenPipeError, ConnectionResetError):
                return False
            return son == boy - 1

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
        if YENI_API.match(yol):
            return self.linkten_video(isler.get)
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
        if YENI_API.match(self.path):
            return self.linkten_video(isler.post)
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

    def do_DELETE(self):
        if not self.yerel_mi():
            return self.json({'hata': 'İzin yok.'}, 403)
        if YENI_API.match(self.path):
            return self.linkten_video(isler.delete)
        self.json({'hata': 'Bulunamadı.'}, 404)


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
