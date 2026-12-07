"""
app.py
CekTTD - website verifikasi keaslian tanda tangan offline
(KNN + logika fuzzy Mamdani + optimasi algoritma genetika).

Menu: Beranda, Daftarkan TTD, Cek Keaslian, Bandingkan, Database, Riwayat, Evaluasi,
Model, Cara Kerja. Mesin verifikasi ada di mesin_ki.py (memakai fitur.py, fuzzy_ttd.py,
dan output/model.pkl hasil `python latih.py`), penyimpanan di database.py.

Jalankan:
  python latih.py               (sekali saja, untuk membuat output/model.pkl)
  python database.py buat-sandi (sekali saja, kata sandi menu Database & Riwayat)
  python app.py                 (browser terbuka otomatis di http://localhost:5000)

Di hosting (PythonAnywhere) file ini dimuat lewat WSGI: `from app import app as application`.
Lihat PANDUAN_HOSTING.md.
"""

import csv
import json
import os
import shutil
import threading
import time
import traceback
import webbrowser

from functools import wraps

import cv2
from flask import (Flask, abort, g, jsonify, render_template, request, send_file, send_from_directory,
                   session)
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

import database
import fuzzy_ttd as FZ
import mesin_ki as M

DATA = database.FOLDER_DATA
JUMLAH_RUJUKAN = M.JUMLAH_REFERENSI
MAKS_RUJUKAN_BANDINGKAN = 10
KEPUTUSAN = ("TERIMA", "PERIKSA MANUAL", "TOLAK")
GRAFIK_OUTPUT = {"grafik_ga.png", "grafik_fuzzy.png", "confusion_matrix.png"}
PORT = int(os.environ.get("PORT", 5000))

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 60 * 1024 * 1024   # beberapa foto ponsel sekaligus
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"          # cookie login tidak ikut terkirim dari situs lain


# ------------------------------------------------------------------ database
def db():
    if "db" not in g:
        g.db = database.buka()
    return g.db


@app.teardown_appcontext
def tutup_db(_):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def gagal(pesan, kode=400):
    return jsonify({"galat": pesan}), kode


# ------------------------------------------------------------------ kata sandi Database & Riwayat
# Kata sandi pertama dibuat lewat terminal server:  python database.py buat-sandi
# (tidak dari halaman web, karena di hosting semua pengunjung bisa terlihat seperti "localhost").
PANJANG_MIN_SANDI = database.PANJANG_MIN_SANDI
MAKS_RIWAYAT_SESI = 50      # pengecekan milik pengunjung ini yang boleh ia beri label tanpa kata sandi


def sudah_masuk():
    return session.get("admin_database") is True


def catat_riwayat_sesi(rid):
    """Pengunjung tanpa kata sandi tetap boleh memberi label pada hasil cek miliknya sendiri."""
    milik = session.get("riwayat_saya", [])[-(MAKS_RIWAYAT_SESI - 1):]
    session["riwayat_saya"] = milik + [rid]


def perlu_sandi(fungsi):
    """Penanda untuk API Database & Riwayat: wajib sudah memasukkan kata sandi."""
    @wraps(fungsi)
    def bungkus(*args, **kwargs):
        if not sudah_masuk():
            return gagal("Masukkan kata sandi Database terlebih dahulu (menu Database).", 401)
        return fungsi(*args, **kwargs)
    return bungkus


# ------------------------------------------------------------------ unggahan
class Unggahan:
    """File gambar yang diunggah: dibaca sekali, dikenali asalnya (dataset/ atau bukan),
    lalu diubah menjadi citra grayscale siap diproses."""

    def __init__(self, berkas):
        self.nama = berkas.filename or "tanpa_nama.png"
        self.data = berkas.read()
        self.rel = M.kenali_dataset(self.data)        # mis. "orang_07/palsu/01.png" atau None
        self.citra = M.baca_gambar(self.data)

    @property
    def sumber(self):
        return self.rel or self.nama

    @property
    def ekstensi(self):
        return ".png" if self.data[:8] == b"\x89PNG\r\n\x1a\n" else ".jpg"


