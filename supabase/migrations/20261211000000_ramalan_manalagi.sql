-- =====================================================================
-- Kebun Ibu - ramalan harga Manalagi 7 hari ke depan
-- Jalankan SETELAH 20261210000000_harga_prediksi.sql, lewat SQL Editor di dashboard supabase.com,
-- SEBELUM situs yang membaca tabel ini di-deploy. Aman dijalankan ulang berkali-kali.
-- Rancangan: docs/superpowers/specs/2026-12-11-ramalan-7-hari-design.md (bagian 5.5)
-- =====================================================================

-- Seluruh isi diganti setiap kiriman laptop (data-science/kirim_supabase.py, ramalan_harga.py).
create table if not exists public.ramalan_manalagi (
  tanggal_dasar       date             not null,   -- tanggal data terakhir yang terkirim
  tanggal             date             not null,   -- tanggal yang diramal (dasar + 1 … dasar + 7)
  produk_key          text             not null,
  sumber              text             not null check (sumber in ('blibli', 'tokopedia')),
  nama_toko           text,
  provinsi_kode       text,
  kabkota_kode        text,
  harga_per_kg_dasar  double precision not null,   -- harga produk pada tanggal_dasar
  harga_ramalan       double precision not null,
  akurasi_uji         double precision,            -- akurasi uji rolling origin jarak hari ini (%)
  primary key (tanggal, produk_key)
);

revoke all on public.ramalan_manalagi from anon, authenticated;
grant select on public.ramalan_manalagi to authenticated;
grant select, insert, delete on public.ramalan_manalagi to service_role;

alter table public.ramalan_manalagi enable row level security;
drop policy if exists ramalan_manalagi_baca_pengelola on public.ramalan_manalagi;
create policy ramalan_manalagi_baca_pengelola on public.ramalan_manalagi
  for select to authenticated using (public.is_pengelola());

-- Mengganti seluruh isi ramalan_manalagi dalam satu transaksi (±200 baris). p_baris = [] mengosongkan.
create or replace function public.ganti_ramalan_manalagi(p_baris jsonb)
returns void
language plpgsql
set search_path = public, pg_temp
as $grm$
begin
  delete from public.ramalan_manalagi where true;
  insert into public.ramalan_manalagi
    select * from jsonb_populate_recordset(null::public.ramalan_manalagi, p_baris);
end;
$grm$;

revoke all on function public.ganti_ramalan_manalagi(jsonb) from public, anon, authenticated;
grant execute on function public.ganti_ramalan_manalagi(jsonb) to service_role;

-- Supaya PostgREST langsung mengenal tabel dan fungsi baru (pola migrasi 20261113 dan 20261115).
notify pgrst, 'reload schema';
