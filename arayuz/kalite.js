// 2. sekme: AI kalite artırma ve önce/sonra karşılaştırması
import {$, S, analizEt, bitsin, boyut, canli, dene, dinle, editordeAc, el, isBaslat, isIndir, isKomut, ilerleme, kodlamaPaneli, medyaUrl, mesaj, saat, secili, sonucuDuzenle, sure, yuzde} from './ortak.js';
import {dl} from './link.js';

$('lvKalite').innerHTML = `
<div class="kaMain">
  <section class="kaSide" aria-label="Analiz ve profiller">
    <button id="kaMagic" class="primary" style="width:100%">Tek Tuşla Maksimum Kalite</button><p class="hint">Videoyu ölçer, ayarları seçer ve önizleme hazırlar. Tüm video ancak sen onaylayınca işlenir.</p>
    <h3>Hazır profiller</h3><div id="kaProf"></div>
    <h3>Ölçümler</h3><dl class="lvBilgi" id="kaOlcum"></dl><p class="hint" id="kaOlcumNot"></p>
  </section>
  <section class="kaMid" aria-label="Karşılaştırma">
    <div id="kaStage"><div id="kaIn"><video id="kaA" muted playsinline></video><video id="kaB" playsinline hidden></video><div id="kaLine" hidden></div>
      <span class="kaTag" id="kaTagA" style="left:8px">Orijinal</span><span class="kaTag" id="kaTagB" style="right:8px" hidden>İyileştirilmiş</span></div></div>
    <div class="kaBar">
      <button id="kaPrev" aria-label="Önceki kare">‹</button><button id="kaPlay">Oynat</button><button id="kaNext" aria-label="Sonraki kare">›</button>
      <input type="range" id="kaSeek" min="0" max="1000" value="0" aria-label="Video konumu"><span class="mono" id="kaTime">0:00.00</span>
      <button id="kaBack" hidden>Tüm videoya dön</button>
      <select id="kaZoom" aria-label="Yakınlaştırma"><option value="0">Sığdır</option><option value="1">%100</option><option value="2">%200</option><option value="4">%400</option></select>
      <button id="kaFull">Tam ekran</button>
      <span id="kaCmpBox" hidden><select id="kaGor" aria-label="Karşılaştırma görünümü"><option value="bol">Kaydırıcı</option><option value="yan">Yan yana</option></select>
        <input type="range" id="kaCmp" min="0" max="100" value="50" aria-label="Karşılaştırma çizgisi"><button id="kaOrj" title="Basılı tut">Orijinali göster</button></span>
    </div>
  </section>
  <section class="kaSide" aria-label="Ayarlar">
    <h3>Model ve çözünürlük</h3>
    <label for="kaModel">AI modeli</label><select id="kaModel"></select><p class="hint" id="kaModelNote"></p>
    <label for="kaRes">Çözünürlük</label>
    <select id="kaRes"><option value="orijinal">Orijinal (1x)</option><option value="2x">2x</option><option value="3x">3x</option><option value="4x">4x</option>
      <option value="720p">720p</option><option value="1080p">1080p Full HD</option><option value="1440p">1440p QHD</option><option value="2160p">2160p 4K</option><option value="ozel">Özel</option></select>
    <input type="number" id="kaResN" min="144" max="2160" value="1080" aria-label="Kısa kenar (piksel)" hidden style="margin-top:6px">
    <label for="kaPerf">Performans</label><select id="kaPerf"></select><p class="hint" id="kaPerfNote"></p>
    <div class="kaF"><label for="kaAi">AI gücü<output id="kaAiV"></output></label><input type="range" id="kaAi" min="10" max="100"></div>
    <p class="hint">Düşürürsen orijinal görüntü daha çok karışır, yapay görünüm azalır.</p>
    <div id="kaSarBox"><div class="kaF"><label for="kaSar"><input type="checkbox" id="kaSar"><span>Sarsıntı bulanıklığını gider (AI)</span></label></div>
    <p class="hint" id="kaSarNot"></p></div>
    <h3>Filtreler <button id="kaFilSifir" class="ghost">Sıfırla</button></h3><div id="kaFil"></div>
    <h3>Çıktı</h3><div id="kaKod"></div>
    <p class="hint">AI FPS artırma, yüz iyileştirme ve odak kaçması düzeltme yok.</p>
  </section>
</div>
<div id="kaFoot">
  <div id="kaState" role="status"><span id="kaMsg"></span><progress id="kaProg" max="100" hidden aria-label="İşlem ilerlemesi"></progress><span id="kaEst" class="hint"></span></div>
  <select id="kaLen" aria-label="Önizleme uzunluğu"><option value="0">Tek kare</option><option value="3" selected>3 sn</option><option value="5">5 sn</option><option value="10">10 sn</option></select>
  <button id="kaPreview">Önizleme oluştur</button><button id="kaRun" class="primary">Kaliteyi artır</button><button id="kaCancel" class="danger" hidden>İşlemi iptal et</button>
  <button id="kaSave" hidden>Videoyu İndir</button><button id="kaAdd" hidden>Editörde Aç</button><button id="kaTekrar" hidden>Tekrar Düzenle</button>
</div>`;

