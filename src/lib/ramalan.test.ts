import { describe, expect, it } from "vitest";
import {
  deretRamalan,
  gabungRamalan,
  labelKeyakinan,
  ramalanSegar,
  rentangAkurasi,
  type Ramalan,
  type TitikRamalan,
} from "./ramalan";

const baris = (tanggal: string, produk_key: string, dasar: number, ramalan: number, akurasi: number | null = 96): Ramalan => ({
  tanggal_dasar: "2026-12-10",
  tanggal,
  produk_key,
  harga_per_kg_dasar: dasar,
  harga_ramalan: ramalan,
  akurasi_uji: akurasi,
});

describe("deretRamalan", () => {
  it("ramalan menyambung dari titik terakhir garis A", () => {
    const r = [baris("2026-12-11", "a", 10_000, 11_000), baris("2026-12-11", "b", 20_000, 22_000)];
    const [titik] = deretRamalan(r, 5);
    expect(titik.tanggal).toBe("2026-12-11");
    expect(titik.ubah).toBeCloseTo(15.5); // 1,05 × 1,1 − 1
  });

  it("ramalan kosong → deret kosong", () => {
    expect(deretRamalan([], 3)).toEqual([]);
  });

  it("urut tanggal dan akurasi per tanggal", () => {
    const r = [
      baris("2026-12-12", "a", 10_000, 10_000, 95.2),
      baris("2026-12-11", "a", 10_000, 10_000, 97.1),
      baris("2026-12-11", "b", 20_000, 20_000, 97.1),
    ];
    const d = deretRamalan(r, 0);
    expect(d.map((t) => t.tanggal)).toEqual(["2026-12-11", "2026-12-12"]);
    expect(d.map((t) => t.akurasi)).toEqual([97.1, 95.2]);
    expect(d.map((t) => t.ubah)).toEqual([0, 0]);
  });

  it("akurasi kosong tetap null", () => {
    expect(deretRamalan([baris("2026-12-11", "a", 10_000, 10_000, null)], 0)[0].akurasi).toBeNull();
  });
});

describe("ramalanSegar", () => {
  it("ramalan basi tidak segar", () => {
    expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-12T10:00:00+07:00"))).toBe(true);
    expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-13T10:00:00+07:00"))).toBe(false);
    expect(ramalanSegar("2026-12-09", "2026-12-10", new Date("2026-12-10T10:00:00+07:00"))).toBe(false);
  });

  it("segar memakai tanggal Jakarta, bukan UTC", () => {
    // 23.30 UTC tanggal 12 = 06.30 WIB tanggal 13 → sudah 3 hari sesudah dasar
    expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-12T23:30:00Z"))).toBe(false);
    // 18.00 UTC tanggal 11 = 01.00 WIB tanggal 12 → masih 2 hari
    expect(ramalanSegar("2026-12-10", "2026-12-10", new Date("2026-12-11T18:00:00Z"))).toBe(true);
  });
});

describe("rentangAkurasi", () => {
  it("min dan maks, null diabaikan", () => {
    const t = [
      { tanggal: "2026-12-11", ubah: 0, akurasi: 97.6 },
      { tanggal: "2026-12-12", ubah: 0, akurasi: null },
      { tanggal: "2026-12-13", ubah: 0, akurasi: 94.8 },
    ];
    expect(rentangAkurasi(t)).toEqual([94.8, 97.6]);
  });

  it("semua null → null", () => {
    expect(rentangAkurasi([{ tanggal: "2026-12-11", ubah: 0, akurasi: null }])).toBeNull();
    expect(rentangAkurasi([])).toBeNull();
  });
});

describe("gabungRamalan", () => {
  const tujuhTitik: TitikRamalan[] = Array.from({ length: 7 }, (_, i) => ({
    tanggal: `2026-12-${String(11 + i).padStart(2, "0")}`,
    ubah: 4 + i,
    akurasi: 96,
  }));
  const data = [
    { tanggal: "2026-12-09", ubah: 2 as number | null },
    { tanggal: "2026-12-10", ubah: 4 as number | null },
  ];

  it("menyambung di titik terakhir dan menambah 7 baris masa depan", () => {
    const g = gabungRamalan(data, tujuhTitik, 4, { ubah: null });
    expect(g).toHaveLength(9);
    expect(g[0]).toMatchObject({ ramalan: null, masaDepan: false, ubah: 2 });
    expect(g[1]).toMatchObject({ ramalan: 4, masaDepan: false, ubah: 4 });
    expect(g[2]).toMatchObject({ tanggal: "2026-12-11", ramalan: 4, akurasi: 96, masaDepan: true, ubah: null });
    expect(g[8].tanggal).toBe("2026-12-17");
  });

  it("tanpa ramalan data tidak berubah panjang dan tidak ada sambungan", () => {
    const g = gabungRamalan(data, [], 4, { ubah: null });
    expect(g).toHaveLength(2);
    expect(g.every((b) => b.ramalan === null && !b.masaDepan)).toBe(true);
  });
});

describe("labelKeyakinan (permintaan pengguna 11 Des: \"akurasi uji\" → \"keyakinan model\")", () => {
  it("satu angka untuk tooltip", () => {
    expect(labelKeyakinan(94.8)).toBe("keyakinan model 94,8%");
  });
  it("rentang untuk legenda", () => {
    expect(labelKeyakinan([94.8, 97.6])).toBe("keyakinan model 94,8–97,6%");
  });
  it("rentang sama ditulis sekali", () => {
    expect(labelKeyakinan([96, 96])).toBe("keyakinan model 96%");
  });
  it("belum ada angka", () => {
    expect(labelKeyakinan(null)).toBe("keyakinan model belum dihitung");
  });
});
