import json
from datetime import date, timedelta

import polars as pl
import pytest

from dashboard_manalagi import hitung
from kirim_supabase import (
    KOLOM_BARIS, KOLOM_HARIAN, baca_terkirim, kelompokkan, muatan, simpan_terkirim,
    tanggal_berubah, untuk_dikirim,
)
from tests.conftest import MULAI_TES
from model_harga import tambah_prediksi


@pytest.fixture(autouse=True)
def tanpa_cuaca(monkeypatch):
    """Tes main tidak boleh memanggil Open-Meteo: prediksi diganti kolom kosong."""
    import kirim_supabase
    monkeypatch.setattr(kirim_supabase, "prediksi_harian", lambda baris, berkas, get=None: tambah_prediksi(baris, None))


def j(hari: int) -> date:
    return date(2026, 1, hari)


def data_dari(buat_gudang, harga: dict[tuple[str, int], int]):
    """Data siap kirim dari {(produk_key, hari Januari): harga_per_kg}."""
    con = buat_gudang([{"tanggal": j(h), "produk_key": k, "harga_per_kg": v} for (k, h), v in harga.items()])
    baris, harian = hitung(con, MULAI_TES)
    return untuk_dikirim(tambah_prediksi(baris, None), harian)


def datar(produk: str, hari) -> dict:
    return {(produk, h): 10_000 for h in hari}


def test_untuk_dikirim_hanya_kolom_disetujui(buat_gudang):
    baris, harian = data_dari(buat_gudang, datar("a", range(1, 6)))

    assert baris.columns == KOLOM_BARIS
    assert harian.columns == KOLOM_HARIAN


def test_tanpa_salinan_semua_tanggal(buat_gudang):
    data = data_dari(buat_gudang, datar("a", (1, 2, 3)))

    assert tanggal_berubah(data, None) == [j(1), j(2), j(3)]


def test_hitungan_sama_tidak_ada_yang_berubah(buat_gudang):
    harga = {**datar("a", range(1, 10)), ("b", 1): 21_000, ("b", 4): 23_500, ("b", 9): 19_999,
             ("c", 2): 33_333, ("c", 3): 34_567}
    pertama = data_dari(buat_gudang, harga)
    kedua = data_dari(buat_gudang, harga)   # koneksi baru, seperti jalan 12:00 sesudah 06:00

    assert tanggal_berubah(kedua, pertama) == []


def test_tanggal_susulan_mengubah_tanggal_sesudahnya(buat_gudang):
    lama = data_dari(buat_gudang, datar("a", (1, 2, 4, 5)))
    baru = data_dari(buat_gudang, datar("a", (1, 2, 3, 4, 5)))

    # 3 Jan baru; 4 Jan kini punya 3 hari dalam jendela, jadi rasio_jendela terisi.
    # 5 Jan sudah punya 3 hari (1, 2, 4) sebelumnya, nilainya tidak berubah.
    assert tanggal_berubah(baru, lama) == [j(3), j(4)]


def test_tanggal_yang_hilang_ikut_berubah(buat_gudang):
    lama = data_dari(buat_gudang, datar("a", (1, 2)))
    baru = data_dari(buat_gudang, datar("a", (2,)))

    assert j(1) in tanggal_berubah(baru, lama)


def test_kelompokkan():
    tanggal = [j(1) + timedelta(days=i) for i in range(65)]

    kelompok = kelompokkan(tanggal)

    assert [len(k) for k in kelompok] == [31, 31, 3]
    assert [t for k in kelompok for t in k] == tanggal


def test_muatan_hanya_tanggal_diminta_dan_json_aman(buat_gudang):
    data = data_dari(buat_gudang, datar("a", (1, 2, 3)))

    m = muatan([j(1)], data)

    assert m["p_tanggal"] == ["2026-01-01"]
    assert {b["tanggal"] for b in m["p_baris"]} == {"2026-01-01"}
    assert {(h["tanggal"], h["pasar"]) for h in m["p_harian"]} == {("2026-01-01", "semua"), ("2026-01-01", "tokopedia")}
    assert m["p_baris"][0]["rasio_jendela"] is None
    json.dumps(m, allow_nan=False)


