"""
verifikasi.py
Memverifikasi satu tanda tangan terhadap orang yang diklaim.

Pemakaian:
  python verifikasi.py <path_gambar> <nama_orang>
Contoh:
  python verifikasi.py dataset/orang_02/palsu/01.png orang_02
"""

import pickle
import sys
from pathlib import Path

import numpy as np

from fitur import ekstraksi_fitur
from fuzzy_ttd import hitung_kecurigaan, keputusan

BASE = Path(__file__).resolve().parent
PATH_MODEL = BASE / "output" / "model.pkl"


def main():
    if not PATH_MODEL.exists():
        print("Model belum ada. Jalankan dulu: python latih.py")
        return

    with open(PATH_MODEL, "rb") as f:
        model = pickle.load(f)

    if len(sys.argv) != 3:
        print("Pemakaian: python verifikasi.py <path_gambar> <nama_orang>")
        print("Orang yang terdaftar:", ", ".join(sorted(model["referensi"])))
        return

    path_gambar, orang = sys.argv[1], sys.argv[2]
    if orang not in model["referensi"]:
        print(f"'{orang}' tidak terdaftar. Pilihan:", ", ".join(sorted(model["referensi"])))
        return

    # 1-3. Preprocessing, ekstraksi fitur, normalisasi
    fitur = model["scaler"].transform([ekstraksi_fitur(path_gambar)])[0]

    # 4. Vektor selisih terhadap profil referensi orang yang diklaim
    selisih = np.abs(fitur - model["referensi"][orang])
    x = selisih[model["mask"]].reshape(1, -1)

    # 5-6. KNN dengan fitur dan K hasil GA
    knn = model["knn"]
    vote_asli = knn.predict_proba(x)[0][list(knn.classes_).index(0)]
    jarak = np.linalg.norm(x) / np.sqrt(x.shape[1]) / model["skala_jarak"]

    # 7-8. Fuzzy dan keputusan
    skor, mu_vote, mu_jarak, aturan = hitung_kecurigaan(vote_asli, jarak, detail=True)

    print("=" * 55)
    print("VERIFIKASI TANDA TANGAN")
    print("=" * 55)
    print(f"Gambar          : {path_gambar}")
    print(f"Diklaim milik   : {orang}")
    print(f"K (hasil GA)    : {model['k']}  |  fitur dipakai: {int(model['mask'].sum())}")
    print("-" * 55)
    print(f"Vote asli KNN   : {vote_asli:.2f}")
    print(f"Jarak referensi : {min(jarak, 1.0):.2f}")
    print("Keanggotaan vote :", {k: round(v, 2) for k, v in mu_vote.items()})
    print("Keanggotaan jarak:", {k: round(v, 2) for k, v in mu_jarak.items()})
    print("Aturan yang aktif:")
    for v, j, c, alpha in aturan:
        if alpha > 0:
            print(f"  JIKA vote {v} DAN jarak {j} MAKA curiga {c}  (alpha = {alpha:.2f})")
    print("-" * 55)
    print(f"Skor kecurigaan : {skor:.1f} / 100")
    print(f"KEPUTUSAN       : {keputusan(skor)}")
    print("=" * 55)


if __name__ == "__main__":
    main()
