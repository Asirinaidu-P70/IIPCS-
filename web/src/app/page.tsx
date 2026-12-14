"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bot,
  Building2,
  Cpu,
  Database,
  Factory,
  Info,
  Sliders,
} from "lucide-react";
import {
  CATEGORY_COLORS,
  GroupedBarChart,
  HorizontalBarChart,
  LINE_PALETTE,
  MultiLineChart,
} from "@/components/Charts";
import { TataMotorsSection } from "@/components/TataMotorsSection";
import { KpiCard, RiskBadge, categoryColor, fmtVal } from "@/components/UiPrimitives";
import {
  DashboardResponse,
  LineContinuityReport,
  PlantContinuityReport,
  TataMotorsResponse,
} from "@/lib/types";

type NavPage =
  | "Executive Overview"
  | "Production Monitoring"
  | "Risk & Early Warnings"
  | "Production Continuity Agent"
  | "Scenario Simulator"
  | "Data Management"
  | "Tata Motors Industry Intelligence"
  | "System Information";

const NAV_ITEMS: Array<{ id: NavPage; icon: React.ReactNode }> = [
  { id: "Executive Overview", icon: <Activity className="h-4 w-4" /> },
  { id: "Production Monitoring", icon: <Factory className="h-4 w-4" /> },
  { id: "Risk & Early Warnings", icon: <AlertTriangle className="h-4 w-4" /> },
  { id: "Production Continuity Agent", icon: <Bot className="h-4 w-4" /> },
  { id: "Scenario Simulator", icon: <Sliders className="h-4 w-4" /> },
  { id: "Data Management", icon: <Database className="h-4 w-4" /> },
  { id: "Tata Motors Industry Intelligence", icon: <Building2 className="h-4 w-4" /> },
  { id: "System Information", icon: <Info className="h-4 w-4" /> },
];