def test_simpan_terkirim_mengganti_tanggal_saja(buat_gudang, tmp_path):
    lama = data_dari(buat_gudang, datar("a", (1, 2, 3)))
    baru = data_dari(buat_gudang, {("a", 1): 10_000, ("a", 2): 99_000, ("a", 3): 10_000})
    assert baca_terkirim(tmp_path) is None

    salinan = simpan_terkirim(tmp_path, lama, baru, [j(2)])

    for tabel, s, l, b in zip(("baris", "harian"), salinan, lama, baru):
        assert s.filter(pl.col("tanggal") != j(2)).equals(l.filter(pl.col("tanggal") != j(2))), tabel
        assert s.filter(pl.col("tanggal") == j(2)).equals(b.filter(pl.col("tanggal") == j(2))), tabel
    dibaca = baca_terkirim(tmp_path)
    assert dibaca[0].equals(salinan[0]) and dibaca[1].equals(salinan[1])
    assert not list(tmp_path.glob("*.sementara"))


# ---------- Task 5: kunci, pengirim, jalankan ----------
from kirim_supabase import baca_kunci, buat_pengirim, jalankan  # noqa: E402


def data_tanggal(n: int, harga: int = 10_000):
    """Data siap kirim berisi n tanggal berturut-turut sejak 1 Jan (satu produk, pasar `semua`)."""
    tanggal = [j(1) + timedelta(days=i) for i in range(n)]
    baris = pl.DataFrame({
        "tanggal": tanggal, "sumber": ["tokopedia"] * n, "produk_key": ["a"] * n,
        "nama_toko": ["Toko"] * n, "kota": ["Jakarta"] * n,
        "kabkota_kode": ["31.75"] * n, "provinsi_kode": ["31"] * n, "harga_per_kg": [harga] * n,
        "terjual_min": [None] * n, "median_jendela": [None] * n, "rasio_jendela": [None] * n,
        "lonjak_toko": [False] * n, "harga_prediksi": [None] * n,
    }, schema_overrides={"terjual_min": pl.Int64, "median_jendela": pl.Float64, "rasio_jendela": pl.Float64,
                         "harga_prediksi": pl.Float64})
    harian = pl.DataFrame({
        "tanggal": tanggal, "pasar": ["semua"] * n, "wilayah": ["semua"] * n, "jumlah_produk": [1] * n,
        "median": [float(harga)] * n, "indeks_berantai": [float(harga)] * n, "median_rasio": [None] * n,
        "lonjak_pasar": [False] * n, "naik": [0] * n, "turun": [0] * n,
    }, schema_overrides={"median_rasio": pl.Float64})
    return baris, harian


class PengirimPalsu:
    def __init__(self, gagal_pada: int | None = None):
        self.muatan = []
        self.gagal_pada = gagal_pada

    def __call__(self, m: dict) -> None:
        if self.gagal_pada is not None and len(self.muatan) + 1 == self.gagal_pada:
            raise RuntimeError("Supabase 503: palsu")
        self.muatan.append(m)

    @property
    def tanggal(self) -> list[str]:
        return [t for m in self.muatan for t in m["p_tanggal"]]


def test_baca_kunci_env_mengalahkan_berkas(tmp_path):
    env = tmp_path / ".env.local"
    env.write_text("# komentar\n\nNEXT_PUBLIC_SUPABASE_URL=https://berkas.supabase.co\n"
                   "SUPABASE_SERVICE_ROLE_KEY=kunci-berkas\n", encoding="utf-8")

    assert baca_kunci(env, {}) == ("https://berkas.supabase.co", "kunci-berkas")
    assert baca_kunci(env, {"NEXT_PUBLIC_SUPABASE_URL": "http://127.0.0.1:54321",
                            "SUPABASE_SERVICE_ROLE_KEY": "kunci-env"}) == ("http://127.0.0.1:54321", "kunci-env")


def test_baca_kunci_tidak_ada_menyebut_nama(tmp_path):
    env = tmp_path / ".env.local"
    env.write_text("NEXT_PUBLIC_SUPABASE_URL=https://x.supabase.co\n", encoding="utf-8")

    with pytest.raises(RuntimeError) as galat:
        baca_kunci(env, {})
    assert "SUPABASE_SERVICE_ROLE_KEY" in str(galat.value)
    with pytest.raises(RuntimeError):
        baca_kunci(tmp_path / "tidak-ada", {})


