"""Çalıştır: python3 -m unittest discover -s testler"""
import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sunucu

# yt-dlp yerine geçen betik: gerçek komutun çıktısını taklit eder, ağa çıkmaz.
SAHTE = '''#!%s
import os, sys, time
a = sys.argv[1:]
klasor = a[a.index("-P") + 1]
link = a[-1]
if "HATAHATAHAT" in link:
    print("ERROR: [youtube] x: Private video. Sign in if you've been granted access", file=sys.stderr); sys.exit(1)
print("ILERLEME|50|100|NA|a", flush=True)
if "BEKLEBEKLEB" in link: time.sleep(60)
if "CANLICANLIC" in link: sys.exit(0)
print("ILERLEME|100|100|NA|a", flush=True)
uz = "mp3" if "-x" in a else "mp4"
open(os.path.join(klasor, "Çok güzel şarkı." + uz), "wb").write(b"icerik")
''' % sys.executable


class LinkTesti(unittest.TestCase):
    def test_gecerli(self):
        yt = 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'
        for link in ('https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=PL1&t=3', 'https://youtu.be/dQw4w9WgXcQ?si=x',
                     'https://youtube.com/shorts/dQw4w9WgXcQ', ' m.youtube.com/watch?v=dQw4w9WgXcQ ',
                     'https://music.youtube.com/watch?v=dQw4w9WgXcQ'):
            self.assertEqual(sunucu.link_coz(link), yt, link)
        for link in ('https://www.instagram.com/reel/AbC_d-1/?igsh=x', 'https://instagram.com/kisi/reel/AbC_d-1/',
                     'https://www.instagram.com/p/AbC_d-1/'):
            self.assertEqual(sunucu.link_coz(link), 'https://www.instagram.com/p/AbC_d-1/', link)

    def test_gecersiz(self):
        for link in ('', '--exec=rm', 'https://example.com/watch?v=dQw4w9WgXcQ', 'file:///etc/passwd',
                     'https://youtube.com.kotu.com/watch?v=dQw4w9WgXcQ', 'https://youtube.com@kotu.com/watch?v=dQw4w9WgXcQ',
                     'https://www.youtube.com/playlist?list=PL1', 'https://www.youtube.com/@kanal',
                     'https://www.instagram.com/kisi/', 'http://[bozuk', None, 5):
            with self.assertRaises(ValueError, msg=repr(link)):
                sunucu.link_coz(link)


class ApiTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gecici = tempfile.TemporaryDirectory()
        betik = Path(cls.gecici.name) / 'yt-dlp'
        betik.write_text(SAHTE, encoding='utf-8')
        betik.chmod(betik.stat().st_mode | stat.S_IEXEC)
        cls.eski = sunucu.arac_yolu
        sunucu.arac_yolu = lambda ad: str(betik)
        cls.srv = sunucu.sunucu_kur(0)
        cls.kok = 'http://127.0.0.1:%d' % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        sunucu.temizle()
        sunucu.arac_yolu = cls.eski
        cls.gecici.cleanup()

    def istek(self, yol, veri=None, basliklar=None):
        b = {'Content-Type': 'application/json', 'Origin': self.kok}
        b.update(basliklar or {})
        govde = None if veri is None else json.dumps(veri).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.kok + yol, data=govde, headers=b), timeout=10) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.headers, e.read()

    def baslat(self, kimlik, tur='mp4', kalite=1080):
        kod, _, g = self.istek('/api/indir', {'url': 'https://youtu.be/' + kimlik, 'tur': tur, 'kalite': kalite})
        self.assertEqual(kod, 200, g)
        return json.loads(g)['id']

    def bekle(self, no, kosul=lambda d: d['durum'] not in ('iniyor', 'isleniyor')):
        for _ in range(200):
            d = json.loads(self.istek('/api/indir/' + no)[2])
            if kosul(d):
                return d
            time.sleep(0.03)
        self.fail('zaman aşımı: %r' % d)

    def test_site_ve_durum(self):
        self.assertIn(b'Kurgu', self.istek('/index.html')[2])
        self.assertEqual(self.istek('/index.html')[1]['Cache-Control'], 'no-cache')
        self.assertEqual(json.loads(self.istek('/api/durum')[2])['eksik'], [])

    def test_eksik_arac(self):
        onceki, sunucu.arac_yolu = sunucu.arac_yolu, lambda ad: None
        try:
            self.assertEqual(json.loads(self.istek('/api/durum')[2])['eksik'], ['yt-dlp', 'ffmpeg'])
            self.assertEqual(self.istek('/api/indir', {'url': 'https://youtu.be/dQw4w9WgXcQ', 'tur': 'mp4', 'kalite': 720})[0], 503)
        finally:
            sunucu.arac_yolu = onceki

    def test_indirme(self):
        for tur in ('mp4', 'mp3'):
            no = self.baslat('dQw4w9WgXcQ', tur)
            d = self.bekle(no)
            self.assertEqual((d['durum'], d['yuzde'], d['ad']), ('bitti', 100, 'Çok güzel şarkı.' + tur))
            kod, b, g = self.istek('/api/indir/%s/dosya' % no)
            self.assertEqual((kod, g), (200, b'icerik'))
            self.assertIn("filename*=UTF-8''%C3%87ok", b['Content-Disposition'])

    def test_hata_ve_canli(self):
        d = self.bekle(self.baslat('HATAHATAHAT'))
        self.assertEqual(d['durum'], 'hata')
        self.assertIn('gizli', d['hata'])
        self.assertEqual(self.bekle(self.baslat('CANLICANLIC'))['durum'], 'hata')

    def test_tek_is_ve_iptal(self):
        no = self.baslat('BEKLEBEKLEB')
        self.bekle(no, lambda d: d['yuzde'] > 0)
        klasor, parcacik = sunucu.ISLER[no].klasor, sunucu.ISLER[no].is_parcacigi
        self.assertEqual(self.istek('/api/indir', {'url': 'https://youtu.be/dQw4w9WgXcQ', 'tur': 'mp3', 'kalite': 720})[0], 409)
        self.assertEqual(self.istek('/api/indir/%s/dosya' % no)[0], 409)
        self.istek('/api/indir/%s/iptal' % no, {})
        self.assertEqual(self.bekle(no)['durum'], 'iptal')
        parcacik.join(5)
        self.assertFalse(os.path.exists(klasor))

    def test_kotu_istekler(self):
        iyi = {'url': 'https://youtu.be/dQw4w9WgXcQ', 'tur': 'mp4', 'kalite': 720}
        self.assertEqual(self.istek('/api/indir', iyi, {'Origin': 'https://kotu.com'})[0], 403)
        self.assertEqual(self.istek('/api/durum', None, {'Host': 'kotu.com'})[0], 403)
        self.assertEqual(self.istek('/api/indir', iyi, {'Content-Type': 'text/plain'})[0], 415)
        for bozuk in ({**iyi, 'tur': 'exe'}, {**iyi, 'kalite': '1080;x'}, {**iyi, 'url': 'x'}, [], 5):
            self.assertEqual(self.istek('/api/indir', bozuk)[0], 400, bozuk)
        self.assertEqual(self.istek('/api/indir/yok')[0], 404)


if __name__ == '__main__':
    unittest.main()
