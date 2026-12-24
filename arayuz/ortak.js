// Linkten Video'nun ortak durumu: medya kütüphanesi, iş listesi, API ve küçük arayüz parçaları.
export const $ = id => document.getElementById(id);
export const K = window.KurguKopru;
export const S = {bilgi: null, medya: [], secili: null, isler: [], sekme: 'link'};

export function el(ad, oz = {}, ...cocuk){
  const e = document.createElement(ad);
  for (const [k, v] of Object.entries(oz)) k === 'veri' ? Object.assign(e.dataset, v) : /^(aria-|role$|for$|list$)/.test(k) ? e.setAttribute(k, v) : e[k] = v;
  e.append(...cocuk.flat().filter(x => x != null && x !== false));
  return e;
}

// ---------- biçimleme ----------
export const sure = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s/3600), m = Math.floor(s%3600/60); return h ? `${h} sa ${m} dk` : m ? `${m} dk ${s%60} sn` : `${s} sn`; };
export const boyut = b => b >= 1e9 ? (b/1e9).toFixed(2) + ' GB' : b >= 1e6 ? (b/1e6).toFixed(1) + ' MB' : Math.round(b/1e3) + ' KB';
export const saat = t => `${Math.floor(t/60)}:${(t%60).toFixed(2).padStart(5, '0')}`;
export const oranAdi = (w, h) => { const o = w / h; for (const [a, b] of [[16,9],[9,16],[1,1],[4,5],[4,3],[3,4],[21,9]]) if (Math.abs(o - a/b) < 0.02) return `${a}:${b}`; return o.toFixed(2) + ':1'; };

// ---------- olaylar ----------
const dinleyen = new Set();
export const dinle = f => { dinleyen.add(f); return () => dinleyen.delete(f); };
export const yay = ne => { for (const f of [...dinleyen]) f(ne); };
export function mesaj(m = '', hata = false){ $('lvMsg').textContent = m; $('lvMsg').classList.toggle('hata', hata); }
/** Hatayı durum satırında gösterir; bütün düğme işleri bundan geçer, hata uygulamayı durdurmaz. */
export const dene = f => async (...a) => { try { return await f(...a); } catch(e){ mesaj(e.message || 'İşlem yapılamadı.', true); } };

// ---------- API ----------
export async function api(yol, veri, metot){
  let r;
  const ham = veri instanceof Blob;
  try {
    r = await fetch('/api/' + yol, {method: metot || (veri ? 'POST' : 'GET'), cache: 'no-store', body: ham ? veri : veri && JSON.stringify(veri),
      headers: ham ? {'Content-Type': 'application/octet-stream', 'X-Ad': encodeURIComponent(veri.name || 'video')} : veri ? {'Content-Type': 'application/json'} : {}});
  } catch(e){ throw new Error(navigator.onLine || !ham ? 'Yerel işlem motoruna bağlanılamadı. Siteyi baslat dosyasıyla yeniden aç.' : 'Bağlantı kesildi.'); }
  const j = await r.json().catch(() => null);
  if (!j) throw new Error('Bu bölüm için siteyi baslat dosyasıyla aç.');
  if (!r.ok) throw Object.assign(new Error(j.hata || 'İşlem yapılamadı.'), {kod: j.kod});
  return j;
}

// ---------- medya ----------
export const secili = () => S.medya.find(m => m.id === S.secili) || null;
export const medyaUrl = m => `/api/media/${m.id}/dosya`;
export function sec(id){ if (S.secili === id) return; S.secili = id; yay('secili'); }
export async function medyaYenile(){
  const y = await api('media');
  for (const m of y) m.analiz = S.medya.find(o => o.id === m.id)?.analiz?.oneri ? S.medya.find(o => o.id === m.id).analiz : null;
  S.medya = y;
  if (!secili()) S.secili = y.length ? y[y.length - 1].id : null;
  yay('medya'); yay('secili');
}
export async function dosyaYukle(f){
  if (f.size > S.bilgi.azamiBoyut) throw new Error(`${f.name}: video en fazla 4 GB olabilir.`);
  mesaj(`${f.name} yükleniyor…`);
  const m = await api('media/upload', f instanceof File ? f : Object.assign(f, {name: f.name}));
  mesaj(''); S.secili = m.id; await medyaYenile(); return m;
}
export async function medyaSil(m){ await api('media/' + m.id, null, 'DELETE'); await medyaYenile(); }
export async function analizEt(m){
  if (!m.analiz){ mesaj(`${m.ad} analiz ediliyor…`); m.analiz = await api('video/analyze', {medya: m.id}); mesaj(''); yay('analiz'); }
  return m.analiz;
}

