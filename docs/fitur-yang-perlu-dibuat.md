# Fitur yang perlu dibuat

Per 29 November 2026. Urut dari yang paling cepat selesai.

| # | Fitur | Bagian | Perkiraan | Syarat mulai |
|---|---|---|---|---|
| 1 | Pesan balasan ke pembeli bisa diubah di Pengaturan | Website | **Kode selesai 5 Des** (lokal, 216 tes lulus) | Migrasi `20261205010000_templat_balasan.sql` di produksi + deploy |
| 2 | Model regresi harga Manalagi per kg | Data | **Kode dibangun 10 Des** (branch `prediksi-harga`) | Migrasi `20261210000000_harga_prediksi.sql` di produksi + deploy + `kirim_supabase.py --semua` |
| 3 | Buku panduan untuk pembeli dan Ibu | Dokumen | 1 hari | Website selesai + 2 keputusan (lihat bawah) |
| 4 | Tarik Blibli tanpa laptop menyala | Data | belum tahu | Cara yang tidak diblokir Blibli belum ditemukan |

---

## 1. Pesan balasan ke pembeli bisa diubah di Pengaturan

**Masalah:** tombol "Hubungi lewat WhatsApp" membuka WA dengan kalimat yang tertulis tetap di
kode. Ibu bisa mengubahnya di WA setiap kali, tapi tidak bisa mengubah isi awalnya.

- Barang biasa: `pesanPenawaranDiterima` di `src/lib/wa.ts`
  ("Halo {nama}, Pesanannya untuk {barang} diterima ya. Harga: {harga}. Enaknya diambil kapan?")
- Pemenang lelang: `pesanMenangLelang` di `src/lib/wa.ts`
  ("Halo {nama}, Tawaranmu {harga} untuk {barang} menang lelang ya. Enaknya diambil kapan?")

**Yang dibuat:**
1. 2 kolom baru di tabel `templat_pesan`: `balas_pesan` dan `balas_lelang` (migrasi baru, batas 1.000 huruf seperti 4 kolom lain).
2. 2 jenis baru di `JENIS_TEMPLAT` (`src/lib/templat.ts`), dengan tag `{nama}`, `{barang}`, `{harga}` dan isi bawaan = kalimat sekarang.
3. 2 kotak baru di Pengaturan, dengan "Contoh hasil" seperti kotak lain.
4. `pesanPenawaranDiterima` dan `pesanMenangLelang` membaca templat; kalau kosong atau gagal dibaca, pakai kalimat bawaan.
5. Tes untuk templat kosong, tag tidak dikenal, dan harga 0.

**Sesudahnya:** perbarui dokumen jobdesk (Pengaturan jadi 6 pesan).

## 2. Model regresi harga Manalagi per kg

Arah model sudah dipilih 13 Okt (opsi A, `docs/keputusan-data-science-2026-10-13.md`):
regresi harga per kg, dengan marketplace sebagai salah satu masukan. Rinciannya ditunda
sampai pipeline selesai.

**Yang perlu diputuskan dulu:** target, masukan (marketplace, kota, toko, berat, …),
algoritma, dan cara menilai model.

**5 Des:** rancangan garis prediksi di grafik "Lonjakan pasar" ada di
`docs/superpowers/specs/2026-12-05-prediksi-harga-design.md`.
**10 Des:** dibangun (rencana `docs/superpowers/plans/2026-12-10-prediksi-harga.md`); latih/uji menyusul.

## 3. Buku panduan untuk pembeli dan Ibu

Rencana lengkap ada di `docs/rencana-buku-panduan.md` (bagian Pembeli dan Admin).

**Keputusan yang belum diambil:**
- Bentuk buku: halaman di website, PDF, atau keduanya.
- Siapa yang menulis bab Pasar dan siapa yang mengambil tangkapan layar.

**Catatan:** rencana itu masih menyebut "grafik 3", padahal grafik 3 sudah dihapus pada 22 Nov.
Bab Pasar perlu disesuaikan dengan dashboard sekarang (angka utama, sebaran harga, grafik lonjakan, tabel lonjakan toko).

## 4. Tarik Blibli tanpa laptop menyala

Blibli memblokir IP pusat data (HTTP 403 Cloudflare ke VPS sejak 27 Okt). Jadi Blibli hanya
bisa ditarik dari laptop, dan laptop harus menyala pukul 06.00 dan 12.00.

Yang sudah dicoba dan gagal:
- VPS DomaiNesia Jakarta: 403.
- Databricks Free Edition: internet keluar dibatasi ke domain tepercaya.

Belum dicoba: belum ada kandidat yang terbukti. Perlu uji dulu sebelum dipilih.

---

## Bukan fitur, tapi masih tertunda

- Branch `pipeline-halaman-kosong` (commit 34d13b3 dan 170689a) belum di-push ke `main`.
  Isinya: halaman kosong Tokopedia dicoba ulang, dan log "tanggal lama berubah".
- Sewa VPS berakhir sekitar akhir November. Kalau tidak diperpanjang, hapus aksi `sinkron_vps`
  dari Task Scheduler dan catat bahwa cadangan Tokopedia hilang.
- Dokumen jobdesk belum punya screenshot halaman Pasar dan Pengaturan (perlu login Ibu).