def ambil_unggahan(field):
    berkas = request.files.get(field)
    if berkas is None or berkas.filename == "":
        raise M.GambarTidakValid("Gambar belum dipilih.")
    return Unggahan(berkas)


def simpan_png(rel, citra):
    path = DATA / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, buf = cv2.imencode(".png", citra)
    path.write_bytes(buf.tobytes())


def simpan_bytes(rel, data):
    path = DATA / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def url_dataset(rel):
    return "/dataset/" + rel if rel and rel.count("/") == 2 else None


# ------------------------------------------------------------------ profil
def profil_ke_dict(p):
    rujukan = db().execute("SELECT berkas, sumber FROM rujukan WHERE profil_id=? ORDER BY urutan",
                           (p["id"],)).fetchall()
    jumlah_cek = db().execute("SELECT COUNT(*) FROM riwayat WHERE profil_id=?", (p["id"],)).fetchone()[0]
    return {"id": p["id"], "nama": p["nama"], "keterangan": p["keterangan"] or "", "sumber": p["sumber"],
            "pemilik_dataset": p["pemilik_dataset"], "konsistensi": p["konsistensi"],
            "dibuat": p["dibuat"], "jumlah_cek": jumlah_cek,
            "rujukan": ["/berkas/" + r["berkas"] for r in rujukan],
            "sumber_rujukan": [r["sumber"] for r in rujukan]}


def simpan_profil(nama, keterangan, sumber, daftar, pemilik=None):
    """daftar = [(citra_gray, bytes_asli atau None, sumber), ...] -> simpan profil + rujukan."""
    fitur = [M.fitur_normal(c) for c, _, _ in daftar]
    vektor = M.buat_profil(fitur)
    conn = db()
    cur = conn.execute(
        "INSERT INTO profil(nama, keterangan, sumber, pemilik_dataset, vektor, konsistensi, dibuat) "
        "VALUES (?,?,?,?,?,?,?)",
        (nama, keterangan, sumber, pemilik, json.dumps(vektor.tolist()), M.konsistensi(fitur),
         database.sekarang()))
    pid = cur.lastrowid
    for i, ((citra, data, asal), f) in enumerate(zip(daftar, fitur), start=1):
        rel = f"rujukan/{pid}/ref_{i}.png"
        simpan_png(rel, M.citra_scan(citra))
        rel_asli = None
        if data is not None:
            rel_asli = f"rujukan/{pid}/foto_{i}" + (".png" if data[:4] == b"\x89PNG" else ".jpg")
            simpan_bytes(rel_asli, data)
        conn.execute("INSERT INTO rujukan(profil_id, urutan, berkas, berkas_asli, sumber, fitur) "
                     "VALUES (?,?,?,?,?,?)", (pid, i, rel, rel_asli, asal, json.dumps(f.tolist())))
    conn.commit()
    return pid


def simpan_riwayat(hasil, unggahan, scan, profil_id=None, nama_profil=None, jenis="cek", label=None):
    """Menyimpan satu pengecekan. Gambar uji ikut disimpan jika pengaturan mengizinkan."""
    conn = db()
    cur = conn.execute(
        "INSERT INTO riwayat(profil_id, nama_profil, jenis, waktu, vote_asli, jarak, skor, keputusan, "
        "detik, sumber_uji, label, label_otomatis) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (profil_id, nama_profil, jenis, database.sekarang(), hasil["vote_asli"], hasil["jarak"],
         hasil["skor"], hasil["keputusan"], hasil["detik"], unggahan.sumber, label, int(label is not None)))
    rid = cur.lastrowid
    if database.baca_pengaturan(conn)["simpan_uji"]:
        rel = f"uji/uji_{rid}.png"
        simpan_png(rel, scan)
        rel_asli = None
        if not unggahan.rel:                       # gambar dataset tidak perlu disalin
            rel_asli = f"uji/foto_{rid}{unggahan.ekstensi}"
            simpan_bytes(rel_asli, unggahan.data)
        conn.execute("UPDATE riwayat SET berkas=?, berkas_asli=? WHERE id=?", (rel, rel_asli, rid))
    conn.commit()
    return rid


