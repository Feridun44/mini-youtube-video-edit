// 3. sekme: kesme, kadraj ve biçim dönüştürme. Önizleme tarayıcıda çizilir, çıktıyı FFmpeg üretir.
import {$, S, boyut, dene, dinle, el, isBaslat, isSatiri, kodlamaPaneli, medyaUrl, mesaj, saat, secili, sure} from './ortak.js';

const ust = [['kcUst', 'Üst'], ['kcAlt', 'Alt'], ['kcSol', 'Sol'], ['kcSag', 'Sağ']], bant = [['kcBU', 'Üst bant'], ['kcBA', 'Alt bant']];
const surgu = (id, ad, max) => `<div class="kaF"><label for="${id}">${ad}<output id="${id}V">0</output></label><input type="range" id="${id}" min="0" max="${max}" value="0"></div>`;
$('lvKes').innerHTML = `
<div class="kcMain">
  <section class="kaMid" aria-label="Önizleme ve zaman çizelgesi">
    <div id="kcSahne"><canvas id="kcTuval" aria-label="Çıktının önizlemesi"></canvas><video id="kcV" playsinline preload="auto"></video></div>
    <div class="kaBar"><button id="kcPrev" aria-label="Önceki kare">‹</button><button id="kcPlay">Oynat</button><button id="kcNext" aria-label="Sonraki kare">›</button><button id="kcSecOynat">Seçili bölümü oynat</button>
      <span class="mono" id="kcZaman">0:00.00</span><label class="lvSag">Zaman çizelgesi yakınlığı <input type="range" id="kcYakin" min="1" max="20" step="0.5" value="1"></label></div>
    <div id="kcKaydir"><div id="kcSerit"><div id="kcImlec"></div></div></div>
    <div class="kaBar"><button id="kcBas">Başlangıcı buraya al</button><button id="kcSon">Bitişi buraya al</button><button id="kcEkle">Bölüm ekle</button></div>
    <ol id="kcBolumler" class="lvListe"></ol>
  </section>
  <section class="kaSide" aria-label="Düzenleme ayarları">
    <button id="kcShorts" style="width:100%">Shorts / Reels ayarı (9:16)</button>
    <h3>En-boy oranı</h3>
    <select id="kcOran" aria-label="En-boy oranı"><option value="orijinal">Orijinal</option><option value="16:9">16:9 YouTube</option><option value="9:16">9:16 Shorts / Reels</option><option value="1:1">1:1 Instagram</option><option value="4:5">4:5 Instagram</option><option value="21:9">21:9 Sinematik</option><option value="ozel">Özel</option></select>
    <div class="row" id="kcOranOzel" hidden style="margin-top:6px"><input type="number" id="kcOW" min="1" max="100" value="3" aria-label="Oran genişliği"><input type="number" id="kcOH" min="1" max="100" value="2" aria-label="Oran yüksekliği"></div>
    <div id="kcKadrajKutu"><label for="kcKadraj">Kadraj</label><select id="kcKadraj"><option value="sigdir">Sığdır, renkli arka plan</option><option value="doldur">Doldur (kenarları keser)</option><option value="bulanik">Sığdır, bulanık arka plan</option></select>
      <label id="kcRenkKutu" class="lvTik"><input type="color" id="kcRenk" value="#000000"> Arka plan rengi</label></div>
    <h3>Kırp (%)</h3>${ust.map(([i, a]) => surgu(i, a, 45)).join('')}
    <h3>Siyah bant (%)</h3>${bant.map(([i, a]) => surgu(i, a, 40)).join('')}
    <h3>Döndür ve hız</h3>
    <div class="row"><select id="kcDon" aria-label="Döndür"><option value="0">Döndürme yok</option><option value="90">90° sağa</option><option value="180">180°</option><option value="270">90° sola</option></select>
      <select id="kcHiz" aria-label="Hız"></select></div>
    <label class="lvTik"><input type="checkbox" id="kcAY"> Yatay çevir</label><label class="lvTik"><input type="checkbox" id="kcAD"> Dikey çevir</label>
    <h3>Dışa aktar</h3>
    <label for="kcBoyut">Çözünürlük (AI değil)</label><select id="kcBoyut"><option value="orijinal">Orijinal</option><option value="480">480p</option><option value="720">720p</option><option value="1080">1080p</option><option value="1440">1440p</option><option value="2160">2160p</option></select>
    <label for="kcFps">FPS</label><select id="kcFps"></select><p class="hint">FPS yalnızca düşürülebilir. Ara kare üreten AI modeli kurulu değil.</p>
    <div id="kcKod"></div>
    <label class="lvTik"><input type="checkbox" id="kcKopya"> Yeniden kodlamadan yalnızca dosya biçimini değiştir (kalite kaybı olmaz)</label>
    <button id="kcSifir" class="ghost">Ayarları sıfırla</button>
  </section>
</div>
<div id="kcFoot"><span id="kcOzet" role="status"></span><button id="kcRun" class="primary">Dışa aktar</button></div><ul class="lvListe" id="kcIsler"></ul>`;