def test_pengirim_header_dan_galat():
    panggilan = []

    class Jawaban:
        def __init__(self, status):
            self.status_code, self.text = status, '{"message":"JWT invalid"}'

    def post(url, **kw):
        panggilan.append((url, kw))
        return Jawaban(204 if len(panggilan) == 1 else 401)

    kirim = buat_pengirim("https://x.supabase.co/", "kunci-rahasia", post=post)
    kirim({"p_tanggal": []})

    url, kw = panggilan[0]
    assert url == "https://x.supabase.co/rest/v1/rpc/ganti_pasar_manalagi"
    assert kw["headers"]["apikey"] == "kunci-rahasia"
    assert kw["headers"]["Authorization"] == "Bearer kunci-rahasia"
    assert kw["json"] == {"p_tanggal": []}
    with pytest.raises(RuntimeError, match="401") as galat:
        kirim({"p_tanggal": []})
    assert "kunci-rahasia" not in str(galat.value)


def test_jalankan_pertama_mengirim_semua_lalu_tidak_ada(tmp_path):
    data = data_tanggal(5)
    kirim = PengirimPalsu()

    assert jalankan(data, tmp_path, kirim) == 5
    assert jalankan(data_tanggal(5), tmp_path, kirim) == 0
    assert len(kirim.muatan) == 1


def test_jalankan_menolak_hasil_kosong(tmp_path):
    jalankan(data_tanggal(3), tmp_path, PengirimPalsu())
    sebelum = baca_terkirim(tmp_path)
    kosong = tuple(df.clear() for df in data_tanggal(1))
    kirim = PengirimPalsu()

    with pytest.raises(RuntimeError, match="kosong"):
        jalankan(kosong, tmp_path, kirim)
    assert kirim.muatan == []
    assert baca_terkirim(tmp_path)[0].equals(sebelum[0])


def test_gagal_di_tengah_salinan_hanya_kelompok_yang_berhasil(tmp_path):
    data = data_tanggal(40)

    with pytest.raises(RuntimeError, match="503"):
        jalankan(data, tmp_path, PengirimPalsu(gagal_pada=2))
    assert baca_terkirim(tmp_path)[0].height == 31

    kirim = PengirimPalsu()
    assert jalankan(data, tmp_path, kirim) == 9
    assert kirim.tanggal == [(j(1) + timedelta(days=i)).isoformat() for i in range(31, 40)]


def test_semua_mengirim_semua_tanggal(tmp_path):
    data = data_tanggal(5)
    jalankan(data, tmp_path, PengirimPalsu())
    kirim = PengirimPalsu()

    assert jalankan(data, tmp_path, kirim, semua=True) == 5
    assert len(kirim.tanggal) == 5


def test_coba_tidak_mengirim_tidak_menyimpan(tmp_path):
    kirim = PengirimPalsu()

    assert jalankan(data_tanggal(5), tmp_path, kirim, coba=True) == 5
    assert kirim.muatan == []
    assert baca_terkirim(tmp_path) is None


def test_semua_juga_menghapus_tanggal_yang_hilang(tmp_path):
    jalankan(data_tanggal(5), tmp_path, PengirimPalsu())
    kirim = PengirimPalsu()

    assert jalankan(data_tanggal(4), tmp_path, kirim, semua=True) == 5
    assert "2026-01-05" in kirim.tanggal
    assert baca_terkirim(tmp_path)[0].height == 4


# ---------- Perbaikan sesudah review akhir ----------
from kirim_supabase import folder_terkirim  # noqa: E402


def test_salinan_terpisah_per_supabase(tmp_path):
    produksi = folder_terkirim(tmp_path, "https://abcd.supabase.co")
    lokal = folder_terkirim(tmp_path, "http://127.0.0.1:54321")

    assert produksi != lokal
    assert produksi == folder_terkirim(tmp_path, "https://abcd.supabase.co/")
    assert produksi.parent == lokal.parent == tmp_path


