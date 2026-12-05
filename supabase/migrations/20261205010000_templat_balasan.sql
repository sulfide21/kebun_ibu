-- Pesan balasan ke pembeli bisa diubah di Pengaturan (5 Des 2026).
-- Kosong = teks bawaan di src/lib/templat.ts (sama dengan teks lama di wa.ts).
-- Batas 1.000 huruf seperti 4 kolom lain. Tidak ada policy/grant baru: tabel ini
-- sudah hanya bisa dibaca dan diubah pengelola.
alter table public.templat_pesan add column if not exists balas_pesan  text not null default '';
alter table public.templat_pesan add column if not exists balas_lelang text not null default '';

alter table public.templat_pesan drop constraint if exists templat_pesan_panjang;
alter table public.templat_pesan add constraint templat_pesan_panjang check (
  char_length(wa_pesan) <= 1000 and char_length(wa_lelang) <= 1000 and
  char_length(bagikan_jual) <= 1000 and char_length(bagikan_lelang) <= 1000 and
  char_length(balas_pesan) <= 1000 and char_length(balas_lelang) <= 1000
);
