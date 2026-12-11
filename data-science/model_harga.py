"""Model harga per kg Mangga Manalagi untuk garis prediksi di grafik "Lonjakan pasar".

Rancangan: docs/superpowers/specs/2026-12-05-prediksi-harga-design.md (cara 1, disetujui 10 Des).
Dipanggil kirim_supabase.py sesudah dashboard_manalagi.hitung: cuaca diambil dari Open-Meteo,
model dilatih ulang pada semua baris situs, dan tebakannya jadi kolom `harga_prediksi`.

Cuaca: satu titik sentra mangga Jatim (Pasuruan). Masukan model hanya dari hari SEBELUM
tanggal harga, karena pengaruh hujan ke harga tertunda.
"""
import logging
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import polars as pl
from curl_cffi import requests
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

log = logging.getLogger("model_harga")

URL_CUACA = "https://archive-api.open-meteo.com/v1/archive"
URL_RAMALAN_CUACA = "https://api.open-meteo.com/v1/forecast"   # ramalan 7 hari (11 Des)
LINTANG = -7.65   # Pasuruan
BUJUR = 112.91
HARI_CUACA = 30   # cuaca diambil sejak 30 hari sebelum tanggal harga pertama (jendela hujan_30h)

# Masukan model (spec 5.1, disetujui pengguna 10 Des). Opsi A (10 Des, sesudah uji 70/20/10):
# + identitas toko dan harga kemarin produk itu (`harga_sebelumnya` dari dashboard_manalagi).
HARI_NOL = date(2026, 11, 8)   # hari_ke = 0 (situs mulai 8 Nov)
FITUR_KATEGORI = ["sumber", "provinsi_kode", "nama_toko"]
FITUR_ANGKA = ["berat_gram", "terjual_min", "terjual_kosong", "hari_ke", "hujan_7h", "hujan_30h", "suhu_7h",
               "log_harga_kemarin", "kemarin_kosong"]
KOLOM_CUACA = ["hujan_7h", "hujan_30h", "suhu_7h"]
ALPHA = 10.0   # dipilih di data uji 20% (1–7 Des) dari 0,01/0,1/1/10/100, uji 70/20/10 urut tanggal 10 Des


def _baca_harian(jawab) -> pl.DataFrame:
    """Jawaban Open-Meteo (arsip atau ramalan) → tanggal, suhu, hujan; status ≠ 200 → RuntimeError."""
    if jawab.status_code != 200:
        raise RuntimeError(f"Open-Meteo menjawab status {jawab.status_code}")
    harian = jawab.json()["daily"]
    return pl.DataFrame({
        "tanggal": harian["time"],
        "suhu": harian["temperature_2m_mean"],
        "hujan": harian["precipitation_sum"],
    }, schema={"tanggal": pl.String, "suhu": pl.Float64, "hujan": pl.Float64}).with_columns(
        pl.col("tanggal").str.to_date())


def _params_dasar() -> dict:
    return {"latitude": LINTANG, "longitude": BUJUR, "daily": "temperature_2m_mean,precipitation_sum",
            "timezone": "Asia/Jakarta"}


def ambil_cuaca(mulai: date, akhir: date, get=requests.get) -> pl.DataFrame:
    """Suhu rata-rata (°C) dan jumlah hujan (mm) harian dari Open-Meteo; nilai kosong dibiarkan null."""
    return _baca_harian(get(URL_CUACA, params={
        **_params_dasar(), "start_date": mulai.isoformat(), "end_date": akhir.isoformat()}, timeout=60))


def ambil_ramalan_cuaca(hari: int = 8, get=requests.get) -> pl.DataFrame:
    """Ramalan cuaca harian Open-Meteo mulai hari ini, `hari` hari (endpoint forecast, maks 16)."""
    return _baca_harian(get(URL_RAMALAN_CUACA, params={**_params_dasar(), "forecast_days": hari}, timeout=60))


def gabung_deret_cuaca(arsip: pl.DataFrame, ramalan: pl.DataFrame | None) -> pl.DataFrame:
    """Deret cuaca arsip + ramalan. Tanggal yang ada di keduanya memakai arsip, kecuali nilai arsip null."""
    if ramalan is None:
        return arsip
    g = arsip.join(ramalan, on="tanggal", how="full", coalesce=True, suffix="_ramalan")
    return g.select(
        "tanggal",
        pl.coalesce("suhu", "suhu_ramalan").alias("suhu"),
        pl.coalesce("hujan", "hujan_ramalan").alias("hujan"),
    ).sort("tanggal")