def test_semua_gagal_di_tengah_jalan_biasa_mengirim_sisanya(tmp_path):
    data = data_tanggal(40)
    jalankan(data, tmp_path, PengirimPalsu())        # salinan lengkap; lalu Supabase dikosongkan

    with pytest.raises(RuntimeError, match="503"):
        jalankan(data, tmp_path, PengirimPalsu(gagal_pada=2), semua=True)
    kirim = PengirimPalsu()

    assert jalankan(data, tmp_path, kirim) == 9
    assert kirim.tanggal == [(j(1) + timedelta(days=i)).isoformat() for i in range(31, 40)]


def test_baca_kunci_url_env_tanpa_kunci_env_ditolak(tmp_path):
    env = tmp_path / ".env.local"
    env.write_text("NEXT_PUBLIC_SUPABASE_URL=https://produksi.supabase.co\n"
                   "SUPABASE_SERVICE_ROLE_KEY=kunci-produksi\n", encoding="utf-8")

    with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY"):
        baca_kunci(env, {"NEXT_PUBLIC_SUPABASE_URL": "http://127.0.0.1:54321"})


# ---------- filter wilayah ----------
from kirim_supabase import kirim_daftar_wilayah  # noqa: E402


def test_saklar_mati_hanya_semua(buat_gudang):
    con = buat_gudang([{"tanggal": j(h), "produk_key": "a", "harga_per_kg": 10_000,
                        "kabkota_kode": "35.78", "provinsi_kode": "35"} for h in (1, 2)])
    baris, harian = hitung(con, MULAI_TES)
    hasil = (tambah_prediksi(baris, None), harian)
    assert set(untuk_dikirim(*hasil, per_wilayah=False)[1]["wilayah"]) == {"semua"}
    assert {"semua", "35", "35.78"} <= set(untuk_dikirim(*hasil, per_wilayah=True)[1]["wilayah"])


def test_kolom_baru_terkirim(buat_gudang):
    m = muatan([j(1)], data_dari(buat_gudang, datar("a", (1, 2))))
    assert {"kabkota_kode", "provinsi_kode"} <= m["p_baris"][0].keys()
    assert {h["wilayah"] for h in m["p_harian"]} == {"semua"}


def test_pengirim_fungsi_lain():
    panggilan = []

    class Jawaban:
        status_code, text = 204, ""

    def post(url, **kw):
        panggilan.append(url)
        return Jawaban()

    buat_pengirim("https://x.supabase.co", "k", post=post, fungsi="ganti_pasar_wilayah")({"p_baris": []})
    assert panggilan == ["https://x.supabase.co/rest/v1/rpc/ganti_pasar_wilayah"]


def test_kirim_daftar_wilayah():
    daftar = pl.DataFrame({"wilayah": ["35", "35.78", "jabodetabek"], "pasar": ["semua"] * 3,
                           "jumlah_toko": [2, 1, 5]})
    kirim = PengirimPalsu()
    assert kirim_daftar_wilayah(daftar, kirim) == 3
    assert len(kirim.muatan) == 1 and len(kirim.muatan[0]["p_baris"]) == 3


def test_salinan_kolom_lama_kirim_semua(tmp_path):
    # salinan produksi sebelum filter wilayah: tanpa kabkota_kode/provinsi_kode/wilayah
    baris, harian = data_tanggal(3)
    baris.drop("kabkota_kode", "provinsi_kode").write_parquet(tmp_path / "pasar_manalagi.parquet")
    harian.drop("wilayah").write_parquet(tmp_path / "pasar_manalagi_harian.parquet")
    assert baca_terkirim(tmp_path) is None
    assert jalankan(data_tanggal(3), tmp_path, PengirimPalsu()) == 3


# --- 27 dan 29 Nov 2026: 13 Nov terkirim ulang tanpa sebab yang terlihat; sekarang dicatat ---

from kirim_supabase import rincian_perubahan  # noqa: E402


def test_rincian_perubahan_menyebut_tabel_kolom_dan_baris(buat_gudang):
    lama = data_dari(buat_gudang, datar("a", (1, 2, 4, 5)))
    baru = data_dari(buat_gudang, datar("a", (1, 2, 3, 4, 5)))

    rincian = rincian_perubahan(baru, lama, tanggal_berubah(baru, lama))

    assert j(3) not in rincian                       # tanggal baru: tidak perlu dijelaskan
    assert rincian[j(4)].startswith("baris:") and "rasio_jendela" in rincian[j(4)]