// ---------- işler ----------
export const canli = i => !['bitti', 'hata', 'iptal'].includes(i.durum);
export const DURUM = {bekliyor: 'Bekliyor', analiz: 'Analiz ediliyor', aktariliyor: 'Aktarılıyor', iyilestiriliyor: 'İyileştiriliyor', disaaktariliyor: 'Dışa aktarılıyor',
  bitti: 'Tamamlandı', iptal: 'İptal edildi', hata: 'Hata oluştu'};
export const TUR = {aktar: 'Aktarma', iyilestir: 'Kalite', onizleme: 'Önizleme', disaaktar: 'Dışa aktarma', mp3: 'MP3'};
let zaman = 0, soruluyor = false;
export async function yokla(){
  clearTimeout(zaman);
  if (soruluyor) return;
  soruluyor = true;
  try {
    const y = await api('jobs'), bitmis = new Set(S.isler.filter(i => !canli(i)).map(i => i.id));
    const biten = y.filter(i => !canli(i) && !bitmis.has(i.id));
    S.isler = y;
    if (biten.some(i => i.tur === 'aktar' && i.medya)) await medyaYenile();
    biten.forEach(gecmiseYaz);
    yay('isler');
  } catch(e){ if (S.isler.some(canli) || e.kod === 'oturum') mesaj(e.message, true); }
  finally { soruluyor = false; zaman = setTimeout(yokla, S.isler.some(canli) ? 600 : 20000); }
}
export async function isBaslat(yol, veri){ const i = await api(yol, veri); S.isler.push(i); yay('isler'); setTimeout(yokla, 150); return i; }
/** İş bitince son hâlini verir; silinmişse undefined. */
export const bitsin = id => new Promise(r => {
  const bak = ne => { if (ne !== 'isler') return; const i = S.isler.find(x => x.id === id); if (!i || !canli(i)){ birak(); r(i); } };
  const birak = dinle(bak); bak('isler');
});
export const isKomut = async (i, ne, veri = {}) => { await api(`jobs/${i.id}/${ne}`, veri); await yokla(); };
export const isSil = async i => { await api('jobs/' + i.id, null, 'DELETE'); S.isler = S.isler.filter(x => x.id !== i.id); yay('isler'); };

export function yuzde(i){
  if (i.tur === 'aktar' || i.durum === 'aktariliyor') return i.toplamBayt ? Math.min(99, 100 * i.inen / i.toplamBayt) : null;
  return i.toplam && i.kare ? Math.min(99, 100 * i.kare / i.toplam) : null;
}
export function ilerleme(i){
  const p = [DURUM[i.durum]], y = yuzde(i);
  if (i.durum === 'hata') return i.hata;
  if (i.durum === 'aktariliyor') p.push(boyut(i.inen) + (i.toplamBayt ? ` / ${i.tahmini ? '~' : ''}${boyut(i.toplamBayt)}` : ' (toplam boyut bilinmiyor)'), i.baytHizi && boyut(i.baytHizi) + '/sn');
  else if (canli(i) && i.kare && i.tur !== 'mp3') p.push(`${i.kare} / ${i.toplam} kare`, `${i.hiz.toFixed(1)} kare/sn`);
  if (canli(i) && y != null) p.splice(1, 0, `${i.tahmini ? '~' : ''}%${Math.floor(y)}`);
  if (canli(i) && i.gecen) p.push(`geçen ${sure(i.gecen)}`);
  if (canli(i) && i.kalan != null) p.push(`kalan ~${sure(i.kalan)}`);
  if (i.durum === 'bitti' && i.w) p.push(`${i.w}×${i.h}`, `${i.fps} fps`, boyut(i.boyut), sure(i.gecen));
  if (i.durum === 'bitti' && i.tur === 'mp3') p.push(boyut(i.boyut), sure(i.gecen));
  return p.filter(Boolean).join(' · ');
}

