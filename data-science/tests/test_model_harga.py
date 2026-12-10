"""Tes model_harga.py: cuaca Open-Meteo (tanpa internet) dan model Ridge harga per kg."""
from datetime import date, timedelta

import polars as pl
import pytest

from model_harga import ambil_cuaca, fitur_cuaca, muat_cuaca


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
