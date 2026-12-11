"""Uji akurasi ramalan 7 hari (rolling origin) dan model cadangan, dicetak sebagai tabel markdown.

Rancangan: docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md bagian 5.7. Hasilnya dicatat di
docs/model-prediksi-harga.md. Membaca gudang (read-only) dan salinan cuaca warehouse/cuaca.parquet;
tidak memakai internet.

    python evaluasi_ramalan.py
"""
import sys
import warnings

import duckdb
import polars as pl

from dashboard_manalagi import hitung
from evaluasi_model import nilai
from kirim_supabase import BERKAS_CUACA, GUDANG, MULAI_SUPABASE
from model_harga import FITUR_ANGKA_0, _masukan, fitur_cuaca, gabung_cuaca, latih_log, tebak_harga
from ramalan_harga import MULAI_UJI, uji_rolling


def evaluasi_cadangan(baris_bercuaca: pl.DataFrame, hari_awal: int = 7) -> dict:
    """Model cadangan (tanpa harga lama) pada baris hari-pertama produk, uji bertahap per hari:
    untuk tiap tanggal d sesudah `hari_awal` hari pertama, latih dengan semua baris < d, tebak
    produk yang baru muncul di d. (Pembagian 70/20/10 hanya menyisakan 1 baris produk baru.)"""
    hari = sorted(set(baris_bercuaca["tanggal"].to_list()))
    asli, tebak = [], []
    for d in hari[hari_awal:]:
        uji = baris_bercuaca.filter((pl.col("tanggal") == d) & pl.col("harga_sebelumnya").is_null())
        if uji.is_empty():
            continue
        latih = baris_bercuaca.filter(pl.col("tanggal") < d)
        model = latih_log(_masukan(latih), latih["harga_per_kg"], FITUR_ANGKA_0)
        asli += uji["harga_per_kg"].to_list()
        tebak += tebak_harga(model, _masukan(uji)).to_list()
    return nilai(asli, tebak) if asli else {}


def cetak_uji(judul: str, u: pl.DataFrame) -> None:
    print(f"\n{judul}\n")
    print("| h | Akurasi pasar | Pembanding pasar | Akurasi produk | Pembanding produk | Tanggal asal |")
    print("|---|---|---|---|---|---|")
    for b in u.iter_rows(named=True):
        print(f"| +{b['h']} | {b['akurasi_pasar']:.1f}% | {b['akurasi_pasar_naif']:.1f}% | "
              f"{b['akurasi_produk']:.1f}% | {b['akurasi_produk_naif']:.1f}% | {b['n_asal']} |")
    if not u.is_empty():
        print(f"| rata-rata | {u['akurasi_pasar'].mean():.1f}% | {u['akurasi_pasar_naif'].mean():.1f}% | "
              f"{u['akurasi_produk'].mean():.1f}% | {u['akurasi_produk_naif'].mean():.1f}% | |")


def main() -> int:
    warnings.filterwarnings("ignore", category=UserWarning)
    with duckdb.connect(str(GUDANG), read_only=True) as con:
        baris, _ = hitung(con, MULAI_SUPABASE)
    fitur = fitur_cuaca(pl.read_parquet(BERKAS_CUACA))
    print(f"Data {baris['tanggal'].min()} s.d. {baris['tanggal'].max()}, {baris.height} baris; "
          f"tanggal asal mulai {MULAI_UJI}. Pembanding = harga terakhir tetap.")
    cetak_uji("Tanpa bocoran cuaca (cuaca sesudah tanggal asal dianggap tidak diketahui) — angka resmi:",
              uji_rolling(baris, fitur, bekukan=True))
    cetak_uji("Dengan cuaca asli dari arsip (bocoran masa depan) — hanya pembanding:",
              uji_rolling(baris, fitur, bekukan=False))
    m = evaluasi_cadangan(gabung_cuaca(baris, fitur))
    if m:
        print(f"\nModel cadangan (hari pertama produk, uji bertahap per hari sejak hari ke-8): akurasi {m['akurasi']:.1f}%, "
              f"MAPE {m['MAPE']:.1f}%, ±20%: {m['dalam_20']:.0f}% baris, bias {m['bias']:+.1f}%, n = {m['n']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
