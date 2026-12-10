"""Uji akurasi model harga (model_harga.py): pembagian urut tanggal 70% latih / 20% uji / 10% uji akhir.

Urut tanggal, bukan acak: produk yang sama muncul tiap hari, jadi pembagian acak membocorkan harga
hari depan ke data latih. Data uji (20%) dipakai memilih alpha Ridge; uji akhir (10%) dipakai
sekali, dengan model yang dilatih ulang di latih + uji. Angka dihitung pada baris yang ditebak di
situs (ada harga kemarin). Akurasi = 100% - MAPE.

Dokumentasi dan hasil 10 Des: docs/model-prediksi-harga.md.

    python evaluasi_model.py        # dari data-science/; butuh warehouse/cuaca.parquet (dibuat kirim_supabase.py)
"""
import sys
import warnings
from datetime import date

import duckdb
import numpy as np
import polars as pl

from dashboard_manalagi import hitung
from kirim_supabase import BERKAS_CUACA, GUDANG, MULAI_SUPABASE
from model_harga import fitur_cuaca, gabung_cuaca, latih, prediksi

PILIHAN_ALPHA = (0.01, 0.1, 1.0, 10.0, 100.0)


def bagi_urut(tanggal: list[date], latih: float = 0.7, uji: float = 0.2) -> tuple[list[date], list[date], list[date]]:
    """Hari unik terurut dibagi jadi (latih, uji, uji akhir); jumlah hari dibulatkan."""
    hari = sorted(set(tanggal))
    n_latih, n_uji = round(len(hari) * latih), round(len(hari) * uji)
    return hari[:n_latih], hari[n_latih:n_latih + n_uji], hari[n_latih + n_uji:]


def nilai(asli, tebak) -> dict:
    """MAE (Rp/kg), MAPE dan akurasi (%), % baris dalam ±10/±20%, R², bias rata-rata (%), n."""
    asli, tebak = np.asarray(asli, float), np.asarray(tebak, float)
    galat = np.abs(tebak / asli - 1)
    return {
        "MAE": float(np.mean(np.abs(tebak - asli))),
        "MAPE": float(100 * galat.mean()),
        "akurasi": float(100 - 100 * galat.mean()),
        "dalam_10": float(100 * (galat <= 0.10 + 1e-12).mean()),
        "dalam_20": float(100 * (galat <= 0.20 + 1e-12).mean()),
        "R2": float(1 - ((asli - tebak) ** 2).sum() / ((asli - asli.mean()) ** 2).sum()),
        "bias": float(100 * (tebak.mean() / asli.mean() - 1)),
        "n": int(len(asli)),
    }


def _ditebak(df: pl.DataFrame) -> pl.DataFrame:
    return df.filter(pl.col("harga_sebelumnya").is_not_null())


def evaluasi(baris: pl.DataFrame) -> list[tuple[str, str, dict]]:
    """[(bagian, model, angka)] untuk `baris` yang sudah bercuaca (gabung_cuaca)."""
    h_latih, h_uji, h_akhir = bagi_urut(baris["tanggal"].to_list())
    bagian = lambda hh: baris.filter(pl.col("tanggal").is_in(hh))   # noqa: E731
    d_latih, d_uji, d_akhir = bagian(h_latih), bagian(h_uji), bagian(h_akhir)
    hasil = []

    def bandingkan(nama: str, latih_df: pl.DataFrame, uji_df: pl.DataFrame, alpha: float) -> dict:
        u = _ditebak(uji_df)
        m = nilai(u["harga_per_kg"], prediksi(latih(latih_df, alpha), u))
        hasil.append((nama, f"Ridge alpha={alpha:g}", m))
        return m

    per_alpha = {a: bandingkan("uji", d_latih, d_uji, a) for a in PILIHAN_ALPHA}
    terbaik = min(per_alpha, key=lambda a: per_alpha[a]["MAPE"])
    for nama, latih_df, uji_df in (("uji", d_latih, d_uji), ("uji akhir", pl.concat([d_latih, d_uji]), d_akhir)):
        if nama == "uji akhir":
            bandingkan(nama, latih_df, uji_df, terbaik)
        u = _ditebak(uji_df)
        hasil.append((nama, "pembanding: median harga latih",
                      nilai(u["harga_per_kg"], [latih_df["harga_per_kg"].median()] * u.height)))
        hasil.append((nama, "pembanding: harga kemarin", nilai(u["harga_per_kg"], u["harga_sebelumnya"])))
    return hasil


def main() -> int:
    warnings.filterwarnings("ignore", category=UserWarning)
    with duckdb.connect(str(GUDANG), read_only=True) as con:
        baris, _ = hitung(con, MULAI_SUPABASE)
    baris = gabung_cuaca(baris, fitur_cuaca(pl.read_parquet(BERKAS_CUACA)))
    h_latih, h_uji, h_akhir = bagi_urut(baris["tanggal"].to_list())
    for nama, hh in (("latih", h_latih), ("uji", h_uji), ("uji akhir", h_akhir)):
        print(f"{nama}: {hh[0]} s.d. {hh[-1]} ({len(hh)} hari, "
              f"{baris.filter(pl.col('tanggal').is_in(hh)).height} baris)")
    print("\n| Bagian | Model | Akurasi | MAPE | MAE (Rp/kg) | ±10% | ±20% | R² | Bias | Baris |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    for nama, model, m in evaluasi(baris):
        print(f"| {nama} | {model} | {m['akurasi']:.1f}% | {m['MAPE']:.1f}% | {m['MAE']:,.0f} | "
              f"{m['dalam_10']:.0f}% | {m['dalam_20']:.0f}% | {m['R2']:.3f} | {m['bias']:+.1f}% | {m['n']} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
