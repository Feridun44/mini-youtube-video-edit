"""İş kuyruğu ve Linkten Video API'si.

Ağır işler (AI, dışa aktarma) sırayla, içe aktarmalar ayrı şeritte yine sırayla yürür.
Her video ve iş, onu oluşturan tarayıcı oturumuna aittir; başka oturum göremez ve erişemez.
"""
import math
import os
import re
import shutil
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

from . import disaaktar, kalite, kaynaklar, medya
from .surec import Hata, Is, arac_yolu, disk_kontrol, govde

OMUR = medya.OMUR
SONUC_OMRU = 24 * 3600      # indirilmemiş sonuç
AZAMI_IS, AZAMI_MEDYA = 60, 60   # oturum başına
AZAMI_BOYUT = kaynaklar.AZAMI_BOYUT
MEDYA_TUR = {'mov': 'video/mp4', 'matroska': 'video/x-matroska', 'webm': 'video/webm', 'avi': 'video/x-msvideo', 'mpegts': 'video/mp2t', 'flv': 'video/x-flv'}

ISLER = []                  # sıra, bekleyen işlerin çalışma sırasıdır
KOSUL = threading.Condition(threading.RLock())
CALISAN = {}                # şerit -> iş
_ISCILER = {}


# ---------- içe aktarma ----------
class Aktar(Is):
    TUR = 'aktar'
    SERIT = 'aktar'

    def __init__(self, link, secenek, sahip):
        self.link, self.secenek_id, self.sahip, self.medya = link, secenek, sahip, None
        a, self.platform = kaynaklar.bul(link)
        if not a.indirilir:
            raise Hata(a.aciklama, 'indirme-desteklenmiyor')
        super().__init__(self.platform)

    def sifirla(self):
        super().sifirla()
        self.inen, self.toplam_bayt, self.bayt_hizi, self.tahmini, self._olcum = 0, None, 0, False, (time.time(), 0)

    def ilerle(self, inen, hiz=None):
        self.inen = int(inen)
        t, onceki = self._olcum
        if time.time() - t >= 1:
            self.bayt_hizi = max(0, (self.inen - onceki) / (time.time() - t))
            self._olcum = (time.time(), self.inen)
        if hiz is not None:
            self.bayt_hizi = hiz

    def isle(self):
        a = kaynaklar.analiz(self.link)
        s = kaynaklar.secenek_bul(a, self.secenek_id)
        medya.sure_kontrol(a.get('sure'))      # uzun video boşuna inmesin
        self.ad = a['baslik']
        anahtar = (self.sahip, a['url'], s['id'])
        m = medya.anahtarla(anahtar)
        if m:       # aynı video ikinci kez indirilmez
            self.medya = m
            return
        self.toplam_bayt, self.tahmini = s['boyut'], s['tahmini']
        self.asama('aktariliyor')
        yol, ad = kaynaklar.adaptor(a['platform']).indir(self, a, s)
        self.asama('analiz')
        g = Path(tempfile.mkdtemp(prefix='kurgu-medya-'))
        try:
            shutil.move(str(yol), str(g / 'kaynak'))
            self.medya = medya.ekle(g / 'kaynak', ad, a['platformAd'], anahtar, self.sahip)
        except BaseException:
            shutil.rmtree(g, ignore_errors=True)
            raise
        shutil.rmtree(self.klasor, ignore_errors=True)

    def ek(self):
        kalan = round((self.toplam_bayt - self.inen) / self.bayt_hizi) if self.toplam_bayt and self.bayt_hizi and self.durum == 'aktariliyor' else None
        return {'platform': self.platform, 'inen': self.inen, 'toplamBayt': self.toplam_bayt, 'tahmini': self.tahmini, 'baytHizi': round(self.bayt_hizi),
                'kalan': None if kalan is None else max(0, kalan), 'medya': self.medya['id'] if self.medya else None}


