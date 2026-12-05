"use client";

import { useState, useTransition } from "react";
import { pulihkanRiwayat } from "@/app/admin/actions";
import { rupiah, tanggalSingkatWita } from "@/lib/format";
import { hargaAkhir } from "@/lib/lelang";
import { tanggalRiwayat } from "@/lib/riwayat";
import type { PesananDenganListing } from "@/lib/types";

const KOLOM = ["Dihapus", "Tanggal", "Barang", "Pembeli", "Harga", ""];

/**
 * Penjualan yang dihapus dari Riwayat, untuk yang terhapus tidak sengaja. Hanya bisa
 * dipulihkan; tidak ada hapus permanen (keputusan 5 Des 2026). Tidak tampil kalau kosong.
 */
export default function TabelTerhapus({ terhapus }: { terhapus: PesananDenganListing[] }) {
  const [sedang, setSedang] = useState<string | null>(null);
  const [galat, setGalat] = useState<string | null>(null);
  const [, mulai] = useTransition();

  if (terhapus.length === 0) return null;

  const urut = [...terhapus].sort((a, b) => (b.dihapus_at ?? "").localeCompare(a.dihapus_at ?? "") || a.id.localeCompare(b.id));

  function pulihkan(id: string) {
    setGalat(null);
    setSedang(id);
    mulai(async () => {
      const r = await pulihkanRiwayat([id]);
      if (!r.ok) setGalat(r.pesan ?? "Gagal memulihkan.");
      setSedang(null);
    });
  }

  return (
    <section className="mt-8 rounded-[10px] border-2 border-dashed border-daun-muda bg-putih p-4">
      <h2 className="text-xl font-bold text-daun-tua">Terhapus</h2>
      <p className="mb-3 text-daun">Tidak dihitung di total. Tekan Pulihkan kalau terhapus tidak sengaja.</p>

      <div className="-mx-4 overflow-x-auto px-4">
        <table className="w-full min-w-[620px] text-left text-base">
          <thead className="text-sm text-daun">
            <tr>
              {KOLOM.map((k, i) => (
                <th key={`${k}-${i}`} className="border-b-2 border-kertas-tua py-2 pr-3 font-semibold">
                  {k}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {urut.map((p) => (
              <tr key={p.id} className="border-b border-kertas-tua text-daun">
                <td className="py-2 pr-3 whitespace-nowrap">{tanggalSingkatWita(p.dihapus_at!)}</td>
                <td className="py-2 pr-3 whitespace-nowrap">{tanggalSingkatWita(tanggalRiwayat(p))}</td>
                <td className="py-2 pr-3">{p.listings?.judul || p.judul_snapshot || "(dihapus)"}</td>
                <td className="py-2 pr-3">{p.nama}</td>
                <td className="angka py-2 pr-3 whitespace-nowrap">{rupiah(hargaAkhir(p))}</td>
                <td className="py-2 text-right">
                  <button
                    type="button"
                    onClick={() => pulihkan(p.id)}
                    disabled={sedang !== null}
                    className="min-h-11 rounded-full border-2 border-daun-tua px-4 font-bold text-daun-tua disabled:opacity-60"
                  >
                    {sedang === p.id ? "Memulihkan…" : "Pulihkan"}
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {galat ? <p className="mt-2 font-semibold text-bata">{galat}</p> : null}
    </section>
  );
}
