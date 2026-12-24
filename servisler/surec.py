"""Bütün işlerin ortak tabanı: durum, alt süreçler, iptal, geçici klasör."""
import os
import re
import secrets
import shutil
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

BOS_ALAN = 2 * 1024 ** 3
CALISAN = ('aktariliyor', 'analiz', 'iyilestiriliyor', 'disaaktariliyor')


class Hata(Exception):
    """Kullanıcıya gösterilebilen Türkçe hata. kod: arayüz ve testler için sabit ad."""
    def __init__(self, mesaj, kod='gecersiz', durum=400):
        super().__init__(mesaj)
        self.kod, self.durum = kod, durum


def arac_yolu(ad):
    return shutil.which(ad)


def arac(ad):
    y = arac_yolu(ad)
    if not y:
        raise Hata('Eksik program: %s. Kurup siteyi yeniden başlat.' % ad, 'arac-yok', 503)
    return y


def disk_kontrol(yol, gereken=0):
    if shutil.disk_usage(yol).free < gereken + BOS_ALAN:
        raise Hata('Diskte yeterli yer yok. En az %.1f GB boş alan gerekir.' % ((gereken + BOS_ALAN) / 1024 ** 3), 'disk')


def govde(ad):
    """Dosya adının uzantısız hâli; başlıktaki nokta ("Bölüm 1.5") uzantı sayılmaz."""
    return re.sub(r'\.(mp4|mov|m4v|webm|mkv|avi|flv|ts)$', '', ad, flags=re.I)[:80] or 'video'


class Is:
    TUR = ''
    SERIT = 'agir'

    def __init__(self, ad=''):
        self.id = secrets.token_urlsafe(16)
        self.ad, self.olusma = ad, time.time()
        self.kilit = threading.RLock()
        self.indirildi = False
        self.eco = False
        self.sifirla()

    def sifirla(self):
        self.durum, self.hata, self.kod = 'bekliyor', '', ''
        self.kare, self.toplam = 0, None
        self.basladi = self.bitti = None
        self.klasor = self.cikti = None
        self.surecler = []
        self.son = time.time()

    @property
    def suruyor(self):
        return self.durum in CALISAN

    @property
    def canli(self):
        return self.suruyor or self.durum == 'bekliyor'

    def medyalar(self):
        return []

    def asama(self, durum):
        with self.kilit:
            if self.durum == 'iptal':
                raise Hata('iptal')
            self.durum = durum

    def ac(self, komut, gunluk, **k):
        if self.eco and os.name != 'nt':
            komut = ['nice', '-n', '15'] + komut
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
                if os.name == 'nt':
                    subprocess.run(['taskkill', '/F', '/T', '/PID', str(p.pid)], capture_output=True)
                else:
                    try:
                        os.killpg(p.pid, signal.SIGKILL)   # alt süreçlerin çocukları da kapansın
                    except (ProcessLookupError, PermissionError):
                        p.kill()

    def iptal(self):
        with self.kilit:
            if self.canli:
                self.durum, self.bitti = 'iptal', time.time()
            self.oldur()

    def gunluk(self, ad):
        try:
            return (self.klasor / ad).read_text(encoding='utf-8', errors='replace')[-4000:]
        except OSError:
            return ''

    def son_satir(self, ad, yedek='bilinmeyen hata'):
        s = (self.gunluk(ad).strip().splitlines() or [yedek])[-1]
        return s.replace(str(self.klasor), '').replace(str(Path.home()), '~')[:200]

    def ffmpeg(self, komut, gunluk):
        """FFmpeg çalıştırır, gerçek kare sayısını -progress çıktısından okur. Yalnız ses işinde sayaç saniyedir."""
        p = self.ac([arac('ffmpeg'), '-v', 'error', '-y', '-nostdin', '-progress', 'pipe:1'] + komut, gunluk,
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
        for s in p.stdout:
            if s.startswith(b'frame='):
                self.kare = int(s[6:].strip() or 0)
            elif self.TUR == 'mp3' and s.startswith(b'out_time_us=') and s[12:].strip().isdigit():
                self.kare = int(s[12:]) // 1000000
        if p.wait():
            raise Hata('Video işlenemedi: ' + self.son_satir(gunluk), 'islem')

    def isle(self):
        raise NotImplementedError

    def calistir(self):
        try:
            with self.kilit:
                if self.durum != 'bekliyor':
                    return
                self.durum = 'analiz'
                self.basladi = time.time()
                self.klasor = Path(tempfile.mkdtemp(prefix='kurgu-is-'))
            disk_kontrol(self.klasor)
            self.isle()
            with self.kilit:
                if self.suruyor:
                    self.durum, self.bitti, self.son = 'bitti', time.time(), time.time()
        except Exception as e:  # iş parçacığında kaybolmasın, kullanıcıya görünsün
            with self.kilit:
                if self.suruyor:
                    self.hata = str(e) if isinstance(e, Hata) else 'Beklenmeyen hata: %s' % type(e).__name__
                    self.kod = e.kod if isinstance(e, Hata) else 'beklenmeyen'
                    self.durum, self.bitti, self.son = 'hata', time.time(), time.time()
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
            self.surecler = []
            if self.durum != 'bitti' and self.klasor:
                shutil.rmtree(self.klasor, ignore_errors=True)

    def sil(self):
        self.iptal()
        if self.klasor and not self.surecler:
            shutil.rmtree(self.klasor, ignore_errors=True)

    def ek(self):
        return {}

    def ozet(self):
        gecen = ((self.bitti or time.time()) - self.basladi) if self.basladi else 0
        hiz = self.kare / gecen if gecen else 0
        toplam = max(self.toplam, self.kare) if self.toplam else None
        kalan = round((toplam - self.kare) / hiz) if hiz and toplam and self.suruyor else None
        boyut = 0
        if self.durum == 'bitti' and self.cikti:
            try:
                boyut = self.cikti.stat().st_size
            except OSError:
                pass
        return {'id': self.id, 'tur': self.TUR, 'ad': self.ad, 'durum': self.durum, 'hata': self.hata, 'kod': self.kod, 'kare': self.kare,
                'toplam': toplam, 'gecen': round(gecen, 1), 'hiz': round(hiz, 3), 'kalan': kalan, 'boyut': boyut, 'olusma': self.olusma, **self.ek()}