class Mp3(Aktar):
    """Bağlantıdan ya da kütüphanedeki videodan MP3. YouTube ve Instagram'da yalnız ses iner."""
    TUR = 'mp3'

    def __init__(self, sahip, link=None, kaynak=None):
        self.kaynak = kaynak
        if kaynak:
            if not kaynak['bilgi']['ses']:
                raise Hata('Bu videoda ses yok.', 'ses-yok')
            self.link, self.sahip, self.medya, self.platform = None, sahip, None, 'yerel'
            Is.__init__(self, kaynak['ad'])
        else:
            super().__init__(link, None, sahip)

    def medyalar(self):
        return [self.kaynak] if self.kaynak else []

    def isle(self):
        if self.kaynak:
            yol, sure = self.kaynak['yol'], self.kaynak['bilgi']['sure']
        else:
            a = kaynaklar.analiz(self.link)
            sure = a.get('sure')
            medya.sure_kontrol(sure)
            self.ad = a['baslik']
            ytdlp = 'ham' in a
            s = kaynaklar.YALNIZ_SES if ytdlp else kaynaklar.varsayilan(a)
            self.toplam_bayt, self.tahmini = s.get('boyut'), s.get('tahmini', False)
            self.asama('aktariliyor')
            yol, _ = kaynaklar.adaptor(a['platform']).indir(self, a, s)
        self.asama('disaaktariliyor')
        self.toplam = max(1, round(sure)) if sure else None
        self.cikti = self.klasor / 'sonuc.mp3'
        try:
            self.ffmpeg(medya._guvenli_giris(yol) + ['-map', '0:a:0', '-map_metadata', '-1', '-metadata', 'title=' + govde(self.ad),
                                                     '-c:a', 'libmp3lame', '-q:a', '0', str(self.cikti)], 'mp3.log')
        except Hata:
            if 'matches no streams' in self.gunluk('mp3.log'):
                raise Hata('Bu videoda ses yok.', 'ses-yok')
            raise
        if not self.kaynak:
            Path(yol).unlink()

    def ek(self):
        return {**super().ek(), 'medya': self.kaynak['id'] if self.kaynak else None, 'dosyaAdi': govde(self.ad) + '.mp3'}


# ---------- kuyruk ----------
def _isci(serit):
    while True:
        with KOSUL:
            CALISAN.pop(serit, None)
            KOSUL.notify_all()
            while True:
                i = next((x for x in ISLER if x.SERIT == serit and x.durum == 'bekliyor'), None)
                if i:
                    break
                KOSUL.wait()
            CALISAN[serit] = i
        i.calistir()


def _temizlikci():
    while True:
        time.sleep(60)
        supur()


def _basla():
    for ad, hedef, arg in (('agir', _isci, ('agir',)), ('aktar', _isci, ('aktar',)), ('temizlik', _temizlikci, ())):
        if ad not in _ISCILER:
            _ISCILER[ad] = threading.Thread(target=hedef, args=arg, daemon=True)
            _ISCILER[ad].start()


def kuyruga(i, sahip, one=False):
    i.sahip = sahip
    with KOSUL:
        if sum(x.sahip == sahip and x.canli for x in ISLER) >= AZAMI_IS:
            raise Hata('Kuyrukta en fazla %d iş olabilir.' % AZAMI_IS, 'sinir', 429)
        ISLER.insert(0, i) if one else ISLER.append(i)
        _basla()
        KOSUL.notify_all()
    return i


def supur(simdi=None):
    """Süresi dolan sonuçları ve hiçbir işin kullanmadığı videoları siler."""
    simdi = simdi or time.time()
    with KOSUL:
        eski = [i for i in ISLER if not i.canli and simdi - i.son > (SONUC_OMRU if i.durum == 'bitti' and i.cikti and i.TUR != 'onizleme' and not i.indirildi else OMUR)]
        for i in eski:
            ISLER.remove(i)
        kullanilan = {m['id'] for i in ISLER if i.canli for m in i.medyalar()}
        olu = [m for m in list(medya.MEDYA.values()) if simdi - m['son'] > OMUR and m['id'] not in kullanilan]
    for i in eski:
        i.sil()
    for m in olu:
        medya.sil(m)


def temizle():
    with KOSUL:
        hepsi = list(ISLER)
        ISLER.clear()
    for i in hepsi:
        i.sil()
    with KOSUL:
        KOSUL.wait_for(lambda: not CALISAN, 5)
    for m in list(medya.MEDYA.values()):
        medya.sil(m)


