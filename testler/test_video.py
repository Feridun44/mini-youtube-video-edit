"""Gerçek FFmpeg, sahte Real-ESRGAN ile. Çalıştır: python3 -m unittest discover -s testler"""
import http.client
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import sunucu
from servisler import disaaktar, isler, kalite, kaynaklar, medya
from servisler.surec import Hata

# Real-ESRGAN'ın komut satırını taklit eder: büyütmeyi FFmpeg yapar, KIP ile hata senaryoları açılır.
SAHTE = '''#!%s
import os, subprocess, sys, time
a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
kip = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "kip")).read()
if kip == "bekle": time.sleep(60)
if kip == "bellek" or (kip == "karo" and a["-t"] != "64"):
    print("vkAllocateMemory failed -2", file=sys.stderr); sys.exit(0)
if kip == "bozuk": print("model yok", file=sys.stderr); sys.exit(1)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", os.path.join(a["-i"], "%%06d.ppm"), "-vf", "scale=iw*%%s:ih*%%s" %% (a["-s"], a["-s"]),
                "-start_number", "0", os.path.join(a["-o"], "%%06d.png")], check=True)
''' % sys.executable
FFMPEG = shutil.which('ffmpeg')


def uret(yol, *arg):
    subprocess.run([FFMPEG, '-v', 'error', '-y', *arg, str(yol)], check=True)
    return yol


def akis(yol):
    r = subprocess.run(['ffprobe', '-v', 'error', '-count_frames', '-show_streams', '-of', 'json', str(yol)], capture_output=True, check=True)
    s = json.loads(r.stdout)['streams']
    return next(x for x in s if x['codec_type'] == 'video'), next((x for x in s if x['codec_type'] == 'audio'), None)


def ayar(**k):
    f = k.pop('filtre', {})
    return {**{'model': 'hizli', 'cozunurluk': '2x', 'cikti': 'standart', 'ai': 100}, **k, 'filtre': f}


class HesapTesti(unittest.TestCase):
    def boyut(self, w, h, coz, ozel=1080):
        return kalite.cikti_boyutu(w, h, kalite.ayar_dogrula(ayar(cozunurluk=coz, ozel=ozel)))

    def test_boyut(self):
        for w, h, coz, bek in ((640, 360, '1080p', (1920, 1080)), (480, 854, '1080p', (1080, 1920)), (480, 480, '1080p', (1080, 1080)),
                               (640, 480, '1080p', (1440, 1080)), (1280, 720, '2160p', (3840, 2160)), (426, 240, '4x', (1704, 960)),
                               (1920, 1080, '4x', (3840, 2160)), (300, 200, 'orijinal', (300, 200))):
            c = self.boyut(w, h, coz)
            self.assertLessEqual(abs(c[0] - bek[0]) + abs(c[1] - bek[1]), 4, (w, h, coz, c))
            self.assertEqual((c[0] % 2, c[1] % 2), (0, 0))
        self.assertEqual(self.boyut(640, 360, 'ozel', 540), (960, 540))

    def test_ayar_reddi(self):
        for bozuk in (None, {}, ayar(model='x'), ayar(cozunurluk='9000p'), ayar(cikti='x'), ayar(ai='100'), ayar(ai=float('nan')),
                      ayar(cikti='ozel', crf=99), ayar(cozunurluk='ozel', ozel=99999), ayar(filtre={'yuz': 50}),
                      ayar(filtre={'renk': '5,drawtext'}), ayar(filtre={'renk': 101})):
            with self.assertRaises(Hata, msg=repr(bozuk)):
                kalite.ayar_dogrula(bozuk)

    def test_profiller_gecerli_ve_ilimli(self):
        for ad, p in kalite.PROFILLER.items():
            kalite.ayar_dogrula(p['ayar'])
            self.assertLessEqual(max(p['ayar']['filtre'].values()), 60, ad)
        self.assertEqual(kalite.PROFILLER['oyun']['ayar']['filtre']['gurultu'], 0)


