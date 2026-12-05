# Riwayat Tabel + Hapus Sementara Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** `/admin/riwayat` menjadi tabel transaksi (saring, urut, halaman) dengan hapus sementara dan tabel "Terhapus" berisi tombol Pulihkan.

**Architecture:** Kolom baru `pesanan.dihapus_at`. Halaman server mengambil semua pesanan `selesai`; komponen klien membagi menjadi aktif/terhapus dan memanggil fungsi murni di `src/lib/riwayat.ts` untuk saring/urut/halaman. Dua server action mengisi/mengosongkan `dihapus_at`.

**Tech Stack:** Next.js 16 (App Router, server actions), Supabase (Postgres + RLS), Vitest, Tailwind.

**Spec:** `docs/superpowers/specs/2026-12-05-riwayat-tabel-design.md`

## Global Constraints

- Urutan: "Tanggal terbaru dulu" (bawaan), "Tanggal terlama dulu", "Harga tertinggi dulu", "Harga terendah dulu".
- Baris per halaman: 10 (bawaan), 25, 50.
- Kolom transaksi: kotak centang, Tanggal, Barang, Pembeli, No. WA, Jenis, Harga. Kolom terhapus: Dihapus, Tanggal, Barang, Pembeli, Harga, Pulihkan.
- Tidak ada hapus permanen. Hapus/pulihkan: id UUID saja, 1–100 sekaligus, hanya `status = 'selesai'`.
- Tanggal transaksi = `diputuskan_at ?? created_at`, ditampilkan WITA.
- Migrasi produksi dan push ke `main` hanya dengan izin pengguna. Uji di Supabase lokal.
- Commit hanya kalau pengguna meminta (aturan sesi); kalau commit, sebut path satu per satu.

## Review Focus

- Halaman sekarang lebih besar dari jumlah halaman sesudah menghapus baris → dijepit ke halaman terakhir, bukan tabel kosong. (Tes di Task 2.)
- Centang yang tertinggal untuk baris yang sudah tidak tampil (ganti saringan/halaman) → centang dibersihkan saat saringan berubah, dan "Hapus terpilih" hanya mengirim id yang dicentang. (Dicek manual Task 4.)
- Pesanan dengan `diputuskan_at` null → tanggal jatuh ke `created_at` saat menyaring bulan dan mengurutkan. (Tes di Task 2.)
- Harga lelang vs pesan → total dan urut harga memakai `hargaAkhir`. (Tes di Task 2.)
- Baris terhapus tidak ikut angka Kotak masuk (`Ringkasan.tsx`). (Task 3.)

---

### Task 1: Migrasi `dihapus_at` + tipe

**Files:**
- Create: `supabase/migrations/20261205000000_riwayat_dihapus.sql`
- Modify: `src/lib/types.ts` (`Pesanan`)

- [ ] Migrasi: `alter table public.pesanan add column if not exists dihapus_at timestamptz;` dengan komentar alasan.
- [ ] `Pesanan` dapat `dihapus_at: string | null` dengan komentar "null = tampil di riwayat".
- [ ] Jalankan migrasi di DB lokal: `docker exec supabase_db_kebun-ibu psql -U postgres -f -` dengan isi file. Expected: `ALTER TABLE`.
- [ ] `npx tsc --noEmit` → exit 0 (perbaiki fixture tes yang membuat `Pesanan` kalau ada).

### Task 2: Fungsi murni `src/lib/riwayat.ts`

**Files:** Create `src/lib/riwayat.ts`, `src/lib/riwayat.test.ts`