const A = $('kaA'), B = $('kaB');
let prof = 'auto', is = null, tam = null, gorulen = null, onizBas = null, kod = null, hazirlanan = null;

const SAR = () => S.bilgi.sarsinti || {};   // güncellemeden sonra yeniden başlatılmamış sunucu bunu bildirmez

// ---------- ayarlar ----------
function oku(){
  const f = {}; for (const k in S.bilgi.filtreler) f[k] = $('kaC_' + k).checked ? +$('kaR_' + k).value : 0;
  const {kalite, ...c} = kod.oku(), a = {...c, cikti: kalite, model: $('kaModel').value, cozunurluk: $('kaRes').value, performans: $('kaPerf').value, ai: +$('kaAi').value, sarsinti: $('kaSar').checked, filtre: f};
  if (a.cozunurluk === 'ozel') a.ozel = +$('kaResN').value;
  return a;
}
function yaz(a){
  const M = S.bilgi.modeller, m = secili();
  $('kaModel').value = m && m.bilgi.w * m.bilgi.h > S.bilgi.azamiAi ? 'yok' : M[a.model].var ? a.model : M.hizli.var ? 'hizli' : 'yok';
  $('kaRes').value = a.cozunurluk; $('kaAi').value = a.ai; kod.yaz({kalite: a.cikti});
  for (const k in S.bilgi.filtreler){ const v = a.filtre[k] || 0; $('kaC_' + k).checked = v > 0; $('kaR_' + k).value = v || 20; }
  ui();
}
/** Bir profilin ayarı; "auto" videonun ölçümünden gelir. Toplu işlem de bunu kullanır. */
export async function profilAyari(k, m){ return k === 'auto' ? (await analizEt(m)).oneri : S.bilgi.profiller[k].ayar; }
export const profiller = () => ({auto: {ad: 'Otomatik', not: 'Analize göre ayarları seçer.'}, ...S.bilgi.profiller});
const profilSec = dene(async k => { prof = k; const m = secili(); if (k === 'auto' && !m) return ui(); const a = await profilAyari(k, m); if (prof === k && m === secili()) yaz(a); });

