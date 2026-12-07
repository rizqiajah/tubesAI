"""
app.py
Aplikasi web verifikasi tanda tangan (gaya "iLovePDF").

Alur pengguna:
  1. Unggah / scan beberapa contoh tanda tangan ASLI miliknya (referensi),
     ATAU pilih salah satu orang dari folder dataset/.
  2. Unggah / scan tanda tangan yang ingin diperiksa,
     ATAU pilih gambar langsung dari folder dataset/.
  3. Sistem membentuk profil referensi, lalu memakai model yang sudah dilatih
     (KNN + GA + fuzzy) untuk memutuskan TERIMA / PERIKSA MANUAL / TOLAK.
  4. Foto yang diunggah dan hasilnya disimpan ke database SQLite
     (data/tanda_tangan.db), dan bisa dilihat lagi di bagian Riwayat.

Jalankan:
  python latih.py        (sekali saja, untuk membuat output/model.pkl)
  python app.py
Lalu buka http://localhost:5000  (browser terbuka otomatis)
"""

import base64
import hashlib
import mimetypes
import pickle
import threading
import traceback
import webbrowser
from pathlib import Path

import cv2
import numpy as np
import pandas as pd
from flask import Flask, Response, abort, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

import database
from fitur import NAMA_FITUR, baca_citra, ekstraksi_fitur_citra, preprocessing
from fuzzy_ttd import hitung_kecurigaan, keputusan

BASE = Path(__file__).resolve().parent
PATH_MODEL = BASE / "output" / "model.pkl"
PATH_SELISIH = BASE / "output" / "selisih.csv"     # data latih KNN beserta asal-usulnya
PATH_HALAMAN = BASE / "templates" / "index.html"
FOLDER_DATASET = (BASE / "dataset").resolve()
EKSTENSI = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

PORT = 5000
MIN_REFERENSI = 3
MAKS_REFERENSI = 10
SISI_MAKS = 1200          # foto kamera diperkecil supaya sisi terpanjang <= ini (piksel)
BATAS_TINTA = 170         # jika tidak ada piksel lebih gelap dari ini, dianggap tidak ada tinta
LABEL_ASLI = 0            # sama dengan latih.py

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # batas total unggahan 40 MB

_model = None


def muat_model():
    global _model
    if _model is None:
        if not PATH_MODEL.exists():
            raise FileNotFoundError("Model belum ada. Jalankan dulu: python latih.py")
        with open(PATH_MODEL, "rb") as f:
            _model = pickle.load(f)
    return _model