**Interfaces (Produces):**
```ts
export type UrutRiwayat = "baru" | "lama" | "mahal" | "murah";
export const NAMA_URUT_RIWAYAT: Record<UrutRiwayat, string>;
export const BARIS_RIWAYAT = [10, 25, 50] as const;
export type SaringanRiwayat = { jenis: "semua" | "pesan" | "lelang"; bulan: string /* "semua" | YYYY-MM */; kueri: string };
export function tanggalRiwayat(p: Pick<Pesanan, "diputuskan_at" | "created_at">): string;
export function kunciBulan(iso: string): string;            // "2026-10" dalam WITA
export function daftarBulan(p: PesananDenganListing[]): { kunci: string; nama: string }[]; // terbaru dulu, unik
export function saringRiwayat(p: PesananDenganListing[], s: SaringanRiwayat): PesananDenganListing[];
export function urutkanRiwayat(p: PesananDenganListing[], urut: UrutRiwayat): PesananDenganListing[]; // tidak mengubah input
export function potongHalaman<T>(daftar: T[], hal: number, baris: number): { isi: T[]; hal: number; total: number };
```
- Jenis "pesan" juga mencocokkan `nawar` lama? Tidak: "pesan" = `jenis === "pesan"`, "lelang" = `jenis !== "pesan"` (nawar lama ikut lelang/tawar, sama seperti `hargaAkhir`).
- Cari memakai `buatPencocok` dengan kata kunci yang sama seperti `DaftarRiwayat` sekarang.
- Urut seri (harga/tanggal sama) → `id` naik, supaya stabil.

- [ ] Tes dulu (gagal karena modul belum ada): jenis; bulan termasuk `diputuskan_at` null → `created_at`; cari nama dan "0812"; 4 urutan + seri; `potongHalaman` (hal 3 dari 25 baris/10 = 5 isi; hal 9 dijepit ke 3; daftar kosong → hal 1, total 1); `daftarBulan` unik terbaru dulu.
- [ ] Implementasi sampai `npx vitest run src/lib/riwayat.test.ts` lulus.

### Task 3: Server action + Ringkasan

**Files:** Modify `src/app/admin/actions.ts`, `src/app/admin/Ringkasan.tsx`, `src/lib/validasi.ts` (+ `validasi.test.ts`)

**Interfaces (Produces):**
```ts
// validasi.ts
export function cekIdRiwayat(ids: unknown): string[] | null; // null kalau bukan array, kosong, >100, atau ada yang bukan UUID
// actions.ts
export async function hapusRiwayat(ids: string[]): Promise<HasilAksi>;    // set dihapus_at = now(), .eq status selesai, .is dihapus_at null
export async function pulihkanRiwayat(ids: string[]): Promise<HasilAksi>; // set dihapus_at = null, .eq status selesai
```
- [ ] Tes `cekIdRiwayat` dulu (kosong, 101, bukan UUID, bukan array, 2 UUID sah) → gagal → implementasi → lulus.
- [ ] Action memakai `cekIdRiwayat`; galat → `{ ok:false, pesan:"Gagal menghapus." / "Gagal memulihkan." }`; sukses → `segarkan()`.
- [ ] `Ringkasan.tsx`: query selesai tambah `.is("dihapus_at", null)`.

### Task 4: UI Riwayat

**Files:** Modify `src/app/admin/riwayat/page.tsx`, rewrite `src/app/admin/riwayat/DaftarRiwayat.tsx`; Create `src/app/admin/riwayat/TabelTerhapus.tsx`

- [ ] `page.tsx`: tetap ambil semua `selesai`; kosong-sama-sekali tetap memakai pesan kosong yang sekarang.
- [ ] `DaftarRiwayat`: aktif = `dihapus_at === null`. Baris saringan: `Pilihan` jenis, `Pilihan` bulan, `KotakCari`. Baris pengaturan: `Pilihan` urut dan baris. Kotak total hijau (total dari hasil saring, semua halaman). Tabel gaya `TabelLonjakan` (`overflow-x-auto`, `min-w-[720px]`), centang per baris + centang semua di halaman ini. Tombol "Hapus terpilih (N)" → `confirm()` dengan teks spec → `hapusRiwayat`. Nav halaman memakai `nomorHalaman` dan gaya `TOMBOL` (tombol, bukan link). Ganti saringan/urut/baris → hal 1 dan centang dikosongkan.
- [ ] `TabelTerhapus`: hanya tampil kalau ada; urut `dihapus_at` terbaru; tombol "Pulihkan" per baris → `pulihkanRiwayat([id])`; tombol nonaktif saat berjalan; galat tampil di bawah tabel.
- [ ] `npx tsc --noEmit`, `npx eslint src/app/admin src/lib`, `npx vitest run` → semua lulus.
- [ ] Situs lokal (Supabase lokal, env override, port 3005): buat 12 pesanan `selesai` uji di DB lokal, ambil screenshot tabel, hapus 2, screenshot tabel Terhapus, pulihkan 1, screenshot.