function hedef(b){
  const r = $('kaRes').value, x = {orijinal: 1, '2x': 2, '3x': 3, '4x': 4}[r], kisa = r === 'ozel' ? +$('kaResN').value : parseInt(r);
  let k = x || Math.min(kisa / Math.min(b.w, b.h), kisa * 16 / 9 / Math.max(b.w, b.h));
  k = Math.min(k, Math.max(1, 3840 / Math.max(b.w, b.h)), Math.max(1, 2160 / Math.min(b.w, b.h)));
  return [Math.round(b.w * k / 2) * 2, Math.round(b.h * k / 2) * 2];
}
const karolar = n => n <= 384 ? 1 : Math.ceil((n - 384) / 320) + 1;   // araclar/netlestir.swift ile aynı bölme
const tahmin = (b, kare) => ($('kaSar').checked ? karolar(b.w) * karolar(b.h) * kare * SAR().karoSn : 0) + b.w * b.h * kare / S.bilgi.modeller[$('kaModel').value].hiz * ($('kaPerf').value === 'eco' ? 1.5 : 1) + 2;
function ui(){
  if (!kod) return;
  const m = secili(), M = S.bilgi.modeller[$('kaModel').value], ai = $('kaModel').value !== 'yok', mesgul = is && canli(is);
  $('kaModelNote').textContent = M.not; $('kaPerfNote').textContent = S.bilgi.performans[$('kaPerf').value].not;
  $('kaResN').hidden = $('kaRes').value !== 'ozel'; $('kaAi').disabled = !ai || $('kaSar').checked;
  $('kaSarBox').hidden = !SAR().mac; $('kaSar').disabled = !SAR().var;
  $('kaSarNot').textContent = SAR().var ? 'Yalnızca el titremesiyle bulanmış videoda aç: net videoda ince dokuyu yumuşatır, odak kaçmasını düzeltmez. Açıkken AI gücü kullanılmaz. Önce tek kare önizlemeye bak.' : 'Kurulu değil. Kurulum README dosyasında.';
  $('kaAiV').textContent = '%' + $('kaAi').value;
  for (const k in S.bilgi.filtreler){ $('kaR_' + k).disabled = !$('kaC_' + k).checked; $('kaO_' + k).textContent = $('kaC_' + k).checked ? $('kaR_' + k).value : 'Kapalı'; }
  $('kaProf').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.p === prof)));
  for (const id of ['kaPreview', 'kaRun', 'kaMagic']) $(id).disabled = !m || mesgul || !!S.bilgi.eksik.filter(x => x !== 'yt-dlp').length;
  for (const id of ['kaPrev', 'kaPlay', 'kaNext', 'kaSeek', 'kaFull']) $(id).disabled = !m;
  $('kaRun').textContent = is?.onizleme && is.durum === 'bitti' ? 'Onayla, tüm videoyu işle' : ai || $('kaSar').checked ? 'Kaliteyi artır' : 'Klasik büyüt (AI değil)';
  $('kaCancel').hidden = !mesgul; $('kaProg').hidden = !mesgul;
  $('kaSave').hidden = $('kaAdd').hidden = $('kaTekrar').hidden = !tam || mesgul;
  if (mesgul){ const y = yuzde(is); if (y == null) $('kaProg').removeAttribute('value'); else $('kaProg').value = y; $('kaMsg').textContent = `${is.onizleme ? 'Önizleme' : 'Video'}: ${ilerleme(is)}`; }
  $('kaEst').textContent = '';
  if (m && !mesgul){ const b = m.bilgi, n = +$('kaLen').value, [w, h] = hedef(b);
    $('kaEst').textContent = `Çıktı ${w}×${h}, yaklaşık ${boyut(kod.tahmin(w, h, b.fps, b.sure))}. Tahmini süre: önizleme ${sure(tahmin(b, n ? n * b.fps : 1))}, tüm video ${sure(tahmin(b, b.kare))}.`; }
}

