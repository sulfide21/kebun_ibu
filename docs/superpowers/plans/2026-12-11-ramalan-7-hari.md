# Ramalan harga Manalagi 7 hari — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Garis ramalan +1…+7 hari di grafik "Lonjakan pasar", dari 7 model Ridge per jarak hari, plus model cadangan yang menebak baris hari-pertama produk.

**Architecture:** Pipeline laptop (`kirim_supabase.py`) melatih model per jarak hari (`ramalan_harga.py`, berkas baru) dengan cuaca arsip + ramalan Open-Meteo, menguji akurasinya dengan rolling origin, lalu mengganti seluruh isi tabel baru `ramalan_manalagi` lewat RPC. Situs membaca tabel itu dengan saringan pasar/wilayah yang sama dan menyambungkan garis ramalan ke titik terakhir garis A.

**Tech Stack:** Python 3 + polars + scikit-learn (Ridge) + curl_cffi; Supabase Postgres (RPC plpgsql); Next.js 16 + Recharts + vitest.

**Spec:** `docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md`

## Global Constraints

- Branch `ramalan-7-hari` di folder utama (tanpa worktree). Commit hanya dengan path eksplisit, tidak pernah `-am` / `add .` (ada perubahan lain yang tidak terkait di folder).
- Jangan cetak `.env.local` atau kunci service. Jangan `npm run dev` polos (pakai env override ke Supabase lokal), jangan `npx supabase db reset`.
- Tes Python dari `data-science/`: `.venv/Scripts/python -m pytest -q`. Tes situs: `npx vitest run`, `npx tsc --noEmit`, `npx eslint src`.
- Tes tidak boleh memanggil internet: Open-Meteo selalu lewat `get=` palsu (pola `GetPalsu` di `tests/test_model_harga.py`).
- Cuaca: titik Pasuruan `LINTANG=-7.65`, `BUJUR=112.91`, `timezone=Asia/Jakarta`, `daily=temperature_2m_mean,precipitation_sum`. Ramalan: `https://api.open-meteo.com/v1/forecast`, `forecast_days=8`.
- Ramalan tidak boleh menghentikan kiriman harga: galat apa pun di jalur ramalan → log + isi ramalan kosong, `main` tetap mengembalikan 0 kalau kiriman harga berhasil.
- `--coba` tidak mengirim ramalan.
- Model per jarak hari memakai pipeline Ridge yang sama dengan `model_harga.latih` (`ALPHA`, log harga, faktor Duan).
- Teks situs berbahasa Indonesia; garis ramalan oranye putus-putus (`WARNA.oranye`, `strokeDasharray="6 4"`), di balik centang "Tampilkan prediksi model" yang sudah ada.
- Rilis (migrasi produksi, push ke `main`, kiriman produksi) hanya atas izin pengguna — di luar task.

## Review Focus

1. Produk yang tidak muncul setiap hari (ada jeda) — harga lama diambil dari tanggal terakhir ≤ t − h, bukan baris sebelumnya. Dites di Task 3.
2. Ramalan cuaca gagal diambil dan belum ada salinan — ramalan harga tetap dibuat, cuaca kosong diisi median. Dites di Task 1 dan Task 3.
3. Data terlalu pendek untuk sebagian h (misal belum ada baris yang punya harga 7 hari sebelumnya) — h itu dilewati, h lain tetap diramal, tidak galat. Dites di Task 3.
4. Saringan pasar/wilayah tanpa baris ramalan, atau ramalan basi — situs tidak menampilkan ramalan dan tidak galat. Dites di Task 6.
5. Galat di jalur ramalan saat `kirim_supabase.main` — harga tetap terkirim, ramalan dikirim kosong, kode keluar 0. Dites di Task 5.

---

### Task 1: Cuaca gabungan arsip + ramalan

**Files:**
- Modify: `data-science/model_harga.py`
- Test: `data-science/tests/test_model_harga.py`

