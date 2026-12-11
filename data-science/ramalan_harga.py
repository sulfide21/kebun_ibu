"""Ramalan harga per kg Mangga Manalagi 7 hari ke depan untuk grafik "Lonjakan pasar".

Rancangan: docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md (opsi 3, disetujui 11 Des).
Cara "direct" (Ben Taieb dkk. 2012): satu model Ridge per jarak hari h = 1…7. Model h hanya memakai
harga yang sudah diketahui h hari sebelum tanggal yang ditebak, jadi tidak ada tebakan yang dipakai
ulang sebagai masukan (galat tidak menumpuk). Pipeline Ridge, log harga, dan koreksi Duan sama dengan
model_harga.py.
"""
import logging
from datetime import date, timedelta

import polars as pl
from sklearn.pipeline import Pipeline

from model_harga import ALPHA, HARI_NOL, KOLOM_CUACA, gabung_cuaca, latih_log, tebak_harga

log = logging.getLogger("ramalan_harga")

HARI_RAMALAN = 7
MIN_LATIH = 10   # model h tidak dilatih kalau baris latihnya lebih sedikit dari ini
FITUR_ANGKA_H = ["berat_gram", "terjual_min", "terjual_kosong", "hari_ke", "hujan_7h", "hujan_30h", "suhu_7h",
                 "log_harga_lama", "jarak_harga"]
KOLOM_RAMALAN = ["tanggal_dasar", "tanggal", "produk_key", "sumber", "nama_toko", "provinsi_kode", "kabkota_kode",
                 "harga_per_kg_dasar", "harga_ramalan", "akurasi_uji"]
SKEMA_RAMALAN = {"tanggal_dasar": pl.Date, "tanggal": pl.Date, "produk_key": pl.String, "sumber": pl.String,
                 "nama_toko": pl.String, "provinsi_kode": pl.String, "kabkota_kode": pl.String,
                 "harga_per_kg_dasar": pl.Float64, "harga_ramalan": pl.Float64, "akurasi_uji": pl.Float64}


def tambah_harga_lama(baris: pl.DataFrame, h: int) -> pl.DataFrame:
    """`baris` + `harga_lama` (harga produk yang sama pada tanggal terakhir ≤ tanggal − h), `jarak_harga`
    (hari antara keduanya) dan `terjual_lama` (terjual_min di tanggal itu). Tidak ada → null.
    Produk yang tidak muncul tiap hari tetap dapat harga terakhirnya, bukan harga baris sebelumnya."""
    lama = (baris.select(pl.col("produk_key"), pl.col("tanggal").alias("_tanggal_lama"),
                         pl.col("harga_per_kg").alias("harga_lama"), pl.col("terjual_min").alias("terjual_lama"))
                 .sort("_tanggal_lama"))
    kiri = (baris.with_row_index("_urut")
                 .with_columns((pl.col("tanggal") - pl.duration(days=h)).alias("_batas"))
                 .sort("_batas"))
    return (kiri.join_asof(lama, left_on="_batas", right_on="_tanggal_lama", by="produk_key", strategy="backward",
                                check_sortedness=False)   # kedua sisi sudah diurutkan di atas
                .with_columns((pl.col("tanggal") - pl.col("_tanggal_lama")).dt.total_days().cast(pl.Float64)
                              .alias("jarak_harga"))
                .sort("_urut")
                .drop("_urut", "_batas", "_tanggal_lama"))


def _masukan_h(baris: pl.DataFrame) -> pl.DataFrame:
    return baris.select(
        pl.col("sumber"),
        pl.col("provinsi_kode").fill_null("kosong"),
        pl.col("nama_toko").fill_null("kosong"),
        pl.col("berat_gram").cast(pl.Float64),
        pl.col("terjual_lama").fill_null(0).cast(pl.Float64).alias("terjual_min"),
        pl.col("terjual_lama").is_null().cast(pl.Float64).alias("terjual_kosong"),
        (pl.col("tanggal") - pl.lit(HARI_NOL)).dt.total_days().cast(pl.Float64).alias("hari_ke"),
        *[pl.col(k).cast(pl.Float64) for k in KOLOM_CUACA],
        pl.col("harga_lama").cast(pl.Float64).log().alias("log_harga_lama"),
        pl.col("jarak_harga"),
    )