// ---------- oynatıcı ----------
const ana = () => B.hidden ? A : B;
const kareSn = () => { const m = secili(); return 1 / (onizBas != null && is?.toplam === 1 ? 1 : m ? m.bilgi.fps : 30); };
function koy(v, u){ if (u) v.src = u; else v.removeAttribute('src'); v.load(); }
function goster(once, sonra, bas = null){
  dur(); onizBas = bas; koy(A, once); koy(B, sonra); A.muted = !!sonra;
  B.hidden = $('kaTagB').hidden = $('kaCmpBox').hidden = !sonra; $('kaBack').hidden = bas == null && !sonra; bol(50); gorunum();
}
function gorunum(){ const yan = $('kaGor').value === 'yan' && !B.hidden; $('kaIn').classList.toggle('yan', yan); $('kaLine').hidden = B.hidden || yan; $('kaCmp').hidden = yan; bol(+$('kaCmp').value); boyutla(); }
function boyutla(){
  const m = secili(); if (!m) return;
  const w = !B.hidden && B.videoWidth || m.bilgi.w, h = !B.hidden && B.videoHeight || m.bilgi.h, z = +$('kaZoom').value, s = $('kaStage'), c = $('kaIn').classList.contains('yan') ? 2 : 1;
  const k = z ? z / devicePixelRatio : Math.min(s.clientWidth / (w * c), s.clientHeight / h);   // %100: çıktının gerçek pikseli
  $('kaIn').style.width = w * k * c + 'px'; $('kaIn').style.height = h * k + 'px';
}
function bol(p){ p = Math.max(0, Math.min(100, p)); $('kaCmp').value = p; B.style.clipPath = $('kaIn').classList.contains('yan') ? '' : `inset(0 0 0 ${p}%)`; $('kaLine').style.left = p + '%'; }
function git(t){ const d = ana().duration || 0; t = Math.max(0, Math.min(t, Math.max(0, d - 0.001))); A.currentTime = t; if (!B.hidden) B.currentTime = t; }
function dur(){ A.pause(); B.pause(); if (!B.hidden && B.readyState) A.currentTime = B.currentTime; $('kaPlay').textContent = 'Oynat'; }
function oynat(){
  if ($('kaPlay').disabled) return;
  if (!ana().paused) return dur();
  if (ana().ended) git(0);
  $('kaPlay').textContent = 'Durdur'; A.play().catch(() => dur()); if (!B.hidden) B.play().catch(() => dur());
}
const adim = y => { dur(); git((Math.floor(ana().currentTime / kareSn() + 1e-3) + y + 0.5) * kareSn()); };
function dongu(){
  if (!$('lvBox').open || S.sekme !== 'kalite') return dur();
  const m = ana(), d = m.duration || 0;
  if (!B.hidden && !B.paused && !A.seeking && Math.abs(A.currentTime - B.currentTime) > 0.06) A.currentTime = B.currentTime;   // iki video aynı karede kalsın
  if (!m.paused || document.activeElement !== $('kaSeek')) $('kaSeek').value = d ? m.currentTime / d * 1000 : 0;
  $('kaTime').textContent = saat(m.currentTime);
  requestAnimationFrame(dongu);
}
A.onended = B.onended = () => { if (ana().ended) dur(); };
A.onerror = () => { if (A.getAttribute('src')) mesaj('Tarayıcın orijinal videoyu oynatamıyor. İşleme etkilenmez; önizleme oluşturup bakabilirsin.'); };
A.onloadedmetadata = B.onloadedmetadata = boyutla;
new ResizeObserver(boyutla).observe($('kaStage'));

