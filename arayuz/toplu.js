// 4. ve 5. sekme: toplu işlem kuyruğu ve işlem geçmişi
import {$, DURUM, S, TUR, api, boyut, canli, dene, dinle, el, gecmis, gecmisYaz, isBaslat, isIndir, isSatiri, medyaYenile, mesaj, sure, yokla} from './ortak.js';
import {profilAyari, profiller} from './kalite.js';

$('lvToplu').innerHTML = `
<label for="tpLink">Bağlantılar (her satıra bir tane)</label><textarea id="tpLink" rows="3" spellcheck="false"></textarea>
<div class="lvEylem"><button id="tpAktar" class="primary">Bağlantıları aktar</button><button id="tpDosya">Bilgisayardan yükle</button></div>
<h3>Videolar</h3><div class="lvEylem"><label class="lvTik"><input type="checkbox" id="tpTum"> Hepsini seç</label><select id="tpProf" aria-label="Bütün videolar için profil"></select><button id="tpUygula">Profili hepsine uygula</button>
  <select id="tpRes" aria-label="Çözünürlük"><option value="">Profilin çözünürlüğü</option><option value="1080p">1080p</option><option value="1440p">1440p</option><option value="2160p">2160p</option></select><button id="tpBasla" class="primary">Seçilenleri işle</button></div>
<ul class="lvListe" id="tpMedya"></ul>
<h3>Kuyruk</h3><p class="hint">AI ve dışa aktarma işleri bilgisayarı yormamak için sırayla yürür. Bağlantı aktarmaları ayrı sıradadır.</p>
<div class="lvEylem"><button id="tpIptal" class="danger">Tümünü iptal et</button><button id="tpIndir">Tamamlananları indir</button></div><ul class="lvListe" id="tpKuyruk"></ul>`;
$('lvGecmis').innerHTML = `<div class="lvEylem"><button id="gcTemizle" class="danger">Geçici Dosyaları Temizle</button><button id="gcSil">Geçmiş listesini sil</button></div>
<p class="hint">Dosyalar sen indirene kadar geçici klasörde durur: sayfa kapandıktan 30 dakika sonra, indirilmemiş sonuçlar 24 saat sonra, sunucu kapanınca hemen silinir. Bu liste yalnızca bu tarayıcıda tutulur, bağlantı adresleri kaydedilmez.</p><ul class="lvListe" id="gcListe"></ul>`;

const secim = new Map();   // medya id -> {sec, prof}; her video farklı profil alabilir
const kayit = m => { if (!secim.has(m.id)) secim.set(m.id, {sec: true, prof: 'auto'}); return secim.get(m.id); };
const profSec = (v, f) => { const s = el('select', {'aria-label': 'Profil', onchange: e => f(e.target.value)}, Object.entries(profiller()).map(([k, p]) => new Option(p.ad, k))); s.value = v; return s; };
function medyaCiz(){
  $('tpMedya').replaceChildren(...S.medya.map(m => { const k = kayit(m);
    return el('li', {className: 'lvIs'}, el('label', {className: 'lvTik'}, el('input', {type: 'checkbox', checked: k.sec, onchange: e => { k.sec = e.target.checked; tum(); }}), el('img', {src: `/api/media/${m.id}/kapak`, alt: '', loading: 'lazy'}),
      el('span', {}, el('strong', {textContent: m.ad}), el('small', {textContent: `${m.bilgi.w}×${m.bilgi.h} · ${sure(m.bilgi.sure)} · ${boyut(m.bilgi.boyut)}`}))), profSec(k.prof, v => { k.prof = v; })); }));
  if (!S.medya.length) $('tpMedya').append(el('li', {className: 'hint', textContent: 'Kütüphanede video yok.'}));
  tum();
}
const tum = () => { $('tpTum').checked = S.medya.length > 0 && S.medya.every(m => kayit(m).sec); $('tpBasla').disabled = !S.medya.some(m => kayit(m).sec); };
$('tpTum').onchange = e => { S.medya.forEach(m => { kayit(m).sec = e.target.checked; }); medyaCiz(); };
$('tpUygula').onclick = () => { S.medya.forEach(m => { kayit(m).prof = $('tpProf').value; }); medyaCiz(); };
$('tpDosya').onclick = () => $('lvSecici').click();
$('tpAktar').onclick = dene(async () => {
  const l = [...new Set($('tpLink').value.split(/\s+/).filter(Boolean))], kalan = [], hata = [];
  if (!l.length) throw new Error('Önce en az bir bağlantı yapıştır.');
  for (const url of l) try { await isBaslat('media/import', {url}); } catch(e){ kalan.push(url); hata.push(e.message); }
  $('tpLink').value = kalan.join('\n');
  if (hata.length) throw new Error(`${hata.length} bağlantı eklenemedi: ${[...new Set(hata)].join(' ')}`);
});
$('tpBasla').onclick = dene(async () => {
  const l = S.medya.filter(m => kayit(m).sec), hata = []; $('tpBasla').disabled = true;
  try {
    for (const m of l) try {
      const a = {...await profilAyari(kayit(m).prof, m)};
      if (m.bilgi.w * m.bilgi.h > S.bilgi.azamiAi || !S.bilgi.modeller[a.model].var) throw new Error(m.bilgi.w * m.bilgi.h > S.bilgi.azamiAi ? 'AI için çok büyük (en fazla Full HD).' : 'seçilen AI modeli kurulu değil.');
      if ($('tpRes').value) a.cozunurluk = $('tpRes').value;
      await isBaslat('video/enhance', {medya: m.id, ayar: a}); kayit(m).sec = false;
    } catch(e){ hata.push(`${m.ad}: ${e.message}`); }
  } finally { medyaCiz(); }
  if (hata.length) throw new Error(hata.join(' ')); mesaj(`${l.length} video kuyruğa eklendi.`);
});
$('tpIptal').onclick = dene(async () => { await api('jobs/cancel', {}); await yokla(); });
$('tpIndir').onclick = dene(async () => { const l = S.isler.filter(i => i.durum === 'bitti' && ['iyilestir', 'disaaktar'].includes(i.tur)); if (!l.length) throw new Error('Tamamlanan iş yok.');
  for (const i of l){ isIndir(i); await new Promise(r => setTimeout(r, 700)); } mesaj(`${l.length} dosya indiriliyor. Tarayıcı birden fazla indirme için izin isteyebilir.`); });

