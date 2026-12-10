# Garis prediksi model (Lonjakan pasar) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Model regresi Ridge menebak harga per kg tiap produk per hari (dengan cuaca Pasuruan sebagai masukan), tebakannya dikirim ke Supabase, dan tampil sebagai garis B putus-putus yang bisa dicentang di grafik "Lonjakan pasar".

**Architecture:** `data-science/model_harga.py` (baru) mengambil cuaca Open-Meteo, membuat fitur cuaca, melatih Ridge pada semua baris situs, dan menambah kolom `harga_prediksi`. `kirim_supabase.py` memanggilnya sesudah `hitung`. Situs membaca kolom itu, `ubahPrediksi` menghitung % terhadap rata-rata harga asli titik pertama, `GrafikLonjakan` menggambar garis B.

**Tech Stack:** Python 3.11, polars, duckdb, curl_cffi, scikit-learn (baru), pytest; Next.js 16, TypeScript, recharts, vitest; Supabase (Postgres).

**Spec:** `docs/superpowers/specs/2026-12-05-prediksi-harga-design.md` (bagian 9 = jawaban pengguna 10 Des, bagian 10 = rujukan).

## Global Constraints

- Branch kerja: `prediksi-harga` (dari `origin/main` 0c030af + 5 commit data-science). Tanpa worktree.
- `git add` hanya path yang disebut; jangan `-am` / `add .` (ada perubahan lain milik pengguna).
- Task Scheduler menjalankan `kirim_supabase.py` dari folder ini tiap 06:00 dan 12:00: **setiap commit harus meninggalkan suite pytest hijau** dan `kirim_supabase.py` bisa jalan.
- Tes tidak boleh memanggil internet (Open-Meteo diganti `get` palsu / monkeypatch).
- Jangan cetak `.env.local`, jangan pakai `npm run dev` biasa, jangan `supabase db reset`.
- Push ke `main`, migrasi produksi, dan kirim sungguhan ke Supabase: **berhenti dan minta izin pengguna**.
- Titik cuaca: lat `-7.65`, lon `112.91`; `daily=temperature_2m_mean,precipitation_sum`; `timezone=Asia/Jakarta`; URL `https://archive-api.open-meteo.com/v1/archive`.
- Fitur cuaca hanya dari hari **sebelum** tanggal harga: `hujan_7h` (jumlah 7 hari), `hujan_30h` (jumlah 30 hari), `suhu_7h` (rata-rata 7 hari).
- Target `log(harga_per_kg)`; tebakan `exp`, dibulatkan ke rupiah.
- Label garis B: `prediksi model (belum diuji)`; centang: `Tampilkan prediksi model`, mati saat dibuka.

## Review Focus

1. Open-Meteo mengosongkan 1–2 hari terakhir → fitur cuaca bolong; model tetap menebak semua baris (tes `test_tambah_prediksi_cuaca_bolong_tetap_jalan`, Task 2).
2. Provinsi/sumber yang tidak ada saat latih → tidak boleh galat (tes `test_kategori_baru_tidak_galat`, Task 2).
3. Open-Meteo mati dan belum ada salinan → kirim harga tetap jalan, `harga_prediksi` kosong (tes Task 1 + `test_tambah_prediksi_tanpa_cuaca_kolom_kosong`, Task 2).
4. Titik pertama punya harga asli tapi tanpa prediksi, atau semua prediksi kosong → garis B mulai dari titik berprediksi, dasar tetap harga asli; centang tidak tampil (tes Task 4).
5. Jadwal 06:00 mengirim `harga_prediksi` **sebelum** migrasi → Supabase membuang kolom itu, tapi salinan terkirim sudah memuatnya, jadi kiriman berikut menganggap "tidak berubah". Ditangani di Task 5: kirim pertama sesudah migrasi selalu `--semua`.

---

### Task 1: Cuaca (ambil, fitur, salinan)

**Files:**
- Create: `data-science/model_harga.py`
- Test: `data-science/tests/test_model_harga.py`