**Interfaces:**
- Produces:
  - `URL_RAMALAN_CUACA = "https://api.open-meteo.com/v1/forecast"`
  - `ambil_ramalan_cuaca(hari: int = 8, get=requests.get) -> pl.DataFrame` — kolom `tanggal, suhu, hujan` (sama dengan `ambil_cuaca`), param `forecast_days=hari`; status ≠ 200 → `RuntimeError`.
  - `muat_ramalan_cuaca(berkas: Path, get=requests.get) -> pl.DataFrame | None` — pola `muat_cuaca` (tulis atomik `.sementara`; gagal → salinan; tanpa salinan → None).
  - `gabung_deret_cuaca(arsip: pl.DataFrame, ramalan: pl.DataFrame | None) -> pl.DataFrame` — tanggal yang ada di keduanya memakai baris arsip **kecuali** nilai arsip null (pakai ramalan); urut tanggal; `ramalan=None` → `arsip`.

- [ ] **Step 1: Tes gagal**

```python
def test_ambil_ramalan_cuaca_memakai_forecast_days():
    palsu = GetPalsu(json_cuaca(date(2026, 12, 11), [29.6, 29.2], [5.9, 3.4]))
    cuaca = ambil_ramalan_cuaca(hari=8, get=palsu)
    assert cuaca.columns == ["tanggal", "suhu", "hujan"]
    assert palsu.params["forecast_days"] == 8
    assert "start_date" not in palsu.params
    assert palsu.params["latitude"] == -7.65 and palsu.params["timezone"] == "Asia/Jakarta"

def test_gabung_deret_cuaca_arsip_didahulukan_kecuali_kosong():
    arsip = pl.DataFrame({"tanggal": [date(2026, 12, 9), date(2026, 12, 10)], "suhu": [30.0, None], "hujan": [1.0, None]})
    ramalan = pl.DataFrame({"tanggal": [date(2026, 12, 10), date(2026, 12, 11)], "suhu": [29.0, 28.0], "hujan": [2.0, 3.0]})
    g = gabung_deret_cuaca(arsip, ramalan)
    assert g["tanggal"].to_list() == [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
    assert g["suhu"].to_list() == [30.0, 29.0, 28.0]
    assert g["hujan"].to_list() == [1.0, 2.0, 3.0]

def test_gabung_deret_cuaca_tanpa_ramalan(): ...   # == arsip
def test_muat_ramalan_cuaca_gagal_tanpa_salinan_none(tmp_path): ...   # GetPalsu(galat=OSError()) → None
def test_muat_ramalan_cuaca_gagal_pakai_salinan(tmp_path): ...       # sukses sekali, lalu gagal → salinan sama
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest tests/test_model_harga.py -q` → FAIL (ImportError `ambil_ramalan_cuaca`).
- [ ] **Step 3:** Implement ketiga fungsi di `model_harga.py`. `ambil_cuaca` dan `ambil_ramalan_cuaca` berbagi pembaca JSON → DataFrame (ekstrak `_baca_harian(jawab)`); `muat_cuaca` dan `muat_ramalan_cuaca` berbagi `_muat(ambil: Callable[[], pl.DataFrame], berkas)`.
- [ ] **Step 4:** pytest seluruh `tests/` → PASS.
- [ ] **Step 5: Commit** `git add data-science/model_harga.py data-science/tests/test_model_harga.py` — "Model harga: ramalan cuaca Open-Meteo 8 hari + gabung dengan arsip".

### Task 2: Model cadangan untuk baris hari-pertama (submodel)

**Files:**
- Modify: `data-science/model_harga.py`
- Test: `data-science/tests/test_model_harga.py`

**Interfaces:**
- Produces (dipakai Task 3):
  - `buat_pipeline(fitur_angka: list[str], alpha: float = ALPHA) -> Pipeline` — `ColumnTransformer` kategori `FITUR_KATEGORI` + angka `fitur_angka` + `Ridge`. `latih` memakainya.
  - `latih_log(x: pl.DataFrame, harga: pl.Series, fitur_angka: list[str], alpha: float = ALPHA) -> Pipeline` — fit pada `log(harga)`, set `faktor_duan_`.
  - `tebak_harga(model: Pipeline, x: pl.DataFrame) -> pl.Series` — `exp(predict) * faktor_duan_`, dibulatkan 0, nama `harga_prediksi`. `prediksi` memakainya.
  - `FITUR_ANGKA_0 = [f for f in FITUR_ANGKA if f not in ("log_harga_kemarin", "kemarin_kosong")]`
