"""Tes model_harga.py: cuaca Open-Meteo (tanpa internet) dan model Ridge harga per kg."""
from datetime import date, timedelta

import polars as pl
import pytest

from model_harga import (ambil_cuaca, ambil_ramalan_cuaca, fitur_cuaca, gabung_deret_cuaca, latih, muat_cuaca,
                         muat_ramalan_cuaca, prediksi, prediksi_harian, tambah_prediksi)


class Jawaban:
    def __init__(self, isi: dict, status_code: int = 200):
        self.isi = isi
        self.status_code = status_code

    def json(self) -> dict:
        return self.isi


class GetPalsu:
    """Pengganti requests.get: mencatat params, mengembalikan JSON Open-Meteo buatan."""

    def __init__(self, isi: dict | None = None, status_code: int = 200, galat: Exception | None = None):
        self.isi = isi
        self.status_code = status_code
        self.galat = galat
        self.params: dict | None = None
        self.dipanggil = 0

    def __call__(self, url, params=None, timeout=None):
        self.dipanggil += 1
        self.params = params
        if self.galat:
            raise self.galat
        return Jawaban(self.isi, self.status_code)


def json_cuaca(mulai: date, suhu: list, hujan: list) -> dict:
    hari = [(mulai + timedelta(days=i)).isoformat() for i in range(len(suhu))]
    return {"daily": {"time": hari, "temperature_2m_mean": suhu, "precipitation_sum": hujan}}


def test_ambil_cuaca_membaca_json_open_meteo():
    palsu = GetPalsu(json_cuaca(date(2026, 11, 1), [30.1, None], [0.0, 2.3]))
    cuaca = ambil_cuaca(date(2026, 11, 1), date(2026, 11, 2), get=palsu)
    assert cuaca.columns == ["tanggal", "suhu", "hujan"]
    assert cuaca["tanggal"].to_list() == [date(2026, 11, 1), date(2026, 11, 2)]
    assert cuaca["suhu"].to_list() == [30.1, None]
    assert cuaca["hujan"].to_list() == [0.0, 2.3]
    assert palsu.params["start_date"] == "2026-11-01"
    assert palsu.params["end_date"] == "2026-11-02"
    assert palsu.params["latitude"] == -7.65 and palsu.params["longitude"] == 112.91
    assert palsu.params["timezone"] == "Asia/Jakarta"


def test_ambil_cuaca_status_gagal_jadi_galat():
    with pytest.raises(RuntimeError):
        ambil_cuaca(date(2026, 11, 1), date(2026, 11, 2), get=GetPalsu({}, status_code=500))


def cuaca_40_hari() -> pl.DataFrame:
    mulai = date(2026, 10, 1)
    hujan = [1.0] * 40
    hujan[30] = 100.0
    return pl.DataFrame({
        "tanggal": [mulai + timedelta(days=i) for i in range(40)],
        "suhu": [float(i) for i in range(40)],
        "hujan": hujan,
    })


def test_fitur_cuaca_hanya_dari_hari_sebelumnya():
    f = fitur_cuaca(cuaca_40_hari())
    assert f.columns == ["tanggal", "hujan_7h", "hujan_30h", "suhu_7h"]
    assert f.height == 40
    hari30 = f.row(30, named=True)
    assert hari30["hujan_7h"] == 7.0 and hari30["hujan_30h"] == 30.0   # hujan 100 di hari itu tidak ikut
    assert hari30["suhu_7h"] == 26.0                                    # rata-rata hari 23..29
    assert f.row(0, named=True)["hujan_7h"] is None
    assert f.row(31, named=True)["hujan_7h"] == 106.0                   # hari sesudahnya baru ikut


def test_fitur_cuaca_mengabaikan_nilai_kosong():
    cuaca = cuaca_40_hari().with_columns(
        pl.when(pl.col("tanggal") == date(2026, 10, 30)).then(None).otherwise(pl.col("hujan")).alias("hujan"))
    assert fitur_cuaca(cuaca).row(30, named=True)["hujan_7h"] == 6.0


def test_muat_cuaca_menyimpan_salinan(tmp_path):
    berkas = tmp_path / "cuaca.parquet"
    palsu = GetPalsu(json_cuaca(date(2026, 11, 1), [30.0, 31.0], [0.0, 1.0]))
    cuaca = muat_cuaca(date(2026, 11, 1), date(2026, 11, 2), berkas, get=palsu)
    assert berkas.exists()
    assert pl.read_parquet(berkas).equals(cuaca)