function gecmisCiz(){
  const l = gecmis();
  $('gcListe').replaceChildren(...l.map(k => { const i = S.isler.find(x => x.id === k.id);
    if (i && !canli(i)) return isSatiri(i);
    const f = k.filtreler && Object.keys(k.filtreler).join(', ');
    return el('li', {className: 'lvIs', veri: {durum: k.durum}}, el('div', {}, el('strong', {textContent: k.ad}), el('small', {textContent: [TUR[k.tur], new Date(k.zaman).toLocaleString('tr-TR'), DURUM[k.durum], k.hata, k.w && `${k.w}×${k.h}`, k.durum === 'bitti' && k.boyut && boyut(k.boyut), k.gecen && sure(k.gecen), k.model, f, 'dosya artık yok'].filter(Boolean).join(' · ')}))); }));
  if (!l.length) $('gcListe').append(el('li', {className: 'hint', textContent: 'Henüz işlem yok.'}));
}
$('gcTemizle').onclick = dene(async () => {
  if (S.isler.some(canli)) throw new Error('Süren iş var. Önce bitmesini bekle ya da iptal et.');
  if (!confirm('Kütüphanedeki videolar ve indirmediğin sonuçlar silinecek. Bilgisayarındaki asıl dosyalara dokunulmaz. Devam edilsin mi?')) return;
  await api('jobs', null, 'DELETE'); const r = await api('media', null, 'DELETE'); await yokla(); await medyaYenile(); mesaj(`Geçici dosyalar silindi (${r.silinen} video).`);
});
$('gcSil').onclick = () => { if (confirm('Geçmiş listesi silinsin mi? Dosyalar etkilenmez.')) gecmisYaz([]); };
let kuyrukIz = '';
dinle(ne => {
  if (ne === 'bilgi') $('tpProf').replaceChildren(...Object.entries(profiller()).map(([k, p]) => new Option(p.ad, k)));
  if (!S.bilgi) return;
  if (ne === 'medya') medyaCiz();
  if (ne === 'isler') $('tpKuyruk').replaceChildren(...S.isler.filter(i => i.tur !== 'onizleme').map(i => isSatiri(i, true)));
  const iz = S.isler.filter(i => !canli(i)).map(i => i.id + i.durum).join();
  if (ne === 'gecmis' || ne === 'isler' && iz !== kuyrukIz){ kuyrukIz = iz; gecmisCiz(); }
});
