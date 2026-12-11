# Model prediksi harga Mangga Manalagi per kg

Dokumentasi model regresi yang menggambar garis "prediksi model" di grafik **Lonjakan pasar**
(`/admin/pasar`). Per 10 Desember 2026. Rancangan dan keputusan lengkap:
`docs/superpowers/specs/2026-12-05-prediksi-harga-design.md`.

## 1. Ringkasan

- **Yang ditebak:** harga per kg setiap produk Mangga Manalagi di Blibli dan Tokopedia, per hari.
- **Model:** regresi linear Ridge pada log(harga per kg), dengan koreksi bias Duan.
- **Data:** 865 baris (53 produk, 40 toko), 33 hari (8 Nov – 10 Des 2026), ditambah cuaca harian
  Pasuruan dari Open-Meteo.
- **Akurasi:** diuji dengan pembagian urut tanggal 70/20/10.
  - Data uji: **96,3%** (R² 0,972).
  - Data uji akhir: **96,8%** (R² 0,995).
  - Akurasi = 100% − rata-rata selisih persen (MAPE).
- **Keterbatasan utama:** model masih sedikit di bawah pembanding paling sederhana, yaitu "harga
  kemarin produk itu" (99,0% dan 99,4%). Harga toko jarang berubah dari hari ke hari.

## 2. Tampilan di situs

| Garis | Isi |
|---|---|
| A (biru) | Rata-rata harga asli per hari/bulan, dalam % terhadap titik berdata pertama rentang |
| B (oranye putus-putus) | Garis A dikali seberapa meleset model di titik itu: rata-rata tebakan ÷ rata-rata harga asli, **hanya pada baris yang ditebak** |

- Kedua garis memakai dasar yang sama, jadi jarak garis B ke garis A hanya menunjukkan kesalahan
  model.
- Sejak 11 Des, produk yang baru muncul hari itu ditebak **model cadangan** tanpa harga lama
  (bagian 9). Sebelumnya baris itu dikosongkan. Rumus awal
  (rata-rata tebakan ÷ harga asli hari pertama) membuat garis B naik palsu ketika produk baru yang
  murah masuk. Contohnya 11 Nov: garis B +11,2%, padahal model hanya meleset sekitar 2 poin.
  Rumusnya diganti 10 Des.
- Garis B muncul hanya kalau centang "Tampilkan prediksi model" dinyalakan. Centang ini mati saat
  halaman dibuka, dan tidak tampil sama sekali kalau belum ada tebakan.
- Label garis B: "prediksi model (belum diuji)".
- Garis B menggambar hari yang sama dengan garis A. Ramalan 7 hari ke depan memakai model lain
  (bagian 9) dan digambar sebagai sambungan sesudah titik terakhir.

## 3. Data

**Sumber harga:** gudang DuckDB `data-science/warehouse/harga_buah.duckdb`, view `v_produk`,
dihitung oleh `dashboard_manalagi.hitung`. Isinya sama persis dengan yang dikirim ke situs: Manalagi,
opsi bawaan, bukan olahan, mulai 8 Nov untuk kedua pasar.

**Target:** `harga_per_kg` (Rp10.779 – Rp75.000, median Rp29.998). Model menebak log-nya, karena
harga condong ke kanan dan perbedaan antartoko bersifat kelipatan.

**Masukan (10, ditambah 2 penanda kosong):**

