/* CekTTD - logika halaman (tanpa pustaka luar, supaya bisa jalan offline).
   Gabungan website CekTTD dan aplikasi web repo tubesAI: galeri dataset, detail KNN,
   perbandingan visual, dan label otomatis berasal dari versi tubesAI. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const angka = (x, d = 3) => Number(x).toLocaleString("id-ID", { minimumFractionDigits: d, maximumFractionDigits: d });
const persen = (x, d = 1) => angka(x, d) + "%";

async function api(url, opsi = {}) {
  if (opsi.json !== undefined) {
    opsi.method = opsi.method || "POST";
    opsi.headers = { "Content-Type": "application/json" };
    opsi.body = JSON.stringify(opsi.json);
  }
  const r = await fetch(url, opsi);
  let data = null;
  try { data = await r.json(); } catch { /* bukan JSON */ }
  if (!r.ok) throw new Error((data && data.galat) || `Terjadi kesalahan (${r.status}).`);
  return data;
}

function toast(pesan) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = pesan;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 2600);
}

function tampilGalat(el, pesan) {
  el.innerHTML = pesan ? `<div class="galat">${esc(pesan)}</div>` : "";
}

const IKON = {
  kamera: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/></svg>',
  unggah: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 16V4M7 9l5-5 5 5M4 20h16"/></svg>',
  centang: '<svg width="34" height="34" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  silang: '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  dataset: '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4" width="7" height="7" rx="1.5"/><rect x="14" y="4" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></svg>',
};

/* ------------------------------------------------------------ galeri dataset/ (CEDAR) */
let _dataset = null;
async function muatDataset() {
  if (!_dataset) _dataset = await api("/api/dataset");
  return _dataset;
}

/* Memilih gambar langsung dari folder dataset/. Gambar diunduh lalu dikirim seperti unggahan biasa;
   server mengenalinya dari isi file, jadi hasilnya identik dengan latih.py dan label sebenarnya diketahui. */
async function bukaGaleri({ multiple = false, onFile, judul = "Pilih tanda tangan dari dataset" }) {
  let d;
  try { d = await muatDataset(); } catch (e) { toast(e.message); return; }
  if (!d.orang.length) { toast("Folder dataset/ kosong atau tidak ditemukan."); return; }
  const m = document.createElement("div");
  m.className = "modal";
  m.innerHTML = `<div class="galeri" role="dialog" aria-label="${esc(judul)}">
      <div class="galeri-kepala"><div><b>${esc(judul)}</b>
        <div class="kecil">${multiple ? "Klik beberapa gambar, lalu tekan Selesai." : "Klik satu gambar."}
          <i class="pil cedar">ref</i> = salah satu 5 TTD referensi profil CEDAR saat pelatihan.</div></div>
        <select aria-label="Pilih orang">${d.orang.map((o) => `<option>${esc(o.nama)}</option>`).join("")}</select>
        <button type="button" class="tombol garis kecil" data-g="tutup">${multiple ? "Selesai" : "Tutup"}</button></div>
      <div class="galeri-isi"></div>
      <div class="galeri-info">Sumber: CEDAR Signature (Srihari dkk., University at Buffalo).</div></div>`;
  document.body.appendChild(m);
  const pilih = $("select", m), isi = $(".galeri-isi", m), info = $(".galeri-info", m);
  let jumlah = 0;
  const gambar = () => {
    const o = d.orang.find((x) => x.nama === pilih.value);
    const ref = new Set(d.referensi[o.nama] || []);
    const kartu = (rel) => `<button type="button" class="galeri-kartu" data-rel="${esc(rel)}">
        <img src="/dataset/${esc(rel)}" alt="${esc(rel)}" loading="lazy">
        <span>${esc(rel.split("/")[2])}${ref.has(rel) ? ' <i class="pil cedar">ref</i>' : ""}</span></button>`;
    isi.innerHTML = `<h4>Asli (${o.asli.length})</h4><div class="galeri-grid">${o.asli.map(kartu).join("")}</div>
      <h4>Palsu (${o.palsu.length})</h4><div class="galeri-grid">${o.palsu.map(kartu).join("")}</div>`;
  };
  pilih.addEventListener("change", gambar);
  gambar();
  m.addEventListener("click", async (e) => {
    if (e.target === m || e.target.closest('[data-g="tutup"]')) { m.remove(); return; }
    const k = e.target.closest("[data-rel]");
    if (!k || k.disabled) return;
    k.disabled = true;
    k.classList.add("memuat");
    try {
      const r = await fetch("/dataset/" + k.dataset.rel);
      if (!r.ok) throw new Error("Gambar dataset tidak bisa dibuka.");
      const blob = await r.blob();
      const file = new File([blob], k.dataset.rel.replaceAll("/", "_"), { type: blob.type || "image/png" });
      const lanjut = await onFile(file);
      k.classList.remove("memuat");
      k.classList.add("dipilih");
      jumlah++;
      info.textContent = `${jumlah} gambar dipilih (terakhir: ${k.dataset.rel}).`;
      if (!multiple || lanjut === false) m.remove();
    } catch (err) {
      toast(err.message);
      k.disabled = false;
      k.classList.remove("memuat");
    }
  });
}

/* ------------------------------------------------------------ memilih gambar */
function pilihFile({ multiple = false, kamera = false } = {}) {
  return new Promise((selesai) => {
    const inp = document.createElement("input");
    inp.type = "file";
    inp.accept = "image/*";
    inp.multiple = multiple;
    if (kamera) inp.capture = "environment";
    inp.onchange = () => selesai([...inp.files]);
    inp.click();
  });
}

/* Kamera di browser. Butuh "secure context" (localhost atau https).
   Kalau tidak tersedia (mis. ponsel lewat http://IP-laptop), pakai kamera bawaan ponsel lewat input file. */
async function bukaKamera({ judul = "Arahkan tanda tangan ke dalam bingkai", onAmbil, terus = false }) {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.isSecureContext) {
    const f = await pilihFile({ kamera: true });
    if (f[0]) await onAmbil(f[0]);
    return;
  }
  const m = document.createElement("div");
  m.className = "modal";
  m.innerHTML = `<div class="modal-isi">
      <div class="info" id="kam-info">${esc(judul)}</div>
      <div class="layar"><video playsinline autoplay muted></video><div class="bingkai"></div></div>
      <div class="modal-bawah">
        <button class="tombol garis kecil" data-aksi="batal">Selesai</button>
        <button class="rana" data-aksi="ambil" title="Ambil foto" aria-label="Ambil foto"></button>
        <button class="tombol garis kecil" data-aksi="ganti">Ganti kamera</button>
      </div></div>`;
  document.body.appendChild(m);
  const video = $("video", m);
  let arah = "environment", stream = null;

  const tutup = () => { if (stream) stream.getTracks().forEach((t) => t.stop()); m.remove(); };
  const mulai = async () => {
    if (stream) stream.getTracks().forEach((t) => t.stop());
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: arah, width: { ideal: 1920 }, height: { ideal: 1080 } }, audio: false });
      video.srcObject = stream;
    } catch (e) {
      tutup();
      toast("Kamera tidak bisa dibuka. Pilih foto dari galeri saja.");
      const f = await pilihFile({ kamera: true });
      if (f[0]) await onAmbil(f[0]);
    }
  };
  await mulai();

  m.addEventListener("click", async (e) => {
    const aksi = e.target.closest("[data-aksi]")?.dataset.aksi;
    if (aksi === "batal") tutup();
    if (aksi === "ganti") { arah = arah === "environment" ? "user" : "environment"; mulai(); }
    if (aksi === "ambil") {
      const vw = video.videoWidth, vh = video.videoHeight;
      if (!vw) return;
      // potong sesuai bingkai 2:1 (lebar 84% layar, di tengah)
      let w = vw * 0.84, h = w / 2;
      if (h > vh * 0.95) { h = vh * 0.95; w = h * 2; }
      const x = (vw - w) / 2, y = (vh - h) / 2;
      const c = document.createElement("canvas");
      c.width = Math.round(w); c.height = Math.round(h);
      c.getContext("2d").drawImage(video, x, y, w, h, 0, 0, c.width, c.height);
      video.classList.remove("kilat"); void video.offsetWidth; video.classList.add("kilat");
      const blob = await new Promise((r) => c.toBlob(r, "image/jpeg", 0.92));
      const file = new File([blob], `kamera_${Date.now()}.jpg`, { type: "image/jpeg" });
      const lanjut = await onAmbil(file, (teks) => { $("#kam-info", m).textContent = teks; });
      if (!terus || lanjut === false) tutup();
    }
  });
}