class Ortam(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = Path(tempfile.mkdtemp())
        (cls.g / 'models').mkdir()
        for m in kalite.MODELLER.values():
            if m['dosya']:
                (cls.g / 'models' / (m['dosya'] + '.bin')).touch()
        betik = cls.g / 'esrgan'
        betik.write_text(SAHTE)
        betik.chmod(betik.stat().st_mode | stat.S_IEXEC)
        os.environ['KURGU_REALESRGAN'] = str(betik)
        cls.sesli = uret(cls.g / 'sesli.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=30000/1001:d=1.6', '-f', 'lavfi', '-i', 'sine=d=1.6',
                         '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-c:a', 'aac')
        cls.srv = sunucu.sunucu_kur(0)
        cls.kok = 'http://127.0.0.1:%d' % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.cerez = cls.oturum_ac()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        sunucu.temizle()
        del os.environ['KURGU_REALESRGAN']
        shutil.rmtree(cls.g)

    @classmethod
    def oturum_ac(cls):
        with urllib.request.urlopen(cls.kok + '/') as r:
            c = r.headers['Set-Cookie']
        assert 'HttpOnly' in c and 'SameSite=Strict' in c
        return c.split(';')[0]

    def setUp(self):
        self.kip('')

    def kip(self, k):
        (self.g / 'kip').write_text(k)

    def istek(self, yol, veri=None, tur='application/json', metot=None, **b):
        h = {'Origin': self.kok, 'Content-Type': tur, 'Cookie': self.cerez, **b}
        if veri is not None and not isinstance(veri, bytes):
            veri = json.dumps(veri).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.kok + '/api/' + yol, data=veri, headers=h, method=metot), timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def yukle(self, yol):
        kod, g = self.istek('media/upload', Path(yol).read_bytes(), 'application/octet-stream', **{'X-Ad': 'Vide%C3%B6.mp4'})
        self.assertEqual(kod, 200, g)
        return json.loads(g)

    def json(self, yol, veri=None, metot=None):
        kod, g = self.istek(yol, veri, metot=metot)
        self.assertEqual(kod, 200, g)
        return json.loads(g)

    def isle(self, yol, bekle=True, onizleme=None, **a):
        v = self.yukle(yol)
        no = self.json('video/' + ('preview' if onizleme else 'enhance'), {'medya': v['id'], 'ayar': ayar(**a), **(onizleme or {})})['id']
        return self.son(no) if bekle else no

    def donustur(self, yol, **a):
        v = self.yukle(yol)
        return self.son(self.json('video/export', {'medya': v['id'], 'kalite': 'standart', 'onayar': 'hizli', **a})['id'])

    def is_(self, no):
        return next(i for i in isler.ISLER if i.id == no)

    def son(self, no):
        for _ in range(900):
            d = self.json('jobs/' + no)
            if d['durum'] in ('bitti', 'hata', 'iptal'):
                return d
            time.sleep(0.05)
        self.fail('zaman aşımı')

    def cikti(self, d, son='download'):
        self.assertEqual(d['durum'], 'bitti', d['hata'])
        y = self.g / 'cikti.mp4'
        y.write_bytes(self.istek('jobs/%s/%s' % (d['id'], son))[1])
        return akis(y)


