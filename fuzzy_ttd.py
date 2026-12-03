"""
fuzzy_ttd.py
Sistem fuzzy Mamdani untuk menentukan tingkat kecurigaan tanda tangan.

Input  1: vote_asli  (0-1)  -> proporsi tetangga KNN yang berlabel asli
Input  2: jarak      (0-1)  -> jarak tanda tangan uji ke profil referensi
Output  : kecurigaan (0-100) -> diubah menjadi TERIMA / PERIKSA MANUAL / TOLAK
"""

import numpy as np

SEMESTA_CURIGA = np.linspace(0, 100, 501)

# Parameter trapesium (a, b, c, d). Segitiga ditulis sebagai (a, b, b, c).
HIMPUNAN_VOTE = {
    "rendah": (0.0, 0.0, 0.2, 0.5),
    "sedang": (0.2, 0.5, 0.5, 0.8),
    "tinggi": (0.5, 0.8, 1.0, 1.0),
}
HIMPUNAN_JARAK = {
    "dekat":  (0.0, 0.0, 0.2, 0.45),
    "sedang": (0.2, 0.45, 0.45, 0.7),
    "jauh":   (0.45, 0.7, 1.0, 1.0),
}
HIMPUNAN_CURIGA = {
    "rendah": (0, 0, 20, 40),
    "sedang": (25, 50, 50, 75),
    "tinggi": (60, 80, 100, 100),
}

# Basis aturan: (vote_asli, jarak) -> kecurigaan
ATURAN = [
    ("tinggi", "dekat",  "rendah"),
    ("tinggi", "sedang", "rendah"),
    ("tinggi", "jauh",   "sedang"),
    ("sedang", "dekat",  "sedang"),
    ("sedang", "sedang", "sedang"),
    ("sedang", "jauh",   "tinggi"),
    ("rendah", "dekat",  "sedang"),
    ("rendah", "sedang", "tinggi"),
    ("rendah", "jauh",   "tinggi"),
]

BATAS_TERIMA = 35   # skor < 35        -> TERIMA
BATAS_TOLAK = 65    # skor > 65        -> TOLAK, di antaranya PERIKSA MANUAL


def trapmf(x, a, b, c, d):
    """Fungsi keanggotaan trapesium."""
    x = np.asarray(x, dtype=float)
    y = np.zeros_like(x)
    if b > a:
        naik = (x > a) & (x < b)
        y[naik] = (x[naik] - a) / (b - a)
    y[(x >= b) & (x <= c)] = 1.0
    if d > c:
        turun = (x > c) & (x < d)
        y[turun] = (d - x[turun]) / (d - c)
    return y


def fuzzifikasi(nilai, himpunan):
    return {nama: float(trapmf(nilai, *param)) for nama, param in himpunan.items()}


def hitung_kecurigaan(vote_asli, jarak, detail=False):
    """Inferensi Mamdani (AND = min, agregasi = max, defuzzifikasi centroid)."""
    vote_asli = float(np.clip(vote_asli, 0, 1))
    jarak = float(np.clip(jarak, 0, 1))

    mu_vote = fuzzifikasi(vote_asli, HIMPUNAN_VOTE)
    mu_jarak = fuzzifikasi(jarak, HIMPUNAN_JARAK)

    agregasi = np.zeros_like(SEMESTA_CURIGA)
    kekuatan_aturan = []
    for himp_vote, himp_jarak, himp_curiga in ATURAN:
        alpha = min(mu_vote[himp_vote], mu_jarak[himp_jarak])
        kekuatan_aturan.append((himp_vote, himp_jarak, himp_curiga, alpha))
        if alpha > 0:
            potongan = np.minimum(alpha, trapmf(SEMESTA_CURIGA, *HIMPUNAN_CURIGA[himp_curiga]))
            agregasi = np.maximum(agregasi, potongan)

    if agregasi.sum() == 0:
        skor = 50.0
    else:
        skor = float((SEMESTA_CURIGA * agregasi).sum() / agregasi.sum())

    if detail:
        return skor, mu_vote, mu_jarak, kekuatan_aturan
    return skor


def keputusan(skor):
    if skor < BATAS_TERIMA:
        return "TERIMA"
    if skor <= BATAS_TOLAK:
        return "PERIKSA MANUAL"
    return "TOLAK"


def simpan_grafik_keanggotaan(path):
    """Menyimpan grafik fungsi keanggotaan ketiga variabel (untuk laporan)."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, axes = plt.subplots(1, 3, figsize=(15, 4))
    daftar = [
        ("Vote asli (KNN)", np.linspace(0, 1, 201), HIMPUNAN_VOTE),
        ("Jarak ke referensi", np.linspace(0, 1, 201), HIMPUNAN_JARAK),
        ("Tingkat kecurigaan", SEMESTA_CURIGA, HIMPUNAN_CURIGA),
    ]
    for ax, (judul, semesta, himpunan) in zip(axes, daftar):
        for nama, param in himpunan.items():
            ax.plot(semesta, trapmf(semesta, *param), label=nama, linewidth=2)
        ax.set_title(judul)
        ax.set_ylabel("Derajat keanggotaan")
        ax.set_ylim(-0.05, 1.05)
        ax.legend()
        ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)
