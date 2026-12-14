"use client";

import React, { useState } from "react";

export const CATEGORY_COLORS: Record<string, string> = {
  LOW: "#10B981",
  MEDIUM: "#F59E0B",
  HIGH: "#F97316",
  CRITICAL: "#EF4444",
};

export const LINE_PALETTE = [
  "#22D3EE",
  "#F43F5E",
  "#F59E0B",
  "#10B981",
  "#818CF8",
  "#A855F7",
];

interface GroupedBarDatum {
  label: string;
  a: number | null;
  b: number | null;
}

export function GroupedBarChart({
  title,
  data,
  seriesAName,
  seriesBName,
  colorA = "#22D3EE",
  colorB = "#475569",
  unit = "",
}: {
  title: string;
  data: GroupedBarDatum[];
  seriesAName: string;
  seriesBName: string;
  colorA?: string;
  colorB?: string;
  unit?: string;
}) {
  const maxVal = Math.max(
    1,
    ...data.flatMap((d) => [d.a ?? 0, d.b ?? 0])
  );
  const w = 520;
  const h = 230;
  const padL = 46;
  const padR = 16;
  const padT = 20;
  const padB = 34;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const groupW = plotW / Math.max(1, data.length);

  return (
    <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        <div className="flex items-center gap-3 text-xs text-slate-400">
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: colorA }} />
            {seriesAName}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="inline-block h-2.5 w-2.5 rounded-sm" style={{ backgroundColor: colorB }} />
            {seriesBName}
          </span>
        </div>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full overflow-visible">
        {[0, 0.25, 0.5, 0.75, 1].map((frac) => {
          const y = padT + plotH * (1 - frac);
          return (
            <g key={frac}>
              <line x1={padL} x2={w - padR} y1={y} y2={y} stroke="#1E293B" strokeWidth={1} />
              <text x={padL - 6} y={y + 3} textAnchor="end" fill="#64748B" fontSize={10}>
                {Math.round(maxVal * frac).toLocaleString()}
              </text>
            </g>
          );
        })}
        {data.map((d, i) => {
          const cx = padL + groupW * i + groupW / 2;
          const barW = Math.min(28, groupW * 0.3);
          const ha = ((d.a ?? 0) / maxVal) * plotH;
          const hb = ((d.b ?? 0) / maxVal) * plotH;
          return (
            <g key={d.label}>
              <rect
                x={cx - barW - 2}
                y={padT + plotH - ha}
                width={barW}
                height={Math.max(0, ha)}
                rx={3}
                fill={colorA}
              >
                <title>{`${d.label} ${seriesAName}: ${d.a ?? "N/A"}${unit}`}</title>
              </rect>
              <rect
                x={cx + 2}
                y={padT + plotH - hb}
                width={barW}
                height={Math.max(0, hb)}
                rx={3}
                fill={colorB}
              >
                <title>{`${d.label} ${seriesBName}: ${d.b ?? "N/A"}${unit}`}</title>
              </rect>
              <text x={cx} y={padT + plotH - ha - 4} textAnchor="middle" fill="#CBD5E1" fontSize={9}>
                {d.a != null ? Math.round(d.a).toLocaleString() : "N/A"}
              </text>
              <text x={cx} y={h - 10} textAnchor="middle" fill="#94A3B8" fontSize={10}>
                {d.label.length > 16 ? d.label.slice(0, 15) + "…" : d.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

interface HorizontalBarDatum {
  label: string;
  value: number;
  maxValue?: number;
  color: string;
  valueLabel: string;
}

export function HorizontalBarChart({
  title,
  data,
  domainMax = 100,
  thresholds = [],
}: {
  title: string;
  data: HorizontalBarDatum[];
  domainMax?: number;
  thresholds?: Array<{ value: number; color: string; label: string }>;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        {thresholds.length > 0 && (
          <div className="flex flex-wrap gap-2 text-[11px] text-slate-400">
            {thresholds.map((t) => (
              <span key={t.label} className="flex items-center gap-1">
                <span className="inline-block h-2 w-2 rounded-full" style={{ backgroundColor: t.color }} />
                {t.label}
              </span>
            ))}
          </div>
        )}
      </div>
      <div className="space-y-3">
        {data.map((row) => {
          const pct = Math.min(100, Math.max(0, (row.value / domainMax) * 100));
          return (
            <div key={row.label}>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="font-medium text-slate-200">{row.label}</span>
                <span className="font-semibold" style={{ color: row.color }}>
                  {row.valueLabel}
                </span>
              </div>
              <div className="relative h-3 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full rounded-full transition-all duration-300"
                  style={{ width: `${pct}%`, backgroundColor: row.color }}
                />
                {thresholds.map((t) => (
                  <div
                    key={t.label}
                    className="absolute top-0 bottom-0 w-px opacity-70"
                    style={{ left: `${Math.min(100, (t.value / domainMax) * 100)}%`, backgroundColor: t.color }}
                    title={t.label}
                  />
                ))}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

interface SeriesPoint {
  xLabel: string;
  y: number;
}

export function MultiLineChart({
  title,
  series,
  yUnit = "",
  threshold,
  yMin,
  yMax,
}: {
  title: string;
  series: Array<{ name: string; color: string; points: SeriesPoint[] }>;
  yUnit?: string;
  threshold?: { value: number; label: string; color: string };
  yMin?: number;
  yMax?: number;
}) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);
  const allVals = series.flatMap((s) => s.points.map((p) => p.y));
  if (threshold) allVals.push(threshold.value);
  const minVal = yMin ?? Math.min(0, ...(allVals.length ? allVals : [0]));
  const maxVal = yMax ?? Math.max(10, ...(allVals.length ? allVals : [100]));
  const span = Math.max(1e-3, maxVal - minVal);

  const w = 520;
  const h = 230;
  const padL = 44;
  const padR = 16;
  const padT = 18;
  const padB = 34;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const maxPts = Math.max(1, ...series.map((s) => s.points.length));

  const xFor = (idx: number, count: number) =>
    count <= 1 ? padL + plotW / 2 : padL + (idx / (count - 1)) * plotW;
  const yFor = (val: number) => padT + (1 - (val - minVal) / span) * plotH;

  const refLabels = series[0]?.points.map((p) => p.xLabel) ?? [];

  return (
    <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
        <div className="flex flex-wrap items-center gap-3 text-[11px] text-slate-400">
          {series.map((s) => (
            <span key={s.name} className="flex items-center gap-1">
              <span className="inline-block h-2 w-3 rounded-sm" style={{ backgroundColor: s.color }} />
              {s.name}
            </span>
          ))}
        </div>
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="w-full overflow-visible">
        {[0, 0.25, 0.5, 0.75, 1].map((f) => {
          const val = minVal + span * f;
          const y = yFor(val);
          return (
            <g key={f}>
              <line x1={padL} x2={w - padR} y1={y} y2={y} stroke="#1E293B" strokeWidth={1} />
              <text x={padL - 6} y={y + 3} textAnchor="end" fill="#64748B" fontSize={10}>
                {val.toFixed(val < 10 && val > 0 ? 1 : 0)}
              </text>
            </g>
          );
        })}

        {threshold && (
          <g>
            <line
              x1={padL}
              x2={w - padR}
              y1={yFor(threshold.value)}
              y2={yFor(threshold.value)}
              stroke={threshold.color}
              strokeDasharray="4 4"
              strokeWidth={1.5}
            />
            <text
              x={w - padR}
              y={yFor(threshold.value) - 4}
              textAnchor="end"
              fill={threshold.color}
              fontSize={10}
            >
              {threshold.label}
            </text>
          </g>
        )}

        {series.map((s) => {
          const pathD = s.points
            .map((p, i) => `${i === 0 ? "M" : "L"} ${xFor(i, s.points.length).toFixed(1)} ${yFor(p.y).toFixed(1)}`)
            .join(" ");
          return (
            <g key={s.name}>
              <path d={pathD} fill="none" stroke={s.color} strokeWidth={2.2} />
              {s.points.map((p, i) => (
                <circle
                  key={`${s.name}-${i}`}
                  cx={xFor(i, s.points.length)}
                  cy={yFor(p.y)}
                  r={hoverIdx === i ? 4.5 : 2.6}
                  fill={s.color}
                  onMouseEnter={() => setHoverIdx(i)}
                  onMouseLeave={() => setHoverIdx(null)}
                >
                  <title>{`${s.name} @ ${p.xLabel}: ${p.y}${yUnit}`}</title>
                </circle>
              ))}
            </g>
          );
        })}

        {refLabels.length > 0 &&
          [0, Math.floor((refLabels.length - 1) / 2), refLabels.length - 1]
            .filter((v, idx, arr) => arr.indexOf(v) === idx)
            .map((idx) => (
              <text
                key={idx}
                x={xFor(idx, maxPts)}
                y={h - 10}
                textAnchor="middle"
                fill="#64748B"
                fontSize={10}
              >
                {refLabels[idx]?.slice(5, 16) || refLabels[idx]}
              </text>
            ))}
      </svg>

      {hoverIdx !== null && (
        <div className="mt-1 flex flex-wrap gap-3 text-[11px] text-slate-300">
          <span className="text-slate-400">{refLabels[hoverIdx]}:</span>
          {series.map((s) => {
            const pt = s.points[hoverIdx];
            return pt ? (
              <span key={s.name} style={{ color: s.color }}>
                {s.name}: <strong>{pt.y}{yUnit}</strong>
              </span>
            ) : null;
          })}
        </div>
      )}
    </div>
  );
}
