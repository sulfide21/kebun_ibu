"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ReferenceArea,
  ReferenceLine,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useState } from "react";
import { AMBANG_PASAR, AMBANG_TOKO, labelSumbu, tanggalPanjang, type Satuan, type Titik } from "@/lib/pasar";
import { gabungRamalan, rentangAkurasi, type TitikRamalan } from "@/lib/ramalan";
import { KotakTooltip, SUMBU, WARNA, titikGaris } from "./gaya";

type PropsLabel = { x?: number | string; y?: number | string; width?: number | string; height?: number | string; value?: unknown };

/**
 * Jumlah toko di ujung batang (bukan di garis 0). Recharts bisa memberi tinggi negatif untuk
 * batang ke bawah, jadi ujungnya dihitung dari kedua sisi kotak.
 */
function labelUjung(arah: "atas" | "bawah") {
  return function Label({ x, y, width, height, value }: PropsLabel) {
    const n = Math.abs(Number(value));
    if (!n) return null;
    const atas = Math.min(Number(y), Number(y) + Number(height));
    const bawah = Math.max(Number(y), Number(y) + Number(height));
    return (
      <text
        x={Number(x) + Number(width) / 2}
        y={arah === "atas" ? atas - 4 : bawah + 13}
        textAnchor="middle"
        fontSize={12}
        fill={WARNA.tinta2}
      >
        {n}
      </text>
    );
  };
}

const angka1 = (v: number) => v.toLocaleString("id-ID", { maximumFractionDigits: 1 });
const persen = (v: number) => `${v > 0 ? "+" : ""}${v.toLocaleString("id-ID", { maximumFractionDigits: 1 })}%`;

/**
 * Grafik 6: atas = perubahan harga rata-rata per kg vs titik berdata pertama di rentang
 * (`ubahRataRata`, pita abu = ±5%); garis B oranye putus-putus = tebakan model (`ubahPrediksi`),
 * hanya kalau dicentang (mati saat dibuka; centang tidak tampil kalau belum ada tebakan);
 * ramalan 7 hari (`deretRamalan`, oranye putus-putus di area berlatar "ramalan") menyambung dari
 * titik terakhir garis A, juga di balik centang yang sama; sumbu x diperpanjang 7 hari;
 * bawah = jumlah toko yang naik (merah, ke atas) dan turun (biru, ke bawah).
 * Kedua grafik berbagi sumbu x dan tooltip (`syncId`).
 */
