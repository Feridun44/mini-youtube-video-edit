// Linkten Video penceresi: sekmeler, ortak medya şeridi, açılış
import {$, S, api, canli, dene, dinle, dosyaYukle, el, medyaSil, medyaYenile, mesaj, sec, sekmeAc, sure, yay, yokla, yuzde} from './ortak.js';

const box = $('lvBox'), SEKME = [['link', 'Linkten Aktar', 'lvLink'], ['kalite', 'Kalite Artır', 'lvKalite'], ['kes', 'Kes ve Dönüştür', 'lvKes'], ['toplu', 'Toplu İşlem', 'lvToplu'], ['gecmis', 'İşlem Geçmişi', 'lvGecmis']];
box.innerHTML = `<header><h2 id="lvBaslik">Linkten Video</h2><div role="tablist" id="lvSekme" aria-label="Bölümler"></div><button id="lvKapat" class="ghost" aria-label="Kapat">×</button></header>
<div id="lvSerit" aria-label="Medya kütüphanesi"></div><div id="lvGovde"></div><p id="lvMsg" role="status"></p><input type="file" id="lvSecici" accept="video/*,.mkv,.avi,.flv,.ts" multiple hidden>`;
for (const [ad, baslik, id] of SEKME){
  $('lvSekme').append(el('button', {id: 'sk_' + ad, role: 'tab', textContent: baslik, 'aria-controls': id, onclick: () => sekmeAc(ad)}));
  $('lvGovde').append(el('div', {id, role: 'tabpanel', 'aria-labelledby': 'sk_' + ad, hidden: true}));
}
await import('./link.js');
const kalite = await import('./kalite.js'), kes = await import('./kes.js');
await import('./toplu.js');

function serit(){
  $('lvSerit').hidden = !S.medya.length || ['toplu', 'gecmis'].includes(S.sekme);
  $('lvSerit').replaceChildren(...S.medya.map(m => el('div', {className: 'lvM' + (m.id === S.secili ? ' sec' : '')},
    el('button', {onclick: () => sec(m.id), 'aria-pressed': String(m.id === S.secili), title: m.ad}, el('img', {src: `/api/media/${m.id}/kapak`, alt: ''}), el('span', {}, el('b', {textContent: m.ad}), el('small', {textContent: `${m.bilgi.w}×${m.bilgi.h} · ${sure(m.bilgi.sure)}`}))),
    el('button', {className: 'ghost', textContent: '×', 'aria-label': m.ad + ' videosunu kütüphaneden sil', onclick: dene(() => medyaSil(m))}))));
}
dinle(ne => {
  if (ne === 'medya' || ne === 'secili' || ne === 'sekme') serit();
  if (ne === 'sekme') for (const [ad, , id] of SEKME){ const a = ad === S.sekme; $(id).hidden = !a; $('sk_' + ad).setAttribute('aria-selected', String(a)); $('sk_' + ad).tabIndex = a ? 0 : -1; }
  if (ne === 'isler'){ const i = S.isler.find(x => canli(x) && x.durum !== 'bekliyor'), y = i && yuzde(i); $('lvOpen').textContent = 'Linkten Video' + (i ? ` · ${y == null ? '…' : '%' + Math.floor(y)}` : ''); }
});
$('lvSekme').onkeydown = e => { const y = {ArrowRight: 1, ArrowLeft: -1}[e.key]; if (!y) return; e.stopPropagation(); const n = SEKME.findIndex(s => s[0] === S.sekme); sekmeAc(SEKME[(n + y + SEKME.length) % SEKME.length][0]); $('sk_' + S.sekme).focus(); };
const dosyalar = dene(async l => { for (const f of l) await dosyaYukle(f); });
$('lvSecici').onchange = e => { const l = [...e.target.files]; e.target.value = ''; dosyalar(l); };
box.addEventListener('dragover', e => { e.preventDefault(); e.stopPropagation(); });
box.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation(); if (S.bilgi) dosyalar([...e.dataTransfer.files]); });
box.addEventListener('keydown', e => { e.stopPropagation(); if (e.target.matches('input,select,textarea,button,summary') || e.metaKey || e.ctrlKey) return; ({kalite, kes})[S.sekme]?.tus(e); });
$('lvKapat').onclick = () => box.close();
box.addEventListener('close', () => { for (const v of box.querySelectorAll('video')) v.pause(); });

const ac = sekme => dene(async () => {
  if (!box.open) box.showModal();
  if (!S.bilgi){
    mesaj('Hazırlanıyor…');
    try { S.bilgi = await api('bilgi'); } catch(e){ sekmeAc(sekme); throw e; }
    mesaj(''); yay('bilgi');
    const e = S.bilgi.eksik; if (e.length) mesaj(`Eksik program: ${e.join(', ')}. ${e.includes('ffmpeg') ? 'Video işlenemez. ' : ''}Mac'te terminalde "brew install ${e.map(x => x === 'ffprobe' ? 'ffmpeg' : x).filter((x, i, l) => l.indexOf(x) === i).join(' ')}" çalıştırıp siteyi yeniden başlat.`, true);
    await medyaYenile(); await yokla();
  }
  sekmeAc(sekme || S.sekme);
})();
$('lvOpen').onclick = () => ac(); $('kaOpen').onclick = () => ac('kalite');
