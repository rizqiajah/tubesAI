# tubesAI
Sistem Verifikasi Keaslian Tanda Tangan Offline Berbasis Citra Menggunakan K-Nearest Neighbor dan Logika Fuzzy dengan Optimasi Algoritma Genetika

## Aplikasi web (scan & cek tanda tangan)

```
pip install -r requirements.txt
python latih.py      # sekali saja, membuat output/model.pkl
python app.py        # browser terbuka otomatis di http://localhost:5000
```

> Selalu jalankan `python app.py` dulu. Halaman web butuh server Flask ini;
> membuka `templates/index.html` langsung / lewat Live Server hanya bisa
> jika `app.py` sedang berjalan.

Cara pakai:
1. Contoh tanda tangan asli, pilih salah satu:
   - **Pilih orang dari dataset** (mis. `orang_07`): memakai profil referensi hasil pelatihan, sama seperti `verifikasi.py`.
   - **Unggah / scan milik saya**: 3–10 contoh tanda tangan asli (disarankan 5).
2. Tanda tangan yang diperiksa: **pilih dari dataset**, unggah gambar, atau scan dengan kamera.
3. Klik **Periksa Tanda Tangan** → hasil TERIMA / PERIKSA MANUAL / TOLAK.
   Jika orang dan gambar sama-sama dari dataset, ditampilkan juga label sebenarnya
   dan apakah keputusan sistem benar.
4. Setiap pemeriksaan dan foto yang diunggah disimpan di database SQLite
   `data/tanda_tangan.db` dan tampil di bagian **Riwayat** (bisa dihapus).

Dari HP: sambungkan ke Wi-Fi yang sama, lalu buka `http://<IP-laptop>:5000`.

| File | Isi |
|---|---|
| `app.py` | Server Flask (API verifikasi, dataset, riwayat) |
| `database.py` | Penyimpanan SQLite: tabel `verifikasi` dan `foto` (BLOB) |
| `templates/index.html` | Tampilan web |
