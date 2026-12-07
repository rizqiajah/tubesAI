"""
latih.py
Alur pelatihan lengkap:
  1. Ekstraksi fitur semua citra           -> output/fitur.csv
  2. Normalisasi min-max
  3. Profil referensi + vektor selisih     -> output/selisih.csv
  4. Pembagian data latih / uji (80 : 20)
  5. GA memilih fitur dan K                -> output/hasil_ga.json, grafik_ga.png
  6. Evaluasi KNN pada data uji            -> output/confusion_matrix.png
  7. Fuzzy pada data uji                   -> output/hasil_uji.csv, grafik_fuzzy.png
  8. Simpan model                          -> output/model.pkl

Jalankan: python latih.py
"""

import json
import pickle
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import (ConfusionMatrixDisplay, accuracy_score,
                             classification_report, confusion_matrix)
from sklearn.model_selection import (StratifiedKFold, cross_val_score,
                                     train_test_split)
from sklearn.neighbors import KNeighborsClassifier
from sklearn.preprocessing import MinMaxScaler

from fitur import NAMA_FITUR, ekstraksi_fitur
from fuzzy_ttd import hitung_kecurigaan, keputusan, simpan_grafik_keanggotaan
from ga_knn import GAKNN

BASE = Path(__file__).resolve().parent
FOLDER_DATASET = BASE / "dataset"
FOLDER_OUTPUT = BASE / "output"
EKSTENSI = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}

JUMLAH_REFERENSI = 5   # tanda tangan asli per orang yang dijadikan profil referensi
PROPORSI_UJI = 0.2
SEED = 42

LABEL_ASLI, LABEL_PALSU = 0, 1


def daftar_citra(folder):
    return [p for p in sorted(folder.iterdir()) if p.suffix.lower() in EKSTENSI]


def judul(teks):
    print("\n" + "=" * 70 + f"\n{teks}\n" + "=" * 70)


