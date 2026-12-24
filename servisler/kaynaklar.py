"""Platform adaptörleri ve SSRF korumalı indirme.

Bir bağlantının tanınması indirilebildiği anlamına gelmez: her adaptör `indirilir` ile bunu ayrıca söyler.
Çerez, oturum ya da parola kullanılmaz; DRM, ödeme duvarı ve erişim izni aşılmaz.
"""
import base64
import http.client
import ipaddress
import json
import re
import socket
import ssl
import subprocess
import threading
import time
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, quote, unquote, urlencode, urljoin, urlsplit, urlunsplit

from .surec import Hata, arac, disk_kontrol

AZAMI_BOYUT = 4 * 1024 ** 3
AZAMI_INDIRME_SN = 2 * 3600
UZANTILAR = ('.mp4', '.mov', '.webm', '.mkv', '.m4v')
SES_UZANTILARI = ('.m4a', '.opus', '.ogg', '.mp3', '.aac')
YALNIZ_SES = {'bicim': 'ba/b'}
KALITELER = (144, 240, 360, 480, 720, 1080, 1440, 2160, 4320)
YT_ALANLAR = {'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com', 'youtu.be'}
# Tek istemci sorgulanır, kullanılmayan akış listeleri atlanır: aynı kaliteler yaklaşık yarı sürede gelir.
YT_HIZLI = ('--extractor-args', 'youtube:player_client=visionos;skip=hls,dash,translated_subs')
X_ALANLAR = {onek + alan for alan in ('x.com', 'twitter.com') for onek in ('', 'www.', 'mobile.', 'm.')}
X_GONDERI = 'https://x.com/i/status/'
X_KISITLARI = ('--use-extractors', '^twitter$')
IG_ALANLAR = {'instagram.com', 'www.instagram.com', 'm.instagram.com'}


# ---------- link ----------
def ayir(link):
    if not isinstance(link, str) or not link.strip():
        raise Hata('Bir bağlantı yapıştır.', 'link')
    link = link.strip()
    if len(link) > 4000 or re.search(r'[\x00-\x20\x7f\\]', link):
        raise Hata('Bağlantı okunamadı. Başında ve ortasında boşluk olmadığından emin ol.', 'link')
    if '://' not in link:
        link = 'https://' + link
    try:
        p = urlsplit(link)
        alan, port = (p.hostname or '').lower().rstrip('.'), p.port
    except ValueError:
        raise Hata('Bağlantı okunamadı.', 'link')
    if p.scheme not in ('http', 'https') or not alan or p.username is not None:
        raise Hata('Bağlantı okunamadı. https:// ile başlayan bir adres yapıştır.', 'link')
    return p, alan, port


def link_coz(link):
    """YouTube, Instagram veya X bağlantısını kimliğinden yeniden kurar; liste, kanal ya da başka site indirilemez."""
    try:
        p, alan, port = ayir(link)
    except Hata as e:
        raise ValueError(str(e))
    if alan in YT_ALANLAR:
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
    if alan in X_ALANLAR:
        m = re.fullmatch(r'/(?:[a-zA-Z0-9_]{1,15}|i/web)/status/([1-9][0-9]{0,19})(/video/[1-4])?/?', p.path)
        if m and port in (None, 443 if p.scheme == 'https' else 80):
            return X_GONDERI + m[1] + (m[2] or '')
        raise ValueError('Tek bir X gönderisinin bağlantısını yapıştır. Örnek: https://x.com/kullanici/status/123')
    raise ValueError('YouTube, Instagram veya X gönderisi bağlantısı gerekli.')


def kaynak_kisitlari(url):
    # Videosuz bir gönderideki harici bağlantıyı başka bir çıkarıcıya aktarma.
    return X_KISITLARI if url.startswith(X_GONDERI) else ()


def hata_cevir(metin):
    k = metin.lower()
    if 'no suitable extractor' in k or 'is not a video' in k:
        return 'Gönderide doğrudan indirilebilen video bulunamadı.'
    if 'private' in k:
        return 'Bu içerik gizli, indirilemiyor.'
    if any(s in k for s in ('login', 'sign in', 'cookies', 'rate-limit', 'empty media response')):
        return 'Site bu içerik için giriş istiyor. Giriş gerektiren içerikler desteklenmiyor.'
    if 'drm' in k:
        return 'Bu içerik DRM ile korunuyor, indirilemez.'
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