// ---------- işlem ----------
async function baslat(onizleme, bas){
  const m = secili(); if (!m) return;
  dur(); bas ??= onizBas ?? A.currentTime ?? 0;
  if (!onizleme) tam = null;
  is = await isBaslat(onizleme ? 'video/preview' : 'video/enhance', {medya: m.id, ayar: oku(), ...(onizleme ? {bas, sure: +$('kaLen').value} : {})});
  ui(); await izle(is, m);
}
async function izle(i, m){
  is = i; ui();
  const b = await bitsin(i.id); is = b || null; ui();
  if (!b || b.durum === 'iptal'){ $('kaMsg').textContent = 'İşlem iptal edildi.'; return; }
  if (b.durum === 'hata'){ $('kaMsg').textContent = ''; throw new Error(b.hata); }
  if (!b.onizleme) tam = b;
  if (secili() === m || secili()?.id === m?.id) goster(b.onizleme ? `/api/jobs/${b.id}/once` : medyaUrl(m), `/api/jobs/${b.id}/izle`, b.onizleme ? b.bas : null);
  const f = Object.entries(b.filtreler).map(([k, v]) => `${k} ${v}`).join(', ');
  $('kaMsg').textContent = `${b.ai || b.sarsinti ? 'AI ile iyileştirildi' : 'Klasik yöntemle büyütüldü (AI değil)'}: ${b.w}×${b.h}${b.toplam > 1 ? `, ${b.fps} fps` : ""}, ${boyut(b.boyut)}, ${sure(b.gecen)}. Model: ${b.model}.${b.sarsinti ? ' Sarsıntı bulanıklığı giderildi.' : ''}${f ? ` Filtreler: ${f}.` : ''}${b.klasik ? ' AI en fazla 4x büyütür, kalanı klasik büyütme tamamladı.' : ''}`;
  ui();
}
$('kaMagic').onclick = dene(async () => {
  const m = secili(); if (!m) return;
  $('kaMagic').disabled = true;
  try { prof = 'auto'; yaz(await profilAyari('auto', m)); } finally { ui(); }
  if ($('kaLen').value === '0') $('kaLen').value = '3';
  await baslat(true, Math.max(0, m.bilgi.sure / 2 - 1.5));
});
$('kaPreview').onclick = dene(() => baslat(true)); $('kaRun').onclick = dene(() => baslat(false));
$('kaCancel').onclick = dene(() => is && isKomut(is, 'cancel'));
$('kaSave').onclick = () => isIndir(tam); $('kaAdd').onclick = dene(() => editordeAc(`/api/jobs/${tam.id}/izle`, tam.dosyaAdi)); $('kaTekrar').onclick = dene(() => sonucuDuzenle(tam, 'kes'));