def baca_hasil_ga():
    path = M.FOLDER_OUTPUT / "hasil_ga.json"
    if not path.exists():
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def baca_hasil_uji():
    path = M.FOLDER_OUTPUT / "hasil_uji.csv"
    if not path.exists():
        return []
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


# ------------------------------------------------------------------ halaman
HALAMAN = {
    "/": ("index.html", "Beranda"),
    "/daftar": ("daftar.html", "Daftarkan TTD Asli"),
    "/cek": ("cek.html", "Cek Keaslian"),
    "/bandingkan": ("bandingkan.html", "Bandingkan TTD"),
    "/database": ("database.html", "Database Profil"),
    "/riwayat": ("riwayat.html", "Riwayat"),
    "/evaluasi": ("evaluasi.html", "Evaluasi"),
    "/model": ("model.html", "Model KNN + GA"),
    "/cara-kerja": ("cara_kerja.html", "Cara Kerja"),
}


def _konteks_halaman():
    try:
        info = M.info_model()
    except M.ModelBelumAda:
        info = None
    return {"jumlah_rujukan": JUMLAH_RUJUKAN, "maks_bandingkan": MAKS_RUJUKAN_BANDINGKAN, "model": info,
            "ada_dataset": bool(M.isi_dataset()),
            "himpunan_vote": FZ.HIMPUNAN_VOTE, "himpunan_jarak": FZ.HIMPUNAN_JARAK,
            "himpunan_curiga": FZ.HIMPUNAN_CURIGA, "aturan": FZ.ATURAN,
            "batas_terima": FZ.BATAS_TERIMA, "batas_tolak": FZ.BATAS_TOLAK}


def _buat_halaman(template, judul):
    def tampil():
        konteks = _konteks_halaman()
        if template in ("database.html", "riwayat.html"):
            konteks.update(masuk=sudah_masuk(), ada_sandi=database.ambil_hash_sandi(db()) is not None,
                           panjang_min_sandi=PANJANG_MIN_SANDI)
        return render_template(template, judul=judul, **konteks)
    tampil.__name__ = "hal_" + template.split(".")[0]
    return tampil


for _url, (_tpl, _judul) in HALAMAN.items():
    app.add_url_rule(_url, view_func=_buat_halaman(_tpl, _judul))


def berkas_publik(rel):
    """Hanya hasil scan TTD rujukan profil (dipakai menu Cek) yang boleh dibuka tanpa kata sandi.
    Gambar riwayat (uji/) dan foto asli rujukan hanya untuk yang sudah memasukkan kata sandi."""
    bagian = rel.split("/")
    return len(bagian) == 3 and bagian[0] == "rujukan" and bagian[2].startswith("ref_")


@app.route("/berkas/<path:rel>")
def berkas(rel):
    if not (berkas_publik(rel) or sudah_masuk()):
        abort(403)
    return send_from_directory(DATA, rel)


@app.route("/keluaran/<nama>")
def keluaran(nama):
    """Grafik hasil latih.py (output/) untuk halaman Model."""
    if nama not in GRAFIK_OUTPUT:
        abort(404)
    return send_from_directory(M.FOLDER_OUTPUT, nama)


@app.route("/dataset/<path:rel>")
def gambar_dataset(rel):
    try:
        return send_file(M.path_dataset(rel))
    except M.GambarTidakValid:
        abort(404)


# ------------------------------------------------------------------ penanganan galat
@app.errorhandler(M.GambarTidakValid)
def _gambar_tidak_valid(e):
    return gagal(str(e))


