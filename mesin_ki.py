"""mesin_ki.py
Mesin verifikasi untuk website (app.py). Memakai pipeline Kecerdasan Buatan di folder ini:

  Citra -> preprocessing + 25 fitur (fitur.py) -> normalisasi min-max (scaler model)
        -> vektor selisih |fitur uji - profil orang yang diklaim|
        -> KNN (fitur & K hasil GA, dari output/model.pkl) -> vote_asli + jarak
        -> fuzzy Mamdani (fuzzy_ttd.py) -> skor kecurigaan 0-100
        -> TERIMA / PERIKSA MANUAL / TOLAK

Langkahnya sama persis dengan verifikasi.py. Model bersifat writer-independent
(mengklasifikasi selisih, bukan fitur mentah), jadi orang baru cukup didaftarkan
dengan 5 TTD asli tanpa perlu melatih ulang model.

Tambahan untuk website:
  - foto kamera/HP dibersihkan dulu dari bayangan (bersihkan_scan); gambar yang
    isinya sama persis dengan file di dataset/ TIDAK dibersihkan, supaya hasilnya
    identik dengan latih.py dan verifikasi.py,
  - detail KNN (K tetangga terdekat beserta asal-usulnya dari output/selisih.csv),
  - perbandingan visual dengan TTD asli (gambar tumpang tindih).
"""
import base64
import csv
import hashlib
import json
import pickle
import time
import warnings
from pathlib import Path

import cv2
import numpy as np

import fuzzy_ttd as FZ
from fitur import NAMA_FITUR, baca_citra, ekstraksi_fitur_citra, preprocessing

AKAR = Path(__file__).resolve().parent
PATH_MODEL = AKAR / "output" / "model.pkl"
PATH_SELISIH = AKAR / "output" / "selisih.csv"     # data latih KNN beserta asal-usulnya
FOLDER_OUTPUT = AKAR / "output"
FOLDER_DATASET = (AKAR / "dataset").resolve()
# sha256 tiap citra dataset/ -> path relatif. Ikut di GitHub supaya di hosting (tanpa folder dataset/)
# citra CEDAR yang diunggah tetap dikenali dan diproses sama persis dengan latih.py.
PATH_HASH_DATASET = AKAR / "output" / "hash_dataset.json"
EKSTENSI = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

SISI_MAKS = 1600          # gambar besar diperkecil dulu supaya cepat
SISI_MAKS_BERSIH = 1200   # ukuran kerja bersihkan_scan
BATAS_TINTA = 170         # jika tidak ada piksel lebih gelap dari ini, dianggap kertas kosong
JUMLAH_REFERENSI = 5      # sama dengan latih.py
SEED = 42                 # sama dengan latih.py (untuk menyusun ulang referensi CEDAR)
LABEL_ASLI = 0

PESAN_KOSONG = ("Tidak ada goresan tanda tangan yang terdeteksi. "
                "Pakai kertas putih polos dan pulpen gelap.")


class GambarTidakValid(ValueError):
    """Gambar tidak bisa dibaca atau tidak berisi goresan."""


class ModelBelumAda(RuntimeError):
    """output/model.pkl belum dibuat oleh latih.py."""


# ------------------------------------------------------------------ model
_model = None


def muat_model():
    global _model
    if _model is None:
        if not PATH_MODEL.exists():
            raise ModelBelumAda("Model belum ada. Jalankan dulu: python latih.py")
        with warnings.catch_warnings():
            # model.pkl bisa dibuat dengan versi scikit-learn lain; KNN & MinMaxScaler tetap kompatibel
            warnings.simplefilter("ignore")
            with open(PATH_MODEL, "rb") as f:
                _model = pickle.load(f)
    return _model


def info_model():
    m = muat_model()
    mask = np.asarray(m["mask"], dtype=bool)
    return {
        "k": int(m["k"]),
        "jumlah_fitur": int(mask.sum()),
        "fitur_terpilih": [n for n, b in zip(NAMA_FITUR, mask) if b],
        "fitur_dibuang": [n for n, b in zip(NAMA_FITUR, mask) if not b],
        "jumlah_data_latih": int(m["knn"].n_samples_fit_),
        "skala_jarak": float(m["skala_jarak"]),
        "orang_cedar": sorted(m["referensi"]),
    }


