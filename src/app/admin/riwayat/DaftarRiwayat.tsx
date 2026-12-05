"use client";

import { useMemo, useState, useTransition } from "react";
import KotakCari from "@/components/KotakCari";
import { hapusRiwayat } from "@/app/admin/actions";
import { Pilihan } from "@/app/admin/pasar/Saringan";
import { rupiah, tampilkanNoWa, tanggalSingkatWita } from "@/lib/format";
import { hargaAkhir } from "@/lib/lelang";
import {
  BARIS_RIWAYAT,
  NAMA_URUT_RIWAYAT,
  bulanBerlaku,
  daftarBulan,
  pilihanTerlihat,
  potongHalaman,
  saringRiwayat,
  tanggalRiwayat,
  urutkanRiwayat,
  type SaringanRiwayat,
  type UrutRiwayat,
} from "@/lib/riwayat";
import { nomorHalaman } from "@/lib/tabelLonjakan";
import type { PesananDenganListing } from "@/lib/types";
import TabelTerhapus from "./TabelTerhapus";

const TOMBOL = "inline-flex min-h-11 min-w-11 items-center justify-center rounded-full px-3 font-semibold";
const KOLOM = ["Tanggal", "Barang", "Pembeli", "No. WA", "Jenis", "Harga"];

/**
 * Tabel transaksi Riwayat + tabel Terhapus di bawahnya. Semua baris sudah di browser
 * (puluhan per musim), jadi saring/urut/halaman langsung tanpa memuat ulang.
 */
