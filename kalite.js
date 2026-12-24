// AI Kalite Artırıcı penceresi. İşlemi kalite.py yapar; burada yalnızca arayüz var.
(() => {
const $ = id => document.getElementById(id), box = $('kaBox'), K = window.KurguKopru;
box.innerHTML = `
<header><h2 id="kaTitle">AI Kalite Artırıcı</h2><small class="hint">Video bilgisayarından çıkmaz. Orijinal dosya değişmez.</small><button id="kaClose" class="ghost" aria-label="Kapat">×</button></header>
<div class="kaMain">
  <section class="kaSide" aria-label="Video ve profiller">
    <h3>Video</h3>
    <button id="kaPick" style="width:100%">Video seç</button>
    <button id="kaClip" style="width:100%;margin-top:6px" hidden>Kurgudaki klibi kullan</button>
    <input type="file" id="kaFile" accept="video/*,.mkv,.avi,.flv,.ts" hidden>
    <p class="hint" id="kaName"></p>
    <dl id="kaInfo"></dl>
    <h3>Hazır modlar</h3>
    <div id="kaProf"></div>
  </section>
  <section class="kaMid" aria-label="Önizleme">
    <div id="kaStage">
      <div id="kaEmpty"><strong>Bir video seç</strong><p class="hint">Analiz edilir, sonra kısa bir önizleme oluşturabilirsin.</p></div>
      <div id="kaIn" hidden><video id="kaA" muted playsinline></video><video id="kaB" playsinline hidden></video>
        <div id="kaLine" hidden></div><span class="kaTag" id="kaTagA" style="left:8px">Orijinal</span><span class="kaTag" id="kaTagB" style="right:8px" hidden>İyileştirilmiş</span></div>
    </div>
    <div class="kaBar">
      <button id="kaPrev" aria-label="Önceki kare" disabled>‹</button><button id="kaPlay" disabled>Oynat</button><button id="kaNext" aria-label="Sonraki kare" disabled>›</button>
      <input type="range" id="kaSeek" min="0" max="1000" value="0" aria-label="Video konumu" disabled><span class="mono" id="kaTime">0:00.0</span>
      <button id="kaBack" hidden>Tüm videoya dön</button>
      <select id="kaZoom" aria-label="Yakınlaştırma"><option value="0">Sığdır</option><option value="1">%100</option><option value="2">%200</option><option value="4">%400</option></select>
      <label class="row" id="kaCmpBox" style="margin:0;flex:1 1 100%" hidden>Karşılaştırma <input type="range" id="kaCmp" min="0" max="100" value="50"></label>
    </div>
  </section>
  <section class="kaSide" aria-label="Ayarlar">
    <h3>Model ve çıktı</h3>
    <label for="kaModel">AI modeli</label><select id="kaModel"></select><p class="hint" id="kaModelNote"></p>
    <label for="kaRes">Çözünürlük</label>
    <select id="kaRes"><option value="orijinal">Orijinal (1x)</option><option value="2x">2x</option><option value="3x">3x</option><option value="4x">4x</option>
      <option value="720p">720p</option><option value="1080p">1080p Full HD</option><option value="1440p">1440p QHD</option><option value="2160p">2160p 4K</option><option value="ozel">Özel</option></select>
    <input type="number" id="kaResN" min="144" max="2160" value="1080" aria-label="Kısa kenar (piksel)" hidden style="margin-top:6px">
    <label for="kaOut">Çıktı kalitesi (MP4, H.264)</label>
    <select id="kaOut"><option value="standart">Standart</option><option value="yuksek">Yüksek</option><option value="ultra">Ultra</option><option value="azami">En yüksek</option><option value="ozel">Özel (CRF)</option></select>
    <input type="number" id="kaCrf" min="8" max="30" value="16" aria-label="CRF, düşük değer yüksek kalite" hidden style="margin-top:6px">
    <div class="kaF"><label for="kaAi">AI gücü<output id="kaAiV"></output></label><input type="range" id="kaAi" min="10" max="100"></div>
    <p class="hint">Düşürürsen orijinal görüntü daha çok karışır, yapay görünüm azalır.</p>
    <h3>Filtreler</h3><div id="kaFil"></div>
  </section>
</div>
<div id="kaFoot">
  <div id="kaState" role="status"><span id="kaMsg"></span> <span id="kaErr"></span> <span id="kaEst" class="hint"></span><progress id="kaProg" max="100" value="0" aria-label="İşlem ilerlemesi" hidden></progress></div>
  <select id="kaLen" aria-label="Önizleme uzunluğu" style="width:auto"><option value="0">Tek kare</option><option value="1">1 sn</option><option value="3" selected>3 sn</option><option value="5">5 sn</option></select>
  <button id="kaPreview" disabled>Önizleme oluştur</button><button id="kaRun" class="primary" disabled>Kaliteyi artır</button>
  <button id="kaCancel" class="danger" hidden>İşlemi iptal et</button><button id="kaSave" hidden>Videoyu indir</button><button id="kaAdd" class="primary" hidden>Kurguya ekle</button>
</div>`;

const A = $('kaA'), B = $('kaB'), VIDEO_BITRATE = b => b > 1e6 ? (b/1e6).toFixed(1) + ' Mb/sn' : Math.round(b/1e3) + ' kb/sn';
let D = null, V = null, prof = 'auto', is = null, tam = null, mesgul = false, kaynak = null, indirildi = true, kaydirici = 50, onizBas = null; // onizBas: ekranda önizleme varsa videodaki başlangıcı

async function api(yol, veri){
  let r;
  try { r = await fetch('/api/kalite/' + yol, veri ? {method:'POST', headers:{'Content-Type':'application/json'}, body: JSON.stringify(veri)} : {cache:'no-store'}); }
  catch(e){ throw new Error('Yerel sunucuya ulaşılamadı. Siteyi baslat dosyasıyla yeniden aç.'); }
  const j = await r.json().catch(() => null);
  if (!j) throw new Error('Bu özellik için siteyi baslat dosyasıyla aç.');
  if (!r.ok) throw new Error(j.hata || 'İşlem yapılamadı.');
  return j;
}
const sure = s => { s = Math.max(0, Math.round(s)); const h = Math.floor(s/3600), m = Math.floor(s%3600/60); return h ? `${h} sa ${m} dk` : m ? `${m} dk ${s%60} sn` : `${s} sn`; };
const msg = (m, e = '') => { $('kaMsg').textContent = m; $('kaErr').textContent = e; };

// ---------- ayarlar ----------
function ayarOku(){
  const f = {}; for (const k in D.filtreler) f[k] = $('kaC_' + k).checked ? +$('kaR_' + k).value : 0;
  const a = {model: $('kaModel').value, cozunurluk: $('kaRes').value, cikti: $('kaOut').value, ai: +$('kaAi').value, filtre: f};
  if (a.cozunurluk === 'ozel') a.ozel = +$('kaResN').value;
  if (a.cikti === 'ozel') a.crf = +$('kaCrf').value;
  return a;
}
function ayarYaz(a){
  $('kaModel').value = D.modeller[a.model].var ? a.model : D.modeller.hizli.var ? 'hizli' : 'yok';
  if (V && V.bilgi.w * V.bilgi.h > 2100000) $('kaModel').value = 'yok';
  $('kaRes').value = a.cozunurluk; $('kaOut').value = a.cikti; $('kaAi').value = a.ai;
  for (const k in D.filtreler){ const v = a.filtre[k] || 0; $('kaC_' + k).checked = v > 0; $('kaR_' + k).value = v || 20; }
  ui();
}
function profilSec(k){ prof = k; ayarYaz(k === 'auto' ? V ? V.analiz.oneri : {...D.profiller.dogal.ayar} : D.profiller[k].ayar); }
function tahmin(kare){ const m = D.modeller[$('kaModel').value]; return V.bilgi.w * V.bilgi.h * kare / m.hiz + 2; }

function ui(){
  if (!D) return;
  const m = D.modeller[$('kaModel').value], ai = $('kaModel').value !== 'yok';
  $('kaModelNote').textContent = m.not; $('kaResN').hidden = $('kaRes').value !== 'ozel'; $('kaCrf').hidden = $('kaOut').value !== 'ozel';
  $('kaAi').disabled = !ai; $('kaAiV').textContent = '%' + $('kaAi').value;
  for (const k in D.filtreler){ $('kaR_' + k).disabled = !$('kaC_' + k).checked; $('kaO_' + k).textContent = $('kaC_' + k).checked ? $('kaR_' + k).value : 'Kapalı'; }
  $('kaProf').querySelectorAll('button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.p === prof)));
  const hazir = V && !mesgul && !D.eksik.length;
  $('kaPreview').disabled = $('kaRun').disabled = !hazir; $('kaPick').disabled = $('kaClip').disabled = mesgul;
  $('kaRun').textContent = ai ? 'Kaliteyi artır' : 'Klasik büyüt';
  $('kaCancel').hidden = !(mesgul && is); $('kaProg').hidden = !(mesgul && is);
  $('kaSave').hidden = $('kaAdd').hidden = !tam || mesgul;
  $('kaEst').textContent = '';
  if (hazir){ const n = +$('kaLen').value;
    $('kaEst').textContent = `Tahmini süre: önizleme ${sure(tahmin(n ? n * V.bilgi.fps : 1))}, tüm video ${sure(tahmin(V.bilgi.kare))}.`; }
  $('kaOpen').textContent = 'AI Kalite Artırıcı' + (mesgul && is ? ` · %${Math.floor(100 * is.kare / is.toplam)}` : '');
}

// ---------- oynatıcı ----------
const kare = () => 1 / (onizBas != null && is && is.toplam === 1 ? 1 : V ? V.bilgi.fps : 30);
const ana = () => B.hidden ? A : B;
function kaynakAyarla(el, blob){ if (el._u) URL.revokeObjectURL(el._u); el._u = blob ? URL.createObjectURL(blob) : null; if (blob) el.src = el._u; else el.removeAttribute('src'); el.load(); }
function goster(once, sonra, bas = null){
  onizBas = bas; A.muted = !!sonra; $('kaBack').hidden = bas == null;
  A.pause(); B.pause(); kaynakAyarla(A, once); kaynakAyarla(B, sonra);
  B.hidden = $('kaLine').hidden = $('kaTagB').hidden = $('kaCmpBox').hidden = !sonra;
  $('kaEmpty').hidden = true; $('kaIn').hidden = false;
  for (const id of ['kaPrev','kaPlay','kaNext','kaSeek']) $(id).disabled = false;
  $('kaPlay').textContent = 'Oynat'; bol(50); boyutla();
}
function boyutla(){
  if (!V) return;
  // %100: iyileştirilmiş videonun gerçek pikseli
  const w = !B.hidden && B.videoWidth || V.bilgi.w, h = !B.hidden && B.videoHeight || V.bilgi.h, z = +$('kaZoom').value, s = $('kaStage');
  const k = z ? z / devicePixelRatio : Math.min(s.clientWidth / w, s.clientHeight / h);
  $('kaIn').style.width = w * k + 'px'; $('kaIn').style.height = h * k + 'px';
}
function bol(p){ kaydirici = Math.max(0, Math.min(100, p)); B.style.clipPath = `inset(0 0 0 ${kaydirici}%)`; $('kaLine').style.left = kaydirici + '%'; $('kaCmp').value = kaydirici; }
function git(t){ const d = ana().duration || 0; t = Math.max(0, Math.min(t, Math.max(0, d - 0.001))); A.currentTime = t; if (!B.hidden) B.currentTime = t; }
function dur(){ A.pause(); B.pause(); if (!B.hidden) A.currentTime = B.currentTime; $('kaPlay').textContent = 'Oynat'; }
function oynat(){
  if ($('kaPlay').disabled) return;
  if (!ana().paused) return dur();
  if (ana().ended) git(0);
  $('kaPlay').textContent = 'Durdur'; A.play().catch(() => {}); if (!B.hidden) B.play().catch(() => dur());
}
const adim = y => { dur(); git((Math.round(ana().currentTime / kare()) + y + 0.5) * kare()); };
function dongu(){
  if (!box.open) return;
  const m = ana(), d = m.duration || 0;
  if (!B.hidden && !B.paused && !A.seeking && Math.abs(A.currentTime - B.currentTime) > 0.06) A.currentTime = B.currentTime; // iki video aynı karede kalsın
  if (document.activeElement !== $('kaSeek') || !m.paused) $('kaSeek').value = d ? m.currentTime / d * 1000 : 0;
  $('kaTime').textContent = `${Math.floor(m.currentTime/60)}:${(m.currentTime%60).toFixed(1).padStart(4,'0')}`;
  requestAnimationFrame(dongu);
}
A.onended = B.onended = () => { if (ana().ended) dur(); };
A.onerror = () => { if (A._u && V) msg('Tarayıcın bu videoyu oynatamıyor. İşleme etkilenmez, sonuç MP4 olur.'); };
A.onloadedmetadata = B.onloadedmetadata = boyutla;

// ---------- video ----------
async function yukle(blob, ad){
  if (mesgul) return;
  if (blob.size > D.azamiBoyut) return msg('', 'Video en fazla 4 GB olabilir.');
  if (!sonucuBirak()) return;
  mesgul = true; is = null; tam = null; ui(); msg('Video okunuyor ve analiz ediliyor…');
  try {
    const r = await fetch('/api/kalite/yukle', {method:'POST', headers:{'Content-Type':'application/octet-stream', 'X-Ad': encodeURIComponent(ad)}, body: blob});
    const j = await r.json(); if (!r.ok) throw new Error(j.hata);
    V = j; kaynak = blob; mesgul = false; msg(''); bilgiYaz(); goster(blob, null); profilSec('auto');
    if (V.bilgi.hdr) msg('Bu video HDR. AI modelleri HDR desteklemez, çıktı SDR olur.');
  } catch(e){ mesgul = false; msg('', e.message || 'Video yüklenemedi.'); ui(); }
}
function bilgiYaz(){
  const b = V.bilgi, p = V.analiz.puan, s = [['Çözünürlük', `${b.w}×${b.h}`], ['FPS', b.fps], ['Süre', sure(b.sure)], ['Codec', b.codec + (b.hdr ? ' (HDR)' : '')],
    ['Bitrate', VIDEO_BITRATE(b.bitrate)], ['Boyut', (b.boyut/1048576).toFixed(1) + ' MB'], ['Ses', b.ses || 'yok'],
    ['Bulanıklık', p.bulaniklik], ['Keskinlik', p.keskinlik], ['Gürültü', p.gurultu], ['Sıkıştırma izi', p.sikistirma], ['Kontrast', p.kontrast],
    ['Parlaklık', p.parlaklik], ['Doygunluk', p.doygunluk], ['Hareket', p.hareket]];
  $('kaName').textContent = V.ad;
  $('kaInfo').replaceChildren(...s.flatMap(([k, v]) => { const t = document.createElement('dt'), d = document.createElement('dd'); t.textContent = k; d.textContent = v; return [t, d]; }));
  $('kaInfo').title = `Ölçümler 0-100 arasıdır, videonun ${V.analiz.ornek} bölümünden alınır ve yaklaşıktır.`;
}

// ---------- işlem ----------
const sonucuBirak = () => !tam || indirildi || confirm('İndirmediğin iyileştirilmiş video silinecek. Devam edilsin mi?');
async function baslat(onizleme){
  if (mesgul || !V || (!onizleme && !sonucuBirak())) return;
  dur(); const bas = onizBas != null ? onizBas : A.currentTime || 0;
  mesgul = true; is = null; msg('Başlatılıyor…');
  if (!onizleme) tam = null;
  ui();
  try {
    is = await api('baslat', {video: V.id, ayar: ayarOku(), onizleme: onizleme ? {bas, sure: +$('kaLen').value} : null});
    await izle(bas);
  } catch(e){ msg('', e.message); }
  mesgul = false; ui();
}
async function izle(bas){
  for (;;){
    is = await api('is/' + is.id);
    if (is.durum !== 'suruyor') break;
    $('kaProg').value = 100 * is.kare / is.toplam;
    msg(`${is.onizleme ? 'Önizleme' : 'Video'} işleniyor: ${is.kare} / ${is.toplam} kare · %${Math.floor(100 * is.kare / is.toplam)} · ${is.hiz.toFixed(2)} kare/sn · geçen ${sure(is.gecen)}` + (is.kalan == null ? '' : ` · kalan ~${sure(is.kalan)}`));
    ui(); await new Promise(r => setTimeout(r, 500));
  }
  if (is.durum === 'iptal'){ msg('İşlem iptal edildi.'); return; }
  if (is.durum !== 'bitti') throw new Error(is.hata || 'İşlem yapılamadı.');
  const al = async son => { const r = await fetch(`/api/kalite/is/${is.id}/${son}`); if (!r.ok) throw new Error('Sonuç alınamadı.'); return r.blob(); };
  const sonra = await al('dosya');
  if (!is.onizleme){ tam = {is, blob: sonra}; indirildi = false; }
  if (V && V.id === is.video) goster(is.onizleme ? await al('once') : kaynak, sonra, is.onizleme ? bas : null);
  D.modeller = (await api('durum')).modeller;
  msg(`${is.ai ? 'AI ile iyileştirildi' : 'Klasik yöntemle büyütüldü (AI değil)'}: ${is.w}×${is.h}, ${is.kare} kare, ${sure(is.gecen)}.` +
    (is.klasik ? ' AI en fazla 4x büyütür, kalanı klasik büyütme tamamladı.' : '') +
    (is.onizleme ? ' Beğendiysen tüm videoyu işle.' : ' İndirmezsen sunucu kapanınca silinir.'));
}

// ---------- pencere ----------
async function ac(){
  if (!box.open) box.showModal();
  requestAnimationFrame(dongu);
  $('kaClip').hidden = !K.secili();
  if (D){ ui(); return; }
  try {
    D = await api('durum');
    $('kaModel').replaceChildren(...Object.entries(D.modeller).map(([k, m]) => { const o = new Option(m.ad + (m.var ? '' : ' (kurulu değil)'), k); o.disabled = !m.var; return o; }));
    const profiller = {auto: {ad: 'Otomatik', not: 'Analize göre ayarları seçer.'}, ...D.profiller};
    $('kaProf').replaceChildren(...Object.entries(profiller).map(([k, p]) => { const b = document.createElement('button'), n = document.createElement('small'); b.dataset.p = k; b.textContent = p.ad; n.textContent = p.not; b.append(n); b.onclick = () => profilSec(k); return b; }));
    $('kaFil').replaceChildren(...Object.entries(D.filtreler).map(([k, ad]) => { const d = document.createElement('div'); d.className = 'kaF';
      d.innerHTML = `<label><input type="checkbox" id="kaC_${k}"><span></span><output id="kaO_${k}"></output></label><input type="range" id="kaR_${k}" min="1" max="100">`;
      d.querySelector('span').textContent = ad; d.lastChild.setAttribute('aria-label', ad); return d; }));
    profilSec('auto');
    if (D.eksik.length) msg('', `Eksik program: ${D.eksik.join(', ')}. Kurup siteyi yeniden başlat.`);
    else if (!D.modeller.hizli.var) msg('', 'AI motoru (Real-ESRGAN) kurulu değil. Yalnızca klasik büyütme çalışır. Kurulum README dosyasında.');
    if (D.aktif){ is = await api('is/' + D.aktif); mesgul = true; ui(); // sayfa yenilendiyse süren işe bağlan
      try { await izle(0); } catch(e){ msg('', e.message); } mesgul = false; ui(); }
  } catch(e){ D = null; msg('', e.message); }
}
$('kaOpen').onclick = ac;
$('kaClose').onclick = () => box.close();
box.addEventListener('close', dur);
box.addEventListener('keydown', e => { e.stopPropagation(); if (e.target.matches('input,select,button')) return;
  if (e.code === 'Space'){ e.preventDefault(); oynat(); } else if (e.key === 'ArrowLeft') adim(-1); else if (e.key === 'ArrowRight') adim(1); });
$('kaPick').onclick = () => $('kaFile').click();
$('kaFile').onchange = e => { const f = e.target.files[0]; e.target.value = ''; if (f && D) yukle(f, f.name); };
$('kaClip').onclick = async () => { const c = K.secili(); if (!c || !D) return; try { yukle(await (await fetch(c.src)).blob(), c.ad); } catch(e){ msg('', 'Klip okunamadı.'); } };
box.addEventListener('dragover', e => { e.preventDefault(); e.stopPropagation(); });
box.addEventListener('drop', e => { e.preventDefault(); e.stopPropagation(); const f = e.dataTransfer.files[0]; if (f && D) yukle(f, f.name); });
for (const id of ['kaModel','kaRes','kaOut','kaLen']) $(id).onchange = () => { if (id !== 'kaLen') prof = ''; $('kaErr').textContent = ''; ui(); };
$('kaAi').oninput = () => { prof = ''; ui(); };
$('kaFil').oninput = () => { prof = ''; ui(); };
$('kaPlay').onclick = oynat; $('kaPrev').onclick = () => adim(-1); $('kaNext').onclick = () => adim(1);
$('kaSeek').oninput = e => { dur(); git(e.target.value / 1000 * (ana().duration || 0)); };
$('kaBack').onclick = () => { const t = onizBas; goster(kaynak, null); A.addEventListener('loadedmetadata', () => git(t), {once: true}); };
$('kaZoom').onchange = boyutla; $('kaCmp').oninput = e => bol(+e.target.value);
new ResizeObserver(boyutla).observe($('kaStage'));
const surukle = e => { const r = $('kaIn').getBoundingClientRect(); bol((e.clientX - r.left) / r.width * 100); };
$('kaIn').onpointerdown = e => { if (B.hidden) return; $('kaIn').setPointerCapture(e.pointerId); surukle(e); };
$('kaIn').onpointermove = e => { if (!B.hidden && $('kaIn').hasPointerCapture(e.pointerId)) surukle(e); };
$('kaPreview').onclick = () => baslat(true); $('kaRun').onclick = () => baslat(false);
$('kaCancel').onclick = () => is && api(`is/${is.id}/iptal`, {}).catch(e => msg('', e.message));
$('kaSave').onclick = () => { const a = document.createElement('a'); a.href = `/api/kalite/is/${tam.is.id}/dosya`; a.download = tam.is.ad; document.body.append(a); a.click(); a.remove(); indirildi = true; };
$('kaAdd').onclick = async () => { await K.ekle([new File([tam.blob], tam.is.ad, {type:'video/mp4'})]); indirildi = true; box.close(); };
window.addEventListener('beforeunload', e => { if (mesgul && is || tam && !indirildi) e.preventDefault(); });
})();
