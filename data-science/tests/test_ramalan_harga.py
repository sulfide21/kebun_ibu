"""Tes ramalan_harga.py: model per jarak hari (h = 1…7) dan ramalan 7 hari (spec ramalan-7-hari)."""
from datetime import date, timedelta

import polars as pl

from ramalan_harga import KOLOM_RAMALAN, akurasi_per_h, latih_h, ramal, tambah_harga_lama, uji_rolling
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


# --- uji rolling origin (Tashman 2000), spec 5.7 ---

def test_uji_rolling_harga_tetap_akurasi_tinggi_dan_naif_100():
    b = baris_buatan(TIGA_PRODUK, hari=45)                    # 8 Nov … 22 Des
    u = uji_rolling(mentah(b), cuaca_fitur_untuk(b), mulai=date(2026, 12, 8))
    assert u.columns == ["h", "akurasi_pasar", "akurasi_pasar_naif", "akurasi_produk", "akurasi_produk_naif", "n_asal"]
    assert u["h"].to_list() == list(range(1, 8))
    assert (u["n_asal"] == 8).all()                           # asal 8 … 15 Des
    assert (u["akurasi_pasar_naif"] == 100).all()
    assert (u["akurasi_produk_naif"] == 100).all()
    assert (u["akurasi_pasar"] > 97).all()
    assert (u["akurasi_produk"] > 97).all()


def test_uji_rolling_tanpa_asal_kosong():
    b = baris_buatan(TIGA_PRODUK, hari=10)
    u = uji_rolling(mentah(b), None, mulai=b["tanggal"].max())
    assert u.is_empty() and "akurasi_pasar" in u.columns


def hujan_menentukan_harga() -> pl.DataFrame:
    """Harga naik 50% di hari yang hujan_7h-nya 10 (hari ganjil): cuaca sangat menentukan harga."""
    b = baris_buatan(TIGA_PRODUK, hari=45)
    hari = (pl.col("tanggal") - pl.lit(date(2026, 11, 8))).dt.total_days()
    return b.with_columns((hari % 2 * 10.0).alias("hujan_7h")).with_columns(
        (pl.col("harga_per_kg") * (1 + pl.col("hujan_7h") / 20)).cast(pl.Int64).alias("harga_per_kg"))


def test_uji_rolling_bekukan_mengosongkan_cuaca_sesudah_asal():
    b = hujan_menentukan_harga()
    beku = uji_rolling(mentah(b), cuaca_fitur_untuk(b), mulai=date(2026, 12, 8), bekukan=True)
    asli = uji_rolling(mentah(b), cuaca_fitur_untuk(b), mulai=date(2026, 12, 8), bekukan=False)
    # h=1: jendela cuaca berakhir di hari asal, jadi sama; h≥2: cuaca asli (bocoran) lebih akurat
    assert beku["akurasi_pasar"][0] == asli["akurasi_pasar"][0]
    assert (asli["akurasi_pasar"][1:] > beku["akurasi_pasar"][1:]).all()


def test_akurasi_per_h_dict():
    b = baris_buatan(TIGA_PRODUK, hari=45)
    a = akurasi_per_h(mentah(b), cuaca_fitur_untuk(b), mulai=date(2026, 12, 8))
    assert sorted(a) == list(range(1, 8))
    assert all(isinstance(v, float) for v in a.values())
    assert akurasi_per_h(mentah(baris_buatan(TIGA_PRODUK, hari=10)), None) == {}


# --- ramalan_harian (dipanggil kirim_supabase.py), spec 5.5 ---

from tests.test_model_harga import GetPalsu, json_cuaca   # noqa: E402


def test_ramalan_harian_galat_jadi_kosong_berskema(tmp_path):
    from ramalan_harga import ramalan_harian
    rusak = mentah(baris_buatan(TIGA_PRODUK, hari=60)).drop("berat_gram")
    r = ramalan_harian(rusak, rusak["tanggal"].max(), tmp_path / "a.parquet", tmp_path / "b.parquet",
                       get=GetPalsu(galat=OSError("putus")))
    assert r.is_empty() and r.columns == KOLOM_RAMALAN


def test_ramalan_harian_tanpa_dasar_kosong(tmp_path):
    from ramalan_harga import ramalan_harian
    b = mentah(baris_buatan(TIGA_PRODUK, hari=60))
    r = ramalan_harian(b, None, tmp_path / "a.parquet", tmp_path / "b.parquet", get=GetPalsu(galat=OSError()))
    assert r.is_empty() and r.columns == KOLOM_RAMALAN


def test_ramalan_harian_isi_akurasi_per_h(tmp_path, monkeypatch):
    import ramalan_harga
    monkeypatch.setattr(ramalan_harga, "akurasi_per_h", lambda riwayat, fitur: {1: 95.0})
    b = mentah(baris_buatan(TIGA_PRODUK, hari=60))
    dasar = b["tanggal"].max()
    palsu = GetPalsu(json_cuaca(date(2026, 10, 1), [30.0] * 120, [2.0] * 120))
    r = ramalan_harga.ramalan_harian(b, dasar, tmp_path / "a.parquet", tmp_path / "b.parquet", get=palsu)
    assert r.columns == KOLOM_RAMALAN and r.height == 21
    satu = r.filter(pl.col("tanggal") == dasar + timedelta(days=1))
    assert satu["akurasi_uji"].to_list() == [95.0] * 3
    assert r.filter(pl.col("tanggal") > dasar + timedelta(days=1))["akurasi_uji"].null_count() == 18
    assert (tmp_path / "b.parquet").exists()              # salinan ramalan cuaca ditulis


def test_ramalan_harian_cuaca_gagal_tetap_meramal(tmp_path):
    from ramalan_harga import ramalan_harian
    b = mentah(baris_buatan(TIGA_PRODUK, hari=60))
    r = ramalan_harian(b, b["tanggal"].max(), tmp_path / "a.parquet", tmp_path / "b.parquet",
                       get=GetPalsu(galat=OSError("putus")))
    assert r.height == 21


def test_akurasi_per_h_asal_dibatasi_28_hari_terakhir(monkeypatch):
    """Temuan review 11 Des: uji dari 1 Des tiap kiriman makin lambat (kuadratik). Asal dibatasi ke
    28 hari terakhir yang bisa diuji, jadi waktunya tetap dan akurasi mengikuti pola terbaru."""
    import ramalan_harga
    dicatat = {}
    asli = ramalan_harga.uji_rolling

    def uji_palsu(riwayat, fitur, mulai, bekukan):
        dicatat["mulai"] = mulai
        return asli(riwayat, fitur, mulai=mulai, bekukan=bekukan)

    monkeypatch.setattr(ramalan_harga, "uji_rolling", uji_palsu)
    b = baris_buatan(TIGA_PRODUK, hari=60)                    # 8 Nov … 6 Jan; batas = 2 Des > 20 Nov
    akhir = b["tanggal"].max()
    ramalan_harga.akurasi_per_h(mentah(b), None, mulai=date(2026, 11, 20))
    assert dicatat["mulai"] == akhir - timedelta(days=7 + 28)
    ramalan_harga.akurasi_per_h(mentah(b), None, mulai=akhir - timedelta(days=10))
    assert dicatat["mulai"] == akhir - timedelta(days=10)    # mulai yang lebih baru tetap dipakai