- Perilaku baru `tambah_prediksi`: baris dengan `harga_sebelumnya` null diisi tebakan model cadangan (`latih_log` dengan `FITUR_ANGKA_0` pada semua baris); baris lain tetap model utama.

- [ ] **Step 1: Tes gagal.** Ganti tes lama `test_tanpa_harga_kemarin_tidak_ditebak` (`tests/test_model_harga.py`) dengan:

```python
def test_baris_tanpa_harga_kemarin_ditebak_model_cadangan():
    baris = baris_buatan(TIGA_PRODUK, hari=60)
    fitur = cuaca_fitur_untuk(baris)
    hasil = tambah_prediksi(baris.drop("hujan_7h", "hujan_30h", "suhu_7h"), fitur)
    pertama = hasil.filter(pl.col("harga_sebelumnya").is_null())
    assert pertama.height == 3 and pertama["harga_prediksi"].null_count() == 0
    # model cadangan tanpa harga lama: masih dalam ±25% harga asli untuk data tetap ini
    assert ((pertama["harga_prediksi"] / pertama["harga_per_kg"] - 1).abs() < 0.25).all()

def test_baris_berharga_kemarin_tetap_model_utama():
    # tebakan baris dengan harga_sebelumnya sama persis dengan prediksi(latih(lengkap), lengkap)
```

- [ ] **Step 2:** pytest → FAIL (`harga_prediksi` null di baris pertama).
- [ ] **Step 3:** Ekstrak `buat_pipeline`, `latih_log`, `tebak_harga`; `latih`/`prediksi` jadi pembungkus (tes lama harus tetap lulus tanpa diubah). `tambah_prediksi`: `pl.when(harga_sebelumnya.is_not_null()).then(tebak_utama).otherwise(tebak_cadangan)`. Perbarui docstring dan komentar "Pilihan pengguna 10 Des" → pilihan 11 Des (opsi 3).
- [ ] **Step 4:** pytest seluruh `tests/` → PASS (sudah ada peringatan imputer bila kolom kosong semua; jangan tambah peringatan baru).
- [ ] **Step 5: Commit** — "Model harga: baris hari-pertama ditebak model cadangan tanpa harga lama (opsi 3, Mercaldo & Blume 2020)".

### Task 3: Model per jarak hari dan ramalan 7 hari

**Files:**
- Create: `data-science/ramalan_harga.py`
- Test: `data-science/tests/test_ramalan_harga.py`

**Interfaces:**
- Consumes: `buat_pipeline`, `latih_log`, `tebak_harga`, `fitur_cuaca`, `gabung_cuaca`, `FITUR_KATEGORI`, `HARI_NOL`, `ALPHA` dari `model_harga`.
- Produces:
  - `HARI_RAMALAN = 7`
  - `FITUR_ANGKA_H = ["berat_gram", "terjual_min", "terjual_kosong", "hari_ke", "hujan_7h", "hujan_30h", "suhu_7h", "log_harga_lama", "jarak_harga"]` (keputusan `hari_ke` di Task 4).
  - `tambah_harga_lama(baris: pl.DataFrame, h: int) -> pl.DataFrame` — `baris` + `harga_lama` (harga_per_kg produk yang sama pada tanggal terakhir ≤ tanggal − h, null kalau tidak ada), `jarak_harga` (hari, Float64), `terjual_lama` (terjual_min pada tanggal itu). Pakai `join_asof(by="produk_key", strategy="backward")` dengan kunci tanggal − h.
  - `latih_h(riwayat: pl.DataFrame, h: int, alpha: float = ALPHA) -> Pipeline | None` — `riwayat` sudah bercuaca (`gabung_cuaca`); latih pada baris ber-`harga_lama`; None kalau < 10 baris latih.
  - `ramal(riwayat: pl.DataFrame, fitur: pl.DataFrame | None, dasar: date) -> pl.DataFrame` — `riwayat` = baris mentah dari `hitung` (tanpa kolom cuaca); `ramal` sendiri yang memanggil `gabung_cuaca` untuk baris latih dan baris target (`fitur=None` → kolom cuaca null). Produk yang ada di `riwayat` pada `dasar`; untuk h=1…7 baris target `tanggal = dasar + h` dengan harga lama = harga pada `dasar`, `terjual_min` = nilai pada `dasar`, cuaca dari `fitur` (None → null). Model `M_h` dilatih pada `riwayat` (tanggal ≤ dasar). Kolom keluaran = `KOLOM_RAMALAN` tanpa `akurasi_uji`.
  - `KOLOM_RAMALAN = ["tanggal_dasar", "tanggal", "produk_key", "sumber", "nama_toko", "provinsi_kode", "kabkota_kode", "harga_per_kg_dasar", "harga_ramalan", "akurasi_uji"]`