/* Zona unggah ala alat PDF online: tombol besar, seret-lepas, tempel (Ctrl+V), dan kamera */
function buatZona(el, { onFile, multiple = false, teks = "Pilih gambar tanda tangan", kameraTerus = false, judulKamera, judulDataset }) {
  el.classList.add("zona");
  el.innerHTML = `<div class="baris-tombol">
      <button type="button" class="tombol tombol-besar" data-z="pilih">${IKON.unggah} ${esc(teks)}</button>
      <button type="button" class="tombol tombol-besar oranye" data-z="kamera">${IKON.kamera} Scan dengan kamera</button>
      ${document.body.dataset.adaDataset === "1" ? `<button type="button" class="tombol tombol-besar garis" data-z="dataset">${IKON.dataset} Pilih dari dataset</button>` : ""}
    </div>
    <div class="kecil">atau seret gambar ke sini · tempel dengan Ctrl+V · JPG/PNG</div>`;
  const kirim = async (files) => { for (const f of files) if (f.type.startsWith("image/")) { if ((await onFile(f)) === false) break; } };
  el.addEventListener("click", async (e) => {
    const z = e.target.closest("[data-z]")?.dataset.z;
    if (z === "pilih") kirim(await pilihFile({ multiple }));
    if (z === "kamera") bukaKamera({ judul: judulKamera, terus: kameraTerus, onAmbil: (f, info) => onFile(f, info) });
    if (z === "dataset") bukaGaleri({ multiple, judul: judulDataset, onFile: (f) => onFile(f) });
  });
  el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("seret"); });
  el.addEventListener("dragleave", () => el.classList.remove("seret"));
  el.addEventListener("drop", (e) => { e.preventDefault(); el.classList.remove("seret"); kirim([...e.dataTransfer.files]); });
  document.addEventListener("paste", (e) => {
    if (!document.body.contains(el) || el.classList.contains("sembunyi")) return;
    const f = [...(e.clipboardData?.files || [])];
    if (f.length) kirim(f);
  });
}

/* Kolom tanda tangan langsung di layar (mouse, jari, atau pena).
   Hasilnya PNG latar putih + tinta hitam, lalu diproses sama persis seperti gambar unggahan. */
function buatPadTtd(el, { teksSimpan = "Pakai tanda tangan ini", onSimpan }) {
  el.classList.add("pad-ttd");
  el.innerHTML = `<div class="pad-judul"><b>✍ Tanda tangan langsung di sini</b><span>pakai mouse, jari (HP/tablet), atau pena</span></div>
    <div class="pad-kanvas"><canvas width="1000" height="400" aria-label="Area tanda tangan"></canvas>
      <div class="pad-garis"></div><div class="pad-petunjuk">Tanda tangan di sini</div></div>
    <div class="pad-aksi"><span class="info"></span>
      <button type="button" class="tombol garis kecil" data-pad="ulang">↶ Urungkan</button>
      <button type="button" class="tombol garis kecil" data-pad="hapus">Bersihkan</button>
      <button type="button" class="tombol" data-pad="simpan" disabled>${esc(teksSimpan)}</button></div>`;
  const cv = $("canvas", el), ctx = cv.getContext("2d");
  const TEBAL = 5;          // tebal goresan (piksel kanvas), mirip tinta pulpen pada citra scan
  let goresan = [], aktif = null;

  function gores(t) {
    ctx.beginPath();
    ctx.moveTo(t[0].x, t[0].y);
    if (t.length === 1) ctx.lineTo(t[0].x + 0.1, t[0].y);   // titik
    for (let i = 1; i < t.length - 1; i++) {                 // kurva halus lewat titik tengah
      ctx.quadraticCurveTo(t[i].x, t[i].y, (t[i].x + t[i + 1].x) / 2, (t[i].y + t[i + 1].y) / 2);
    }
    if (t.length > 1) ctx.lineTo(t[t.length - 1].x, t[t.length - 1].y);
    ctx.stroke();
  }
  function gambarUlang() {
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, cv.width, cv.height);                // latar putih (PNG transparan akan terbaca hitam)
    ctx.strokeStyle = "#111"; ctx.lineWidth = TEBAL; ctx.lineCap = "round"; ctx.lineJoin = "round";
    goresan.forEach(gores);
    $(".pad-petunjuk", el).classList.toggle("sembunyi", goresan.length > 0);
    $('[data-pad="simpan"]', el).disabled = goresan.length === 0;
  }
  const titik = (e) => {
    const r = cv.getBoundingClientRect();
    return { x: ((e.clientX - r.left) * cv.width) / r.width, y: ((e.clientY - r.top) * cv.height) / r.height };
  };
  cv.addEventListener("pointerdown", (e) => {
    e.preventDefault();
    try { cv.setPointerCapture(e.pointerId); } catch { /* tidak didukung: tetap bisa menggambar */ }
    aktif = [titik(e)];
    goresan.push(aktif);
    gambarUlang();
  });
  cv.addEventListener("pointermove", (e) => {
    if (!aktif) return;
    for (const c of (e.getCoalescedEvents ? e.getCoalescedEvents() : [])) aktif.push(titik(c));
    if (!e.getCoalescedEvents || !e.getCoalescedEvents().length) aktif.push(titik(e));
    gambarUlang();
  });
  const lepas = () => { aktif = null; };
  cv.addEventListener("pointerup", lepas);
  cv.addEventListener("pointercancel", lepas);

  const info = (teks) => { $(".info", el).textContent = teks || ""; };
  el.addEventListener("click", async (e) => {
    const aksi = e.target.closest("[data-pad]")?.dataset.pad;
    if (aksi === "ulang") { goresan.pop(); gambarUlang(); }
    if (aksi === "hapus") { goresan = []; gambarUlang(); }
    if (aksi === "simpan" && goresan.length) {
      const tombol = e.target.closest("button");
      tombol.disabled = true;
      const blob = await new Promise((r) => cv.toBlob(r, "image/png"));
      const file = new File([blob], `tulis_${Date.now()}.png`, { type: "image/png" });
      if ((await onSimpan(file, info)) !== false) goresan = [];   // berhasil -> kosongkan kolom
      gambarUlang();
    }
  });
  gambarUlang();
}

/* -> { gambar: hasil scan (data URL), dikenali: path dataset jika gambar berasal dari dataset/ } */
async function scan(file) {
  const fd = new FormData();
  fd.append("gambar", file);
  return api("/api/praproses", { method: "POST", body: fd });
}

const ketDikenali = (rel) => rel ? `<br><small class="dikenali">dikenali dari dataset: ${esc(rel)}</small>` : "";

/* ------------------------------------------------------------ tampilan hasil (KNN + fuzzy) */
const KELAS = { TERIMA: "terima", "PERIKSA MANUAL": "periksa", TOLAK: "tolak" };
const VONIS = {
  TERIMA: { kelas: "asli", judul: "TERIMA", ket: "Tanda tangan kemungkinan besar asli." },
  "PERIKSA MANUAL": { kelas: "periksa", judul: "PERIKSA MANUAL", ket: "Sistem ragu-ragu. Sebaiknya dicek langsung oleh manusia." },
  TOLAK: { kelas: "palsu", judul: "TOLAK", ket: "Tanda tangan kemungkinan besar palsu." },
};
IKON.tanya = '<svg width="30" height="30" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M9 9a3 3 0 1 1 4 2.8c-.7.3-1 .9-1 1.6V14M12 18v.5"/></svg>';
const batas = (v, a = 0, b = 100) => Math.max(a, Math.min(b, v));
const pilKeputusan = (k) => `<span class="pil ${KELAS[k] || ""}">${esc(k)}</span>`;

function htmlMeterZona(skor, bt, bk) {
  return `<div class="meter-zona" role="img" aria-label="Skor kecurigaan ${angka(skor, 1)} dari 100">
      <i style="width:${bt}%;background:#BFE3CF"></i><i style="width:${bk - bt}%;background:#F6E2B0"></i><i style="width:${100 - bk}%;background:#F3C3BE"></i>
      <div class="jarum" style="left:${batas(skor)}%"><span>${angka(skor, 1)}</span></div>
      ${[0, bt, bk, 100].map((v) => `<div class="skala" style="left:${v}%">${v}</div>`).join("")}
    </div>`;
}

/* nilai fungsi keanggotaan trapesium (sama dengan trapmf di fuzzy_ttd.py) */
function trap(t, [a, b, c, d]) {
  if (t >= b && t <= c) return 1;
  if (t <= a || t >= d) return 0;
  return t < b ? (t - a) / (b - a) : (d - t) / (d - c);
}