**Interfaces:**
- Produces:
  - `ambil_cuaca(mulai: date, akhir: date, get=requests.get) -> pl.DataFrame` — kolom `tanggal` (Date), `suhu` (Float64), `hujan` (Float64); nilai null dibiarkan; status HTTP ≠ 200 → `RuntimeError`. `requests` = `curl_cffi.requests` (sudah dipakai `kirim_supabase.py`). Panggilan: `get(URL_CUACA, params={...}, timeout=60)`.
  - `fitur_cuaca(cuaca: pl.DataFrame) -> pl.DataFrame` — kolom `tanggal`, `hujan_7h`, `hujan_30h`, `suhu_7h`, satu baris per tanggal di `cuaca`. Jendela `[t-n, t-1]` hari; null diabaikan; jendela tanpa nilai → null. (Petunjuk: `rolling_sum_by`/`rolling_mean_by` `by="tanggal"`, `closed="left"`.)
  - `muat_cuaca(mulai: date, akhir: date, berkas: Path, get=requests.get) -> pl.DataFrame | None` — ambil → tulis parquet ke `berkas` → kembalikan; gagal → `log.warning` + baca `berkas` kalau ada, kalau tidak `None`.

- [ ] **Step 1: Tulis tes gagal** di `tests/test_model_harga.py`:

```python
def test_ambil_cuaca_membaca_json_open_meteo():
    # get palsu mencatat params dan mengembalikan objek ber-status_code 200 dan .json():
    # {"daily": {"time": ["2026-11-01", "2026-11-02"],
    #            "temperature_2m_mean": [30.1, None], "precipitation_sum": [0.0, 2.3]}}
    cuaca = ambil_cuaca(date(2026, 11, 1), date(2026, 11, 2), get=palsu)
    assert cuaca.columns == ["tanggal", "suhu", "hujan"]
    assert cuaca["tanggal"].to_list() == [date(2026, 11, 1), date(2026, 11, 2)]
    assert cuaca["suhu"].to_list() == [30.1, None]
    assert palsu.params["start_date"] == "2026-11-01" and palsu.params["latitude"] == -7.65

def test_ambil_cuaca_status_gagal_jadi_galat():   # status_code 500 → pytest.raises(RuntimeError)

def test_fitur_cuaca_hanya_dari_hari_sebelumnya():
    # 40 hari mulai 1 Okt: hujan = 1.0 tiap hari, suhu = urutan hari (0..39);
    # hari ke-30 (indeks 30) hujannya 100.0
    f = fitur_cuaca(cuaca).row(30, named=True)
    assert f["hujan_7h"] == 7.0 and f["hujan_30h"] == 30.0     # hujan 100 di hari itu tidak ikut
    assert f["suhu_7h"] == 26.0                                 # rata-rata 23..29
    assert fitur_cuaca(cuaca).row(0, named=True)["hujan_7h"] is None

def test_muat_cuaca_menyimpan_salinan(tmp_path):        # berhasil → berkas parquet ada, isi sama
def test_muat_cuaca_gagal_pakai_salinan(tmp_path):      # salinan ada, get melempar → isi salinan
def test_muat_cuaca_gagal_tanpa_salinan(tmp_path):      # → None
```

- [ ] **Step 2:** `cd data-science && .venv/Scripts/python.exe -m pytest tests/test_model_harga.py -q` → FAIL (`ModuleNotFoundError: model_harga`).
- [ ] **Step 3:** Tulis ketiga fungsi + konstanta `URL_CUACA`, `LINTANG = -7.65`, `BUJUR = 112.91` di `model_harga.py` (docstring modul merujuk spec).
- [ ] **Step 4:** Tes yang sama → PASS; lalu suite penuh `.venv/Scripts/python.exe -m pytest -q` → semua lulus (429 + 6).
- [ ] **Step 5: Commit** — `git add data-science/model_harga.py data-science/tests/test_model_harga.py && git commit -m "Model harga: ambil cuaca Open-Meteo, fitur 7/30 hari sebelumnya, salinan cadangan"`

### Task 2: Model Ridge dan kolom `harga_prediksi`

**Files:**
- Modify: `data-science/model_harga.py`, `data-science/requirements.txt` (tambah `scikit-learn>=1.5`)
- Test: `data-science/tests/test_model_harga.py`

