# tubesAI
Sistem Verifikasi Keaslian Tanda Tangan Offline Berbasis Citra Menggunakan K-Nearest Neighbor dan Logika Fuzzy dengan Optimasi Algoritma Genetika

```
Citra -> preprocessing -> 25 fitur -> normalisasi min-max
      -> selisih |fitur uji - profil orang yang diklaim|
      -> KNN (fitur & K hasil GA) -> vote_asli + jarak
      -> fuzzy Mamdani -> skor kecurigaan 0-100 -> TERIMA / PERIKSA MANUAL / TOLAK
```

## Aplikasi web CekTTD

```
pip install -r requirements.txt
python latih.py                # sekali saja, membuat output/model.pkl
python database.py buat-sandi  # sekali saja, kata sandi menu Database & Riwayat
python app.py                  # browser terbuka otomatis di http://localhost:5000
```

Di Windows bisa juga klik dua kali `jalankan.bat`. Dari HP (Wi-Fi sama): buka `http://<IP-laptop>:5000`.
Supaya bisa dibuka dari mana saja tanpa laptop menyala: lihat **[PANDUAN_HOSTING.md](PANDUAN_HOSTING.md)** (PythonAnywhere).

| Menu | Fungsi |
|---|---|
| Daftarkan TTD | Nama + 5 TTD asli (unggah, seret-lepas, Ctrl+V, kamera, kolom tanda tangan langsung, atau **pilih dari dataset**). Profil = rata-rata 25 fitur ternormalisasi. Model tidak dilatih ulang (writer-independent). |
| Cek Keaslian | Pilih profil → masukkan TTD → TERIMA / PERIKSA MANUAL / TOLAK beserta semua langkah: perbandingan visual (TTD ditumpuk dengan TTD asli paling mirip), vektor selisih, KNN (contoh hitung jarak, K tetangga terdekat beserta asal datanya, voting), fuzzifikasi, 9 aturan, grafik centroid. |
| Bandingkan | Tanpa profil: 1–10 TTD rujukan lawan 1 TTD yang dicek. |
| Database | **Dikunci kata sandi.** Daftar profil + konsistensi TTD asli. Tombol **Impor 10 profil contoh CEDAR** (5 citra referensi yang sama dengan `latih.py`). |
| Riwayat | **Dikunci kata sandi.** Semua pengecekan + label kebenaran. Label terisi otomatis jika profil dan TTD uji sama-sama dari `dataset/`. |
| Evaluasi | FAR, FRR, porsi PERIKSA MANUAL, matriks 2×3, kurva FAR/FRR. |
| Model | K dan fitur pilihan GA, akurasi CV, grafik `output/`, hasil data uji per sampel. |
| Cara Kerja | Penjelasan setiap tahap. |

Kata sandi Database & Riwayat:
- Dibuat sekali lewat terminal di komputer server: `python database.py buat-sandi` (min. 6 karakter).
  Tidak bisa dibuat dari halaman web. Lupa kata sandi: jalankan perintah yang sama lagi.
- Melihat/mengimpor/menghapus profil dan melihat/menghapus riwayat butuh kata sandi. Cek Keaslian, Bandingkan,
  dan Daftarkan tetap terbuka; pengunjung hanya bisa memberi label pada hasil cek miliknya sendiri.
- Yang disimpan hanya hash kata sandi (di `data/cekttd.db`).

Catatan:
- Gambar yang isinya sama persis dengan file di `dataset/` diproses apa adanya, jadi hasilnya identik dengan
  `verifikasi.py` (contoh: profil CEDAR `orang_16` + `dataset/orang_16/palsu/01.png` → skor 84,5, TOLAK).
  Foto kamera / kolom tulis dibersihkan dulu dari bayangan sebelum diproses.
- Jangan menguji dengan citra referensi profil itu sendiri; website memberi peringatan jika itu terjadi.
- Semua data website tersimpan lokal di `data/` (database `data/cekttd.db` + gambar). Folder ini ada di `.gitignore`;
  tanda tangan adalah data pribadi, jangan diunggah.
- Dataset: CEDAR Signature (Srihari dkk., University at Buffalo).

| File | Isi |
|---|---|
| `app.py` | Server Flask: halaman + API |
| `mesin_ki.py` | Mesin verifikasi: memakai `fitur.py`, `fuzzy_ttd.py`, `output/model.pkl` (langkahnya sama dengan `verifikasi.py`) |
| `database.py` | SQLite: tabel `profil`, `rujukan`, `riwayat`, `pengaturan` |
| `templates/`, `static/` | Tampilan (HTML, CSS, JS tanpa pustaka luar) |
| `PANDUAN_HOSTING.md`, `requirements-hosting.txt` | Cara memasang website di PythonAnywhere |
| `fitur.py`, `fuzzy_ttd.py`, `ga_knn.py`, `latih.py`, `verifikasi.py`, `konversi_cedar.py` | Pipeline KNN + fuzzy + GA |
