# Ramalan harga Manalagi 7 hari ke depan — rancangan

Tanggal: 11 Des 2026. Lanjutan dari `2026-12-05-prediksi-harga-design.md` (model harga, LIVE di main 47b7feb).
Dokumentasi model yang sudah ada: `docs/model-prediksi-harga.md`.

## 1. Maksud dan alasannya

- Permintaan pengguna (10 Des): "sisa digunakan untuk prediksi 7 hari". Garis B di grafik "Lonjakan pasar"
  sekarang hanya menggambar ulang tanggal yang sudah punya harga asli; pengguna ingin model menebak 7 hari
  sesudah tanggal data terakhir.
- Pengguna (11 Des) minta model "beradaptasi berdasarkan data yang tersedia" dan memilih **opsi 3**:
  gabungan (a) model terpisah per jarak hari dan (b) model cadangan untuk baris yang tidak punya harga lama.
- Siapa pemakainya dan untuk keputusan apa: **belum dijawab pengguna**. Anggapan rancangan ini (usulan,
  bisa dikoreksi): admin kebun melihat arah harga pasar minggu depan untuk menimbang kapan dan berapa menjual.
  Karena itu yang ditampilkan adalah arah harga rata-rata pasar, bukan ramalan per produk.
- Ini **mengubah arah** rencana awal (`docs/rencana-data-science.md`: "bukan peramalan"; spec 2026-12-05
  bagian 3/8). Perubahan ini dicatat di dokumentasi model.

## 2. Tujuan, bukan tujuan, dan kegagalan

Tujuan
1. Garis ramalan +1 sampai +7 hari sesudah tanggal data terakhir di grafik Lonjakan pasar, di balik centang
   "Tampilkan prediksi model" yang sudah ada.
2. Baris hari-pertama produk (sekarang 53 baris kosong) ikut ditebak oleh model cadangan, sehingga garis B
   memakai semua baris.
3. Akurasi ramalan per jarak hari (h = 1…7) diuji dengan uji rolling origin dan dicatat jujur, termasuk
   perbandingannya dengan cara paling sederhana ("harga terakhir tetap").

Bukan tujuan
- Pita ketidakpastian (rentang atas–bawah). Bisa menyusul.
- Ramalan lebih dari 7 hari, atau tabel ramalan per produk di situs.
- Menebak produk baru yang akan muncul di masa depan (tidak mungkin diketahui).
- Mengganti model Ridge atau masukannya di luar yang disebut di bawah.

Kegagalan walau secara teknis jalan
- Ramalan ditampilkan seolah pasti: label harus menyebut ini ramalan model, beserta akurasinya hasil uji.
- Kiriman harga harian berhenti karena ramalan galat. Ramalan tidak boleh mengganggu kiriman harga.
- Ramalan basi (dibuat dari tanggal lama) tampil seolah baru.

## 3. Batasan

- Jalur yang ada tetap: `kirim_supabase.py` → `model_harga.prediksi_harian` → RPC Supabase. Semua batasan
  keamanan proyek berlaku (kunci service tidak dicetak, `--coba` dulu, kirim produksi atas izin pengguna,
  push ke `main` atas izin pengguna).
- Data 33+ hari (8 Nov–sekarang), ±26 produk per hari. Model tetap ringan (Ridge, scikit-learn).
- Cuaca dari Open-Meteo, satu titik Pasuruan (-7.65, 112.91). Dicek 11 Des: endpoint ramalan
  `https://api.open-meteo.com/v1/forecast` menerima `daily=temperature_2m_mean,precipitation_sum`,
  `forecast_days` (0–16) dan `past_days` (0–92), dan menjawab 11 Des s.d. 18 Des. Endpoint arsip juga sudah
  berisi hingga hari ini.
- Situs perlu tabel baru → migrasi dijalankan pengguna di produksi **sebelum** push situs (pola yang sama
  dengan `20261210000000_harga_prediksi.sql`).