# ---------- API ----------
def is_al(sahip, kimlik):
    i = next((x for x in ISLER if x.id == kimlik and x.sahip == sahip), None)
    if not i:
        raise Hata('İş bulunamadı ya da süresi doldu.', 'is-yok', 404)
    i.son = time.time()
    return i


def medya_al(sahip, kimlik):
    m = medya.al(kimlik)
    if m['sahip'] != sahip:
        raise Hata('Video bulunamadı ya da süresi doldu. Yeniden ekle.', 'medya-yok', 404)
    return m


def _yer_ac(sahip):
    if sum(m['sahip'] == sahip for m in list(medya.MEDYA.values())) >= AZAMI_MEDYA:
        raise Hata('En fazla %d video eklenebilir. Kullanmadıklarını sil.' % AZAMI_MEDYA, 'sinir', 429)


_ISTEKLER = {}


def hiz_siniri(sahip, sinir=40, sure=60):
    """Siteler yoğun sorguda adresi engeller; link sorguları dakikada sınırlıdır."""
    t = time.time()
    with KOSUL:
        z = _ISTEKLER[sahip] = [x for x in _ISTEKLER.get(sahip, []) if t - x < sure]
        if len(z) >= sinir:
            raise Hata('Çok sık istek gönderdin. Bir dakika bekle.', 'hiz-siniri', 429)
        z.append(t)


def bilgi():
    return {'eksik': [a for a in ('ffmpeg', 'ffprobe', 'yt-dlp') if not arac_yolu(a)], 'modeller': kalite.modeller(), 'sarsinti': kalite.sarsinti_bilgi(),
            'filtreler': {k: {'ad': a, 'not': n} for k, (a, n) in kalite.FILTRELER.items()}, 'profiller': kalite.PROFILLER,
            'performans': {k: {'ad': a, 'not': n} for k, (a, n) in kalite.PERFORMANS.items()}, 'destek': disaaktar.destek(),
            'platformlar': kaynaklar.liste(), 'azamiBoyut': AZAMI_BOYUT, 'azamiSure': medya.AZAMI_SURE, 'azamiAi': kalite.AZAMI_AI_PIKSEL}


def yukle(istek, sahip):
    if istek.headers.get_content_type() != 'application/octet-stream':
        raise Hata('Geçersiz istek.', durum=415)
    try:
        boy = int(istek.headers.get('Content-Length', ''))
    except ValueError:
        raise Hata('Dosya boyutu okunamadı.')
    if not 0 < boy <= AZAMI_BOYUT:
        raise Hata('Video en fazla 4 GB olabilir.', 'boyut', 413)
    _yer_ac(sahip)
    g = Path(tempfile.mkdtemp(prefix='kurgu-medya-'))
    try:
        disk_kontrol(g, boy)
        with open(g / 'kaynak', 'wb') as f:
            while boy:
                p = istek.rfile.read(min(boy, 1 << 20))
                if not p:
                    raise Hata('Yükleme yarıda kesildi.', 'baglanti')
                f.write(p)
                boy -= len(p)
        ad = kaynaklar.ad_temizle(unquote(istek.headers.get('X-Ad', 'video')))
        return medya.ekle(g / 'kaynak', ad, 'Bilgisayar', None, sahip)
    except BaseException:
        shutil.rmtree(g, ignore_errors=True)
        raise


def _aralik(v, b):
    bas, sure = v.get('bas', 0), v.get('sure', 3)
    if isinstance(bas, bool) or not isinstance(bas, (int, float)) or not math.isfinite(bas) or sure not in kalite.ONIZLEME_SURELERI or isinstance(sure, bool):
        raise Hata('Geçersiz önizleme aralığı.')
    return max(0.0, min(float(bas), b['sure'] - max(sure, 1 / b['fps']))), sure


