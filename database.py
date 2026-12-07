"""
database.py
Penyimpanan data website (SQLite). File database: data/cekttd.db (dibuat otomatis).
Gambar disimpan sebagai file di data/rujukan/ dan data/uji/, database hanya menyimpan path-nya.

Tabel profil     : satu orang = rata-rata fitur ternormalisasi dari 5 TTD aslinya
Tabel rujukan    : TTD asli pembentuk profil (gambar hasil scan, foto asli, fitur)
Tabel riwayat    : satu baris per pengecekan (keputusan, skor, label kebenaran, gambar uji)
Tabel pengaturan : pengaturan sederhana (mis. simpan gambar uji atau tidak)
"""

import sqlite3
from datetime import datetime
from pathlib import Path

FOLDER_DATA = Path(__file__).resolve().parent / "data"
PATH_DB = FOLDER_DATA / "cekttd.db"

PENGATURAN_AWAL = {"simpan_uji": "1"}

SKEMA = """
CREATE TABLE IF NOT EXISTS profil(
  id              INTEGER PRIMARY KEY AUTOINCREMENT,
  nama            TEXT NOT NULL,
  keterangan      TEXT,
  sumber          TEXT NOT NULL DEFAULT 'daftar',   -- daftar | cedar
  pemilik_dataset TEXT,                             -- mis. orang_07, jika semua rujukan dari dataset/
  vektor          TEXT NOT NULL,                    -- JSON 25 fitur ternormalisasi (rata-rata rujukan)
  konsistensi     REAL,
  dibuat          TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS rujukan(
  id          INTEGER PRIMARY KEY AUTOINCREMENT,
  profil_id   INTEGER NOT NULL REFERENCES profil(id) ON DELETE CASCADE,
  urutan      INTEGER NOT NULL,
  berkas      TEXT NOT NULL,     -- hasil scan 300x150 (data/rujukan/<id>/ref_N.png)
  berkas_asli TEXT,              -- foto/gambar asli yang diunggah (jika ada)
  sumber      TEXT,              -- path dataset (orang_XX/asli/NN.png) atau nama file unggahan
  fitur       TEXT NOT NULL);    -- JSON 25 fitur ternormalisasi

CREATE TABLE IF NOT EXISTS riwayat(
  id             INTEGER PRIMARY KEY AUTOINCREMENT,
  profil_id      INTEGER REFERENCES profil(id) ON DELETE SET NULL,
  nama_profil    TEXT,
  jenis          TEXT NOT NULL DEFAULT 'cek',      -- cek (pakai profil) | bandingkan (tanpa profil)
  waktu          TEXT NOT NULL,
  vote_asli      REAL,
  jarak          REAL,
  skor           REAL,
  keputusan      TEXT,
  detik          REAL,
  berkas         TEXT,           -- hasil scan TTD uji (jika disimpan)
  berkas_asli    TEXT,           -- foto/gambar asli TTD uji (jika disimpan, bukan dari dataset)
  sumber_uji     TEXT,           -- path dataset atau nama file unggahan
  label          TEXT,           -- kebenaran: asli | palsu | NULL
  label_otomatis INTEGER NOT NULL DEFAULT 0);      -- 1 = label diisi otomatis dari dataset/

CREATE TABLE IF NOT EXISTS pengaturan(kunci TEXT PRIMARY KEY, nilai TEXT NOT NULL);
"""