# ---------------------------------------------------------------------------
# Pengolahan hasil scan / foto
# ---------------------------------------------------------------------------
def bersihkan_scan(gray):
    """
    Membuat foto kamera mirip hasil scanner:
      - diperkecil jika terlalu besar,
      - bayangan dan pencahayaan tidak rata dihilangkan
        (citra dibagi dengan perkiraan latar kertas),
      - kontras dinormalisasi sehingga kertas putih dan tinta gelap.
    Untuk citra yang sudah bersih (hasil scanner) perubahannya sangat kecil.
    """
    h, w = gray.shape
    skala = SISI_MAKS / max(h, w)
    if skala < 1:
        gray = cv2.resize(gray, (int(w * skala), int(h * skala)), interpolation=cv2.INTER_AREA)

    # Dilasi besar menghapus goresan tinta yang tipis -> tersisa latar kertas saja
    ukuran = max(15, (min(gray.shape) // 20) | 1)
    latar = cv2.dilate(gray, np.ones((ukuran, ukuran), np.uint8))
    latar = cv2.medianBlur(latar, 21)
    bersih = cv2.divide(gray, latar, scale=255)

    # Kertas kosong: tidak ada piksel yang benar-benar gelap. Tanpa cek ini,
    # normalisasi di bawah akan memperbesar noise kertas menjadi "tinta".
    if cv2.medianBlur(bersih, 3).min() > BATAS_TINTA:
        raise ValueError("kosong")
    return cv2.normalize(bersih, None, 0, 255, cv2.NORM_MINMAX)


def ke_base64_png(citra):
    ok, buf = cv2.imencode(".png", citra)
    return "data:image/png;base64," + base64.b64encode(buf).decode() if ok else None


def olah_citra(gray):
    """Citra grayscale -> (vektor 25 fitur, citra biner hasil preprocessing 300x150)."""
    return ekstraksi_fitur_citra(gray), preprocessing(gray)[1]


def gambar_biner(biner):
    """Citra biner (tinta = 255) -> PNG base64 dengan tinta hitam di atas putih."""
    return ke_base64_png(255 - biner)


def gambar_tumpang_tindih(biner_asli, biner_uji):
    """
    Menumpuk dua tanda tangan (sudah di-crop & diseragamkan ukurannya):
    hijau = hanya ada di tanda tangan asli, merah = hanya ada di tanda tangan
    yang diperiksa, hitam = goresan yang sama-sama ada.
    """
    a, u = biner_asli > 0, biner_uji > 0
    img = np.full((*a.shape, 3), 255, np.uint8)
    img[a & ~u] = (85, 157, 31)      # BGR hijau
    img[u & ~a] = (45, 50, 229)      # BGR merah
    img[a & u] = (59, 51, 51)        # BGR hampir hitam
    return ke_base64_png(img)


class Unggahan:
    """File yang diunggah, dibaca SEKALI ke memori agar bisa diproses dan disimpan ke database."""

    def __init__(self, file_storage):
        self.nama = file_storage.filename or "tanpa_nama.png"
        self.isi = file_storage.read()
        mime = file_storage.mimetype or ""
        self.tipe = (mime if mime.startswith("image/")
                     else mimetypes.guess_type(self.nama)[0] or "application/octet-stream")
        # Jika isi file sama persis dengan salah satu gambar di dataset/, kenali asalnya
        # (mis. "orang_02/asli/01.png") supaya label sebenarnya bisa ditampilkan.
        self.dataset_rel = indeks_hash_dataset().get(hashlib.sha256(self.isi).hexdigest())

    def proses(self):
        """-> (vektor fitur, citra biner). Melempar ValueError dengan pesan yang jelas jika gagal."""
        gray = cv2.imdecode(np.frombuffer(self.isi, np.uint8), cv2.IMREAD_GRAYSCALE)
        if gray is None:
            raise ValueError(f"'{self.nama}' bukan file gambar yang valid")
        try:
            # File dari dataset sudah hasil scanner: diproses persis seperti latih.py.
            # Foto lain (kamera/HP) dibersihkan dulu dari bayangan.
            if not self.dataset_rel:
                gray = bersihkan_scan(gray)
            return olah_citra(gray)
        except ValueError:
            raise ValueError(f"Tidak ada goresan tanda tangan yang terdeteksi di '{self.nama}'")


# ---------------------------------------------------------------------------
# Dataset
# ---------------------------------------------------------------------------
def isi_dataset():
    """Daftar orang di folder dataset/ beserta path relatif gambar asli dan palsunya."""
    hasil = []
    if not FOLDER_DATASET.exists():
        return hasil
    for folder_orang in sorted(p for p in FOLDER_DATASET.iterdir() if p.is_dir()):
        item = {"nama": folder_orang.name}
        for jenis in ("asli", "palsu"):
            folder = folder_orang / jenis
            item[jenis] = [f"{folder_orang.name}/{jenis}/{p.name}"
                           for p in sorted(folder.iterdir())
                           if p.suffix.lower() in EKSTENSI] if folder.exists() else []
        hasil.append(item)
    return hasil


def path_dataset(rel):
    """Path relatif (mis. 'orang_07/palsu/01.png') -> path file. Menolak path di luar dataset/."""
    path = (FOLDER_DATASET / rel).resolve()
    if (FOLDER_DATASET not in path.parents or path.suffix.lower() not in EKSTENSI
            or not path.is_file()):
        raise ValueError(f"Gambar dataset '{rel}' tidak ditemukan")
    return path


_indeks_hash = None


def indeks_hash_dataset():
    """{sha256 isi file: path relatif} untuk semua gambar di dataset/ (dibuat sekali)."""
    global _indeks_hash
    if _indeks_hash is None:
        _indeks_hash = {}
        for orang in isi_dataset():
            for rel in orang["asli"] + orang["palsu"]:
                isi = (FOLDER_DATASET / rel).read_bytes()
                _indeks_hash[hashlib.sha256(isi).hexdigest()] = rel
    return _indeks_hash


def pemilik_dari_referensi(daftar_rel):
    """
    Jika SEMUA contoh referensi dikenali sebagai tanda tangan asli milik orang yang sama
    di dataset, kembalikan nama orang itu. Selain itu None (pemilik tidak diketahui).
    """
    if not daftar_rel or not all(daftar_rel):
        return None
    bagian = [rel.split("/") for rel in daftar_rel]
    pemilik = {b[0] for b in bagian}
    if len(pemilik) == 1 and all(b[1] == "asli" for b in bagian):
        return pemilik.pop()
    return None


def proses_dataset(rel):
    """
    Gambar dari dataset -> (vektor fitur, citra biner).
    Tidak memakai bersihkan_scan karena dataset sudah hasil scanner, sehingga
    perhitungannya identik dengan latih.py dan verifikasi.py.
    """
    return olah_citra(baca_citra(path_dataset(rel)))


# ---------------------------------------------------------------------------
# Detail KNN (untuk ditampilkan di web)
# ---------------------------------------------------------------------------
_info_latih = None


def info_data_latih(model):
    """
    Label dan asal-usul setiap data latih KNN.
    Asal-usul dicari dengan mencocokkan vektor latih ke output/selisih.csv, sehingga
    setiap tetangga bisa ditampilkan sebagai mis. "orang_08 / palsu / 03.png".
    """
    global _info_latih
    if _info_latih is None:
        knn = model["knn"]
        X = knn._fit_X
        label = ["asli" if c == LABEL_ASLI else "palsu" for c in knn.classes_[knn._y]]
        asal = [None] * len(X)
        try:
            df = pd.read_csv(PATH_SELISIH)
            S = df[list(model["nama_fitur"])].to_numpy()[:, model["mask"]]
            for i, v in enumerate(X):
                d = np.abs(S - v).sum(axis=1)
                j = int(d.argmin())
                if d[j] < 1e-9:
                    asal[i] = {"orang": df.at[j, "orang"], "jenis": df.at[j, "jenis"],
                               "file": df.at[j, "file"]}
        except (FileNotFoundError, KeyError):
            pass  # tanpa selisih.csv, tetangga tetap ditampilkan tanpa asal-usul
        _info_latih = (label, asal)
    return _info_latih


def detail_knn(model, x, uji_sumber=None):
    """
    K tetangga terdekat dari vektor selisih x, beserta jarak, label, dan asal-usulnya.
    uji_sumber: path dataset gambar uji (jika diketahui), untuk menandai tetangga yang
    sebenarnya adalah gambar uji itu sendiri (artinya gambar uji ikut menjadi data latih).
    """
    knn = model["knn"]
    jarak, indeks = knn.kneighbors(x, n_neighbors=model["k"])
    label, asal = info_data_latih(model)

    def sama_dengan_uji(a):
        return bool(a and uji_sumber and uji_sumber == f"{a['orang']}/{a['jenis']}/{a['file']}")

    tetangga = [{"peringkat": r + 1, "jarak": round(float(d), 6),
                 "label": label[i], "asal": asal[i], "sama_dengan_uji": sama_dengan_uji(asal[i]),
                 # nilai vektor selisih data latih ini, untuk contoh perhitungan jarak di web
                 "vektor": [round(float(v), 6) for v in knn._fit_X[i]]}
                for r, (d, i) in enumerate(zip(jarak[0], indeks[0]))]
    jumlah_asli = sum(t["label"] == "asli" for t in tetangga)
    return {
        "k": int(model["k"]),
        "prediksi": "asli" if knn.predict(x)[0] == LABEL_ASLI else "palsu",
        "jumlah_asli": jumlah_asli,
        "jumlah_palsu": len(tetangga) - jumlah_asli,
        "jumlah_data_latih": int(len(knn._fit_X)),
        "metrik": "euclidean",                       # minkowski dengan p = 2
        "x": [round(float(v), 6) for v in x[0]],     # vektor selisih tanda tangan uji
        "tetangga": tetangga,
    }


def rms(a, b):
    """Rata-rata selisih fitur (root mean square) antara dua vektor."""
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def perbandingan_contoh(model, contoh, vektor_uji, biner_uji):
    """
    Membandingkan tanda tangan uji dengan SETIAP contoh asli (fitur hasil GA, ternormalisasi).
    contoh: list (nama, vektor_ternormalisasi, citra_biner)
    Juga menghitung rata-rata jarak antar sesama contoh asli sebagai pembanding wajar,
    dan membuat gambar tumpang tindih dengan contoh asli yang paling mirip.
    """
    mask = model["mask"]
    uji = vektor_uji[mask]
    per_contoh = sorted(
        ({"nama": nama, "jarak": round(rms(uji, v[mask]), 4), "gambar": gambar_biner(b),
          "_biner": b} for nama, v, b in contoh),
        key=lambda c: c["jarak"])
    antar = [rms(contoh[i][1][mask], contoh[j][1][mask])
             for i in range(len(contoh)) for j in range(i + 1, len(contoh))]
    terdekat = per_contoh[0] if per_contoh else None
    hasil = {
        "gambar_uji": gambar_biner(biner_uji),
        "terdekat": terdekat["nama"] if terdekat else None,
        "gambar_terdekat": terdekat["gambar"] if terdekat else None,
        "tumpang_tindih": gambar_tumpang_tindih(terdekat["_biner"], biner_uji) if terdekat else None,
        "rata_uji_ke_asli": round(float(np.mean([c["jarak"] for c in per_contoh])), 4)
                            if per_contoh else None,
        "rata_antar_asli": round(float(np.mean(antar)), 4) if antar else None,
    }
    for c in per_contoh:
        del c["_biner"]
    hasil["per_contoh"] = per_contoh
    return hasil


# ---------------------------------------------------------------------------
# CORS + penanganan error
# ---------------------------------------------------------------------------
@app.after_request
def izinkan_cors(resp):
    """
    Mengizinkan halaman dibuka dari alamat lain (mis. Live Server VS Code di port 5500
    atau file index.html yang dibuka langsung) tetapi tetap memanggil API di port 5000.
    """
    resp.headers["Access-Control-Allow-Origin"] = "*"
    resp.headers["Access-Control-Allow-Methods"] = "GET, POST, DELETE, OPTIONS"
    resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return resp


@app.errorhandler(HTTPException)
def error_http(e):
    """Semua error HTTP dikembalikan sebagai JSON agar frontend bisa menampilkan pesannya."""
    pesan = {413: "Ukuran file terlalu besar (maks. 40 MB total)",
             404: "Alamat tidak ditemukan",
             405: "Metode tidak diizinkan"}.get(e.code, e.description)
    return jsonify(error=pesan), e.code


@app.errorhandler(Exception)
def error_lain(e):
    traceback.print_exc()
    return jsonify(error=f"Terjadi kesalahan di server: {e}"), 500


# ---------------------------------------------------------------------------
# Rute
# ---------------------------------------------------------------------------
@app.get("/")
def halaman_utama():
    return send_file(PATH_HALAMAN)


@app.get("/api/config")
def api_config():
    """Dipakai frontend untuk memastikan ia terhubung ke server yang benar."""
    return jsonify(aplikasi="cek-tanda-tangan", min_ref=MIN_REFERENSI, maks_ref=MAKS_REFERENSI)


@app.get("/api/dataset")
def api_dataset():
    """Isi folder dataset + daftar orang yang punya profil referensi di model."""
    try:
        terdaftar = sorted(muat_model()["referensi"])
        pesan_model = None
    except FileNotFoundError as e:
        terdaftar, pesan_model = [], str(e)
    return jsonify(orang=isi_dataset(), terdaftar=terdaftar, pesan_model=pesan_model)


@app.get("/dataset/<path:rel>")
def gambar_dataset(rel):
    try:
        return send_file(path_dataset(rel))
    except ValueError:
        abort(404)


@app.post("/api/pratinjau")
def api_pratinjau():
    """Menampilkan hasil scan yang sudah dibersihkan, agar pengguna bisa cek sebelum verifikasi."""
    berkas = request.files.get("gambar")
    rel = request.form.get("dataset")
    try:
        if berkas is not None:
            unggahan = Unggahan(berkas)
            pratinjau = gambar_biner(unggahan.proses()[1])
            dikenali = unggahan.dataset_rel
        elif rel:
            pratinjau = gambar_biner(proses_dataset(rel)[1])
            dikenali = rel
        else:
            return jsonify(error="Tidak ada gambar yang dikirim"), 400
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(pratinjau=pratinjau, dikenali=dikenali)


@app.post("/api/verifikasi")
def api_verifikasi():
    try:
        model = muat_model()
    except FileNotFoundError as e:
        return jsonify(error=str(e)), 500

    scaler, mask, knn = model["scaler"], model["mask"], model["knn"]
    orang = request.form.get("orang") or None      # mode dataset: profil orang dari model
    unggahan_ref = [Unggahan(f) for f in request.files.getlist("referensi") if f.filename]
    berkas_uji = request.files.get("uji")
    unggahan_uji = Unggahan(berkas_uji) if berkas_uji and berkas_uji.filename else None
    uji_dataset = None if unggahan_uji else (request.form.get("uji_dataset") or None)

    # ---- 1. Profil referensi ----
    if orang:
        if orang not in model["referensi"]:
            return jsonify(error=f"'{orang}' tidak terdaftar di model. "
                                 f"Jalankan ulang python latih.py"), 400
        # Profil yang sama dengan verifikasi.py (rata-rata 5 tanda tangan asli saat pelatihan)
        referensi = model["referensi"][orang]
        unggahan_ref = []
        pemilik = orang
        # Untuk perbandingan: semua tanda tangan asli orang ini di dataset
        contoh = []
        for o in isi_dataset():
            if o["nama"] == orang:
                for rel in o["asli"]:
                    f, b = proses_dataset(rel)
                    contoh.append((rel, scaler.transform([f])[0], b))
    else:
        if not (MIN_REFERENSI <= len(unggahan_ref) <= MAKS_REFERENSI):
            return jsonify(error=f"Unggah {MIN_REFERENSI}-{MAKS_REFERENSI} contoh tanda tangan "
                                 f"asli (sekarang {len(unggahan_ref)})"), 400
        try:
            hasil_ref = [u.proses() for u in unggahan_ref]
        except ValueError as e:
            return jsonify(error=str(e)), 400
        fitur_ref = scaler.transform(np.array([f for f, _ in hasil_ref]))
        # Profil referensi pengguna = rata-rata fitur ternormalisasi dari contoh aslinya
        referensi = fitur_ref.mean(axis=0)
        pemilik = pemilik_dari_referensi([u.dataset_rel for u in unggahan_ref])
        contoh = [(u.dataset_rel or u.nama, v, b)
                  for u, v, (_, b) in zip(unggahan_ref, fitur_ref, hasil_ref)]

    # ---- 2. Tanda tangan uji ----
    try:
        if unggahan_uji:
            fitur_uji, biner_uji = unggahan_uji.proses()
        elif uji_dataset:
            fitur_uji, biner_uji = proses_dataset(uji_dataset)
        else:
            return jsonify(error="Unggah tanda tangan yang ingin diperiksa"), 400
    except ValueError as e:
        return jsonify(error=str(e)), 400

    # ---- 3. Vektor selisih -> KNN -> fuzzy (sama seperti verifikasi.py) ----
    fitur = scaler.transform([fitur_uji])[0]
    x = np.abs(fitur - referensi)[mask].reshape(1, -1)
    vote_asli = float(knn.predict_proba(x)[0][list(knn.classes_).index(0)])
    jarak = float(np.linalg.norm(x) / np.sqrt(x.shape[1]) / model["skala_jarak"])
    skor, mu_vote, mu_jarak, aturan = hitung_kecurigaan(vote_asli, jarak, detail=True)

    # Label sebenarnya hanya diketahui jika pemilik referensi DAN asal gambar uji
    # sama-sama diketahui dari dataset (dipilih dari dataset atau file dataset yang diunggah)
    uji_sumber = uji_dataset or (unggahan_uji.dataset_rel if unggahan_uji else None)
    label_sebenarnya = None
    if pemilik and uji_sumber:
        pemilik_uji, jenis = uji_sumber.split("/")[:2]
        label_sebenarnya = jenis if pemilik_uji == pemilik else "palsu"

    # Contoh yang identik dengan gambar uji tidak ikut dibandingkan
    contoh = [c for c in contoh if c[0] != uji_sumber]
    nama_terpilih = [n for n, m in zip(NAMA_FITUR, mask) if m]

    hasil = {
        "mode_referensi": "dataset" if orang else "unggah",
        "orang": orang,
        "uji_dataset": uji_dataset,
        "keputusan": keputusan(skor),
        "skor": round(skor, 1),
        "vote_asli": round(vote_asli, 3),
        "jarak": round(min(jarak, 1.0), 3),
        "label_sebenarnya": label_sebenarnya,
    }

    # ---- 4. Simpan ke database (gagal simpan tidak membatalkan hasil verifikasi) ----
    foto = [("referensi", u.nama, u.tipe, u.isi) for u in unggahan_ref]
    if unggahan_uji:
        foto.append(("uji", unggahan_uji.nama, unggahan_uji.tipe, unggahan_uji.isi))
    try:
        id_verifikasi = database.simpan_verifikasi(hasil, foto)
    except Exception:
        traceback.print_exc()
        id_verifikasi = None

    return jsonify(
        **hasil,
        id_verifikasi=id_verifikasi,
        jumlah_foto_disimpan=len(foto) if id_verifikasi else 0,
        k=int(model["k"]),
        jumlah_fitur=int(mask.sum()),
        jumlah_referensi=len(unggahan_ref) or None,
        pemilik_referensi=pemilik,
        uji_sumber=uji_sumber,
        knn=detail_knn(model, x, uji_sumber),
        fitur=[{"nama": n, "referensi": round(float(r), 4), "uji": round(float(u), 4),
                "selisih": round(float(s), 4)}
               for n, r, u, s in zip(nama_terpilih, referensi[mask], fitur[mask], x[0])],
        perbandingan=perbandingan_contoh(model, contoh, fitur, biner_uji),
        mu_vote={k: round(v, 3) for k, v in mu_vote.items()},
        mu_jarak={k: round(v, 3) for k, v in mu_jarak.items()},
        aturan=[{"vote": v, "jarak": j, "curiga": c, "alpha": round(a, 3)}
                for v, j, c, a in aturan if a > 0],
        jarak_profil_mentah=round(float(np.linalg.norm(x) / np.sqrt(x.shape[1])), 4),
        skala_jarak=round(float(model["skala_jarak"]), 4),
        pratinjau=gambar_biner(biner_uji),
    )


# ---------------------------------------------------------------------------
# Riwayat (database)
# ---------------------------------------------------------------------------
@app.get("/api/riwayat")
def api_riwayat():
    return jsonify(riwayat=database.daftar_riwayat())


@app.get("/api/foto/<int:foto_id>")
def api_foto(foto_id):
    hasil = database.ambil_foto(foto_id)
    if hasil is None:
        abort(404)
    tipe, isi = hasil
    return Response(isi, mimetype=tipe)


@app.delete("/api/riwayat/<int:vid>")
def api_hapus_riwayat(vid):
    if not database.hapus_verifikasi(vid):
        abort(404)
    return jsonify(ok=True)


database.inisialisasi()

if __name__ == "__main__":
    alamat = f"http://localhost:{PORT}"
    print("=" * 60)
    print(f"  Aplikasi berjalan. Buka di browser: {alamat}")
    print(f"  Dari HP (Wi-Fi sama): http://<IP-laptop>:{PORT}")
    print(f"  Database: {database.PATH_DB}")
    if not PATH_MODEL.exists():
        print("  PERINGATAN: model belum ada, jalankan dulu: python latih.py")
    print("  Tekan Ctrl+C untuk berhenti.")
    print("=" * 60)
    threading.Timer(1.5, lambda: webbrowser.open(alamat)).start()
    # host="0.0.0.0" agar bisa dibuka dari HP di jaringan Wi-Fi yang sama
    app.run(host="0.0.0.0", port=PORT, debug=False)
