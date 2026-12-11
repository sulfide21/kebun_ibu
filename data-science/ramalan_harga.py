"""Ramalan harga per kg Mangga Manalagi 7 hari ke depan untuk grafik "Lonjakan pasar".

Rancangan: docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md (opsi 3, disetujui 11 Des).
Cara "direct" (Ben Taieb dkk. 2012): satu model Ridge per jarak hari h = 1…7. Model h hanya memakai
harga yang sudah diketahui h hari sebelum tanggal yang ditebak, jadi tidak ada tebakan yang dipakai
ulang sebagai masukan (galat tidak menumpuk). Pipeline Ridge, log harga, dan koreksi Duan sama dengan
model_harga.py.
"""
import logging
import warnings
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

import polars as pl
from curl_cffi import requests
from sklearn.pipeline import Pipeline

from model_harga import (ALPHA, HARI_CUACA, KOLOM_CUACA, fitur_cuaca, gabung_cuaca, gabung_deret_cuaca,
                         latih_log, muat_cuaca, muat_ramalan_cuaca, tebak_harga)

log = logging.getLogger("ramalan_harga")

HARI_RAMALAN = 7
MIN_LATIH = 10   # model h tidak dilatih kalau baris latihnya lebih sedikit dari ini
# Tanpa hari_ke (uji rolling 11 Des, 4 tanggal asal): akurasi pasar 96,06% vs 96,08% dengan hari_ke (sama),
# akurasi produk 95,92% vs 95,49%; tanpa hari_ke model juga tidak menarik tren lurus ke 7 hari depan.
FITUR_ANGKA_H = ["berat_gram", "terjual_min", "terjual_kosong", "hujan_7h", "hujan_30h", "suhu_7h",
                 "log_harga_lama", "jarak_harga"]
KOLOM_RAMALAN = ["tanggal_dasar", "tanggal", "produk_key", "sumber", "nama_toko", "provinsi_kode", "kabkota_kode",
                 "harga_per_kg_dasar", "harga_ramalan", "akurasi_uji"]
SKEMA_RAMALAN = {"tanggal_dasar": pl.Date, "tanggal": pl.Date, "produk_key": pl.String, "sumber": pl.String,
                 "nama_toko": pl.String, "provinsi_kode": pl.String, "kabkota_kode": pl.String,
                 "harga_per_kg_dasar": pl.Float64, "harga_ramalan": pl.Float64, "akurasi_uji": pl.Float64}


@contextmanager
def _cuaca_boleh_kosong():
    """Tanpa cuaca (Open-Meteo dan salinannya gagal) kolom cuaca kosong semua; imputer sklearn melewatinya
    saat fit dan transform, sesuai maksud. Peringatannya diredam supaya log tidak penuh."""
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Skipping features without any observed values")
        yield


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
    with _cuaca_boleh_kosong():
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
        with _cuaca_boleh_kosong():
            tebak = tebak_harga(model, _masukan_h(target))
        bagian.append(target.with_columns(tebak.alias("harga_ramalan")))
    if not bagian:
        return pl.DataFrame(schema={k: SKEMA_RAMALAN[k] for k in kolom})
    return pl.concat(bagian).select([pl.col(k).cast(SKEMA_RAMALAN[k]) for k in kolom])


# ---------------------------------------------------------------- uji rolling origin (Tashman 2000)

MULAI_UJI = date(2026, 12, 1)   # asal uji pertama (spec 5.7)
# Kiriman harian hanya menguji 28 tanggal asal terakhir (temuan review 11 Des): uji dari 1 Des makin lambat
# secara kuadratik (±20 detik di 100 hari, ±3 menit di 1 tahun) dan menenggelamkan pola terbaru.
# evaluasi_ramalan.py tetap menguji seluruh riwayat.
JENDELA_UJI_HARI = 28
KOLOM_UJI = ["h", "akurasi_pasar", "akurasi_pasar_naif", "akurasi_produk", "akurasi_produk_naif", "n_asal"]