| # | Kolom | Jenis | Asal | Isi pada data 10 Des |
|---|---|---|---|---|
| 1 | `sumber` | kategori | pasar | Tokopedia 696, Blibli 169 |
| 2 | `provinsi_kode` | kategori | provinsi penjual | 7 provinsi (DKI 415, Jabar 183, Jatim 168, Banten 63, …); 3 kosong → "kosong" |
| 3 | `nama_toko` | kategori | identitas toko | 40 toko |
| 4 | `berat_gram` | angka | berat kemasan | 175 – 3.000 g |
| 5 | `terjual_min` | angka | jumlah terjual yang tampil | 4 – 1.000; 17 kosong → 0 + penanda `terjual_kosong` |
| 6 | `hari_ke` | angka | hari sejak 8 Nov | 0 – 32 |
| 7 | `hujan_7h` | angka | jumlah hujan 7 hari **sebelum** tanggal harga | 0,1 – 38,5 mm |
| 8 | `hujan_30h` | angka | jumlah hujan 30 hari sebelumnya | 13,2 – 101,6 mm |
| 9 | `suhu_7h` | angka | suhu rata-rata 7 hari sebelumnya | 30,0 – 31,2 °C |
| 10 | `log_harga_kemarin` | angka | log harga produk itu pada kemunculan sebelumnya (`harga_sebelumnya`) | 53 kosong (hari pertama tiap produk) → median + penanda `kemarin_kosong` |

Masukan 1–2 dan 4–9 adalah usulan awal (disetujui 10 Des). Masukan 3 dan 10 ditambahkan sesudah uji
pertama (opsi A, 10 Des), karena akurasi 8 masukan awal hanya 66,8% / 76,6%.

**Tidak dipakai:**
- `nama` produk;
- `kota` dan `kabkota_kode` (sudah diwakili provinsi);
- `harga` total, `median_jendela`, `rasio_jendela`, `lonjak_toko`. Kolom-kolom ini dihitung dari harga
  hari itu juga, jadi memakainya sama dengan membocorkan jawaban ke model.

## 4. Cuaca

- **Sumber:** Open-Meteo Historical Weather API (`archive-api.open-meteo.com`). Gratis, tanpa kunci,
  satu permintaan per kiriman.
- **Lokasi:** satu titik sentra mangga Jawa Timur, Pasuruan (lat −7,65, lon 112,91). Alasannya, hujan
  memengaruhi panen di kebun, bukan di kota tempat toko berada.
- **Variabel:** `temperature_2m_mean` dan `precipitation_sum`, zona waktu Asia/Jakarta.
- **Rentang:** mulai 30 hari sebelum tanggal harga pertama, supaya `hujan_30h` hari pertama lengkap.
- **Jendela:** setiap jendela memakai hari [t−n, t−1]. Hari harga itu sendiri tidak ikut, karena
  pengaruh hujan ke harga tertunda. Nilai kosong diabaikan; jendela tanpa nilai sama sekali
  menjadi kosong.
- **Salinan:** hasil pengambilan disimpan di `warehouse/cuaca.parquet`, dan dipakai kalau
  Open-Meteo gagal. Kalau salinan juga tidak ada atau rusak, `harga_prediksi` dikirim kosong dan
  harga tetap terkirim.

## 5. Model

Tahapan (`data-science/model_harga.py`):

1. **Kategori** (`sumber`, `provinsi_kode`, `nama_toko`) diubah dengan one-hot. Kategori yang belum
   pernah dilihat saat latih diabaikan, tidak menimbulkan galat.
2. **Angka:** nilai kosong diisi median (`SimpleImputer`), lalu dibakukan (`StandardScaler`).
3. **Ridge** (alpha = 10) dilatih pada log(harga per kg). Ridge menahan koefisien masukan yang
   saling berkaitan (hujan 7 dan 30 hari, provinsi dan toko) supaya tidak melonjak (Hoerl & Kennard,
   1970).
4. **Koreksi Duan.** exp(tebakan log) mendekati median/rata-rata geometrik, padahal garis A adalah
   rata-rata biasa. Tanpa koreksi, tebakan rata-rata 5–11% di bawah harga asli. Tebakan dikalikan
   faktor smearing = rata-rata exp(sisaan latih) (Duan, 1983).
5. **Dibulatkan** ke rupiah.
6. **Baris tanpa harga kemarin** (hari pertama sebuah produk) tetap ikut melatih, tapi tidak
   ditebak (`harga_prediksi` kosong). Pilihan pengguna 10 Des: tanpa ini, garis B 8 Nov meleset
   −15,3%. Pada data 10 Des ada 53 baris seperti ini, sehingga 812 dari 865 baris ditebak.

