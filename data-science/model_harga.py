"""Model harga per kg Mangga Manalagi untuk garis prediksi di grafik "Lonjakan pasar".

Rancangan: docs/superpowers/specs/2026-12-05-prediksi-harga-design.md (cara 1, disetujui 10 Des).
Dipanggil kirim_supabase.py sesudah dashboard_manalagi.hitung: cuaca diambil dari Open-Meteo,
model dilatih ulang pada semua baris situs, dan tebakannya jadi kolom `harga_prediksi`.

Cuaca: satu titik sentra mangga Jatim (Pasuruan). Masukan model hanya dari hari SEBELUM
tanggal harga, karena pengaruh hujan ke harga tertunda.
"""
import logging
from datetime import date
from pathlib import Path

import polars as pl
from curl_cffi import requests

log = logging.getLogger("model_harga")

URL_CUACA = "https://archive-api.open-meteo.com/v1/archive"
LINTANG = -7.65   # Pasuruan
BUJUR = 112.91


def ambil_cuaca(mulai: date, akhir: date, get=requests.get) -> pl.DataFrame:
    """Suhu rata-rata (°C) dan jumlah hujan (mm) harian dari Open-Meteo; nilai kosong dibiarkan null."""
    jawab = get(URL_CUACA, params={
        "latitude": LINTANG,
        "longitude": BUJUR,
        "start_date": mulai.isoformat(),
        "end_date": akhir.isoformat(),
        "daily": "temperature_2m_mean,precipitation_sum",
        "timezone": "Asia/Jakarta",
    }, timeout=60)
    if jawab.status_code != 200:
        raise RuntimeError(f"Open-Meteo menjawab status {jawab.status_code}")
    harian = jawab.json()["daily"]
    return pl.DataFrame({
        "tanggal": harian["time"],
        "suhu": harian["temperature_2m_mean"],
        "hujan": harian["precipitation_sum"],
    }, schema={"tanggal": pl.String, "suhu": pl.Float64, "hujan": pl.Float64}).with_columns(
        pl.col("tanggal").str.to_date())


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


def muat_cuaca(mulai: date, akhir: date, berkas: Path, get=requests.get) -> pl.DataFrame | None:
    """Ambil cuaca dan simpan salinannya; kalau gagal pakai salinan terakhir, kalau tidak ada None."""
    try:
        cuaca = ambil_cuaca(mulai, akhir, get)
    except Exception as e:
        if berkas.exists():
            log.warning("cuaca gagal diambil (%s); pakai salinan %s", e, berkas.name)
            return pl.read_parquet(berkas)
        log.warning("cuaca gagal diambil (%s) dan belum ada salinan; prediksi dikosongkan", e)
        return None
    berkas.parent.mkdir(parents=True, exist_ok=True)
    cuaca.write_parquet(berkas)
    return cuaca