**Interfaces:**
- Consumes: `muat_cuaca`, `fitur_cuaca` (Task 1).
- Produces:
  - `HARI_NOL = date(2026, 11, 8)`; `FITUR_KATEGORI = ["sumber", "provinsi_kode"]`; `FITUR_ANGKA = ["berat_gram", "terjual_min", "terjual_kosong", "hari_ke", "hujan_7h", "hujan_30h", "suhu_7h"]`.
  - `gabung_cuaca(baris: pl.DataFrame, fitur: pl.DataFrame) -> pl.DataFrame` — left join per `tanggal`, menambah 3 kolom cuaca.
  - `latih(baris: pl.DataFrame) -> Pipeline` — baris sudah bercuaca. Siapkan: `provinsi_kode` null → `"kosong"`; `terjual_kosong` = 1 kalau `terjual_min` null, lalu `terjual_min` null → 0; `hari_ke` = hari sejak `HARI_NOL`. `ColumnTransformer`: `OneHotEncoder(handle_unknown="ignore")` untuk kategori, `SimpleImputer(strategy="median")` + `StandardScaler()` untuk angka; lalu `Ridge(alpha=1.0)` pada `log(harga_per_kg)`.
  - `prediksi(model: Pipeline, baris: pl.DataFrame) -> pl.Series` — nama `harga_prediksi`, Float64, `exp`, dibulatkan 0 desimal.
  - `tambah_prediksi(baris: pl.DataFrame, fitur: pl.DataFrame | None) -> pl.DataFrame` — `baris` + kolom `harga_prediksi` (Float64). `fitur` None, `baris` kosong, atau galat saat latih → kolom null dan `log.warning`/`log.exception` (pengiriman harga tidak boleh berhenti).
  - `prediksi_harian(baris: pl.DataFrame, berkas: Path, get=requests.get) -> pl.DataFrame` — rentang cuaca `min(tanggal) − 30 hari` s.d. `max(tanggal)`; `muat_cuaca` → `fitur_cuaca` (None kalau cuaca None) → `tambah_prediksi`. Baris kosong → langsung `tambah_prediksi(baris, None)`.

- [ ] **Step 1:** Tambah `scikit-learn>=1.5` ke `requirements.txt`; `.venv/Scripts/python.exe -m pip install "scikit-learn>=1.5"` → terpasang. Kalau sklearn menolak DataFrame polars di `ColumnTransformer`, ubah ke `to_pandas()` di dalam `latih`/`prediksi` dan catat sebagai Ruling.
- [ ] **Step 2: Tulis tes gagal** (baris dibuat langsung sebagai `pl.DataFrame` berkolom `tanggal, sumber, provinsi_kode, berat_gram, terjual_min, harga_per_kg, hujan_7h, hujan_30h, suhu_7h`):

```python
def test_latih_prediksi_panjang_sama_dan_positif():   # 3 produk × 10 hari → len sama, semua > 0
def test_produk_harga_tetap_ditebak_dekat():
    # blibli/prov "35" selalu 30000, tokopedia/prov "31" selalu 50000, 10 hari
    # → setiap tebakan dalam ±10% harga aslinya
def test_kategori_baru_tidak_galat():                  # prediksi baris provinsi "99" yang tak ada saat latih
def test_tambah_prediksi_cuaca_bolong_tetap_jalan():   # hujan_7h null di 2 hari terakhir → 0 null di harga_prediksi
def test_tambah_prediksi_tanpa_cuaca_kolom_kosong():   # fitur None → harga_prediksi semua null, kolom lain sama
def test_prediksi_harian_tanpa_internet_dan_salinan(tmp_path):
    # get melempar, berkas tidak ada → harga_prediksi semua null, jumlah baris sama
def test_prediksi_harian_meminta_cuaca_30_hari_sebelumnya(tmp_path):
    # baris 8 Nov–10 Nov → get palsu menerima start_date "2026-10-09", end_date "2026-11-10"
```

- [ ] **Step 3:** Jalankan `tests/test_model_harga.py` → FAIL (nama belum ada).
- [ ] **Step 4:** Tulis fungsi-fungsi di Interfaces.
- [ ] **Step 5:** Tes file → PASS; suite penuh → lulus.
- [ ] **Step 6: Commit** — `git add data-science/model_harga.py data-science/tests/test_model_harga.py data-science/requirements.txt && git commit -m "Model harga: Ridge pada log harga per kg dengan masukan cuaca, kolom harga_prediksi"`

### Task 3: Kirim ke Supabase + migrasi + catatan

