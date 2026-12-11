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

/**
 * Data grafik + 7 baris masa depan untuk garis ramalan. Baris terakhir yang sudah ada diberi
 * `ramalan = ubahTerakhir` supaya garis ramalan menyambung dari titik terakhir garis A. Baris
 * masa depan memakai `kosong` untuk kolom data lain (tanpa harga asli, tanpa batang toko).
 * Tanpa ramalan: data dikembalikan dengan `ramalan = null` dan tanpa baris tambahan.
 */
export function gabungRamalan<D extends { tanggal: string }>(
  data: D[],
  ramalan: TitikRamalan[],
  ubahTerakhir: number | null,
  kosong: Omit<D, "tanggal">,
): (D & { ramalan: number | null; akurasi: number | null; masaDepan: boolean })[] {
  const ada = ramalan.length > 0 && ubahTerakhir !== null;
  const lama = data.map((d, i) => ({
    ...d,
    ramalan: ada && i === data.length - 1 ? ubahTerakhir : null,
    akurasi: null,
    masaDepan: false,
  }));
  if (!ada) return lama;
  const depan = ramalan.map((t) => ({
    ...(kosong as D),
    tanggal: t.tanggal,
    ramalan: t.ubah,
    akurasi: t.akurasi,
    masaDepan: true,
  }));
  return [...lama, ...depan];
}

const angka1 = (v: number) => v.toLocaleString("id-ID", { maximumFractionDigits: 1 });

/**
 * Teks keyakinan untuk legenda (rentang) dan tooltip (satu angka). Pengguna (11 Des) memilih kata
 * "keyakinan model"; angkanya tetap akurasi uji rolling origin (`akurasi_uji`), bukan peluang.
 */
export function labelKeyakinan(nilai: number | [number, number] | null): string {
  if (nilai === null) return "keyakinan model belum dihitung";
  if (typeof nilai === "number") return `keyakinan model ${angka1(nilai)}%`;
  const [min, maks] = nilai.map(angka1);
  return `keyakinan model ${min === maks ? min : `${min}–${maks}`}%`;
}