# ------------------------------------------------------------------ dataset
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
        raise GambarTidakValid(f"Gambar dataset '{rel}' tidak ditemukan.")
    return path


_indeks_hash = None


def indeks_hash_dataset():
    """{sha256 isi file: path relatif} untuk semua gambar di dataset/ (dibuat sekali).
    Jika folder dataset/ ada, indeks dihitung dari file dan disimpan ke output/hash_dataset.json
    (hanya bila berubah). Jika tidak ada (mis. di hosting), indeks dibaca dari file json itu."""
    global _indeks_hash
    if _indeks_hash is None:
        indeks = {}
        for orang in isi_dataset():
            for rel in orang["asli"] + orang["palsu"]:
                isi = (FOLDER_DATASET / rel).read_bytes()
                indeks[hashlib.sha256(isi).hexdigest()] = rel
        tersimpan = None
        if PATH_HASH_DATASET.exists():
            with open(PATH_HASH_DATASET, encoding="utf-8") as f:
                tersimpan = json.load(f)
        if indeks and indeks != tersimpan:
            with open(PATH_HASH_DATASET, "w", encoding="utf-8") as f:
                json.dump(indeks, f, indent=0, sort_keys=True)
        _indeks_hash = indeks or tersimpan or {}
    return _indeks_hash


def kenali_dataset(data: bytes):
    """Jika isi file sama persis dengan gambar di dataset/, kembalikan path relatifnya."""
    return indeks_hash_dataset().get(hashlib.sha256(data).hexdigest())


def rel_dari_path(path):
    """Path file di dataset/ -> path relatif 'orang_XX/jenis/NN.png'."""
    return Path(path).resolve().relative_to(FOLDER_DATASET).as_posix()


def pemilik_dari_referensi(daftar_rel):
    """Jika SEMUA TTD rujukan adalah TTD asli milik orang yang sama di dataset,
    kembalikan nama orang itu (mis. 'orang_07'). Selain itu None."""
    if not daftar_rel or not all(daftar_rel):
        return None
    bagian = [rel.split("/") for rel in daftar_rel]
    pemilik = {b[0] for b in bagian}
    if len(pemilik) == 1 and all(b[1] == "asli" for b in bagian):
        return pemilik.pop()
    return None


def label_dari_dataset(pemilik, rel_uji):
    """Label sebenarnya TTD uji, hanya jika pemilik profil dan asal gambar uji sama-sama diketahui."""
    if not pemilik or not rel_uji:
        return None
    orang_uji, jenis = rel_uji.split("/")[:2]
    return jenis if orang_uji == pemilik else "palsu"   # TTD orang lain = bukan milik pemilik


# ------------------------------------------------------------------ citra
def bersihkan_scan(gray):
    """Membuat foto kamera mirip hasil scanner:
      - bayangan dan pencahayaan tidak rata dihilangkan
        (citra dibagi dengan perkiraan latar kertas),
      - kontras dinormalisasi sehingga kertas putih dan tinta gelap.
    Untuk citra yang sudah bersih (hasil scanner / kolom tulis) perubahannya sangat kecil."""
    h, w = gray.shape
    skala = SISI_MAKS_BERSIH / max(h, w)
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
        raise GambarTidakValid(PESAN_KOSONG)
    return cv2.normalize(bersih, None, 0, 255, cv2.NORM_MINMAX)


def baca_gambar(data: bytes) -> np.ndarray:
    """Bytes unggahan -> citra grayscale siap diekstraksi fiturnya.
    Gambar dari dataset/ dipakai apa adanya (identik dengan latih.py);
    gambar lain (foto kamera, kolom tulis, file lain) dibersihkan dulu dari bayangan."""
    citra = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_GRAYSCALE)
    if citra is None:
        raise GambarTidakValid("File bukan gambar yang bisa dibaca (pakai JPG/PNG).")
    if not kenali_dataset(data):
        return bersihkan_scan(citra)
    h, w = citra.shape
    skala = SISI_MAKS / max(h, w)
    if skala < 1:
        citra = cv2.resize(citra, (int(w * skala), int(h * skala)), interpolation=cv2.INTER_AREA)
    return citra


