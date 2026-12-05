import { rupiah } from "./format";
import { hargaAkhir } from "./lelang";
import { isiTemplat, pakaiTemplat, type TemplatPesan } from "./templat";
import type { Listing, PesananDenganListing } from "./types";
import { formatWita } from "./waktu";

export function alamatSitus(): string {
  return (
    process.env.NEXT_PUBLIC_SITE_URL?.replace(/\/$/, "") ||
    "https://kebun-ibu.vercel.app"
  );
}

export function linkWa(no: string, pesan: string): string {
  return `https://wa.me/${no}?text=${encodeURIComponent(pesan)}`;
}

/** Pesan siap tempel untuk dibagikan Ibu/Bapak ke grup keluarga. */
export function pesanBagikan(listing: Listing, templat: Partial<TemplatPesan> = {}): string {
  const link = `${alamatSitus()}/l/${listing.id}`;

  if (listing.mode === "lelang" && listing.batas_waktu) {
    return isiTemplat(pakaiTemplat(templat.bagikan_lelang, "bagikan_lelang"), {
      barang: listing.judul,
      harga_mulai: rupiah(listing.harga),
      satuan: listing.satuan,
      ditutup: formatWita(new Date(listing.batas_waktu)),
      link,
    });
  }

  return isiTemplat(pakaiTemplat(templat.bagikan_jual, "bagikan_jual"), {
    barang: listing.judul,
    harga: rupiah(listing.harga),
    satuan: listing.satuan,
    link,
  });
}

/**
 * Isi balasan dari templat Pengaturan (kosong = teks bawaan). Harga 0 berarti tidak diketahui:
 * baris yang memuat {harga} dibuang, bukan ditulis "Rp 0" (perilaku lama dipertahankan).
 */
function isiBalasan(
  jenis: "balas_pesan" | "balas_lelang",
  templat: Partial<TemplatPesan>,
  nilai: { nama: string; barang: string; harga: number },
): string {
  let teks = pakaiTemplat(templat[jenis], jenis);
  if (nilai.harga <= 0) {
    teks = teks
      .split("\n")
      .filter((baris) => !baris.includes("{harga}"))
      .join("\n");
  }
  return isiTemplat(teks, { nama: nilai.nama, barang: nilai.barang, harga: rupiah(nilai.harga) });
}

/** Dikirim Ibu/Bapak ke pemenang lelang. */
export function pesanMenangLelang(
  nama: string,
  judul: string,
  harga: number,
  templat: Partial<TemplatPesan> = {},
): string {
  return isiBalasan("balas_lelang", templat, { nama, barang: judul, harga });
}

/** Dibuka Ibu/Bapak setelah menerima pesanan, untuk menghubungi pembeli. */
export function pesanPenawaranDiterima(
  pesanan: PesananDenganListing,
  templat: Partial<TemplatPesan> = {},
): string {
  const nilai = hargaAkhir(pesanan);
  const judul = pesanan.listings?.judul || pesanan.judul_snapshot || "barang";

  if (pesanan.jenis === "lelang") return pesanMenangLelang(pesanan.nama, judul, nilai, templat);
  return isiBalasan("balas_pesan", templat, { nama: pesanan.nama, barang: judul, harga: nilai });
}