# ---------- SSRF korumalı HTTPS ----------
def adres_guvenli(ip):
    a = ipaddress.ip_address(ip.split('%')[0])
    if a.version == 6:
        ic = a.ipv4_mapped or a.sixtofour or (a.teredo[1] if a.teredo else None)
        if ic is None and a in ipaddress.ip_network('64:ff9b::/96'):
            ic = ipaddress.ip_address(int(a) & 0xffffffff)
        if ic is not None:
            return adres_guvenli(str(ic))
    return a.is_global and not (a.is_multicast or a.is_reserved or a.is_loopback or a.is_link_local or a.is_private or a.is_unspecified)


def _coz(alan):
    try:
        ipler = list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(alan, 443, type=socket.SOCK_STREAM)))
    except (OSError, UnicodeError):
        raise Hata('Sunucu bulunamadı. Bağlantıyı ve internetini kontrol et.', 'baglanti')
    # Tek bir özel adres bile varsa reddet; bağlantı aşağıda doğrulanan IP'ye açılır (DNS sonradan değişemez)
    if not ipler or not all(adres_guvenli(i) for i in ipler):
        raise Hata('Bu adres yerel ya da özel bir ağa gidiyor, izin verilmiyor.', 'yasak-adres', 403)
    return ipler[0]


def _tls():
    c = ssl.create_default_context()
    if not c.cert_store_stats()['x509_ca'] and Path('/etc/ssl/cert.pem').is_file():
        c.load_verify_locations('/etc/ssl/cert.pem')   # python.org kurulumunda sertifikalar eksik olabilir
    return c


class _Baglanti(http.client.HTTPSConnection):
    def __init__(self, alan, ip):
        super().__init__(alan, 443, timeout=25, context=_tls())
        self._ip = ip

    def connect(self):
        s = socket.create_connection((self._ip, 443), self.timeout)
        self.sock = self._context.wrap_socket(s, server_hostname=self.host)


def _baglan(alan, ip):
    return _Baglanti(alan, ip)


def guvenli_ac(url, bas=0, basliklar=None):
    """GET açar; her yönlendirmede şema, port ve IP yeniden denetlenir. (yanıt, bağlantı) döner."""
    for _ in range(6):
        p, alan, port = ayir(url)
        if p.scheme != 'https' or port not in (None, 443):
            raise Hata('Yalnızca güvenli (https) bağlantılar desteklenir.', 'https')
        b = _baglan(alan, _coz(alan))
        try:
            yol = quote(p.path or '/', safe="/%:@!$&'()*+,;=~-._") + ('?' + p.query if p.query else '')
            h = {'User-Agent': 'Mozilla/5.0 (KurguMasasi)', 'Accept': '*/*', 'Accept-Encoding': 'identity', **(basliklar or {})}
            if bas:
                h['Range'] = 'bytes=%d-' % bas
            b.request('GET', yol, headers=h)
            r = b.getresponse()
        except (OSError, http.client.HTTPException) as e:
            b.close()
            zaman = isinstance(e, socket.timeout)
            raise Hata('Bağlantı zaman aşımına uğradı. Yeniden dene.' if zaman else 'Siteye bağlanılamadı. İnternetini kontrol et.', 'baglanti')
        if r.status in (301, 302, 303, 307, 308):
            yeni = r.getheader('Location')
            b.close()
            if not yeni:
                raise Hata('Bağlantı geçersiz bir yere yönlendirdi.', 'baglanti')
            url = urljoin(urlunsplit((p.scheme, p.netloc, p.path, p.query, '')), yeni)
            continue
        if r.status in (200, 206):
            return r, b
        b.close()
        if r.status in (401, 403):
            raise Hata('Bu dosya için indirme izni yok. Bağlantı herkese açık olmalı.', 'izin')
        if r.status in (404, 410):
            raise Hata('Video bulunamadı ya da kaldırılmış.', 'bulunamadi')
        raise Hata('Sunucu dosyayı vermedi (HTTP %d).' % r.status, 'baglanti')
    raise Hata('Bağlantı çok fazla yönlendiriyor.', 'baglanti')


def _dosya_bilgisi(r, yol):
    tur = (r.getheader('Content-Type') or '').split(';')[0].strip().lower()
    aralik = re.search(r'/(\d+)$', r.getheader('Content-Range') or '')
    boy = int(aralik.group(1)) if aralik else int(r.getheader('Content-Length') or 0) if (r.getheader('Content-Length') or '0').isdigit() else 0
    cd = r.getheader('Content-Disposition') or ''
    m = re.search(r"filename\*=UTF-8''([^;]+)", cd, re.I) or re.search(r'filename="?([^";]+)', cd, re.I)
    ad = unquote(m.group(1)) if m else unquote(yol.rsplit('/', 1)[-1])
    return tur, boy, ad_temizle(ad)