def uji_rolling(riwayat_mentah: pl.DataFrame, fitur: pl.DataFrame | None, mulai: date = MULAI_UJI,
                bekukan: bool = True) -> pl.DataFrame:
    """Akurasi (100 − MAPE) ramalan per jarak hari h, dari setiap tanggal asal o (mulai ≤ o ≤ akhir − 7).

    Untuk tiap o: model dilatih hanya dengan data ≤ o, lalu meramal o+1 … o+7.
    Pasar = yang digambar di situs: tebakan A_o × rata(ramalan) / rata(harga dasar), asli A_{o+h}
    (rata-rata semua baris hari itu), naif = A_o ("harga terakhir tetap").
    Produk = produk dasar yang masih ada di o+h; naif = harga dasarnya.
    `bekukan=True`: cuaca sesudah o dianggap tidak diketahui (tanpa bocoran; angka resmi).
    `bekukan=False`: cuaca asli dari arsip (bocoran masa depan; hanya pembanding).
    """
    kosong = pl.DataFrame(schema={"h": pl.Int64, **{k: pl.Float64 for k in KOLOM_UJI[1:-1]}, "n_asal": pl.Int64})
    if riwayat_mentah.is_empty():
        return kosong
    akhir = riwayat_mentah["tanggal"].max()
    rata = dict(riwayat_mentah.group_by("tanggal").agg(pl.col("harga_per_kg").cast(pl.Float64).mean()).iter_rows())
    asli = riwayat_mentah.select("tanggal", "produk_key", pl.col("harga_per_kg").cast(pl.Float64).alias("asli"))
    catat = []
    o = mulai
    while o <= akhir - timedelta(days=HARI_RAMALAN):
        if o in rata:
            r = ramal(riwayat_mentah, fitur, o, bekukan_sesudah=o if bekukan else None)
            for (t,), isi in r.group_by("tanggal"):
                if t not in rata:
                    continue
                h = (t - o).days
                tebak = rata[o] * isi["harga_ramalan"].mean() / isi["harga_per_kg_dasar"].mean()
                catat.append({"h": h, "o": o, "jenis": "pasar", "ape": abs(tebak / rata[t] - 1),
                              "ape_naif": abs(rata[o] / rata[t] - 1)})
                produk = isi.join(asli, on=["tanggal", "produk_key"])
                for b in produk.iter_rows(named=True):
                    catat.append({"h": h, "o": o, "jenis": "produk", "ape": abs(b["harga_ramalan"] / b["asli"] - 1),
                                  "ape_naif": abs(b["harga_per_kg_dasar"] / b["asli"] - 1)})
        o += timedelta(days=1)
    if not catat:
        return kosong
    c = pl.DataFrame(catat)
    akurasi = lambda kolom, jenis: (100 - 100 * pl.col(kolom).filter(pl.col("jenis") == jenis).mean())  # noqa: E731
    return (c.group_by("h").agg(
                akurasi("ape", "pasar").alias("akurasi_pasar"),
                akurasi("ape_naif", "pasar").alias("akurasi_pasar_naif"),
                akurasi("ape", "produk").alias("akurasi_produk"),
                akurasi("ape_naif", "produk").alias("akurasi_produk_naif"),
                pl.col("o").filter(pl.col("jenis") == "pasar").n_unique().cast(pl.Int64).alias("n_asal"))
             .sort("h").select(KOLOM_UJI))


def akurasi_per_h(riwayat_mentah: pl.DataFrame, fitur: pl.DataFrame | None,
                  mulai: date = MULAI_UJI) -> dict[int, float]:
    """{h: akurasi pasar tanpa bocoran cuaca} untuk kolom `akurasi_uji`; {} kalau belum ada tanggal asal.
    Hanya JENDELA_UJI_HARI tanggal asal terakhir yang diuji."""
    if not riwayat_mentah.is_empty():
        akhir = riwayat_mentah["tanggal"].max()
        mulai = max(mulai, akhir - timedelta(days=HARI_RAMALAN + JENDELA_UJI_HARI))
    u = uji_rolling(riwayat_mentah, fitur, mulai=mulai, bekukan=True)
    return {int(h): float(a) for h, a in u.select("h", "akurasi_pasar").iter_rows()}


# ---------------------------------------------------------------- dipanggil kirim_supabase.py

def ramalan_harian(baris: pl.DataFrame, dasar: date | None, berkas_cuaca: Path, berkas_ramalan: Path,
                   get=requests.get) -> pl.DataFrame:
    """Isi tabel `ramalan_manalagi` (kolom KOLOM_RAMALAN) dari `dasar` = tanggal terakhir yang terkirim.

    Cuaca: arsip Open-Meteo + ramalan 8 hari (salinan di `berkas_cuaca` / `berkas_ramalan`); cuaca gagal
    → ramalan tetap dibuat tanpa cuaca. `akurasi_uji` = akurasi pasar uji rolling untuk jarak hari itu.
    `dasar` None, `baris` kosong, atau galat apa pun → tabel kosong, supaya situs tidak menampilkan
    ramalan basi dan kiriman harga tidak terganggu.
    """
    kosong = pl.DataFrame(schema=SKEMA_RAMALAN)
    if dasar is None or baris.is_empty():
        return kosong
    try:
        riwayat = baris.filter(pl.col("tanggal") <= dasar)
        arsip = muat_cuaca(riwayat["tanggal"].min() - timedelta(days=HARI_CUACA), dasar, berkas_cuaca, get)
        depan = muat_ramalan_cuaca(berkas_ramalan, get)
        deret = gabung_deret_cuaca(arsip, depan) if arsip is not None else depan
        fitur = None if deret is None else fitur_cuaca(deret)
        hasil = ramal(riwayat, fitur, dasar)
        akurasi = akurasi_per_h(riwayat, fitur)
        jarak = (pl.col("tanggal") - pl.col("tanggal_dasar")).dt.total_days()
        return hasil.with_columns(
            jarak.replace_strict(akurasi, default=None, return_dtype=pl.Float64).alias("akurasi_uji")
        ).select(KOLOM_RAMALAN)
    except Exception:
        log.exception("ramalan harga gagal; ramalan dikosongkan")
        return kosong