@app.errorhandler(M.ModelBelumAda)
def _model_belum_ada(e):
    return gagal(str(e), 503)


@app.errorhandler(413)
def _terlalu_besar(_):
    return gagal("Ukuran file terlalu besar (maks. total 60 MB).", 413)


@app.errorhandler(Exception)
def _galat_lain(e):
    if isinstance(e, HTTPException):
        return e
    traceback.print_exc()
    return gagal(f"Terjadi kesalahan di server: {e}", 500)


# ------------------------------------------------------------------ API umum
@app.get("/api/ringkasan")
def api_ringkasan():
    q = lambda s: db().execute(s).fetchone()[0]
    info = M.info_model()
    return jsonify({"profil": q("SELECT COUNT(*) FROM profil"), "cek": q("SELECT COUNT(*) FROM riwayat"),
                    "berlabel": q("SELECT COUNT(*) FROM riwayat WHERE label IS NOT NULL"),
                    "orang_dataset": len(M.isi_dataset()),
                    "k": info["k"], "jumlah_fitur": info["jumlah_fitur"]})


@app.get("/api/dataset")
def api_dataset():
    """Isi folder dataset/ + 5 citra referensi CEDAR per orang (yang dipakai saat pelatihan)."""
    referensi = {orang: [M.rel_dari_path(p) for p in paths] for orang, paths in M.referensi_cedar().items()}
    return jsonify({"orang": M.isi_dataset(), "referensi": referensi})


@app.post("/api/praproses")
def api_praproses():
    """Pratinjau 'hasil scan': citra biner 300x150 yang dipakai ekstraksi fitur."""
    u = ambil_unggahan("gambar")
    return jsonify({"gambar": M.ke_png_base64(M.citra_scan(u.citra)), "dikenali": u.rel})


# ------------------------------------------------------------------ API profil
@app.get("/api/profil")
def api_daftar_profil():
    baris = db().execute("SELECT * FROM profil ORDER BY id DESC").fetchall()
    return jsonify([profil_ke_dict(p) for p in baris])


@app.get("/api/profil/<int:pid>")
def api_detail_profil(pid):
    p = db().execute("SELECT * FROM profil WHERE id=?", (pid,)).fetchone()
    if p is None:
        abort(404)
    return jsonify(profil_ke_dict(p))


@app.post("/api/profil")
def api_buat_profil():
    nama = (request.form.get("nama") or "").strip()
    if not nama:
        return gagal("Nama pemilik tanda tangan wajib diisi.")
    if request.form.get("izin") != "1":
        return gagal("Centang persetujuan pemilik tanda tangan terlebih dahulu.")
    daftar = []
    for i in range(JUMLAH_RUJUKAN):
        try:
            u = ambil_unggahan(f"rujukan{i}")
            M.fitur_normal(u.citra)          # validasi lebih awal supaya pesan galat menyebut nomornya
            daftar.append(u)
        except M.GambarTidakValid as e:
            return gagal(f"Tanda tangan ke-{i + 1}: {e}")
    pemilik = M.pemilik_dari_referensi([u.rel for u in daftar])
    pid = simpan_profil(nama, (request.form.get("keterangan") or "").strip(), "daftar",
                        [(u.citra, u.data, u.sumber) for u in daftar], pemilik)
    return jsonify(profil_ke_dict(db().execute("SELECT * FROM profil WHERE id=?", (pid,)).fetchone())), 201


@app.post("/api/sandi/masuk")
def api_masuk():
    hash_sandi = database.ambil_hash_sandi(db())
    if hash_sandi is None:
        return gagal("Kata sandi belum dibuat.")
    sandi = (request.get_json(silent=True) or {}).get("sandi") or ""
    if not check_password_hash(hash_sandi, sandi):
        time.sleep(1)                      # memperlambat tebak-tebakan kata sandi
        return gagal("Kata sandi salah.", 401)
    session["admin_database"] = True
    return jsonify({"ok": True})