export default function DaftarRiwayat({ selesai }: { selesai: PesananDenganListing[] }) {
  const aktif = useMemo(() => selesai.filter((p) => p.dihapus_at === null), [selesai]);
  const terhapus = useMemo(() => selesai.filter((p) => p.dihapus_at !== null), [selesai]);

  const [saringan, setSaringan] = useState<SaringanRiwayat>({ jenis: "semua", bulan: "semua", kueri: "" });
  const [urut, setUrut] = useState<UrutRiwayat>("baru");
  const [baris, setBaris] = useState<number>(BARIS_RIWAYAT[0]);
  const [hal, setHal] = useState(1);
  const [dipilih, setDipilih] = useState<Set<string>>(new Set());
  const [konfirmasi, setKonfirmasi] = useState(false);
  const [galat, setGalat] = useState<string | null>(null);
  const [menunggu, mulai] = useTransition();

  const bulan = useMemo(() => daftarBulan(aktif), [aktif]);
  // Bulan yang semua barisnya baru saja dihapus hilang dari menu; saringannya ikut kembali ke "semua".
  const bulanAktif = bulanBerlaku(saringan.bulan, bulan);
  const hasil = useMemo(
    () => urutkanRiwayat(saringRiwayat(aktif, { ...saringan, bulan: bulanAktif }), urut),
    [aktif, saringan, bulanAktif, urut],
  );
  const halaman = potongHalaman(hasil, hal, baris);
  const total = hasil.reduce((j, p) => j + hargaAkhir(p), 0);
  const menyaring = saringan.kueri.trim() !== "" || saringan.jenis !== "semua" || bulanAktif !== "semua";

  // Ganti saringan/urut/baris: kembali ke halaman 1 dan centang dikosongkan, supaya
  // tidak ada baris tercentang yang sudah tidak terlihat lalu ikut terhapus.
  function ubah(aksi: () => void) {
    aksi();
    setHal(1);
    setDipilih(new Set());
    setKonfirmasi(false);
  }

  const idHalaman = halaman.isi.map((p) => p.id);
  // Yang dihapus hanya yang dicentang DAN terlihat sekarang; centang lain tidak pernah ikut.
  const terpilih = pilihanTerlihat(dipilih, idHalaman);
  const semuaTercentang = idHalaman.length > 0 && idHalaman.every((id) => dipilih.has(id));

  // Pindah halaman = centang dikosongkan, sama seperti ganti saringan.
  function keHal(n: number) {
    setHal(n);
    setDipilih(new Set());
    setKonfirmasi(false);
  }

  function centang(id: string) {
    setDipilih((lama) => {
      const baru = new Set(lama);
      if (baru.has(id)) baru.delete(id);
      else baru.add(id);
      return baru;
    });
    setKonfirmasi(false);
  }

  function centangHalaman() {
    setDipilih((lama) => {
      const baru = new Set(lama);
      for (const id of idHalaman) {
        if (semuaTercentang) baru.delete(id);
        else baru.add(id);
      }
      return baru;
    });
    setKonfirmasi(false);
  }

  function hapus() {
    setGalat(null);
    mulai(async () => {
      const r = await hapusRiwayat(terpilih);
      if (!r.ok) {
        setGalat(r.pesan ?? "Gagal menghapus.");
        return;
      }
      setDipilih(new Set());
      setKonfirmasi(false);
    });
  }

  return (
    <>
      <div className="mb-3 grid gap-2 sm:grid-cols-2">
        <Pilihan
          label="Jenis penjualan"
          value={saringan.jenis}
          onChange={(e) => ubah(() => setSaringan({ ...saringan, jenis: e.target.value as SaringanRiwayat["jenis"] }))}
        >
          <option value="semua">Semua jenis</option>
          <option value="pesan">Pesan (sesuai harga)</option>
          <option value="lelang">Lelang</option>
        </Pilihan>
        <Pilihan label="Bulan" value={bulanAktif} onChange={(e) => ubah(() => setSaringan({ ...saringan, bulan: e.target.value }))}>
          <option value="semua">Semua bulan</option>
          {bulan.map((b) => (
            <option key={b.kunci} value={b.kunci}>
              {b.nama}
            </option>
          ))}
        </Pilihan>
      </div>

      <KotakCari
        nilai={saringan.kueri}
        ubah={(kueri) => ubah(() => setSaringan({ ...saringan, kueri }))}
        label="Cari penjualan"
        petunjuk="Cari nama, barang, nomor WA, harga…"
        hasil={hasil.length}
        total={aktif.length}
      />

      {/* Totalnya ikut menyusut saat menyaring: mengetik satu nama langsung memberi
          jumlah belanja orang itu. Dihitung dari semua halaman, bukan halaman ini saja. */}
      <div className="mb-6 rounded-[10px] border-2 border-daun-tua bg-daun-tua px-5 py-4 text-putih">
        <p className="text-base text-putih/80">{menyaring ? "Total yang cocok dengan saringan" : "Total seluruh penjualan"}</p>
        <p className="angka text-4xl font-extrabold text-emas">{rupiah(total)}</p>
        <p className="mt-1 text-base text-putih/80">dari {hasil.length} penjualan</p>
      </div>

      <section className="rounded-[10px] bg-putih p-4">
        <div className="mb-3 grid max-w-2xl grid-cols-1 gap-2 sm:grid-cols-2">
          <Pilihan label="Urutkan" value={urut} onChange={(e) => ubah(() => setUrut(e.target.value as UrutRiwayat))}>
            {(Object.keys(NAMA_URUT_RIWAYAT) as UrutRiwayat[]).map((u) => (
              <option key={u} value={u}>
                {NAMA_URUT_RIWAYAT[u]}
              </option>
            ))}
          </Pilihan>
          <Pilihan label="Baris per halaman" value={String(baris)} onChange={(e) => ubah(() => setBaris(Number(e.target.value)))}>
            {BARIS_RIWAYAT.map((b) => (
              <option key={b} value={b}>
                {b} baris per halaman
              </option>
            ))}
          </Pilihan>
        </div>

        {hasil.length === 0 ? (
          <p className="py-6 text-center text-daun">Tidak ketemu. Coba kata lain atau ubah saringan.</p>
        ) : (
          <>
            <div className="-mx-4 overflow-x-auto px-4">
              <table className="w-full min-w-[720px] text-left text-base">
                <thead className="text-sm text-daun">
                  <tr>
                    <th className="w-10 border-b-2 border-kertas-tua py-2 pr-3">
                      <input
                        type="checkbox"
                        aria-label="Pilih semua di halaman ini"
                        checked={semuaTercentang}
                        onChange={centangHalaman}
                        className="h-5 w-5 accent-daun-tua"
                      />
                    </th>
                    {KOLOM.map((k) => (
                      <th key={k} className="border-b-2 border-kertas-tua py-2 pr-3 font-semibold">
                        {k}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {halaman.isi.map((p) => (
                    <tr key={p.id} className={`border-b border-kertas-tua ${dipilih.has(p.id) ? "bg-kertas" : ""}`}>
                      <td className="py-2 pr-3">
                        <input
                          type="checkbox"
                          aria-label={`Pilih penjualan ${p.nama}`}
                          checked={dipilih.has(p.id)}
                          onChange={() => centang(p.id)}
                          className="h-5 w-5 accent-daun-tua"
                        />
                      </td>
                      <td className="py-2 pr-3 whitespace-nowrap">{tanggalSingkatWita(tanggalRiwayat(p))}</td>
                      <td className="py-2 pr-3">{p.listings?.judul || p.judul_snapshot || "(dihapus)"}</td>
                      <td className="py-2 pr-3">{p.nama}</td>
                      <td className="angka py-2 pr-3 whitespace-nowrap">{tampilkanNoWa(p.no_wa)}</td>
                      <td className="py-2 pr-3">{p.jenis === "pesan" ? "Pesan" : "Lelang"}</td>
                      <td className="angka py-2 pr-3 font-semibold whitespace-nowrap">{rupiah(hargaAkhir(p))}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {halaman.total > 1 && (
              <nav aria-label="Halaman riwayat" className="mt-3 flex flex-wrap items-center gap-1">
                {halaman.hal > 1 && (
                  <button type="button" onClick={() => keHal(halaman.hal - 1)} aria-label="Halaman sebelumnya" className={`${TOMBOL} text-daun-tua`}>
                    ‹
                  </button>
                )}
                {nomorHalaman(halaman.hal, halaman.total).map((n, i) =>
                  n === "…" ? (
                    <span key={`celah-${i}`} className="px-1 text-daun">
                      …
                    </span>
                  ) : n === halaman.hal ? (
                    <span key={n} aria-current="page" className={`${TOMBOL} bg-daun-tua text-putih`}>
                      {n}
                    </span>
                  ) : (
                    <button key={n} type="button" onClick={() => keHal(n)} className={`${TOMBOL} text-daun-tua`}>
                      {n}
                    </button>
                  ),
                )}
                {halaman.hal < halaman.total && (
                  <button type="button" onClick={() => keHal(halaman.hal + 1)} aria-label="Halaman berikutnya" className={`${TOMBOL} text-daun-tua`}>
                    ›
                  </button>
                )}
              </nav>
            )}
          </>
        )}

        <div className="mt-4 border-t-2 border-kertas-tua pt-4">
          {konfirmasi ? (
            <div className="rounded-[10px] border-2 border-bata bg-putih p-4">
              <p className="font-semibold text-daun-tua">
                Hapus {terpilih.length} penjualan dari riwayat? Bisa dipulihkan di tabel bawah.
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={hapus}
                  disabled={menunggu}
                  className="min-h-11 rounded-full bg-bata px-5 font-bold text-putih disabled:opacity-60"
                >
                  {menunggu ? "Menghapus…" : "Ya, hapus"}
                </button>
                <button
                  type="button"
                  onClick={() => setKonfirmasi(false)}
                  disabled={menunggu}
                  className="min-h-11 rounded-full border-2 border-daun-tua px-5 font-bold text-daun-tua"
                >
                  Batal
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              onClick={() => setKonfirmasi(true)}
              disabled={terpilih.length === 0}
              className="min-h-11 rounded-full border-2 border-bata px-5 font-bold text-bata disabled:border-kertas-tua disabled:text-daun/60"
            >
              Hapus terpilih{terpilih.length ? ` (${terpilih.length})` : ""}
            </button>
          )}
          {galat ? <p className="mt-2 font-semibold text-bata">{galat}</p> : null}
        </div>
      </section>

      <TabelTerhapus terhapus={terhapus} />
    </>
  );
}
