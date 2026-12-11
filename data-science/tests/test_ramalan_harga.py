"""Tes ramalan_harga.py: model per jarak hari (h = 1…7) dan ramalan 7 hari (spec ramalan-7-hari)."""
from datetime import date, timedelta

import polars as pl

from ramalan_harga import KOLOM_RAMALAN, latih_h, ramal, tambah_harga_lama
from tests.bantu_model import TIGA_PRODUK, baris_buatan, cuaca_fitur_untuk

CUACA = ["hujan_7h", "hujan_30h", "suhu_7h"]


def mentah(baris: pl.DataFrame) -> pl.DataFrame:
    return baris.drop(CUACA)


def test_harga_lama_melompati_jeda():
    b = baris_buatan([("a", "blibli", "35", 1000, 30000)], hari=5)
    b = b.filter(pl.col("tanggal").is_in([date(2026, 11, 8), date(2026, 11, 9), date(2026, 11, 12)]))
    b = b.with_columns(pl.Series("harga_per_kg", [30000, 31000, 32000]))
    hasil = tambah_harga_lama(b, 2)
    akhir = hasil.filter(pl.col("tanggal") == date(2026, 11, 12)).row(0, named=True)
    assert akhir["harga_lama"] == 31000          # tgl 9 (terakhir ≤ tgl 10), bukan tgl 8
    assert akhir["jarak_harga"] == 3.0
    assert hasil["tanggal"].to_list() == b["tanggal"].to_list()   # urutan asli tetap


def test_harga_lama_kosong_kalau_belum_ada():
    hasil = tambah_harga_lama(baris_buatan(TIGA_PRODUK, hari=5), 7)
    assert hasil["harga_lama"].null_count() == hasil.height


def test_latih_h_none_kalau_data_kurang():
    assert latih_h(baris_buatan(TIGA_PRODUK, hari=5), h=7) is None


def test_ramal_tujuh_hari_per_produk_dasar():
    b = baris_buatan(TIGA_PRODUK, hari=60)
    akhir = b["tanggal"].max()
    r = ramal(mentah(b), cuaca_fitur_untuk(b), dasar=akhir)
    assert r.columns == KOLOM_RAMALAN[:-1]
    assert r.height == 3 * 7
    assert sorted(set(r["tanggal"])) == [akhir + timedelta(days=h) for h in range(1, 8)]
    assert (r["tanggal_dasar"] == akhir).all()
    assert r.filter(pl.col("produk_key") == "a")["kabkota_kode"].to_list() == ["35.01"] * 7


def test_ramal_harga_tetap_ramalan_dekat():
    b = baris_buatan(TIGA_PRODUK, hari=60)
    r = ramal(mentah(b), cuaca_fitur_untuk(b), dasar=b["tanggal"].max())
    assert ((r["harga_ramalan"] / r["harga_per_kg_dasar"] - 1).abs() < 0.02).all()


def test_ramal_tanpa_cuaca_tetap_jalan():
    b = baris_buatan(TIGA_PRODUK, hari=60)
    assert ramal(mentah(b), None, dasar=b["tanggal"].max()).height == 21


def test_ramal_h_tanpa_model_dilewati():
    # 5 hari × 3 produk: h=1 punya 12 baris latih, h=2 hanya 9 (< 10) → hanya h=1 diramal
    b = baris_buatan(TIGA_PRODUK, hari=5)
    akhir = b["tanggal"].max()
    r = ramal(mentah(b), None, dasar=akhir)
    assert sorted(set(r["tanggal"])) == [akhir + timedelta(days=1)]


def test_ramal_produk_hilang_sebelum_dasar_tidak_diramal():
    b = baris_buatan(TIGA_PRODUK + [("d", "blibli", "35", 1000, 35000)], hari=60)
    b = b.filter((pl.col("produk_key") != "d") | (pl.col("tanggal") < date(2026, 12, 1)))
    r = ramal(mentah(b), None, dasar=b["tanggal"].max())
    assert "d" not in r["produk_key"].to_list()


def test_ramal_kosong_berskema():
    b = baris_buatan(TIGA_PRODUK, hari=2)
    r = ramal(mentah(b), None, dasar=b["tanggal"].max())
    assert r.is_empty() and r.columns == KOLOM_RAMALAN[:-1]


def test_ramal_hanya_memakai_data_sampai_dasar():
    b = baris_buatan(TIGA_PRODUK, hari=60)
    dasar = date(2026, 12, 1)
    r = ramal(mentah(b), None, dasar=dasar)
    assert (r["tanggal_dasar"] == dasar).all()
    assert r["tanggal"].min() == dasar + timedelta(days=1)
