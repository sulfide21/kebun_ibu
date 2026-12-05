-- Hapus sementara di halaman Riwayat (5 Des 2026).
-- Kosong = tampil di riwayat. Terisi = disembunyikan sejak waktu itu; bisa
-- dipulihkan dengan mengosongkannya lagi. Status asli pesanan ("selesai") tidak
-- diubah, jadi tidak ada yang perlu ditebak saat memulihkan.
-- Tidak ada policy/grant baru: pesanan_kelola_admin (pengelola boleh semua) dan
-- grant update ke authenticated sudah mencakup kolom ini. Publik tetap tidak
-- bisa membaca pesanan.
alter table public.pesanan add column if not exists dihapus_at timestamptz;

-- Kiriman publik tidak boleh membawa dihapus_at. Tanpa ini, panggilan API
-- langsung dengan anon key bisa mengirim pesanan yang sejak awal tersembunyi
-- di tabel Terhapus. Sama persis dengan 20261004000000_lelang.sql, ditambah
-- satu syarat dihapus_at is null.
drop policy if exists pesanan_kirim_publik on public.pesanan;
create policy pesanan_kirim_publik on public.pesanan
  for insert to anon, authenticated
  with check (
    pesanan.status = 'baru'
    and pesanan.diputuskan_at is null
    and pesanan.dihapus_at is null
    and pesanan.created_at = now()
    and exists (
      select 1 from public.listings l
      where l.id = pesanan.listing_id
        and l.status = 'tersedia'
        and (
          (pesanan.jenis = 'pesan' and l.mode = 'jual')
          or
          (pesanan.jenis = 'lelang' and l.mode = 'lelang'
             and now() < l.batas_waktu
             and pesanan.harga_tawar >= l.harga)
        )
    )
  );