def fitur_cuaca(cuaca: pl.DataFrame) -> pl.DataFrame:
    """Per tanggal: hujan 7 dan 30 hari sebelumnya (jumlah), suhu 7 hari sebelumnya (rata-rata).

    Jendela [t-n, t-1]; hari itu sendiri tidak ikut. Nilai kosong diabaikan; jendela tanpa nilai = null.
    """
    def jendela(kolom: str, n: int, fungsi: str) -> pl.Expr:
        ukuran = {"by": "tanggal", "window_size": f"{n}d", "closed": "left"}
        isi = pl.col(kolom).is_not_null().cast(pl.Int32).rolling_sum_by(**ukuran)
        nilai = getattr(pl.col(kolom), fungsi)(**ukuran)
        # rolling_sum_by memberi 0 untuk jendela tanpa nilai; harus null supaya tidak dikira kering.
        return pl.when(isi > 0).then(nilai)

    return cuaca.sort("tanggal").select(
        "tanggal",
        jendela("hujan", 7, "rolling_sum_by").alias("hujan_7h"),
        jendela("hujan", 30, "rolling_sum_by").alias("hujan_30h"),
        jendela("suhu", 7, "rolling_mean_by").alias("suhu_7h"),
    )


def _muat(ambil, berkas: Path, nama: str) -> pl.DataFrame | None:
    """`ambil()` lalu simpan salinannya; kalau gagal pakai salinan terakhir, kalau tidak ada None."""
    try:
        cuaca = ambil()
    except Exception as e:
        if berkas.exists():
            log.warning("%s gagal diambil (%s); pakai salinan %s", nama, e, berkas.name)
            return pl.read_parquet(berkas)
        log.warning("%s gagal diambil (%s) dan belum ada salinan", nama, e)
        return None
    try:   # tulis lewat berkas sementara, supaya salinan tidak terpotong kalau laptop mati di tengah
        berkas.parent.mkdir(parents=True, exist_ok=True)
        sementara = berkas.with_suffix(".sementara")
        cuaca.write_parquet(sementara)
        sementara.replace(berkas)
    except OSError as e:
        log.warning("salinan %s gagal ditulis (%s); data hari ini tetap dipakai", nama, e)
    return cuaca


def muat_cuaca(mulai: date, akhir: date, berkas: Path, get=requests.get) -> pl.DataFrame | None:
    """Ambil cuaca arsip dan simpan salinannya; kalau gagal pakai salinan terakhir, kalau tidak ada None."""
    return _muat(lambda: ambil_cuaca(mulai, akhir, get), berkas, "cuaca")


def muat_ramalan_cuaca(berkas: Path, get=requests.get) -> pl.DataFrame | None:
    """Ambil ramalan cuaca 8 hari dan simpan salinannya; pola sama dengan `muat_cuaca`."""
    return _muat(lambda: ambil_ramalan_cuaca(8, get), berkas, "ramalan cuaca")


# ---------------------------------------------------------------- model

def gabung_cuaca(baris: pl.DataFrame, fitur: pl.DataFrame) -> pl.DataFrame:
    """`baris` + kolom hujan_7h, hujan_30h, suhu_7h menurut tanggal (tanggal tanpa cuaca = null)."""
    return baris.join(fitur.select("tanggal", *KOLOM_CUACA), on="tanggal", how="left")


def _masukan(baris: pl.DataFrame) -> pl.DataFrame:
    return baris.select(
        pl.col("sumber"),
        pl.col("provinsi_kode").fill_null("kosong"),
        pl.col("nama_toko").fill_null("kosong"),
        pl.col("berat_gram").cast(pl.Float64),
        pl.col("terjual_min").fill_null(0).cast(pl.Float64),
        pl.col("terjual_min").is_null().cast(pl.Float64).alias("terjual_kosong"),
        (pl.col("tanggal") - pl.lit(HARI_NOL)).dt.total_days().cast(pl.Float64).alias("hari_ke"),
        *[pl.col(k).cast(pl.Float64) for k in KOLOM_CUACA],
        # Hari pertama sebuah produk tidak punya harga kemarin: diisi median oleh SimpleImputer + penanda.
        pl.col("harga_sebelumnya").cast(pl.Float64).log().alias("log_harga_kemarin"),
        pl.col("harga_sebelumnya").is_null().cast(pl.Float64).alias("kemarin_kosong"),
    )


# Model cadangan (11 Des, opsi 3): tanpa harga lama, untuk hari pertama produk (submodel per pola data).
FITUR_ANGKA_0 = [f for f in FITUR_ANGKA if f not in ("log_harga_kemarin", "kemarin_kosong")]