def sonucu_medya_yap(i):
    if i.durum != 'bitti' or not i.cikti:
        raise Hata('Sonuç hazır değil.', durum=409)
    _yer_ac(i.sahip)
    anahtar = (i.sahip, 'is', i.id)
    m = medya.anahtarla(anahtar)
    if m:
        return m
    g = Path(tempfile.mkdtemp(prefix='kurgu-medya-'))
    try:
        try:
            os.link(i.cikti, g / 'kaynak')
        except OSError:
            disk_kontrol(g, i.cikti.stat().st_size)
            shutil.copyfile(i.cikti, g / 'kaynak')
        return medya.ekle(g / 'kaynak', i.ek()['dosyaAdi'], 'İşlem sonucu', anahtar, i.sahip)
    except BaseException:
        shutil.rmtree(g, ignore_errors=True)
        raise


def get(istek, yol, sahip):
    if yol == '/api/bilgi':
        return istek.json(bilgi())
    if yol == '/api/media':
        return istek.json([medya.ozet(m) for m in list(medya.MEDYA.values()) if m['sahip'] == sahip])
    if yol == '/api/jobs':
        # Sayfa açıkken bu liste sorulur: oturumun dosyaları kullanımda sayılır, süreleri uzar
        t = time.time()
        for m in list(medya.MEDYA.values()):
            if m['sahip'] == sahip:
                m['son'] = t
        benim = [i for i in list(ISLER) if i.sahip == sahip]
        for i in benim:
            i.son = t
        return istek.json([i.ozet() for i in benim])
    m = re.fullmatch(r'/api/media/([\w-]+)/(dosya|kapak)', yol)
    if m:
        v = medya_al(sahip, m.group(1))
        if m.group(2) == 'kapak':
            return istek.dosya_gonder(medya.kapak(v), 'image/jpeg')
        indir = urlsplit(istek.path).query == 'indir'
        kap = {'mov': 'mp4', 'matroska': 'webm' if v['bilgi']['codec'] in ('vp8', 'vp9', 'av1') and v['bilgi']['ses'] in ('opus', 'vorbis', None) else 'mkv',
               'mpegts': 'ts'}.get(v['bilgi']['kap'], v['bilgi']['kap'])
        ad = v['ad'] if re.search(r'\.\w{2,4}$', v['ad']) else v['ad'] + '.' + kap
        return istek.dosya_gonder(v['yol'], 'video/webm' if kap == 'webm' else MEDYA_TUR.get(v['bilgi']['kap'], 'application/octet-stream'), ad if indir else None)
    m = re.fullmatch(r'/api/jobs/([\w-]+)(?:/(progress|download|izle|once))?', yol)
    if not m:
        raise Hata('Bulunamadı.', 'yok', 404)
    i, ne = is_al(sahip, m.group(1)), m.group(2)
    if ne in (None, 'progress'):
        return istek.json(i.ozet())
    dosya = i.once if ne == 'once' and i.TUR == 'onizleme' and i.durum == 'bitti' else i.cikti if ne != 'once' else None
    if i.durum != 'bitti' or not dosya:
        raise Hata('Dosya hazır değil.', durum=409)
    tur = disaaktar.MIME[dosya.suffix[1:]]
    if ne == 'download':
        if istek.dosya_gonder(dosya, tur, i.ek()['dosyaAdi']):
            i.indirildi = True
        return None
    return istek.dosya_gonder(dosya, tur)


