# Riwayat jadi tabel, dengan hapus sementara (soft delete)

Tanggal: 5 Des 2026. Status: menunggu persetujuan.

## Tujuan

Halaman `/admin/riwayat` sekarang berisi kartu per bulan yang tidak bisa diklik. Pengguna ingin
**tabel transaksi** yang bisa disaring, diurutkan, dan dibagi per halaman seperti tabel "Lonjakan toko"
di `/admin/pasar`. Beberapa baris (misalnya uji coba "test / klnhjkl") bisa dipilih lalu dihapus
**sementara**. Baris yang terhapus tidak sengaja bisa dipulihkan.

## Yang dibuat

1. **Tabel transaksi** (baris `status = 'selesai'` dan `dihapus_at` kosong)
   - Saringan: jenis (semua / pesan / lelang), bulan (semua / tiap bulan yang ada datanya), dan kotak
     cari yang sudah ada (`KotakCari` + `buatPencocok`, kata kunci sama seperti sekarang).
   - Urutan: tanggal terbaru dulu (bawaan), tanggal terlama dulu, harga tertinggi, harga terendah.
   - Baris per halaman: 10 (bawaan), 25, 50. Tombol halaman sebelum/sesudah. Mengganti saringan,
     urutan, atau baris per halaman kembali ke halaman 1.
   - Kolom: kotak centang, Tanggal, Barang, Pembeli, No. WA, Jenis, Harga.
   - Di HP tabel digeser ke samping (`overflow-x-auto` + lebar minimum), seperti `TabelLonjakan`.
   - Tampilan pilihan memakai komponen dan gaya yang sama dengan `PengaturanTabel` di Pasar.
2. **Hapus terpilih**: tombol aktif kalau ada baris dicentang; konfirmasi
   ("Hapus N penjualan dari riwayat? Bisa dipulihkan di tabel bawah."). Mengisi `dihapus_at = now()`.
3. **Kotak total hijau** tetap ada, menghitung baris tabel transaksi yang lolos saringan
   (bukan hanya halaman yang tampil). Baris terhapus tidak ikut.
4. **Tabel "Terhapus"** di bawah tabel transaksi, hanya tampil kalau ada isinya.
   - Kolom: Dihapus (tanggal), Tanggal, Barang, Pembeli, Harga, tombol **Pulihkan** per baris.
   - **Tidak ada hapus permanen** (keputusan pengguna).
   - Pulihkan mengosongkan `dihapus_at`; barisnya kembali ke tabel transaksi.
   - Urut dari yang paling baru dihapus. Tanpa saringan dan tanpa halaman.
5. **Ringkasan di Kotak masuk** (`Ringkasan.tsx`, total dan rata-rata bulan ini/lalu) ikut
   mengabaikan baris yang dihapus, supaya angkanya sama dengan Riwayat.

## Database (Supabase produksi, perlu persetujuan sebelum dijalankan)

Migrasi baru `supabase/migrations/20261205000000_riwayat_dihapus.sql`:

- `alter table public.pesanan add column if not exists dihapus_at timestamptz;` (kosong = tidak dihapus)
- Tidak ada policy atau grant baru: `pesanan_kelola_admin` (pengelola boleh semua) dan
  `grant update ... to authenticated` sudah mencakup kolom ini. Publik tetap tidak bisa membaca `pesanan`.

## Pendekatan yang dipertimbangkan

| Pilihan | Untung | Rugi | Dipilih |
|---|---|---|---|
| A. Kolom `dihapus_at` | Status asli tetap; pulihkan = kosongkan kolom; tahu kapan dihapus | 1 kolom baru | **Ya** (pilihan Claude, pengguna tidak memilih lain) |
| B. Status baru `dihapus` | Tanpa kolom baru | Status asal hilang; check constraint status harus diubah | Tidak |

Halaman tabel dihitung di browser, bukan di server seperti tabel Pasar: riwayat paling banyak
puluhan baris per musim, jadi pencarian tetap langsung tanpa memuat ulang.

## Keputusan Claude (boleh dikoreksi)

- Server action baru `hapusRiwayat(ids: string[])` dan `pulihkanRiwayat(ids: string[])` di
  `src/app/admin/actions.ts`: hanya id berbentuk UUID, paling banyak 100 sekaligus, hanya baris
  `status = 'selesai'`. Lewat klien sesi biasa supaya RLS pengelola yang menjaga.
- Logika saring/urut/halaman dibuat sebagai fungsi murni di `src/lib/riwayat.ts` supaya bisa dites.
- Pengelompokan per bulan dengan rata-rata bulanan dihapus; bulan menjadi saringan.

## Bukan bagian pekerjaan ini

- Hapus permanen.
- Mengubah Kotak masuk, Barang, atau halaman tawaran lelang (selain angka Ringkasan di poin 5).

## Tes

- `riwayat.ts`: saring jenis/bulan/cari, keempat urutan, potong halaman, halaman di luar batas
  dijepit, total ikut saringan, baris dihapus tidak masuk tabel transaksi.
- Action: id bukan UUID ditolak, daftar kosong ditolak, lebih dari 100 ditolak.
- Dicek di situs lokal (Supabase lokal) dengan screenshot sebelum minta izin migrasi produksi dan push.
