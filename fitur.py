"""
fitur.py
Preprocessing citra tanda tangan dan ekstraksi 25 fitur bentuk.
"""

import cv2
import numpy as np

UKURAN = (300, 150)      # (lebar, tinggi) citra setelah resize
LUAS_NOISE_MIN = 15      # komponen tinta lebih kecil dari ini dianggap noise

NAMA_FITUR = (
    [
        "rasio_aspek",          # lebar / tinggi tanda tangan
        "kepadatan",            # proporsi piksel tinta
        "centroid_x",           # titik berat horizontal (0-1)
        "centroid_y",           # titik berat vertikal (0-1)
        "kemiringan",           # sudut orientasi goresan (derajat)
        "jumlah_komponen",      # banyaknya goresan terpisah
        "transisi_horizontal",  # rata-rata perpindahan latar->tinta per baris
        "transisi_vertikal",    # rata-rata perpindahan latar->tinta per kolom
        "soliditas",            # luas tinta / luas convex hull
    ]
    + [f"grid_{r}{c}" for r in range(4) for c in range(4)]  # kepadatan grid 4x4
)


def baca_citra(path):
    """Membaca citra grayscale (aman untuk path Windows yang mengandung spasi/unicode)."""
    data = np.fromfile(str(path), dtype=np.uint8)
    citra = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
    if citra is None:
        raise ValueError(f"Gagal membaca citra: {path}")
    return citra


def hapus_noise(biner):
    """Membuang komponen tinta yang terlalu kecil (bintik kotoran kertas)."""
    n, label, stats, _ = cv2.connectedComponentsWithStats(biner, connectivity=8)
    bersih = np.zeros_like(biner)
    for i in range(1, n):  # i = 0 adalah latar
        if stats[i, cv2.CC_STAT_AREA] >= LUAS_NOISE_MIN:
            bersih[label == i] = 255
    return bersih


def preprocessing(citra_gray):
    """
    Grayscale -> biner (Otsu, dibalik) -> hapus noise -> crop -> resize.
    Mengembalikan (crop sebelum resize, citra biner hasil resize).
    Tinta bernilai 255 (putih), latar bernilai 0 (hitam).
    """
    blur = cv2.GaussianBlur(citra_gray, (3, 3), 0)
    _, biner = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    biner = cv2.morphologyEx(biner, cv2.MORPH_OPEN, np.ones((2, 2), np.uint8))
    biner = hapus_noise(biner)

    titik = cv2.findNonZero(biner)
    if titik is None:
        raise ValueError("Tidak ada goresan tinta yang terdeteksi")
    x, y, w, h = cv2.boundingRect(titik)
    crop = biner[y:y + h, x:x + w]

    hasil = cv2.resize(crop, UKURAN, interpolation=cv2.INTER_AREA)
    _, hasil = cv2.threshold(hasil, 127, 255, cv2.THRESH_BINARY)
    return crop, hasil


def ekstraksi_fitur(path):
    """Mengubah satu file citra tanda tangan menjadi vektor 25 fitur."""
    return ekstraksi_fitur_citra(baca_citra(path))


def ekstraksi_fitur_citra(citra_gray):
    """Sama seperti ekstraksi_fitur, tetapi menerima citra grayscale (array) langsung."""
    crop, citra = preprocessing(citra_gray)
    tinggi, lebar = citra.shape
    tinta = citra > 0
    jumlah_tinta = int(tinta.sum())

    # 1-2. Fitur global sederhana
    rasio_aspek = crop.shape[1] / crop.shape[0]
    kepadatan = jumlah_tinta / tinta.size

    # 3-5. Momen citra: titik berat dan sudut orientasi
    m = cv2.moments(citra, binaryImage=True)
    centroid_x = m["m10"] / m["m00"] / lebar
    centroid_y = m["m01"] / m["m00"] / tinggi
    kemiringan = 0.5 * np.degrees(np.arctan2(2 * m["mu11"], m["mu20"] - m["mu02"]))

    # 6. Jumlah goresan terpisah
    n_komponen, _ = cv2.connectedComponents(citra, connectivity=8)
    jumlah_komponen = n_komponen - 1

    # 7-8. Transisi latar -> tinta (kerumitan goresan)
    t = tinta.astype(np.int8)
    transisi_horizontal = (np.diff(t, axis=1) == 1).sum(axis=1).mean()
    transisi_vertikal = (np.diff(t, axis=0) == 1).sum(axis=0).mean()

    # 9. Soliditas terhadap convex hull
    kontur, _ = cv2.findContours(citra, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    hull = cv2.convexHull(np.vstack(kontur))
    luas_hull = cv2.contourArea(hull)
    soliditas = jumlah_tinta / luas_hull if luas_hull > 0 else 0.0

    # 10-25. Kepadatan tinta pada grid 4x4
    grid = []
    for baris in np.array_split(tinta, 4, axis=0):
        for blok in np.array_split(baris, 4, axis=1):
            grid.append(blok.mean())

    return np.array(
        [rasio_aspek, kepadatan, centroid_x, centroid_y, kemiringan,
         jumlah_komponen, transisi_horizontal, transisi_vertikal, soliditas] + grid,
        dtype=float,
    )
