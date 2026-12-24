// 1. sekme: bağlantı analizi, kaynak kalitesi seçimi, medya bilgi kartı
import {$, K, S, api, bitsin, boyut, dene, dinle, dosyaYukle, editordeAc, el, isBaslat, isSatiri, kaydet, medyaUrl, mesaj, mp3Indir, oranAdi, sec, secili, sekmeAc, sure} from './ortak.js';

const kok = $('lvLink');
kok.innerHTML = `
<div class="lvGiris"><input type="text" id="lvUrl" inputmode="url" autocomplete="off" spellcheck="false" placeholder="Video bağlantısını buraya yapıştır..." aria-label="Video bağlantısı">
  <button id="lvYapistir">Yapıştır</button><button id="lvAnaliz" class="primary">Bağlantıyı Analiz Et</button><button id="lvTemizle">Temizle</button><button id="lvDosya">Bilgisayardan Yükle</button><button id="lvKlip" hidden>Kurgudaki klibi kullan</button></div>
<p class="hint" id="lvPlatform" role="status"></p>
<div id="lvSonuc"></div><ul class="lvListe" id="lvAktarma"></ul>
<div id="lvKart"></div>
<details id="lvDestek"><summary>Hangi siteler destekleniyor?</summary><div></div></details>`;

function platform(link){
  let u; try { u = new URL(link.includes('://') ? link : 'https://' + link); } catch(e){ return null; }
  const a = u.hostname.toLowerCase();
  return a.includes('.') ? S.bilgi.platformlar.find(p => p.alanlar.some(x => a === x || a.endsWith('.' + x))) || S.bilgi.platformlar.find(p => p.kod === 'dogrudan') : null;
}
function platformYaz(){
  const v = $('lvUrl').value.trim(), p = v && S.bilgi ? platform(v) : null;
  $('lvPlatform').textContent = !v ? 'Yalnızca kendi içeriğini ya da izinli içeriği aktar. Dosyalar bilgisayarında kalır.' : !p ? 'Bağlantı tanınmadı.' : `${p.ad}: ${p.aciklama}`;
}
let sira = 0;   // yalnız en son istenen analiz gösterilir
const git = dene(async () => {
  const url = $('lvUrl').value.trim();
  if (!url){ $('lvUrl').focus(); throw new Error('Önce bir bağlantı yapıştır.'); }
  const n = ++sira;
  $('lvAnaliz').disabled = true; $('lvSonuc').replaceChildren(); mesaj('Bağlantı analiz ediliyor…');
  try { const a = await api('media/analyze', {url}); if (n === sira){ mesaj(''); sonucYaz(url, a); } }
  catch(e){ if (n === sira) throw e; }
  finally { if (n === sira) $('lvAnaliz').disabled = false; }
});

async function aktar(url, secenek){
  const i = await isBaslat('media/import', {url, secenek}), b = await bitsin(i.id);
  if (!b || b.durum === 'iptal') throw new Error('Aktarma iptal edildi.');
  if (b.durum === 'hata') throw new Error(b.hata);
  const m = S.medya.find(x => x.id === b.medya);
  if (S.sekme === 'link') sec(m.id);   // başka sekmede çalışırken seçili video değişmesin
  mesaj('Video kütüphaneye eklendi.'); return m;
}
function sonucYaz(url, a){
  if (!a.indirilir){
    $('lvSonuc').replaceChildren(el('div', {className: 'card'}, el('h3', {textContent: a.platformAd}), el('p', {textContent: a.aciklama}), el('button', {textContent: 'Bilgisayardan Yükle', onclick: () => $('lvSecici').click()})));
    return;
  }
  const grup = 'k' + Date.now(), enb = Math.max(0, ...a.secenekler.map(s => s.w ? Math.min(s.w, s.h) : 0));
  const satir = s => el('label', {className: 'lvSec'}, el('input', {type: 'radio', name: grup, value: s.id, checked: s.id === a.varsayilan}),
    el('b', {textContent: s.ad}), el('span', {textContent: [s.w && `${s.w}×${s.h}`, s.fps && `${Math.round(s.fps)} fps`, s.codec, s.format, s.boyut ? `${s.tahmini ? '~' : ''}${boyut(s.boyut)}${s.tahmini ? ' (tahmini)' : ''}` : 'boyut bilinmiyor'].filter(Boolean).join(' · ')}),
    el('small', {textContent: s.uyumlu ? 'Orijinal' : 'Orijinal · eski cihazlar açamayabilir'}));
  const secim = () => $('lvSonuc').querySelector('input:checked')?.value;
  const d = (ad, f, c = '') => el('button', {textContent: ad, className: c, onclick: async e => { const l = $('lvSonuc').querySelectorAll('button'); l.forEach(b => b.disabled = true); await dene(f)(e); l.forEach(b => b.disabled = false); }});
  const ai = [1080, 1440, 2160].filter(k => enb && k > enb);
  $('lvSonuc').replaceChildren(el('div', {className: 'card lvOnce'},
    a.kapak && el('img', {src: a.kapak, alt: ''}),
    el('div', {}, el('h3', {textContent: a.baslik}), el('p', {className: 'hint', textContent: [a.platformAd, a.sure && sure(a.sure)].filter(Boolean).join(' · ')}),
      el('h3', {textContent: 'Kaynakta bulunan kaliteler'}), el('div', {className: 'lvSecler'}, a.secenekler.map(satir)),
      ai.length > 0 && [el('h3', {textContent: 'AI ile büyüt (orijinal değildir)'}), el('div', {className: 'lvEylem'}, ai.map(k => d(`${k}p AI`, async () => { const m = await aktar(url, secim()); sec(m.id); sekmeAc('kalite'); setTimeout(() => yayHedef(k)); })))],
      el('div', {className: 'lvEylem', style: 'margin-top:14px'}, d('Aktar', () => aktar(url, secim()), 'primary'), d('Videoyu indir', async () => { const m = await aktar(url, secim()); kaydet(medyaUrl(m) + '?indir'); }), d('MP3 indir', () => mp3Indir({url}))))));
}
const yayHedef = k => document.dispatchEvent(new CustomEvent('lv-hedef', {detail: k + 'p'}));