- [ ] **Step 1: Tes gagal** (pakai salinan `baris_buatan`/`TIGA_PRODUK` — pindahkan helper itu ke `tests/conftest.py` atau `tests/bantu_model.py` dan impor dari kedua berkas tes; tambahkan `kabkota_kode`):

```python
def test_harga_lama_melompati_jeda():
    # produk a ada tgl 1, 2, 5; h=2 pada tgl 5 → harga tgl 2 (tgl ≤ 3), jarak 3
def test_harga_lama_kosong_kalau_belum_ada():
    # h=7 pada hari ke-3 → null
def test_latih_h_none_kalau_data_kurang():
    assert latih_h(baris_buatan(TIGA_PRODUK, hari=5), h=7) is None
def test_ramal_tujuh_hari_per_produk_dasar():
    r = ramal(riwayat_60_hari, fitur, dasar=hari_terakhir)
    assert r.columns == KOLOM_RAMALAN[:-1]
    assert r.height == 3 * 7
    assert sorted(set(r["tanggal"])) == [hari_terakhir + timedelta(days=h) for h in range(1, 8)]
    assert (r["tanggal_dasar"] == hari_terakhir).all()
def test_ramal_harga_tetap_ramalan_dekat():
    # harga konstan per produk → |harga_ramalan / harga_per_kg_dasar − 1| < 0.02 untuk semua h
def test_ramal_tanpa_cuaca_tetap_jalan():
    assert ramal(riwayat, None, dasar).height == 21
def test_ramal_h_tanpa_model_dilewati():
    # riwayat 4 hari → hanya h yang punya model ≥10 baris; tidak galat
def test_ramal_produk_hilang_sebelum_dasar_tidak_diramal():
```

- [ ] **Step 2:** `.venv/Scripts/python -m pytest tests/test_ramalan_harga.py -q` → FAIL (ModuleNotFoundError).
- [ ] **Step 3:** Implement `ramalan_harga.py` dengan `_masukan_h(baris)` (kategori diisi `"kosong"`, `terjual_min` dari `terjual_lama` → isi 0 + `terjual_kosong`, `hari_ke` dari `HARI_NOL`, `log_harga_lama`, `jarak_harga`).
- [ ] **Step 4:** pytest seluruh `tests/` → PASS.
- [ ] **Step 5: Commit** — "Ramalan harga: model per jarak hari h=1..7 (direct, Ben Taieb dkk. 2012)".

### Task 4: Uji rolling origin dan akurasi per jarak hari

**Files:**
- Modify: `data-science/ramalan_harga.py`
- Create: `data-science/evaluasi_ramalan.py`
- Modify: `docs/model-prediksi-harga.md`, `data-science/README.md`
- Test: `data-science/tests/test_ramalan_harga.py`

