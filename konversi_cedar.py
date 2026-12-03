# konversi_cedar.py
# Mengubah file parquet CEDAR (Hugging Face) menjadi struktur folder:
#   dataset/orang_XX/asli/NN.png  dan  dataset/orang_XX/palsu/NN.png
# Pemakaian: python konversi_cedar.py <path_file_parquet>
# Butuh: pip install pandas pyarrow pillow

import io
import os
import random
import sys
from collections import defaultdict

import pyarrow.parquet as pq
from PIL import Image

# ===== Pengaturan =====
JUMLAH_ORANG = 10      # berapa orang yang diambil dari 55
ASLI_PER_ORANG = 10    # jumlah tanda tangan asli per orang
PALSU_PER_ORANG = 5    # jumlah tanda tangan palsu per orang
SEED = 42              # supaya pemilihan acak selalu sama
# ======================

path_parquet = sys.argv[1]
folder_output = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dataset")
random.seed(SEED)

tabel = pq.read_table(path_parquet, columns=["label", "individual"]).to_pydict()

# label 0 = asli (original), 1 = palsu (forgeries)
kelompok = defaultdict(lambda: {"asli": [], "palsu": []})
for i, (label, orang) in enumerate(zip(tabel["label"], tabel["individual"])):
    kelompok[orang]["asli" if label == 0 else "palsu"].append(i)

orang_terpilih = sorted(random.sample(sorted(kelompok), JUMLAH_ORANG))
print("Orang terpilih (ID CEDAR):", orang_terpilih)

# Tentukan indeks baris yang akan diambil
rencana = {}
for orang in orang_terpilih:
    for jenis, jumlah in [("asli", ASLI_PER_ORANG), ("palsu", PALSU_PER_ORANG)]:
        for n, idx in enumerate(sorted(random.sample(kelompok[orang][jenis], jumlah)), start=1):
            rencana[idx] = (orang, jenis, n)

# Baca citra per row group supaya hemat memori
pf = pq.ParquetFile(path_parquet)
offset, total = 0, 0
for rg in range(pf.num_row_groups):
    kolom_citra = pf.read_row_group(rg, columns=["image"]).column("image").to_pylist()
    for j, data in enumerate(kolom_citra):
        idx = offset + j
        if idx in rencana:
            orang, jenis, n = rencana[idx]
            folder = os.path.join(folder_output, f"orang_{orang:02d}", jenis)
            os.makedirs(folder, exist_ok=True)
            Image.open(io.BytesIO(data["bytes"])).save(os.path.join(folder, f"{n:02d}.png"))
            total += 1
    offset += len(kolom_citra)

print(f"Selesai! {total} citra disimpan di {folder_output}")