@app.post("/api/sandi/keluar")
def api_keluar():
    session.pop("admin_database", None)
    return jsonify({"ok": True})


@app.post("/api/sandi/ganti")
@perlu_sandi
def api_ganti_sandi():
    masuk = request.get_json(silent=True) or {}
    if not check_password_hash(database.ambil_hash_sandi(db()), masuk.get("lama") or ""):
        time.sleep(1)
        return gagal("Kata sandi lama salah.", 401)
    baru = masuk.get("baru") or ""
    if len(baru) < PANJANG_MIN_SANDI:
        return gagal(f"Kata sandi baru minimal {PANJANG_MIN_SANDI} karakter.")
    database.simpan_hash_sandi(db(), generate_password_hash(baru))
    return jsonify({"ok": True})


@app.post("/api/profil/impor-cedar")
@perlu_sandi
def api_impor_cedar():
    """Impor profil contoh CEDAR: 5 citra referensi yang sama dengan saat pelatihan.
    Jika folder dataset/ tidak ada (mis. di hosting), profil diambil langsung dari model.pkl
    (vektor profil sama persis, hanya tanpa gambar rujukan)."""
    ref = M.referensi_cedar()
    ada = {r["nama"] for r in db().execute("SELECT nama FROM profil WHERE sumber='cedar'").fetchall()}
    baru = []
    if ref:
        for orang, paths in ref.items():
            nama = f"CEDAR {orang}"
            if nama in ada:
                continue
            nomor = ", ".join(sorted(p.stem for p in paths))
            ket = f"dataset/{orang} - referensi: asli {nomor} (uji dengan citra lain)"
            simpan_profil(nama, ket, "cedar", [(M.baca_file(p), None, M.rel_dari_path(p)) for p in paths], orang)
            baru.append(nama)
    else:
        conn = db()
        for orang, vektor in sorted(M.muat_model()["referensi"].items()):
            nama = f"CEDAR {orang}"
            if nama in ada:
                continue
            conn.execute(
                "INSERT INTO profil(nama, keterangan, sumber, pemilik_dataset, vektor, konsistensi, dibuat) "
                "VALUES (?,?,?,?,?,?,?)",
                (nama, f"dataset/{orang} - profil dari model.pkl (gambar rujukan tidak tersedia)", "cedar",
                 orang, json.dumps([float(v) for v in vektor]), None, database.sekarang()))
            baru.append(nama)
        conn.commit()
    return jsonify({"diimpor": baru, "sudah_ada": len(ada)})


@app.delete("/api/profil/<int:pid>")
@perlu_sandi
def api_hapus_profil(pid):
    conn = db()
    conn.execute("DELETE FROM profil WHERE id=?", (pid,))
    conn.commit()
    shutil.rmtree(DATA / "rujukan" / str(pid), ignore_errors=True)
    return jsonify({"ok": True})


# ------------------------------------------------------------------ API cek & bandingkan
def peringatan_uji(hasil, u, sumber_rujukan):
    """Peringatan jika pengujian tidak adil (gambar uji = rujukan, atau ikut jadi data latih)."""
    pesan = []
    if u.rel and u.rel in sumber_rujukan:
        pesan.append(f"TTD yang dicek ({u.rel}) adalah salah satu TTD rujukan profil ini, "
                     "jadi hasilnya terlalu bagus. Uji dengan gambar lain.")
    if any(t["sama_dengan_uji"] for t in hasil["knn"]["tetangga"]):
        pesan.append("Gambar yang dicek ternyata ikut menjadi data latih KNN, sehingga KNN menemukan "
                     "dirinya sendiri. Untuk pengujian yang adil, pakai gambar yang tidak dipakai saat pelatihan.")
    return pesan