def buat_pipeline(fitur_angka: list[str], alpha: float = ALPHA) -> Pipeline:
    """One-hot `FITUR_KATEGORI` + (imputer median, scaler) `fitur_angka` → Ridge."""
    return Pipeline([
        ("masukan", ColumnTransformer([
            ("kategori", OneHotEncoder(handle_unknown="ignore"), FITUR_KATEGORI),
            ("angka", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), fitur_angka),
        ])),
        ("ridge", Ridge(alpha=alpha)),
    ])


def latih_log(x: pl.DataFrame, harga: pl.Series, fitur_angka: list[str], alpha: float = ALPHA) -> Pipeline:
    """Ridge pada log(harga). exp(tebakan log) mendekati median/rata-rata geometrik, padahal garis A
    rata-rata biasa; faktor smearing Duan (1983) = rata-rata exp(sisaan) disimpan di `faktor_duan_`."""
    model = buat_pipeline(fitur_angka, alpha)
    y = np.log(harga.cast(pl.Float64).to_numpy())
    model.fit(x, y)
    model.faktor_duan_ = float(np.mean(np.exp(y - model.predict(x))))
    return model


def tebak_harga(model: Pipeline, x: pl.DataFrame) -> pl.Series:
    """Tebakan harga per kg (rupiah, dibulatkan) dari masukan `x` yang sudah jadi."""
    faktor = getattr(model, "faktor_duan_", 1.0)
    return pl.Series("harga_prediksi", np.exp(model.predict(x)) * faktor).round(0)


def latih(baris: pl.DataFrame, alpha: float = ALPHA) -> Pipeline:
    """Model utama pada log(harga_per_kg). `baris` sudah bercuaca (gabung_cuaca). Cuaca kosong diisi median."""
    return latih_log(_masukan(baris), baris["harga_per_kg"], FITUR_ANGKA, alpha)


def prediksi(model: Pipeline, baris: pl.DataFrame) -> pl.Series:
    """Tebakan harga per kg (rupiah, dibulatkan), sejajar dengan `baris`."""
    return tebak_harga(model, _masukan(baris))


def tambah_prediksi(baris: pl.DataFrame, fitur: pl.DataFrame | None) -> pl.DataFrame:
    """`baris` + kolom harga_prediksi. Tanpa cuaca, tanpa baris, atau model galat: kolom null,
    supaya pengiriman harga tetap jalan (garis prediksi saja yang tidak tampil).
    Baris tanpa harga kemarin (`harga_sebelumnya` null) ditebak model cadangan tanpa harga lama."""
    kosong = baris.with_columns(pl.lit(None, pl.Float64).alias("harga_prediksi"))
    if fitur is None or baris.is_empty():
        return kosong
    try:
        lengkap = gabung_cuaca(baris, fitur)
        tebak = prediksi(latih(lengkap), lengkap)
        # Pilihan pengguna 11 Des (opsi 3, menggantikan "kosongkan" 10 Des): hari pertama produk
        # ditebak model cadangan yang tidak memakai harga lama sama sekali (Mercaldo & Blume 2020),
        # bukan model utama dengan harga kemarin diisi median (8 Nov: garis B -15%).
        x = _masukan(lengkap)
        cadangan = tebak_harga(latih_log(x, lengkap["harga_per_kg"], FITUR_ANGKA_0), x)
        return baris.with_columns(
            pl.when(pl.col("harga_sebelumnya").is_not_null()).then(tebak).otherwise(cadangan)
            .alias("harga_prediksi"))
    except Exception:
        log.exception("model harga gagal; harga_prediksi dikosongkan")
        return kosong


def prediksi_harian(baris: pl.DataFrame, berkas: Path, get=requests.get) -> pl.DataFrame:
    """Dipanggil kirim_supabase.py: ambil cuaca (salinan di `berkas`), latih, tambah harga_prediksi."""
    if baris.is_empty():
        return tambah_prediksi(baris, None)
    try:   # apa pun yang gagal di sini (mis. salinan rusak) tidak boleh menghentikan kiriman harga
        mulai = baris["tanggal"].min() - timedelta(days=HARI_CUACA)
        cuaca = muat_cuaca(mulai, baris["tanggal"].max(), berkas, get)
        fitur = None if cuaca is None else fitur_cuaca(cuaca)
    except Exception:
        log.exception("cuaca tidak bisa dipakai; harga_prediksi dikosongkan")
        fitur = None
    return tambah_prediksi(baris, fitur)