export default function IipcsDashboardPage() {
  const [activePage, setActivePage] = useState<NavPage>("Executive Overview");
  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [tmData, setTmData] = useState<TataMotorsResponse | null>(null);
  const [datasetsHistory, setDatasetsHistory] = useState<Array<Record<string, unknown>>>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [actionBusy, setActionBusy] = useState(false);

  // Page-specific UI state
  const [selectedLine, setSelectedLine] = useState<string>("Line 02");
  const [riskTab, setRiskTab] = useState<"alerts" | "scoring" | "ml" | "impact">("alerts");
  const [sevFilter, setSevFilter] = useState<string[]>(["CRITICAL", "HIGH", "MEDIUM"]);
  const [statusFilter, setStatusFilter] = useState<string[]>([
    "New",
    "Acknowledged",
    "In Progress",
    "Escalated",
    "Resolved",
  ]);
  const [agentReport, setAgentReport] = useState<PlantContinuityReport | null>(null);
  const [actionNotice, setActionNotice] = useState<string | null>(null);

  // Simulator state
  const [simLine, setSimLine] = useState<string>("Line 02");
  const [simParams, setSimParams] = useState({
    machine_temp_c: 87.4,
    downtime_hours: 3.08,
    defect_rate_pct: 7.29,
    inventory_pct: 13.8,
    worker_availability_pct: 75.5,
    maintenance_overdue: "Yes",
    production_output: 764,
    include_trends: true,
  });
  const [simResult, setSimResult] = useState<{
    original_score: number;
    original_category: string;
    simulated_score: number;
    simulated_category: string;
    delta: number;
    newly_triggered: string[];
    cleared_triggers: string[];
    simulated_report: LineContinuityReport;
  } | null>(null);

  // Data Management upload state
  const [uploadStatus, setUploadStatus] = useState<string | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      setErrorMsg(null);
      const [dashRes, tmRes, histRes] = await Promise.all([
        fetch("/api/dashboard", { cache: "no-store" }),
        fetch("/api/tata-motors", { cache: "no-store" }),
        fetch("/api/datasets/history", { cache: "no-store" }),
      ]);
      if (!dashRes.ok) {
        const err = await dashRes.json().catch(() => ({}));
        throw new Error(err.detail || `Dashboard HTTP ${dashRes.status}`);
      }
      const dashJson: DashboardResponse = await dashRes.json();
      setDashboard(dashJson);

      if (tmRes.ok) {
        setTmData(await tmRes.json());
      }
      if (histRes.ok) {
        const hj = await histRes.json();
        setDatasetsHistory(hj.datasets || []);
      }

      // Restore persisted Continuity Agent report from Neon if available
      if (dashJson.latest_continuity_report && Array.isArray(dashJson.latest_continuity_report.line_reports_json)) {
        const rep = dashJson.latest_continuity_report;
        setAgentReport({
          overall_status: rep.overall_status,
          plant_risk_score: rep.plant_risk_score,
          highest_risk_line_id: rep.highest_risk_line_id,
          highest_risk_score: rep.highest_risk_score,
          highest_risk_category: rep.highest_risk_category,
          executive_summary: rep.executive_summary,
          line_reports: rep.line_reports_json,
        });
      }

      const lineIds = dashJson.assessments.map((a) => a.line_id);
      if (lineIds.length > 0 && !lineIds.includes(selectedLine)) {
        setSelectedLine(lineIds[0]);
      }
      if (lineIds.length > 0 && !lineIds.includes(simLine)) {
        setSimLine(lineIds[0]);
      }
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to load IIPCS data");
    } finally {
      setLoading(false);
    }
  }, [selectedLine, simLine]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Sync simulator baseline when simLine or dashboard updates
  const baselineForSim = useMemo(() => {
    return dashboard?.assessments.find((a) => a.line_id === simLine) ?? null;
  }, [dashboard, simLine]);

  useEffect(() => {
    if (!baselineForSim) return;
    const m = baselineForSim.raw_metrics;
    setSimParams({
      machine_temp_c: Number(m.machine_temp_c ?? 70),
      downtime_hours: Number(m.downtime_hours ?? 0.5),
      defect_rate_pct: Number(m.defect_rate_pct ?? 2.0),
      inventory_pct: Number(m.inventory_pct ?? 60),
      worker_availability_pct: Number(m.worker_availability_pct ?? 90),
      maintenance_overdue: String(m.maintenance_overdue) === "Yes" ? "Yes" : "No",
      production_output: Math.round(Number(m.production_output ?? 900)),
      include_trends: true,
    });
    setSimResult(null);
  }, [baselineForSim]);

  async function handleAlertStatusChange(alertId: string, newStatus: string) {
    setActionBusy(true);
    setActionNotice(null);
    try {
      const res = await fetch(`/api/alerts/${encodeURIComponent(alertId)}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: newStatus }),
      });
      if (!res.ok) throw new Error("Failed to update alert status");
      await loadAll();
      setActionNotice(`Alert ${alertId} updated to "${newStatus}" and persisted in Neon PostgreSQL.`);
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : "Alert update failed");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleAnalyzeProduction() {
    setActionBusy(true);
    setActionNotice(null);
    try {
      const res = await fetch("/api/agent/analyze", { method: "POST" });
      if (!res.ok) throw new Error("Continuity Agent analysis failed");
      const rep: PlantContinuityReport = await res.json();
      setAgentReport(rep);
      await loadAll();
      setActionNotice("Production Continuity Agent report generated and saved to Neon PostgreSQL.");
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleEscalateLine(lineId: string) {
    setActionBusy(true);
    setActionNotice(null);
    try {
      const res = await fetch(`/api/escalate/${encodeURIComponent(lineId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ triggered_by: "dashboard_operator" }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Escalation failed");
      await loadAll();
      setActionNotice(
        `Escalated ${json.alerts_escalated} active alert(s) on ${lineId} (${json.escalation_tier}) and logged audit record in Neon.`
      );
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : "Escalation failed");
    } finally {
      setActionBusy(false);
    }
  }

  async function runSimulation(params = simParams) {
    setActionBusy(true);
    try {
      const res = await fetch("/api/simulate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ line_id: simLine, ...params }),
      });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Simulation failed");
      setSimResult(json);
      await loadAll();
    } catch (e) {
      setErrorMsg(e instanceof Error ? e.message : "Simulation failed");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleUploadStandardCsv(file: File) {
    setActionBusy(true);
    setUploadError(null);
    setUploadStatus(null);
    try {
      const fd = new FormData();
      fd.append("file", file);
      const res = await fetch("/api/datasets/upload", { method: "POST", body: fd });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "CSV upload failed");
      setUploadStatus(
        `Uploaded & persisted ${json.row_count} rows across ${json.line_count} line(s) into Neon PostgreSQL (Dataset ${json.dataset_id}).`
      );
      await loadAll();
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : "CSV upload error");
    } finally {
      setActionBusy(false);
    }
  }

  async function handleRestoreDemoData() {
    setActionBusy(true);
    setUploadError(null);
    setUploadStatus(null);
    try {
      const res = await fetch("/api/datasets/demo", { method: "POST" });
      const json = await res.json();
      if (!res.ok) throw new Error(json.detail || "Failed to load demo data");
      setUploadStatus(`Loaded built-in 4-line dataset (${json.row_count} rows) into Neon PostgreSQL.`);
      await loadAll();
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : "Demo load failed");
    } finally {
      setActionBusy(false);
    }
  }

  // Group time series by line for charts
  const lineSeriesMap = useMemo(() => {
    const map: Record<string, Array<Record<string, number | string | null>>> = {};
    if (!dashboard) return map;
    for (const row of dashboard.telemetry_history) {
      const lid = String(row.line_id);
      if (!map[lid]) map[lid] = [];
      map[lid].push(row);
    }
    return map;
  }, [dashboard]);

  const riskSeriesMap = useMemo(() => {
    const map: Record<string, Array<{ timestamp: string; final_risk_score: number }>> = {};
    if (!dashboard) return map;
    for (const row of dashboard.risk_history) {
      if (!map[row.line_id]) map[row.line_id] = [];
      map[row.line_id].push(row);
    }
    return map;
  }, [dashboard]);

  const activeAlertsCrit =
    dashboard?.alerts.filter((a) => a.severity === "CRITICAL" && a.status !== "Resolved").length ?? 0;
  const activeAlertsTotal =
    dashboard?.alerts.filter((a) => a.status !== "Resolved").length ?? 0;

  return (
    <div className="flex min-h-screen flex-col bg-[#0B1120] text-slate-200 md:flex-row">
      {/* Sidebar */}
      <aside className="w-full shrink-0 border-b border-slate-800 bg-[#0F172A] p-4 md:w-72 md:border-b-0 md:border-r">
        <div className="flex items-center gap-2.5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-cyan-500/15 text-cyan-400 border border-cyan-500/40">
            <Cpu className="h-5 w-5" />
          </div>
          <div>
            <div className="text-base font-bold tracking-wide text-slate-50">IIPCS</div>
            <div className="text-[11px] text-slate-400">Production Continuity AI</div>
          </div>
        </div>

        <nav className="mt-5 space-y-1">
          {NAV_ITEMS.map((item) => {
            const active = activePage === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActivePage(item.id)}
                className={`flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-xs font-medium transition ${
                  active
                    ? "bg-cyan-500/15 text-cyan-300 border border-cyan-500/50"
                    : "text-slate-400 hover:bg-slate-800/70 hover:text-slate-200 border border-transparent"
                }`}
              >
                {item.icon}
                <span>{item.id}</span>
              </button>
            );
          })}
        </nav>

        {dashboard && (
          <div className="mt-6 space-y-2 border-t border-slate-800 pt-4 text-xs text-slate-400">
            <div>
              <span className="text-slate-500">Database:</span>{" "}
              <span className="font-semibold text-emerald-400">Neon PostgreSQL</span>
            </div>
            <div>
              <span className="text-slate-500">Data Source:</span>{" "}
              <span className="text-slate-200">{dashboard.dataset_meta.label}</span>
            </div>
            <div>
              <span className="text-slate-500">Lines Monitored:</span>{" "}
              <span className="text-slate-200">
                {dashboard.kpis.total_lines} ({dashboard.dataset_meta.row_count} records)
              </span>
            </div>
            <div>
              <span className="text-slate-500">Active Alerts:</span>{" "}
              <span className="font-semibold text-amber-300">
                {activeAlertsTotal} ({activeAlertsCrit} Critical)
              </span>
            </div>
          </div>
        )}
      </aside>

      {/* Main Content */}
      <main className="flex-1 p-5 md:p-7 overflow-x-hidden">
        {/* Banner */}
        <header className="mb-6 rounded-xl border border-sky-900/60 bg-gradient-to-br from-[#0F172A] to-[#172554] px-5 py-4">
          <h1 className="text-lg font-bold text-slate-50 md:text-2xl">
            IIPCS — Integrated Industrial Production Continuity System
          </h1>
          <p className="mt-1 text-xs text-slate-300 md:text-sm">
            Early-Warning Risk Intelligence, Isolation Forest ML Anomaly Detection, Contextual Continuity Agent &amp; Neon PostgreSQL Persistence
          </p>
        </header>

        {errorMsg && (
          <div className="mb-4 rounded-lg border border-red-500/60 bg-red-950/30 p-3 text-xs text-red-200">
            <strong>Error:</strong> {errorMsg}
          </div>
        )}
        {actionNotice && (
          <div className="mb-4 rounded-lg border border-emerald-500/50 bg-emerald-950/25 p-3 text-xs text-emerald-200">
            {actionNotice}
          </div>
        )}

        {loading && !dashboard ? (
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-8 text-center text-sm text-slate-400">
            Connecting to FastAPI &amp; Neon PostgreSQL...
          </div>
        ) : !dashboard ? null : (
          <>
            {/* 1. EXECUTIVE OVERVIEW */}
            {activePage === "Executive Overview" && (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-xl font-bold text-slate-50">Executive Production Dashboard</h2>
                    <p className="text-xs text-slate-400">
                      Active Stream: <strong>{dashboard.dataset_meta.label}</strong> • Persisted in Neon PostgreSQL
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  <KpiCard label="Total Production Lines" value={String(dashboard.kpis.total_lines)} subtext="Active monitored plant assets" accent="#22D3EE" />
                  <KpiCard
                    label="Latest Production Output"
                    value={fmtVal(dashboard.kpis.latest_output, " units", 0)}
                    subtext={`Combined target: ${fmtVal(dashboard.kpis.latest_target, " units", 0)}`}
                  />
                  <KpiCard
                    label="Target Achievement"
                    value={fmtVal(dashboard.kpis.target_achievement_pct, "%", 1)}
                    subtext="Plant-wide output efficiency"
                    accent={
                      (dashboard.kpis.target_achievement_pct ?? 0) >= 90
                        ? "#10B981"
                        : (dashboard.kpis.target_achievement_pct ?? 0) >= 85
                        ? "#F59E0B"
                        : "#EF4444"
                    }
                  />
                  <KpiCard
                    label="Average Defect Rate"
                    value={fmtVal(dashboard.kpis.avg_defect_pct, "%", 2)}
                    subtext="Mean across latest shift"
                    accent={(dashboard.kpis.avg_defect_pct ?? 0) <= 3 ? "#10B981" : (dashboard.kpis.avg_defect_pct ?? 0) <= 5 ? "#F59E0B" : "#EF4444"}
                  />
                  <KpiCard label="Total Machine Downtime" value={fmtVal(dashboard.kpis.total_downtime_hours, " hrs", 2)} subtext="Latest reporting interval" />
                  <KpiCard
                    label="Active Warnings"
                    value={String(dashboard.kpis.active_warnings)}
                    subtext="Unresolved early-warning alerts"
                    accent={dashboard.kpis.active_warnings > 0 ? "#EF4444" : "#10B981"}
                  />
                  <KpiCard
                    label="High-Risk Lines"
                    value={String(dashboard.kpis.high_risk_lines)}
                    subtext="Lines in HIGH or CRITICAL risk"
                    accent={dashboard.kpis.high_risk_lines > 0 ? "#EF4444" : "#10B981"}
                  />
                  <KpiCard
                    label="Overall Plant Risk Status"
                    value={dashboard.kpis.overall_plant_risk_status}
                    subtext={`Peak line score: ${dashboard.kpis.peak_risk_score.toFixed(1)}/100`}
                    accent={categoryColor(dashboard.kpis.overall_plant_risk_status)}
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <GroupedBarChart
                    title="Latest Production Output vs. Target"
                    seriesAName="Actual Output"
                    seriesBName="Target"
                    data={dashboard.assessments.map((a) => ({
                      label: a.line_id,
                      a: a.raw_metrics.production_output as number | null,
                      b: a.raw_metrics.production_target as number | null,
                    }))}
                    unit=" units"
                  />
                  <HorizontalBarChart
                    title="Current Risk Score by Production Line"
                    domainMax={100}
                    thresholds={[
                      { value: 30, color: "#F59E0B", label: "Medium (30)" },
                      { value: 60, color: "#F97316", label: "High (60)" },
                      { value: 80, color: "#EF4444", label: "Critical (80)" },
                    ]}
                    data={[...dashboard.assessments]
                      .sort((a, b) => b.final_risk_score - a.final_risk_score)
                      .map((a) => ({
                        label: `${a.line_id} (${a.line_name})`,
                        value: a.final_risk_score,
                        color: categoryColor(a.risk_category),
                        valueLabel: `${a.final_risk_score.toFixed(1)} (${a.risk_category})`,
                      }))}
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <MultiLineChart
                    title="Machine Temperature Trends"
                    yUnit="°C"
                    threshold={{ value: 80, label: "Warning (80°C)", color: "#EF4444" }}
                    series={Object.entries(lineSeriesMap).map(([lid, rows], i) => ({
                      name: lid,
                      color: LINE_PALETTE[i % LINE_PALETTE.length],
                      points: rows
                        .filter((r) => r.machine_temp_c !== null)
                        .map((r) => ({ xLabel: String(r.timestamp), y: Number(r.machine_temp_c) })),
                    }))}
                  />
                  <MultiLineChart
                    title="Quality Defect Rate Trends"
                    yUnit="%"
                    threshold={{ value: 5, label: "Warning (5%)", color: "#EF4444" }}
                    series={Object.entries(lineSeriesMap).map(([lid, rows], i) => ({
                      name: lid,
                      color: LINE_PALETTE[i % LINE_PALETTE.length],
                      points: rows
                        .filter((r) => r.defect_rate_pct !== null)
                        .map((r) => ({ xLabel: String(r.timestamp), y: Number(r.defect_rate_pct) })),
                    }))}
                  />
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <HorizontalBarChart
                    title="Material Inventory Availability (Latest)"
                    domainMax={100}
                    thresholds={[{ value: 20, color: "#EF4444", label: "Critical Buffer (20%)" }]}
                    data={dashboard.assessments.map((a) => {
                      const inv = Number(a.raw_metrics.inventory_pct ?? 0);
                      return {
                        label: a.line_id,
                        value: inv,
                        color: inv < 20 ? "#EF4444" : inv < 35 ? "#F59E0B" : "#10B981",
                        valueLabel: fmtVal(a.raw_metrics.inventory_pct, "%", 1),
                      };
                    })}
                  />
                  <MultiLineChart
                    title="Production Disruption Risk Over Time"
                    yMin={0}
                    yMax={100}
                    threshold={{ value: 60, label: "High Risk (60)", color: "#F97316" }}
                    series={Object.entries(riskSeriesMap).map(([lid, rows], i) => ({
                      name: lid,
                      color: LINE_PALETTE[i % LINE_PALETTE.length],
                      points: rows.map((r) => ({ xLabel: r.timestamp, y: r.final_risk_score })),
                    }))}
                  />
                </div>

                <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
                  <table className="w-full text-left text-xs">
                    <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                      <tr>
                        <th className="p-3">Line</th>
                        <th className="p-3">Area</th>
                        <th className="p-3">Status</th>
                        <th className="p-3">Risk Score</th>
                        <th className="p-3">Category</th>
                        <th className="p-3">Temp</th>
                        <th className="p-3">Downtime</th>
                        <th className="p-3">Defect</th>
                        <th className="p-3">Inventory</th>
                        <th className="p-3">Workers</th>
                        <th className="p-3">Maint. Overdue</th>
                        <th className="p-3">Target Ach.</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/80 text-slate-300">
                      {dashboard.assessments.map((a) => (
                        <tr key={a.line_id} className="hover:bg-slate-900/40">
                          <td className="p-3 font-semibold text-slate-100">{a.line_id}</td>
                          <td className="p-3">{a.line_name}</td>
                          <td className="p-3">{a.machine_status}</td>
                          <td className="p-3 font-bold" style={{ color: categoryColor(a.risk_category) }}>
                            {a.final_risk_score.toFixed(1)}
                          </td>
                          <td className="p-3"><RiskBadge category={a.risk_category} /></td>
                          <td className="p-3">{fmtVal(a.raw_metrics.machine_temp_c, "°C", 1)}</td>
                          <td className="p-3">{fmtVal(a.raw_metrics.downtime_hours, "h", 2)}</td>
                          <td className="p-3">{fmtVal(a.raw_metrics.defect_rate_pct, "%", 2)}</td>
                          <td className="p-3">{fmtVal(a.raw_metrics.inventory_pct, "%", 1)}</td>
                          <td className="p-3">{fmtVal(a.raw_metrics.worker_availability_pct, "%", 1)}</td>
                          <td className="p-3">{String(a.raw_metrics.maintenance_overdue ?? "N/A")}</td>
                          <td className="p-3">{fmtVal(a.raw_metrics.target_achievement_pct, "%", 1)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {/* 2. PRODUCTION MONITORING */}
            {activePage === "Production Monitoring" && (
              <div className="space-y-5">
                <h2 className="text-xl font-bold text-slate-50">Production Line Monitoring</h2>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                  {dashboard.assessments.map((a) => (
                    <button
                      key={a.line_id}
                      onClick={() => setSelectedLine(a.line_id)}
                      className={`rounded-xl border bg-[#111827] p-4 text-left transition ${
                        selectedLine === a.line_id
                          ? "border-cyan-400 ring-1 ring-cyan-500/40"
                          : "border-slate-800 hover:border-slate-700"
                      }`}
                      style={{ borderTopWidth: 3, borderTopColor: categoryColor(a.risk_category) }}
                    >
                      <div className="flex items-center justify-between">
                        <strong className="text-sm text-slate-100">{a.line_id}</strong>
                        <RiskBadge category={a.risk_category} />
                      </div>
                      <div className="mt-1 text-xs text-slate-400">
                        {a.line_name} • {a.machine_status}
                      </div>
                      <div className="mt-2 text-xs text-slate-300">
                        Risk: <strong style={{ color: categoryColor(a.risk_category) }}>{a.final_risk_score.toFixed(1)}/100</strong>
                        <br />
                        Temp: <strong>{fmtVal(a.raw_metrics.machine_temp_c, "°C", 1)}</strong> | Defect:{" "}
                        <strong>{fmtVal(a.raw_metrics.defect_rate_pct, "%", 2)}</strong>
                      </div>
                    </button>
                  ))}
                </div>

                {(() => {
                  const sel =
                    dashboard.assessments.find((a) => a.line_id === selectedLine) ??
                    dashboard.assessments[0];
                  if (!sel) return null;
                  const anom = dashboard.ml_summary.line_anomalies[sel.line_id];
                  const ctx = sel.context ?? {};
                  const rows = lineSeriesMap[sel.line_id] ?? [];
                  return (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center gap-3">
                        <h3 className="text-lg font-bold text-slate-50">
                          {sel.line_id} — {sel.line_name}
                        </h3>
                        <RiskBadge category={sel.risk_category} />
                      </div>

                      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                        <KpiCard label="Machine Status" value={sel.machine_status} subtext={`Last reading: ${sel.timestamp}`} />
                        <KpiCard label="Machine Temperature" value={fmtVal(sel.raw_metrics.machine_temp_c, " °C", 1)} subtext="Threshold: > 80.0 °C" />
                        <KpiCard label="Downtime Hours" value={fmtVal(sel.raw_metrics.downtime_hours, " hrs", 2)} subtext="Threshold: > 2.0 hrs" />
                        <KpiCard label="Quality Defect Rate" value={fmtVal(sel.raw_metrics.defect_rate_pct, " %", 2)} subtext="Threshold: > 5.0 %" />
                        <KpiCard label="Material Inventory" value={fmtVal(sel.raw_metrics.inventory_pct, " %", 1)} subtext="Threshold: < 20.0 %" />
                        <KpiCard label="Worker Availability" value={fmtVal(sel.raw_metrics.worker_availability_pct, " %", 1)} subtext="Threshold: < 80.0 %" />
                        <KpiCard
                          label="Maintenance Status"
                          value={sel.raw_metrics.maintenance_overdue === "Yes" ? "Overdue" : sel.raw_metrics.maintenance_overdue === "No" ? "Up to Date" : "Not Reported"}
                          subtext={`Overdue flag: ${sel.raw_metrics.maintenance_overdue}`}
                        />
                        <KpiCard
                          label="Composite Risk Score"
                          value={`${sel.final_risk_score.toFixed(1)} / 100`}
                          subtext={`Base: ${sel.base_risk_score.toFixed(1)} + Trend: +${sel.trend_adjustment.toFixed(1)} | ML: ${anom ? `${anom.is_anomaly ? "ANOMALY" : "Normal"} (${anom.anomaly_score})` : "N/A"}`}
                          accent={categoryColor(sel.risk_category)}
                        />
                      </div>

                      <div className="rounded-xl border border-cyan-500/30 bg-[#0F172A] p-4 text-xs text-slate-200 space-y-1.5">
                        <div>
                          <strong>Production Output:</strong> {fmtVal(sel.raw_metrics.production_output, " units", 0)} / Target:{" "}
                          {fmtVal(sel.raw_metrics.production_target, " units", 0)} ({fmtVal(sel.raw_metrics.target_achievement_pct, "%", 1)})
                        </div>
                        <div>
                          <strong>Shift Schedule:</strong> {String(ctx.shift_id ?? "N/A")} | <strong>Demand Priority:</strong>{" "}
                          {String(ctx.demand_priority ?? "Standard")} (Commitment: {fmtVal(ctx.delivery_commitment_units, " units", 0)}) |{" "}
                          <strong>Supply Delay:</strong> {fmtVal(ctx.supply_delay_hours, " hrs", 1)}
                        </div>
                        <div>
                          <strong>Line Constraint:</strong> {String(ctx.line_constraint ?? "None recorded")}
                        </div>
                        <div>
                          <strong>Operational Issue Notes:</strong> {String(sel.raw_metrics.issue_notes ?? "")}
                        </div>
                      </div>

                      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                        <HorizontalBarChart
                          title="Risk Score Breakdown by Indicator"
                          domainMax={22}
                          data={sel.indicators.map((ind) => ({
                            label: ind.label,
                            value: ind.weighted_points,
                            color: ind.triggered ? "#EF4444" : ind.weighted_points > 0 ? "#F59E0B" : "#475569",
                            valueLabel: `${ind.weighted_points.toFixed(1)} / ${ind.weight}`,
                          }))}
                        />
                        <MultiLineChart
                          title={`${sel.line_id} Telemetry Trajectory`}
                          series={[
                            {
                              name: "Temp (°C)",
                              color: "#F43F5E",
                              points: rows.filter((r) => r.machine_temp_c !== null).map((r) => ({ xLabel: String(r.timestamp), y: Number(r.machine_temp_c) })),
                            },
                            {
                              name: "Inventory (%)",
                              color: "#22D3EE",
                              points: rows.filter((r) => r.inventory_pct !== null).map((r) => ({ xLabel: String(r.timestamp), y: Number(r.inventory_pct) })),
                            },
                            {
                              name: "Defect (% x10)",
                              color: "#F59E0B",
                              points: rows.filter((r) => r.defect_rate_pct !== null).map((r) => ({ xLabel: String(r.timestamp), y: Number(r.defect_rate_pct) * 10 })),
                            },
                          ]}
                        />
                      </div>
                    </div>
                  );
                })()}
              </div>
            )}

            {/* 3. RISK & EARLY WARNINGS */}
            {activePage === "Risk & Early Warnings" && (
              <div className="space-y-5">
                <h2 className="text-xl font-bold text-slate-50">
                  Integrated Early-Warning Mechanism &amp; Predictive Intelligence
                </h2>

                <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
                  {[
                    { id: "alerts", label: "Early-Warning Alerts Center" },
                    { id: "scoring", label: "Explainable Risk Scoring Matrix" },
                    { id: "ml", label: "ML Predictive Intelligence" },
                    { id: "impact", label: "Business Impact Assessment" },
                  ].map((t) => (
                    <button
                      key={t.id}
                      onClick={() => setRiskTab(t.id as typeof riskTab)}
                      className={`rounded-lg px-3.5 py-2 text-xs font-semibold transition ${
                        riskTab === t.id
                          ? "bg-cyan-500/20 text-cyan-300 border border-cyan-500/60"
                          : "bg-slate-900 text-slate-400 border border-slate-800 hover:text-slate-200"
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>

                {riskTab === "alerts" && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                      <KpiCard label="Total Alerts" value={String(dashboard.alerts.length)} subtext="Persisted in Neon DB" />
                      <KpiCard
                        label="Active Critical"
                        value={String(activeAlertsCrit)}
                        subtext="Immediate attention needed"
                        accent={activeAlertsCrit > 0 ? "#EF4444" : "#10B981"}
                      />
                      <KpiCard
                        label="Escalated"
                        value={String(dashboard.alerts.filter((a) => a.status === "Escalated").length)}
                        subtext="Escalated to Tier 2/3"
                        accent="#F97316"
                      />
                      <KpiCard
                        label="Resolved"
                        value={String(dashboard.alerts.filter((a) => a.status === "Resolved").length)}
                        subtext="Closed alerts"
                        accent="#10B981"
                      />
                    </div>

                    <div className="flex flex-wrap gap-2 text-xs">
                      {["CRITICAL", "HIGH", "MEDIUM"].map((sev) => (
                        <button
                          key={sev}
                          onClick={() =>
                            setSevFilter((prev) =>
                              prev.includes(sev) ? prev.filter((x) => x !== sev) : [...prev, sev]
                            )
                          }
                          className={`rounded-full border px-3 py-1 ${
                            sevFilter.includes(sev)
                              ? "border-cyan-400 bg-cyan-500/20 text-cyan-200"
                              : "border-slate-700 bg-slate-900 text-slate-400"
                          }`}
                        >
                          {sev}
                        </button>
                      ))}
                      {["New", "Acknowledged", "In Progress", "Escalated", "Resolved"].map((st) => (
                        <button
                          key={st}
                          onClick={() =>
                            setStatusFilter((prev) =>
                              prev.includes(st) ? prev.filter((x) => x !== st) : [...prev, st]
                            )
                          }
                          className={`rounded-full border px-3 py-1 ${
                            statusFilter.includes(st)
                              ? "border-emerald-400 bg-emerald-500/15 text-emerald-200"
                              : "border-slate-700 bg-slate-900 text-slate-400"
                          }`}
                        >
                          {st}
                        </button>
                      ))}
                    </div>

                    <div className="space-y-2.5">
                      {dashboard.alerts
                        .filter((a) => sevFilter.includes(a.severity) && statusFilter.includes(a.status))
                        .map((alert) => (
                          <div
                            key={alert.alert_id}
                            className="flex flex-col justify-between gap-3 rounded-xl border border-slate-800 bg-[#111827] p-4 sm:flex-row sm:items-center"
                            style={{
                              borderLeftWidth: 4,
                              borderLeftColor: CATEGORY_COLORS[alert.severity] ?? "#F59E0B",
                            }}
                          >
                            <div className="space-y-1 text-xs">
                              <div className="flex flex-wrap items-center gap-2">
                                <strong className="text-slate-100">{alert.alert_id}</strong>
                                <span className="text-slate-400">|</span>
                                <strong className="text-slate-200">{alert.line_id}</strong>
                                <RiskBadge category={alert.severity} />
                                <span className="text-slate-500">{alert.timestamp}</span>
                              </div>
                              <div className="text-sm font-semibold text-slate-100">{alert.detected_issue}</div>
                              <div className="text-slate-300">
                                <strong>Reason:</strong> {alert.reason}
                              </div>
                              <div className="text-cyan-200">
                                <strong>Action:</strong> {alert.recommended_action} •{" "}
                                <em className="text-slate-400">Dept: {alert.responsible_department}</em>
                              </div>
                            </div>
                            <div className="shrink-0">
                              <select
                                value={alert.status}
                                disabled={actionBusy}
                                onChange={(e) => handleAlertStatusChange(alert.alert_id, e.target.value)}
                                className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-semibold text-slate-100"
                              >
                                {["New", "Acknowledged", "In Progress", "Escalated", "Resolved"].map((st) => (
                                  <option key={st} value={st}>
                                    {st}
                                  </option>
                                ))}
                              </select>
                            </div>
                          </div>
                        ))}
                    </div>
                  </div>
                )}

                {riskTab === "scoring" && (
                  <div className="space-y-4">
                    <div className="flex items-center gap-3">
                      <span className="text-xs text-slate-400">Inspect Line:</span>
                      <select
                        value={selectedLine}
                        onChange={(e) => setSelectedLine(e.target.value)}
                        className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs text-slate-100"
                      >
                        {dashboard.assessments.map((a) => (
                          <option key={a.line_id} value={a.line_id}>
                            {a.line_id}
                          </option>
                        ))}
                      </select>
                    </div>
                    {(() => {
                      const a = dashboard.assessments.find((x) => x.line_id === selectedLine) ?? dashboard.assessments[0];
                      if (!a) return null;
                      return (
                        <div className="space-y-4">
                          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
                            <table className="w-full text-left text-xs">
                              <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                                <tr>
                                  <th className="p-3">Indicator</th>
                                  <th className="p-3">Observed</th>
                                  <th className="p-3">Threshold</th>
                                  <th className="p-3">Weight</th>
                                  <th className="p-3">Severity</th>
                                  <th className="p-3">Points</th>
                                  <th className="p-3">Triggered</th>
                                  <th className="p-3">Explanation</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-800/80 text-slate-300">
                                {a.indicators.map((ind) => (
                                  <tr key={ind.key}>
                                    <td className="p-3 font-medium text-slate-100">{ind.label}</td>
                                    <td className="p-3">{ind.is_missing ? "Missing" : `${ind.value}${ind.unit}`}</td>
                                    <td className="p-3">{ind.threshold_desc}</td>
                                    <td className="p-3">{ind.weight}</td>
                                    <td className="p-3">{ind.normalized_severity}</td>
                                    <td className="p-3 font-semibold">{ind.weighted_points}</td>
                                    <td className="p-3">{ind.triggered ? "YES" : "No"}</td>
                                    <td className="p-3">{ind.explanation}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                          <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
                            <table className="w-full text-left text-xs">
                              <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                                <tr>
                                  <th className="p-3">Metric</th>
                                  <th className="p-3">Prior Avg</th>
                                  <th className="p-3">Recent Avg</th>
                                  <th className="p-3">Delta</th>
                                  <th className="p-3">Worsening</th>
                                  <th className="p-3">Assessment</th>
                                </tr>
                              </thead>
                              <tbody className="divide-y divide-slate-800/80 text-slate-300">
                                {a.trends.map((t) => (
                                  <tr key={t.key}>
                                    <td className="p-3 font-medium text-slate-100">{t.label}</td>
                                    <td className="p-3">{t.previous_avg.toFixed(2)}{t.unit}</td>
                                    <td className="p-3">{t.recent_avg.toFixed(2)}{t.unit}</td>
                                    <td className="p-3">{t.delta >= 0 ? `+${t.delta.toFixed(2)}` : t.delta.toFixed(2)}{t.unit}</td>
                                    <td className="p-3">{t.worsening ? "YES" : "No"}</td>
                                    <td className="p-3">{t.summary}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        </div>
                      );
                    })()}
                  </div>
                )}

                {riskTab === "ml" && (
                  <div className="space-y-4">
                    <div className="rounded-lg border border-slate-800 bg-[#111827] p-4 text-xs text-slate-300 space-y-1">
                      {dashboard.ml_summary.model_notes.map((n, i) => (
                        <div key={i}>• {n}</div>
                      ))}
                    </div>
                    <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                          <tr>
                            <th className="p-3">Line</th>
                            <th className="p-3">ML Anomaly</th>
                            <th className="p-3">Isolation Intensity (0–100)</th>
                            <th className="p-3">Decision Score</th>
                            <th className="p-3">Train Rows</th>
                            <th className="p-3">Holdout Temp MAE</th>
                            <th className="p-3">Top Feature Attributions</th>
                            <th className="p-3">Time-Aware Trend Note</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/80 text-slate-300">
                          {Object.values(dashboard.ml_summary.line_anomalies).map((anom) => (
                            <tr key={anom.line_id}>
                              <td className="p-3 font-semibold text-slate-100">{anom.line_id}</td>
                              <td className="p-3">
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                                    anom.is_anomaly ? "bg-red-500/20 text-red-300" : "bg-emerald-500/15 text-emerald-300"
                                  }`}
                                >
                                  {anom.is_anomaly ? "ANOMALY" : "Normal"}
                                </span>
                              </td>
                              <td className="p-3 font-bold text-cyan-300">{anom.anomaly_score}</td>
                              <td className="p-3">{anom.raw_decision_score}</td>
                              <td className="p-3">{anom.time_aware_train_rows}</td>
                              <td className="p-3">{anom.holdout_temp_mae != null ? `${anom.holdout_temp_mae}°C` : "N/A"}</td>
                              <td className="p-3">{anom.top_anomalous_features.join(", ") || "Within baseline SD"}</td>
                              <td className="p-3 text-slate-400">{anom.forecast_notes[0] ?? ""}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    <div className="rounded-xl border border-amber-500/40 bg-amber-950/20 p-4 text-xs text-amber-200">
                      <strong>Conditional Supervised Classifier (Random Forest):</strong>{" "}
                      {dashboard.ml_summary.supervised_result.status_message}
                      {dashboard.ml_summary.supervised_result.active && (
                        <div className="mt-2 text-emerald-200">
                          Chronological Holdout F1: {dashboard.ml_summary.supervised_result.holdout_f1} | Precision:{" "}
                          {dashboard.ml_summary.supervised_result.holdout_precision} | Recall:{" "}
                          {dashboard.ml_summary.supervised_result.holdout_recall}
                        </div>
                      )}
                    </div>
                  </div>
                )}

                {riskTab === "impact" && (
                  <div className="space-y-4">
                    <div className="overflow-x-auto rounded-xl border border-slate-800 bg-[#111827]">
                      <table className="w-full text-left text-xs">
                        <thead className="border-b border-slate-800 bg-slate-900/70 text-slate-300">
                          <tr>
                            <th className="p-3">Line</th>
                            <th className="p-3">Priority</th>
                            <th className="p-3">Severity</th>
                            <th className="p-3">Measured Shortfall</th>
                            <th className="p-3">Measured Commitment Gap</th>
                            <th className="p-3">Measured Scrap</th>
                            <th className="p-3">Measured Downtime</th>
                            <th className="p-3">Est. Delayed Orders</th>
                            <th className="p-3">Est. Next-Shift Scrap</th>
                            <th className="p-3">Est. Additional Downtime</th>
                            <th className="p-3">Est. Stockout Window</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/80 text-slate-300">
                          {Object.values(dashboard.impacts).map((imp) => (
                            <tr key={imp.line_id}>
                              <td className="p-3 font-semibold text-slate-100">{imp.line_id}</td>
                              <td className="p-3">{imp.demand_priority}</td>
                              <td className="p-3"><RiskBadge category={imp.impact_severity} /></td>
                              <td className="p-3">{fmtVal(imp.measured_target_shortfall_units, " u", 0)}</td>
                              <td className="p-3">{fmtVal(imp.measured_commitment_gap_units, " u", 0)}</td>
                              <td className="p-3">{fmtVal(imp.measured_scrap_units, " u", 1)}</td>
                              <td className="p-3">{fmtVal(imp.measured_downtime_hours, "h", 2)}</td>
                              <td className="p-3 text-amber-300">{fmtVal(imp.estimated_delayed_order_units, " u", 0)}</td>
                              <td className="p-3 text-amber-300">{fmtVal(imp.estimated_additional_scrap_units, " u", 1)}</td>
                              <td className="p-3 text-amber-300">{fmtVal(imp.estimated_additional_downtime_hours, "h", 2)}</td>
                              <td className="p-3 text-red-300">{fmtVal(imp.estimated_stockout_window_hours, "h", 1)}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* 4. PRODUCTION CONTINUITY AGENT */}
            {activePage === "Production Continuity Agent" && (
              <div className="space-y-5">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <h2 className="text-xl font-bold text-slate-50">Production Continuity Agent</h2>
                    <p className="text-xs text-slate-400">
                      Fuses ML anomaly detection, explainable risk scores, shift/supply/commitment evidence, Measured vs. Estimated impact, and escalation workflows.
                    </p>
                  </div>
                  <button
                    onClick={handleAnalyzeProduction}
                    disabled={actionBusy}
                    className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                  >
                    {actionBusy ? "Analyzing..." : "Analyze Production"}
                  </button>
                </div>

                {agentReport && (
                  <div className="space-y-4">
                    <div className="rounded-xl border border-sky-800/70 bg-[#0F172A] p-5">
                      <div className="text-[11px] font-semibold uppercase tracking-wider text-cyan-400">
                        Plant Continuity Assessment (Persisted in Neon DB)
                      </div>
                      <h3 className="mt-1 text-lg font-bold text-slate-50">{agentReport.overall_status}</h3>
                      <p className="mt-1.5 text-sm text-slate-300">{agentReport.executive_summary}</p>
                      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                        <span>Highest-Risk Line:</span>
                        <strong className="text-slate-100">{agentReport.highest_risk_line_id}</strong>
                        <span>({agentReport.highest_risk_score.toFixed(1)}/100)</span>
                        <RiskBadge category={agentReport.highest_risk_category} />
                        <span>| Plant Average Score: {agentReport.plant_risk_score.toFixed(1)}/100</span>
                      </div>
                    </div>

                    <div className="space-y-4">
                      {agentReport.line_reports.map((lr) => (
                        <div
                          key={lr.line_id}
                          className="rounded-xl border border-slate-800 bg-[#111827] p-5 space-y-4"
                          style={{ borderLeftWidth: 4, borderLeftColor: categoryColor(lr.risk_category) }}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <strong className="text-base text-slate-50">
                                {lr.line_id} — {lr.line_name}
                              </strong>
                              <RiskBadge category={lr.risk_category} />
                              <span className="text-xs font-bold text-slate-200">{lr.risk_score.toFixed(1)}/100</span>
                            </div>
                            <div className="text-xs text-cyan-300 font-semibold">
                              Urgency: {lr.urgency}
                            </div>
                          </div>

                          <p className="text-xs leading-relaxed text-slate-200">{lr.explanation}</p>

                          <div className="grid grid-cols-1 gap-4 md:grid-cols-3 text-xs">
                            <div>
                              <h4 className="mb-1.5 font-semibold text-slate-100">Warnings &amp; Trends</h4>
                              <ul className="space-y-1 text-slate-300">
                                {lr.identified_warnings.map((w) => (
                                  <li key={w}>• ⚠️ {w}</li>
                                ))}
                                {lr.worsening_trends.map((wt) => (
                                  <li key={wt}>• 📈 {wt}</li>
                                ))}
                                {!lr.identified_warnings.length && !lr.worsening_trends.length && (
                                  <li>• ✅ No threshold breaches</li>
                                )}
                              </ul>
                            </div>
                            <div>
                              <h4 className="mb-1.5 font-semibold text-slate-100">Potential Consequences</h4>
                              <ul className="space-y-1 text-slate-300">
                                {lr.potential_consequences.map((c, idx) => (
                                  <li key={idx}>• {c}</li>
                                ))}
                              </ul>
                            </div>
                            <div>
                              <h4 className="mb-1.5 font-semibold text-slate-100">Prioritized Corrective Actions</h4>
                              <ol className="list-decimal pl-4 space-y-1 text-slate-200">
                                {lr.recommended_actions.map((act, idx) => (
                                  <li key={idx}>{act}</li>
                                ))}
                              </ol>
                              <div className="mt-1.5 text-[11px] text-slate-400">
                                Responsible: {lr.responsible_departments.join(", ")}
                              </div>
                            </div>
                          </div>

                          <div className="grid grid-cols-1 gap-4 border-t border-slate-800 pt-3 md:grid-cols-3 text-xs">
                            <div>
                              <h4 className="mb-1 font-semibold text-slate-100">Observed Dataset Evidence</h4>
                              <ul className="space-y-1 text-slate-400">
                                {(lr.evidence_summary ?? []).map((ev, i) => (
                                  <li key={i}>• {ev}</li>
                                ))}
                              </ul>
                            </div>
                            <div>
                              <h4 className="mb-1 font-semibold text-slate-100">Measured vs. Estimated Impact</h4>
                              {lr.business_impact && (
                                <div className="space-y-1 text-slate-300">
                                  <div>
                                    <em>Measured:</em> Shortfall{" "}
                                    <strong>{fmtVal(lr.business_impact.measured_target_shortfall_units, " u", 0)}</strong>, Scrap{" "}
                                    <strong>{fmtVal(lr.business_impact.measured_scrap_units, " u", 1)}</strong>, Downtime{" "}
                                    <strong>{fmtVal(lr.business_impact.measured_downtime_hours, "h", 2)}</strong>
                                  </div>
                                  <div>
                                    <em>Estimated:</em> Delayed orders{" "}
                                    <strong className="text-amber-300">{fmtVal(lr.business_impact.estimated_delayed_order_units, " u", 0)}</strong>,
                                    Next-shift scrap{" "}
                                    <strong className="text-amber-300">{fmtVal(lr.business_impact.estimated_additional_scrap_units, " u", 1)}</strong>,
                                    Stockout window{" "}
                                    <strong className="text-red-300">{fmtVal(lr.business_impact.estimated_stockout_window_hours, "h", 1)}</strong>
                                  </div>
                                </div>
                              )}
                            </div>
                            <div>
                              <h4 className="mb-1 font-semibold text-slate-100">
                                Escalation: <span className="text-orange-300">{lr.escalation_tier}</span>
                              </h4>
                              <ul className="space-y-1 text-slate-400">
                                {(lr.escalation_path ?? []).map((step, i) => (
                                  <li key={i}>• {step}</li>
                                ))}
                              </ul>
                              {["MEDIUM", "HIGH", "CRITICAL"].includes(lr.risk_category) && (
                                <button
                                  onClick={() => handleEscalateLine(lr.line_id)}
                                  disabled={actionBusy}
                                  className="mt-2 rounded-lg border border-orange-500/70 bg-orange-500/20 px-3 py-1.5 text-xs font-semibold text-orange-200 hover:bg-orange-500/30 disabled:opacity-50"
                                >
                                  Escalate {lr.line_id} Alerts
                                </button>
                              )}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* 5. SCENARIO SIMULATOR */}
            {activePage === "Scenario Simulator" && (
              <div className="space-y-5">
                <h2 className="text-xl font-bold text-slate-50">What-If Production Disruption Simulator</h2>

                <div className="flex flex-wrap items-center gap-3">
                  <select
                    value={simLine}
                    onChange={(e) => setSimLine(e.target.value)}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-xs font-semibold text-slate-100"
                  >
                    {dashboard.assessments.map((a) => (
                      <option key={a.line_id} value={a.line_id}>
                        {a.line_id} — {a.line_name}
                      </option>
                    ))}
                  </select>

                  <button
                    onClick={() => {
                      if (!baselineForSim) return;
                      const m = baselineForSim.raw_metrics;
                      const resetP = {
                        machine_temp_c: Number(m.machine_temp_c ?? 70),
                        downtime_hours: Number(m.downtime_hours ?? 0.5),
                        defect_rate_pct: Number(m.defect_rate_pct ?? 2.0),
                        inventory_pct: Number(m.inventory_pct ?? 60),
                        worker_availability_pct: Number(m.worker_availability_pct ?? 90),
                        maintenance_overdue: String(m.maintenance_overdue) === "Yes" ? "Yes" : "No",
                        production_output: Math.round(Number(m.production_output ?? 900)),
                        include_trends: true,
                      };
                      setSimParams(resetP);
                      runSimulation(resetP);
                    }}
                    className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800"
                  >
                    Reset to Baseline
                  </button>

                  <button
                    onClick={() => {
                      const target = Math.round(Number(baselineForSim?.raw_metrics.production_target ?? 1000));
                      const healthyP = {
                        machine_temp_c: 68,
                        downtime_hours: 0.2,
                        defect_rate_pct: 1.5,
                        inventory_pct: 80,
                        worker_availability_pct: 95,
                        maintenance_overdue: "No",
                        production_output: target,
                        include_trends: false,
                      };
                      setSimParams(healthyP);
                      runSimulation(healthyP);
                    }}
                    className="rounded-lg border border-emerald-500/60 bg-emerald-500/15 px-3.5 py-2 text-xs font-semibold text-emerald-200 hover:bg-emerald-500/25"
                  >
                    Restore Normal Conditions
                  </button>

                  <button
                    onClick={() => runSimulation(simParams)}
                    disabled={actionBusy}
                    className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                  >
                    {actionBusy ? "Simulating..." : "Run Simulation & Save"}
                  </button>
                </div>

                <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                  <div className="lg:col-span-5 space-y-3 rounded-xl border border-slate-800 bg-[#111827] p-4 text-xs">
                    {[
                      { key: "machine_temp_c", label: "Machine Temperature (°C)", min: 45, max: 115, step: 0.5 },
                      { key: "downtime_hours", label: "Downtime Hours", min: 0, max: 8, step: 0.1 },
                      { key: "defect_rate_pct", label: "Defect Rate (%)", min: 0, max: 15, step: 0.1 },
                      { key: "inventory_pct", label: "Inventory Availability (%)", min: 0, max: 100, step: 0.5 },
                      { key: "worker_availability_pct", label: "Worker Availability (%)", min: 40, max: 100, step: 1 },
                      { key: "production_output", label: "Production Output (units)", min: 0, max: 1400, step: 10 },
                    ].map((s) => (
                      <div key={s.key}>
                        <div className="mb-1 flex justify-between text-slate-300">
                          <span>{s.label}</span>
                          <strong>{String(simParams[s.key as keyof typeof simParams])}</strong>
                        </div>
                        <input
                          type="range"
                          min={s.min}
                          max={s.max}
                          step={s.step}
                          value={Number(simParams[s.key as keyof typeof simParams])}
                          onChange={(e) =>
                            setSimParams((prev) => ({ ...prev, [s.key]: Number(e.target.value) }))
                          }
                          className="w-full accent-cyan-400"
                        />
                      </div>
                    ))}
                    <div className="flex items-center justify-between pt-1">
                      <span className="text-slate-300">Maintenance Overdue</span>
                      <select
                        value={simParams.maintenance_overdue}
                        onChange={(e) =>
                          setSimParams((prev) => ({ ...prev, maintenance_overdue: e.target.value }))
                        }
                        className="rounded border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs"
                      >
                        <option value="No">No</option>
                        <option value="Yes">Yes</option>
                      </select>
                    </div>
                  </div>

                  <div className="lg:col-span-7 space-y-4">
                    {simResult ? (
                      <>
                        <div className="grid grid-cols-3 gap-3">
                          <KpiCard
                            label="Original Risk Score"
                            value={`${simResult.original_score.toFixed(1)} / 100`}
                            subtext={`Category: ${simResult.original_category}`}
                            accent={categoryColor(simResult.original_category)}
                          />
                          <KpiCard
                            label="Simulated Risk Score"
                            value={`${simResult.simulated_score.toFixed(1)} / 100`}
                            subtext={`Category: ${simResult.simulated_category}`}
                            accent={categoryColor(simResult.simulated_category)}
                          />
                          <KpiCard
                            label="Score Change"
                            value={`${simResult.delta >= 0 ? "+" : ""}${simResult.delta.toFixed(1)} pts`}
                            subtext={`${simResult.original_category} → ${simResult.simulated_category}`}
                            accent={simResult.delta > 0 ? "#EF4444" : simResult.delta < 0 ? "#10B981" : "#94A3B8"}
                          />
                        </div>

                        <HorizontalBarChart
                          title="Baseline vs. Simulated Risk Score"
                          domainMax={100}
                          data={[
                            {
                              label: "Original Baseline",
                              value: simResult.original_score,
                              color: categoryColor(simResult.original_category),
                              valueLabel: `${simResult.original_score.toFixed(1)} (${simResult.original_category})`,
                            },
                            {
                              label: "Simulated Scenario",
                              value: simResult.simulated_score,
                              color: categoryColor(simResult.simulated_category),
                              valueLabel: `${simResult.simulated_score.toFixed(1)} (${simResult.simulated_category})`,
                            },
                          ]}
                        />

                        {simResult.newly_triggered.length > 0 && (
                          <div className="rounded-lg border border-red-500/50 bg-red-950/30 p-3 text-xs text-red-200">
                            <strong>Newly Triggered Warnings:</strong> {simResult.newly_triggered.join(", ")}
                          </div>
                        )}
                        {simResult.cleared_triggers.length > 0 && (
                          <div className="rounded-lg border border-emerald-500/50 bg-emerald-950/30 p-3 text-xs text-emerald-200">
                            <strong>Resolved Warnings:</strong> {simResult.cleared_triggers.join(", ")}
                          </div>
                        )}

                        <div className="rounded-xl border border-slate-800 bg-[#111827] p-4 text-xs text-slate-300 space-y-2">
                          <div className="font-semibold text-slate-100">Simulated Continuity Recommendations</div>
                          <p>{simResult.simulated_report.explanation}</p>
                          <ol className="list-decimal pl-4 space-y-1">
                            {simResult.simulated_report.recommended_actions.map((a, i) => (
                              <li key={i}>{a}</li>
                            ))}
                          </ol>
                        </div>
                      </>
                    ) : (
                      <div className="rounded-xl border border-slate-800 bg-[#111827] p-6 text-xs text-slate-400">
                        Adjust any operational slider on the left and click <strong>Run Simulation &amp; Save</strong> (or click <strong>Restore Normal Conditions</strong>) to evaluate and persist the scenario to Neon PostgreSQL.
                      </div>
                    )}
                  </div>
                </div>
              </div>
            )}

            {/* 6. DATA MANAGEMENT */}
            {activePage === "Data Management" && (
              <div className="space-y-5">
                <h2 className="text-xl font-bold text-slate-50">Production Data Management</h2>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-xl border border-slate-800 bg-[#111827] p-4 space-y-3 text-xs">
                    <h3 className="text-sm font-semibold text-slate-100">Built-in Demonstration Dataset</h3>
                    <div className="flex flex-wrap gap-2">
                      <button
                        onClick={handleRestoreDemoData}
                        disabled={actionBusy}
                        className="rounded-lg bg-cyan-500 px-3.5 py-2 font-bold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                      >
                        Load Built-in Demonstration Data
                      </button>
                      <a
                        href="/api/datasets/template"
                        download="iipcs_sample_template.csv"
                        className="rounded-lg border border-slate-700 bg-slate-900 px-3.5 py-2 font-semibold text-slate-200 hover:bg-slate-800"
                      >
                        Download Sample CSV Template
                      </a>
                    </div>
                  </div>

                  <div className="rounded-xl border border-slate-800 bg-[#111827] p-4 space-y-2 text-xs">
                    <h3 className="text-sm font-semibold text-slate-100">Upload Custom Production CSV</h3>
                    <input
                      type="file"
                      accept=".csv"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) handleUploadStandardCsv(f);
                      }}
                      className="block w-full text-xs text-slate-300 file:mr-3 file:rounded-lg file:border-0 file:bg-cyan-500/20 file:px-3 py-1.5 file:text-xs file:font-semibold file:text-cyan-200"
                    />
                    {uploadStatus && <div className="text-emerald-300">{uploadStatus}</div>}
                    {uploadError && <div className="text-red-300">{uploadError}</div>}
                  </div>
                </div>

                <div className="rounded-xl border border-slate-800 bg-[#111827] p-4 text-xs">
                  <h3 className="mb-2 text-sm font-semibold text-slate-100">
                    Persisted Dataset History (Neon PostgreSQL)
                  </h3>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="p-2">Dataset ID</th>
                          <th className="p-2">Label</th>
                          <th className="p-2">Origin</th>
                          <th className="p-2">Rows</th>
                          <th className="p-2">Lines</th>
                          <th className="p-2">Active</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800 text-slate-300">
                        {datasetsHistory.map((d) => (
                          <tr key={String(d.dataset_id)}>
                            <td className="p-2 font-mono">{String(d.dataset_id)}</td>
                            <td className="p-2">{String(d.label)}</td>
                            <td className="p-2">{String(d.origin_type)}</td>
                            <td className="p-2">{String(d.row_count)}</td>
                            <td className="p-2">{String(d.line_count)}</td>
                            <td className="p-2">{d.is_active ? "YES" : "No"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            )}

            {/* 7. TATA MOTORS INDUSTRY INTELLIGENCE */}
            {activePage === "Tata Motors Industry Intelligence" && (
              <TataMotorsSection tmData={tmData} onDatasetChanged={loadAll} />
            )}

            {/* 8. SYSTEM INFORMATION */}
            {activePage === "System Information" && (
              <div className="rounded-xl border border-slate-800 bg-[#111827] p-6 text-xs leading-relaxed text-slate-300 space-y-3">
                <h2 className="text-lg font-bold text-slate-50">System Information &amp; Architecture</h2>
                <p>
                  <strong>IIPCS</strong> combines a Next.js + React + TypeScript frontend, a Python FastAPI intelligence backend reusing the original Python engines (<code>risk_engine.py</code>, <code>predictive_engine.py</code>, <code>production_agent.py</code>, <code>tata_motors_intelligence.py</code>, <code>data_manager.py</code>, <code>data_generator.py</code>), and <strong>Neon PostgreSQL</strong> serverless persistence.
                </p>
                <p>
                  <strong>Explainable Risk Scoring:</strong> Normalized severity scoring (0–100) across 7 indicators plus historical trend adjustments (up to +20, capped at 100), paired with time-aware <strong>Isolation Forest</strong> anomaly detection and conditional chronological <strong>Random Forest</strong> classification.
                </p>
                <p>
                  <strong>Operational Transparency:</strong> Built-in 4-line machine telemetry is synthetic demonstration data; verified Tata Motors Commercial Vehicles disclosures are stored separately in Neon PostgreSQL with exact reporting periods, units, URLs, and page citations.
                </p>
              </div>
            )}
          </>
        )}
      </main>
    </div>
  );
}