def test_rincian_perubahan_baris_hilang(buat_gudang):
    lama = data_dari(buat_gudang, datar("a", (1, 2)))
    baru = data_dari(buat_gudang, datar("a", (2,)))

    import re

    assert re.search(r"-\d+ baris hilang", rincian_perubahan(baru, lama, tanggal_berubah(baru, lama))[j(1)])


def test_supabase_mulai_8_nov_gudang_tetap(monkeypatch, tmp_path):
    """Pilihan pengguna 5 Des: Supabase mulai 8 Nov untuk kedua pasar; gudang tetap mulai 7 Nov."""
    import duckdb
    import kirim_supabase
    from run import MULAI_GUDANG

    assert MULAI_GUDANG["blibli"] == date(2026, 11, 7)
    gudang = tmp_path / "g.duckdb"
    duckdb.connect(str(gudang)).close()
    monkeypatch.setattr(kirim_supabase, "GUDANG", gudang)
    monkeypatch.setattr(kirim_supabase, "LOG", tmp_path / "logs" / "k.log")
    dipakai = {}

    def hitung_palsu(con, mulai=MULAI_GUDANG, kecuali=()):
        dipakai.update(mulai)
        raise RuntimeError("berhenti di sini")

    monkeypatch.setattr(kirim_supabase, "hitung", hitung_palsu)
    assert kirim_supabase.main(["--coba"]) == 1
    assert dipakai == {"blibli": date(2026, 11, 8), "tokopedia": date(2026, 11, 8)}


# --- 5 Des 2026: tarikan Tokopedia putus di halaman 55/100, separuh data dimuat "berhasil" dan terkirim ---

def test_jalankan_menahan_tanggal_tarikan_tidak_lengkap(tmp_path):
    kirim = PengirimPalsu()

    assert jalankan(data_tanggal(5), tmp_path, kirim, tahan=[j(5)]) == 4
    assert j(5).isoformat() not in kirim.tanggal
    assert j(5) not in baca_terkirim(tmp_path)[0]["tanggal"].to_list()

    # tarikan lengkap dimuat sesudahnya: tanggal itu terkirim
    kirim = PengirimPalsu()
    assert jalankan(data_tanggal(5), tmp_path, kirim) == 1
    assert kirim.tanggal == [j(5).isoformat()]


def test_tanggal_ditahan_tidak_dikosongkan_di_supabase(tmp_path):
    # j(3) sudah terkirim lengkap kemarin; hari ini barisnya berubah karena tarikan ulang yang putus
    jalankan(data_tanggal(5), tmp_path, PengirimPalsu())
    kirim = PengirimPalsu()

    assert jalankan(data_tanggal(5, harga=12_000), tmp_path, kirim, tahan=[j(3)]) == 4
    assert j(3).isoformat() not in kirim.tanggal
    assert jalankan(data_tanggal(5, harga=12_000), tmp_path, PengirimPalsu(), semua=True, tahan=[j(3)]) == 4


def test_tarikan_tidak_lengkap_dibaca_dari_muatan_terakhir():
    import duckdb
    from kirim_supabase import tarikan_tidak_lengkap
    from run import TIDAK_LENGKAP

    con = duckdb.connect()
    assert tarikan_tidak_lengkap(con) == []          # gudang tanpa pipeline_runs
    con.execute("CREATE TABLE pipeline_runs (mulai TIMESTAMP, sumber VARCHAR, tanggal DATE, "
                "baris_dimuat BIGINT, status VARCHAR, pesan_galat VARCHAR)")
    con.executemany("INSERT INTO pipeline_runs VALUES (?, ?, ?, ?, ?, ?)", [
        ("2026-01-05 15:04", "tokopedia", j(5), 3053, "sebagian", f"{TIDAK_LENGKAP}: halaman 55"),
        ("2026-01-05 15:04", "blibli", j(5), 1880, "berhasil", None),
        ("2026-01-04 06:00", "tokopedia", j(4), 3000, "sebagian", TIDAK_LENGKAP),
        ("2026-01-04 12:00", "tokopedia", j(4), 5700, "berhasil", None),       # diganti tarikan lengkap
        ("2026-01-03 06:00", "tokopedia", j(3), 2000, "sebagian", TIDAK_LENGKAP),
        ("2026-01-03 12:00", "tokopedia", j(3), 0, "gagal", "data mentah kosong"),  # gagal: gudang tetap
        ("2026-01-02 10:00", "tokopedia", j(2), 5600, "sebagian", "data dari data_lake_vps (tanpa halaman varian)"),
    ])

    assert tarikan_tidak_lengkap(con) == [(j(3), "tokopedia"), (j(5), "tokopedia")]
    con.close()


