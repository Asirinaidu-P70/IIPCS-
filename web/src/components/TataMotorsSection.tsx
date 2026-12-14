"use client";

import React, { useMemo, useState } from "react";
import { TataMotorsResponse } from "@/lib/types";
import { GroupedBarChart, HorizontalBarChart, MultiLineChart } from "./Charts";
import { KpiCard } from "./UiPrimitives";

export function TataMotorsSection({
  tmData,
  onDatasetChanged,
}: {
  tmData: TataMotorsResponse | null;
  onDatasetChanged: () => Promise<void>;
}) {
  const [activeTab, setActiveTab] = useState<
    "overview" | "footprint" | "registry" | "mapper"
  >("overview");
  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);

  // Authorized Machine Log Mapper state
  const [authFile, setAuthFile] = useState<File | null>(null);
  const [previewInfo, setPreviewInfo] = useState<{
    filename: string;
    row_count: number;
    columns: string[];
    required_columns: string[];
    suggested_mapping: Record<string, string | null>;
  } | null>(null);
  const [colMapping, setColMapping] = useState<Record<string, string | null>>({});
  const [mapperStatus, setMapperStatus] = useState<string | null>(null);
  const [mapperError, setMapperError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const allCategories = useMemo(() => {
    if (!tmData) return [];
    return Array.from(new Set(tmData.metrics.map((m) => m.category))).sort();
  }, [tmData]);

  const activeCategories =
    selectedCategories.length > 0 ? selectedCategories : allCategories;

  if (!tmData) {
    return (
      <div className="rounded-xl border border-slate-800 bg-[#111827] p-6 text-slate-300">
        Loading verified Tata Motors Commercial Vehicles disclosures from Neon PostgreSQL...
      </div>
    );
  }

  const filteredMetrics = tmData.metrics.filter((m) =>
    activeCategories.includes(m.category)
  );
  const brsrMetrics = tmData.metrics.filter((m) =>
    ["Sustainability & BRSR", "Workforce & Safety", "Supply Chain & Sourcing"].includes(
      m.category
    )
  );

  const finSeries =
    tmData.sources.historical_series?.standalone_jo_financials_fy23_fy26?.rows ?? [];
  const segVolumes =
    tmData.sources.historical_series?.cv_segment_volumes_fy25_fy26?.rows ?? [];
  const qWholesales =
    tmData.sources.historical_series?.quarterly_wholesales_q2_fy27?.rows ?? [];

  const solarPlants = tmData.plants
    .filter((p) => p.rooftop_solar_mwp !== null && p.rooftop_solar_mwp !== undefined)
    .sort((a, b) => (b.rooftop_solar_mwp ?? 0) - (a.rooftop_solar_mwp ?? 0));

  async function handlePreviewAuthCsv(file: File) {
    setBusy(true);
    setMapperError(null);
    setMapperStatus(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/datasets/authorized-preview", {
        method: "POST",
        body: fd,
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Preview failed");
      setAuthFile(file);
      setPreviewInfo(json);
      setColMapping(json.suggested_mapping || {});
    } catch (e) {
      setMapperError(e instanceof Error ? e.message : "Failed to parse CSV");
    } finally {
      setBusy(false);
    }
  }

  async function handleApplyAuthLog() {
    if (!authFile) return;
    setBusy(true);
    setMapperError(null);
    setMapperStatus(null);
    try {
      const fd = new FormData();
      fd.append("file", authFile);
      fd.append("mapping_json", JSON.stringify(colMapping));
      const res = await fetch("/api/datasets/authorized-apply", {
        method: "POST",
        body: fd,
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Mapping failed");
      setMapperStatus(
        `Persisted ${json.row_count} rows across ${json.line_count} asset(s) to Neon PostgreSQL (Dataset ${json.dataset_id}).`
      );
      await onDatasetChanged();
    } catch (e) {
      setMapperError(e instanceof Error ? e.message : "Failed to apply log");
    } finally {
      setBusy(false);
    }
  }

  async function handleRestoreDemo() {
    setBusy(true);
    setMapperError(null);
    setMapperStatus(null);
    try {
      const res = await fetch("/api/datasets/demo", { method: "POST" });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Failed to restore demo dataset");
      setMapperStatus(
        `Restored 4-line demonstration dataset (${json.row_count} rows) in Neon PostgreSQL.`
      );
      await onDatasetChanged();
    } catch (e) {
      setMapperError(e instanceof Error ? e.message : "Restore failed");
    } finally {
      setBusy(false);
    }
  }

  function downloadCsv(filename: string, rows: Record<string, unknown>[]) {
    if (!rows.length) return;
    const cols = Object.keys(rows[0]);
    const esc = (v: unknown) => {
      const s = v === null || v === undefined ? "" : String(v);
      return s.includes(",") || s.includes('"') || s.includes("\n")
        ? `"${s.replace(/"/g, '""')}"`
        : s;
    };
    const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-xl font-bold text-slate-50">
          Tata Motors Industry Intelligence (Commercial Vehicles)
        </h2>
        <div className="mt-2 rounded-lg border border-cyan-500/40 bg-cyan-950/25 p-3.5 text-xs leading-relaxed text-cyan-100">
          <strong>Verified Public Data vs. Machine Telemetry Separation:</strong> All metrics in this module are loaded from Neon PostgreSQL tables seeded strictly from official Tata Motors Limited (Commercial Vehicles) filings — the 2nd Integrated Annual Report FY2025-26, KPMG BRSR Core Reasonable Assurance Report, Corporate Presentation 2026, and Q2 FY27 Investor Presentation. These company- and plant-level disclosures are never mixed with synthetic machine-level sensor telemetry.
        </div>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
        {[
          { id: "overview", label: "Company & Operational Overview" },
          { id: "footprint", label: "Manufacturing Footprint & BRSR" },
          { id: "registry", label: "Verified Metrics & Source Citations" },
          { id: "mapper", label: "Authorized Machine Log Mapper" },
        ].map((t) => (
          <button
            key={t.id}
            onClick={() => setActiveTab(t.id as typeof activeTab)}
            className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
              activeTab === t.id
                ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/60"
                : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200"
            }`}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === "overview" && (
        <div className="space-y-5">
          {tmData.sources.metadata?.corporate_context && (
            <p className="text-xs text-slate-400">
              <strong>Corporate Entity Context:</strong> {tmData.sources.metadata.corporate_context}
            </p>
          )}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <KpiCard label="FY26 Consolidated Revenue" value="₹83,855 Cr" subtext="+9.8% vs FY25 (₹76,359 Cr) | IAR p.8" accent="#22D3EE" />
            <KpiCard label="FY26 CV Sales Volume" value="435,227 units" subtext="+13.1% vs FY25 (384,704) | IAR p.213" accent="#10B981" />
            <KpiCard label="FY26 EBITDA Margin" value="12.3%" subtext="Auto ROCE: 72.3% | IAR p.8-9" />
            <KpiCard label="H1 FY27 VAHAN Share" value="36.2%" subtext="Up +110 bps vs FY26 (35.1%) | Q2 FY27 Slide 14" accent="#22D3EE" />
            <KpiCard label="Renewable Electricity" value="51.0%" subtext="181 Mn kWh in CV ops (RE100 2030) | IAR p.59" accent="#10B981" />
            <KpiCard label="Safety LTIFR (FY26)" value="0.13 / 0.14" subtext="Employees 0.13 | Workers 0.14 (BRSR P3 E11)" accent="#10B981" />
            <KpiCard label="Workplace Fatalities" value="0 (Zero)" subtext="FY26 Employees & Workers (vs 1 in FY25 Q2-Q4)" accent="#10B981" />
            <KpiCard label="India Manufacturing Sites" value="11 Sites" subtext="3 R&D sites | 59.9 MWp Rooftop Solar | IAR p.7,192" />
          </div>

          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <MultiLineChart
              title="Standalone + Tata Cummins Revenue (₹K Cr) & EBITDA % (FY23–FY26)"
              series={[
                {
                  name: "Revenue (₹K Cr)",
                  color: "#22D3EE",
                  points: finSeries.map((r) => ({ xLabel: r.period, y: r.revenue_inr_cr / 1000 })),
                },
                {
                  name: "EBITDA Margin (%)",
                  color: "#10B981",
                  points: finSeries.map((r) => ({ xLabel: r.period, y: r.ebitda_margin_pct })),
                },
              ]}
            />
            <GroupedBarChart
              title="CV Wholesale Volume by Segment (FY25 vs FY26)"
              seriesAName="FY26"
              seriesBName="FY25"
              data={segVolumes.map((r) => ({
                label: r.segment_category.replace("Commercial Vehicles", "CV"),
                a: r.fy26_units,
                b: r.fy25_units,
              }))}
              unit=" units"
            />
          </div>

          <MultiLineChart
            title="Recent Quarterly CV Wholesales Trajectory (Q2 FY26 – Q2 FY27)"
            series={[
              {
                name: "Total Wholesales",
                color: "#22D3EE",
                points: qWholesales.map((q) => ({ xLabel: q.period, y: q.total_wholesales })),
              },
              {
                name: "SCV & Pickups",
                color: "#10B981",
                points: qWholesales.map((q) => ({ xLabel: q.period, y: q.scv_pu })),
              },
              {
                name: "HCV",
                color: "#F59E0B",
                points: qWholesales.map((q) => ({ xLabel: q.period, y: q.hcv })),
              },
              {
                name: "International Business",
                color: "#818CF8",
                points: qWholesales.map((q) => ({ xLabel: q.period, y: q.international_business })),
              },
            ]}
            yUnit=" units"
          />
        </div>
      )}

      {activeTab === "footprint" && (
        <div className="space-y-5">
          <div>
            <h3 className="text-base font-semibold text-slate-100">
              Verified India Commercial Vehicles Manufacturing Sites (FY26)
            </h3>
            <p className="mt-1 text-xs text-slate-400">
              Only publicly disclosed site-level attributes are populated. Unreported plant metrics remain blank / &quot;Not Disclosed&quot; and are never extrapolated.
            </p>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                <tr>
                  <th className="p-3">Site Name</th>
                  <th className="p-3">Location</th>
                  <th className="p-3">Entity</th>
                  <th className="p-3">Solar (MWp)</th>
                  <th className="p-3">Water Positive</th>
                  <th className="p-3">Zero Waste</th>
                  <th className="p-3">Water Stress</th>
                  <th className="p-3">Disclosed Initiative</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 text-slate-300">
                {tmData.plants.map((p) => (
                  <tr key={p.site_name} className="hover:bg-slate-900/40">
                    <td className="p-3 font-semibold text-slate-100">{p.site_name}</td>
                    <td className="p-3">{p.location}</td>
                    <td className="p-3">{p.entity}</td>
                    <td className="p-3">{p.rooftop_solar_mwp != null ? `${p.rooftop_solar_mwp}` : "—"}</td>
                    <td className="p-3">{p.cii_water_positive}</td>
                    <td className="p-3">{p.cii_zero_waste_to_landfill}</td>
                    <td className="p-3">{p.water_stress_status}</td>
                    <td className="p-3 max-w-sm text-slate-400">{p.notable_disclosed_initiative}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <HorizontalBarChart
            title="Disclosed On-Site Rooftop Solar PV Capacity (FY26, Total 59.9 MWp)"
            domainMax={22}
            data={solarPlants.map((p) => ({
              label: p.site_name,
              value: p.rooftop_solar_mwp ?? 0,
              color: "#10B981",
              valueLabel: `${p.rooftop_solar_mwp} MWp`,
            }))}
          />

          <div className="rounded-lg border border-amber-500/40 bg-amber-950/20 p-3 text-xs text-amber-200">
            <strong>Reporting Period Caveat (IAR p.190–194):</strong> BRSR FY26 covers a full 12-month period (April 2025 – March 2026), whereas FY25 BRSR comparative disclosures cover 9 months (July 2024 – March 2025) due to the Company&apos;s incorporation timeline. Intensity metrics per vehicle are directly comparable YoY.
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                <tr>
                  <th className="p-3">Indicator</th>
                  <th className="p-3">Reporting Period</th>
                  <th className="p-3">Value</th>
                  <th className="p-3">Prior Period</th>
                  <th className="p-3">Prior Value</th>
                  <th className="p-3">Assurance</th>
                  <th className="p-3">Citation</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 text-slate-300">
                {brsrMetrics.map((m) => (
                  <tr key={m.metric_id} className="hover:bg-slate-900/40">
                    <td className="p-3 font-medium text-slate-100">{m.indicator_name}</td>
                    <td className="p-3">{m.reporting_period}</td>
                    <td className="p-3 font-semibold text-cyan-300">
                      {m.value.toLocaleString()} {m.unit}
                    </td>
                    <td className="p-3">{m.prior_period || "—"}</td>
                    <td className="p-3">{m.prior_value != null ? m.prior_value.toLocaleString() : "—"}</td>
                    <td className="p-3">{m.assurance_status}</td>
                    <td className="p-3">{m.report_page}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {activeTab === "registry" && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              {allCategories.map((cat) => {
                const active = selectedCategories.includes(cat);
                return (
                  <button
                    key={cat}
                    onClick={() =>
                      setSelectedCategories((prev) =>
                        prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat]
                      )
                    }
                    className={`rounded-full px-3 py-1 text-xs border transition ${
                      active
                        ? "border-cyan-400 bg-cyan-500/20 text-cyan-200"
                        : "border-slate-700 bg-slate-900 text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {cat}
                  </button>
                );
              })}
              {selectedCategories.length > 0 && (
                <button
                  onClick={() => setSelectedCategories([])}
                  className="rounded-full border border-slate-700 px-3 py-1 text-xs text-slate-300 hover:bg-slate-800"
                >
                  Clear Filter
                </button>
              )}
            </div>
            <button
              onClick={() => downloadCsv("tata_motors_cv_metrics.csv", tmData.metrics as unknown as Record<string, unknown>[])}
              className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-3 py-1.5 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25"
            >
              Export Metrics CSV
            </button>
          </div>

          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                <tr>
                  <th className="p-3">ID</th>
                  <th className="p-3">Category</th>
                  <th className="p-3">Indicator</th>
                  <th className="p-3">Segment</th>
                  <th className="p-3">Period</th>
                  <th className="p-3">Value</th>
                  <th className="p-3">Prior</th>
                  <th className="p-3">Report Page</th>
                  <th className="p-3">Source</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80 text-slate-300">
                {filteredMetrics.map((m) => (
                  <tr key={m.metric_id} className="hover:bg-slate-900/40">
                    <td className="p-3 font-mono text-[11px] text-slate-400">{m.metric_id}</td>
                    <td className="p-3">{m.category}</td>
                    <td className="p-3 font-medium text-slate-100">{m.indicator_name}</td>
                    <td className="p-3">{m.business_segment}</td>
                    <td className="p-3">{m.reporting_period}</td>
                    <td className="p-3 font-semibold text-cyan-300">
                      {m.value.toLocaleString()} {m.unit}
                    </td>
                    <td className="p-3">
                      {m.prior_value != null ? `${m.prior_value.toLocaleString()} (${m.prior_period})` : "—"}
                    </td>
                    <td className="p-3">{m.report_page}</td>
                    <td className="p-3">
                      <a
                        href={m.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-cyan-400 underline hover:text-cyan-300"
                      >
                        Official PDF
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <h4 className="mb-2 text-sm font-semibold text-slate-100">Official Source Documents</h4>
            <ul className="space-y-1.5 text-xs text-slate-300">
              {(tmData.sources.official_sources ?? []).map((s) => (
                <li key={s.source_id}>
                  <strong>{s.title}</strong> ({s.period_covered}) — <em>{s.key_pages}</em> —{" "}
                  <a href={s.url} target="_blank" rel="noreferrer" className="text-cyan-400 underline">
                    Official PDF
                  </a>
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}

      {activeTab === "mapper" && (
        <div className="space-y-4">
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4 text-xs text-slate-300">
            Public annual reports disclose corporate and plant totals rather than live PLC/SCADA sensor feeds. Upload authorized plant machine logs here to map columns into the IIPCS Neon PostgreSQL risk engine <strong>without manufacturing missing readings</strong>.
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <a
              href="/api/datasets/authorized-template"
              download="authorized_plant_log_template.csv"
              className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
            >
              Download Blank Authorized Log Template (CSV)
            </a>
            <button
              onClick={handleRestoreDemo}
              disabled={busy}
              className="rounded-lg border border-cyan-500/60 bg-cyan-500/15 px-3.5 py-2 text-xs font-semibold text-cyan-200 hover:bg-cyan-500/25 disabled:opacity-50"
            >
              Restore 4-Line Synthetic Demo Dataset
            </button>
          </div>

          <div className="rounded-xl border border-slate-800 bg-[#111827] p-4">
            <label className="block text-xs font-semibold text-slate-200">
              Upload Authorized Plant Machine Log CSV
            </label>
            <input
              type="file"
              accept=".csv"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) handlePreviewAuthCsv(file);
              }}
              className="mt-2 block w-full text-xs text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500/20 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-cyan-200"
            />

            {previewInfo && (
              <div className="mt-4 space-y-3">
                <div className="text-xs text-emerald-300">
                  Detected {previewInfo.row_count} row(s) across {previewInfo.columns.length} columns in{" "}
                  <strong>{previewInfo.filename}</strong>.
                </div>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                  {previewInfo.required_columns.map((targetCol) => (
                    <div key={targetCol} className="text-xs">
                      <label className="mb-1 block font-mono text-slate-400">
                        Target: {targetCol}
                      </label>
                      <select
                        value={colMapping[targetCol] ?? ""}
                        onChange={(e) =>
                          setColMapping((prev) => ({
                            ...prev,
                            [targetCol]: e.target.value || null,
                          }))
                        }
                        className="w-full rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1.5 text-xs text-slate-100"
                      >
                        <option value="">&lt;Not Mapped (Keep Missing / NaN)&gt;</option>
                        {previewInfo.columns.map((c) => (
                          <option key={c} value={c}>
                            {c}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>

                <button
                  onClick={handleApplyAuthLog}
                  disabled={busy}
                  className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                >
                  {busy ? "Persisting to Neon..." : "Apply Mapped Log to IIPCS Risk Engine (Neon DB)"}
                </button>
              </div>
            )}

            {mapperStatus && (
              <div className="mt-3 rounded-lg border border-emerald-500/50 bg-emerald-950/30 p-3 text-xs text-emerald-200">
                {mapperStatus}
              </div>
            )}
            {mapperError && (
              <div className="mt-3 rounded-lg border border-red-500/50 bg-red-950/30 p-3 text-xs text-red-200">
                {mapperError}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