**Files:**
- Modify: `data-science/kirim_supabase.py` (`KOLOM_BARIS`, `main`), `data-science/tests/test_kirim_supabase.py`, `data-science/README.md`, `docs/fitur-yang-perlu-dibuat.md`
- Create: `supabase/migrations/20261210000000_harga_prediksi.sql`

**Interfaces:**
- Consumes: `prediksi_harian(baris, berkas, get)` (Task 2).
- Produces: kolom `harga_prediksi` di data siap kirim dan di salinan `warehouse/terkirim/<host>/`; kolom `public.pasar_manalagi.harga_prediksi double precision`.

- [ ] **Step 1: Tulis tes gagal** di `test_kirim_supabase.py`:
  - fixture `autouse` yang me-monkeypatch `kirim_supabase.prediksi_harian` menjadi `lambda baris, berkas, get=None: tambah_prediksi(baris, None)` (semua tes main tanpa internet);
  - helper `data_dari` memberi `baris` kolom `harga_prediksi` (lewat `tambah_prediksi(baris, None)`);
  - `test_kolom_baris_memuat_harga_prediksi`: `"harga_prediksi" in KOLOM_BARIS` dan nilainya ikut di `untuk_dikirim(...)[0]`;
  - `test_main_menambah_prediksi_sesudah_hitung`: patch `prediksi_harian` jadi pencatat yang mengisi 123.0; jalankan `main(["--coba"])` dengan pola tes main yang sudah ada; pencatat dipanggil sekali dengan `baris` dari `hitung` dan `berkas == GUDANG.parent / "cuaca.parquet"`;
  - `test_salinan_tanpa_harga_prediksi_dianggap_lama(tmp_path)`: parquet terkirim tanpa kolom itu → `baca_terkirim` mengembalikan `None`.
- [ ] **Step 2:** `pytest tests/test_kirim_supabase.py -q` → FAIL.
- [ ] **Step 3:** `KOLOM_BARIS` + `"harga_prediksi"`; `BERKAS_CUACA = GUDANG.parent / "cuaca.parquet"`; di `main`, tepat sesudah `hitung`: `baris = prediksi_harian(baris, BERKAS_CUACA)` (di luar blok `with duckdb`). Migrasi berisi persis:
  `alter table public.pasar_manalagi add column if not exists harga_prediksi double precision;` (+ komentar 1 baris merujuk spec).
  README: baris `model_harga.py` dan `warehouse/cuaca.parquet`; `fitur-yang-perlu-dibuat.md`: fitur 2 "dibangun 10 Des, menunggu rilis".
- [ ] **Step 4:** File tes → PASS; suite penuh → lulus.
- [ ] **Step 5: Uji data asli tanpa mengirim:** `.venv/Scripts/python.exe kirim_supabase.py --coba` → log tanpa galat, menyebut kirim semua (salinan berkolom lama), `warehouse/cuaca.parquet` terbentuk. Lalu skrip sekali-pakai (scratchpad) yang memanggil `hitung` + `prediksi_harian` dan mencetak: jumlah baris, jumlah null `harga_prediksi`, median |tebakan/asli − 1|, dan % baris dalam ±20%. Angka ini masuk laporan akhir (bukan penilaian resmi; latih/uji menyusul).
- [ ] **Step 6: Commit** — `git add data-science/kirim_supabase.py data-science/tests/test_kirim_supabase.py data-science/README.md docs/fitur-yang-perlu-dibuat.md supabase/migrations/20261210000000_harga_prediksi.sql && git commit -m "Kirim Supabase: kolom harga_prediksi dari model harga; migrasi kolom baru"`

### Task 4: Situs — garis B dan centang

**Files:**
- Modify: `src/lib/pasar.ts` (tipe `Produk`, fungsi baru), `src/lib/pasarData.ts:50` (`KOLOM_PRODUK`), `src/app/admin/pasar/page.tsx:149,180`, `src/app/admin/pasar/GrafikLonjakan.tsx`
- Test: `src/lib/pasar.test.ts`

