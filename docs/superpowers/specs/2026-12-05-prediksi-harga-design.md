# Garis prediksi model di grafik "Lonjakan pasar": rancangan

Tanggal: 5 Des 2026, dijawab 10 Des 2026. Status: **rancangan disetujui, dibangun mulai 10 Des.** Fitur 2 di `docs/fitur-yang-perlu-dibuat.md`.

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
| Cara | **Cara 1** (bagian 4), dipilih 5 Des. |
| Cuaca | Suhu dan curah hujan jadi **masukan tambahan model regresi**, bukan SARIMAX. SARIMAX ditolak karena data harga terlalu pendek (±28 hari). |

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
| 1 | Model dilatih di pipeline Python setiap `kirim_supabase.py` jalan; tebakan per produk per hari dikirim ke kolom baru | Ikut filter pasar/wilayah/rentang otomatis; model di Python (untuk laporan); jalan tiap hari | Pasang scikit-learn, 1 migrasi, kirim ulang semua tanggal | **dipilih pengguna 5 Des** |
| 2 | Dilatih di notebook, hasil dikirim manual | Mudah dijelaskan di laporan | Tidak ikut diperbarui harian | cadangan |
| 3 | Model dihitung di situs (TypeScript) | Tanpa migrasi | Model tidak di Python, lemah untuk penilaian | tidak disarankan |

Sisa dokumen ini menganggap **cara 1**.

## 5. Rancangan (cara 1)

### 5.1 Model (data-science)

- File baru `data-science/model_harga.py`. Ditambahkan `scikit-learn` ke `requirements.txt`.
- Masukan: tabel `baris` dari `dashboard_manalagi.hitung(con, MULAI_SUPABASE)`
  (satu baris per produk per hari).
- **Target:** `log(harga_per_kg)` (harga condong ke kanan; tebakan dikembalikan dengan `exp`).
- **Masukan model (8 usulan, disetujui pengguna 10 Des):**
  - `sumber` (Blibli/Tokopedia), one-hot;
  - `provinsi_kode`, one-hot, kosong = kategori sendiri;
  - `berat_gram`;
  - `terjual_min` (kosong = 0, ditambah kolom penanda kosong);
  - `hari_ke` = selisih hari dari tanggal pertama (untuk tren);
  - cuaca (bagian 5.2): `hujan_7h`, `hujan_30h`, `suhu_7h`.
- **Algoritma:** regresi linear Ridge (scikit-learn `Pipeline` + `ColumnTransformer`). Sederhana,
  koefisiennya bisa dijelaskan di laporan.
- Fungsi:
  - `latih(baris: pl.DataFrame) -> Pipeline`
  - `prediksi(model, baris: pl.DataFrame) -> pl.Series` (rupiah per kg, dibulatkan ke rupiah)
- Dilatih pada **semua** baris (latih/uji menyusul, lihat bagian 2).

### 5.2 Data cuaca

**Sumber: Open-Meteo Historical Weather API** (`https://archive-api.open-meteo.com/v1/archive`),
gratis, tanpa kunci API, data harian sejak 1940. Diuji 5 Des 2026: titik Pasuruan
(lat -7.65, lon 112.91), 8 Nov–5 Des → 28/28 hari terisi, suhu 30,2–31,3 °C, hujan 0–2,3 mm.
Pembanding yang tidak dipakai: NASA POWER (4 hari terakhir masih kosong, jeda ±1 minggu);
BMKG Data Online (unduh manual 1 bulan per kali, maks. 2 tahun terakhir).

- Variabel harian: `temperature_2m_mean`, `precipitation_sum`, `timezone=Asia/Jakarta`.
- **Lokasi: satu titik sentra mangga Jatim (Pasuruan), disetujui pengguna 10 Des.** Alasan: hujan
  memengaruhi panen di kebun, bukan di kota penjual; penjual di kota lain umumnya mengambil
  dari Jatim. Alternatif (cuaca per provinsi penjual) ada di bagian 9.
- **Masukan model, semuanya dari hari-hari SEBELUM tanggal harga** (efek hujan ke harga tertunda):
  - `hujan_7h` = jumlah hujan 7 hari sebelumnya (mm);
  - `hujan_30h` = jumlah hujan 30 hari sebelumnya (mm);
  - `suhu_7h` = rata-rata suhu 7 hari sebelumnya (°C).