**Pelatihan harian:** model dilatih ulang pada semua baris setiap `kirim_supabase.py` berjalan
(Task Scheduler 06:00 dan 12:00). Karena itu tebakan tanggal lama ikut berubah dan semua tanggal
terkirim ulang. Galat di model atau cuaca hanya mengosongkan `harga_prediksi`; harga tetap terkirim.

## 6. Uji akurasi

**Cara:** 70% latih / 20% uji / 10% uji akhir, **urut tanggal**.
- Pembagian acak tidak dipakai, karena produk yang sama muncul tiap hari. Kalau diacak, harga hari
  depan bocor ke data latih dan akurasi tampak lebih tinggi dari kenyataan.
- Data uji dipakai memilih alpha dari 0,01 / 0,1 / 1 / 10 / 100. Yang terbaik: **10**.
- Uji akhir dipakai **sekali**, dengan model yang dilatih ulang di latih + uji.
- Angka dihitung pada baris yang ditebak di situs (ada harga kemarin).

| Bagian | Tanggal | Hari | Baris (dinilai) |
|---|---|---|---|
| Latih | 8 – 30 Nov | 23 | 623 |
| Uji | 1 – 7 Des | 7 | 173 (166) |
| Uji akhir | 8 – 10 Des | 3 | 69 (69) |

**Hasil (10 Des 2026):**

| Bagian | Model | Akurasi | MAE (Rp/kg) | ±10% | ±20% | R² | Bias |
|---|---|---|---|---|---|---|---|
| Uji | **Ridge alpha 10** | **96,3%** | 1.218 | 89% | 99% | 0,972 | −1,6% |
| Uji | pembanding: median harga latih | 56,7% | 12.456 | 16% | 31% | −0,043 | −9,7% |
| Uji | pembanding: harga kemarin | 99,0% | 304 | 97% | 98% | 0,988 | −0,7% |
| Uji akhir | **Ridge alpha 10** | **96,8%** | 901 | 99% | 99% | 0,995 | +0,3% |
| Uji akhir | pembanding: median harga latih | 55,0% | 13.171 | 13% | 29% | −0,053 | −11,0% |
| Uji akhir | pembanding: harga kemarin | 99,4% | 106 | 99% | 99% | 0,998 | −0,3% |

Arti kolom:
- **MAE:** rata-rata selisih dalam rupiah per kg.
- **±10% / ±20%:** bagian baris yang meleset tidak lebih dari 10% atau 20%.
- **Bias:** rata-rata tebakan dibanding rata-rata harga asli.

**Sejarah perubahan model (dari uji yang sama):**
- 8 masukan awal (alpha 1): 66,8% / 76,6%, bias uji akhir −11%.
- Ditambah toko dan harga kemarin, dengan koreksi Duan: 94,0% / 96,9%, dinilai pada semua baris.
- Setelah baris tanpa harga kemarin tidak ditebak: 96,3% / 96,8%, dinilai pada baris yang ditebak.

**Membaca hasilnya:**
1. Model jauh lebih baik daripada menebak median (selisih sekitar 40 poin akurasi).
2. Model masih sedikit kalah dari menyalin harga kemarin (sekitar 3 poin). Sebagian besar kekuatan
   model berasal dari harga kemarin. Cuaca dan provinsi hanya menambah sedikit, karena harga toko
   jarang berubah.
3. Uji akhir hanya 3 hari (69 baris), jadi angkanya masih kasar. Hasil ini perlu diulang setelah
   data lebih panjang.

## 7. Menjalankan ulang

Dari folder `data-science/`:

```
python kirim_supabase.py --coba   # ambil cuaca (perbarui warehouse/cuaca.parquet), tanpa mengirim
python evaluasi_model.py          # uji 70/20/10 dan cetak tabel di atas
python evaluasi_ramalan.py        # uji rolling origin ramalan 7 hari + model cadangan (bagian 9)
python -m pytest tests/test_model_harga.py tests/test_evaluasi_model.py tests/test_ramalan_harga.py
```

Angka berubah setiap ada data harian baru.

## 8. Keterbatasan dan langkah lanjut