**Interfaces:**
- Produces:
  - `MULAI_UJI = date(2026, 12, 1)`
  - `uji_rolling(riwayat_mentah: pl.DataFrame, fitur: pl.DataFrame | None, mulai: date = MULAI_UJI, bekukan: bool = True) -> pl.DataFrame` — kolom `h, akurasi_pasar, akurasi_pasar_naif, akurasi_produk, akurasi_produk_naif, n_asal`; satu baris per h yang punya ≥ 1 asal. Untuk tiap asal o (mulai ≤ o ≤ tanggal terakhir − 7): `ramal(riwayat ≤ o, fitur_o, o)`. `bekukan=True`: kolom cuaca tanggal t > o + 1 = null (jendela menyentuh hari sesudah o). Akurasi = 100 − MAPE.
    - Pasar: tebakan `A_o × rata(harga_ramalan) / rata(harga_per_kg_dasar)`; asli `A_{o+h}` = rata semua baris tanggal o+h; naif `A_o`.
    - Produk: baris ramalan yang produknya ada di o+h; naif = `harga_per_kg_dasar`.
  - `akurasi_per_h(riwayat_mentah, fitur) -> dict[int, float]` — `akurasi_pasar` dari `uji_rolling(bekukan=True)`; dict kosong kalau belum ada asal.
  - `evaluasi_ramalan.py main()` — cetak tabel markdown untuk `bekukan=True` dan `False`, ditambah akurasi model cadangan pada baris hari-pertama (pakai `bagi_urut`/`nilai` dari `evaluasi_model.py`, latih 70%, uji 20%+10%).

- [ ] **Step 1: Tes gagal**

```python
def test_uji_rolling_harga_tetap_akurasi_tinggi_dan_naif_100():
    u = uji_rolling(riwayat_harga_tetap_45_hari, fitur, mulai=hari_ke_30)
    assert u["h"].to_list() == list(range(1, 8))
    assert (u["akurasi_pasar_naif"] == 100).all()
    assert (u["akurasi_pasar"] > 97).all()
def test_uji_rolling_tanpa_asal_kosong():
    assert uji_rolling(riwayat_10_hari, fitur, mulai=hari_terakhir).is_empty()
def test_uji_rolling_bekukan_mengosongkan_cuaca_sesudah_asal():
    # fitur cuaca palsu yang sangat menentukan harga; bekukan=True ≠ bekukan=False
def test_akurasi_per_h_dict():
```

- [ ] **Step 2:** pytest → FAIL.
- [ ] **Step 3:** Implement `uji_rolling`, `akurasi_per_h`, lalu `evaluasi_ramalan.py` (pola `evaluasi_model.py`: baca gudang read-only, `hitung(con, MULAI_SUPABASE)`, cuaca dari `BERKAS_CUACA`, tanpa internet kalau salinan ada).
- [ ] **Step 4:** pytest seluruh `tests/` → PASS. Jalankan `.venv/Scripts/python evaluasi_ramalan.py` pada data asli, dan sekali lagi dengan `hari_ke` dibuang dari `FITUR_ANGKA_H`. Pertahankan versi dengan akurasi pasar rata-rata (h=1…7, bekukan) lebih tinggi; catat sebagai `Ruling:` di ledger.
- [ ] **Step 5:** Tambah bagian "Ramalan 7 hari" di `docs/model-prediksi-harga.md`: perubahan arah dari "bukan peramalan", cara (direct + submodel + cuaca ramalan), dua tabel uji (beku = angka resmi, asli = pembanding), akurasi model cadangan, perbandingan jujur dengan "harga terakhir tetap", referensi Ben Taieb 2012, Mercaldo & Blume 2020, Tashman 2000, Gama 2014 (daftar lengkap di spec bagian 6). Baris tabel berkas di `data-science/README.md` untuk `ramalan_harga.py` dan `evaluasi_ramalan.py`.
- [ ] **Step 6: Commit** — "Ramalan harga: uji rolling origin (Tashman 2000), evaluasi_ramalan.py dan dokumentasi".

### Task 5: Kirim ramalan ke Supabase (migrasi + pipeline)

**Files:**
- Create: `supabase/migrations/20261211000000_ramalan_manalagi.sql`
- Modify: `data-science/ramalan_harga.py`, `data-science/kirim_supabase.py`
- Test: `data-science/tests/test_ramalan_harga.py`, `data-science/tests/test_kirim_supabase.py`