const V = $('kcV'), T = $('kcTuval'), c = T.getContext('2d');
let kod = null, bolumler = [], secB = 0, gorulen = null, durak = null, kirli = true;
$('kcHiz').append(...[.25, .5, .75, 1, 1.25, 1.5, 2, 3, 4].map(h => new Option(h + 'x', h))); $('kcHiz').value = 1;

const kareSn = () => 1 / secili().bilgi.fps;
const kareye = t => { const b = secili().bilgi; return Math.max(0, Math.min(b.sure, Math.round(t * b.fps) / b.fps)); };
function oku(){
  return {bolumler: bolumler.map(b => [b.bas, b.son]), hiz: +$('kcHiz').value, don: +$('kcDon').value, aynaY: $('kcAY').checked, aynaD: $('kcAD').checked,
    kirp: {ust: +$('kcUst').value, alt: +$('kcAlt').value, sol: +$('kcSol').value, sag: +$('kcSag').value}, bant: {ust: +$('kcBU').value, alt: +$('kcBA').value},
    oran: $('kcOran').value, oranW: +$('kcOW').value, oranH: +$('kcOH').value, kadraj: $('kcKadraj').value, renk: $('kcRenk').value,
    boyut: $('kcBoyut').value === 'orijinal' ? 'orijinal' : +$('kcBoyut').value, fps: $('kcFps').value === 'orijinal' ? 'orijinal' : +$('kcFps').value, kopya: $('kcKopya').checked, ...kod.oku()};
}
/** Sunucudaki donusum_boyutu ile aynı hesap. */
function cerceve(b, a){
  let w = b.w * (1 - (a.kirp.sol + a.kirp.sag) / 100), h = b.h * (1 - (a.kirp.ust + a.kirp.alt) / 100);
  if (a.don % 180) [w, h] = [h, w];
  let fw = w, fh = h;
  if (a.oran !== 'orijinal'){ const [x, y] = a.oran === 'ozel' ? [a.oranW, a.oranH] : a.oran.split(':').map(Number), o = x / y;
    [fw, fh] = (w / h > o) === (a.kadraj === 'doldur') ? [h * o, h] : [w, w / o]; }
  const k = Math.min(a.boyut === 'orijinal' ? 1 : a.boyut / Math.min(fw, fh), 4096 / Math.max(fw, fh)), cift = x => Math.max(2, Math.round(x * k / 2) * 2);
  return {w, h, W: cift(fw), H: cift(fh)};
}
function ciz(){
  const m = secili(); if (!m || V.readyState < 2) return;
  const a = oku(), {w, h, W, H} = cerceve(m.bilgi, a), s = $('kcSahne'), k = Math.min(s.clientWidth / W, s.clientHeight / H), d = devicePixelRatio;
  if (!(W > 0 && H > 0 && k > 0)) return;
  T.style.width = W * k + 'px'; T.style.height = H * k + 'px';
  const tw = Math.max(2, Math.round(W * k * d)), th = Math.max(2, Math.round(H * k * d));
  if (T.width !== tw || T.height !== th){ T.width = tw; T.height = th; }
  const vw = V.videoWidth, vh = V.videoHeight, sx = vw * a.kirp.sol / 100, sy = vh * a.kirp.ust / 100, sw = vw * (1 - (a.kirp.sol + a.kirp.sag) / 100), sh = vh * (1 - (a.kirp.ust + a.kirp.alt) / 100);
  const bas = o => { const gw = a.don % 180 ? h : w, gh = a.don % 180 ? w : h; c.save(); c.translate(tw / 2, th / 2); c.scale(a.aynaY ? -1 : 1, a.aynaD ? -1 : 1); c.rotate(a.don * Math.PI / 180); c.drawImage(V, sx, sy, sw, sh, -gw * o / 2, -gh * o / 2, gw * o, gh * o); c.restore(); };
  c.fillStyle = a.renk; c.fillRect(0, 0, tw, th);
  const sig = Math.min(tw / w, th / h), dol = Math.max(tw / w, th / h);
  if (a.oran !== 'orijinal' && a.kadraj === 'bulanik'){ c.filter = `blur(${Math.max(tw, th) / 60}px) brightness(.9)`; bas(dol); c.filter = 'none'; }
  bas(a.oran === 'orijinal' || a.kadraj === 'doldur' ? dol : sig);
  c.fillStyle = '#000'; c.fillRect(0, 0, tw, th * a.bant.ust / 100); c.fillRect(0, th * (1 - a.bant.alt / 100), tw, th);
}
function dongu(){
  if (!$('lvBox').open || S.sekme !== 'kes'){ dur(); return; }
  if (!V.paused || kirli){ kirli = false; ciz(); imlec(); }
  if (durak && !V.paused && V.currentTime >= bolumler[durak.i]?.son - 0.02){
    if (durak.hepsi && bolumler[durak.i + 1]){ durak.i++; V.currentTime = bolumler[durak.i].bas; } else { dur(); }
  }
  requestAnimationFrame(dongu);
}
function dur(){ V.pause(); durak = null; $('kcPlay').textContent = 'Oynat'; }
function oynat(d = null){ if (!V.paused) return dur(); durak = d; V.playbackRate = +$('kcHiz').value; if (V.ended) V.currentTime = 0; V.play().then(() => { $('kcPlay').textContent = 'Durdur'; }).catch(() => dur()); }
const git = t => { dur(); V.currentTime = Math.min(t + kareSn() / 2, Math.max(0, (V.duration || 0) - 0.001)); };   // karenin ortası: sınırda komşu kare görünmesin
const adim = y => git((Math.floor(V.currentTime / kareSn() + 1e-3) + y) * kareSn());
const simdi = () => kareye(Math.floor(V.currentTime / kareSn() + 1e-3) * kareSn());
V.onseeked = V.onloadeddata = () => { kirli = true; };
V.onended = dur;
V.onerror = () => { if (V.getAttribute('src')) mesaj('Tarayıcın bu biçimi oynatamıyor; önizleme çizilemiyor. Süreleri elle girip yine dışa aktarabilirsin.'); };