// ---------- sonuç eylemleri ----------
export function kaydet(url){ const a = el('a', {href: url, download: ''}); document.body.append(a); a.click(); a.remove(); }
export const isIndir = i => i.tur === 'aktar' ? kaydet(`/api/media/${i.medya}/dosya?indir`) : kaydet(`/api/jobs/${i.id}/download`);
export async function editordeAc(url, ad, tur){
  mesaj('Kurguya ekleniyor…');
  const r = await fetch(url); if (!r.ok) throw new Error('Dosya alınamadı, yeniden dene.');
  const b = await r.blob();
  await K.ekle([new File([b], ad, {type: tur || b.type || 'video/mp4'})]);
  mesaj(''); $('lvBox').close();
}
export async function sonucuDuzenle(i, sekme){ const m = await api(`jobs/${i.id}/media`, {}); S.secili = m.id; await medyaYenile(); sekmeAc(sekme || S.sekme); }
export function sekmeAc(ad){ S.sekme = ad; yay('sekme'); }

/** Sesi MP3'e çevirir, bitince indirir. veri: {url} ya da {medya} */
export async function mp3Indir(veri){
  mesaj('MP3 hazırlanıyor…');
  const i = await isBaslat('media/mp3', veri), b = await bitsin(i.id);
  if (!b || b.durum === 'iptal') throw new Error('MP3 iptal edildi.');
  if (b.durum === 'hata') throw new Error(b.hata);
  isIndir(b); mesaj('MP3 indirildi.');
}

/** Bir işin satırı: durum, ilerleme ve o durumda çalışan düğmeler. */
export function isSatiri(i, sirali = false){
  const y = yuzde(i), d = (ad, f, oz = {}) => el('button', {textContent: ad, onclick: dene(f), ...oz});
  return el('li', {className: 'lvIs', veri: {durum: i.durum}},
    el('div', {}, el('strong', {textContent: i.ad}), el('small', {textContent: `${TUR[i.tur]} · ${ilerleme(i)}`}),
      canli(i) && i.durum !== 'bekliyor' && el('progress', y == null ? {} : {max: 100, value: y})),
    el('span', {className: 'lvEylem'},
      sirali && i.durum === 'bekliyor' && [d('↑', () => isKomut(i, 'move', {yon: -1}), {'aria-label': 'Sırada yukarı al'}), d('↓', () => isKomut(i, 'move', {yon: 1}), {'aria-label': 'Sırada aşağı al'})],
      canli(i) && d(i.durum === 'bekliyor' ? 'Kuyruktan kaldır' : 'İptal et', () => i.durum === 'bekliyor' ? isSil(i) : isKomut(i, 'cancel'), {className: 'danger'}),
      ['hata', 'iptal'].includes(i.durum) && d('Tekrar dene', () => isKomut(i, 'retry')),
      i.durum === 'bitti' && d('İndir', () => isIndir(i)),
      i.durum === 'bitti' && !['aktar', 'mp3'].includes(i.tur) && [d('Editörde aç', () => editordeAc(`/api/jobs/${i.id}/izle`, i.dosyaAdi)), d('Tekrar düzenle', () => sonucuDuzenle(i, 'kes'))],
      !canli(i) && d('×', async () => { if (i.durum !== 'bitti' || i.tur === 'aktar' || confirm('Bu sonuç silinecek. İndirdiysen devam et.')) await isSil(i); }, {className: 'ghost', 'aria-label': 'Listeden sil'})));
}

// ---------- geçmiş (yalnız bu tarayıcıda, bağlantı saklanmaz) ----------
const ANAHTAR = 'kurgu-lv-gecmis';
export const gecmis = () => { try { return JSON.parse(localStorage.getItem(ANAHTAR)) || []; } catch(e){ return []; } };
export function gecmisYaz(l){ try { localStorage.setItem(ANAHTAR, JSON.stringify(l.slice(0, 100))); } catch(e){ /* depolama kapalıysa geçmiş tutulmaz */ } yay('gecmis'); }
function gecmiseYaz(i){
  const l = gecmis();
  if (i.tur === 'onizleme' || l.some(x => x.id === i.id && x.durum === i.durum)) return;
  const {id, ad, tur, durum, hata, w, h, fps, boyut: b, gecen, model, filtreler, kap, codec, platform} = i;
  gecmisYaz([{id, ad, tur, durum, hata, w, h, fps, boyut: b, gecen, model, filtreler, kap, codec, platform, zaman: Date.now()}, ...l.filter(x => x.id !== id)]);
}