def citra_scan(citra_gray) -> np.ndarray:
    """Hasil preprocessing (300x150) untuk ditampilkan: tinta hitam di atas putih."""
    try:
        _, hasil = preprocessing(citra_gray)
    except ValueError:
        raise GambarTidakValid(PESAN_KOSONG)
    return 255 - hasil


def ke_png_base64(citra) -> str:
    ok, buf = cv2.imencode(".png", citra)
    return "data:image/png;base64," + base64.b64encode(buf.tobytes()).decode()


def fitur_normal(citra_gray) -> np.ndarray:
    """25 fitur mentah -> dinormalisasi dengan scaler min-max dari data latih."""
    try:
        mentah = ekstraksi_fitur_citra(citra_gray)
    except (ValueError, cv2.error, ZeroDivisionError):
        raise GambarTidakValid(PESAN_KOSONG)
    if not np.all(np.isfinite(mentah)):
        raise GambarTidakValid("Fitur gambar tidak valid. Coba foto ulang dengan lebih jelas.")
    return muat_model()["scaler"].transform([mentah])[0]


def gambar_tumpang_tindih(scan_asli, scan_uji) -> np.ndarray:
    """Menumpuk dua hasil scan (300x150, tinta hitam di atas putih):
    hijau = hanya ada di TTD asli, merah = hanya ada di TTD yang dicek,
    hitam = goresan yang sama-sama ada."""
    a, u = scan_asli < 128, scan_uji < 128
    img = np.full((*a.shape, 3), 255, np.uint8)
    img[a & ~u] = (85, 157, 31)      # BGR hijau
    img[u & ~a] = (45, 50, 229)      # BGR merah
    img[a & u] = (59, 51, 51)        # BGR hampir hitam
    return img


# ------------------------------------------------------------------ inti verifikasi
def buat_profil(daftar_fitur) -> np.ndarray:
    """Profil = rata-rata fitur ternormalisasi TTD asli (sama dengan latih.py)."""
    return np.mean(np.asarray(daftar_fitur, dtype=float), axis=0)


def _vote_dan_jarak(fitur, profil):
    m = muat_model()
    mask = np.asarray(m["mask"], dtype=bool)
    selisih = np.abs(np.asarray(fitur) - np.asarray(profil))
    x = selisih[mask].reshape(1, -1)
    knn = m["knn"]
    vote_asli = float(knn.predict_proba(x)[0][list(knn.classes_).index(LABEL_ASLI)])
    jarak_profil = float(np.linalg.norm(x) / np.sqrt(x.shape[1]))
    jarak = jarak_profil / float(m["skala_jarak"])
    return selisih, mask, x, vote_asli, jarak_profil, jarak


def skor_saja(fitur, profil) -> float:
    *_, vote, _, jarak = _vote_dan_jarak(fitur, profil)
    return FZ.hitung_kecurigaan(vote, jarak)


_info_latih = None


def info_data_latih():
    """Label dan asal-usul setiap data latih KNN.
    Asal-usul dicari dengan mencocokkan vektor latih ke output/selisih.csv, sehingga
    setiap tetangga bisa ditampilkan sebagai mis. "orang_08 / palsu / 03.png"."""
    global _info_latih
    if _info_latih is None:
        m = muat_model()
        knn = m["knn"]
        X = knn._fit_X
        label = ["asli" if c == LABEL_ASLI else "palsu" for c in knn.classes_[knn._y]]
        asal = [None] * len(X)
        try:
            with open(PATH_SELISIH, encoding="utf-8") as f:
                baris = list(csv.DictReader(f))
            mask = np.asarray(m["mask"], dtype=bool)
            nama = [n for n, b in zip(m["nama_fitur"], mask) if b]
            S = np.array([[float(r[n]) for n in nama] for r in baris])
            for i, v in enumerate(X):
                d = np.abs(S - v).sum(axis=1)
                j = int(d.argmin())
                if d[j] < 1e-9:
                    asal[i] = {"orang": baris[j]["orang"], "jenis": baris[j]["jenis"],
                               "file": baris[j]["file"]}
        except (OSError, KeyError, ValueError):
            pass  # tanpa selisih.csv, tetangga tetap ditampilkan tanpa asal-usul
        _info_latih = (label, asal)
    return _info_latih


