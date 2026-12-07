"""
database.py
Penyimpanan foto tanda tangan yang diunggah dan hasil verifikasinya (SQLite).

File database: data/tanda_tangan.db  (dibuat otomatis)

Tabel verifikasi : satu baris per pemeriksaan (keputusan, skor, dll.)
Tabel foto       : foto yang diunggah (disimpan sebagai BLOB), terhubung ke verifikasi
"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

PATH_DB = Path(__file__).resolve().parent / "data" / "tanda_tangan.db"

SKEMA = """
CREATE TABLE IF NOT EXISTS verifikasi (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    waktu            TEXT    NOT NULL,
    mode_referensi   TEXT    NOT NULL CHECK (mode_referensi IN ('dataset', 'unggah')),
    orang            TEXT,               -- orang dari dataset (mode dataset)
    uji_dataset      TEXT,               -- path gambar uji jika dipilih dari dataset
    keputusan        TEXT    NOT NULL,
    skor             REAL    NOT NULL,
    vote_asli        REAL    NOT NULL,
    jarak            REAL    NOT NULL,
    label_sebenarnya TEXT
);

CREATE TABLE IF NOT EXISTS foto (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    verifikasi_id  INTEGER NOT NULL REFERENCES verifikasi(id) ON DELETE CASCADE,
    peran          TEXT    NOT NULL CHECK (peran IN ('referensi', 'uji')),
    nama_file      TEXT    NOT NULL,
    tipe           TEXT    NOT NULL,     -- MIME type, mis. image/png
    ukuran         INTEGER NOT NULL,     -- byte
    isi            BLOB    NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_foto_verifikasi ON foto(verifikasi_id);
"""


@contextmanager
def koneksi():
    """Membuka koneksi, commit jika sukses (rollback jika error), lalu selalu ditutup."""
    PATH_DB.parent.mkdir(exist_ok=True)
    con = sqlite3.connect(PATH_DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        with con:
            yield con
    finally:
        con.close()


def inisialisasi():
    with koneksi() as con:
        con.executescript(SKEMA)


def simpan_verifikasi(hasil, foto):
    """
    hasil : dict berisi mode_referensi, orang, uji_dataset, keputusan, skor,
            vote_asli, jarak, label_sebenarnya
    foto  : list of (peran, nama_file, tipe, isi_bytes)
    Mengembalikan id verifikasi yang baru.
    """
    with koneksi() as con:
        cur = con.execute(
            """INSERT INTO verifikasi (waktu, mode_referensi, orang, uji_dataset, keputusan,
                                       skor, vote_asli, jarak, label_sebenarnya)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (datetime.now().isoformat(timespec="seconds"), hasil["mode_referensi"],
             hasil.get("orang"), hasil.get("uji_dataset"), hasil["keputusan"], hasil["skor"],
             hasil["vote_asli"], hasil["jarak"], hasil.get("label_sebenarnya")),
        )
        vid = cur.lastrowid
        con.executemany(
            "INSERT INTO foto (verifikasi_id, peran, nama_file, tipe, ukuran, isi) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(vid, peran, nama, tipe, len(isi), isi) for peran, nama, tipe, isi in foto],
        )
    return vid


def daftar_riwayat(batas=30):
    """Riwayat verifikasi terbaru beserta daftar foto (tanpa isi BLOB)."""
    with koneksi() as con:
        baris = con.execute(
            "SELECT * FROM verifikasi ORDER BY id DESC LIMIT ?", (batas,)).fetchall()
        hasil = []
        for b in baris:
            item = dict(b)
            item["foto"] = [dict(f) for f in con.execute(
                "SELECT id, peran, nama_file, ukuran FROM foto WHERE verifikasi_id = ? "
                "ORDER BY peran DESC, id", (b["id"],))]
            hasil.append(item)
    return hasil


def ambil_foto(foto_id):
    """Mengembalikan (tipe, isi) atau None."""
    with koneksi() as con:
        b = con.execute("SELECT tipe, isi FROM foto WHERE id = ?", (foto_id,)).fetchone()
    return (b["tipe"], b["isi"]) if b else None


def hapus_verifikasi(vid):
    """Menghapus satu verifikasi beserta fotonya. True jika ada yang dihapus."""
    with koneksi() as con:
        return con.execute("DELETE FROM verifikasi WHERE id = ?", (vid,)).rowcount > 0