// ---------- zaman çizelgesi ----------
function imlec(){ const m = secili(); if (!m) return; $('kcImlec').style.left = V.currentTime / m.bilgi.sure * 100 + '%'; $('kcZaman').textContent = saat(V.currentTime); }
function sinir(i, ne, t){
  const b = bolumler[i], k = kareSn(); t = kareye(t);
  if (ne === 'bas') b.bas = Math.min(t, b.son - k); else b.son = Math.max(t, b.bas + k);
}
function serit(){
  const m = secili(); if (!m) return;
  const s = m.bilgi.sure; $('kcSerit').style.width = $('kcYakin').value * 100 + '%';
  $('kcSerit').replaceChildren($('kcImlec'), ...bolumler.map((b, i) => { const tut = ne => el('i', {className: ne, veri: {i, ne}});
    const e = el('div', {className: 'kcB' + (i === secB ? ' sec' : ''), veri: {i}}, tut('bas'), el('b', {textContent: i + 1}), tut('son')); e.style.left = b.bas / s * 100 + '%'; e.style.width = (b.son - b.bas) / s * 100 + '%'; return e; }));
}
function liste(){
  const m = secili(); if (!m) return $('kcBolumler').replaceChildren();
  const sayi = (i, ne) => el('input', {type: 'number', step: kareSn().toFixed(4), min: 0, max: m.bilgi.sure, value: bolumler[i][ne].toFixed(3), 'aria-label': `Bölüm ${i + 1} ${ne === 'bas' ? 'başlangıcı' : 'bitişi'} (saniye)`,
    onchange: e => { const v = +e.target.value; if (Number.isFinite(v)) sinir(i, ne, v); secB = i; git(ne === 'bas' ? bolumler[i].bas : bolumler[i].son - kareSn()); tazele(); }});
  $('kcBolumler').replaceChildren(...bolumler.map((b, i) => el('li', {className: 'lvIs' + (i === secB ? ' sec' : ''), onclick: e => { if (!e.target.closest('button,input')){ secB = i; git(b.bas); tazele(); } }},
    el('span', {className: 'kcSatir'}, el('b', {textContent: `${i + 1}.`}), sayi(i, 'bas'), '–', sayi(i, 'son'), el('small', {textContent: `${(b.son - b.bas).toFixed(2)} sn`})),
    el('span', {className: 'lvEylem'}, i > 0 && el('button', {textContent: '↑', 'aria-label': 'Bölümü öne al', onclick: () => { [bolumler[i - 1], bolumler[i]] = [bolumler[i], bolumler[i - 1]]; secB = i - 1; tazele(); }}),
      bolumler.length > 1 && el('button', {textContent: 'Sil', className: 'danger', onclick: () => { bolumler.splice(i, 1); secB = Math.min(secB, bolumler.length - 1); tazele(); }})))));
}
$('kcSerit').onpointerdown = e => {
  const m = secili(); if (!m) return;
  const t = e.target.closest('i'), tutulan = t && {i: +t.dataset.i, ne: t.dataset.ne}, bl = e.target.closest('.kcB');
  const yer = x => { const r = $('kcSerit').getBoundingClientRect(); return Math.max(0, Math.min(1, (x.clientX - r.left) / r.width)) * m.bilgi.sure; };
  if (bl) secB = +(bl.dataset.i);
  $('kcSerit').setPointerCapture(e.pointerId);
  const oynatici = x => { const s = yer(x); if (tutulan){ sinir(tutulan.i, tutulan.ne, s); git(tutulan.ne === 'bas' ? bolumler[tutulan.i].bas : bolumler[tutulan.i].son - kareSn()); serit(); } else git(kareye(s)); };
  oynatici(e); if (!tutulan) serit();
  $('kcSerit').onpointermove = oynatici;
  $('kcSerit').onpointerup = $('kcSerit').onpointercancel = () => { $('kcSerit').onpointermove = null; tazele(); };
};