def test_muat_cuaca_gagal_pakai_salinan(tmp_path):
    berkas = tmp_path / "cuaca.parquet"
    lama = pl.DataFrame({"tanggal": [date(2026, 11, 1)], "suhu": [29.5], "hujan": [3.0]})
    lama.write_parquet(berkas)
    cuaca = muat_cuaca(date(2026, 11, 1), date(2026, 11, 2), berkas, get=GetPalsu(galat=OSError("putus")))
    assert cuaca.equals(lama)


def test_muat_cuaca_gagal_tanpa_salinan(tmp_path):
    berkas = tmp_path / "cuaca.parquet"
    assert muat_cuaca(date(2026, 11, 1), date(2026, 11, 2), berkas, get=GetPalsu(galat=OSError("putus"))) is None


# ---------------------------------------------------------------- model

def baris_buatan(produk: list[tuple], hari: int = 10, mulai: date = date(2026, 11, 8)) -> pl.DataFrame:
    """produk = [(produk_key, sumber, provinsi_kode, berat_gram, harga_per_kg)], tiap produk tiap hari.
    Toko = "Toko <produk_key>"; harga_sebelumnya = harga hari sebelumnya (kosong di hari pertama).
    Cuaca dibuat berubah-ubah per hari supaya kolomnya tidak tetap."""
    isi = []
    for i in range(hari):
        for key, sumber, prov, berat, harga in produk:
            isi.append({"tanggal": mulai + timedelta(days=i), "produk_key": key, "sumber": sumber,
                        "nama_toko": f"Toko {key}", "provinsi_kode": prov, "berat_gram": berat,
                        "terjual_min": 10 if i % 2 else None, "harga_per_kg": harga,
                        "harga_sebelumnya": harga if i else None,
                        "hujan_7h": float(i), "hujan_30h": float(3 * i), "suhu_7h": 30.0 + i / 10})
    return pl.DataFrame(isi, schema_overrides={"terjual_min": pl.Int64, "harga_sebelumnya": pl.Int64})


TIGA_PRODUK = [("a", "blibli", "35", 1000, 30000), ("b", "tokopedia", "31", 2000, 50000),
               ("c", "tokopedia", None, 500, 40000)]


def test_latih_prediksi_panjang_sama_dan_positif():
    baris = baris_buatan(TIGA_PRODUK)
    tebak = prediksi(latih(baris), baris)
    assert tebak.name == "harga_prediksi"
    assert tebak.len() == baris.height == 30
    assert (tebak > 0).all()
    assert tebak.null_count() == 0


def test_produk_harga_tetap_ditebak_dekat():
    # 60 hari: ALPHA dipilih untuk ±865 baris; pada 20 baris penahanannya terlalu kuat.
    baris = baris_buatan([("a", "blibli", "35", 1000, 30000), ("b", "tokopedia", "31", 1000, 50000)], hari=60)
    tebak = prediksi(latih(baris), baris)
    galat = (tebak / baris["harga_per_kg"] - 1).abs()
    ada_kemarin = baris["harga_sebelumnya"].is_not_null()
    assert (galat.filter(ada_kemarin) < 0.02).all()
    assert (galat.filter(~ada_kemarin) < 0.15).all()   # hari pertama: tanpa harga kemarin
    assert (tebak == tebak.round(0)).all()   # dibulatkan ke rupiah


def test_kategori_baru_tidak_galat():
    model = latih(baris_buatan(TIGA_PRODUK))
    baru = baris_buatan([("z", "blibli", "99", 1000, 35000)], hari=1)
    assert prediksi(model, baru).null_count() == 0


def cuaca_fitur_untuk(baris: pl.DataFrame) -> pl.DataFrame:
    return baris.select("tanggal", "hujan_7h", "hujan_30h", "suhu_7h").unique("tanggal").sort("tanggal")


def test_tambah_prediksi_cuaca_bolong_tetap_jalan():
    baris = baris_buatan(TIGA_PRODUK)
    fitur = cuaca_fitur_untuk(baris).with_columns(
        pl.when(pl.col("tanggal") >= date(2026, 11, 16)).then(None).otherwise(pl.col("hujan_7h")).alias("hujan_7h"))
    hasil = tambah_prediksi(baris.drop("hujan_7h", "hujan_30h", "suhu_7h"), fitur)
    ada_kemarin = hasil["harga_sebelumnya"].is_not_null()
    assert hasil["harga_prediksi"].filter(ada_kemarin).null_count() == 0
    assert hasil.height == baris.height


def test_tambah_prediksi_tanpa_cuaca_kolom_kosong():
    baris = baris_buatan(TIGA_PRODUK).drop("hujan_7h", "hujan_30h", "suhu_7h")
    hasil = tambah_prediksi(baris, None)
    assert hasil.columns == baris.columns + ["harga_prediksi"]
    assert hasil["harga_prediksi"].dtype == pl.Float64
    assert hasil["harga_prediksi"].null_count() == baris.height
    assert hasil.drop("harga_prediksi").equals(baris)