def main():
    FOLDER_OUTPUT.mkdir(exist_ok=True)
    rng = np.random.default_rng(SEED)

    # ------------------------------------------------------------------
    judul("1. EKSTRAKSI FITUR")
    baris = []
    for folder_orang in sorted(p for p in FOLDER_DATASET.iterdir() if p.is_dir()):
        for jenis in ("asli", "palsu"):
            folder = folder_orang / jenis
            if not folder.exists():
                continue
            for path in daftar_citra(folder):
                fitur = ekstraksi_fitur(path)
                baris.append([folder_orang.name, jenis, path.name, *fitur])
        print(f"  {folder_orang.name}: selesai")

    df = pd.DataFrame(baris, columns=["orang", "jenis", "file", *NAMA_FITUR])
    df.to_csv(FOLDER_OUTPUT / "fitur.csv", index=False)
    print(f"Total citra: {len(df)} ({(df.jenis == 'asli').sum()} asli, "
          f"{(df.jenis == 'palsu').sum()} palsu) -> output/fitur.csv")

    # ------------------------------------------------------------------
    judul("2. NORMALISASI MIN-MAX")
    scaler = MinMaxScaler().fit(df[NAMA_FITUR].to_numpy())
    F = scaler.transform(df[NAMA_FITUR].to_numpy())
    print("Semua fitur diskalakan ke rentang 0-1")

    # ------------------------------------------------------------------
    judul("3. PROFIL REFERENSI DAN VEKTOR SELISIH")
    referensi = {}
    data_selisih, label, info = [], [], []
    for orang, grup in df.groupby("orang"):
        idx_asli = grup.index[grup.jenis == "asli"].to_numpy()
        idx_palsu = grup.index[grup.jenis == "palsu"].to_numpy()
        idx_ref = rng.choice(idx_asli, JUMLAH_REFERENSI, replace=False)
        referensi[orang] = F[idx_ref].mean(axis=0)

        for i in idx_asli:
            if i in idx_ref:
                continue  # referensi tidak ikut dijadikan data latih/uji
            data_selisih.append(np.abs(F[i] - referensi[orang]))
            label.append(LABEL_ASLI)
            info.append((orang, df.at[i, "file"], "asli"))
        for i in idx_palsu:
            data_selisih.append(np.abs(F[i] - referensi[orang]))
            label.append(LABEL_PALSU)
            info.append((orang, df.at[i, "file"], "palsu"))

    X = np.array(data_selisih)
    y = np.array(label)
    df_selisih = pd.DataFrame(X, columns=NAMA_FITUR)
    df_selisih.insert(0, "label", y)
    df_selisih.insert(0, "jenis", [x[2] for x in info])
    df_selisih.insert(0, "file", [x[1] for x in info])
    df_selisih.insert(0, "orang", [x[0] for x in info])
    df_selisih.to_csv(FOLDER_OUTPUT / "selisih.csv", index=False)
    print(f"{len(referensi)} profil referensi ({JUMLAH_REFERENSI} citra asli per orang)")
    print(f"{len(X)} vektor selisih: {(y == 0).sum()} asli, {(y == 1).sum()} palsu "
          f"-> output/selisih.csv")

    # ------------------------------------------------------------------
    judul("4. PEMBAGIAN DATA LATIH DAN UJI")
    idx = np.arange(len(X))
    idx_latih, idx_uji = train_test_split(idx, test_size=PROPORSI_UJI, stratify=y,
                                          random_state=SEED)
    X_latih, y_latih = X[idx_latih], y[idx_latih]
    X_uji, y_uji = X[idx_uji], y[idx_uji]
    print(f"Data latih: {len(X_latih)} | Data uji: {len(X_uji)}")

    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=SEED)
    akurasi_dasar = cross_val_score(KNeighborsClassifier(n_neighbors=5),
                                    X_latih, y_latih, cv=cv).mean()
    print(f"Pembanding tanpa GA (25 fitur, K=5) akurasi CV = {akurasi_dasar:.4f}")

    # ------------------------------------------------------------------
    judul("5. ALGORITMA GENETIKA (SELEKSI FITUR + NILAI K)")
    ga = GAKNN(X_latih, y_latih, seed=SEED)
    terbaik, riwayat = ga.jalankan()
    mask, k = GAKNN.dekode(terbaik)
    _, akurasi_cv = ga.evaluasi(terbaik)
    fitur_terpilih = [n for n, m in zip(NAMA_FITUR, mask) if m]

    print(f"\nHasil GA: K = {k}, {mask.sum()} fitur, akurasi CV = {akurasi_cv:.4f}")
    print("Fitur terpilih:", ", ".join(fitur_terpilih))
    print("Fitur dibuang :", ", ".join(n for n, m in zip(NAMA_FITUR, mask) if not m))

    with open(FOLDER_OUTPUT / "hasil_ga.json", "w", encoding="utf-8") as f:
        json.dump({"k": k, "akurasi_cv": akurasi_cv, "akurasi_tanpa_ga": akurasi_dasar,
                   "fitur_terpilih": fitur_terpilih, "riwayat": riwayat}, f, indent=2)

    gen = [r["generasi"] for r in riwayat]
    plt.figure(figsize=(8, 4.5))
    plt.plot(gen, [r["akurasi_terbaik"] for r in riwayat], label="Akurasi terbaik", linewidth=2)
    plt.plot(gen, [r["fitness_rata2"] for r in riwayat], label="Fitness rata-rata populasi",
             linestyle="--")
    plt.axhline(akurasi_dasar, color="gray", linestyle=":", label="Tanpa GA (25 fitur, K=5)")
    plt.xlabel("Generasi")
    plt.ylabel("Nilai")
    plt.title("Perkembangan algoritma genetika")
    plt.legend()
    plt.grid(alpha=0.3)
    plt.tight_layout()
    plt.savefig(FOLDER_OUTPUT / "grafik_ga.png", dpi=150)
    plt.close()

    # ------------------------------------------------------------------
    judul("6. EVALUASI KNN PADA DATA UJI")
    knn = KNeighborsClassifier(n_neighbors=k).fit(X_latih[:, mask], y_latih)
    prediksi = knn.predict(X_uji[:, mask])
    print(f"Akurasi uji: {accuracy_score(y_uji, prediksi):.4f}\n")
    print(classification_report(y_uji, prediksi, target_names=["asli", "palsu"],
                                zero_division=0))

    cm = confusion_matrix(y_uji, prediksi, labels=[LABEL_ASLI, LABEL_PALSU])
    ConfusionMatrixDisplay(cm, display_labels=["asli", "palsu"]).plot(cmap="Blues")
    plt.title(f"Confusion matrix KNN (K={k})")
    plt.tight_layout()
    plt.savefig(FOLDER_OUTPUT / "confusion_matrix.png", dpi=150)
    plt.close()

    # ------------------------------------------------------------------
    judul("7. LOGIKA FUZZY PADA DATA UJI")
    n_terpilih = int(mask.sum())
    jarak_latih = np.linalg.norm(X_latih[:, mask], axis=1) / np.sqrt(n_terpilih)
    skala_jarak = float(np.percentile(jarak_latih, 95))

    kolom_asli = list(knn.classes_).index(LABEL_ASLI)
    vote_asli = knn.predict_proba(X_uji[:, mask])[:, kolom_asli]
    jarak_uji = np.linalg.norm(X_uji[:, mask], axis=1) / np.sqrt(n_terpilih) / skala_jarak

    hasil = []
    for j, i in enumerate(idx_uji):
        skor = hitung_kecurigaan(vote_asli[j], jarak_uji[j])
        hasil.append({
            "orang": info[i][0], "file": info[i][1], "label_asli": info[i][2],
            "prediksi_knn": "asli" if prediksi[j] == LABEL_ASLI else "palsu",
            "vote_asli": round(float(vote_asli[j]), 3),
            "jarak": round(float(min(jarak_uji[j], 1.0)), 3),
            "skor_kecurigaan": round(skor, 2),
            "keputusan": keputusan(skor),
        })
    df_hasil = pd.DataFrame(hasil)
    df_hasil.to_csv(FOLDER_OUTPUT / "hasil_uji.csv", index=False)
    print(df_hasil.to_string(index=False))
    print("\nRekap keputusan fuzzy:")
    print(pd.crosstab(df_hasil.label_asli, df_hasil.keputusan))
    simpan_grafik_keanggotaan(FOLDER_OUTPUT / "grafik_fuzzy.png")

    # ------------------------------------------------------------------
    judul("8. SIMPAN MODEL")
    model = {"scaler": scaler, "mask": mask, "k": k, "knn": knn,
             "referensi": referensi, "skala_jarak": skala_jarak,
             "nama_fitur": NAMA_FITUR}
    with open(FOLDER_OUTPUT / "model.pkl", "wb") as f:
        pickle.dump(model, f)
    print("Model disimpan -> output/model.pkl")
    print("\nSelesai! Semua hasil ada di folder 'output'.")


if __name__ == "__main__":
    main()