def post(istek, yol, sahip):
    if yol == '/api/media/upload':
        return istek.json(medya.ozet(yukle(istek, sahip)))
    v = istek.json_oku()
    if v is None:
        return None
    if not isinstance(v, dict):
        raise Hata('Geçersiz istek.')
    if yol == '/api/media/analyze':
        hiz_siniri(sahip)
        a = kaynaklar.analiz(v.get('url'))
        return istek.json({**{k: x for k, x in a.items() if k not in ('url', 'secenekler', 'ham')},
            'secenekler': [{k: x for k, x in s.items() if k != 'bicim'} for s in a.get('secenekler', [])],
            'varsayilan': kaynaklar.varsayilan(a)['id'] if a.get('secenekler') else None})
    if yol == '/api/media/import':
        hiz_siniri(sahip)
        _yer_ac(sahip)
        s = v.get('secenek')
        if s is not None and not isinstance(s, str):
            raise Hata('Geçersiz istek.')
        return istek.json(kuyruga(Aktar(v.get('url'), s, sahip), sahip).ozet())
    if yol == '/api/media/mp3':
        if v.get('medya') is not None:
            return istek.json(kuyruga(Mp3(sahip, kaynak=medya_al(sahip, v['medya'])), sahip).ozet())
        hiz_siniri(sahip)
        return istek.json(kuyruga(Mp3(sahip, v.get('url')), sahip).ozet())
    if yol in ('/api/video/analyze', '/api/video/preview', '/api/video/enhance', '/api/video/trim', '/api/video/export'):
        m = medya_al(sahip, v.get('medya'))
        ne = yol.rsplit('/', 1)[1]
        if ne == 'analyze':
            a = medya.analizli(m)
            return istek.json({**a, 'oneri': kalite.oner(m['bilgi'], a['puan'])})
        if ne == 'preview':
            bas, sure = _aralik(v, m['bilgi'])
            i = kalite.Iyilestir(m, kalite.ayar_dogrula(v.get('ayar')), bas, sure)
        elif ne == 'enhance':
            i = kalite.Iyilestir(m, kalite.ayar_dogrula(v.get('ayar')))
        else:
            if ne == 'trim' and not v.get('bolumler'):
                raise Hata('Kesilecek bölümü seç.')
            i = disaaktar.Donustur(m, disaaktar.donusum_dogrula(v, m['bilgi']))
        return istek.json(kuyruga(i, sahip, one=ne == 'preview').ozet())
    if yol == '/api/jobs/cancel':
        for i in [x for x in list(ISLER) if x.sahip == sahip and x.canli]:
            i.iptal()
        return istek.json({})
    m = re.fullmatch(r'/api/jobs/([\w-]+)/(cancel|retry|move|media)', yol)
    if not m:
        raise Hata('Bulunamadı.', 'yok', 404)
    i, ne = is_al(sahip, m.group(1)), m.group(2)
    if ne == 'cancel':
        i.iptal()
    elif ne == 'media':
        return istek.json(medya.ozet(sonucu_medya_yap(i)))
    elif ne == 'retry':
        with KOSUL:
            if i.durum not in ('hata', 'iptal'):
                raise Hata('Yalnızca başarısız ya da iptal edilmiş iş yeniden denenir.', durum=409)
            if not KOSUL.wait_for(lambda: i not in CALISAN.values(), 5):
                raise Hata('Önceki deneme hâlâ kapanıyor. Birazdan yeniden dene.', durum=409)
            for x in i.medyalar():
                medya_al(sahip, x['id'])
            i.sifirla()
            ISLER.remove(i)
            ISLER.append(i)
            KOSUL.notify_all()
    else:
        with KOSUL:
            sira = [x for x in ISLER if x.sahip == sahip and x.durum == 'bekliyor' and x.SERIT == i.SERIT]
            hedef = sira.index(i) + (1 if v.get('yon') == 1 else -1) if i in sira else -1
            if 0 <= hedef < len(sira):
                a, b = ISLER.index(i), ISLER.index(sira[hedef])
                ISLER[a], ISLER[b] = ISLER[b], ISLER[a]
    return istek.json(i.ozet())


def delete(istek, yol, sahip):
    m = re.fullmatch(r'/api/(jobs|media)(?:/([\w-]+))?', yol)
    if not m:
        raise Hata('Bulunamadı.', 'yok', 404)
    ne, kimlik = m.groups()
    if ne == 'jobs':
        hedef = [is_al(sahip, kimlik)] if kimlik else [i for i in list(ISLER) if i.sahip == sahip and not i.canli]
        with KOSUL:
            for i in hedef:
                if i in ISLER:
                    ISLER.remove(i)
        for i in hedef:
            i.sil()
        return istek.json({'silinen': len(hedef)})
    hedef = [medya_al(sahip, kimlik)] if kimlik else [x for x in list(medya.MEDYA.values()) if x['sahip'] == sahip]
    with KOSUL:
        kullanilan = {x['id'] for i in ISLER if i.canli or i in CALISAN.values() for x in i.medyalar()}
    if kimlik and kimlik in kullanilan:
        raise Hata('Bu videoyu kullanan bir iş var. Önce onu iptal et.', 'kullanimda', 409)
    hedef = [x for x in hedef if x['id'] not in kullanilan]
    for x in hedef:
        medya.sil(x)
    return istek.json({'silinen': len(hedef)})