// ---------- bağlama ----------
async function videoDegisti(){
  const m = secili();
  if (gorulen !== m?.id){ gorulen = m?.id; tam = null; $('kaSar').checked = false; if (is && !canli(is)) is = null; $('kaMsg').textContent = m ? '' : 'Önce bir video ekle.'; goster(m && medyaUrl(m), null); }
  $('kaIn').hidden = !m;
  if (!m){ $('kaOlcum').replaceChildren(); return ui(); }
  if (hazirlanan === m.id) return ui();
  hazirlanan = m.id;
  try {
    const a = await analizEt(m), p = a.puan;
    if (secili() !== m) return;
    $('kaOlcum').replaceChildren(...dl([['Bulanıklık', p.bulaniklik], ['Keskinlik', p.keskinlik], ['Gürültü', p.gurultu], ['Sıkıştırma izi', p.sikistirma], ['Kontrast', p.kontrast], ['Parlaklık', p.parlaklik], ['Doygunluk', p.doygunluk], ['Hareket', p.hareket]]));
    $('kaOlcumNot').textContent = `0-100 arası yaklaşık değerler, videonun ${a.ornek} bölümünden ölçüldü.` + (m.bilgi.hdr ? ' Video HDR; çıktı SDR olur.' : '');
    if (prof === 'auto') yaz(a.oneri); else ui();
  } catch(e){ hazirlanan = null; throw e; }
}
function kur(){
  const D = S.bilgi, sec = (id, l) => $(id).replaceChildren(...l);
  sec('kaModel', Object.entries(D.modeller).map(([k, m]) => { const o = new Option(m.ad + (m.var ? '' : ' (kurulu değil)'), k); o.disabled = !m.var; return o; }));
  sec('kaPerf', Object.entries(D.performans).map(([k, p]) => new Option(p.ad, k))); $('kaPerf').value = 'dengeli';
  sec('kaProf', Object.entries(profiller()).map(([k, p]) => el('button', {veri: {p: k}, onclick: () => profilSec(k)}, p.ad, el('small', {textContent: p.not}))));
  sec('kaFil', Object.entries(D.filtreler).map(([k, f]) => el('div', {className: 'kaF'},
    el('label', {}, el('input', {type: 'checkbox', id: 'kaC_' + k}), el('span', {textContent: f.ad}), el('output', {id: 'kaO_' + k})),
    el('input', {type: 'range', id: 'kaR_' + k, min: 1, max: 100, 'aria-label': f.ad}), el('p', {className: 'hint', textContent: f.not}))));
  kod = kodlamaPaneli(ui); $('kaKod').replaceChildren(kod.kok);
  yaz(D.profiller.dogal.ayar);
  if (!D.modeller.hizli.var) mesaj('AI motoru (Real-ESRGAN) kurulu değil. Yalnızca klasik büyütme çalışır. Kurulum README dosyasında.', true);
}
dinle(ne => {
  if (ne === 'bilgi') kur();
  if (!kod) return;
  if (ne === 'secili' && S.sekme !== 'kalite') { if (gorulen !== S.secili) hazirlanan = null; }
  if ((ne === 'sekme' || ne === 'secili') && S.sekme === 'kalite'){
    if (ne === 'sekme') requestAnimationFrame(dongu);
    dene(videoDegisti)(); boyutla();
    const suren = !is && S.isler.find(i => canli(i) && i.medya === S.secili && ['iyilestir', 'onizleme'].includes(i.tur));
    if (suren) dene(izle)(suren, secili());   // sayfa yenilendiyse süren işe bağlan
  }
  if (ne === 'isler' && is){ is = S.isler.find(i => i.id === is.id) || is; ui(); }
});
document.addEventListener('lv-hedef', e => { $('kaRes').value = e.detail; prof = ''; ui(); });
for (const id of ['kaModel', 'kaRes', 'kaResN', 'kaPerf', 'kaLen']) $(id).addEventListener('input', () => { if (!['kaLen', 'kaPerf'].includes(id)) prof = ''; ui(); });
$('kaSar').onchange = ui;
$('kaAi').oninput = $('kaFil').oninput = () => { prof = ''; ui(); };
$('kaFilSifir').onclick = () => { for (const k in S.bilgi.filtreler) $('kaC_' + k).checked = false; prof = ''; ui(); };
$('kaPlay').onclick = oynat; $('kaPrev').onclick = () => adim(-1); $('kaNext').onclick = () => adim(1);
$('kaSeek').oninput = e => { dur(); git(e.target.value / 1000 * (ana().duration || 0)); };
$('kaBack').onclick = () => { const t = onizBas ?? B.currentTime; if (is && !canli(is)) is = null; goster(medyaUrl(secili()), null); A.addEventListener('loadedmetadata', () => git(t), {once: true}); ui(); };
$('kaZoom').onchange = boyutla; $('kaGor').onchange = gorunum; $('kaCmp').oninput = e => bol(+e.target.value);
$('kaFull').onclick = () => document.fullscreenElement ? document.exitFullscreen() : $('kaStage').parentElement.requestFullscreen().catch(() => mesaj('Tam ekran açılamadı.', true));
const orj = v => { B.style.opacity = v ? 0 : 1; $('kaLine').style.opacity = v ? 0 : 1; };
$('kaOrj').onpointerdown = () => orj(true); $('kaOrj').onpointerup = $('kaOrj').onpointerleave = $('kaOrj').onblur = () => orj(false);
$('kaOrj').onkeydown = e => { if (e.code === 'Space' || e.key === 'Enter') orj(true); }; $('kaOrj').onkeyup = () => orj(false);
const surukle = e => { const r = $('kaIn').getBoundingClientRect(); bol((e.clientX - r.left) / r.width * 100); };
$('kaIn').onpointerdown = e => { if ($('kaLine').hidden) return; $('kaIn').setPointerCapture(e.pointerId); surukle(e); };
$('kaIn').onpointermove = e => { if ($('kaIn').hasPointerCapture(e.pointerId)) surukle(e); };
export const tus = e => { if (e.code === 'Space'){ e.preventDefault(); oynat(); } else if (e.key === 'ArrowLeft') adim(-1); else if (e.key === 'ArrowRight') adim(1); };