def latih_h(riwayat: pl.DataFrame, h: int, alpha: float = ALPHA) -> Pipeline | None:
    """Model jarak hari h. `riwayat` sudah bercuaca; dilatih pada baris yang punya harga ≥ h hari sebelumnya.
    None kalau baris latih kurang dari MIN_LATIH."""
    latih = tambah_harga_lama(riwayat, h).filter(pl.col("harga_lama").is_not_null())
    if latih.height < MIN_LATIH:
        return None
    return latih_log(_masukan_h(latih), latih["harga_per_kg"], FITUR_ANGKA_H, alpha)


def _bercuaca(baris: pl.DataFrame, fitur: pl.DataFrame | None) -> pl.DataFrame:
    baris = baris.drop([k for k in KOLOM_CUACA if k in baris.columns])
    if fitur is None:
        return baris.with_columns([pl.lit(None, pl.Float64).alias(k) for k in KOLOM_CUACA])
    return gabung_cuaca(baris, fitur)


def ramal(riwayat: pl.DataFrame, fitur: pl.DataFrame | None, dasar: date,
          bekukan_sesudah: date | None = None) -> pl.DataFrame:
    """Ramalan h = 1…7 hari sesudah `dasar` untuk setiap produk yang ada di `riwayat` pada `dasar`.

    `riwayat` = baris dari dashboard_manalagi.hitung (tanpa kolom cuaca); hanya tanggal ≤ `dasar` dipakai.
    `fitur` = fitur_cuaca (boleh mencakup tanggal depan dari ramalan cuaca); None → cuaca kosong.
    `bekukan_sesudah` (uji rolling origin): cuaca tanggal > bekukan_sesudah + 1 dianggap tidak diketahui,
    karena jendela cuacanya menyentuh hari sesudah tanggal itu.
    Kolom = KOLOM_RAMALAN tanpa `akurasi_uji`; h tanpa model (data kurang) dilewati.
    """
    kolom = KOLOM_RAMALAN[:-1]
    r = riwayat.filter(pl.col("tanggal") <= dasar)
    latih = _bercuaca(r, fitur)
    pada_dasar = r.filter(pl.col("tanggal") == dasar)
    bagian = []
    for h in range(1, HARI_RAMALAN + 1):
        if pada_dasar.is_empty():
            break
        model = latih_h(latih, h)
        if model is None:
            continue
        target = pada_dasar.with_columns(
            pl.lit(dasar).alias("tanggal_dasar"),
            (pl.col("tanggal") + pl.duration(days=h)).alias("tanggal"),
            pl.col("harga_per_kg").cast(pl.Float64).alias("harga_per_kg_dasar"),
            pl.col("harga_per_kg").alias("harga_lama"),
            pl.col("terjual_min").alias("terjual_lama"),
            pl.lit(float(h)).alias("jarak_harga"),
        )
        target = _bercuaca(target, fitur)
        if bekukan_sesudah is not None:
            batas = bekukan_sesudah + timedelta(days=1)
            target = target.with_columns([pl.when(pl.col("tanggal") <= batas).then(pl.col(k)).alias(k)
                                          for k in KOLOM_CUACA])
        bagian.append(target.with_columns(tebak_harga(model, _masukan_h(target)).alias("harga_ramalan")))
    if not bagian:
        return pl.DataFrame(schema={k: SKEMA_RAMALAN[k] for k in kolom})
    return pl.concat(bagian).select([pl.col(k).cast(SKEMA_RAMALAN[k]) for k in kolom])
