/**
 * Tabel Riwayat (/admin/riwayat): saring, urut, dan potong halaman. Murni, tanpa database,
 * supaya bisa dites dan dipakai langsung di browser (datanya hanya puluhan baris per musim).
 * Rancangan: docs/superpowers/specs/2026-12-05-riwayat-tabel-design.md.
 */
import { buatPencocok } from "./cari";
import { bulanWita, rupiah, tampilkanNoWa, tanggalSingkatWita } from "./format";
import { hargaAkhir } from "./lelang";
import type { JenisPesanan, Pesanan, PesananDenganListing } from "./types";
import { ZONA_WITA } from "./waktu";

export type UrutRiwayat = "baru" | "lama" | "mahal" | "murah";

export const NAMA_URUT_RIWAYAT: Record<UrutRiwayat, string> = {
  baru: "Tanggal terbaru dulu",
  lama: "Tanggal terlama dulu",
  mahal: "Harga tertinggi dulu",
  murah: "Harga terendah dulu",
};

export const BARIS_RIWAYAT = [10, 25, 50] as const;

export type SaringanRiwayat = {
  jenis: "semua" | "pesan" | "lelang";
  /** "semua" atau "YYYY-MM" (WITA). */
  bulan: string;
  kueri: string;
};

/** Teks kolom Jenis. "nawar" hanya ada di data lama; harganya dari tawaran, jadi tampil Lelang. */
export function labelJenis(jenis: JenisPesanan): "Pesan" | "Lelang" {
  return jenis === "pesan" ? "Pesan" : "Lelang";
}

/** Kapan penjualan itu terjadi: saat diputuskan, atau saat masuk kalau belum tercatat. */
export function tanggalRiwayat(p: Pick<Pesanan, "diputuskan_at" | "created_at">): string {
  return p.diputuskan_at ?? p.created_at;
}

const FORMAT_KUNCI = new Intl.DateTimeFormat("en-CA", { timeZone: ZONA_WITA, year: "numeric", month: "2-digit" });

/** "YYYY-MM" dalam WITA. */
export function kunciBulan(iso: string): string {
  return FORMAT_KUNCI.format(new Date(iso)).slice(0, 7);
}

/** Bulan yang punya data, terbaru dulu, untuk menu saringan. */
export function daftarBulan(daftar: PesananDenganListing[]): { kunci: string; nama: string }[] {
  const peta = new Map<string, string>();
  for (const p of daftar) {
    const t = tanggalRiwayat(p);
    const k = kunciBulan(t);
    if (!peta.has(k)) peta.set(k, bulanWita(t));
  }
  return [...peta].sort(([a], [b]) => b.localeCompare(a)).map(([kunci, nama]) => ({ kunci, nama }));
}

export function saringRiwayat(daftar: PesananDenganListing[], s: SaringanRiwayat): PesananDenganListing[] {
  const cocok = buatPencocok(s.kueri);
  return daftar.filter((p) => {
    if (s.jenis === "pesan" && p.jenis !== "pesan") return false;
    // "nawar" hanya ada di data lama; harganya juga dari tawaran, jadi ikut lelang.
    if (s.jenis === "lelang" && p.jenis === "pesan") return false;
    const t = tanggalRiwayat(p);
    if (s.bulan !== "semua" && kunciBulan(t) !== s.bulan) return false;
    // Nomor WhatsApp dicari dalam dua bentuk: yang diingat biasanya "0812...", bukan "62812...".
    return cocok(
      p.listings?.judul,
      p.judul_snapshot,
      p.nama,
      p.no_wa,
      tampilkanNoWa(p.no_wa),
      p.catatan,
      bulanWita(t),
      tanggalSingkatWita(t),
      // Teks kolom Jenis ikut dicari, supaya "pesan"/"lelang" cocok dengan yang terlihat.
      labelJenis(p.jenis),
      p.jenis === "pesan" ? "sesuai harga" : p.jenis,
      String(hargaAkhir(p)),
      rupiah(hargaAkhir(p)),
    );
  });
}

/** Salinan terurut. Seri (tanggal/harga sama) diurut `id` supaya urutan tidak melompat. */
export function urutkanRiwayat(daftar: PesananDenganListing[], urut: UrutRiwayat): PesananDenganListing[] {
  const banding = (a: PesananDenganListing, b: PesananDenganListing): number => {
    switch (urut) {
      case "baru":
        return tanggalRiwayat(b).localeCompare(tanggalRiwayat(a));
      case "lama":
        return tanggalRiwayat(a).localeCompare(tanggalRiwayat(b));
      case "mahal":
        return hargaAkhir(b) - hargaAkhir(a);
      case "murah":
        return hargaAkhir(a) - hargaAkhir(b);
    }
  };
  return [...daftar].sort((a, b) => banding(a, b) || a.id.localeCompare(b.id));
}

/** Satu halaman. Halaman di luar batas dijepit, misalnya sesudah baris di halaman terakhir dihapus. */
export function potongHalaman<T>(daftar: T[], hal: number, baris: number): { isi: T[]; hal: number; total: number } {
  const total = Math.max(1, Math.ceil(daftar.length / baris));
  const h = Math.min(Math.max(1, hal), total);
  return { isi: daftar.slice((h - 1) * baris, h * baris), hal: h, total };
}

/**
 * Id yang benar-benar dikirim saat "Hapus terpilih": dicentang DAN terlihat di halaman ini.
 * Centang di halaman lain atau baris yang sudah hilang dari tabel tidak pernah ikut terhapus.
 */
export function pilihanTerlihat(dipilih: ReadonlySet<string>, idTerlihat: string[]): string[] {
  return idTerlihat.filter((id) => dipilih.has(id));
}

/** Bulan saringan yang semua barisnya sudah dihapus tidak ada lagi di menu: kembali ke "semua". */
export function bulanBerlaku(bulan: string, daftar: { kunci: string }[]): string {
  return bulan === "semua" || daftar.some((b) => b.kunci === bulan) ? bulan : "semua";
}