def ad_temizle(ad):
    return re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]', '_', str(ad)).strip(' .')[:150] or 'video'


# ---------- adaptörler ----------
class Adaptor:
    kod = ad = ''
    alanlar = ()
    indirilir = False
    aciklama = ''

    def uyar(self, p, alan):
        return any(alan == a or alan.endswith('.' + a) for a in self.alanlar)

    def etiket(self, p):
        return self.ad

    def analiz(self, link):
        raise Hata(self.aciklama, 'indirme-desteklenmiyor')


class Algilanan(Adaptor):
    """Tanınan ama indirilmeyen platform."""
    def __init__(self, kod, ad, alanlar, yol):
        self.kod, self.ad, self.alanlar = kod, ad, alanlar
        self.aciklama = '%s bağlantısı tanındı, ama buradan indirme desteklenmiyor. %s Sonra "Bilgisayardan yükle" ile ekle.' % (ad, yol)


class YtDlp(Adaptor):
    indirilir = True

    def __init__(self, kod, ad, alanlar):
        self.kod, self.ad, self.alanlar = kod, ad, alanlar
        self.aciklama = 'Yalnızca kendi içeriğini ya da izinli içeriği indir. Gizli ve giriş isteyen içerik desteklenmez.'

    def etiket(self, p):
        if self.kod == 'youtube' and p.path.startswith('/shorts/'):
            return 'YouTube Shorts'
        if self.kod == 'instagram' and '/reel' in p.path:
            return 'Instagram Reels'
        return self.ad

    def analiz(self, link):
        try:
            url = link_coz(link)
        except ValueError as e:
            raise Hata(str(e), 'link')
        kapak = []
        youtube = self.kod == 'youtube'
        if youtube:      # kapak, analiz sürerken alınır
            t = threading.Thread(target=lambda: kapak.append(kapak_al('https://i.ytimg.com/vi/%s/mqdefault.jpg' % url[-11:])), daemon=True)
            t.start()
        d = secenekler = None
        if youtube:
            try:
                d = self._sorgula(url, YT_HIZLI)
                secenekler = secenekleri_cikar(d)
            except Hata:
                pass
        # Hızlı yol sonuç vermezse ya da yalnız düşük kalite bulursa tam sorgu yapılır.
        if not secenekler or max(min(s['w'] or 0, s['h'] or 0) for s in secenekler) <= 360:
            try:
                tam = self._sorgula(url)
                d, secenekler = tam, secenekleri_cikar(tam)
            except Hata:
                if not secenekler:
                    raise
        if d.get('is_live'):
            raise Hata('Canlı yayınlar desteklenmez.', 'indirme')
        if not secenekler:
            raise Hata('Bu bağlantıda indirilebilir video yok.', 'indirme')
        if youtube:
            t.join()
        return {'url': url, 'baslik': ad_temizle(d.get('title') or 'video'), 'sure': d.get('duration'),
                'kapak': (kapak and kapak[0]) or kapak_al(d.get('thumbnail')), 'secenekler': secenekler, 'ham': json.dumps(d)}

    def _sorgula(self, url, ek=()):
        try:
            r = subprocess.run([arac('yt-dlp'), '--ignore-config', '--no-playlist', '--playlist-items', '1', '--no-colors', '--encoding', 'utf-8',
                                *kaynak_kisitlari(url), *ek, '-J', '--', url], stdin=subprocess.DEVNULL, capture_output=True, encoding='utf-8', errors='replace', timeout=90)
        except subprocess.TimeoutExpired:
            raise Hata('Site zamanında yanıt vermedi. Yeniden dene.', 'baglanti')
        try:
            d = json.loads(r.stdout) or {}     # video yoksa yt-dlp null yazar
            if d.get('entries'):
                d = d['entries'][0]
        except (ValueError, IndexError):
            d = None
        if not d or r.returncode:
            raise Hata(hata_cevir(r.stderr), 'indirme')
        return d

    def indir(self, is_, a, secenek):
        hedef = is_.klasor / 'indirilen'
        hedef.mkdir()
        # Analizde alınan bilgi kullanılır, site ikinci kez sorgulanmaz. Adreslerin süresi dolmuşsa bağlantıdan baştan alınır.
        bilgi = is_.klasor / 'bilgi.json'
        bilgi.write_text(a['ham'], encoding='utf-8')
        if self._indir(is_, hedef, secenek, ['--load-info-json', str(bilgi)]) and self._indir(is_, hedef, secenek, ['--', a['url']]):
            raise Hata(hata_cevir(is_.gunluk('indir.log')), 'indirme')
        dosyalar = [d for d in hedef.iterdir() if d.suffix.lower() in UZANTILAR + SES_UZANTILARI]
        if not dosyalar:
            raise Hata('İndirilecek dosya çıkmadı. Video 4 GB sınırını aşıyor olabilir.', 'indirme')
        return max(dosyalar, key=lambda d: d.stat().st_size), a['baslik']

    def _indir(self, is_, hedef, secenek, kaynak):
        kisitlar = X_KISITLARI if self.kod == 'x' else ()
        p = is_.ac([arac('yt-dlp'), '--ignore-config', *kisitlar, '--no-playlist', '--playlist-items', '1', '--newline', '--no-colors', '--encoding', 'utf-8',
                    '--match-filters', '!is_live', '--ffmpeg-location', arac('ffmpeg'), '--max-filesize', str(AZAMI_BOYUT), '--retries', '5', '--continue',
                    '-P', str(hedef), '-o', 'video.%(ext)s', '-f', secenek['bicim'], '--merge-output-format', 'mp4/mkv',
                    '--progress-template', 'download:ILERLEME|%(progress.downloaded_bytes)s|%(progress.speed)s|%(info.format_id)s', *kaynak],
                   'indir.log', stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        inenler = {}
        for s in p.stdout:
            if s.startswith(b'ILERLEME|'):
                _, inen, hiz, b = (s.decode('utf-8', 'replace').strip().split('|') + [''] * 4)[:4]
                try:
                    inenler[b] = max(inenler.get(b, 0), float(inen))
                    is_.ilerle(sum(inenler.values()), float(hiz) if hiz not in ('NA', 'None') else None)
                except ValueError:
                    pass
        return p.wait()


def _kalite(kisa):
    return min(KALITELER, key=lambda k: abs(k - kisa))


def secenekleri_cikar(d):
    """Kaynağın gerçekten sunduğu kaliteler. Her çözünürlükte en uyumlu (H.264), yoksa en iyi biçim."""
    bicimler = d.get('formats') or []
    # X, ses kanalının codec'ini bildirmez (None); 'none' ise gerçekten ses yok demektir
    ses = [f for f in bicimler if f.get('vcodec') == 'none' and f.get('acodec') != 'none' and f.get('ext') != 'mhtml']
    ses_boy = max((f.get('filesize') or f.get('filesize_approx') or 0 for f in ses), default=0)
    en = {}
    for f in bicimler:
        w, h, kod = f.get('width'), f.get('height'), f.get('vcodec') or ''
        if not w or not h or kod == 'none' or f.get('has_drm') or f.get('ext') == 'mhtml':
            continue
        avc = kod.startswith(('avc', 'h264'))
        sdr = f.get('dynamic_range') in (None, 'SDR')
        puan = (sdr, avc, f.get('fps') or 0, bool(f.get('filesize')), f.get('tbr') or 0)
        k = _kalite(min(w, h))
        if k not in en or puan > en[k][0]:
            en[k] = (puan, f)
    liste = []
    for k in sorted(en, reverse=True):
        (sdr, avc, *_), f = en[k]
        sesli = f.get('acodec') not in (None, 'none')
        boy = f.get('filesize') or f.get('filesize_approx') or int((f.get('tbr') or 0) * 125 * (d.get('duration') or 0))
        i = f['format_id']
        if not re.fullmatch(r'[\w.+-]+', i):
            continue
        liste.append({'id': str(k), 'ad': '%dp' % k, 'w': f['width'], 'h': f['height'], 'fps': f.get('fps'), 'codec': (f.get('vcodec') or '?').split('.')[0],
                      'format': 'MP4', 'boyut': boy + (0 if sesli else ses_boy) if boy else None, 'tahmini': not f.get('filesize'), 'uyumlu': avc and sdr,
                      'bicim': i if sesli or not ses else '%s+ba[acodec^=mp4a]/%s+ba/%s' % (i, i, i)})
    if not liste and any((f.get('vcodec') or '') != 'none' for f in bicimler):
        liste = [{'id': 'eniyi', 'ad': 'En iyi mevcut', 'w': None, 'h': None, 'fps': None, 'codec': None, 'format': 'MP4', 'boyut': None,
                  'tahmini': True, 'uyumlu': True, 'bicim': 'bv*+ba/b'}]
    return liste


def kapak_al(url):
    """Kapak görselini yerel sunucu alır; sayfa dış siteye istek atmaz."""
    if not url:
        return None
    try:
        r, b = guvenli_ac(url)
        try:
            veri = r.read(2_000_001)
        finally:
            b.close()
    except (Hata, OSError, http.client.HTTPException):
        return None
    tur = 'image/jpeg' if veri[:3] == b'\xff\xd8\xff' else 'image/png' if veri[:8] == b'\x89PNG\r\n\x1a\n' else \
        'image/webp' if veri[:4] == b'RIFF' and veri[8:12] == b'WEBP' else None
    return 'data:%s;base64,%s' % (tur, base64.b64encode(veri).decode()) if tur and len(veri) <= 2_000_000 else None


class Dogrudan(Adaptor):
    kod, ad, indirilir = 'dogrudan', 'Doğrudan bağlantı', True
    aciklama = 'Herkese açık https video dosyası.'

    def uyar(self, p, alan):
        return True

    def adres(self, link):
        return link if '://' in link else 'https://' + link

    def html_mesaji(self):
        return 'Bu adres bir video dosyası değil. Doğrudan .mp4, .mov, .webm ya da .mkv dosyasına giden bir bağlantı yapıştır.'

    def ac(self, url, bas=0):
        r, b = guvenli_ac(url, bas)
        tur, boy, ad = _dosya_bilgisi(r, urlsplit(url).path)
        video = tur.startswith('video/') or (tur in ('application/octet-stream', 'binary/octet-stream', 'application/binary', '') and
                                           (ad.lower().endswith(UZANTILAR) or self.kod != 'dogrudan'))
        if not video or 'mpegurl' in tur:
            b.close()
            raise Hata(self.html_mesaji(), 'video-degil')
        if boy > AZAMI_BOYUT:
            b.close()
            raise Hata('Dosya 4 GB sınırını aşıyor.', 'boyut')
        return r, b, tur, boy, ad

    def analiz(self, link):
        url = self.adres(link.strip())
        r, b, tur, boy, ad = self.ac(url)
        b.close()
        return {'url': url, 'baslik': Path(ad).stem or 'video', 'sure': None, 'kapak': None,
                'secenekler': [{'id': 'orijinal', 'ad': 'Orijinal', 'w': None, 'h': None, 'fps': None, 'codec': None,
                                'format': (Path(ad).suffix[1:] or tur.split('/')[-1]).upper()[:8], 'boyut': boy or None, 'tahmini': False, 'uyumlu': True}]}

    def indir(self, is_, a, secenek):
        yol, inen, ilk, deneme = is_.klasor / 'indirilen', 0, time.time(), 0
        with open(yol, 'wb') as f:
            while True:
                r, b, _, boy, ad = self.ac(a['url'], inen)
                try:
                    if inen and r.status != 206:   # sunucu devam ettirmeyi desteklemiyor: baştan al
                        f.seek(0)
                        f.truncate()
                        inen = 0
                    if boy:
                        disk_kontrol(is_.klasor, boy - inen)
                        is_.toplam_bayt = boy
                    kopuk = False
                    while True:
                        try:
                            p = r.read(1 << 18)
                        except (OSError, http.client.HTTPException):
                            kopuk = True
                            break
                        if not p:
                            break
                        f.write(p)
                        inen += len(p)
                        if not is_.suruyor:
                            raise Hata('iptal')
                        if inen > AZAMI_BOYUT:
                            raise Hata('Dosya 4 GB sınırını aşıyor.', 'boyut')
                        if time.time() - ilk > AZAMI_INDIRME_SN:
                            raise Hata('İndirme çok uzun sürdü, durduruldu.', 'baglanti')
                        if not boy and inen % (1 << 26) < len(p):
                            disk_kontrol(is_.klasor)
                        is_.ilerle(inen)
                finally:
                    b.close()
                if not kopuk and (not boy or inen >= boy):
                    return yol, Path(ad).stem or a['baslik']
                deneme += 1
                if deneme > 4:
                    raise Hata('İnternet bağlantısı kesildi, indirme tamamlanamadı.', 'baglanti')
                time.sleep(deneme)   # kaldığı yerden devam eder


class Dropbox(Dogrudan):
    kod, ad, alanlar = 'dropbox', 'Dropbox', ('dropbox.com', 'dropboxusercontent.com')
    uyar = Adaptor.uyar

    def adres(self, link):
        p, _, _ = ayir(link)
        s = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if k not in ('dl', 'raw')] + [('dl', '1')]
        return urlunsplit(('https', p.netloc, p.path, urlencode(s), ''))

    def html_mesaji(self):
        return 'Dropbox dosyayı vermedi. Bağlantı tek bir videoya ait ve herkese açık olmalı.'