## 4. Pendekatan yang dipertimbangkan

| Cara | Isi | Untung | Rugi |
|---|---|---|---|
| Rekursif | Model sekarang dipakai berulang; tebakan hari +1 jadi "harga kemarin" hari +2, dst. | Tidak perlu model baru | Galat menumpuk; karena harga toko jarang berubah, hasilnya hampir pasti garis datar |
| **Direct per jarak hari** (dipilih, opsi 3a) | 7 model; model h memakai harga produk yang diketahui **h hari sebelum** tanggal target | Tiap model jujur pada data yang benar-benar tersedia saat meramal; tidak ada galat menumpuk (Ben Taieb dkk. 2012) | 7× pelatihan (masih detik) |
| MIMO (satu model, 7 keluaran) | Satu model menebak 7 hari sekaligus | Terbaik di uji NN5 (Ben Taieb dkk. 2012) | Untuk Ridge kecil, MIMO linear = 7 Ridge terpisah; tidak ada untungnya di sini |
| **Submodel per pola data** (dipilih, opsi 3b) | Model cadangan tanpa masukan harga lama, untuk baris yang tidak punya harga lama (Mercaldo & Blume 2020) | Produk baru ikut ditebak tanpa mengisi harga palsu | Tebakan model cadangan jauh kurang akurat (model awal tanpa harga kemarin: 66,8–76,6%) |

Pengguna memilih gabungan direct + submodel (opsi 3) pada 11 Des.

## 5. Rancangan

### 5.1 Model per jarak hari (pipeline, `data-science/`)

- Untuk h = 1…7: model `M_h` = pipeline Ridge yang sama dengan `model_harga.latih` (one-hot kategori,
  imputer median + scaler angka, `ALPHA`, log harga, faktor Duan).