- Data masih pendek (33 hari). SARIMAX dan model deret waktu lain ditolak 5 Des karena data
  terlalu pendek; bisa ditinjau lagi setelah sekitar 2–3 bulan data.
- Cuaca diambil dari satu titik. Penjual di luar Jawa Timur mungkin mengambil buah dari kebun lain.
- Rentang suhu hanya 1,1 °C, jadi pengaruhnya sulit terlihat.
- Kalau Open-Meteo mengosongkan 1–2 hari terakhir, jumlah hujan hari terbaru sedikit lebih kecil.
  Nilainya terkoreksi sendiri pada kiriman berikutnya.
- Langkah lanjut yang mungkin:
  - uji berulang dengan beberapa titik potong (`TimeSeriesSplit`);
  - melihat koefisien masukan untuk laporan;
  - membandingkan dengan model lain.

## 9. Ramalan 7 hari dan model cadangan (11 Des)

Rancangan: `docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md` (opsi 3, dipilih pengguna 11 Des).

**Perubahan arah.** Rencana awal (`docs/rencana-data-science.md`; spec 5 Des bagian 3 dan 8) menyebut
model ini "bukan peramalan". Pada 10–11 Des pengguna meminta model dipakai untuk meramal 7 hari ke
depan, sehingga bagian ini menambah peramalan.

**Cara.**
- **Direct per jarak hari** (Ben Taieb dkk., 2012): 7 model Ridge, satu untuk tiap h = 1…7. Model h
  memakai harga produk yang sudah diketahui h hari sebelum tanggal yang ditebak (`log_harga_lama`) dan
  jaraknya (`jarak_harga`). Tebakan tidak pernah dipakai ulang sebagai masukan, jadi galat tidak
  menumpuk. Masukan lain sama dengan model utama (bagian 3), tanpa `hari_ke`: tanpa `hari_ke` akurasi
  pasar sama (96,06% vs 96,08%), akurasi produk lebih baik (95,92% vs 95,49%), dan model tidak menarik
  tren lurus ke 7 hari depan. Berkas: `data-science/ramalan_harga.py`.
- **Model cadangan per pola data** (Mercaldo & Blume, 2020): baris hari pertama produk (belum ada harga
  lama) ditebak model yang sama tanpa masukan harga lama, bukan model utama dengan harga kemarin diisi
  median.
- **Cuaca ke depan:** ramalan Open-Meteo 8 hari (`api.open-meteo.com/v1/forecast`), digabung dengan
  arsip (arsip didahulukan). Salinan: `warehouse/cuaca_ramalan.parquet`.
- **Latih ulang tiap kiriman** (Gama dkk., 2014): semua model dilatih ulang setiap `kirim_supabase.py`
  jalan, jadi model mengikuti pergeseran pola harga.

**Uji rolling origin** (Tashman, 2000). Dari setiap tanggal asal o (1 Des s.d. tanggal terakhir − 7),
model dilatih hanya dengan data ≤ o, lalu meramal o+1 … o+7. Saat dipakai sungguhan, cuaca hari depan
hanya berupa ramalan. Maka angka resmi dihitung dengan cuaca sesudah o dianggap tidak diketahui. Akurasi
pasar = rata-rata harga semua produk per hari, yaitu yang digambar di situs. Pembanding = "harga
terakhir tetap". Data 8 Nov – 11 Des 2026 (888 baris), 4 tanggal asal:

| h | Akurasi pasar | Pembanding pasar | Akurasi produk | Pembanding produk |
|---|---|---|---|---|
| +1 | 95,7% | 95,6% | 98,8% | 99,8% |
| +2 | 96,6% | 96,4% | 97,7% | 98,7% |
| +3 | 97,6% | 96,8% | 96,7% | 97,4% |
| +4 | 94,8% | 94,7% | 95,7% | 96,3% |
| +5 | 95,3% | 95,2% | 94,5% | 95,2% |
| +6 | 95,8% | 95,8% | 94,0% | 94,6% |
| +7 | 96,7% | 96,9% | 94,2% | 94,7% |
| rata-rata | **96,1%** | 95,9% | 95,9% | 96,7% |