def test_tambah_prediksi_baris_kosong():
    baris = baris_buatan(TIGA_PRODUK).drop("hujan_7h", "hujan_30h", "suhu_7h").clear()
    hasil = tambah_prediksi(baris, cuaca_fitur_untuk(baris_buatan(TIGA_PRODUK)))
    assert hasil.height == 0 and "harga_prediksi" in hasil.columns


def test_prediksi_harian_tanpa_internet_dan_salinan(tmp_path):
    baris = baris_buatan(TIGA_PRODUK).drop("hujan_7h", "hujan_30h", "suhu_7h")
    hasil = prediksi_harian(baris, tmp_path / "cuaca.parquet", get=GetPalsu(galat=OSError("putus")))
    assert hasil.height == baris.height
    assert hasil["harga_prediksi"].null_count() == baris.height


def test_prediksi_harian_meminta_cuaca_30_hari_sebelumnya(tmp_path):
    baris = baris_buatan(TIGA_PRODUK, hari=3).drop("hujan_7h", "hujan_30h", "suhu_7h")
    mulai = date(2026, 10, 9)
    hari = (date(2026, 11, 10) - mulai).days + 1
    palsu = GetPalsu(json_cuaca(mulai, [30.0] * hari, [float(i % 3) for i in range(hari)]))
    hasil = prediksi_harian(baris, tmp_path / "cuaca.parquet", get=palsu)
    assert palsu.params["start_date"] == "2026-10-09"
    assert palsu.params["end_date"] == "2026-11-10"
    assert hasil["harga_prediksi"].filter(hasil["harga_sebelumnya"].is_not_null()).null_count() == 0


def test_salinan_cuaca_rusak_tidak_menghentikan_kirim(tmp_path):
    """Temuan review 10 Des: salinan parquet terpotong + Open-Meteo gagal → kolom kosong, bukan galat."""
    berkas = tmp_path / "cuaca.parquet"
    berkas.write_bytes(b"PAR1 terpotong")
    baris = baris_buatan(TIGA_PRODUK).drop("hujan_7h", "hujan_30h", "suhu_7h")
    hasil = prediksi_harian(baris, berkas, get=GetPalsu(galat=OSError("putus")))
    assert hasil.height == baris.height
    assert hasil["harga_prediksi"].null_count() == baris.height


# --- 10 Des, opsi A pengguna: harga kemarin + identitas toko; koreksi Duan untuk bias exp(log) ---

def test_harga_kemarin_ikut_dipakai():
    """Harga naik-turun acak (bukan tren waktu) tapi sama dengan harga kemarinnya: tebakan harus
    mengikuti harga kemarin."""
    isi = []
    for i, harga in enumerate([40000, 20000, 60000, 25000, 55000, 30000, 50000, 22000, 58000, 35000] * 6):
        isi.append({"tanggal": date(2026, 11, 8) + timedelta(days=i), "produk_key": "a", "sumber": "tokopedia",
                    "nama_toko": "Toko A", "provinsi_kode": "35", "berat_gram": 1000, "terjual_min": 10,
                    "harga_per_kg": harga, "harga_sebelumnya": harga, "hujan_7h": 1.0, "hujan_30h": 1.0,
                    "suhu_7h": 30.0})
    baris = pl.DataFrame(isi)
    tebak = prediksi(latih(baris), baris)
    assert tebak[2] > 1.8 * tebak[1]   # harga kemarin 60.000 vs 20.000


def test_toko_beda_harga_beda():
    """Dua toko dengan ciri lain sama persis (tanpa harga kemarin): toko mahal ditebak lebih mahal."""
    baris = baris_buatan([("a", "tokopedia", "35", 1000, 30000), ("b", "tokopedia", "35", 1000, 50000)])
    baris = baris.with_columns(pl.lit(None, pl.Int64).alias("harga_sebelumnya"))
    tebak = prediksi(latih(baris), baris)
    assert tebak.filter(baris["produk_key"] == "b").min() > tebak.filter(baris["produk_key"] == "a").max()


def test_koreksi_duan_rata_rata_tebakan_mendekati_rata_rata_asli():
    """Dua produk berciri sama persis (toko sama, tanpa harga kemarin) seharga 20.000 dan 60.000.
    exp(rata-rata log) = rata-rata geometrik ±34.641 (13% di bawah 40.000); koreksi Duan
    mengembalikan rata-rata tebakan ke rata-rata asli."""
    baris = baris_buatan([("a", "tokopedia", "35", 1000, 20000), ("b", "tokopedia", "35", 1000, 60000)])
    baris = baris.with_columns(pl.lit("Toko X").alias("nama_toko"), pl.lit(None, pl.Int64).alias("harga_sebelumnya"),
                               pl.lit(10).cast(pl.Int64).alias("terjual_min"))
    tebak = prediksi(latih(baris), baris)
    assert abs(tebak.mean() / baris["harga_per_kg"].mean() - 1) < 0.02