**Interfaces:**
- Consumes: `ramal`, `akurasi_per_h`, `KOLOM_RAMALAN` (Task 3/4); `muat_cuaca`, `muat_ramalan_cuaca`, `gabung_deret_cuaca`, `fitur_cuaca`, `gabung_cuaca`, `HARI_CUACA` (Task 1).
- Produces:
  - `ramalan_harian(baris: pl.DataFrame, dasar: date | None, berkas_cuaca: Path, berkas_ramalan: Path, get=requests.get) -> pl.DataFrame` — kolom `KOLOM_RAMALAN`; `akurasi_uji` = `akurasi_per_h[h]` (null kalau tidak ada); `dasar=None`, `baris` kosong, atau galat apa pun → DataFrame kosong berskema `KOLOM_RAMALAN` (log.exception).
  - `kirim_supabase.KIRIM_RAMALAN = True`, `BERKAS_RAMALAN_CUACA = GUDANG.parent / "cuaca_ramalan.parquet"`.
  - `kirim_supabase.kirim_ramalan(ramalan: pl.DataFrame, kirim: Callable[[dict], None]) -> int` — `kirim({"p_baris": [...]})`, tanggal sebagai `YYYY-MM-DD`; mengembalikan jumlah baris.
  - `kirim_supabase.tanggal_dasar(folder: Path) -> date | None` — tanggal terbesar di salinan terkirim `baca_terkirim(folder)[0]`; None kalau tidak ada salinan.
  - SQL: tabel `public.ramalan_manalagi` (kolom sesuai `KOLOM_RAMALAN`, tipe di spec 5.5, PK `(tanggal, produk_key)`), izin/RLS sama dengan `pasar_wilayah` (select `authenticated` + `is_pengelola()`, select/insert/delete `service_role`), fungsi `ganti_ramalan_manalagi(p_baris jsonb)` pola `ganti_pasar_wilayah`. Aman dijalankan ulang.
- Urutan di `main` (sesudah `jalankan`, hanya kalau tidak `--coba`): `dasar = tanggal_dasar(tujuan)`; `ramalan = ramalan_harian(baris, dasar, ...) if KIRIM_RAMALAN else <kosong>`; `kirim_ramalan(ramalan, buat_pengirim(url, kunci, fungsi="ganti_ramalan_manalagi"))` dalam try/except sendiri (galat → log, `main` tetap 0).

- [ ] **Step 1: Tes gagal**

```python
# test_ramalan_harga.py
def test_ramalan_harian_galat_jadi_kosong_berskema(tmp_path):
    r = ramalan_harian(baris_rusak, date(2026, 12, 10), tmp_path / "a.parquet", tmp_path / "b.parquet", get=GetPalsu(galat=OSError()))
    assert r.is_empty() and r.columns == KOLOM_RAMALAN
def test_ramalan_harian_tanpa_dasar_kosong(tmp_path): ...
def test_ramalan_harian_isi_akurasi_per_h(tmp_path, monkeypatch): ...   # akurasi_per_h dipalsukan {1: 95.0} → h=1 95.0, h lain null

# test_kirim_supabase.py (fixture autouse baru: ramalan_harian dipalsukan → kosong, supaya tes main lain tanpa internet)
def test_kirim_ramalan_json_aman(): ...          # tanggal string, kunci p_baris, jumlah baris
def test_tanggal_dasar_dari_salinan_terkirim(tmp_path): ...   # simpan_terkirim 3 tanggal → tanggal terbesar; tanpa salinan → None
def test_main_coba_tidak_mengirim_ramalan(monkeypatch, tmp_path): ...
def test_main_mengirim_ramalan_sesudah_harga(monkeypatch, tmp_path): ...   # urutan panggilan: ganti_pasar_manalagi lalu ganti_ramalan_manalagi
def test_main_ramalan_galat_harga_tetap_terkirim(monkeypatch, tmp_path): ... # pengirim ramalan melempar → main() == 0
def test_saklar_ramalan_mati_kirim_kosong(monkeypatch, tmp_path): ...       # KIRIM_RAMALAN=False → p_baris == []
```