export function bilgiSatirlari(m){
  const b = m.bilgi;
  return [['Kaynak', m.kaynak], ['Süre', sure(b.sure)], ['Çözünürlük', `${b.w}×${b.h}`], ['Oran', `${oranAdi(b.w, b.h)} · ${b.w > b.h ? 'yatay' : b.w < b.h ? 'dikey' : 'kare'}`],
    ['FPS', b.fps + (b.degisken ? ' (değişken)' : '')], ['Codec', b.codec], ['Bitrate', b.bitrate ? (b.bitrate/1e6).toFixed(2) + ' Mb/sn' : 'bilinmiyor'], ['Dosya biçimi', b.kap === 'mov' ? 'mp4/mov' : b.kap],
    ['Dosya boyutu', boyut(b.boyut)], ['Renk uzayı', b.renk || 'belirtilmemiş'], ['Aralık', b.hdr ? 'HDR' : 'SDR'], ['Ses', b.ses ? `${b.ses}, ${b.sesKanal === 1 ? 'mono' : b.sesKanal === 2 ? 'stereo' : b.sesKanal + ' kanal'}` : 'yok']];
}
export const dl = l => l.flatMap(([k, v]) => [el('dt', {textContent: k}), el('dd', {textContent: v})]);

function kart(){
  const m = secili(), b = m?.bilgi; let v;
  if (!m){ $('lvKart').replaceChildren(el('p', {className: 'lvBos hint', textContent: 'Henüz video yok. Bağlantı yapıştır, dosya yükle ya da videoyu buraya sürükle.'})); return; }
  const d = (ad, f, c = '') => el('button', {textContent: ad, className: c, onclick: dene(f)});
  $('lvKart').replaceChildren(el('div', {className: 'card lvMedya'},
    v = el('video', {src: medyaUrl(m), poster: `/api/media/${m.id}/kapak`, controls: true, preload: 'none', playsInline: true, onerror: () => { if (v.isConnected) mesaj('Tarayıcın bu biçimi oynatamıyor. İşleme ve dönüştürme etkilenmez.'); }}),
    el('div', {}, el('h3', {textContent: m.ad}), el('dl', {className: 'lvBilgi'}, dl(bilgiSatirlari(m))),
      el('div', {className: 'lvEylem'}, d('Önizle', () => v.play()), d('Videoyu indir', () => kaydet(medyaUrl(m) + '?indir')), b.ses && d('MP3 indir', () => mp3Indir({medya: m.id})), d('Editörde Aç', () => editordeAc(medyaUrl(m), /\.\w{2,4}$/.test(m.ad) ? m.ad : m.ad + '.mp4')),
        d('AI ile İyileştir', () => sekmeAc('kalite'), 'primary'), d('Kes', () => sekmeAc('kes')), d('Formata Dönüştür', () => { sekmeAc('kes'); $('kcKod').scrollIntoView({block: 'center'}); }),
        d('Shorts Oluştur', () => { sekmeAc('kes'); document.dispatchEvent(new Event('lv-shorts')); })))));
}
$('lvUrl').oninput = platformYaz;
$('lvUrl').onkeydown = e => { if (e.key === 'Enter') git(); };
$('lvAnaliz').onclick = git;
// Yapıştırınca analiz kendiliğinden başlar
const kendiliginden = () => { platformYaz(); const v = $('lvUrl').value.trim(); if (v && S.bilgi && platform(v)) git(); };
$('lvUrl').onpaste = () => setTimeout(kendiliginden);
$('lvTemizle').onclick = () => { sira++; $('lvAnaliz').disabled = false; $('lvUrl').value = ''; $('lvSonuc').replaceChildren(); platformYaz(); mesaj(''); $('lvUrl').focus(); };
$('lvYapistir').onclick = dene(async () => {
  let t; try { t = await navigator.clipboard.readText(); } catch(e){ $('lvUrl').focus(); throw new Error('Tarayıcı panoya izin vermedi. Alana tıklayıp Cmd/Ctrl+V ile yapıştır.'); }
  $('lvUrl').value = t.trim().slice(0, 4000); kendiliginden();
});
$('lvDosya').onclick = () => $('lvSecici').click();
$('lvKlip').onclick = dene(async () => { const c = K.secili(); if (!c) return; const b = await (await fetch(c.src)).blob(); await dosyaYukle(new File([b], c.ad, {type: b.type})); });
dinle(ne => {
  if (ne === 'bilgi'){
    platformYaz();
    $('lvDestek').lastElementChild.replaceChildren(el('ul', {}, S.bilgi.platformlar.map(p => el('li', {}, el('b', {textContent: `${p.ad}: ${p.indirilir ? 'aktarılır' : 'yalnızca tanınır'}. `}), p.aciklama))));
  }
  if (ne === 'secili') kart();
  if (ne === 'sekme') $('lvKlip').hidden = !K.secili();
  if (ne === 'isler') $('lvAktarma').replaceChildren(...S.isler.filter(i => ['aktar', 'mp3'].includes(i.tur) && i.durum !== 'bitti').map(i => isSatiri(i)));
});