@unittest.skipUnless(FFMPEG, 'FFmpeg yok')
class MotorTesti(Ortam):
    def test_kare_ses_ve_sure_korunur(self):
        kv, ks = akis(self.sesli)
        tum = {k: 40 for k in kalite.FILTRELER}
        for a in ({}, {'ai': 70, 'filtre': tum}, {'model': 'yok', 'filtre': tum}):
            v, s = self.cikti(self.isle(self.sesli, **a))
            self.assertEqual((v['width'], v['height'], v['nb_read_frames'], v['avg_frame_rate']), (320, 180, kv['nb_read_frames'], '30000/1001'), a)
            self.assertEqual((v['color_space'], v['color_range'], v['pix_fmt']), ('bt709', 'tv', 'yuv420p'))
            self.assertEqual((s['codec_name'], s['nb_read_frames']), ('aac', ks['nb_read_frames']))
            self.assertAlmostEqual(float(v['duration']), float(kv['duration']), delta=0.05)

    def test_renk_degismez(self):
        """AI adımı renk değiştirmediğinde çıktının ortalama rengi kaynakla aynı kalmalı."""
        y = uret(self.g / 'renk.mp4', '-f', 'lavfi', '-i', 'color=0xC04020:s=160x90:r=10:d=1', '-vf', 'scale=out_color_matrix=bt709,format=yuv420p',
                 '-c:v', 'libx264', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709')
        for a in ({}, {'ai': 50}, {'model': 'yok'}):
            self.cikti(self.isle(y, **a))
            px = subprocess.run([FFMPEG, '-v', 'error', '-i', str(self.g / 'cikti.mp4'), '-frames:v', '1', '-vf', 'scale=1:1:in_color_matrix=bt709',
                                 '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
            for x, bek in zip(px, (0xC0, 0x40, 0x20)):
                self.assertLessEqual(abs(x - bek), 4, (a, list(px)))

    def test_ses_yok_dikey_donuk_ve_pcm(self):
        sessiz = uret(self.g / 'dikey.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=90x160:r=10:d=1', '-pix_fmt', 'yuv420p')
        v, s = self.cikti(self.isle(sessiz))
        self.assertEqual((v['width'], v['height'], s), (180, 320, None))
        donuk = self.g / 'donuk.mp4'
        subprocess.run([FFMPEG, '-v', 'error', '-y', '-display_rotation', '90', '-i', str(self.sesli), '-c', 'copy', str(donuk)], check=True)
        v, _ = self.cikti(self.isle(donuk))
        self.assertEqual((v['width'], v['height']), (180, 320))
        pcm = uret(self.g / 'pcm.mov', '-i', str(self.sesli), '-c:v', 'copy', '-c:a', 'pcm_s16le')
        self.assertEqual(self.cikti(self.isle(pcm))[1]['codec_name'], 'aac')

    def test_hdr_sdr_olur(self):
        y = uret(self.g / 'hdr.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=10:d=1', '-vf', 'format=yuv420p10le', '-c:v', 'libx265', '-x265-params',
                 'log-level=none:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc')
        self.assertTrue(self.yukle(y)['bilgi']['hdr'])
        self.assertEqual(self.cikti(self.isle(y))[0]['color_transfer'], 'bt709')

    def test_onizleme(self):
        for sure, kare in ((1, 30), (0, 1)):
            d = self.isle(self.sesli, onizleme={'bas': 0.5, 'sure': sure}, ai=80, filtre={'gurultu': 20})
            v, _ = self.cikti(d)
            o, _ = self.cikti(d, 'once')
            self.assertLessEqual(abs(int(v['nb_read_frames']) - kare), 1)
            self.assertEqual(v['nb_read_frames'], o['nb_read_frames'])
            self.assertEqual((v['width'], o['width']), (320, 160))

    def test_iptal_yeniden_dene_ve_temizlik(self):
        self.kip('bekle')
        no = self.isle(self.sesli, bekle=False)
        i = self.is_(no)
        bekleyen = self.isle(self.sesli, bekle=False)
        time.sleep(0.6)
        klasor = i.klasor
        self.assertEqual(i.durum, 'iyilestiriliyor')
        self.assertEqual(self.json('jobs/' + bekleyen)['durum'], 'bekliyor')   # ağır işler sırayla
        self.assertEqual(self.istek('media/' + i.medya['id'], metot='DELETE')[0], 409)
        self.json('jobs/%s/cancel' % bekleyen, {})
        self.json('jobs/%s/cancel' % no, {})
        self.kip('')
        self.json('jobs/%s/retry' % no, {})
        self.assertFalse(klasor.exists())
        self.assertEqual(self.son(no)['durum'], 'bitti')
        self.assertEqual(self.istek('jobs/%s/retry' % no, {})[0], 409)
        self.assertEqual(self.json('jobs/' + bekleyen)['durum'], 'iptal')
        self.assertTrue(i.medya['yol'].exists())
        son = i.klasor
        self.json('jobs/' + no, metot='DELETE')
        self.assertFalse(son.exists())

    def test_sira_degisir(self):
        self.kip('bekle')
        a, b, c = (self.isle(self.sesli, bekle=False) for _ in range(3))
        time.sleep(0.3)
        self.json('jobs/%s/move' % c, {'yon': -1})
        self.assertEqual([i['id'] for i in self.json('jobs') if i['durum'] == 'bekliyor'], [c, b])
        self.json('jobs/cancel', {})
        self.assertFalse([i for i in self.json('jobs') if i['id'] in (a, b, c) and i['durum'] != 'iptal'])

    def test_yenileme_oturumu_korur(self):
        with urllib.request.urlopen(self.kok + '/') as r:
            self.assertIn('Path=/;', r.headers['Set-Cookie'])
        with urllib.request.urlopen(urllib.request.Request(self.kok + '/', headers={'Cookie': self.cerez})) as r:
            self.assertIsNone(r.headers['Set-Cookie'])
        ad = self.cerez.split('=')[0]
        self.assertEqual(self.istek('jobs', Cookie='%s=eski; %s' % (ad, self.cerez))[0], 200)

    def test_baska_oturum_erisemez(self):
        d = self.isle(self.sesli, model='yok')
        benim = self.cerez
        try:
            for c, kod in ((self.oturum_ac(), 404), (benim[:-3] + 'xyz', 401), ('', 401)):
                self.cerez = c
                self.assertEqual(self.istek('jobs/%s/download' % d['id'])[0], kod)
                self.assertEqual(self.istek('media/%s/dosya' % d['medya'])[0], kod)
                self.assertEqual(self.istek('media/' + d['medya'], metot='DELETE')[0], kod)
                self.assertEqual(self.istek('video/analyze', {'medya': d['medya']})[0], kod)
        finally:
            type(self).cerez = benim
            self.__dict__.pop('cerez', None)

    def test_sure_dolumu(self):
        d = self.isle(self.sesli, model='yok')
        i, m = self.is_(d['id']), medya.MEDYA[d['medya']]
        isler.supur(time.time() + medya.OMUR - 60)
        self.assertTrue(m['yol'].exists())
        isler.supur(time.time() + medya.OMUR + 60)
        self.assertFalse(m['yol'].parent.exists())
        self.assertTrue(i.cikti.exists())              # indirilmemiş sonuç daha uzun saklanır
        self.istek('jobs/%s/download' % d['id'])
        for _ in range(100):        # işaret, son bayt gittikten hemen sonra konur
            if i.indirildi:
                break
            time.sleep(0.02)
        isler.supur(time.time() + medya.OMUR + 60)
        self.assertFalse(i.klasor.exists())

    def test_range_ve_sonucu_medya_yap(self):
        v = self.yukle(self.sesli)
        ham = self.sesli.read_bytes()
        for r, bek in (('bytes=10-19', ham[10:20]), ('bytes=-5', ham[-5:]), ('bytes=100-', ham[100:])):
            self.assertEqual(self.istek('media/%s/dosya' % v['id'], Range=r), (206, bek))
        self.assertEqual(self.istek('media/%s/dosya' % v['id'], Range='bytes=99999999-')[0], 416)
        self.assertEqual(self.istek('media/%s/kapak' % v['id'])[1][:3], b'\xff\xd8\xff')
        d = self.isle(self.sesli, model='yok')
        y = self.json('jobs/%s/media' % d['id'], {})
        self.assertEqual((y['bilgi']['w'], y['id']), (320, self.json('jobs/%s/media' % d['id'], {})['id']))

    def test_bellek_ve_model_hatasi(self):
        self.kip('karo')
        d = self.isle(self.sesli)
        self.assertEqual((d['durum'], self.is_(d['id']).karo), ('bitti', 64))
        self.kip('bellek')
        self.assertIn('Bellek', self.isle(self.sesli)['hata'])
        self.kip('bozuk')
        self.assertIn('model yok', self.isle(self.sesli)['hata'])

    def test_kotu_dosyalar(self):
        liste = b'#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:///etc/passwd\n'
        ses = uret(self.g / 's.m4a', '-f', 'lavfi', '-i', 'sine=d=1').read_bytes()
        once = set(medya.MEDYA)
        for g in (b'video degil', liste, ses, b"ffconcat version 1.0\nfile '/etc/passwd'\n"):
            kod, y = self.istek('media/upload', g, 'application/octet-stream')
            self.assertEqual(kod, 400, y)
        self.assertEqual(set(medya.MEDYA), once)
        self.assertEqual(self.istek('media/upload', b'x', 'text/plain')[0], 415)
        self.assertEqual(self.istek('media/upload', b'x', 'application/octet-stream', Origin='https://kotu.com')[0], 403)

    def test_analiz_farki_gorur(self):
        tem = uret(self.g / 't.mp4', '-f', 'lavfi', '-i', 'mandelbrot=s=640x360:r=10:start_scale=0.5', '-t', '2', '-crf', '8', '-pix_fmt', 'yuv420p')
        blur = uret(self.g / 'b.mp4', '-i', str(tem), '-vf', 'gblur=5', '-crf', '8')
        gur = uret(self.g / 'n.mp4', '-i', str(tem), '-vf', 'noise=alls=30:allf=t', '-crf', '8')
        sik = uret(self.g / 'x.mp4', '-i', str(tem), '-c:v', 'mpeg4', '-q:v', '31')
        t, b, n, x = (self.json('video/analyze', {'medya': self.yukle(y)['id']})['puan'] for y in (tem, blur, gur, sik))
        self.assertGreater(b['bulaniklik'], t['bulaniklik'] + 10)
        self.assertGreater(n['gurultu'], t['gurultu'] + 20)
        self.assertGreater(x['sikistirma'], t['sikistirma'] + 10)


@unittest.skipUnless(FFMPEG and sys.platform == 'darwin', 'FFmpeg yok ya da Mac değil')
class SarsintiTesti(Ortam):
    """NAFNet yerine renkleri ters çeviren program: karelerin ondan geçtiği çıktıdan anlaşılır."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        (cls.g / 'NAFNet_REDS.mlmodelc').mkdir()
        p = cls.g / 'netlestir'
        p.write_text("""#!%s
import os, sys, time
boy = int(sys.argv[1]) * int(sys.argv[2]) * 3
kip = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'kip')).read()
ters = bytes(range(255, -1, -1))
n = 0
while True:
    k = sys.stdin.buffer.read(boy)
    if not k: break
    if kip == 'net-bekle': time.sleep(60)
    if kip == 'net-bozuk' and n == 5: sys.exit('ag hatasi')
    sys.stdout.buffer.write(k.translate(ters)); n += 1
""" % sys.executable)
        p.chmod(0o755)
        cls.eski = os.environ.get('KURGU_NAFNET')
        os.environ['KURGU_NAFNET'] = str(cls.g)
        cls.renkli = uret(cls.g / 'renkli.mp4', '-f', 'lavfi', '-i', 'color=0x204060:s=160x90:r=30:d=1', '-f', 'lavfi', '-i', 'sine=d=1',
                          '-vf', 'scale=out_color_matrix=bt709,format=yuv420p', '-colorspace', 'bt709', '-c:v', 'libx264', '-c:a', 'aac')

    @classmethod
    def tearDownClass(cls):
        os.environ.pop('KURGU_NAFNET') if cls.eski is None else os.environ.update(KURGU_NAFNET=cls.eski)
        super().tearDownClass()

    def test_kareler_gecer(self):
        """Her model ayarında çalışır, kare ve ses korunur; AI gücü düşük olsa da orijinal geri karışmaz."""
        for a, boy in (({}, 320), ({'ai': 40}, 320), ({'model': 'yok', 'cozunurluk': 'orijinal'}, 160), ({'onizleme': {'bas': 0, 'sure': 0}}, 320)):
            d = self.isle(self.renkli, sarsinti=True, **a)
            v, s = self.cikti(d)
            tek = 'onizleme' in a
            self.assertEqual((v['width'], int(v['nb_read_frames']), bool(s), d['sarsinti']), (boy, 1 if tek else 30, not tek, True), a)
            px = subprocess.run([FFMPEG, '-v', 'error', '-i', str(self.g / 'cikti.mp4'), '-frames:v', '1', '-vf', 'scale=1:1:in_color_matrix=bt709',
                                 '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
            for x, bek in zip(px, (0xDF, 0xBF, 0x9F)):
                self.assertLessEqual(abs(x - bek), 5, (a, list(px)))
        self.assertFalse(self.isle(self.renkli)['sarsinti'])

    def test_hata_ve_iptal(self):
        self.kip('net-bozuk')
        d = self.isle(self.renkli, sarsinti=True)
        self.assertEqual((d['durum'], 'ag hatasi' in d['hata']), ('hata', True), d)
        self.kip('net-bekle')
        no = self.isle(self.renkli, bekle=False, sarsinti=True)
        time.sleep(0.6)
        surecler = list(self.is_(no).surecler)
        self.json('jobs/%s/cancel' % no, {})
        self.assertEqual(self.son(no)['durum'], 'iptal')
        for p in surecler:
            p.wait(5)

    def test_kurulu_degilse(self):
        v = self.yukle(self.renkli)
        self.assertTrue(self.json('bilgi')['sarsinti']['var'])
        self.assertEqual(self.istek('video/enhance', {'medya': v['id'], 'ayar': ayar(sarsinti='evet')})[0], 400)
        with mock.patch.dict(os.environ, KURGU_NAFNET='/yok'):
            self.assertFalse(self.json('bilgi')['sarsinti']['var'])
            kod, g = self.istek('video/enhance', {'medya': v['id'], 'ayar': ayar(sarsinti=True)})
            self.assertEqual((kod, json.loads(g)['kod']), (503, 'model-yok'))


@unittest.skipUnless(FFMPEG, 'FFmpeg yok')
class KesTesti(Ortam):
    def test_bolumler_hiz_ve_ses(self):
        v, s = self.cikti(self.donustur(self.sesli, bolumler=[[0.2, 0.7], [1.0, 1.5]]))
        self.assertEqual(int(v['nb_read_frames']), 30)
        self.assertLess(abs(float(v['duration']) - float(s['duration'])), 0.06)
        for hiz, sure in ((2, 0.8), (0.25, 6.4)):
            v, s = self.cikti(self.donustur(self.sesli, hiz=hiz))
            self.assertAlmostEqual(float(v['duration']), sure, delta=0.12)
            self.assertAlmostEqual(float(s['duration']), sure, delta=0.12)
        self.assertIsNone(self.cikti(self.donustur(self.sesli, sessiz=True))[1])

    def test_kare_hassas_kesim(self):
        """Her karenin parlaklığı sıra numarasıdır: kesim istenen kareden başlamalı."""
        y = uret(self.g / 'sayac.mp4', '-f', 'lavfi', '-i', 'color=black:s=64x64:r=10:d=4', '-vf', "geq=lum='20+5*N':cb=128:cr=128", '-pix_fmt', 'yuv420p', '-g', '25', '-crf', '5')
        self.cikti(self.donustur(y, bolumler=[[1.7, 2.0], [0.3, 0.5]], kalite='azami'))
        px = subprocess.run([FFMPEG, '-v', 'error', '-i', str(self.g / 'cikti.mp4'), '-vf', 'extractplanes=y,scale=1:1', '-f', 'rawvideo', '-'], capture_output=True).stdout
        self.assertEqual([round((x - 20) / 5) for x in px], [17, 18, 19, 3, 4])

    def test_kadraj(self):
        for a, bek in (({'oran': '9:16', 'kadraj': 'sigdir', 'boyut': 180}, (180, 320)), ({'oran': '9:16', 'kadraj': 'doldur'}, (50, 90)),
                       ({'oran': '1:1', 'kadraj': 'bulanik'}, (160, 160)), ({'don': 90, 'aynaY': True}, (90, 160)),
                       ({'kirp': {'sol': 25, 'sag': 25}, 'bant': {'ust': 10, 'alt': 10}}, (80, 90)), ({'oran': 'ozel', 'oranW': 2, 'oranH': 1}, (180, 90))):
            v, _ = self.cikti(self.donustur(self.sesli, **a))
            self.assertLessEqual(abs(v['width'] - bek[0]) + abs(v['height'] - bek[1]), 2, (a, v['width'], v['height']))

    def test_bicimler_ve_kopya(self):
        d = disaaktar.destek()
        for kap, codecler in d['kaplar'].items():
            for c in codecler:
                v, s = self.cikti(self.donustur(self.sesli, kap=kap, codec=c, bolumler=[[0, 0.5]]))
                self.assertEqual((v['codec_name'], s['codec_name']), ({'h265': 'hevc'}.get(c, c), 'opus' if kap == 'webm' else 'aac'), kap)
        v, _ = self.cikti(self.donustur(self.sesli, kalite='bitrate', bitrate=500, fps=15))
        self.assertEqual(v['avg_frame_rate'], '15/1')
        r = self.donustur(self.sesli, kap='mkv', kopya=True)
        self.assertFalse(r['yenidenKodlama'])
        self.cikti(r)
        md5 = lambda y: subprocess.run([FFMPEG, '-v', 'error', '-i', str(y), '-map', '0:v', '-f', 'framemd5', '-'], capture_output=True).stdout.split(b'\n')
        al = lambda y: [x.split(b',')[-1] for x in md5(y) if x and x[:1] != b'#']
        self.assertEqual(al(self.sesli), al(self.g / 'cikti.mp4'))

    def test_ai_farkli_bicimde(self):
        v, s = self.cikti(self.isle(self.sesli, kap='webm', codec='vp9'))
        self.assertEqual((v['codec_name'], s['codec_name'], v['width']), ('vp9', 'opus', 320))

    def test_donusum_reddi(self):
        v = self.yukle(self.sesli)
        for a in ({'fps': 60}, {'bolumler': [[1, 0.5]]}, {'bolumler': [[0, 'x']]}, {'hiz': 9}, {'hiz': None}, {'oran': '3:3;x'}, {'renk': 'red,drawtext'}, {'don': 45},
                  {'kap': 'webm', 'codec': 'h264'}, {'kap': '../x'}, {'kopya': True, 'hiz': 2}, {'kopya': True, 'kap': 'webm'}, {'kirp': {'ust': 60, 'alt': 60}}, {'kalite': 'x'}):
            kod, g = self.istek('video/export', {'medya': v['id'], **a})
            self.assertEqual(kod, 400, (a, g))
            self.assertIn('kod', json.loads(g))
        self.assertEqual(self.istek('video/export', {'medya': '../../etc/passwd'})[0], 404)
        self.assertEqual(self.istek('video/trim', {'medya': v['id']})[0], 400)

    def test_degisken_fps(self):
        y = uret(self.g / 'vfr.mp4', '-f', 'lavfi', '-i', 'testsrc2=s=160x90:r=30:d=2', '-vf', "select='lt(t,1)+not(mod(n,3))'", '-fps_mode', 'vfr', '-pix_fmt', 'yuv420p')
        b = self.yukle(y)['bilgi']
        self.assertEqual((b['degisken'], b['fps']), (True, 30))
        v, _ = self.cikti(self.donustur(y))
        self.assertAlmostEqual(float(v['duration']), b['sure'], delta=0.07)


@unittest.skipUnless(FFMPEG, 'FFmpeg yok')
class LinkTesti(Ortam):
    """Doğrudan bağlantı: ağ katmanı yerel deneme sunucusuna çevrilir, SSRF denetimi ayrıca sınanır."""
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.kopar, cls.istekler = [], []
        test = cls

        class Uzak(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                test.istekler.append((self.path, self.headers.get('Range')))
                yonlendir = {'/kisa': '/video.mp4', '/ic': 'https://169.254.169.254/x', '/http': 'http://ornek.com/x', '/dongu': '/dongu'}.get(self.path)
                if yonlendir:
                    self.send_response(302)
                    self.send_header('Location', yonlendir)
                    return self.end_headers()
                if self.path in ('/yok', '/izin'):
                    self.send_response(404 if self.path == '/yok' else 403)
                    return self.end_headers()
                g = b'<html>' if self.path == '/sayfa' else b'video degil' * 9 if self.path == '/sahte.mp4' else test.sesli.read_bytes()
                bas = int((self.headers.get('Range') or 'bytes=0-')[6:-1])
                self.send_response(206 if bas else 200)
                self.send_header('Content-Type', 'text/html' if self.path == '/sayfa' else 'video/mp4')
                self.send_header('Content-Length', str(len(g) - bas))
                if bas:
                    self.send_header('Content-Range', 'bytes %d-%d/%d' % (bas, len(g) - 1, len(g)))
                self.end_headers()
                self.wfile.write(g[bas:bas + 5000] if test.kopar and test.kopar.pop() else g[bas:])
        cls.uzak = ThreadingHTTPServer(('127.0.0.1', 0), Uzak)
        threading.Thread(target=cls.uzak.serve_forever, daemon=True).start()
        cls.eski = kaynaklar._coz, kaynaklar._baglan
        kaynaklar._coz = lambda alan: '1.1.1.1' if alan == 'ornek.com' else cls.eski[0](alan)
        kaynaklar._baglan = lambda alan, ip: http.client.HTTPConnection('127.0.0.1', cls.uzak.server_address[1], timeout=5)

    @classmethod
    def tearDownClass(cls):
        kaynaklar._coz, kaynaklar._baglan = cls.eski
        cls.uzak.shutdown()
        cls.uzak.server_close()
        super().tearDownClass()

    def aktar(self, url):
        return self.son(self.json('media/import', {'url': url})['id'])

    def test_iner_ve_tekrar_inmez(self):
        a = self.json('media/analyze', {'url': 'https://ornek.com/kisa'})
        self.assertEqual((a['platform'], a['secenekler'][0]['boyut']), ('dogrudan', self.sesli.stat().st_size))
        self.assertNotIn('url', a)
        d = self.aktar('https://ornek.com/kisa')
        self.assertEqual((d['durum'], d['inen'], d['toplamBayt']), ('bitti', self.sesli.stat().st_size, self.sesli.stat().st_size), d)
        self.assertEqual(self.istek('media/%s/dosya' % d['medya'])[1], self.sesli.read_bytes())
        n = len(self.istekler)
        self.assertEqual((self.aktar('https://ornek.com/kisa')['medya'], len(self.istekler)), (d['medya'], n))

    def test_kopunca_devam_eder(self):
        self.kopar[:] = [True, False]   # ilk istek analiz, ikincisi indirme
        d = self.aktar('https://ornek.com/kopan.mp4')
        self.assertEqual(d['durum'], 'bitti', d['hata'])
        self.assertEqual(self.istek('media/%s/dosya' % d['medya'])[1], self.sesli.read_bytes())
        self.assertIn(('/kopan.mp4', 'bytes=5000-'), self.istekler)

    def test_hatalar(self):
        for url, kod in (('https://ornek.com/ic', 'yasak-adres'), ('https://ornek.com/http', 'https'), ('https://ornek.com/dongu', 'baglanti'), ('http://ornek.com/a.mp4', 'https'),
                         ('https://ornek.com:8443/a.mp4', 'https'), ('https://ornek.com/yok', 'bulunamadi'), ('https://ornek.com/izin', 'izin'), ('https://ornek.com/sayfa', 'video-degil'),
                         ('https://127.0.0.1/a.mp4', 'yasak-adres'), ('https://localhost/a.mp4', 'yasak-adres'), ('https://[::1]/a.mp4', 'yasak-adres'), ('https://2130706433/a.mp4', 'yasak-adres'),
                         ('file:///etc/passwd', 'link'), ('https://a:b@ornek.com/a.mp4', 'link'), ('', 'link'), (None, 'link'), (5, 'link')):
            _, g = self.istek('media/analyze', {'url': url})
            self.assertEqual(json.loads(g).get('kod'), kod, (url, g))
        isler._ISTEKLER.clear()
        self.assertEqual(self.aktar('https://ornek.com/sahte.mp4')['kod'], 'bozuk')

    def mp3(self, **v):
        d = self.son(self.json('media/mp3', v)['id'])
        self.assertEqual(d['durum'], 'bitti', d['hata'])
        y = self.g / 'ses.mp3'
        y.write_bytes(self.istek('jobs/%s/download' % d['id'])[1])
        r = json.loads(subprocess.run(['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(y)], capture_output=True, check=True).stdout)['streams']
        self.assertEqual([s['codec_name'] for s in r], ['mp3'])
        self.assertAlmostEqual(float(r[0]['duration']), 1.6, delta=0.15)
        return d

    def test_mp3(self):
        v = self.yukle(self.sesli)
        self.assertEqual(self.mp3(medya=v['id'])['dosyaAdi'], 'Videö.mp3')
        self.assertEqual(self.json('media/%s' % v['id'], metot='DELETE')['silinen'], 1)
        self.mp3(url='https://ornek.com/ses.mp4')
        sessiz = uret(self.g / 'sessiz.mp4', '-i', str(self.sesli), '-an', '-c', 'copy')
        kod, g = self.istek('media/mp3', {'medya': self.yukle(sessiz)['id']})
        self.assertEqual((kod, json.loads(g)['kod']), (400, 'ses-yok'))
        for bozuk in ({}, {'medya': 'yok'}, {'medya': 5}):
            self.assertNotIn(self.istek('media/mp3', bozuk)[0], (200, 500), bozuk)
        self.assertEqual(self.son(self.json('media/mp3', {'url': 'https://127.0.0.1/a.mp4'})['id'])['kod'], 'yasak-adres')

    def test_sure_siniri(self):
        """3 saate kadar kabul edilir; daha uzunu bağlantıdan hiç indirilmez."""
        for sn, kod in ((3 * 3600, 200), (3 * 3600 + 60, 400)):
            y = uret(self.g / 'uzun.mp4', '-f', 'lavfi', '-i', 'color=s=32x32:r=1:d=%d' % sn, '-c:v', 'libx264', '-preset', 'ultrafast')
            k, g = self.istek('media/upload', y.read_bytes(), 'application/octet-stream')
            self.assertEqual(k, kod, g)
        a = {'platform': 'youtube', 'platformAd': 'YouTube', 'baslik': 'x', 'url': 'u', 'ham': '{}', 'sure': 4 * 3600,
             'secenekler': [{'id': '720', 'uyumlu': True, 'boyut': 1, 'tahmini': False}]}
        with mock.patch.object(kaynaklar, 'analiz', lambda l: a), mock.patch.object(kaynaklar.YtDlp, 'indir', side_effect=AssertionError):
            for yol in ('media/import', 'media/mp3'):
                d = self.son(self.json(yol, {'url': 'https://youtu.be/abcdefghijk'})['id'])
                self.assertEqual((d['durum'], d['kod']), ('hata', 'sure'), d)

    @unittest.skipUnless(shutil.which('yt-dlp'), 'yt-dlp yok')
    def test_codec_bilinmese_de_mp4(self):
        """X ses codec'ini bildirmez; yt-dlp bu yüzden MKV seçerdi ve dosya Mac'te oynatıcıda açılmazdı."""
        uret(self.g / 'yalniz-goruntu.mp4', '-i', str(self.sesli), '-an', '-c', 'copy')
        uret(self.g / 'yalniz-ses.mp4', '-i', str(self.sesli), '-vn', '-c', 'copy')

        class Dosya(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(dosya):
                g = (self.g / dosya.path[1:]).read_bytes()
                dosya.send_response(200)
                dosya.send_header('Content-Length', str(len(g)))
                dosya.end_headers()
                dosya.wfile.write(g)
        s = ThreadingHTTPServer(('127.0.0.1', 0), Dosya)
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        kok = 'http://127.0.0.1:%d/' % s.server_address[1]
        bicimler = [{'format_id': 'ses', 'url': kok + 'yalniz-ses.mp4', 'ext': 'mp4', 'protocol': 'http', 'vcodec': 'none', 'acodec': None},
                    {'format_id': 'hls', 'url': kok + 'yalniz-goruntu.mp4', 'ext': 'mp4', 'protocol': 'http', 'vcodec': 'avc1.4D401F', 'acodec': 'none', 'width': 1280, 'height': 720}]
        d = {'id': '1', 'title': 'x', 'extractor': 'twitter', 'extractor_key': 'Twitter', 'webpage_url': kok, 'duration': 1, 'formats': bicimler}
        with mock.patch.object(kaynaklar.YtDlp, '_sorgula', lambda *a: d):
            i = self.aktar('https://x.com/kisi/status/987')
        self.assertEqual(i['durum'], 'bitti', i['hata'])
        b = next(m for m in self.json('media') if m['id'] == i['medya'])['bilgi']
        self.assertEqual((b['kap'], b['codec'], b['ses']), ('mov', 'h264', 'aac'))      # ffprobe MP4'e "mov,mp4,…" der

    def test_yt_hizli_yol(self):
        """Hızlı sorgu yeterse tek sorgu yapılır, indirme aynı bilgiyi kullanır; yetmezse tam sorguya dönülür."""
        g = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, g)
        betik, gunluk = g / 'yt-dlp', g / 'yt.log'
        betik.write_text("""#!%s
import json, os, shutil, sys
a = sys.argv[1:]
hizli, ham, durum = '--extractor-args' in a, '--load-info-json' in a, os.environ['YT_DURUM']
if '-J' in a:
    open(%r, 'a').write('hizli\\n' if hizli else 'tam\\n')
    if durum == 'yok':
        print('null'); sys.exit('ERROR: Video unavailable')
    if hizli and durum == 'bozuk':
        sys.exit('ERROR: olmadi')
    b = 360 if hizli and durum == 'dusuk' else 720
    print(json.dumps({'title': 'Deneme', 'duration': 2, 'formats': [{'format_id': '1', 'width': b * 16 // 9, 'height': b, 'vcodec': 'avc1', 'acodec': 'mp4a', 'ext': 'mp4'}]}))
else:
    open(%r, 'a').write('ham\\n' if ham else 'url\\n')
    if ham and durum == 'dolmus':
        sys.exit('ERROR: HTTP Error 403')
    shutil.copy(%r, a[a.index('-P') + 1] + '/video.mp4')
""" % (sys.executable, str(gunluk), str(gunluk), str(self.sesli)))
        betik.chmod(0o755)
        gercek = kaynaklar.arac
        with mock.patch.object(kaynaklar, 'arac', lambda ad: str(betik) if ad == 'yt-dlp' else gercek(ad)), mock.patch.object(kaynaklar, 'kapak_al', lambda u: None):
            for n, (durum, beklenen) in enumerate((('iyi', 'hizli ham'), ('bozuk', 'hizli tam ham'), ('dusuk', 'hizli tam ham'), ('dolmus', 'hizli ham url'))):
                isler._ISTEKLER.clear()
                gunluk.write_text('')
                url = 'https://www.youtube.com/watch?v=abcdefghij%d' % n
                with mock.patch.dict(os.environ, YT_DURUM=durum):
                    a = self.json('media/analyze', {'url': url})
                    self.assertEqual([s['id'] for s in a['secenekler']], ['720'], durum)
                    self.assertNotIn('ham', a)
                    d = self.aktar(url)
                self.assertEqual((d['durum'], gunluk.read_text().split()), ('bitti', beklenen.split()), (durum, d['hata']))
            isler._ISTEKLER.clear()
            gunluk.write_text('')
            with mock.patch.dict(os.environ, YT_DURUM='iyi'):
                url = 'https://twitter.com/kisi/status/123/video/2?s=20'
                a = self.json('media/analyze', {'url': url})
                self.assertEqual((a['platform'], a['indirilir'], a['varsayilan']), ('x', True, '720'))
                d = self.aktar(url)
                self.assertEqual((d['durum'], gunluk.read_text().split()), ('bitti', ['tam', 'ham']))
            with mock.patch.dict(os.environ, YT_DURUM='yok'):
                kod, g = self.istek('media/analyze', {'url': 'https://www.youtube.com/watch?v=abcdefghijk'})
            self.assertEqual((kod, json.loads(g).get('kod')), (400, 'indirme'), g)

    def test_platformlar(self):
        for url, kod in (('https://vm.tiktok.com/x', 'tiktok'), ('https://www.reddit.com/r/a', 'reddit'), ('https://1drv.ms/v/x', 'onedrive')):
            a = self.json('media/analyze', {'url': url})
            self.assertEqual((a['platform'], a['indirilir'], a['secenekler']), (kod, False, []))
            self.assertEqual(json.loads(self.istek('media/import', {'url': url})[1])['kod'], 'indirme-desteklenmiyor')
        self.assertEqual(kaynaklar.bul('https://notx.com/a.mp4')[0].kod, 'dogrudan')
        self.assertEqual(kaynaklar.adaptor('dropbox').adres('https://www.dropbox.com/s/a/v.mp4?rlkey=k&dl=0'), 'https://www.dropbox.com/s/a/v.mp4?rlkey=k&dl=1')
        self.assertEqual(kaynaklar.adaptor('drive').adres('https://drive.google.com/file/d/abcdefghijkl/view'), 'https://drive.google.com/uc?export=download&id=abcdefghijkl')
        isler._ISTEKLER.clear()

    def test_hiz_siniri(self):
        for _ in range(40):
            self.istek('media/analyze', {'url': 'https://x.com/a'})
        self.assertEqual(self.istek('media/analyze', {'url': 'https://x.com/a'})[0], 429)
        isler._ISTEKLER.clear()


class SecenekTesti(unittest.TestCase):
    def test_yalniz_kaynaktaki_kaliteler(self):
        f = lambda i, h, v, **k: {'format_id': i, 'width': h * 16 // 9, 'height': h, 'vcodec': v, 'acodec': 'none', 'fps': 30, **k}
        d = {'duration': 10, 'formats': [f('1', 720, 'vp9', tbr=900), f('2', 720, 'avc1.4d', tbr=800, filesize=1000), f('3', 1440, 'vp9', tbr=5000), f('4', 2160, 'av01', has_drm=True),
                                         {'format_id': 'a', 'vcodec': 'none', 'acodec': 'mp4a', 'filesize': 50}, f('5;rm', 360, 'avc1')]}
        s = kaynaklar.secenekleri_cikar(d)
        self.assertEqual([(x['id'], x['codec'], x['uyumlu']) for x in s], [('1440', 'vp9', False), ('720', 'avc1', True)])
        self.assertEqual((s[1]['boyut'], s[1]['tahmini'], s[0]['tahmini']), (1050, False, True))
        self.assertEqual(kaynaklar.varsayilan({'secenekler': s})['id'], '720')


if __name__ == '__main__':
    unittest.main()
