import { describe, expect, it } from "vitest";
import { rupiah } from "./format";
import type { Listing } from "./types";
import { alamatSitus, pesanBagikan, pesanMenangLelang, pesanPenawaranDiterima } from "./wa";
import type { PesananDenganListing } from "./types";

const dasar: Listing = {
  id: "abc",
  jenis: "mangga",
  judul: "Mangga Harum Manis",
  deskripsi: "",
  harga: 50000,
  satuan: "/keranjang",
  status: "tersedia",
  created_at: "2026-10-01T00:00:00Z",
  mode: "jual",
  batas_waktu: null,
};

describe("pesanBagikan", () => {
  it("lelang menyebut dilelang, harga mulai, dan jam tutup WITA", () => {
    const teks = pesanBagikan({ ...dasar, mode: "lelang", batas_waktu: "2026-10-10T06:00:00Z" });
    expect(teks).toContain("dilelang");
    expect(teks).toContain(`Mulai ${rupiah(50000)}`);
    expect(teks).toContain("Sab, 10 Okt, 14.00 WITA");
    expect(teks).toContain(`${alamatSitus()}/l/abc`);
  });

  it("barang biasa tidak lagi menawarkan nawar", () => {
    const teks = pesanBagikan(dasar);
    expect(teks).not.toContain("nawar");
    expect(teks).toContain("Mau pesan?");
  });

  it("memakai templat khusus sesuai mode barang", () => {
    const templat = {
      bagikan_jual: "Jual {barang} {harga}{satuan} {link}",
      bagikan_lelang: "Lelang {barang} mulai {harga_mulai}, tutup {ditutup}",
    };
    expect(pesanBagikan(dasar, templat)).toBe(
      `Jual Mangga Harum Manis ${rupiah(50000)}/keranjang ${alamatSitus()}/l/abc`,
    );
    expect(
      pesanBagikan({ ...dasar, mode: "lelang", batas_waktu: "2026-10-10T06:00:00Z" }, templat),
    ).toBe(`Lelang Mangga Harum Manis mulai ${rupiah(50000)}, tutup Sab, 10 Okt, 14.00 WITA`);
  });

  it("templat kosong memakai teks bawaan", () => {
    expect(pesanBagikan(dasar, { bagikan_jual: "  " })).toBe(pesanBagikan(dasar));
  });
});

describe("pesanMenangLelang", () => {
  it("menyebut jumlah dan kata menang lelang", () => {
    const teks = pesanMenangLelang("Tante Rina", "Mangga Harum Manis", 95000);
    expect(teks).toContain("Halo Tante Rina");
    expect(teks).toContain(`${rupiah(95000)} untuk Mangga Harum Manis menang lelang`);
  });
});

describe("pesan balasan ke pembeli (tombol Hubungi lewat WhatsApp)", () => {
  const pesanan = (isi: Partial<PesananDenganListing> = {}): PesananDenganListing => ({
    id: "p1",
    listing_id: "l1",
    judul_snapshot: "Mangga Seger",
    harga_listing: 40000,
    nama: "Siti",
    no_wa: "6282359422252",
    jenis: "pesan",
    harga_tawar: null,
    catatan: "",
    status: "diterima",
    created_at: "2026-11-20T01:00:00Z",
    diputuskan_at: "2026-11-20T02:00:00Z",
    dihapus_at: null,
    listings: null,
    ...isi,
  });

  it("tanpa templat: teks bawaan sama persis dengan sebelumnya", () => {
    expect(pesanPenawaranDiterima(pesanan())).toBe(
      `Halo Siti,\nPesanannya untuk Mangga Seger diterima ya.\nHarga: ${rupiah(40000)}.\nEnaknya diambil kapan?`,
    );
    expect(pesanMenangLelang("Rina", "Mangga Seger", 95000)).toBe(
      `Halo Rina,\n\nTawaranmu ${rupiah(95000)} untuk Mangga Seger menang lelang ya.\n\nEnaknya diambil kapan?`,
    );
  });

  it("templat dari Pengaturan dipakai", () => {
    const templat = { balas_pesan: "Hai {nama}, {barang} {harga} siap.", balas_lelang: "Selamat {nama}! {barang} {harga}" };
    expect(pesanPenawaranDiterima(pesanan(), templat)).toBe(`Hai Siti, Mangga Seger ${rupiah(40000)} siap.`);
    expect(pesanPenawaranDiterima(pesanan({ jenis: "lelang", harga_tawar: 70000 }), templat)).toBe(
      `Selamat Siti! Mangga Seger ${rupiah(70000)}`,
    );
  });

  it("templat kosong jatuh ke teks bawaan", () => {
    expect(pesanPenawaranDiterima(pesanan(), { balas_pesan: "  " })).toBe(pesanPenawaranDiterima(pesanan()));
  });

  it("harga tidak diketahui (0): baris yang berisi {harga} dibuang", () => {
    const tanpaHarga = pesanan({ harga_listing: null });
    expect(pesanPenawaranDiterima(tanpaHarga)).toBe(
      "Halo Siti,\nPesanannya untuk Mangga Seger diterima ya.\nEnaknya diambil kapan?",
    );
    expect(pesanPenawaranDiterima(tanpaHarga, { balas_pesan: "Hai {nama}\nHarga {harga}\nDadah" })).toBe("Hai Siti\nDadah");
  });
});