@app.post("/api/cek")
def api_cek():
    t0 = time.perf_counter()
    pid = request.form.get("profil_id", type=int)
    p = db().execute("SELECT * FROM profil WHERE id=?", (pid,)).fetchone()
    if p is None:
        return gagal("Pilih profil pemilik tanda tangan terlebih dahulu.")
    u = ambil_unggahan("gambar")
    fitur = M.fitur_normal(u.citra)
    hasil = M.verifikasi(fitur, json.loads(p["vektor"]), u.rel)
    scan = M.citra_scan(u.citra)

    # Perbandingan dengan tiap TTD rujukan (gambar uji sendiri tidak ikut dibandingkan)
    rujukan = db().execute("SELECT urutan, berkas, sumber, fitur FROM rujukan WHERE profil_id=? ORDER BY urutan",
                           (pid,)).fetchall()
    sumber_rujukan = [r["sumber"] for r in rujukan]
    contoh = [(r["sumber"] or f"rujukan {r['urutan']}", json.loads(r["fitur"]), M.baca_file(DATA / r["berkas"]))
              for r in rujukan if not (u.rel and r["sumber"] == u.rel)]
    hasil["perbandingan"] = M.perbandingan(contoh, fitur, scan)
    hasil["peringatan"] = peringatan_uji(hasil, u, sumber_rujukan)
    hasil["label_sebenarnya"] = M.label_dari_dataset(p["pemilik_dataset"], u.rel)
    hasil["sumber_uji"] = u.sumber
    hasil["detik"] = time.perf_counter() - t0

    hasil["riwayat_id"] = simpan_riwayat(hasil, u, scan, pid, p["nama"], "cek", hasil["label_sebenarnya"])
    catat_riwayat_sesi(hasil["riwayat_id"])
    hasil.update({"uji": M.ke_png_base64(scan), "profil": profil_ke_dict(p)})
    return jsonify(hasil)


@app.post("/api/bandingkan")
def api_bandingkan():
    """Tanpa profil di database: profil dibuat dari 1-10 TTD rujukan yang diunggah saat itu juga."""
    t0 = time.perf_counter()
    berkas_a = [b for b in request.files.getlist("gambar_a") if b.filename]
    if not berkas_a:
        return gagal("Masukkan minimal 1 TTD rujukan (asli).")
    if len(berkas_a) > MAKS_RUJUKAN_BANDINGKAN:
        return gagal(f"Maksimal {MAKS_RUJUKAN_BANDINGKAN} TTD rujukan.")
    rujukan = []
    for i, b in enumerate(berkas_a, start=1):
        try:
            u = Unggahan(b)
            rujukan.append((u, M.fitur_normal(u.citra), M.citra_scan(u.citra)))
        except M.GambarTidakValid as e:
            return gagal(f"TTD rujukan ke-{i}: {e}")
    ub = ambil_unggahan("gambar_b")
    fitur_b = M.fitur_normal(ub.citra)
    scan_b = M.citra_scan(ub.citra)
    hasil = M.verifikasi(fitur_b, M.buat_profil([f for _, f, _ in rujukan]), ub.rel)

    contoh = [(u.sumber, f, s) for u, f, s in rujukan if not (ub.rel and u.rel == ub.rel)]
    pemilik = M.pemilik_dari_referensi([u.rel for u, _, _ in rujukan])
    hasil["perbandingan"] = M.perbandingan(contoh, fitur_b, scan_b)
    hasil["peringatan"] = peringatan_uji(hasil, ub, [u.rel for u, _, _ in rujukan])
    hasil["label_sebenarnya"] = M.label_dari_dataset(pemilik, ub.rel)
    hasil["pemilik_dataset"] = pemilik
    hasil["sumber_uji"] = ub.sumber
    hasil["jumlah_rujukan"] = len(rujukan)
    hasil["detik"] = time.perf_counter() - t0

    nama = f"Bandingkan ({len(rujukan)} TTD rujukan" + (f", {pemilik})" if pemilik else ")")
    hasil["riwayat_id"] = simpan_riwayat(hasil, ub, scan_b, None, nama, "bandingkan", hasil["label_sebenarnya"])
    catat_riwayat_sesi(hasil["riwayat_id"])
    hasil.update({"a": [M.ke_png_base64(s) for _, _, s in rujukan], "uji": M.ke_png_base64(scan_b)})
    return jsonify(hasil)