/* Grafik defuzzifikasi: himpunan output, daerah hasil agregasi, dan centroid */
function svgAgregasi(h) {
  const W = 640, H = 210, ml = 36, mr = 14, mt = 14, mb = 32;
  const x = (v) => ml + (v / 100) * (W - ml - mr);
  const y = (v) => mt + (1 - v) * (H - mt - mb);
  const warna = { rendah: "#1E8E5A", sedang: "#B7791F", tinggi: "#C7372F" };
  const garis = Object.entries(h.himpunan_curiga).map(([nama, p]) => {
    const d = Array.from({ length: 101 }, (_, t) => `${t ? "L" : "M"}${x(t).toFixed(1)},${y(trap(t, p)).toFixed(1)}`).join("");
    return `<path d="${d}" fill="none" stroke="${warna[nama]}" stroke-width="1.5" stroke-dasharray="5 4" opacity=".8"/>
      <text x="${x((p[1] + p[2]) / 2)}" y="${y(1) - 3}" text-anchor="middle" font-size="11" fill="${warna[nama]}">${nama}</text>`;
  }).join("");
  const k = h.kurva;
  const area = `M${x(k.x[0])},${y(0)}` + k.x.map((t, i) => `L${x(t).toFixed(1)},${y(k.y[i]).toFixed(1)}`).join("") + `L${x(k.x[k.x.length - 1])},${y(0)}Z`;
  const sumbu = [0, 20, 40, 60, 80, 100].map((t) => `<text x="${x(t)}" y="${H - mb + 16}" text-anchor="middle" font-size="11" fill="#5A6375">${t}</text>`).join("");
  const sy = [0, 0.5, 1].map((v) => `<line x1="${ml}" x2="${W - mr}" y1="${y(v)}" y2="${y(v)}" stroke="#ECEAE4"/><text x="${ml - 6}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="#5A6375">${v}</text>`).join("");
  return `<div class="grafik"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Grafik agregasi fuzzy dan centroid">
      ${sy}${sumbu}
      <path d="${area}" fill="#2F5BC4" fill-opacity=".22" stroke="#2F5BC4" stroke-width="2"/>
      ${garis}
      <line x1="${x(h.skor)}" x2="${x(h.skor)}" y1="${mt}" y2="${y(0)}" stroke="#16213A" stroke-width="2"/>
      <text x="${x(h.skor) + (h.skor > 70 ? -6 : 6)}" y="${mt + 26}" text-anchor="${h.skor > 70 ? "end" : "start"}" font-size="12" font-weight="700" fill="#16213A" paint-order="stroke" stroke="#fff" stroke-width="4">centroid = ${angka(h.skor, 1)}</text>
      <text x="${(ml + W - mr) / 2}" y="${H - 2}" text-anchor="middle" font-size="12" fill="#5A6375">Skor kecurigaan</text>
    </svg></div>`;
}

function htmlKeanggotaan(judul, mu) {
  return `<table><thead><tr><th>${esc(judul)}</th><th class="num" style="text-transform:none">derajat μ</th><th></th></tr></thead><tbody>
    ${Object.entries(mu).map(([n, v]) => `<tr class="${v > 0 ? "aktif" : "redup"}"><td>${esc(n)}</td><td class="num">${angka(v, 2)}</td>
      <td><div class="bar-mini"><div style="width:${v * 100}%"></div></div></td></tr>`).join("")}</tbody></table>`;
}

/* Label sebenarnya (hanya jika pemilik profil dan gambar uji sama-sama berasal dari dataset/) */
function htmlLabelSebenarnya(h) {
  if (!h.label_sebenarnya) return "";
  const ragu = h.keputusan === "PERIKSA MANUAL";
  const benar = (h.label_sebenarnya === "asli") === (h.keputusan === "TERIMA");
  const kelas = ragu ? "ragu" : benar ? "benar" : "salah";
  const nilai = ragu ? "perlu dicek manual" : benar ? "BENAR" : "SALAH";
  const orangLain = h.label_sebenarnya === "palsu" && (h.sumber_uji || "").includes("/asli/") ? " (TTD asli orang lain)" : "";
  return `<div class="label-asli ${kelas}">Label sebenarnya di dataset: <b>${esc(h.label_sebenarnya.toUpperCase())}${orangLain}</b>
    · Keputusan sistem: <b>${esc(h.keputusan)}</b> → <b>${nilai}</b></div>`;
}

/* Perbandingan visual: TTD asli paling mirip, TTD yang dicek, dan keduanya ditumpuk */
function htmlPerbandingan(h) {
  const p = h.perbandingan;
  if (!p) return "";
  let banding = "";
  if (p.rata_antar_asli != null && p.rata_antar_asli > 0) {
    const maks = Math.max(p.rata_antar_asli, p.rata_uji_ke_asli);
    const kali = p.rata_uji_ke_asli / p.rata_antar_asli;
    const curiga = kali > 1.3;
    const baris = (teks, nilai, kelas) => `<div class="baris-angka"><span>${teks}</span>
        <div class="bar-mini ${kelas}"><div style="width:${(nilai / maks) * 100}%"></div></div><b>${angka(nilai)}</b></div>`;
    banding = baris("Perbedaan wajar antar sesama TTD asli", p.rata_antar_asli, "hijau") +
      baris("Perbedaan TTD yang dicek vs TTD asli", p.rata_uji_ke_asli, curiga ? "merah" : "hijau") +
      `<div class="kesimpulan-banding ${curiga ? "curiga" : "wajar"}">${curiga
        ? `Perbedaannya ${angka(kali, 1)}× lebih besar daripada perbedaan wajar antar TTD asli → mencurigakan.`
        : `Perbedaannya ${angka(kali, 1)}× perbedaan wajar antar TTD asli → masih dalam batas wajar.`}</div>`;
  }
  return `<div class="tahap"><h3>Perbandingan visual <small>TTD asli yang paling mirip vs TTD yang dicek</small></h3>
      <div class="banding">
        <figure><img src="${p.gambar_terdekat}" alt="TTD asli paling mirip"><figcaption>✓ TTD asli paling mirip<small>${esc(p.terdekat)}</small></figcaption></figure>
        <figure><img src="${h.uji}" alt="TTD yang dicek"><figcaption>? TTD yang dicek<small>${esc(h.sumber_uji || "")}</small></figcaption></figure>
        <figure><img src="${p.tumpang_tindih}" alt="Kedua TTD ditumpuk"><figcaption>Ditumpuk:
          <span style="color:#1F9D55">■ hanya di asli</span> · <span style="color:#E5322D">■ hanya di yang dicek</span> · ■ sama</figcaption></figure>
      </div>
      ${banding}
      <p class="kecil-abu">Semua TTD asli (${p.per_contoh.length}), urut dari yang paling mirip. Angka = perbedaan fitur (RMS pada fitur pilihan GA), makin kecil makin mirip.</p>
      <div class="thumbs-beda">${p.per_contoh.map((c, i) => `<figure class="${i === 0 ? "terdekat" : ""}">
        <img src="${c.gambar}" alt="${esc(c.nama)}" title="${esc(c.nama)}"><figcaption>${angka(c.beda)}</figcaption></figure>`).join("")}</div>
    </div>`;
}

