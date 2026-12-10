"""Tes evaluasi_model.py: pembagian urut tanggal 70/20/10 dan angka akurasi."""
from datetime import date, timedelta

import pytest

from evaluasi_model import bagi_urut, nilai


def hari(n: int) -> list[date]:
    return [date(2026, 11, 8) + timedelta(days=i) for i in range(n)]


def test_bagi_urut_33_hari_jadi_23_7_3():
    latih, uji, akhir = bagi_urut(hari(33))
    assert (len(latih), len(uji), len(akhir)) == (23, 7, 3)
    assert latih[-1] < uji[0] and uji[-1] < akhir[0]          # tidak ada hari depan di latih
    assert latih + uji + akhir == hari(33)


def test_bagi_urut_mengurutkan_dan_membuang_duplikat():
    acak = list(reversed(hari(10))) + hari(10)
    latih, uji, akhir = bagi_urut(acak)
    assert (len(latih), len(uji), len(akhir)) == (7, 2, 1)
    assert latih[0] == date(2026, 11, 8)


def test_nilai_angka_dasar():
    m = nilai([100, 200], [110, 180])
    assert m["MAE"] == pytest.approx(15)
    assert m["MAPE"] == pytest.approx(10)
    assert m["akurasi"] == pytest.approx(90)
    assert m["dalam_10"] == pytest.approx(100)                # tepat 10% masih dihitung masuk
    assert m["bias"] == pytest.approx((290 / 300 - 1) * 100)
    assert m["n"] == 2