export default function GrafikLonjakan({
  titik,
  ubah,
  prediksi,
  ramalan,
  satuan,
}: {
  titik: Titik[];
  /** Sejajar dengan `titik`. */
  ubah: (number | null)[];
  /** Sejajar dengan `titik`; null = titik tanpa tebakan model. */
  prediksi: (number | null)[];
  /** Titik ramalan sesudah titik terakhir (kosong = tidak ditampilkan: basi, bukan harian, dll.). */
  ramalan: TitikRamalan[];
  satuan: Satuan;
}) {
  const [tampilPrediksi, setTampilPrediksi] = useState(false);
  const adaRamalan = ramalan.length > 0;
  const adaPrediksi = prediksi.some((v) => v !== null) || adaRamalan;
  const garisB = adaPrediksi && tampilPrediksi;
  const garisR = adaRamalan && tampilPrediksi;
  const akurasiR = rentangAkurasi(ramalan);
  const dataLama = titik.map((t, i) => {
    return {
      tanggal: t.tanggal,
      ubah: ubah[i] ?? null,
      prediksi: prediksi[i] ?? null,
      naik: t.naik,
      turun: t.turun === null ? null : -t.turun,
    };
  });
  const data = gabungRamalan(dataLama, garisR ? ramalan : [], ubah[ubah.length - 1] ?? null, {
    ubah: null,
    prediksi: null,
    naik: null,
    turun: null,
  });
  const depan = data.filter((d) => d.masaDepan);
  type Baris = (typeof data)[number];

  const ambang = AMBANG_PASAR * 100;
  // Kelipatan 10 supaya garis bantu rapi: ±10/±5, ±20/±10, ±30/±15, ...
  const terbesar = (d: Baris) =>
    Math.max(Math.abs(d.ubah ?? 0), garisB ? Math.abs(d.prediksi ?? 0) : 0, Math.abs(d.ramalan ?? 0));
  const batasAtas = Math.ceil(Math.max(ambang * 2, ...data.map((d) => terbesar(d) * 1.3)) / 10) * 10;
  const garisBantu = [-batasAtas, -batasAtas / 2, 0, batasAtas / 2, batasAtas];
  const batasBawah = Math.ceil(Math.max(2, ...data.map((d) => Math.max(d.naik ?? 0, -(d.turun ?? 0)) * 1.4)));
  const sedikit = data.length <= 31;
  const judulTooltip = (t: string) => (satuan === "hari" ? tanggalPanjang(t) : `${satuan} ${labelSumbu(t, satuan)}`);
  // Kedua grafik memakai skala "band" (titik di tengah slot, seperti batang), supaya tanggal
  // garis atas tepat di atas batangnya di grafik bawah.
  const xAxis = (tampil: boolean) => (
    <XAxis
      {...SUMBU}
      dataKey="tanggal"
      scale="band"
      tickFormatter={(t: string) => labelSumbu(t, satuan)}
      minTickGap={24}
      hide={!tampil}
    />
  );

  return (
    <>
      {adaPrediksi && (
        <div className="mb-2 flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
          <label className="flex min-h-11 items-center gap-3">
            <input
              type="checkbox"
              checked={tampilPrediksi}
              onChange={(e) => setTampilPrediksi(e.target.checked)}
              className="size-6"
            />
            <span>Tampilkan prediksi model</span>
          </label>
          {garisB && (
            <span className="flex items-center gap-4 text-daun">
              <span className="flex items-center gap-1.5">
                <svg width="20" height="4" aria-hidden="true">
                  <line x1="0" y1="2" x2="20" y2="2" stroke={WARNA.biru} strokeWidth="2" />
                </svg>
                harga rata-rata
              </span>
              <span className="flex items-center gap-1.5">
                <svg width="20" height="4" aria-hidden="true">
                  <line x1="0" y1="2" x2="20" y2="2" stroke={WARNA.oranye} strokeWidth="2" strokeDasharray="6 4" />
                </svg>
                prediksi model (belum diuji)
              </span>
              {garisR && (
                <span className="flex items-center gap-1.5">
                  <svg width="20" height="10" aria-hidden="true">
                    <rect x="0" y="0" width="20" height="10" fill={WARNA.oranye} fillOpacity={0.12} />
                    <line x1="0" y1="5" x2="20" y2="5" stroke={WARNA.oranye} strokeWidth="2" strokeDasharray="6 4" />
                  </svg>
                  ramalan 7 hari (
                  {akurasiR
                    ? `akurasi uji ${angka1(akurasiR[0])}–${angka1(akurasiR[1])}%`
                    : "belum diuji"}
                  )
                </span>
              )}
            </span>
          )}
        </div>
      )}
      <LineChart
        responsive
        syncId="lonjakan"
        data={data}
        style={{ width: "100%", height: 220 }}
        margin={{ top: 24, right: 12, left: 0, bottom: 0 }}
      >
        <CartesianGrid vertical={false} stroke={WARNA.grid} />
        {xAxis(false)}
        <YAxis
          {...SUMBU}
          axisLine={false}
          domain={[-batasAtas, batasAtas]}
          ticks={garisBantu}
          tickFormatter={(v: number) => (v ? persen(v) : "0%")}
          width={48}
        />
        <ReferenceArea y1={-ambang} y2={ambang} fill={WARNA.grid} fillOpacity={0.6} stroke="none" />
        <ReferenceLine y={0} stroke={WARNA.sumbu} />
        {depan.length > 0 && (
          <ReferenceArea
            x1={depan[0].tanggal}
            x2={depan[depan.length - 1].tanggal}
            fill={WARNA.oranye}
            fillOpacity={0.08}
            stroke="none"
            label={{ value: "ramalan", position: "insideTop", fill: WARNA.tinta2, fontSize: 12 }}
          />
        )}
        <Tooltip
          cursor={{ stroke: WARNA.sumbu, strokeWidth: 1 }}
          content={({ active, payload, label }) => {
            if (!active || !payload?.length) return null;
            const d = payload[0].payload as Baris;
            if (d.masaDepan) {
              const akurasi = d.akurasi === null ? "belum diuji" : `akurasi uji ${angka1(d.akurasi)}%`;
              return (
                <KotakTooltip
                  judul={`${judulTooltip(String(label))} · ramalan`}
                  baris={[
                    {
                      warna: WARNA.oranye,
                      nama: `ramalan (${akurasi})`,
                      nilai: d.ramalan === null ? "–" : persen(d.ramalan),
                    },
                  ]}
                />
              );
            }
            return (
              <KotakTooltip
                judul={judulTooltip(String(label))}
                baris={[
                  { warna: WARNA.biru, nama: "harga rata-rata", nilai: d.ubah === null ? "–" : persen(d.ubah) },
                  ...(garisB
                    ? [
                        {
                          warna: WARNA.oranye,
                          nama: "prediksi model (belum diuji)",
                          nilai: d.prediksi === null ? "–" : persen(d.prediksi),
                        },
                      ]
                    : []),
                  { warna: WARNA.merah, nama: "toko naik", nilai: d.naik === null ? "–" : String(d.naik), garis: false },
                  { warna: WARNA.biru, nama: "toko turun", nilai: d.turun === null ? "–" : String(-d.turun), garis: false },
                ]}
              />
            );
          }}
        />
        <Line
          dataKey="ubah"
          stroke={WARNA.biru}
          strokeWidth={2}
          dot={titikGaris(WARNA.biru, data.length)}
          connectNulls={false}
          isAnimationActive={false}
        />
        {garisB && (
          <Line
            dataKey="prediksi"
            stroke={WARNA.oranye}
            strokeWidth={2}
            strokeDasharray="6 4"
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
        )}
        {garisR && (
          <Line
            dataKey="ramalan"
            stroke={WARNA.oranye}
            strokeWidth={2}
            strokeDasharray="6 4"
            dot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
        )}
      </LineChart>

      <p className="mt-4 mb-1 text-sm text-daun">
        Toko yang berubah ≥{Math.round(AMBANG_TOKO * 100)}% dari harganya sendiri:{" "}
        <span className="inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ background: WARNA.merah }} /> naik,{" "}
        <span className="inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ background: WARNA.biru }} /> turun
      </p>
      <BarChart
        responsive
        syncId="lonjakan"
        data={data}
        stackOffset="sign"
        style={{ width: "100%", height: 160 }}
        margin={{ top: 12, right: 12, left: 0, bottom: 0 }}
      >
        <CartesianGrid vertical={false} stroke={WARNA.grid} />
        {xAxis(true)}
        <YAxis
          {...SUMBU}
          axisLine={false}
          allowDecimals={false}
          domain={[-batasBawah, batasBawah]}
          tickFormatter={(v: number) => String(Math.abs(v))}
          width={48}
        />
        <ReferenceLine y={0} stroke={WARNA.sumbu} />
        <Tooltip cursor={{ fill: WARNA.grid, opacity: 0.5 }} content={() => null} />
        <Bar dataKey="naik" stackId="toko" fill={WARNA.merah} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false}>
          {sedikit && <LabelList dataKey="naik" content={labelUjung("atas")} />}
        </Bar>
        <Bar dataKey="turun" stackId="toko" fill={WARNA.biru} maxBarSize={24} radius={[4, 4, 0, 0]} isAnimationActive={false}>
          {sedikit && <LabelList dataKey="turun" content={labelUjung("bawah")} />}
        </Bar>
      </BarChart>
    </>
  );
}