// ---------- kodlama ayarları (Kalite Artır ve Kes sekmeleri) ----------
const KAPAD = {mp4: 'MP4', mov: 'MOV', webm: 'WebM', mkv: 'MKV'}, CODAD = {h264: 'H.264 (her yerde açılır)', h265: 'H.265', vp9: 'VP9', av1: 'AV1'};
const BPP = {kucuk: .045, standart: .08, yuksek: .12, ultra: .18, azami: .25}, CODK = {h264: 1, h265: .6, vp9: .65, av1: .5};
export function kodlamaPaneli(degisince){
  const s = (ad, l, d) => { const x = el('select', {'aria-label': ad}, l.map(([v, t]) => new Option(t, v))); x.value = d; x.onchange = () => { tazele(); degisince(); }; return x; };
  const D = S.bilgi.destek, kaplar = Object.keys(D.kaplar).filter(k => D.kaplar[k].length);
  const kap = s('Dosya biçimi', kaplar.map(k => [k, KAPAD[k]]), kaplar[0]), codec = s('Codec', [], ''),
    kalite = s('Çıktı kalitesi', [['kucuk','Küçük dosya'],['standart','Standart'],['yuksek','Yüksek'],['ultra','Ultra'],['azami','En yüksek'],['ozel','Özel (CRF)'],['bitrate','Özel (bitrate)']], 'yuksek'),
    onayar = s('Kodlama hızı', [['hizli','Hızlı kodlama'],['orta','Dengeli kodlama'],['yavas','Yavaş, daha verimli']], 'orta');
  const sayi = (ad, min, max, v) => el('input', {type: 'number', min, max, value: v, 'aria-label': ad, oninput: degisince});
  const crf = sayi('CRF, düşük değer yüksek kalite', 8, 50, 18), bitrate = sayi('Bitrate (kb/sn)', 200, 100000, 8000);
  const kutu = (ad) => { const i = el('input', {type: 'checkbox', onchange: () => { tazele(); degisince(); }}); return [i, el('label', {className: 'lvTik'}, i, ' ' + ad)]; };
  const [donanim, dKutu] = kutu('Donanım hızlandırma (hızlı, dosya biraz büyür)'), [sessiz, sKutu] = kutu('Sesi çıkar');
  function tazele(){
    const l = D.kaplar[kap.value], onceki = codec.value;
    codec.replaceChildren(...l.map(c => new Option(CODAD[c], c))); codec.value = l.includes(onceki) ? onceki : l[0];
    crf.hidden = kalite.value !== 'ozel'; bitrate.hidden = kalite.value !== 'bitrate';
    dKutu.hidden = !D.donanim.includes(codec.value) || kalite.value === 'ozel'; onayar.hidden = !dKutu.hidden && donanim.checked;
  }
  tazele();
  return {
    kok: el('div', {className: 'lvKod'}, el('div', {className: 'row'}, kap, codec), kalite, crf, bitrate, onayar, dKutu, sKutu),
    oku: () => ({kap: kap.value, codec: codec.value, kalite: kalite.value, crf: +crf.value, bitrate: +bitrate.value, onayar: onayar.value, donanim: !dKutu.hidden && donanim.checked, sessiz: sessiz.checked}),
    yaz: a => { if (a.kalite) kalite.value = a.kalite; tazele(); },
    /** Kaba boyut tahmini (bayt); içerik karmaşıklığına göre değişir. */
    tahmin: (w, h, fps, sn) => { const k = kalite.value;
      const b = k === 'bitrate' ? bitrate.value * 1000 : w * h * fps * CODK[codec.value] * (k === 'ozel' ? .12 * 2 ** ((18 - crf.value) / 6) : BPP[k]);
      return (b + (sessiz.checked ? 0 : 192000)) * sn / 8; },
  };
}