/* Langkah KNN: contoh hitung jarak Euclidean, K tetangga terdekat, dan voting */
function htmlKnn(h) {
  const k = h.knn;
  const asal = (t) => t.asal ? `${t.asal.orang} ↔ ${t.asal.jenis}/${t.asal.file}` : "(asal tidak diketahui)";
  const t1 = k.tetangga[0];
  const lebar = Math.max(...h.selisih.map((s) => s.fitur.length));
  let jumlah = 0;
  const sub = h.selisih.map((s, j) => {
    const a = k.x[j], b = t1.vektor[j], q = (a - b) ** 2;
    jumlah += q;
    return `${s.fitur.padEnd(lebar)}  (${a.toFixed(3)} − ${b.toFixed(3)})² = ${q.toFixed(6)}`;
  }).join("\n");
  const tetangga = k.tetangga.map((t) => `<tr class="${t.sama_dengan_uji ? "sama" : ""}"><td>${t.peringkat}</td>
      <td>${esc(asal(t))}${t.sama_dengan_uji ? " ⚠ gambar yang sama" : ""}</td>
      <td><span class="pil ${t.label}">${t.label}</span></td><td class="num">${angka(t.jarak)}</td></tr>`).join("");
  const pAsli = k.jumlah_asli / k.k;
  return `<div class="tahap"><h3>Langkah 2 · K-Nearest Neighbor <small>K = ${k.k} (dipilih algoritma genetika), jarak Euclidean</small></h3>
      <p>Vektor selisih TTD ini dibandingkan dengan <b>${k.jumlah_data_latih} vektor selisih data latih</b> yang labelnya sudah diketahui.
        Contoh: <i>orang_18 ↔ palsu/01.png</i> = selisih TTD palsu 01 terhadap profil orang_18.</p>
      <p class="kecil-abu">Contoh hitung jarak ke data latih terdekat (#1, ${esc(asal(t1))}):</p>
      <div class="substitusi">${esc(sub)}\n${"─".repeat(lebar + 36)}\n<span class="total">${esc("Σ".padEnd(lebar))}  = ${jumlah.toFixed(6)}
d = √${jumlah.toFixed(6)} = ${t1.jarak.toFixed(3)}</span></div>
      <p class="kecil-abu">Semua jarak diurutkan dari yang terkecil, lalu diambil ${k.k} teratas:</p>
      <div class="tabel-gulir"><table><thead><tr><th>#</th><th>Data latih (orang ↔ TTD)</th><th>Label</th><th class="num">Jarak</th></tr></thead>
        <tbody>${tetangga}</tbody></table></div>
      <div class="chips">${k.tetangga.map((t) => `<span class="chip ${t.label}">#${t.peringkat} ${t.label}</span>`).join("")}</div>
      <div class="substitusi">Tetangga berlabel asli = ${k.jumlah_asli}, berlabel palsu = ${k.jumlah_palsu}
vote_asli = P(asli) = ${k.jumlah_asli} / ${k.k} = ${pAsli.toFixed(2)}</div>
      <div class="hasil-hitung ${k.prediksi}">Prediksi KNN saja: ${k.prediksi.toUpperCase()} (P(asli) ${pAsli > 0.5 ? ">" : "≤"} 0,5).
        Hasil ini belum keputusan akhir: vote_asli diteruskan ke logika fuzzy.</div>
    </div>`;
}

function htmlHasil(h, { gambarKiri = [], judulKiri = "Rujukan", catatan = "" } = {}) {
  const v = VONIS[h.keputusan];
  const lambang = h.keputusan === "TERIMA" ? IKON.centang : h.keputusan === "TOLAK" ? IKON.silang : IKON.tanya;
  const aturan = h.aturan.map((a, i) => `<tr class="${a.alpha > 0 ? "aktif" : "redup"}">
      <td>R${i + 1}</td><td>JIKA vote <b>${a.vote}</b> DAN jarak <b>${a.jarak}</b></td>
      <td>MAKA <span class="pil curiga-${a.curiga}">${a.curiga}</span></td><td class="num">${angka(a.alpha, 2)}</td></tr>`).join("");
  const maksSelisih = Math.max(0.5, ...h.selisih.map((s) => s.nilai));
  const selisih = h.selisih.map((s) => `<tr><td>${esc(s.fitur)}</td><td class="num">${angka(s.profil)}</td><td class="num">${angka(s.uji)}</td>
      <td class="num"><b>${angka(s.nilai)}</b></td>
      <td style="width:35%"><div class="bar-mini"><div style="width:${(s.nilai / maksSelisih) * 100}%"></div></div></td></tr>`).join("");
  const peringatan = (h.peringatan || []).map((p) => `<div class="catatan peringatan">⚠ ${esc(p)}</div>`).join("");
  return `<div class="vonis ${v.kelas}">
      <div class="lambang">${lambang}</div>
      <div><h2>${v.judul}</h2>
      <p>${v.ket} Skor kecurigaan <b>${angka(h.skor, 1)} / 100</b>. Diproses dalam ${angka(h.detik, 2)} detik.</p></div>
    </div>
    ${catatan}
    ${htmlLabelSebenarnya(h)}
    ${peringatan}
    ${htmlMeterZona(h.skor, h.batas_terima, h.batas_tolak)}
    <div class="tiga">
      <div class="stat"><div class="angka">${angka(h.vote_asli, 2)}</div><div class="ket">vote_asli KNN: ${h.tetangga_asli} dari ${h.k} tetangga terdekat berlabel asli</div></div>
      <div class="stat"><div class="angka">${angka(h.jarak, 2)}</div><div class="ket">Jarak ke profil (0 = identik, 1 = sangat jauh)</div></div>
      <div class="stat"><div class="angka">${angka(h.skor, 1)}</div><div class="ket">Skor kecurigaan fuzzy (&lt; ${h.batas_terima} terima, &gt; ${h.batas_tolak} tolak)</div></div>
    </div>
    <div class="pratinjau" style="grid-template-columns:${gambarKiri.length > 1 ? "3fr 2fr" : "1fr 1fr"}">
      ${gambarKiri.length ? `<figure style="display:flex;flex-direction:column;justify-content:center"><div class="thumbs" style="margin:0;grid-template-columns:repeat(${gambarKiri.length > 1 ? 3 : 1},1fr)">${gambarKiri.map((u) => `<img src="${u}" alt="">`).join("")}</div><figcaption>${esc(judulKiri)}</figcaption></figure>` : ""}
      ${h.uji ? `<figure style="display:flex;flex-direction:column;justify-content:center"><img src="${h.uji}" alt=""><figcaption>TTD yang dicek (hasil scan)</figcaption></figure>` : ""}
    </div>

    ${htmlPerbandingan(h)}

    <div class="tahap"><h3>Langkah 1 · Vektor selisih <small>|fitur uji − profil| pada ${h.selisih.length} fitur pilihan GA (makin kecil makin mirip)</small></h3>
      <div class="tabel-gulir"><table><thead><tr><th>Fitur</th><th class="num">Profil</th><th class="num">TTD uji</th><th class="num">Selisih</th><th></th></tr></thead>
        <tbody>${selisih}</tbody></table></div></div>

    ${htmlKnn(h)}

    <div class="tahap"><h3>Langkah 3 · Fuzzifikasi <small>vote_asli = ${angka(h.vote_asli, 2)}, jarak = ${angka(h.jarak, 2)}</small></h3>
      <div class="substitusi">jarak ke profil = ‖selisih‖ / √${h.selisih.length} = ${h.jarak_profil.toFixed(4)}
jarak = ${h.jarak_profil.toFixed(4)} / ${h.skala_jarak.toFixed(4)} (persentil-95 data latih) = ${h.jarak_mentah.toFixed(2)}${h.jarak_mentah > 1 ? "  → dibatasi menjadi 1,00" : ""}</div>
      <div class="dua-kolom">${htmlKeanggotaan("vote_asli", h.mu_vote)}${htmlKeanggotaan("jarak", h.mu_jarak)}</div></div>

    <div class="tahap"><h3>Langkah 4 · Inferensi Mamdani <small>α = min(μ vote, μ jarak); aturan dengan α &gt; 0 aktif</small></h3>
      <div class="tabel-gulir"><table><thead><tr><th>#</th><th>Aturan</th><th>Output</th><th class="num" style="text-transform:none">α</th></tr></thead><tbody>${aturan}</tbody></table></div></div>

    <div class="tahap"><h3>Langkah 5 · Agregasi (max) dan defuzzifikasi centroid</h3>
      ${svgAgregasi(h)}
      <p class="kecil" style="font-size:13px;color:var(--teks-2)">Daerah biru = gabungan output semua aturan aktif yang dipotong setinggi α. Titik berat (centroid) daerah ini = skor kecurigaan.</p></div>

    <p class="catatan" style="margin-top:16px">Hasil ini adalah alat bantu untuk tugas akademik, bukan bukti hukum.</p>`;
}

/* ------------------------------------------------------------ halaman */
const HALAMAN = {};

HALAMAN.index = async () => {
  try {
    const r = await api("/api/ringkasan");
    $("#st-profil").textContent = r.profil;
    $("#st-cek").textContent = r.cek;
    $("#st-label").textContent = r.berlabel;
    $("#st-dataset").textContent = r.orang_dataset;
    $("#st-model").textContent = `K=${r.k} · ${r.jumlah_fitur} fitur`;
  } catch { /* abaikan */ }
};

/* Bagian "untuk evaluasi" di bawah hasil: tandai kebenaran TTD (asli/palsu) untuk menu Evaluasi */
function htmlBagianLabel(h) {
  const otomatis = h.label_sebenarnya
    ? `<div class="kecil-abu" style="margin:0 0 6px">Label sudah diisi otomatis dari dataset: <b>${esc(h.label_sebenarnya)}</b>. Ubah jika salah.</div>` : "";
  return `<div style="margin-top:16px;border-top:1px solid var(--garis);padding-top:14px">${otomatis}
      <b>Untuk evaluasi:</b> sebenarnya TTD ini…
      <button class="tombol garis kecil" data-label="asli">Asli</button>
      <button class="tombol garis kecil" data-label="palsu">Palsu (tiruan)</button>
      <span class="label-ok kecil" style="color:var(--hijau);font-weight:600">${h.label_sebenarnya ? `✓ ditandai ${esc(h.label_sebenarnya)}` : ""}</span>
      <div class="kecil" style="color:var(--teks-2);font-size:13px;margin-top:4px">Tersimpan di <a href="/riwayat">Riwayat</a> #${h.riwayat_id}.
        Label dipakai menu <a href="/evaluasi">Evaluasi</a> untuk menghitung FAR dan FRR.</div></div>`;
}

function pasangLabel(kotak, h) {
  kotak.onclick = async (e) => {
    const b = e.target.closest("[data-label]");
    if (!b) return;
    await api(`/api/riwayat/${h.riwayat_id}/label`, { json: { label: b.dataset.label } });
    $(".label-ok", kotak).textContent = `✓ ditandai ${b.dataset.label}`;
  };
}

HALAMAN.daftar = (N) => {
  const slots = Array(N).fill(null);
  const grid = $("#slot-grid");
  const galat = $("#galat");

  function gambarSlot() {
    grid.innerHTML = slots.map((s, i) => s && s.scan
      ? `<div class="slot isi" title="${esc(s.dikenali || s.file.name)}"><span class="nomor">${i + 1}</span><img src="${s.scan}" alt="Tanda tangan ${i + 1}">
           <div class="aksi"><button type="button" class="tombol garis kecil" data-hapus="${i}">Hapus</button></div></div>`
      : `<div class="slot${s ? " memuat" : ""}" data-slot="${i}" tabindex="0" role="button" aria-label="Isi tanda tangan ${i + 1}">
           <span class="nomor">${i + 1}</span><span class="plus">+</span><span>TTD asli ke-${i + 1}</span></div>`).join("");
    const terisi = slots.filter((s) => s && s.scan).length;
    $("#progres").style.width = (terisi / N) * 100 + "%";
    $("#hitung").textContent = `${terisi} dari ${N} tanda tangan asli`;
    $("#simpan").disabled = terisi < N;
  }

  async function isi(i, file) {
    slots[i] = { file, scan: null };
    gambarSlot();
    try {
      const s = await scan(file);
      slots[i].scan = s.gambar;
      slots[i].dikenali = s.dikenali;
      tampilGalat(galat, "");
    } catch (e) {
      slots[i] = null;
      tampilGalat(galat, `TTD ke-${i + 1}: ${e.message}`);
    }
    gambarSlot();
  }

  const kosongBerikut = () => slots.findIndex((s) => s === null);
  buatZona($("#zona"), {
    multiple: true, kameraTerus: true, teks: `Pilih ${N} gambar`,
    judulKamera: "Scan TTD asli satu per satu. Tekan tombol oranye untuk tiap tanda tangan.",
    judulDataset: `Pilih ${N} TTD asli dari orang yang sama`,
    onFile: async (f, info) => {
      const i = kosongBerikut();
      if (i < 0) { toast("Semua slot sudah terisi. Hapus salah satu untuk mengganti."); return false; }
      await isi(i, f);
      const sisa = slots.filter((s) => s === null).length;
      if (info) info(sisa ? `Tersimpan TTD ke-${i + 1}. Lanjut TTD ke-${kosongBerikut() + 1} (sisa ${sisa}).` : "Semua TTD sudah lengkap.");
      return sisa > 0;
    },
  });

  buatPadTtd($("#pad"), {
    teksSimpan: "Masukkan ke slot",
    onSimpan: async (f, info) => {
      const i = kosongBerikut();
      if (i < 0) { toast("Semua slot sudah terisi. Hapus salah satu untuk mengganti."); return false; }
      await isi(i, f);
      if (!slots[i]) return false;                  // gagal diproses: coretan tetap ada untuk diperbaiki
      const sisa = slots.filter((s) => s === null).length;
      info(sisa ? `TTD ke-${i + 1} masuk. Tulis TTD ke-${kosongBerikut() + 1} (sisa ${sisa}).` : "Semua slot sudah lengkap.");
      return true;
    },
  });

  grid.addEventListener("click", async (e) => {
    const h = e.target.closest("[data-hapus]");
    if (h) { slots[+h.dataset.hapus] = null; gambarSlot(); return; }
    const s = e.target.closest("[data-slot]");
    if (s && !s.classList.contains("memuat")) {
      const f = await pilihFile();
      if (f[0]) isi(+s.dataset.slot, f[0]);
    }
  });

  $("#form-daftar").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    fd.set("izin", $("#izin").checked ? "1" : "0");
    slots.forEach((s, i) => fd.append(`rujukan${i}`, s.file));
    const btn = $("#simpan");
    btn.disabled = true; btn.textContent = "Mengekstrak fitur & menyimpan…";
    try {
      const p = await api("/api/profil", { method: "POST", body: fd });
      $("#form-daftar").classList.add("sembunyi");
      $("#sukses").classList.remove("sembunyi");
      $("#sukses").innerHTML = `<div class="vonis asli"><div class="lambang">${IKON.centang}</div><div>
          <h2>Tersimpan di database</h2><p>Profil <b>${esc(p.nama)}</b> dibuat dari rata-rata fitur ${p.rujukan.length} tanda tangan asli.</p></div></div>
        <div class="thumbs">${p.rujukan.map((u) => `<img src="${u}" alt="">`).join("")}</div>
        <p>Kecurigaan antar-TTD asli: <b>${p.konsistensi != null ? angka(p.konsistensi, 1) : "-"} / 100</b>
          <span class="kecil" style="color:var(--teks-2)">(tiap TTD asli dicek terhadap profil 4 TTD lainnya; makin rendah makin konsisten.
          Jika di atas 35, TTD asli orang ini pun bisa masuk PERIKSA MANUAL.)</span></p>
        <div class="baris-tombol" style="display:flex;gap:10px;flex-wrap:wrap">
          <a class="tombol" href="/cek?profil=${p.id}">Cek tanda tangan untuk ${esc(p.nama)} →</a>
          <a class="tombol garis" href="/daftar">Daftarkan orang lain</a></div>`;
    } catch (err) {
      tampilGalat(galat, err.message);
      btn.disabled = false;
    }
    btn.textContent = "Simpan ke database";
  });
  gambarSlot();
};

HALAMAN.cek = async () => {
  const pilih = $("#profil");
  const galat = $("#galat");
  let daftar = [], file = null;
  try { daftar = await api("/api/profil"); } catch (e) { tampilGalat(galat, e.message); }
  if (!daftar.length) {
    $("#isi-cek").innerHTML = `<div class="kosong">Belum ada profil. <a href="/daftar">Daftarkan TTD asli</a>
      atau <a href="/database">impor profil contoh CEDAR</a> dulu.</div>`;
    return;
  }
  pilih.innerHTML = `<option value="">— pilih pemilik tanda tangan —</option>` +
    daftar.map((p) => `<option value="${p.id}">${esc(p.nama)}${p.keterangan ? " · " + esc(p.keterangan) : ""}</option>`).join("");
  const awal = new URLSearchParams(location.search).get("profil");
  if (awal) pilih.value = awal;

  const segar = () => {
    const p = daftar.find((x) => String(x.id) === pilih.value);
    $("#thumbs").innerHTML = p ? p.rujukan.map((u, i) => `<img src="${u}" alt="Rujukan ${i + 1}">`).join("") : "";
    $("#tombol-cek").disabled = !(p && file);
  };
  pilih.addEventListener("change", segar);

  const pakaiFile = async (f) => {
    file = f;
    $("#pratinjau").innerHTML = `<figure><img src="${URL.createObjectURL(f)}" alt=""><figcaption>Gambar asli</figcaption></figure>
      <figure><img id="img-scan" alt=""><figcaption id="ket-scan">Hasil scan (yang diekstrak fiturnya)</figcaption></figure>`;
    try {
      const s = await scan(f);
      $("#img-scan").src = s.gambar;
      $("#ket-scan").innerHTML = "Hasil scan (yang diekstrak fiturnya)" + ketDikenali(s.dikenali);
      tampilGalat(galat, "");
    } catch (e) { file = null; tampilGalat(galat, e.message); }
    segar();
    return file !== null;
  };
  buatZona($("#zona"), {
    teks: "Pilih gambar TTD", judulKamera: "Arahkan TTD yang ingin dicek ke dalam bingkai",
    judulDataset: "Pilih TTD yang ingin dicek",
    onFile: async (f) => { await pakaiFile(f); return false; },
  });
  buatPadTtd($("#pad"), {
    teksSimpan: "Pakai untuk dicek",
    onSimpan: async (f, info) => {
      const ok = await pakaiFile(f);
      info(ok ? "Siap dicek. Tekan tombol Cek Keaslian di bawah." : "");
      return ok;
    },
  });

  $("#tombol-cek").addEventListener("click", async () => {
    const btn = $("#tombol-cek");
    btn.disabled = true; btn.textContent = "Menganalisis…";
    const fd = new FormData();
    fd.append("profil_id", pilih.value);
    fd.append("gambar", file);
    try {
      const h = await api("/api/cek", { method: "POST", body: fd });
      const kotak = $("#hasil");
      kotak.classList.remove("sembunyi");
      kotak.innerHTML = `<h2><span class="no">3</span> Hasil pengecekan untuk ${esc(h.profil.nama)}</h2>` +
        htmlHasil(h, { gambarKiri: h.profil.rujukan, judulKiri: `${h.profil.rujukan.length} TTD asli pembentuk profil` }) +
        htmlBagianLabel(h);
      pasangLabel(kotak, h);
      kotak.scrollIntoView({ behavior: "smooth" });
    } catch (e) { tampilGalat(galat, e.message); }
    btn.textContent = "Cek Keaslian";
    segar();
  });
  segar();
};

HALAMAN.bandingkan = (N) => {
  const f = { b: null };
  const MAKS = Number(document.body.dataset.maks || 10);
  const rujukan = [];                       // { file, scan, dikenali }
  const galat = $("#galat");
  const segar = () => { $("#tombol").disabled = !(rujukan.length && f.b); };

  const gambarA = () => {
    $("#grid-a").innerHTML = rujukan.map((r, i) => `<figure class="thumb-hapus" title="${esc(r.dikenali || r.file.name)}">
        <img src="${r.scan}" alt="Rujukan ${i + 1}"><button type="button" class="tombol merah kecil" data-hapus="${i}" aria-label="Hapus rujukan ${i + 1}">✕</button></figure>`).join("");
    $("#hitung-a").textContent = rujukan.length
      ? `${rujukan.length} TTD rujukan (maks. ${MAKS}, disarankan ${N} seperti saat pelatihan)`
      : `Belum ada TTD rujukan (masukkan 1–${MAKS}, disarankan ${N}).`;
    segar();
  };
  /* -> true jika berhasil ditambahkan */
  const tambahA = async (file) => {
    if (rujukan.length >= MAKS) { toast(`Maksimal ${MAKS} TTD rujukan.`); return false; }
    try {
      const s = await scan(file);
      rujukan.push({ file, scan: s.gambar, dikenali: s.dikenali });
      tampilGalat(galat, "");
      gambarA();
      return true;
    } catch (e) { tampilGalat(galat, `TTD rujukan: ${e.message}`); return false; }
  };
  const pakaiB = async (file) => {
    f.b = file;
    $("#pra-b").innerHTML = `<figure><img id="scan-b" alt=""><figcaption id="ket-b">Hasil scan</figcaption></figure>`;
    try {
      const s = await scan(file);
      $("#scan-b").src = s.gambar;
      $("#ket-b").innerHTML = "Hasil scan" + ketDikenali(s.dikenali);
      tampilGalat(galat, "");
    } catch (e) { f.b = null; tampilGalat(galat, e.message); }
    segar();
    return f.b !== null;
  };

  buatZona($("#zona-a"), {
    multiple: true, kameraTerus: true, teks: "Pilih gambar",
    judulKamera: "Scan TTD rujukan (asli) satu per satu", judulDataset: "Pilih TTD rujukan (asli)",
    onFile: async (file) => (await tambahA(file)) && rujukan.length < MAKS,
  });
  $("#grid-a").addEventListener("click", (e) => {
    const b = e.target.closest("[data-hapus]");
    if (b) { rujukan.splice(+b.dataset.hapus, 1); gambarA(); }
  });

  buatZona($("#zona-b"), {
    teks: "Pilih gambar", judulKamera: "Scan TTD yang dicek", judulDataset: "Pilih TTD yang ingin dicek",
    onFile: async (file) => { await pakaiB(file); return false; },
  });

  $("#tombol").addEventListener("click", async () => {
    const fd = new FormData();
    rujukan.forEach((r) => fd.append("gambar_a", r.file));
    fd.append("gambar_b", f.b);
    const btn = $("#tombol");
    btn.disabled = true; btn.textContent = "Menganalisis…";
    try {
      const h = await api("/api/bandingkan", { method: "POST", body: fd });
      const kotak = $("#hasil");
      kotak.classList.remove("sembunyi");
      const sedikit = h.jumlah_rujukan < N
        ? `<div class="catatan" style="margin-bottom:8px">Profil hanya dari ${h.jumlah_rujukan} TTD rujukan (saat pelatihan dipakai ${N}), jadi hasilnya kurang stabil.
            Untuk pemakaian berulang, <a href="/daftar">daftarkan ${N} TTD asli</a> lalu pakai menu <a href="/cek">Cek Keaslian</a>.</div>` : "";
      kotak.innerHTML = `<h2><span class="no">C</span> Hasil perbandingan</h2>` +
        htmlHasil(h, { gambarKiri: h.a, judulKiri: `${h.a.length} TTD rujukan (hasil scan)`, catatan: sedikit }) +
        htmlBagianLabel(h);
      pasangLabel(kotak, h);
      kotak.scrollIntoView({ behavior: "smooth" });
    } catch (e) { tampilGalat(galat, e.message); }
    btn.textContent = "Bandingkan";
    segar();
  });
  gambarA();
};

/* Form kata sandi Database: kirim JSON, lalu muat ulang halaman jika berhasil */
function pasangFormSandi(form, url, kotakGalat, ambilData) {
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const tombol = $("button[type=submit]", form);
    tombol.disabled = true;
    try {
      await api(url, { json: ambilData(new FormData(form)) });
      location.reload();
    } catch (err) {
      tampilGalat(kotakGalat, err.message);
      tombol.disabled = false;
    }
  });
}

/* Form kata sandi (templates/_kunci.html) di halaman Database dan Riwayat */
function pasangFormMasuk() {
  const form = $("#form-masuk");
  if (form) pasangFormSandi(form, "/api/sandi/masuk", $("#galat"), (fd) => ({ sandi: fd.get("sandi") }));
}

HALAMAN.database = async () => {
  pasangFormMasuk();
  const el = $("#daftar");
  if (!el) return;                                   // masih terkunci

  $("#keluar").addEventListener("click", async () => { await api("/api/sandi/keluar", { method: "POST" }); location.reload(); });
  $("#ganti-sandi").addEventListener("click", () => $("#form-ganti").classList.toggle("sembunyi"));
  $("#form-ganti").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/sandi/ganti", { json: { lama: fd.get("lama"), baru: fd.get("baru") } });
      e.target.reset();
      e.target.classList.add("sembunyi");
      tampilGalat($("#galat-ganti"), "");
      toast("Kata sandi diganti");
    } catch (err) { tampilGalat($("#galat-ganti"), err.message); }
  });
  const muat = async () => {
    const d = await api("/api/profil");
    if (!d.length) {
      el.innerHTML = `<div class="kosong">Database masih kosong. <a href="/daftar">Daftarkan TTD asli</a> atau tekan
        <b>Impor 10 profil contoh CEDAR</b> untuk mencoba dengan dataset pelatihan.</div>`;
      return;
    }
    el.innerHTML = `<div class="grid-profil">${d.map((p) => `<div class="profil">
        <h3>${esc(p.nama)} ${p.sumber === "cedar" ? '<span class="pil cedar">CEDAR</span>' : ""}</h3>
        <div class="meta">${p.keterangan ? esc(p.keterangan) + " · " : ""}didaftarkan ${esc(p.dibuat)} · ${p.jumlah_cek}× dicek
          ${p.pemilik_dataset ? `<br>Rujukan dari dataset <b>${esc(p.pemilik_dataset)}</b>: label TTD uji dari dataset terisi otomatis.` : ""}</div>
        <div class="thumbs">${p.rujukan.map((u) => `<img src="${u}" alt="">`).join("")}</div>
        <div class="meta">Kecurigaan antar-TTD asli: <b>${p.konsistensi != null ? angka(p.konsistensi, 1) : "-"} / 100</b> (makin rendah makin konsisten)</div>
        <div style="display:flex;gap:8px"><a class="tombol kecil" href="/cek?profil=${p.id}">Cek TTD</a>
        <button class="tombol merah kecil" data-hapus="${p.id}" data-nama="${esc(p.nama)}">Hapus</button></div></div>`).join("")}</div>`;
  };
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-hapus]");
    if (!b) return;
    if (!confirm(`Hapus profil "${b.dataset.nama}" beserta TTD aslinya? Tindakan ini tidak bisa dibatalkan.`)) return;
    await api(`/api/profil/${b.dataset.hapus}`, { method: "DELETE" });
    toast("Profil dihapus");
    muat();
  });
  $("#impor-cedar").addEventListener("click", async () => {
    const btn = $("#impor-cedar");
    btn.disabled = true; btn.textContent = "Mengimpor…";
    try {
      const r = await api("/api/profil/impor-cedar", { method: "POST" });
      toast(r.diimpor.length ? `${r.diimpor.length} profil CEDAR diimpor` : "Profil CEDAR sudah ada semua");
      muat();
    } catch (e) { toast(e.message); }
    btn.disabled = false; btn.textContent = "Impor 10 profil contoh CEDAR";
  });
  muat();
};

/* benar jika asli -> TERIMA atau palsu -> TOLAK; PERIKSA MANUAL = ragu */
function tandaBenar(label, keputusan) {
  if (!label) return "";
  if (keputusan === "PERIKSA MANUAL") return " ?";
  return (label === "asli") === (keputusan === "TERIMA") ? " ✓" : " ✗";
}

HALAMAN.riwayat = async () => {
  pasangFormMasuk();
  const el = $("#tabel");
  if (!el) return;                                   // masih terkunci
  $("#keluar").addEventListener("click", async () => { await api("/api/sandi/keluar", { method: "POST" }); location.reload(); });
  const kotakSimpan = $("#simpan-uji");
  api("/api/pengaturan").then((a) => { kotakSimpan.checked = a.simpan_uji; });
  kotakSimpan.addEventListener("change", async () => {
    await api("/api/pengaturan", { json: { simpan_uji: kotakSimpan.checked } });
    toast(kotakSimpan.checked ? "Gambar TTD uji akan disimpan" : "Gambar TTD uji tidak disimpan");
  });
  const muat = async () => {
    const d = await api("/api/riwayat");
    if (!d.length) { el.innerHTML = `<div class="kosong">Belum ada pengecekan. <a href="/cek">Cek tanda tangan →</a></div>`; return; }
    const gambarUji = (r) => {
      const src = r.berkas || r.url_dataset;
      const img = src ? `<img src="${src}" alt="" style="width:110px;border:1px solid var(--garis);border-radius:6px;background:#fff">` : "";
      const tautan = [r.berkas_asli && `<a href="${r.berkas_asli}" target="_blank">foto asli</a>`,
        r.url_dataset && `<a href="${r.url_dataset}" target="_blank">dataset</a>`].filter(Boolean).join(" · ");
      return `${img}<small class="sumber-uji">${esc(r.sumber_uji || "-")}${tautan ? "<br>" + tautan : ""}</small>`;
    };
    el.innerHTML = `<div class="tabel-gulir"><table><thead><tr><th>#</th><th>Waktu</th><th>Profil / jenis</th><th>TTD dicek</th><th class="num">Vote asli</th>
      <th class="num">Jarak</th><th class="num">Skor</th><th>Keputusan</th><th>Kebenaran (label)</th><th></th></tr></thead><tbody>
      ${d.map((r) => `<tr><td>${r.id}</td><td style="white-space:nowrap">${esc(r.waktu)}</td>
        <td>${esc(r.nama_profil || "-")}${r.jenis === "bandingkan" ? ' <span class="pil cedar">bandingkan</span>' : ""}</td>
        <td>${gambarUji(r)}</td>
        <td class="num">${angka(r.vote_asli, 2)}</td><td class="num">${angka(r.jarak, 2)}</td><td class="num"><b>${angka(r.skor, 1)}</b></td>
        <td>${pilKeputusan(r.keputusan)}</td>
        <td style="white-space:nowrap"><select data-label="${r.id}" aria-label="Label kebenaran">
          <option value="" ${!r.label ? "selected" : ""}>belum diisi</option>
          <option value="asli" ${r.label === "asli" ? "selected" : ""}>asli</option>
          <option value="palsu" ${r.label === "palsu" ? "selected" : ""}>palsu</option></select>${tandaBenar(r.label, r.keputusan)}
          ${r.label_otomatis ? '<br><small class="sumber-uji">otomatis dari dataset</small>' : ""}</td>
        <td><button class="tombol merah kecil" data-hapus="${r.id}">Hapus</button></td></tr>`).join("")}</tbody></table></div>`;
  };
  el.addEventListener("change", async (e) => {
    const s = e.target.closest("[data-label]");
    if (!s) return;
    await api(`/api/riwayat/${s.dataset.label}/label`, { json: { label: s.value || null } });
    toast("Label disimpan");
    muat();
  });
  el.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-hapus]");
    if (!b || !confirm("Hapus baris riwayat ini?")) return;
    await api(`/api/riwayat/${b.dataset.hapus}`, { method: "DELETE" });
    muat();
  });
  muat();
};

/* Grafik FAR & FRR terhadap ambang skor kecurigaan (0-100) */
function grafikFarFrr(el, h) {
  const k = h.kurva;
  const W = 680, H = 300, ml = 46, mr = 64, mt = 16, mb = 40;
  const x = (t) => ml + (t / 100) * (W - ml - mr);
  const y = (v) => mt + (1 - v / 100) * (H - mt - mb);
  const jalur = (arr) => arr.map((v, i) => `${i ? "L" : "M"}${x(k.ambang[i]).toFixed(1)},${y(v).toFixed(1)}`).join("");
  const grid = [0, 25, 50, 75, 100].map((v) => `<line x1="${ml}" x2="${W - mr}" y1="${y(v)}" y2="${y(v)}" stroke="#ECEAE4"/>
      <text x="${ml - 8}" y="${y(v) + 4}" text-anchor="end" font-size="11" fill="#5A6375">${v}%</text>`).join("");
  const sb = [0, 20, 40, 60, 80, 100].map((t) => `<text x="${x(t)}" y="${H - mb + 18}" text-anchor="middle" font-size="11" fill="#5A6375">${t}</text>`).join("");
  const zona = `<rect x="${x(h.batas_terima)}" y="${mt}" width="${x(h.batas_tolak) - x(h.batas_terima)}" height="${y(0) - mt}" fill="#FDF3DC"/>
      <text x="${(x(h.batas_terima) + x(h.batas_tolak)) / 2}" y="${mt + 14}" text-anchor="middle" font-size="11" fill="#B7791F">zona PERIKSA MANUAL</text>`;
  const n = k.ambang.length - 1;
  el.innerHTML = `<div class="legenda"><span><i style="background:#2F5BC4"></i>FAR (palsu diterima)</span><span><i style="background:#E0703A"></i>FRR (asli ditolak)</span></div>
    <div class="grafik"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Grafik FAR dan FRR terhadap ambang skor kecurigaan">
      ${zona}${grid}${sb}
      <line x1="${ml}" x2="${W - mr}" y1="${y(0)}" y2="${y(0)}" stroke="#C9C5BB"/>
      <text x="${(ml + W - mr) / 2}" y="${H - 4}" text-anchor="middle" font-size="12" fill="#5A6375">Ambang skor kecurigaan (terima jika skor &lt; ambang)</text>
      <path d="${jalur(k.far)}" fill="none" stroke="#2F5BC4" stroke-width="2" stroke-linejoin="round"/>
      <path d="${jalur(k.frr)}" fill="none" stroke="#E0703A" stroke-width="2" stroke-linejoin="round"/>
      <text x="${W - mr + 6}" y="${y(k.far[n]) + 4}" font-size="12" fill="#1C2333">FAR</text>
      <text x="${W - mr + 6}" y="${y(k.frr[n]) + 4}" font-size="12" fill="#1C2333">FRR</text>
      <circle cx="${x(h.ambang_eer)}" cy="${y(h.eer)}" r="5" fill="#16213A" stroke="#fff" stroke-width="2"/>
      <text x="${x(h.ambang_eer) + 9}" y="${y(h.eer) - 8}" font-size="12" font-weight="700" fill="#16213A" paint-order="stroke" stroke="#fff" stroke-width="4">EER ${persen(h.eer)} (ambang ${h.ambang_eer})</text>
      <line class="silang" x1="0" x2="0" y1="${mt}" y2="${y(0)}" stroke="#5A6375" stroke-width="1" visibility="hidden"/>
      <rect x="${ml}" y="${mt}" width="${W - ml - mr}" height="${H - mt - mb}" fill="transparent"/>
    </svg><div class="tooltip sembunyi"></div></div>`;
  const svg = $("svg", el), tip = $(".tooltip", el), garis = $(".silang", el);
  svg.addEventListener("mousemove", (e) => {
    const b = svg.getBoundingClientRect();
    const px = ((e.clientX - b.left) / b.width) * W;
    const i = Math.round(batas((px - ml) / (W - ml - mr), 0, 1) * n);
    garis.setAttribute("x1", x(k.ambang[i])); garis.setAttribute("x2", x(k.ambang[i])); garis.setAttribute("visibility", "visible");
    tip.classList.remove("sembunyi");
    tip.innerHTML = `ambang = <b>${k.ambang[i]}</b><br>FAR ${persen(k.far[i])}<br>FRR ${persen(k.frr[i])}`;
    tip.style.left = Math.min((x(k.ambang[i]) / W) * b.width + 12, b.width - 130) + "px";
    tip.style.top = "20px";
  });
  svg.addEventListener("mouseleave", () => { tip.classList.add("sembunyi"); garis.setAttribute("visibility", "hidden"); });
}

/* matriks label (asli/palsu) x keputusan (TERIMA/PERIKSA/TOLAK) */
function htmlMatriks3(m) {
  const sel = (lbl, k) => {
    const n = m[lbl][k];
    const kelas = k === "PERIKSA MANUAL" ? "ragu" : ((lbl === "asli") === (k === "TERIMA") ? "benar" : "salah");
    const ket = k === "PERIKSA MANUAL" ? "dicek manual" : kelas === "benar" ? "benar" : lbl === "asli" ? "ditolak (FRR)" : "lolos (FAR)";
    return `<div class="${kelas}"><b>${n}</b><br><small>${ket}</small></div>`;
  };
  return `<div class="matriks3">
      <div class="h"></div><div class="h">TERIMA</div><div class="h">PERIKSA MANUAL</div><div class="h">TOLAK</div>
      <div class="h" style="text-align:right">Sebenarnya asli</div>${sel("asli", "TERIMA")}${sel("asli", "PERIKSA MANUAL")}${sel("asli", "TOLAK")}
      <div class="h" style="text-align:right">Sebenarnya palsu</div>${sel("palsu", "TERIMA")}${sel("palsu", "PERIKSA MANUAL")}${sel("palsu", "TOLAK")}
    </div>`;
}

HALAMAN.evaluasi = async () => {
  const el = $("#isi");
  const h = await api("/api/evaluasi");
  if (!h.cukup) {
    el.innerHTML = `<div class="kartu"><h2>Data berlabel belum cukup</h2>
      <p>Saat ini ada <b>${h.jumlah_asli}</b> pengecekan berlabel <i>asli</i> dan <b>${h.jumlah_palsu}</b> berlabel <i>palsu</i>.
      Dibutuhkan minimal 1 dari masing-masing (disarankan puluhan) supaya FAR dan FRR bisa dihitung.</p>
      <p>Caranya: cek TTD di menu <a href="/cek">Cek Keaslian</a>, lalu tandai kebenarannya (asli / palsu) di bawah hasil atau di menu <a href="/riwayat">Riwayat</a>.
      Hasil pelatihan dari data uji CEDAR ada di menu <a href="/model">Model</a>.</p></div>`;
    return;
  }
  el.innerHTML = `<div class="statistik">
      <div class="stat"><div class="angka">${persen(h.far)}</div><div class="ket">FAR: TTD palsu yang DITERIMA</div></div>
      <div class="stat"><div class="angka">${persen(h.frr)}</div><div class="ket">FRR: TTD asli yang DITOLAK</div></div>
      <div class="stat"><div class="angka">${persen(h.periksa)}</div><div class="ket">Masuk PERIKSA MANUAL</div></div>
      <div class="stat"><div class="angka">${persen(h.akurasi_tegas)}</div><div class="ket">Akurasi keputusan tegas (${h.jumlah_tegas} TTD, tanpa PERIKSA)</div></div>
      <div class="stat"><div class="angka">${persen(h.akurasi_ketat)}</div><div class="ket">Akurasi bila PERIKSA dianggap TOLAK</div></div>
      <div class="stat"><div class="angka">${angka(h.rata_detik, 2)} s</div><div class="ket">Rata-rata waktu proses</div></div>
    </div>
    <div class="kartu"><h2>Keputusan sistem vs. kondisi sebenarnya</h2>${htmlMatriks3(h.matriks)}
      <p class="kecil" style="color:var(--teks-2);font-size:13px;margin-top:10px">Data: ${h.jumlah_asli} TTD asli dan ${h.jumlah_palsu} TTD palsu berlabel.</p></div>
    <div class="kartu"><h2>Kurva FAR & FRR terhadap ambang skor kecurigaan</h2><div id="grafik"></div>
      <p class="kecil" style="color:var(--teks-2);font-size:13px">Jika sistem hanya memakai satu ambang (tanpa zona PERIKSA MANUAL), inilah FAR dan FRR untuk setiap ambang.
      Sistem sebenarnya memakai dua ambang (${h.batas_terima} dan ${h.batas_tolak}). Arahkan kursor ke grafik untuk melihat nilai.</p></div>
    <p class="catatan">Catatan: TTD yang dipakai sebagai referensi profil jangan ikut diuji. Untuk profil CEDAR, uji dengan citra selain 5 citra referensi yang tertulis di keterangan profil.</p>`;
  grafikFarFrr($("#grafik"), h);
};

HALAMAN.model = async () => {
  const el = $("#isi");
  let d;
  try { d = await api("/api/model"); } catch (e) { el.innerHTML = `<div class="galat">${esc(e.message)}</div>`; return; }
  const i = d.info, ga = d.ga || {};
  const baris = d.uji.map((r) => `<tr><td>${esc(r.orang)}</td><td>${esc(r.file)}</td><td>${esc(r.label_asli)}</td><td>${esc(r.prediksi_knn)}</td>
      <td class="num">${angka(+r.vote_asli, 2)}</td><td class="num">${angka(+r.jarak, 2)}</td><td class="num"><b>${angka(+r.skor_kecurigaan, 1)}</b></td>
      <td>${pilKeputusan(r.keputusan)}${tandaBenar(r.label_asli, r.keputusan)}</td></tr>`).join("");
  const judulGrafik = { "grafik_ga.png": "Perkembangan algoritma genetika per generasi", "grafik_fuzzy.png": "Fungsi keanggotaan fuzzy", "confusion_matrix.png": "Confusion matrix KNN pada data uji" };
  el.innerHTML = `<div class="statistik">
      <div class="stat"><div class="angka">K = ${i.k}</div><div class="ket">Nilai K pilihan GA</div></div>
      <div class="stat"><div class="angka">${i.jumlah_fitur} / 25</div><div class="ket">Fitur pilihan GA</div></div>
      <div class="stat"><div class="angka">${ga.akurasi_tanpa_ga != null ? angka(ga.akurasi_tanpa_ga, 3) : "-"} → ${ga.akurasi_cv != null ? angka(ga.akurasi_cv, 3) : "-"}</div><div class="ket">Akurasi 5-fold CV: tanpa GA (25 fitur, K=5) → dengan GA</div></div>
      <div class="stat"><div class="angka">${d.akurasi_uji != null ? angka(d.akurasi_uji, 2) : "-"}</div><div class="ket">Akurasi KNN pada data uji (${d.uji.length} sampel)</div></div>
      <div class="stat"><div class="angka">${d.palsu_lolos_knn} → ${d.palsu_lolos_fuzzy}</div><div class="ket">TTD palsu yang lolos: KNN saja → setelah fuzzy</div></div>
    </div>
    <div class="kartu"><h2>Hasil seleksi fitur oleh algoritma genetika</h2>
      <b>Dipakai (${i.fitur_terpilih.length})</b><div class="chip-fitur">${i.fitur_terpilih.map((n) => `<span>${esc(n)}</span>`).join("")}</div>
      <b>Dibuang (${i.fitur_dibuang.length})</b><div class="chip-fitur redup">${i.fitur_dibuang.map((n) => `<span>${esc(n)}</span>`).join("")}</div>
      <p class="kecil" style="color:var(--teks-2);font-size:13px">KNN dilatih dengan ${i.jumlah_data_latih} vektor selisih dari ${i.orang_cedar.length} orang CEDAR. Skala jarak (persentil-95 data latih) = ${angka(i.skala_jarak, 4)}.</p></div>
    <div class="dua-kolom grafik-output">${d.grafik.map((g) => `<div class="kartu"${g === "grafik_fuzzy.png" ? ' style="grid-column:1/-1"' : ""}><h2>${esc(judulGrafik[g] || g)}</h2><img src="/keluaran/${g}" alt="${esc(judulGrafik[g] || g)}"></div>`).join("")}</div>
    <div class="kartu"><h2>Keputusan fuzzy pada data uji</h2>${htmlMatriks3(d.rekap_fuzzy)}</div>
    <div class="kartu"><h2>Data uji per sampel (output/hasil_uji.csv)</h2>
      <div class="tabel-gulir"><table><thead><tr><th>Orang</th><th>File</th><th>Label</th><th>Prediksi KNN</th><th class="num">Vote asli</th>
        <th class="num">Jarak</th><th class="num">Skor</th><th>Keputusan fuzzy</th></tr></thead><tbody>${baris}</tbody></table></div>
      <p class="catatan" style="margin-top:12px">Data uji hanya ${d.uji.length} sampel, jadi angka ini sensitif terhadap pembagian data. Untuk melatih ulang: jalankan <code>python latih.py</code>, lalu jalankan ulang <code>python app.py</code>.</p></div>`;
};

document.addEventListener("DOMContentLoaded", () => {
  $(".menu-btn")?.addEventListener("click", () => $(".nav").classList.toggle("buka"));
  const hal = document.body.dataset.halaman;
  if (HALAMAN[hal]) HALAMAN[hal](Number(document.body.dataset.n || 5));
});