def detail_knn(x, rel_uji=None):
    """K tetangga terdekat dari vektor selisih x, beserta jarak, label, dan asal-usulnya.
    rel_uji: path dataset gambar uji (jika diketahui), untuk menandai tetangga yang
    sebenarnya adalah gambar uji itu sendiri (gambar uji ikut menjadi data latih)."""
    m = muat_model()
    knn = m["knn"]
    jarak, indeks = knn.kneighbors(x, n_neighbors=int(m["k"]))
    label, asal = info_data_latih()

    def sama_dengan_uji(a):
        return bool(a and rel_uji and rel_uji == f"{a['orang']}/{a['jenis']}/{a['file']}")

    tetangga = [{"peringkat": r + 1, "jarak": float(d), "label": label[i], "asal": asal[i],
                 "sama_dengan_uji": sama_dengan_uji(asal[i]),
                 # vektor selisih data latih ini, untuk contoh perhitungan jarak di web
                 "vektor": [float(v) for v in knn._fit_X[i]]}
                for r, (d, i) in enumerate(zip(jarak[0], indeks[0]))]
    jumlah_asli = sum(t["label"] == "asli" for t in tetangga)
    return {
        "k": int(m["k"]),
        "prediksi": "asli" if knn.predict(x)[0] == LABEL_ASLI else "palsu",
        "jumlah_asli": jumlah_asli,
        "jumlah_palsu": len(tetangga) - jumlah_asli,
        "jumlah_data_latih": int(len(knn._fit_X)),
        "x": [float(v) for v in x[0]],     # vektor selisih TTD uji
        "tetangga": tetangga,
    }


