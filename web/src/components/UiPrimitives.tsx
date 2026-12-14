"use client";

import React from "react";
import { CATEGORY_COLORS } from "./Charts";

export function RiskBadge({ category }: { category: string }) {
  const cat = category.toUpperCase();
  const styles: Record<string, string> = {
    LOW: "bg-emerald-500/15 text-emerald-300 border-emerald-500/70",
    MEDIUM: "bg-amber-500/15 text-amber-300 border-amber-500/70",
    HIGH: "bg-orange-500/20 text-orange-300 border-orange-500/80",
    CRITICAL: "bg-red-500/20 text-red-300 border-red-500",
  };
  return (
    <span
      className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-bold tracking-wide ${
        styles[cat] ?? "bg-slate-700/40 text-slate-200 border-slate-600"
      }`}
    >
      {cat}
    </span>
  );
}

export function KpiCard({
  label,
  value,
  subtext,
  accent,
}: {
  label: string;
  value: string;
  subtext?: string;
  accent?: string;
}) {
  return (
    <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
      <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
        {label}
      </div>
      <div
        className="mt-1.5 text-2xl font-bold leading-tight text-slate-50"
        style={accent ? { color: accent } : undefined}
      >
        {value}
      </div>
      {subtext && <div className="mt-1 text-xs text-slate-500">{subtext}</div>}
    </div>
  );
}

export function fmtVal(val: unknown, suffix = "", decimals = 1): string {
  if (val === null || val === undefined || val === "") return "N/A";
  const num = Number(val);
  if (Number.isNaN(num)) return String(val);
  if (decimals === 0) return `${Math.round(num).toLocaleString()}${suffix}`;
  return `${num.toFixed(decimals)}${suffix}`;
}

export function categoryColor(cat: string): string {
  return CATEGORY_COLORS[cat.toUpperCase()] ?? "#22D3EE";
}