- [ ] **Step 2:** pytest → FAIL.
- [ ] **Step 3:** Implement `ramalan_harian` (cuaca: `muat_cuaca(min(tanggal) − HARI_CUACA, dasar)` + `muat_ramalan_cuaca` → `gabung_deret_cuaca` → `fitur_cuaca`; lalu `ramal(baris ≤ dasar, fitur, dasar)`), fungsi di `kirim_supabase.py`, dan berkas SQL.
- [ ] **Step 4:** pytest seluruh `tests/` → PASS.
- [ ] **Step 5:** Uji SQL di Supabase lokal (lihat memori "Local Supabase testing"): jalankan berkas migrasi dua kali lewat `psql` ke kontainer DB lokal (cari namanya dengan `docker ps`) → tanpa galat; lalu `kirim_supabase.py` dengan env override ke Supabase lokal (`NEXT_PUBLIC_SUPABASE_URL`/`SUPABASE_SERVICE_ROLE_KEY` lokal) → log menyebut jumlah baris ramalan; `select count(*), min(tanggal), max(tanggal) from ramalan_manalagi` → ±7 × jumlah produk dasar, tanggal dasar+1 … dasar+7.
- [ ] **Step 6: Commit** — "Ramalan harga: tabel ramalan_manalagi + RPC, dikirim tiap jalan kirim_supabase (saklar KIRIM_RAMALAN)".

### Task 6: Data ramalan di situs (fungsi murni)

**Files:**
- Create: `src/lib/ramalan.ts`, `src/lib/ramalan.test.ts`
- Modify: `src/lib/pasarData.ts`

**Interfaces:**
- Produces:
  - `type Ramalan = { tanggal_dasar: string; tanggal: string; produk_key: string; harga_per_kg_dasar: number; harga_ramalan: number; akurasi_uji: number | null }`
  - `type TitikRamalan = { tanggal: string; ubah: number; akurasi: number | null }`
  - `ramalanSegar(tanggalDasar: string, akhirData: string, sekarang: Date): boolean` — `tanggalDasar === akhirData` dan `tanggalDasar` ≥ (hari ini Asia/Jakarta − 2 hari).
  - `deretRamalan(ramalan: Ramalan[], ubahTerakhir: number): TitikRamalan[]` — per tanggal (urut): `ubah = ((1 + ubahTerakhir/100) × rata(harga_ramalan)/rata(harga_per_kg_dasar) − 1) × 100`, produk yang sama per tanggal; `akurasi` = akurasi_uji baris tanggal itu (sama untuk semua produk); `[]` kalau `ramalan` kosong.
  - `rentangAkurasi(titik: TitikRamalan[]): [number, number] | null` — min/max akurasi non-null.
  - `ambilRamalan(sb, pasar: Pasar, wilayah?: SaringanProduk): Promise<Ramalan[]>` di `pasarData.ts` — `ramalan_manalagi`, saringan `sumber`/`wilayah` sama dengan `ambilProdukRentang`, lewat `ambilSemua`.

- [ ] **Step 1: Tes gagal** (`ramalan.test.ts`):

```ts
it("ramalan menyambung dari titik terakhir garis A", () => {
  // dua produk, dasar 10.000 & 20.000, ramalan 11.000 & 22.000 di D+1, ubahTerakhir = 5
  expect(deretRamalan(r, 5)[0].ubah).toBeCloseTo(15.5);   // 1,05 × 1,1 − 1
});
it("ramalan kosong → deret kosong", () => expect(deretRamalan([], 3)).toEqual([]));
it("urut tanggal dan akurasi per tanggal", ...);
it("ramalan basi tidak segar", () => {
  expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-12T10:00:00+07:00"))).toBe(true);
  expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-13T10:00:00+07:00"))).toBe(false);
  expect(ramalanSegar("2026-12-09", "2026-12-10", new Date("2026-12-10T10:00:00+07:00"))).toBe(false);
});
it("segar memakai tanggal Jakarta, bukan UTC", () => {
  expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-12T23:30:00Z"))).toBe(false); // 13 Des WIB
});
it("rentangAkurasi mengabaikan null; semua null → null", ...);
```

- [ ] **Step 2:** `npx vitest run src/lib/ramalan.test.ts` → FAIL (modul tidak ada).
- [ ] **Step 3:** Implement `ramalan.ts` dan `ambilRamalan`.
- [ ] **Step 4:** `npx vitest run` + `npx tsc --noEmit` + `npx eslint src` → semua lulus.
- [ ] **Step 5: Commit** — "Pasar: data ramalan 7 hari (deretRamalan, ramalanSegar, ambilRamalan)".

### Task 7: Garis ramalan di grafik Lonjakan pasar