class Drive(Dogrudan):
    kod, ad, alanlar = 'drive', 'Google Drive', ('drive.google.com',)
    uyar = Adaptor.uyar

    def adres(self, link):
        p, _, _ = ayir(link)
        m = re.search(r'/file/d/([\w-]{10,})', p.path)
        kimlik = m.group(1) if m else parse_qs(p.query).get('id', [''])[0]
        if not re.fullmatch(r'[\w-]{10,}', kimlik):
            raise Hata('Tek bir Google Drive dosyasının paylaşım bağlantısını yapıştır. Klasör desteklenmez.', 'link')
        return 'https://drive.google.com/uc?export=download&id=' + kimlik

    def html_mesaji(self):
        return ('Google Drive dosyayı doğrudan vermedi. Dosya herkese açık olmayabilir ya da Drive büyük dosya uyarısı gösteriyor olabilir. '
                'Drive sayfasından kendin indirip "Bilgisayardan yükle" ile ekle.')


_KENDIN = 'Kendi videonsa platformun kendi indirme seçeneğini kullan.'
ADAPTORLER = [
    YtDlp('youtube', 'YouTube', ('youtube.com', 'youtu.be')),
    YtDlp('instagram', 'Instagram', ('instagram.com',)),
    YtDlp('x', 'X / Twitter', ('x.com', 'twitter.com')),
    Algilanan('tiktok', 'TikTok', ('tiktok.com',), 'Videoda Paylaş > Videoyu kaydet seçeneğini kullan.'),
    Algilanan('facebook', 'Facebook', ('facebook.com', 'fb.watch'), _KENDIN),
    Algilanan('vimeo', 'Vimeo', ('vimeo.com',), 'Sahibi izin verdiyse video sayfasındaki İndir düğmesini kullan.'),
    Algilanan('reddit', 'Reddit', ('reddit.com', 'redd.it'), _KENDIN),
    Algilanan('twitch', 'Twitch', ('twitch.tv',), 'Kendi yayınını Video Yapımcısı sayfasından indir.'),
    Algilanan('onedrive', 'OneDrive', ('onedrive.live.com', '1drv.ms', 'sharepoint.com'), 'OneDrive sayfasındaki İndir düğmesini kullan.'),
    Dropbox(), Drive(), Dogrudan(),
]