# ------------------------------------------------------------------ API riwayat & evaluasi
@app.get("/api/riwayat")
@perlu_sandi
def api_riwayat():
    baris = db().execute("SELECT * FROM riwayat ORDER BY id DESC LIMIT 500").fetchall()
    return jsonify([{**dict(r),
                     "berkas": ("/berkas/" + r["berkas"]) if r["berkas"] else None,
                     "berkas_asli": ("/berkas/" + r["berkas_asli"]) if r["berkas_asli"] else None,
                     "url_dataset": url_dataset(r["sumber_uji"])} for r in baris])


@app.post("/api/riwayat/<int:rid>/label")
def api_label(rid):
    if not (sudah_masuk() or rid in session.get("riwayat_saya", [])):
        return gagal("Masukkan kata sandi (menu Riwayat) untuk mengubah label pengecekan ini.", 401)
    label = (request.get_json(silent=True) or {}).get("label")
    if label not in ("asli", "palsu", None):
        return gagal("Label harus 'asli', 'palsu', atau kosong.")
    db().execute("UPDATE riwayat SET label=?, label_otomatis=0 WHERE id=?", (label, rid))
    db().commit()
    return jsonify({"ok": True})


@app.delete("/api/riwayat/<int:rid>")
@perlu_sandi
def api_hapus_riwayat(rid):
    r = db().execute("SELECT berkas, berkas_asli FROM riwayat WHERE id=?", (rid,)).fetchone()
    for kolom in ("berkas", "berkas_asli"):
        if r and r[kolom]:
            try:
                os.remove(DATA / r[kolom])
            except OSError:
                pass
    db().execute("DELETE FROM riwayat WHERE id=?", (rid,))
    db().commit()
    return jsonify({"ok": True})


def hitung_evaluasi(baris):
    """Evaluasi 3 keputusan dari riwayat berlabel.
    FAR = palsu yang DITERIMA, FRR = asli yang DITOLAK, PERIKSA MANUAL dihitung terpisah."""
    asli = [r for r in baris if r["label"] == "asli"]
    palsu = [r for r in baris if r["label"] == "palsu"]
    matriks = {lbl: {k: sum(r["keputusan"] == k for r in grup) for k in KEPUTUSAN}
               for lbl, grup in (("asli", asli), ("palsu", palsu))}
    n = len(asli) + len(palsu)
    pct = lambda a, b: 100.0 * a / b if b else 0.0
    benar_tegas = matriks["asli"]["TERIMA"] + matriks["palsu"]["TOLAK"]
    tegas = n - matriks["asli"]["PERIKSA MANUAL"] - matriks["palsu"]["PERIKSA MANUAL"]

    # kurva FAR/FRR bila skor kecurigaan dipotong dengan satu ambang t (terima jika skor < t)
    ambang = list(range(0, 101))
    s_asli = [r["skor"] for r in asli]
    s_palsu = [r["skor"] for r in palsu]
    far = [pct(sum(s < t for s in s_palsu), len(s_palsu)) for t in ambang]
    frr = [pct(sum(s >= t for s in s_asli), len(s_asli)) for t in ambang]
    i_eer = min(range(len(ambang)), key=lambda i: (abs(far[i] - frr[i]), i))
    return {
        "cukup": True, "jumlah_asli": len(asli), "jumlah_palsu": len(palsu), "matriks": matriks,
        "far": pct(matriks["palsu"]["TERIMA"], len(palsu)),
        "frr": pct(matriks["asli"]["TOLAK"], len(asli)),
        "periksa": pct(matriks["asli"]["PERIKSA MANUAL"] + matriks["palsu"]["PERIKSA MANUAL"], n),
        "akurasi_tegas": pct(benar_tegas, tegas), "jumlah_tegas": tegas,
        # PERIKSA MANUAL dianggap ditolak (sikap paling hati-hati)
        "akurasi_ketat": pct(matriks["asli"]["TERIMA"] + matriks["palsu"]["TOLAK"]
                             + matriks["palsu"]["PERIKSA MANUAL"], n),
        "kurva": {"ambang": ambang, "far": far, "frr": frr},
        "eer": (far[i_eer] + frr[i_eer]) / 2, "ambang_eer": ambang[i_eer],
        "rata_detik": sum(r["detik"] or 0 for r in baris) / n,
        "batas_terima": FZ.BATAS_TERIMA, "batas_tolak": FZ.BATAS_TOLAK,
    }


