"""Gerçek FFmpeg, sahte Real-ESRGAN ile. Çalıştır: python3 -m unittest discover -s testler"""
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
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import kalite
import sunucu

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
            with self.assertRaises(kalite.Hata, msg=repr(bozuk)):
                kalite.ayar_dogrula(bozuk)

    def test_profiller_gecerli_ve_ilimli(self):
        for ad, p in kalite.PROFILLER.items():
            kalite.ayar_dogrula(p['ayar'])
            self.assertLessEqual(max(p['ayar']['filtre'].values()), 60, ad)
        self.assertEqual(kalite.PROFILLER['oyun']['ayar']['filtre']['gurultu'], 0)


@unittest.skipUnless(FFMPEG, 'FFmpeg yok')
class MotorTesti(unittest.TestCase):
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

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        sunucu.temizle()
        del os.environ['KURGU_REALESRGAN']
        shutil.rmtree(cls.g)

    def setUp(self):
        self.kip('')

    def kip(self, k):
        (self.g / 'kip').write_text(k)

    def istek(self, yol, veri=None, tur='application/json', **b):
        h = {'Origin': self.kok, 'Content-Type': tur, **b}
        if veri is not None and not isinstance(veri, bytes):
            veri = json.dumps(veri).encode()
        try:
            with urllib.request.urlopen(urllib.request.Request(self.kok + '/api/kalite/' + yol, data=veri, headers=h), timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, e.read()

    def yukle(self, yol):
        kod, g = self.istek('yukle', Path(yol).read_bytes(), 'application/octet-stream', **{'X-Ad': 'Vide%C3%B6.mp4'})
        self.assertEqual(kod, 200, g)
        return json.loads(g)

    def isle(self, yol, bekle=True, onizleme=None, **a):
        v = self.yukle(yol)
        kod, g = self.istek('baslat', {'video': v['id'], 'ayar': ayar(**a), 'onizleme': onizleme})
        self.assertEqual(kod, 200, g)
        no = json.loads(g)['id']
        return self.son(no) if bekle else no

    def son(self, no):
        for _ in range(900):
            d = json.loads(self.istek('is/' + no)[1])
            if d['durum'] != 'suruyor':
                return d
            time.sleep(0.05)
        self.fail('zaman aşımı')

    def cikti(self, d, son='dosya'):
        self.assertEqual(d['durum'], 'bitti', d['hata'])
        y = self.g / 'cikti.mp4'
        y.write_bytes(self.istek('is/%s/%s' % (d['id'], son))[1])
        return akis(y)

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

    def test_onizleme_bitmis_videoyu_silmez(self):
        d = self.isle(self.sesli)
        v = next(iter(kalite.VIDEOLAR))
        o = json.loads(self.istek('baslat', {'video': v, 'ayar': ayar(), 'onizleme': {'bas': 0, 'sure': 0}})[1])
        self.son(o['id'])
        self.cikti(d)

    def test_iptal_ve_temizlik(self):
        self.kip('bekle')
        no = self.isle(self.sesli, bekle=False)
        i = kalite.ISLER[no]
        time.sleep(0.6)
        self.assertEqual(self.istek('yukle', b'x', 'application/octet-stream')[0], 409)
        self.assertEqual(self.istek('baslat', {'video': i.video['id'], 'ayar': ayar()})[0], 400)
        self.istek('is/%s/iptal' % no, {})
        self.assertEqual(self.son(no)['durum'], 'iptal')
        i.parcacik.join(5)
        self.assertFalse(i.klasor.exists())
        self.assertTrue(all(p.poll() is not None for p in i.surecler))
        self.assertTrue(i.video['yol'].exists())

    def test_bellek_ve_model_hatasi(self):
        self.kip('karo')
        d = self.isle(self.sesli)
        self.assertEqual((d['durum'], kalite.ISLER[d['id']].karo), ('bitti', 64))
        self.kip('bellek')
        self.assertIn('Bellek', self.isle(self.sesli)['hata'])
        self.kip('bozuk')
        self.assertIn('model yok', self.isle(self.sesli)['hata'])

    def test_kotu_dosyalar(self):
        liste = b'#EXTM3U\n#EXT-X-TARGETDURATION:1\n#EXTINF:1,\nfile:///etc/passwd\n'
        ses = uret(self.g / 's.m4a', '-f', 'lavfi', '-i', 'sine=d=1').read_bytes()
        once = set(kalite.VIDEOLAR)
        for g in (b'video degil', liste, ses, b"ffconcat version 1.0\nfile '/etc/passwd'\n"):
            kod, y = self.istek('yukle', g, 'application/octet-stream')
            self.assertEqual(kod, 400, y)
        self.assertEqual(set(kalite.VIDEOLAR), once)
        self.assertEqual(self.istek('yukle', b'x', 'text/plain')[0], 415)
        self.assertEqual(self.istek('yukle', b'x', 'application/octet-stream', Origin='https://kotu.com')[0], 403)

    def test_analiz_farki_gorur(self):
        tem = uret(self.g / 't.mp4', '-f', 'lavfi', '-i', 'mandelbrot=s=640x360:r=10:start_scale=0.5', '-t', '2', '-crf', '8', '-pix_fmt', 'yuv420p')
        blur = uret(self.g / 'b.mp4', '-i', str(tem), '-vf', 'gblur=5', '-crf', '8')
        gur = uret(self.g / 'n.mp4', '-i', str(tem), '-vf', 'noise=alls=30:allf=t', '-crf', '8')
        sik = uret(self.g / 'x.mp4', '-i', str(tem), '-c:v', 'mpeg4', '-q:v', '31')
        t, b, n, x = (self.yukle(y)['analiz']['puan'] for y in (tem, blur, gur, sik))
        self.assertGreater(b['bulaniklik'], t['bulaniklik'] + 10)
        self.assertGreater(n['gurultu'], t['gurultu'] + 20)
        self.assertGreater(x['sikistirma'], t['sikistirma'] + 10)


if __name__ == '__main__':
    unittest.main()