- Cuaca diambil mulai 30 hari sebelum tanggal harga pertama (7 Okt untuk data mulai 8 Nov), jadi
  hari pertama pun punya nilai lengkap.
- Fungsi baru di `model_harga.py`:
  - `ambil_cuaca(mulai: date, akhir: date, get=requests.get) -> pl.DataFrame` (kolom: `tanggal`,
    `suhu`, `hujan`); `get` bisa diganti di tes, jadi tes tidak memanggil internet;
  - `fitur_cuaca(cuaca: pl.DataFrame) -> pl.DataFrame` (kolom: `tanggal`, `hujan_7h`,
    `hujan_30h`, `suhu_7h`).
- Hasil ambil disimpan di `data-science/warehouse/cuaca.parquet`. Kalau ambil gagal: pakai
  salinan terakhir. Kalau salinan juga tidak ada: `harga_prediksi` dikirim kosong dan pengiriman
  harga tetap jalan (garis B tidak tampil, situs tidak rusak).
- 1 permintaan per kirim, jauh di bawah batas pemakaian gratis Open-Meteo.
- Catatan untuk laporan: beberapa hari terakhir dari Open-Meteo bisa sedikit berubah setelah
  diperbarui; karena model dilatih ulang tiap hari, nilai terbaru selalu terpakai.

### 5.3 Pengiriman (`kirim_supabase.py`)

- Setelah `hitung`, tambahkan kolom `harga_prediksi` ke `baris`, lalu masukkan ke `KOLOM_BARIS`.
- Model dilatih ulang setiap kirim, jadi tebakan tanggal lama ikut berubah dan **semua tanggal
  terkirim ulang setiap hari**. Dengan ukuran sekarang (735 baris) ini tidak masalah.
- Salinan terkirim lama belum punya kolom ini: kirim pertama memakai `--semua`.

### 5.4 Supabase

- Migrasi baru: `alter table public.pasar_manalagi add column if not exists harga_prediksi double precision;`
- RPC `ganti_pasar_manalagi` tidak perlu diubah: `jsonb_populate_recordset(null::public.pasar_manalagi, …)`
  mengikuti kolom tabel, dan kolom yang tidak dikirim terisi NULL.

### 5.5 Situs (`/admin/pasar`)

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
- Cuaca: `ambil_cuaca` dengan `get` palsu (tanpa internet) membaca JSON Open-Meteo jadi tabel;
  `fitur_cuaca` menghitung `hujan_7h`/`hujan_30h`/`suhu_7h` hanya dari hari SEBELUM tanggal itu;
  ambil gagal → salinan terakhir dipakai; tanpa salinan → `harga_prediksi` kosong, kirim tetap jalan.
- TypeScript: `ubahPrediksi` per hari, per bulan, titik pertama tanpa data, semua prediksi kosong.

## 8. Bukan bagian ini

- Ramalan hari ke depan.
- Pembagian latih/uji, angka penilaian (MAE, R²), penyetelan model: **tahap berikutnya**.
- Model per toko atau per produk.
- SARIMAX / model deret waktu: ditolak 5 Des (data terlalu pendek); bisa ditinjau lagi setelah
  ±2–3 bulan data harga.

## 9. Jawaban pertanyaan terbuka (10 Des 2026)

1. Masukan model: **8 usulan di 5.1 dipakai apa adanya.** Yang tidak berguna dibuang setelah
   latih/uji.
2. Centang garis B: **mati saat halaman dibuka.**
3. Lokasi cuaca: **satu titik Pasuruan.**

Data saat dijawab: 33 hari (8 Nov–10 Des), sudah melewati batas tunggu 30 hari.

Perkiraan: sekitar 4–5 jam termasuk tes (3–4 jam model + situs, ±1 jam cuaca), ditambah waktu
migrasi dan kirim ulang.

## 10. Rujukan (untuk laporan)

Dicatat 10 Des atas pilihan pengguna (opsi B: bangun sambil mencatat rujukan). Belum ada jurnal
yang meneliti pengaruh cuaca ke **harga mangga**; rujukan 2 dipakai sebagai dasar memakai cuaca
sebagai masukan regresi harga, bukan sebagai pembanding hasil.