def test_hitung_tanpa_baris_tarikan_tidak_lengkap(buat_gudang):
    con = buat_gudang([
        {"tanggal": j(1), "produk_key": "a", "harga_per_kg": 10_000, "sumber": "tokopedia"},
        {"tanggal": j(2), "produk_key": "a", "harga_per_kg": 10_000, "sumber": "tokopedia"},
        {"tanggal": j(2), "produk_key": "b", "harga_per_kg": 20_000, "sumber": "blibli"},
    ])

    baris, _ = hitung(con, MULAI_TES, kecuali=[(j(2), "tokopedia")])

    assert sorted(zip(baris["tanggal"], baris["sumber"])) == [(j(1), "tokopedia"), (j(2), "blibli")]


def test_main_menahan_tanggal_tarikan_tidak_lengkap(monkeypatch, tmp_path):
    import duckdb
    import kirim_supabase

    gudang = tmp_path / "g.duckdb"
    duckdb.connect(str(gudang)).close()
    monkeypatch.setattr(kirim_supabase, "GUDANG", gudang)
    monkeypatch.setattr(kirim_supabase, "LOG", tmp_path / "logs" / "k.log")
    monkeypatch.setattr(kirim_supabase, "TERKIRIM", tmp_path / "terkirim")
    monkeypatch.setattr(kirim_supabase, "baca_kunci", lambda env: ("http://127.0.0.1:9", "x"))
    monkeypatch.setattr(kirim_supabase, "tarikan_tidak_lengkap", lambda con: [(j(2), "tokopedia")])
    dicatat = {}

    def hitung_palsu(con, mulai, kecuali=()):
        dicatat["kecuali"] = list(kecuali)
        return pl.DataFrame(), pl.DataFrame()

    def jalankan_palsu(data, folder, kirim, semua=False, coba=False, tahan=()):
        dicatat["tahan"] = list(tahan)
        return 0

    monkeypatch.setattr(kirim_supabase, "hitung", hitung_palsu)
    monkeypatch.setattr(kirim_supabase, "untuk_dikirim", lambda b, h: (b, h))
    monkeypatch.setattr(kirim_supabase, "jalankan", jalankan_palsu)

    assert kirim_supabase.main(["--coba"]) == 0
    assert dicatat == {"kecuali": [(j(2), "tokopedia")], "tahan": [j(2)]}


# --- 10 Des 2026: kolom harga_prediksi dari model_harga.py (spec prediksi-harga 5.3) ---

def test_kolom_baris_memuat_harga_prediksi(buat_gudang):
    con = buat_gudang([{"tanggal": j(h), "produk_key": "a", "harga_per_kg": 10_000} for h in range(1, 4)])
    baris, harian = hitung(con, MULAI_TES)
    baris = baris.with_columns(pl.lit(9_500.0).alias("harga_prediksi"))

    dikirim = untuk_dikirim(baris, harian)[0]
    assert "harga_prediksi" in KOLOM_BARIS
    assert dikirim["harga_prediksi"].to_list() == [9_500.0] * 3