def verifikasi(fitur, profil, rel_uji=None) -> dict:
    """Satu TTD uji terhadap satu profil. Mengembalikan semua langkah untuk ditampilkan."""
    t0 = time.perf_counter()
    m = muat_model()
    selisih, mask, x, vote_asli, jarak_profil, jarak = _vote_dan_jarak(fitur, profil)
    skor, mu_vote, mu_jarak, aturan = FZ.hitung_kecurigaan(vote_asli, jarak, detail=True)

    # kurva agregasi Mamdani (untuk grafik defuzzifikasi), 101 titik 0..100
    agregasi = np.zeros_like(FZ.SEMESTA_CURIGA)
    for _, _, himp_curiga, alpha in aturan:
        if alpha > 0:
            potongan = np.minimum(alpha, FZ.trapmf(FZ.SEMESTA_CURIGA, *FZ.HIMPUNAN_CURIGA[himp_curiga]))
            agregasi = np.maximum(agregasi, potongan)
    langkah = max(1, (len(FZ.SEMESTA_CURIGA) - 1) // 100)

    return {
        "vote_asli": vote_asli,
        "tetangga_asli": int(round(vote_asli * m["k"])),
        "k": int(m["k"]),
        "jarak": min(jarak, 1.0),
        "jarak_mentah": jarak,
        "jarak_profil": jarak_profil,              # ||x|| / sqrt(n), sebelum dibagi skala
        "skala_jarak": float(m["skala_jarak"]),
        "skor": skor,
        "keputusan": FZ.keputusan(skor),
        "mu_vote": mu_vote,
        "mu_jarak": mu_jarak,
        "aturan": [{"vote": v, "jarak": j, "curiga": c, "alpha": a} for v, j, c, a in aturan],
        "kurva": {"x": FZ.SEMESTA_CURIGA[::langkah].round(2).tolist(),
                  "y": agregasi[::langkah].round(4).tolist()},
        "selisih": [{"fitur": n, "profil": float(p), "uji": float(u), "nilai": float(s)}
                    for n, p, u, s, b in zip(NAMA_FITUR, profil, fitur, selisih, mask) if b],
        "knn": detail_knn(x, rel_uji),
        "himpunan_curiga": FZ.HIMPUNAN_CURIGA,
        "batas_terima": FZ.BATAS_TERIMA,
        "batas_tolak": FZ.BATAS_TOLAK,
        "detik": time.perf_counter() - t0,
    }


def rms(a, b) -> float:
    """Rata-rata selisih fitur (root mean square) antara dua vektor."""
    return float(np.sqrt(np.mean((np.asarray(a) - np.asarray(b)) ** 2)))


def perbandingan(contoh, fitur_uji, scan_uji):
    """Membandingkan TTD uji dengan SETIAP TTD asli (pada fitur pilihan GA).
    contoh: list (nama, fitur_ternormalisasi, citra_scan_hitam_di_atas_putih)
    Juga menghitung rata-rata perbedaan antar sesama TTD asli sebagai pembanding wajar,
    dan membuat gambar tumpang tindih dengan TTD asli yang paling mirip."""
    if not contoh:
        return None
    mask = np.asarray(muat_model()["mask"], dtype=bool)
    uji = np.asarray(fitur_uji)[mask]
    per_contoh = sorted(({"nama": nama, "beda": rms(uji, np.asarray(f)[mask]), "_scan": s}
                         for nama, f, s in contoh), key=lambda c: c["beda"])
    antar = [rms(np.asarray(contoh[i][1])[mask], np.asarray(contoh[j][1])[mask])
             for i in range(len(contoh)) for j in range(i + 1, len(contoh))]
    terdekat = per_contoh[0]
    return {
        "terdekat": terdekat["nama"],
        "gambar_terdekat": ke_png_base64(terdekat["_scan"]),
        "tumpang_tindih": ke_png_base64(gambar_tumpang_tindih(terdekat["_scan"], scan_uji)),
        "rata_uji_ke_asli": float(np.mean([c["beda"] for c in per_contoh])),
        "rata_antar_asli": float(np.mean(antar)) if antar else None,
        "per_contoh": [{"nama": c["nama"], "beda": c["beda"], "gambar": ke_png_base64(c["_scan"])}
                       for c in per_contoh],
    }


def konsistensi(daftar_fitur) -> float:
    """Rata-rata skor kecurigaan tiap TTD asli terhadap profil dari 4 TTD asli lainnya
    (leave-one-out). Makin RENDAH, makin konsisten pemiliknya menulis."""
    f = np.asarray(daftar_fitur, dtype=float)
    if len(f) < 2:
        return None
    skor = [skor_saja(f[i], buat_profil(np.delete(f, i, axis=0))) for i in range(len(f))]
    return float(np.mean(skor))


# ------------------------------------------------------------------ profil contoh CEDAR
def referensi_cedar():
    """Menyusun ulang 5 citra referensi per orang persis seperti latih.py
    (urutan folder, urutan file, dan rng SEED yang sama).
    Mengembalikan {orang: [path citra referensi]}; kosong jika dataset/ tidak ada."""
    if not FOLDER_DATASET.exists():
        return {}
    rng = np.random.default_rng(SEED)
    hasil = {}
    for folder_orang in sorted(p for p in FOLDER_DATASET.iterdir() if p.is_dir()):
        folder_asli = folder_orang / "asli"
        if not folder_asli.exists():
            continue
        asli = [p for p in sorted(folder_asli.iterdir()) if p.suffix.lower() in EKSTENSI]
        if len(asli) < JUMLAH_REFERENSI:
            continue
        pilih = rng.choice(len(asli), JUMLAH_REFERENSI, replace=False)
        hasil[folder_orang.name] = [asli[i] for i in pilih]
    return hasil


def baca_file(path) -> np.ndarray:
    return baca_citra(path)
