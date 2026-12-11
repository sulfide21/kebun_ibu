"""Data buatan bersama untuk tes model_harga.py dan ramalan_harga.py."""
from datetime import date, timedelta

import polars as pl


def baris_buatan(produk: list[tuple], hari: int = 10, mulai: date = date(2026, 11, 8)) -> pl.DataFrame:
    """produk = [(produk_key, sumber, provinsi_kode, berat_gram, harga_per_kg)], tiap produk tiap hari.
    Toko = "Toko <produk_key>"; harga_sebelumnya = harga hari sebelumnya (kosong di hari pertama).
    Cuaca dibuat berubah-ubah per hari supaya kolomnya tidak tetap."""
    isi = []
    for i in range(hari):
        for key, sumber, prov, berat, harga in produk:
            isi.append({"tanggal": mulai + timedelta(days=i), "produk_key": key, "sumber": sumber,
                        "nama_toko": f"Toko {key}", "provinsi_kode": prov,
                        "kabkota_kode": None if prov is None else f"{prov}.01", "berat_gram": berat,
                        "terjual_min": 10 if i % 2 else None, "harga_per_kg": harga,
                        "harga_sebelumnya": harga if i else None,
                        "hujan_7h": float(i), "hujan_30h": float(3 * i), "suhu_7h": 30.0 + i / 10})
    return pl.DataFrame(isi, schema_overrides={"terjual_min": pl.Int64, "harga_sebelumnya": pl.Int64})


TIGA_PRODUK = [("a", "blibli", "35", 1000, 30000), ("b", "tokopedia", "31", 2000, 50000),
               ("c", "tokopedia", None, 500, 40000)]


def cuaca_fitur_untuk(baris: pl.DataFrame) -> pl.DataFrame:
    return baris.select("tanggal", "hujan_7h", "hujan_30h", "suhu_7h").unique("tanggal").sort("tanggal")