**Files:**
- Modify: `src/app/admin/pasar/page.tsx`, `src/app/admin/pasar/GrafikLonjakan.tsx`, `src/lib/ramalan.ts`, `src/lib/ramalan.test.ts`

**Interfaces:**
- Consumes: `ambilRamalan`, `ramalanSegar`, `deretRamalan`, `rentangAkurasi`, `tambahHari` (Task 6, `pasar.ts`).
- Produces:
  - `gabungRamalan<D extends { tanggal: string }>(data: D[], ramalan: TitikRamalan[], ubahTerakhir: number | null): (D & { ramalan: number | null; akurasi: number | null; masaDepan: boolean })[]` di `ramalan.ts` — baris lama `masaDepan=false`, `ramalan=null` kecuali baris terakhir = `ubahTerakhir` (garis menyambung); lalu satu baris per titik ramalan (`masaDepan=true`, kolom data lain null/undefined).
  - Prop baru `GrafikLonjakan`: `ramalan: TitikRamalan[]` (kosong = tidak ada ramalan).
- page.tsx: ambil ramalan hanya kalau `satuan === "hari"` dan `akhir === batas.akhir`; tampilkan hanya kalau `ramalanSegar(r[0].tanggal_dasar, batas.akhir, new Date())`; `ubahTerakhir` = nilai non-null terakhir `ubah` pada tanggal `batas.akhir` (null → tidak ada ramalan).
- Grafik: hanya saat centang aktif. `Line dataKey="ramalan"` oranye putus-putus; `ReferenceArea` dari tanggal ramalan pertama s.d. terakhir, isi tipis, label "ramalan"; legenda tambahan "ramalan 7 hari (akurasi uji X–Y%)" (`rentangAkurasi`; null → "ramalan 7 hari (belum diuji)"); tooltip baris masa depan: "ramalan" + "akurasi uji Z%". Batas sumbu y ikut nilai ramalan. Grafik batang bawah memakai data gabungan yang sama (masa depan tanpa batang). Komentar kepala komponen diperbarui. Centang juga tampil kalau hanya ada ramalan.

- [ ] **Step 1: Tes gagal** (`ramalan.test.ts`):

```ts
it("gabungRamalan menyambung di titik terakhir dan menambah 7 baris masa depan", () => {
  const g = gabungRamalan([{ tanggal: "2026-12-09" }, { tanggal: "2026-12-10" }], tujuhTitik, 4);
  expect(g).toHaveLength(9);
  expect(g[1]).toMatchObject({ ramalan: 4, masaDepan: false });
  expect(g[0].ramalan).toBeNull();
  expect(g[2]).toMatchObject({ tanggal: "2026-12-11", masaDepan: true });
});
it("tanpa ramalan data tidak berubah panjang", ...);
```

- [ ] **Step 2:** `npx vitest run src/lib/ramalan.test.ts` → FAIL.
- [ ] **Step 3:** Implement `gabungRamalan`, prop dan tampilan di `GrafikLonjakan.tsx`, pengambilan di `page.tsx`.
- [ ] **Step 4:** `npx vitest run` + `npx tsc --noEmit` + `npx eslint src` → lulus.
- [ ] **Step 5:** Lihat di situs lokal (env override ke Supabase lokal yang sudah diisi Task 5 Step 5): `/admin/pasar` rentang 30 hari → centang → garis A, garis B, dan 7 titik ramalan menyambung di tanggal terakhir, area "ramalan", legenda berakurasi; pilih rentang yang tidak berakhir di tanggal terakhir → tidak ada ramalan; pilih pasar Blibli → ramalan Blibli saja. Ambil tangkapan layar.
- [ ] **Step 6: Commit** — "Pasar: garis ramalan 7 hari di grafik Lonjakan pasar (di balik centang prediksi)".

---

## Sesudah semua task (butuh izin pengguna, di luar eksekusi)

1. Pengguna menjalankan `20261211000000_ramalan_manalagi.sql` di SQL Editor produksi.
2. Push `ramalan-7-hari` → `main` (Vercel deploy).
3. `kirim_supabase.py --coba` (harus menyebut tanggal yang berubah karena `harga_prediksi` baris hari-pertama kini terisi), lalu kiriman sungguhan atas izin pengguna.