@app.get("/api/evaluasi")
def api_evaluasi():
    baris = db().execute("SELECT skor, keputusan, label, detik FROM riwayat WHERE label IS NOT NULL").fetchall()
    n_asli = sum(r["label"] == "asli" for r in baris)
    n_palsu = sum(r["label"] == "palsu" for r in baris)
    if not n_asli or not n_palsu:
        return jsonify({"cukup": False, "jumlah_asli": n_asli, "jumlah_palsu": n_palsu})
    return jsonify(hitung_evaluasi(baris))


@app.get("/api/model")
def api_model():
    ga = baca_hasil_ga()
    uji = baca_hasil_uji()
    rekap = {lbl: {k: sum(r["label_asli"] == lbl and r["keputusan"] == k for r in uji) for k in KEPUTUSAN}
             for lbl in ("asli", "palsu")}
    knn_benar = sum(r["label_asli"] == r["prediksi_knn"] for r in uji)
    return jsonify({"info": M.info_model(), "ga": ga, "uji": uji, "rekap_fuzzy": rekap,
                    "akurasi_uji": (knn_benar / len(uji)) if uji else None,
                    "palsu_lolos_knn": sum(r["label_asli"] == "palsu" and r["prediksi_knn"] == "asli" for r in uji),
                    "palsu_lolos_fuzzy": rekap["palsu"]["TERIMA"],
                    "grafik": sorted(n for n in GRAFIK_OUTPUT if (M.FOLDER_OUTPUT / n).exists())})


@app.route("/api/pengaturan", methods=["GET", "POST"])
@perlu_sandi
def api_pengaturan():
    if request.method == "POST":
        masuk = request.get_json(silent=True) or {}
        database.ubah_pengaturan(db(), masuk.get("simpan_uji", True))
    return jsonify(database.baca_pengaturan(db()))


database.inisialisasi()
app.secret_key = database.kunci_rahasia()     # untuk cookie sesi login Database

if __name__ == "__main__":
    alamat = f"http://localhost:{PORT}"
    print("=" * 60)
    print(f"  CekTTD berjalan. Buka di browser: {alamat}")
    print(f"  Dari HP (Wi-Fi sama): http://<IP-laptop>:{PORT}")
    print(f"  Database: {database.PATH_DB}")
    if database.ambil_hash_sandi_saja() is None:
        print("  Kata sandi Database/Riwayat belum ada. Buat dengan: python database.py buat-sandi")
    try:
        info = M.info_model()
        print(f"  Model dimuat: K = {info['k']}, {info['jumlah_fitur']} fitur pilihan GA")
    except M.ModelBelumAda as e:
        print("  PERINGATAN:", e)
    print("  Tekan Ctrl+C untuk berhenti.")
    print("=" * 60)
    if os.environ.get("BUKA_BROWSER", "1") == "1":
        threading.Timer(1.5, lambda: webbrowser.open(alamat)).start()
    # host="0.0.0.0" supaya bisa dibuka dari ponsel di Wi-Fi yang sama (http://IP-laptop:5000)
    app.run(host="0.0.0.0", port=PORT, debug=False)