def test_main_menambah_prediksi_sesudah_hitung(monkeypatch, tmp_path):
    import duckdb
    import kirim_supabase

    gudang = tmp_path / "g.duckdb"
    duckdb.connect(str(gudang)).close()
    monkeypatch.setattr(kirim_supabase, "GUDANG", gudang)
    monkeypatch.setattr(kirim_supabase, "LOG", tmp_path / "logs" / "k.log")
    monkeypatch.setattr(kirim_supabase, "TERKIRIM", tmp_path / "terkirim")
    monkeypatch.setattr(kirim_supabase, "baca_kunci", lambda env: ("http://127.0.0.1:9", "x"))
    monkeypatch.setattr(kirim_supabase, "tarikan_tidak_lengkap", lambda con: [])
    dari_hitung = pl.DataFrame({"tanggal": [j(1)], "produk_key": ["a"]})
    dicatat = {}

    def prediksi_palsu(baris, berkas, get=None):
        dicatat.setdefault("panggil", []).append((baris, berkas))
        return baris.with_columns(pl.lit(123.0).alias("harga_prediksi"))

    def jalankan_palsu(data, folder, kirim, semua=False, coba=False, tahan=()):
        dicatat["dikirim"] = data[0]
        return 0

    monkeypatch.setattr(kirim_supabase, "hitung", lambda con, mulai, kecuali=(): (dari_hitung, pl.DataFrame()))
    monkeypatch.setattr(kirim_supabase, "prediksi_harian", prediksi_palsu)
    monkeypatch.setattr(kirim_supabase, "untuk_dikirim", lambda b, h: (b, h))
    monkeypatch.setattr(kirim_supabase, "jalankan", jalankan_palsu)

    assert kirim_supabase.main(["--coba"]) == 0
    [(baris, berkas)] = dicatat["panggil"]
    assert baris.equals(dari_hitung)
    assert berkas == kirim_supabase.BERKAS_CUACA
    assert berkas == kirim_supabase.DASAR / "warehouse" / "cuaca.parquet"
    assert dicatat["dikirim"]["harga_prediksi"].to_list() == [123.0]


def test_salinan_tanpa_harga_prediksi_dianggap_lama(tmp_path):
    from kirim_supabase import BERKAS
    lama = [k for k in KOLOM_BARIS if k != "harga_prediksi"]
    pl.DataFrame({k: [None] for k in lama}).write_parquet(tmp_path / BERKAS[0])
    pl.DataFrame({k: [None] for k in KOLOM_HARIAN}).write_parquet(tmp_path / BERKAS[1])

    assert baca_terkirim(tmp_path) is None


# --- 11 Des: ramalan 7 hari ke tabel ramalan_manalagi (spec ramalan-7-hari 5.5) ---

from ramalan_harga import KOLOM_RAMALAN, SKEMA_RAMALAN   # noqa: E402


@pytest.fixture(autouse=True)
def tanpa_ramalan(monkeypatch):
    """Tes main tidak boleh memanggil Open-Meteo atau melatih model ramalan."""
    import kirim_supabase
    monkeypatch.setattr(kirim_supabase, "ramalan_harian",
                        lambda baris, dasar, a, b, get=None: pl.DataFrame(schema=SKEMA_RAMALAN))


def satu_ramalan() -> pl.DataFrame:
    return pl.DataFrame([{"tanggal_dasar": j(5), "tanggal": j(6), "produk_key": "a", "sumber": "blibli",
                          "nama_toko": "Toko a", "provinsi_kode": "35", "kabkota_kode": "35.01",
                          "harga_per_kg_dasar": 30000.0, "harga_ramalan": 30500.0, "akurasi_uji": 96.1}],
                        schema=SKEMA_RAMALAN)


def test_kirim_ramalan_json_aman():
    from kirim_supabase import kirim_ramalan
    terima = []
    assert kirim_ramalan(satu_ramalan(), terima.append) == 1
    [isi] = terima
    assert list(isi) == ["p_baris"]
    assert isi["p_baris"][0]["tanggal"] == j(6).isoformat()
    assert isi["p_baris"][0]["tanggal_dasar"] == j(5).isoformat()
    assert set(isi["p_baris"][0]) == set(KOLOM_RAMALAN)
    json.dumps(isi)


def test_tanggal_dasar_dari_salinan_terkirim(tmp_path, buat_gudang):
    from kirim_supabase import tanggal_dasar
    assert tanggal_dasar(tmp_path) is None
    data = data_dari(buat_gudang, datar("a", range(1, 4)))
    simpan_terkirim(tmp_path, None, data, [j(1), j(2), j(3)])
    assert tanggal_dasar(tmp_path) == j(3)