- Di tingkat pasar, ramalan setara dengan pembanding (+0,2 poin). Di tingkat produk, ramalan masih
  sedikit di bawah pembanding (−0,8 poin). Sama seperti model utama: harga toko jarang berubah.
- Dengan cuaca asli (bocoran masa depan) rata-rata pasar justru 95,9%, jadi cuaca hampir tidak membantu
  ramalan pada data sependek ini.
- Hanya 4 tanggal asal: angka ini masih goyah dan akan berubah setiap hari data bertambah. Situs
  menampilkan angka terbaru (kolom `akurasi_uji`, dihitung ulang tiap kiriman dari paling banyak
  28 tanggal asal terakhir, supaya waktunya tetap dan angkanya mengikuti pola terbaru).
  Di situs angka ini diberi label **"keyakinan model"** (pilihan pengguna 11 Des); isinya tetap akurasi
  uji rolling origin, bukan peluang atau rentang keyakinan statistik.

**Model cadangan.** Uji bertahap per hari (untuk tiap tanggal sejak hari ke-8: latih dengan semua hari
sebelumnya, tebak produk yang baru muncul hari itu): akurasi **50,9%** (MAPE 49,1%, 43% baris dalam
±20%, n = 14). Tebakan harga produk yang belum pernah terlihat memang sulit. Dampaknya ke garis B kecil,
karena di situs model dilatih ulang dengan data hari itu juga: jarak garis B ke garis A paling jauh
3,5% (sebelumnya 3,3%), dan 0 dari 34 hari lebih dari 5%.

## 10. Rujukan

1. Wang, H. H., Han, X., Jiang, Y., & Wu, G. (2022). Revealed consumers' preferences for fresh
   produce attributes in Chinese online markets: A case of domestic and imported apples.
   *PLoS ONE*, 17(6), e0270257. https://doi.org/10.1371/journal.pone.0270257
   Dasar regresi harga buah di toko online dari ciri produk dan toko.
2. Singh, N., & Shandilya, L. K. (2025, 21 Mei). Impact of weather anomalies on vegetable prices in
   India. *RBI Bulletin*, Reserve Bank of India. https://rbi.org.in/Scripts/BS_ViewBulletin.aspx?Id=23390
   Dasar memakai cuaca berjeda waktu sebagai masukan regresi harga pangan.
3. Hoerl, A. E., & Kennard, R. W. (1970). Ridge regression: Biased estimation for nonorthogonal
   problems. *Technometrics*, 12(1), 55–67. https://doi.org/10.1080/00401706.1970.10488634
   Dasar algoritma Ridge.
4. Duan, N. (1983). Smearing estimate: A nonparametric retransformation method. *Journal of the
   American Statistical Association*, 78(383), 605–610. https://doi.org/10.2307/2288126
   Dasar koreksi bias saat mengembalikan tebakan log ke rupiah.
5. Ben Taieb, S., Bontempi, G., Atiya, A. F., & Sorjamaa, A. (2012). A review and comparison of
   strategies for multi-step ahead time series forecasting based on the NN5 forecasting competition.
   *Expert Systems with Applications*, 39(8), 7067–7083. Dasar ramalan "direct" per jarak hari.
6. Mercaldo, S. F., & Blume, J. D. (2020). Missing data and prediction: the pattern submodel.
   *Biostatistics*, 21(2), 236–252. https://doi.org/10.1093/biostatistics/kxy040
   Dasar model cadangan untuk baris tanpa harga lama.
7. Tashman, L. J. (2000). Out-of-sample tests of forecasting accuracy: an analysis and review.
   *International Journal of Forecasting*, 16(4), 437–450. Dasar uji rolling origin.
8. Gama, J., Žliobaitė, I., Bifet, A., Pechenizkiy, M., & Bouchachia, A. (2014). A survey on concept
   drift adaptation. *ACM Computing Surveys*, 46(4), art. 44. https://doi.org/10.1145/2523813
   Dasar melatih ulang model setiap ada data baru.