def test_baris_tanpa_harga_kemarin_ditebak_model_cadangan():
    """Pilihan pengguna 11 Des (opsi 3): hari pertama produk ditebak model cadangan tanpa harga lama
    (submodel per pola data, Mercaldo & Blume 2020), tidak lagi dikosongkan."""
    baris = baris_buatan(TIGA_PRODUK, hari=60)
    fitur = cuaca_fitur_untuk(baris)
    hasil = tambah_prediksi(baris.drop("hujan_7h", "hujan_30h", "suhu_7h"), fitur)
    pertama = hasil.filter(pl.col("harga_sebelumnya").is_null())
    assert pertama.height == 3 and pertama["harga_prediksi"].null_count() == 0
    # model cadangan tanpa harga lama: masih dalam ±25% harga asli untuk data tetap ini
    assert ((pertama["harga_prediksi"] / pertama["harga_per_kg"] - 1).abs() < 0.25).all()


def test_baris_berharga_kemarin_tetap_model_utama():
    baris = baris_buatan(TIGA_PRODUK, hari=60)
    fitur = cuaca_fitur_untuk(baris)
    hasil = tambah_prediksi(baris.drop("hujan_7h", "hujan_30h", "suhu_7h"), fitur)
    utama = prediksi(latih(baris), baris)
    ada = baris["harga_sebelumnya"].is_not_null()
    assert hasil["harga_prediksi"].filter(ada).to_list() == utama.filter(ada).to_list()


# --- 11 Des: ramalan cuaca untuk ramalan harga 7 hari (spec ramalan-7-hari 5.3) ---

def test_ambil_ramalan_cuaca_memakai_forecast_days():
    palsu = GetPalsu(json_cuaca(date(2026, 12, 11), [29.6, 29.2], [5.9, 3.4]))
    cuaca = ambil_ramalan_cuaca(hari=8, get=palsu)
    assert cuaca.columns == ["tanggal", "suhu", "hujan"]
    assert cuaca["tanggal"].to_list() == [date(2026, 12, 11), date(2026, 12, 12)]
    assert palsu.params["forecast_days"] == 8
    assert "start_date" not in palsu.params
    assert palsu.params["latitude"] == -7.65 and palsu.params["longitude"] == 112.91
    assert palsu.params["timezone"] == "Asia/Jakarta"


def test_ambil_ramalan_cuaca_status_gagal_jadi_galat():
    with pytest.raises(RuntimeError):
        ambil_ramalan_cuaca(get=GetPalsu({}, status_code=500))


def test_gabung_deret_cuaca_arsip_didahulukan_kecuali_kosong():
    arsip = pl.DataFrame({"tanggal": [date(2026, 12, 9), date(2026, 12, 10)], "suhu": [30.0, None], "hujan": [1.0, None]})
    ramalan = pl.DataFrame({"tanggal": [date(2026, 12, 10), date(2026, 12, 11)], "suhu": [29.0, 28.0], "hujan": [2.0, 3.0]})
    g = gabung_deret_cuaca(arsip, ramalan)
    assert g["tanggal"].to_list() == [date(2026, 12, 9), date(2026, 12, 10), date(2026, 12, 11)]
    assert g["suhu"].to_list() == [30.0, 29.0, 28.0]
    assert g["hujan"].to_list() == [1.0, 2.0, 3.0]


def test_gabung_deret_cuaca_tanpa_ramalan():
    arsip = pl.DataFrame({"tanggal": [date(2026, 12, 9)], "suhu": [30.0], "hujan": [1.0]})
    assert gabung_deret_cuaca(arsip, None).equals(arsip)


def test_muat_ramalan_cuaca_gagal_tanpa_salinan_none(tmp_path):
    assert muat_ramalan_cuaca(tmp_path / "r.parquet", get=GetPalsu(galat=OSError("putus"))) is None


def test_muat_ramalan_cuaca_gagal_pakai_salinan(tmp_path):
    berkas = tmp_path / "r.parquet"
    pertama = muat_ramalan_cuaca(berkas, get=GetPalsu(json_cuaca(date(2026, 12, 11), [29.6], [5.9])))
    kedua = muat_ramalan_cuaca(berkas, get=GetPalsu(galat=OSError("putus")))
    assert kedua.equals(pertama)
