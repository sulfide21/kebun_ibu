-- Garis prediksi model di grafik "Lonjakan pasar" (10 Des 2026).
-- Tebakan harga per kg dari model Ridge (data-science/model_harga.py), diisi kirim_supabase.py.
-- Kosong = belum ada tebakan (mis. cuaca gagal diambil); garis prediksi tidak tampil.
-- RPC ganti_pasar_manalagi tidak berubah: jsonb_populate_recordset mengikuti kolom tabel.
-- Rancangan: docs/superpowers/specs/2026-12-05-prediksi-harga-design.md bagian 5.4.
alter table public.pasar_manalagi add column if not exists harga_prediksi double precision;
