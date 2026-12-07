"""
ga_knn.py
Algoritma genetika untuk memilih fitur dan nilai K terbaik bagi KNN.

Kromosom = [bit fitur ke-1, ..., bit fitur ke-n, indeks K]
  bit 1 = fitur dipakai, 0 = fitur dibuang
  indeks K menunjuk ke PILIHAN_K
Fitness  = akurasi 5-fold cross validation - penalti kecil per fitur
"""

import numpy as np
from sklearn.model_selection import StratifiedKFold, cross_val_score
from sklearn.neighbors import KNeighborsClassifier

PILIHAN_K = [1, 3, 5, 7, 9, 11, 13, 15]


class GAKNN:
    def __init__(self, X, y, ukuran_populasi=20, jumlah_generasi=40,
                 peluang_crossover=0.8, peluang_mutasi=0.05, jumlah_elit=2,
                 ukuran_turnamen=3, penalti_fitur=0.002, seed=42):
        self.X = np.asarray(X)
        self.y = np.asarray(y)
        self.n_fitur = self.X.shape[1]
        self.ukuran_populasi = ukuran_populasi
        self.jumlah_generasi = jumlah_generasi
        self.peluang_crossover = peluang_crossover
        self.peluang_mutasi = peluang_mutasi
        self.jumlah_elit = jumlah_elit
        self.ukuran_turnamen = ukuran_turnamen
        self.penalti_fitur = penalti_fitur
        self.rng = np.random.default_rng(seed)
        self.cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=seed)
        self._cache = {}  # supaya kromosom yang sama tidak dihitung ulang

    # ---------- representasi ----------
    def kromosom_acak(self):
        kromosom = np.zeros(self.n_fitur + 1, dtype=int)
        kromosom[:-1] = self.rng.integers(0, 2, self.n_fitur)
        if kromosom[:-1].sum() == 0:
            kromosom[self.rng.integers(self.n_fitur)] = 1
        kromosom[-1] = self.rng.integers(len(PILIHAN_K))
        return kromosom

    @staticmethod
    def dekode(kromosom):
        mask = kromosom[:-1].astype(bool)
        k = PILIHAN_K[kromosom[-1]]
        return mask, k

    # ---------- fitness ----------
    def evaluasi(self, kromosom):
        """Mengembalikan (fitness, akurasi_cv)."""
        kunci = tuple(kromosom)
        if kunci in self._cache:
            return self._cache[kunci]
        mask, k = self.dekode(kromosom)
        if not mask.any():
            hasil = (0.0, 0.0)
        else:
            knn = KNeighborsClassifier(n_neighbors=k)
            akurasi = cross_val_score(knn, self.X[:, mask], self.y, cv=self.cv).mean()
            hasil = (akurasi - self.penalti_fitur * mask.sum(), akurasi)
        self._cache[kunci] = hasil
        return hasil

    # ---------- operator genetika ----------
    def seleksi_turnamen(self, populasi, nilai_fitness):
        peserta = self.rng.choice(len(populasi), self.ukuran_turnamen, replace=False)
        pemenang = peserta[np.argmax(nilai_fitness[peserta])]
        return populasi[pemenang].copy()

    def crossover(self, induk1, induk2):
        if self.rng.random() > self.peluang_crossover:
            return induk1.copy(), induk2.copy()
        titik = self.rng.integers(1, len(induk1))  # crossover satu titik
        anak1 = np.concatenate([induk1[:titik], induk2[titik:]])
        anak2 = np.concatenate([induk2[:titik], induk1[titik:]])
        return anak1, anak2

    def mutasi(self, kromosom):
        for i in range(self.n_fitur):
            if self.rng.random() < self.peluang_mutasi:
                kromosom[i] = 1 - kromosom[i]          # balik bit
        if self.rng.random() < self.peluang_mutasi * 2:
            kromosom[-1] = self.rng.integers(len(PILIHAN_K))  # ganti K
        if kromosom[:-1].sum() == 0:
            kromosom[self.rng.integers(self.n_fitur)] = 1
        return kromosom

    # ---------- proses utama ----------
    def jalankan(self, tampilkan=True):
        populasi = [self.kromosom_acak() for _ in range(self.ukuran_populasi)]
        riwayat = []
        terbaik, fitness_terbaik = None, -np.inf

        for generasi in range(1, self.jumlah_generasi + 1):
            hasil = [self.evaluasi(k) for k in populasi]
            nilai_fitness = np.array([h[0] for h in hasil])
            akurasi = np.array([h[1] for h in hasil])

            i_best = int(np.argmax(nilai_fitness))
            if nilai_fitness[i_best] > fitness_terbaik:
                fitness_terbaik = nilai_fitness[i_best]
                terbaik = populasi[i_best].copy()

            mask, k = self.dekode(populasi[i_best])
            riwayat.append({
                "generasi": generasi,
                "fitness_terbaik": float(nilai_fitness[i_best]),
                "akurasi_terbaik": float(akurasi[i_best]),
                "fitness_rata2": float(nilai_fitness.mean()),
                "jumlah_fitur": int(mask.sum()),
                "k": k,
            })
            if tampilkan:
                print(f"Generasi {generasi:3d} | akurasi terbaik = {akurasi[i_best]:.4f} "
                      f"| fitur = {mask.sum():2d} | K = {k:2d} "
                      f"| fitness rata-rata = {nilai_fitness.mean():.4f}")

            # Elitisme: kromosom terbaik langsung lolos ke generasi berikutnya
            urutan = np.argsort(nilai_fitness)[::-1]
            populasi_baru = [populasi[i].copy() for i in urutan[:self.jumlah_elit]]

            while len(populasi_baru) < self.ukuran_populasi:
                induk1 = self.seleksi_turnamen(populasi, nilai_fitness)
                induk2 = self.seleksi_turnamen(populasi, nilai_fitness)
                anak1, anak2 = self.crossover(induk1, induk2)
                populasi_baru.append(self.mutasi(anak1))
                if len(populasi_baru) < self.ukuran_populasi:
                    populasi_baru.append(self.mutasi(anak2))
            populasi = populasi_baru

        return terbaik, riwayat
