/**
 * Ramalan harga 7 hari ke depan (tabel `ramalan_manalagi`, diisi data-science/ramalan_harga.py).
 * Rancangan: docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md bagian 5.6.
 * Semua fungsi di sini murni (tanpa Supabase), supaya bisa dites.
 */
import { tambahHari } from "./pasar";

/** Satu baris tabel `ramalan_manalagi` (kolom yang dibaca situs). */
export type Ramalan = {
  tanggal_dasar: string;
  tanggal: string;
  produk_key: string;
  harga_per_kg_dasar: number;
  harga_ramalan: number;
  /** Akurasi uji rolling origin (%) untuk jarak hari tanggal ini; null = belum bisa diuji. */
  akurasi_uji: number | null;
};

/** Satu titik garis ramalan, dalam % dengan dasar yang sama dengan garis A. */
export type TitikRamalan = { tanggal: string; ubah: number; akurasi: number | null };

/** Batas umur ramalan: dibuat paling lama sekian hari sebelum hari ini (Asia/Jakarta). */
const UMUR_MAKS_HARI = 2;

/** Tanggal hari ini di Asia/Jakarta, YYYY-MM-DD (server Vercel berjalan di UTC). */
function hariIniJakarta(sekarang: Date): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Jakarta" }).format(sekarang);
}

/**
 * Ramalan boleh tampil hanya kalau dibuat dari tanggal data terakhir tampilan ini, dan tidak lebih
 * dari 2 hari sebelum hari ini (laptop berhenti mengirim → sebagian "ramalan" sudah lewat).
 */
export function ramalanSegar(tanggalDasar: string, akhirData: string, sekarang: Date): boolean {
  return tanggalDasar === akhirData && tanggalDasar >= tambahHari(hariIniJakarta(sekarang), -UMUR_MAKS_HARI);
}

/**
 * Garis ramalan: per tanggal, `ubahTerakhir` (garis A di tanggal dasar, %) digeser sebesar
 * rata-rata ramalan ÷ rata-rata harga dasar produk yang sama. Jadi garis menyambung tepat dari
 * titik terakhir garis A: R = A_dasar × rata(ramalan) / rata(harga dasar).
 */
export function deretRamalan(ramalan: Ramalan[], ubahTerakhir: number): TitikRamalan[] {
  const perTanggal = new Map<string, { ramal: number; dasar: number; akurasi: number | null }>();
  for (const r of ramalan) {
    const isi = perTanggal.get(r.tanggal) ?? { ramal: 0, dasar: 0, akurasi: r.akurasi_uji };
    isi.ramal += r.harga_ramalan;
    isi.dasar += r.harga_per_kg_dasar;
    perTanggal.set(r.tanggal, isi);
  }
  return [...perTanggal.entries()]
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0))
    .filter(([, isi]) => isi.dasar > 0)
    .map(([tanggal, isi]) => ({
      tanggal,
      ubah: ((1 + ubahTerakhir / 100) * (isi.ramal / isi.dasar) - 1) * 100,
      akurasi: isi.akurasi,
    }));
}

/** [terendah, tertinggi] akurasi uji di antara titik ramalan; null kalau belum ada yang teruji. */
export function rentangAkurasi(titik: TitikRamalan[]): [number, number] | null {
  const ada = titik.map((t) => t.akurasi).filter((a): a is number => a !== null);
  return ada.length ? [Math.min(...ada), Math.max(...ada)] : null;
}
