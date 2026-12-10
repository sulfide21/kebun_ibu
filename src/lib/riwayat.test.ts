import { describe, expect, it } from "vitest";
import {
  bulanBerlaku,
  daftarBulan,
  pilihanTerlihat,
  kunciBulan,
  labelJenis,
  potongHalaman,
  saringRiwayat,
  tanggalRiwayat,
  urutkanRiwayat,
  type SaringanRiwayat,
} from "./riwayat";
import type { PesananDenganListing } from "./types";

const p = (isi: Partial<PesananDenganListing> & { id: string }): PesananDenganListing => ({
  listing_id: null,
  judul_snapshot: "Mangga arumanis",
  harga_listing: 50000,
  nama: "Budi",
  no_wa: "6281234567890",
  jenis: "pesan",
  harga_tawar: null,
  catatan: "",
  status: "selesai",
  created_at: "2026-10-01T01:00:00Z",
  diputuskan_at: "2026-10-02T01:00:00Z",
  dihapus_at: null,
  listings: null,
  ...isi,
});

const semua: SaringanRiwayat = { jenis: "semua", bulan: "semua", kueri: "" };

describe("tanggalRiwayat dan kunciBulan", () => {
  it("memakai diputuskan_at, jatuh ke created_at kalau kosong", () => {
    expect(tanggalRiwayat(p({ id: "a" }))).toBe("2026-10-02T01:00:00Z");
    expect(tanggalRiwayat(p({ id: "a", diputuskan_at: null }))).toBe("2026-10-01T01:00:00Z");
  });

  it("bulan dihitung dalam WITA: 31 Okt 17.00 UTC = 1 Nov WITA", () => {
    expect(kunciBulan("2026-10-31T17:00:00Z")).toBe("2026-11");
    expect(kunciBulan("2026-10-31T15:00:00Z")).toBe("2026-10");
  });
});

describe("saringRiwayat", () => {
  const daftar = [
    p({ id: "pesan-okt", nama: "Siti" }),
    p({ id: "lelang-nov", jenis: "lelang", harga_tawar: 80000, diputuskan_at: "2026-11-05T01:00:00Z" }),
    p({ id: "nawar-lama", jenis: "nawar", harga_tawar: 40000 }),
    p({ id: "tanpa-putus", diputuskan_at: null, created_at: "2026-11-20T01:00:00Z" }),
  ];
  const id = (x: PesananDenganListing[]) => x.map((y) => y.id);

  it("semua: tidak ada yang dibuang", () => {
    expect(id(saringRiwayat(daftar, semua))).toEqual(["pesan-okt", "lelang-nov", "nawar-lama", "tanpa-putus"]);
  });

  it("jenis pesan vs lelang (nawar lama ikut lelang)", () => {
    expect(id(saringRiwayat(daftar, { ...semua, jenis: "pesan" }))).toEqual(["pesan-okt", "tanpa-putus"]);
    expect(id(saringRiwayat(daftar, { ...semua, jenis: "lelang" }))).toEqual(["lelang-nov", "nawar-lama"]);
  });

  it("bulan memakai tanggal riwayat (created_at kalau belum diputuskan)", () => {
    expect(id(saringRiwayat(daftar, { ...semua, bulan: "2026-11" }))).toEqual(["lelang-nov", "tanpa-putus"]);
  });

  it("cari nama dan nomor bentuk 0812", () => {
    expect(id(saringRiwayat(daftar, { ...semua, kueri: "siti" }))).toEqual(["pesan-okt"]);
    expect(saringRiwayat(daftar, { ...semua, kueri: "0812-3456" })).toHaveLength(4);
  });

  it("cari kata di kolom Jenis: 'pesan' dan 'lelang' (nawar lama tampil Lelang)", () => {
    expect(id(saringRiwayat(daftar, { ...semua, kueri: "pesan" }))).toEqual(["pesan-okt", "tanpa-putus"]);
    expect(id(saringRiwayat(daftar, { ...semua, kueri: "Lelang" }))).toEqual(["lelang-nov", "nawar-lama"]);
  });
});

