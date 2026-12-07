# Menjalankan website di PythonAnywhere (online tanpa laptop)

Website bisa dibuka dari mana saja (Wi-Fi lain, data seluler) di alamat
`https://<namaakun>.pythonanywhere.com`, tanpa laptop menyala. Akun gratis cukup.
Ganti `<namaakun>` di semua perintah dengan nama akun PythonAnywhere Anda.

Yang diunggah ke hosting: kode dari GitHub + `output/model.pkl` (13 KB, diunggah manual karena tidak ada di GitHub).
Folder `dataset/` **tidak** diunggah, jadi tombol "Pilih dari dataset" otomatis hilang.
"Impor 10 profil contoh CEDAR" tetap bisa (profil diambil dari `model.pkl`, tanpa gambar rujukan).

## 1. Daftar akun
Buka https://www.pythonanywhere.com, pilih akun **Beginner (gratis)**, lalu login.

## 2. Ambil kode dari GitHub
Menu **Consoles** -> **Bash**, lalu ketik:

```bash
git clone https://github.com/rizqiajah/tubesAI.git
cd tubesAI
python3.12 -c "import flask, numpy, cv2, sklearn; print('lengkap, sklearn', sklearn.__version__)"
```

Jika muncul `ModuleNotFoundError` atau versi sklearn di bawah 1.7, pasang yang kurang:

```bash
pip3.12 install --user --no-cache-dir -r requirements-hosting.txt
```

## 3. Unggah model
Menu **Files** -> buka folder `/home/<namaakun>/tubesAI/output/` -> **Upload a file** -> pilih `output/model.pkl`
dari laptop.

## 4. Buat kata sandi Database & Riwayat
Masih di console Bash:

```bash
cd ~/tubesAI
python3.12 database.py buat-sandi
```

Ketik kata sandi (tidak terlihat saat diketik, min. 6 karakter) lalu ulangi.

## 5. Buat web app
1. Menu **Web** -> **Add a new web app** -> **Next** -> **Manual configuration** -> **Python 3.12** -> **Next**.
2. Di bagian **Code**, klik link **WSGI configuration file**. Hapus seluruh isinya, ganti dengan:

   ```python
   import sys
   sys.path.insert(0, "/home/<namaakun>/tubesAI")
   from app import app as application
   ```

   Klik **Save**.
3. (Opsional, supaya lebih cepat) Bagian **Static files**: URL `/static/`, Directory `/home/<namaakun>/tubesAI/static`.
4. Bagian **Security**: nyalakan **Force HTTPS** (kamera ponsel hanya bisa dipakai lewat https).
5. Klik tombol hijau **Reload** di atas, lalu buka `https://<namaakun>.pythonanywhere.com`.

Jika halaman error, lihat **Error log** di tab Web.

## Memperbarui website setelah kode di GitHub berubah
```bash
cd ~/tubesAI && git pull
```
lalu tab **Web** -> **Reload**. Database, kata sandi, dan riwayat (folder `data/`) tidak hilang.

## Hal yang perlu diingat
- Akun gratis punya tanggal kedaluwarsa web app (terlihat di tab **Web**). Klik tombol perpanjang di sana sebelum
  tanggal itu, kalau tidak website berhenti.
- CPU akun gratis lambat; satu pengecekan bisa beberapa detik.
- Kuota disk akun gratis 512 MB. Gambar TTD yang diunggah pengguna tersimpan di `data/`. Matikan
  "Simpan gambar TTD yang dicek" di menu Riwayat jika ruang hampir penuh.
- Siapa pun yang tahu alamatnya bisa memakai Cek Keaslian, Bandingkan, dan Daftarkan. Database dan Riwayat
  butuh kata sandi. Tanda tangan adalah data pribadi: beri tahu pengguna bahwa tanda tangan yang diunggah disimpan di server.
- Lupa kata sandi: jalankan lagi `python3.12 database.py buat-sandi` di console.