def buka():
    """Koneksi baru ke database (foreign key aktif, baris bisa diakses seperti dict)."""
    con = sqlite3.connect(PATH_DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def inisialisasi():
    """Membuat folder data/, tabel, dan pengaturan awal (aman dipanggil berkali-kali)."""
    (FOLDER_DATA / "rujukan").mkdir(parents=True, exist_ok=True)
    (FOLDER_DATA / "uji").mkdir(parents=True, exist_ok=True)
    con = buka()
    try:
        with con:
            con.executescript(SKEMA)
            for k, v in PENGATURAN_AWAL.items():
                con.execute("INSERT OR IGNORE INTO pengaturan VALUES (?, ?)", (k, v))
    finally:
        con.close()


def sekarang():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def baca_pengaturan(con):
    baris = con.execute("SELECT kunci, nilai FROM pengaturan").fetchall()
    p = {**PENGATURAN_AWAL, **{b["kunci"]: b["nilai"] for b in baris}}
    return {"simpan_uji": p["simpan_uji"] == "1"}


def ubah_pengaturan(con, simpan_uji):
    con.execute("INSERT OR REPLACE INTO pengaturan VALUES ('simpan_uji', ?)",
                ("1" if simpan_uji else "0",))
    con.commit()


# ------------------------------------------------------------------ kata sandi Database & Riwayat
# Yang disimpan hanya HASH kata sandi (werkzeug: pbkdf2/scrypt + salt), bukan kata sandinya.
# Kata sandi dibuat lewat terminal server:  python database.py buat-sandi
KUNCI_SANDI = "sandi_database"
PANJANG_MIN_SANDI = 6


def ambil_hash_sandi(con):
    b = con.execute("SELECT nilai FROM pengaturan WHERE kunci=?", (KUNCI_SANDI,)).fetchone()
    return b["nilai"] if b else None


def simpan_hash_sandi(con, hash_sandi):
    con.execute("INSERT OR REPLACE INTO pengaturan VALUES (?, ?)", (KUNCI_SANDI, hash_sandi))
    con.commit()


def ambil_hash_sandi_saja():
    """Seperti ambil_hash_sandi, tetapi membuka koneksi sendiri (untuk dipakai di luar request)."""
    con = buka()
    try:
        return ambil_hash_sandi(con)
    finally:
        con.close()


def buat_sandi_terminal():
    """Membuat / mengganti kata sandi dari terminal (input tidak terlihat saat diketik)."""
    from getpass import getpass
    from werkzeug.security import generate_password_hash
    sandi = getpass(f"Kata sandi baru (min. {PANJANG_MIN_SANDI} karakter): ")
    if len(sandi) < PANJANG_MIN_SANDI:
        print(f"Gagal: kata sandi minimal {PANJANG_MIN_SANDI} karakter.")
        return False
    if getpass("Ulangi kata sandi: ") != sandi:
        print("Gagal: kata sandi yang diulang tidak sama.")
        return False
    con = buka()
    try:
        simpan_hash_sandi(con, generate_password_hash(sandi))
    finally:
        con.close()
    print("Kata sandi disimpan. Buka menu Database atau Riwayat lalu masukkan kata sandi ini.")
    return True


def hapus_sandi():
    """Menghapus kata sandi. Setelah itu Database & Riwayat terkunci sampai dibuat yang baru."""
    con = buka()
    try:
        with con:
            n = con.execute("DELETE FROM pengaturan WHERE kunci=?", (KUNCI_SANDI,)).rowcount
    finally:
        con.close()
    return n > 0


def kunci_rahasia():
    """Kunci acak untuk menandatangani cookie sesi login. Dibuat sekali, disimpan di data/."""
    path = FOLDER_DATA / "kunci_rahasia.bin"
    if not path.exists():
        import secrets
        FOLDER_DATA.mkdir(parents=True, exist_ok=True)
        path.write_bytes(secrets.token_bytes(32))
    return path.read_bytes()


if __name__ == "__main__":
    # Buat / ganti kata sandi (juga jika lupa):  python database.py buat-sandi
    # Hapus kata sandi:                           python database.py reset-sandi
    import sys
    inisialisasi()
    if sys.argv[1:] == ["buat-sandi"]:
        sys.exit(0 if buat_sandi_terminal() else 1)
    elif sys.argv[1:] == ["reset-sandi"]:
        print("Kata sandi dihapus. Buat yang baru dengan: python database.py buat-sandi"
              if hapus_sandi() else "Belum ada kata sandi yang tersimpan.")
    else:
        print("Pemakaian: python database.py buat-sandi   (buat / ganti kata sandi Database & Riwayat)")
        print("           python database.py reset-sandi  (hapus kata sandi)")