def bul(link):
    p, alan, _ = ayir(link)
    a = next(a for a in ADAPTORLER if a.uyar(p, alan))
    return a, a.etiket(p)


def liste():
    return [{'kod': a.kod, 'ad': a.ad, 'indirilir': a.indirilir, 'alanlar': list(a.alanlar), 'aciklama': a.aciklama} for a in ADAPTORLER]


_ONBELLEK, _KILIT = {}, threading.Lock()


def analiz(link):
    """Sonuç 10 dakika saklanır: aynı bağlantı tekrar tekrar sorgulanmaz."""
    a, etiket = bul(link)
    if not a.indirilir:
        return {'platform': a.kod, 'platformAd': etiket, 'indirilir': False, 'aciklama': a.aciklama}
    anahtar = (a.kod, link.strip())
    with _KILIT:
        k = _ONBELLEK.get(anahtar)
    if not k or time.time() - k[0] > 600:
        k = (time.time(), {'platform': a.kod, 'platformAd': etiket, 'indirilir': True, 'aciklama': a.aciklama, **a.analiz(link)})
        with _KILIT:
            if len(_ONBELLEK) > 50:
                _ONBELLEK.clear()
            _ONBELLEK[anahtar] = k
    return k[1]


def varsayilan(a):
    return next((s for s in a['secenekler'] if s['uyumlu']), a['secenekler'][0])


def secenek_bul(a, kimlik):
    if kimlik is None:
        return varsayilan(a)
    s = next((s for s in a['secenekler'] if s['id'] == kimlik), None)
    if not s:
        raise Hata('Bu kalite kaynakta yok.', 'link')
    return s


def adaptor(kod):
    return next(a for a in ADAPTORLER if a.kod == kod)