**Interfaces:**
- Consumes: kolom `harga_prediksi` (Task 3).
- Produces:
  - `Produk.harga_prediksi?: number | null` (opsional supaya fixture tes lama tetap sah).
  - `ubahPrediksi(baris: Pick<Produk, "tanggal" | "harga_per_kg" | "harga_prediksi">[], tanggalTitik: string[], satuan: Satuan): (number | null)[]` — per titik: rata-rata `harga_prediksi` dari baris yang berprediksi; dasar = rata-rata **harga asli** titik berdata pertama (sama dengan `ubahRataRata`); hasil `(rata/dasar − 1) × 100`; titik tanpa prediksi = null.
  - `GrafikLonjakan` prop baru `prediksi: (number | null)[]` (sejajar `titik`).

- [ ] **Step 1: Tulis tes gagal** di `pasar.test.ts`, `describe("ubahPrediksi")`:

```ts
// hari: 07 asli 100 tebak 110; 09 asli 110 tebak 100 → [10, null, 0]
// dasar dari harga asli: 07 asli 100 tanpa tebakan; 08 asli 100 tebak 120 → [null, 20]
// bulan: Nov asli 100 tebak 100; Des asli 120 tebak 110 → [0, 10]
// semua harga_prediksi null/undefined → semua null
```

- [ ] **Step 2:** `npx vitest run src/lib/pasar.test.ts` → FAIL (`ubahPrediksi` tidak ada).
- [ ] **Step 3:** Tulis `ubahPrediksi` (pakai ulang kunci periode `labelPeriode` seperti `ubahRataRata`); tipe `Produk` + `KOLOM_PRODUK` (`..., terjual_min, harga_prediksi`); `page.tsx` hitung `prediksi` di sebelah `ubah` dan teruskan ke `GrafikLonjakan`.
- [ ] **Step 4:** `GrafikLonjakan`:
  - `useState(false)` untuk centang; `adaPrediksi = prediksi.some((v) => v !== null)`; tanpa prediksi → centang tidak dirender;
  - centang `Tampilkan prediksi model` di atas `LineChart`; saat menyala, di sebelahnya keterangan kecil: garis biru = "harga rata-rata", garis oranye putus-putus = "prediksi model (belum diuji)" (2 seri → wajib ada keterangan, teks memakai warna tinta, bukan warna seri);
  - `Line dataKey="prediksi"` `stroke={WARNA.oranye}` `strokeWidth={2}` `strokeDasharray="6 4"` `dot={false}` `connectNulls={false}` `isAnimationActive={false}`, hanya saat menyala;
  - `batasAtas` ikut nilai `prediksi` saat menyala;
  - tooltip: baris `{ warna: WARNA.oranye, nama: "prediksi model (belum diuji)", ... }` saat menyala.
- [ ] **Step 5:** `npx vitest run` → semua lulus; `npx tsc --noEmit -p .` → exit 0; `npx eslint src/lib/pasar.ts src/lib/pasar.test.ts src/lib/pasarData.ts src/app/admin/pasar/page.tsx src/app/admin/pasar/GrafikLonjakan.tsx` → exit 0.
- [ ] **Step 6: Commit** — `git add src/lib/pasar.ts src/lib/pasar.test.ts src/lib/pasarData.ts src/app/admin/pasar/page.tsx src/app/admin/pasar/GrafikLonjakan.tsx && git commit -m "Pasar: garis prediksi model (putus-putus, centang mati saat dibuka) di grafik Lonjakan pasar"`

### Task 5: Rilis (setiap langkah butuh izin pengguna)

Urutan spec bagian 6. Berhenti sebelum tiap langkah yang menyentuh produksi.

- [ ] **Step 1:** Minta pengguna menjalankan isi `supabase/migrations/20261210000000_harga_prediksi.sql` di SQL Editor Supabase produksi (atau izin untuk cara yang dipakai migrasi sebelumnya). Bukti: pengguna konfirmasi "Success".
- [ ] **Step 2:** Minta izin push `prediksi-harga` ke `main` (`git push origin prediksi-harga:main`, fast-forward). Tunggu status Vercel `success` (`gh api repos/sulfide21/kebun_ibu/commits/<sha>/status`).
- [ ] **Step 3:** `kirim_supabase.py --semua --coba` → daftar semua tanggal (±33). Minta izin; lalu `kirim_supabase.py --semua` → log "terkirim N tanggal". (`--semua` wajib: lihat Review Focus 5.)
- [ ] **Step 4:** Pengguna membuka `/admin/pasar`, mencentang "Tampilkan prediksi model", mengirim screenshot. Catat hasil di memori handoff.