- Masukan `M_h` = masukan model sekarang, kecuali:
  - `log_harga_kemarin` diganti **log harga terakhir produk itu pada tanggal ≤ t − h** (harga "yang sudah
    diketahui h hari sebelumnya"), plus `jarak_harga` = t − tanggal harga itu (hari);
  - `terjual_min` = nilai terakhir yang diketahui pada tanggal ≤ t − h (masa depan belum diketahui).
- Data latih `M_h`: semua baris situs yang punya harga lama pada ≤ t − h.
- `M_1` setara model sekarang (dengan tambahan `jarak_harga`). Garis B untuk tanggal yang sudah lewat tetap
  memakai model yang sekarang (perilaku LIVE tidak berubah selain butir 5.2).

### 5.2 Model cadangan (submodel tanpa harga lama)

- `M_0` = pipeline yang sama **tanpa** `log_harga_kemarin`/`kemarin_kosong`, dilatih pada semua baris.
- Dipakai untuk mengisi `harga_prediksi` baris yang `harga_sebelumnya` kosong (hari pertama produk).
  Ini membalik pilihan 10 Des ("kosongkan") karena pengguna memilih opsi 3.
- Rumus garis B (main 47b7feb: B = A × rata tebakan / rata asli pada baris yang ditebak) tidak berubah.

### 5.3 Cuaca untuk tanggal depan

- Cuaca masa lalu tetap dari arsip (kode sekarang). Untuk tanggal sesudah data arsip terakhir, ambil endpoint
  ramalan (`forecast_days=8`). Gabungan: arsip didahulukan bila tanggalnya tumpang tindih.
- Jendela `hujan_7h`, `hujan_30h`, `suhu_7h` dihitung seperti sekarang (`fitur_cuaca`, jendela [t−n, t−1])
  dari deret gabungan, jadi tanggal +1…+7 memakai campuran cuaca asli dan cuaca ramalan.
- Gagal ambil ramalan cuaca → pakai salinan terakhir; tidak ada salinan → masukan cuaca kosong (diisi
  median oleh imputer). Ramalan harga tetap dibuat.

### 5.4 Apa yang diramal

- Tanggal dasar D = tanggal terakhir yang **benar-benar dikirim** ke Supabase (tanggal yang ditahan karena
  tarikan tidak lengkap, `jalankan(tahan=)`, tidak boleh jadi D), satu D untuk kedua pasar.
  Produk yang diramal = produk yang ada pada D. *(Keputusanku: Blibli dan Tokopedia ditarik di jadwal yang
  sama, jadi tanggal terakhirnya hampir selalu sama; kalau satu pasar tidak punya D, tampilan pasar itu
  saja yang tanpa ramalan.)*
- Untuk tiap produk dan h = 1…7: `harga_ramalan` = `M_h` pada tanggal D + h, dengan harga lama = harganya pada D.
- Hasil: ±26 produk × 7 hari ≈ 180 baris per kiriman.

### 5.5 Penyimpanan (Supabase)

- Tabel baru `public.ramalan_manalagi`: `tanggal_dasar date`, `tanggal date`, `produk_key text`, `sumber text`,
  `nama_toko text`, `provinsi_kode text`, `kabkota_kode text`, `harga_per_kg_dasar double precision`
  (harga produk pada D), `harga_ramalan double precision`, `akurasi_uji double precision` (akurasi uji
  jarak hari h untuk tanggal itu, dari 5.7, sama untuk semua produk di tanggal itu); kunci utama
  (`tanggal`, `produk_key`).
- Saklar `KIRIM_RAMALAN = True` di `kirim_supabase.py` (pola `KIRIM_PER_WILAYAH`). False → isi kosong
  dikirim, situs tidak menampilkan ramalan. *(Keputusanku: cara mematikan kalau uji menunjukkan ramalan
  kalah dari "harga terakhir tetap" dan pengguna memilih menyembunyikannya.)*
- Isi diganti seluruhnya tiap kiriman lewat RPC `ganti_ramalan_manalagi(p_baris jsonb)` (hapus semua + isi),
  pola sama dengan `ganti_pasar_wilayah`. RLS/izin baca sama dengan `pasar_manalagi`.
- Dikirim tiap jalan `kirim_supabase.py` (tidak lewat pembanding "tanggal berubah"), kecuali `--coba`.
- Ramalan galat → kirim isi kosong, supaya situs tidak menampilkan ramalan basi.

### 5.6 Tampilan (situs, `/admin/pasar`)

- Data dibaca dengan saringan pasar dan wilayah yang sama dengan `ambilProdukRentang`.
- Ramalan hanya tampil bila: centang "Tampilkan prediksi model" aktif, satuan grafik = hari, rentang grafik
  berakhir di tanggal data terakhir, `tanggal_dasar` = tanggal data terakhir tampilan itu, dan
  `tanggal_dasar` ≥ hari ini (WIB) − 2 hari. *(Keputusanku: syarat terakhir supaya ramalan tidak tampil
  kalau laptop berhenti mengirim beberapa hari dan sebagian "ramalan" sudah lewat.)*
- Nilai titik +h (persen, dasar sama dengan garis A):
  `R_h = A_D × rata(harga_ramalan pada D+h) / rata(harga_per_kg_dasar)`, dihitung pada produk yang sama,
  lalu `persenDariDasar` seperti garis A/B. Jadi garis ramalan menyambung tepat dari titik terakhir garis A.
- Gaya: garis oranye putus-putus seperti garis B, sumbu x diperpanjang 7 hari, area ramalan diberi latar
  tipis dan teks "ramalan". Legenda: "ramalan 7 hari (akurasi uji X–Y%)", X = akurasi terendah dan
  Y = tertinggi di antara h = 1…7. Tooltip titik ramalan menyebut "ramalan" dan akurasi uji jarak hari itu.
  *(Keputusanku: angkanya dari kolom `akurasi_uji`, jadi ikut diperbarui tiap kiriman, tidak diketik tangan.
  Yang dipakai akurasi rata-rata pasar, karena itu yang digambar.)*

```
 %  │            garis A ──────●
    │      ╱╲__╱‾‾╲__╱‾‾‾‾‾‾‾‾  ┆ ░░░░░░░░░░░░░
    │ ╱‾‾‾╯                    ┆ ░ - - - - - - ░  ← ramalan +1…+7
    │                          ┆ ░░░░░░░░░░░░░
    └──────────────────────────┴───────────────
     8 Nov            data terakhir     +7 hari
     ☑ Tampilkan prediksi model
     ─── harga rata-rata   - - - prediksi model   - - - ramalan 7 hari (akurasi uji X%)
```

### 5.7 Uji akurasi (rolling origin, Tashman 2000)

- Fungsi uji di pipeline (dipanggil tiap kiriman, mengisi `akurasi_uji`) plus skrip
  `data-science/evaluasi_ramalan.py` yang mencetak tabel lengkapnya. Untuk setiap tanggal asal o dari 1 Des
  sampai (tanggal terakhir − 7): latih `M_1…M_7` hanya dengan data ≤ o, ramal o+1…o+7, bandingkan dengan
  harga asli.
- Cuaca dalam uji: produksi memakai cuaca *ramalan* untuk o+1…o+7, sedangkan arsip berisi cuaca *asli*
  (bocoran masa depan, akurasi tampak lebih bagus). Maka uji dijalankan dua kali: (a) cuaca asli, (b) cuaca
  dibekukan di o (hari sesudah o dianggap tidak diketahui, diisi median oleh imputer). Angka (b) — tanpa
  bocoran — yang dipakai untuk `akurasi_uji` dan legenda; (a) hanya dicatat di dokumentasi sebagai
  pembanding. *(Keputusanku: tidak perlu API ramalan-historis Open-Meteo yang terpisah.)*
- Laporan per h: akurasi (100 − MAPE) per baris produk, dan akurasi **rata-rata pasar per hari** (yang
  sebenarnya digambar), masing-masing dibanding cara "harga terakhir tetap".
- Model cadangan `M_0` diuji terpisah pada baris hari-pertama (pakai pembagian 70/20/10 yang sudah ada di
  `evaluasi_model.py`).
- Hasil masuk `docs/model-prediksi-harga.md` beserta perubahan arah "bukan peramalan".
- Kalau ramalan kalah dari "harga terakhir tetap", itu dilaporkan apa adanya dan fiturnya tetap dibangun;
  pengguna yang memutuskan mau ditampilkan atau tidak.

## 6. Referensi (dicek 11 Des)

1. Ben Taieb, S., Bontempi, G., Atiya, A. F., & Sorjamaa, A. (2012). A review and comparison of strategies
   for multi-step ahead time series forecasting based on the NN5 forecasting competition. *Expert Systems
   with Applications*, 39(8), 7067–7083.
2. Mercaldo, S. F., & Blume, J. D. (2020). Missing data and prediction: the pattern submodel.
   *Biostatistics*, 21(2), 236–252. doi:10.1093/biostatistics/kxy040
3. Tashman, L. J. (2000). Out-of-sample tests of forecasting accuracy: an analysis and review.
   *International Journal of Forecasting*, 16(4), 437–450.
4. Gama, J., Žliobaitė, I., Bifet, A., Pechenizkiy, M., & Bouchachia, A. (2014). A survey on concept drift
   adaptation. *ACM Computing Surveys*, 46(4), art. 44. doi:10.1145/2523813 (dasar latih ulang tiap kiriman)

## 7. Yang diserahkan ke pembangun

- Nama fungsi dan pembagian berkas (model per jarak hari boleh di `model_harga.py` atau berkas baru).
- Apakah `hari_ke` tetap jadi masukan `M_h` (ekstrapolasi tren 7 hari): putuskan dari uji 5.7, catat hasilnya.
- Teks persis legenda/tooltip, mengikuti gaya `GrafikLonjakan.tsx` yang ada.