// ---------- ayarlar ----------
function tazele(){
  const m = secili(); if (!kod) return;
  for (const [i] of [...ust, ...bant]) $(i + 'V').textContent = $(i).value;
  $('kcOranOzel').hidden = $('kcOran').value !== 'ozel'; $('kcKadrajKutu').hidden = $('kcOran').value === 'orijinal'; $('kcRenkKutu').hidden = $('kcKadraj').value !== 'sigdir';
  const kopya = $('kcKopya').checked; kod.kok.classList.toggle('kopya', kopya);
  $('kcRun').disabled = !m || S.bilgi.eksik.includes('ffmpeg'); kirli = true; serit(); liste();
  if (!m){ $('kcOzet').textContent = 'Önce bir video ekle.'; return; }
  const a = oku(), {W, H} = cerceve(m.bilgi, a), sn = bolumler.reduce((t, b) => t + b.son - b.bas, 0) / a.hiz, fps = a.fps === 'orijinal' ? m.bilgi.fps : a.fps;
  $('kcOzet').textContent = kopya ? `Görüntü aynen kopyalanır, yaklaşık ${boyut(m.bilgi.boyut)}.` : `Çıktı ${W}×${H}, ${fps} fps, ${sn < 60 ? sn.toFixed(2) + ' sn' : sure(sn)}, yaklaşık ${boyut(kod.tahmin(W, H, fps, sn))}.`;
}
function sifirla(){
  for (const [i] of [...ust, ...bant]) $(i).value = 0;
  $('kcOran').value = 'orijinal'; $('kcKadraj').value = 'sigdir'; $('kcRenk').value = '#000000'; $('kcDon').value = 0; $('kcHiz').value = 1; $('kcAY').checked = $('kcAD').checked = $('kcKopya').checked = false; $('kcBoyut').value = 'orijinal'; $('kcFps').value = 'orijinal';
}
function shorts(){ $('kcOran').value = '9:16'; $('kcKadraj').value = 'bulanik'; $('kcBoyut').value = '1080'; $('kcKopya').checked = false; tazele(); }
function videoDegisti(){
  const m = secili();
  if (gorulen !== m?.id){
    gorulen = m?.id; dur(); secB = 0; bolumler = m ? [{bas: 0, son: m.bilgi.sure}] : [];
    if (m) V.src = medyaUrl(m); else V.removeAttribute('src'); V.load(); c.clearRect(0, 0, T.width, T.height);
    $('kcFps').replaceChildren(new Option('Orijinal', 'orijinal'), ...[24, 25, 30, 50, 60, 120].filter(f => m && f < m.bilgi.fps - 0.01).map(f => new Option(f + ' fps', f)));
  }
  tazele();
}
$('lvKes').addEventListener('input', e => { if (!e.target.closest('#kcBolumler')) tazele(); });
$('kcShorts').onclick = shorts; document.addEventListener('lv-shorts', shorts);
$('kcSifir').onclick = () => { sifirla(); tazele(); };
$('kcPlay').onclick = () => oynat(); $('kcPrev').onclick = () => adim(-1); $('kcNext').onclick = () => adim(1);
$('kcSecOynat').onclick = () => { if (!bolumler[secB]) return; dur(); V.currentTime = bolumler[secB].bas; oynat({i: secB}); };
$('kcBas').onclick = () => { if (!secili()) return; sinir(secB, 'bas', simdi()); tazele(); };
$('kcSon').onclick = () => { if (!secili()) return; sinir(secB, 'son', simdi() + kareSn()); tazele(); };
$('kcEkle').onclick = () => { const m = secili(); if (!m || bolumler.length >= 50) return; const s = Math.min(simdi(), kareye(m.bilgi.sure - kareSn())); bolumler.push({bas: s, son: Math.min(m.bilgi.sure, kareye(s + 3))}); secB = bolumler.length - 1; tazele(); };
$('kcRun').onclick = dene(async () => {
  const a = oku(), m = secili(); if (!m) return;
  if (bolumler.length === 1 && bolumler[0].bas === 0 && bolumler[0].son >= m.bilgi.sure - 1e-6) delete a.bolumler;
  await isBaslat(a.bolumler ? 'video/trim' : 'video/export', {medya: m.id, ...a}); mesaj('Dışa aktarma kuyruğa eklendi.');
});
new ResizeObserver(() => { kirli = true; }).observe($('kcSahne'));
dinle(ne => {
  if (ne === 'bilgi'){ kod = kodlamaPaneli(tazele); $('kcKod').replaceChildren(kod.kok); }
  if ((ne === 'sekme' || ne === 'secili') && S.sekme === 'kes'){ videoDegisti(); if (ne === 'sekme') requestAnimationFrame(dongu); }
  if (ne === 'isler') $('kcIsler').replaceChildren(...S.isler.filter(i => i.tur === 'disaaktar').reverse().map(i => isSatiri(i)));
});
export const tus = e => { if (e.code === 'Space'){ e.preventDefault(); oynat(); } else if (e.key === 'ArrowLeft') adim(-1); else if (e.key === 'ArrowRight') adim(1);
  else if (e.key === 'i') $('kcBas').click(); else if (e.key === 'o') $('kcSon').click(); };
