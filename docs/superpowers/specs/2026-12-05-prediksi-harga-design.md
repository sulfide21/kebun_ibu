# Garis prediksi model di grafik "Lonjakan pasar": rancangan

Tanggal: 5 Des 2026. Status: **rancangan, belum dibangun.** Fitur 2 di `docs/fitur-yang-perlu-dibuat.md`.

## 1. Maksud

Dosen mewajibkan model yang dilatih. Arahnya sudah dipilih 13 Okt: regresi harga per kg
(`docs/keputusan-data-science-2026-10-13.md`). Hasil model ditampilkan di grafik yang sudah ada,
supaya Ibu dan dosen bisa melihat seberapa dekat tebakan model dengan harga sebenarnya.

## 2. Yang diputuskan pengguna

| | Isi |
|---|---|
| Garis A | Garis yang sudah ada: tren naik-turun harga rata-rata, % dibanding hari pertama rentang. Tidak berubah. |
| Garis B | Harga tebakan model regresi, di grafik yang sama. |
| Tombol | Centang "Tampilkan prediksi model" untuk menyalakan/mematikan garis B. |
| Latih/uji | Model dibuat dulu. Pembagian latih/uji dan penilaian model **menyusul**. |
| Supabase | Data mulai 8 Nov untuk kedua pasar (`MULAI_SUPABASE`, commit 47a9e2f). |

## 3. Keputusan Claude (koreksi kalau salah)

1. **Garis B di tanggal yang sama dengan garis A, tidak lanjut ke hari depan.** Rencana
   menyebut "bukan peramalan" (`docs/rencana-data-science.md:17`), dan ramalan dari ±28 hari data
   yang naik-turun acak ±5% hampir pasti datar.
2. **Dasar garis B = hari pertama garis A** (rata-rata harga asli, bukan rata-rata tebakan).
   Jadi jarak kedua garis = seberapa meleset model.
3. **Centang mati saat halaman dibuka**, supaya tampilan sekarang tidak berubah untuk Ibu.
4. **Label garis B: "prediksi model (belum diuji)"** sampai latih/uji selesai.

## 4. Cara membangun (pendekatan)

| | Cara | Untung | Rugi | Status |
|---|---|---|---|---|
| 1 | Model dilatih di pipeline Python setiap `kirim_supabase.py` jalan; tebakan per produk per hari dikirim ke kolom baru | Ikut filter pasar/wilayah/rentang otomatis; model di Python (untuk laporan); jalan tiap hari | Pasang scikit-learn, 1 migrasi, kirim ulang semua tanggal | **usulan Claude, belum dipilih pengguna** |
| 2 | Dilatih di notebook, hasil dikirim manual | Mudah dijelaskan di laporan | Tidak ikut diperbarui harian | cadangan |
| 3 | Model dihitung di situs (TypeScript) | Tanpa migrasi | Model tidak di Python, lemah untuk penilaian | tidak disarankan |

Sisa dokumen ini menganggap **cara 1**.

## 5. Rancangan (cara 1)

### 5.1 Model (data-science)

- File baru `data-science/model_harga.py`. Ditambahkan `scikit-learn` ke `requirements.txt`.
- Masukan: tabel `baris` dari `dashboard_manalagi.hitung(con, MULAI_SUPABASE)`
  (satu baris per produk per hari).
- **Target:** `log(harga_per_kg)` (harga condong ke kanan; tebakan dikembalikan dengan `exp`).
- **Masukan model (usulan, sesuaikan dengan hasil eksplorasi pengguna):**
  - `sumber` (Blibli/Tokopedia), one-hot;
  - `provinsi_kode`, one-hot, kosong = kategori sendiri;
  - `berat_gram`;
  - `terjual_min` (kosong = 0, ditambah kolom penanda kosong);
  - `hari_ke` = selisih hari dari tanggal pertama (untuk tren).
- **Algoritma:** regresi linear Ridge (scikit-learn `Pipeline` + `ColumnTransformer`). Sederhana,
  koefisiennya bisa dijelaskan di laporan.
- Fungsi:
  - `latih(baris: pl.DataFrame) -> Pipeline`
  - `prediksi(model, baris: pl.DataFrame) -> pl.Series` (rupiah per kg, dibulatkan ke rupiah)
- Dilatih pada **semua** baris (latih/uji menyusul, lihat bagian 2).

### 5.2 Pengiriman (`kirim_supabase.py`)

- Setelah `hitung`, tambahkan kolom `harga_prediksi` ke `baris`, lalu masukkan ke `KOLOM_BARIS`.
- Model dilatih ulang setiap kirim, jadi tebakan tanggal lama ikut berubah dan **semua tanggal
  terkirim ulang setiap hari**. Dengan ukuran sekarang (735 baris) ini tidak masalah.
- Salinan terkirim lama belum punya kolom ini: kirim pertama memakai `--semua`.

### 5.3 Supabase

- Migrasi baru: `alter table public.pasar_manalagi add column if not exists harga_prediksi double precision;`
- RPC `ganti_pasar_manalagi` tidak perlu diubah: `jsonb_populate_recordset(null::public.pasar_manalagi, …)`
  mengikuti kolom tabel, dan kolom yang tidak dikirim terisi NULL.

### 5.4 Situs (`/admin/pasar`)

- `src/lib/pasarData.ts`: `KOLOM_PRODUK` ditambah `harga_prediksi`; tipe `Produk` dapat
  `harga_prediksi: number | null`.
- `src/lib/pasar.ts`: fungsi baru `ubahPrediksi(baris, tanggalTitik, satuan)`: rata-rata
  `harga_prediksi` per hari/bulan, dalam % terhadap **rata-rata harga asli** titik pertama
  (sama dengan dasar `ubahRataRata`). Baris tanpa prediksi tidak dihitung.
- `GrafikLonjakan.tsx`:
  - garis B putus-putus, warna lain dari garis A, tanpa titik besar;
  - centang "Tampilkan prediksi model" di atas grafik (state di browser, mati saat dibuka);
  - tooltip: "harga rata-rata" dan "prediksi model";
  - kalau semua `harga_prediksi` kosong: centang tidak tampil;
  - batas sumbu Y dihitung dari kedua garis bila garis B menyala.

## 6. Urutan rilis (supaya tidak ada yang rusak)

1. Pengguna menjalankan migrasi di produksi.
2. Push situs ke `main` (aman: kolom masih kosong, centang tidak tampil).
3. `kirim_supabase.py --semua --coba`, lalu kirim sungguhan setelah pengguna setuju.

## 7. Tes

- Python: `latih` + `prediksi` pada gudang kecil buatan (`tests/conftest.py`): panjang hasil sama
  dengan masukan, semua positif, produk dengan harga tetap ditebak dekat harganya; kolom
  `harga_prediksi` ada di data siap kirim.
- TypeScript: `ubahPrediksi` per hari, per bulan, titik pertama tanpa data, semua prediksi kosong.

## 8. Bukan bagian ini

- Ramalan hari ke depan.
- Pembagian latih/uji, angka penilaian (MAE, R²), penyetelan model: **tahap berikutnya**.
- Model per toko atau per produk.

## 9. Yang masih terbuka

1. Pengguna memilih cara 1, 2, atau 3 (bagian 4).
2. Masukan model (5.1) dicocokkan dengan hasil eksplorasi data pengguna.
3. Centang mati atau menyala saat halaman dibuka (usulan: mati).

Perkiraan cara 1: sekitar 3–4 jam termasuk tes, ditambah waktu migrasi dan kirim ulang.