@pytest.fixture
def main_palsu(monkeypatch, tmp_path):
    """main() tanpa gudang, tanpa jaringan: semua panggilan RPC dicatat per nama fungsi."""
    import duckdb
    import kirim_supabase

    gudang = tmp_path / "g.duckdb"
    duckdb.connect(str(gudang)).close()
    monkeypatch.setattr(kirim_supabase, "GUDANG", gudang)
    monkeypatch.setattr(kirim_supabase, "LOG", tmp_path / "logs" / "k.log")
    monkeypatch.setattr(kirim_supabase, "TERKIRIM", tmp_path / "terkirim")
    monkeypatch.setattr(kirim_supabase, "baca_kunci", lambda env: ("http://127.0.0.1:9", "x"))
    monkeypatch.setattr(kirim_supabase, "tarikan_tidak_lengkap", lambda con: [])
    monkeypatch.setattr(kirim_supabase, "hitung", lambda con, mulai, kecuali=(): (pl.DataFrame({"tanggal": [j(5)]}), pl.DataFrame()))
    monkeypatch.setattr(kirim_supabase, "prediksi_harian", lambda baris, berkas, get=None: baris)
    monkeypatch.setattr(kirim_supabase, "untuk_dikirim", lambda b, h: (b, h))
    monkeypatch.setattr(kirim_supabase, "daftar_wilayah", lambda baris: pl.DataFrame({"wilayah": ["semua"]}))
    monkeypatch.setattr(kirim_supabase, "tanggal_dasar", lambda folder: j(5))
    catatan = {"panggil": [], "gagal": set(), "ramalan_dipanggil": 0}

    def pengirim(url, kunci, post=None, fungsi="ganti_pasar_manalagi"):
        def kirim(isi):
            if fungsi in catatan["gagal"]:
                raise RuntimeError("Supabase 500")
            catatan["panggil"].append((fungsi, isi))
        return kirim

    def jalankan_palsu(data, folder, kirim, semua=False, coba=False, tahan=()):
        if not coba:
            kirim({"p_tanggal": [j(5).isoformat()]})
        return 1

    def ramalan_palsu(baris, dasar, a, b, get=None):
        catatan["ramalan_dipanggil"] += 1
        return satu_ramalan()

    monkeypatch.setattr(kirim_supabase, "buat_pengirim", pengirim)
    monkeypatch.setattr(kirim_supabase, "jalankan", jalankan_palsu)
    monkeypatch.setattr(kirim_supabase, "ramalan_harian", ramalan_palsu)
    return catatan


def test_main_coba_tidak_mengirim_ramalan(main_palsu):
    import kirim_supabase
    assert kirim_supabase.main(["--coba"]) == 0
    assert [f for f, _ in main_palsu["panggil"]] == []
    assert main_palsu["ramalan_dipanggil"] == 0


def test_main_mengirim_ramalan_sesudah_harga(main_palsu):
    import kirim_supabase
    assert kirim_supabase.main([]) == 0
    fungsi = [f for f, _ in main_palsu["panggil"]]
    assert fungsi.index("ganti_pasar_manalagi") < fungsi.index("ganti_ramalan_manalagi")
    [isi] = [i for f, i in main_palsu["panggil"] if f == "ganti_ramalan_manalagi"]
    assert len(isi["p_baris"]) == 1 and isi["p_baris"][0]["akurasi_uji"] == 96.1


def test_main_ramalan_galat_harga_tetap_terkirim(main_palsu):
    import kirim_supabase
    main_palsu["gagal"].add("ganti_ramalan_manalagi")
    assert kirim_supabase.main([]) == 0
    assert "ganti_pasar_manalagi" in [f for f, _ in main_palsu["panggil"]]


def test_saklar_ramalan_mati_kirim_kosong(main_palsu, monkeypatch):
    import kirim_supabase
    monkeypatch.setattr(kirim_supabase, "KIRIM_RAMALAN", False)
    assert kirim_supabase.main([]) == 0
    [isi] = [i for f, i in main_palsu["panggil"] if f == "ganti_ramalan_manalagi"]
    assert isi == {"p_baris": []}
    assert main_palsu["ramalan_dipanggil"] == 0