1. **Regresi harga buah di toko online dari ciri produk dan toko (dasar 5.1).**
   Wang, H. H., Han, X., Jiang, Y., & Wu, G. (2022). Revealed consumers' preferences for fresh
   produce attributes in Chinese online markets: A case of domestic and imported apples.
   *PLoS ONE*, 17(6), e0270257. https://doi.org/10.1371/journal.pone.0270257
   - Regresi harga hedonik; target harga apel per kg (yuan/kg) di JD.com; masukan: asal daerah,
     varietas, ukuran, label, skor toko/layanan/pengiriman, ulasan, penanda dua mingguan.
   - 8.200 baris, 26 Nov–31 Des 2018 (±5 minggu); mirip ukuran dan lama data kita.
   - Kemiripan: asal daerah ↔ `provinsi_kode`; ciri toko ↔ `sumber`; penanda waktu ↔ `hari_ke`.
2. **Cuaca sebagai masukan regresi harga pangan, dengan jeda waktu (dasar 5.2).**
   Singh, N., & Shandilya, L. K. (2025, 21 Mei). Impact of weather anomalies on vegetable prices
   in India. *RBI Bulletin*, Reserve Bank of India.
   https://rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23390
   - Regresi linear berganda; target perubahan bulanan indeks harga sayur; masukan: simpangan
     hujan dan suhu (diberi jeda 1–2 bulan), pasokan pasar.
   - Data bulanan Apr 2014–Mar 2024; R² 0,48; pengaruh rata-rata hujan ±1,24 dan suhu ±1,30
     poin persen.
   - Kemiripan: cuaca diambil dari waktu **sebelum** harga (`hujan_7h`, `hujan_30h`, `suhu_7h`).
3. **Algoritma Ridge (dasar 5.1).**
   Hoerl, A. E., & Kennard, R. W. (1970). Ridge regression: Biased estimation for nonorthogonal
   problems. *Technometrics*, 12(1), 55–67. https://doi.org/10.1080/00401706.1970.10488634
   - Dipakai karena masukan saling berkaitan (mis. `hujan_7h` dan `hujan_30h`, provinsi dan
     sumber); Ridge menahan koefisien supaya tidak melonjak.

## 11. Uji akurasi dan perubahan model (10 Des 2026)

**Cara uji (pilihan pengguna):** 70% latih / 20% uji / 10% uji akhir, **urut tanggal** (bukan acak,
supaya model tidak melihat hari depan). 33 hari: latih 8–30 Nov (623 baris), uji 1–7 Des (173),
uji akhir 8–10 Des (69). Data uji dipakai memilih `alpha` Ridge; uji akhir dipakai sekali, model
dilatih ulang di latih + uji. Akurasi = 100% − MAPE (rata-rata selisih persen per baris).

| Model | Uji (20%) | Uji akhir (10%) |
|---|---|---|
| 8 masukan awal (alpha 1) | 66,8% (R² 0,42) | 76,6% (R² 0,47; bias −11%) |
| **Opsi A + Duan (alpha 10)** | **94,0%** (R² 0,91; bias −1,9%) | **96,9%** (R² 0,995; bias 0,0%) |
| Pembanding: median harga latih | 55,4% | 55,0% |
| Pembanding: harga kemarin produk itu | 95,9% | 99,4% |

**Perubahan (pilihan pengguna "opsi A"):**
- Masukan tambahan: `nama_toko` (kategori, 40 toko) dan log `harga_sebelumnya` (harga produk itu
  pada kemunculan sebelumnya) + penanda `kemarin_kosong`. Total 10 masukan.
- Koreksi bias Duan (smearing, Duan 1983): tebakan × rata-rata exp(sisaan latih), karena
  exp(tebakan log) mendekati median, sedangkan garis A rata-rata. (Temuan review 10 Des.)
- `alpha` = 10, dipilih di data uji.

**Catatan untuk laporan:** model masih sedikit di bawah pembanding "harga kemarin" (harga toko
jarang berubah). Pada data penuh, garis B berjarak ≤5% dari garis A di 32 dari 33 hari; 8 Nov
−15,3% karena hari pertama belum punya harga kemarin.

**Sesudahnya (10 Des, pilihan pengguna "kosongkan"):** baris tanpa harga kemarin tetap ikut melatih
tapi `harga_prediksi`-nya kosong (garis B mulai 9 Nov). Dinilai pada baris yang ditebak: uji 96,3%,
uji akhir 96,8% (`data-science/evaluasi_model.py`). Dokumentasi lengkap untuk laporan:
`docs/model-prediksi-harga.md` (rujukan ke-4: Duan, 1983, JASA 78(383), 605–610,
https://doi.org/10.2307/2288126).