describe("labelJenis", () => {
  it("sama dengan yang tampil di kolom Jenis", () => {
    expect(labelJenis("pesan")).toBe("Pesan");
    expect(labelJenis("lelang")).toBe("Lelang");
    expect(labelJenis("nawar")).toBe("Lelang");
  });
});

describe("urutkanRiwayat", () => {
  const daftar = [
    p({ id: "b", diputuskan_at: "2026-10-03T01:00:00Z", harga_listing: 30000 }),
    p({ id: "a", diputuskan_at: "2026-10-03T01:00:00Z", harga_listing: 30000 }),
    p({ id: "lama", diputuskan_at: "2026-10-01T01:00:00Z", jenis: "lelang", harga_tawar: 90000 }),
    p({ id: "baru", diputuskan_at: "2026-10-09T01:00:00Z", harga_listing: 10000 }),
  ];
  const id = (x: PesananDenganListing[]) => x.map((y) => y.id);

  it("tanggal terbaru / terlama, seri diurut id", () => {
    expect(id(urutkanRiwayat(daftar, "baru"))).toEqual(["baru", "a", "b", "lama"]);
    expect(id(urutkanRiwayat(daftar, "lama"))).toEqual(["lama", "a", "b", "baru"]);
  });

  it("harga memakai harga akhir (tawaran untuk lelang)", () => {
    expect(id(urutkanRiwayat(daftar, "mahal"))).toEqual(["lama", "a", "b", "baru"]);
    expect(id(urutkanRiwayat(daftar, "murah"))).toEqual(["baru", "a", "b", "lama"]);
  });

  it("tidak mengubah daftar aslinya", () => {
    const salinan = [...daftar];
    urutkanRiwayat(daftar, "mahal");
    expect(daftar).toEqual(salinan);
  });
});

describe("potongHalaman", () => {
  const angka = Array.from({ length: 25 }, (_, i) => i + 1);

  it("halaman 3 dari 25 baris per 10 = 5 baris terakhir", () => {
    expect(potongHalaman(angka, 3, 10)).toEqual({ isi: [21, 22, 23, 24, 25], hal: 3, total: 3 });
  });

  it("halaman di luar batas dijepit (misalnya sesudah menghapus baris)", () => {
    expect(potongHalaman(angka, 9, 10).hal).toBe(3);
    expect(potongHalaman(angka, 0, 10).hal).toBe(1);
  });

  it("daftar kosong: halaman 1 dari 1", () => {
    expect(potongHalaman([], 4, 10)).toEqual({ isi: [], hal: 1, total: 1 });
  });
});

describe("daftarBulan", () => {
  it("unik, terbaru dulu, dengan nama bulan", () => {
    const daftar = [
      p({ id: "1", diputuskan_at: "2026-10-02T01:00:00Z" }),
      p({ id: "2", diputuskan_at: "2026-11-02T01:00:00Z" }),
      p({ id: "3", diputuskan_at: "2026-10-20T01:00:00Z" }),
    ];
    expect(daftarBulan(daftar)).toEqual([
      { kunci: "2026-11", nama: "November 2026" },
      { kunci: "2026-10", nama: "Oktober 2026" },
    ]);
  });
});

describe("pilihanTerlihat", () => {
  it("hanya id yang dicentang DAN terlihat di halaman ini, urut tampilan", () => {
    const dipilih = new Set(["hal1-a", "hal2-b", "hal2-c"]);
    expect(pilihanTerlihat(dipilih, ["hal2-c", "hal2-x", "hal2-b"])).toEqual(["hal2-c", "hal2-b"]);
  });

  it("centang lama yang sudah tidak ada di tabel tidak ikut", () => {
    expect(pilihanTerlihat(new Set(["hilang"]), ["a", "b"])).toEqual([]);
  });
});

describe("bulanBerlaku", () => {
  const bulan = [{ kunci: "2026-11" }, { kunci: "2026-10" }];

  it("bulan yang masih ada tetap dipakai", () => {
    expect(bulanBerlaku("2026-10", bulan)).toBe("2026-10");
    expect(bulanBerlaku("semua", bulan)).toBe("semua");
  });

  it("bulan yang semua barisnya sudah dihapus kembali ke semua", () => {
    expect(bulanBerlaku("2026-09", bulan)).toBe("semua");
  });
});
