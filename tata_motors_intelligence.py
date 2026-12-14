"""Tata Motors Commercial Vehicles official intelligence loader and authorized log mapper.

This module strictly separates verified company/plant-level official disclosures
(from Tata Motors Integrated Annual Report 2025-26, BRSR Assurance, and Investor
Presentations) from synthetic machine-level telemetry, and supports mapping future
authorized plant machine logs into the IIPCS risk engine without manufacturing
missing readings.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import IO, Any, Union

import numpy as np
import pandas as pd

try:
    import plotly.graph_objects as go
except ImportError:  # Optional in headless FastAPI serverless runtime
    go = None  # type: ignore[assignment]

from data_generator import REQUIRED_COLUMNS
from data_manager import DataValidationReport, NUMERIC_COLUMNS


OFFICIAL_DATA_DIR = Path(__file__).resolve().parent / "official_data"
METRICS_CSV_PATH = OFFICIAL_DATA_DIR / "tata_motors_cv_metrics.csv"
PLANTS_CSV_PATH = OFFICIAL_DATA_DIR / "tata_motors_cv_plants.csv"
SOURCES_JSON_PATH = OFFICIAL_DATA_DIR / "tata_motors_cv_sources.json"

COMMON_COLUMN_ALIASES: dict[str, list[str]] = {
    "timestamp": ["timestamp", "recorded_at", "event_time", "datetime", "date_time", "ts"],
    "line_id": ["line_id", "asset_id", "machine_id", "line_code", "station_id", "equipment_id"],
    "line_name": ["line_name", "plant_name", "shop_name", "area", "plant_location", "line_area"],
    "machine_status": ["machine_status", "asset_status", "status", "operating_status", "state"],
    "machine_temp_c": ["machine_temp_c", "temperature_c", "spindle_temp_c", "bearing_temp_c", "temp_c"],
    "downtime_hours": ["downtime_hours", "stoppage_hours", "unplanned_downtime_h", "downtime_h"],
    "defect_rate_pct": ["defect_rate_pct", "scrap_rate_pct", "rejection_pct", "defect_pct"],
    "inventory_pct": ["inventory_pct", "material_stock_pct", "buffer_pct", "raw_material_pct"],
    "worker_availability_pct": ["worker_availability_pct", "operator_attendance_pct", "staffing_pct"],
    "maintenance_overdue": ["maintenance_overdue", "pm_overdue", "maintenance_due", "overdue_flag"],
    "production_output": ["production_output", "units_produced", "actual_output", "output_units"],
    "production_target": ["production_target", "shift_target", "planned_output", "target_units"],
    "issue_notes": ["issue_notes", "remarks", "operator_notes", "fault_description", "notes"],
}


def load_tata_motors_metrics(csv_path: Path | None = None) -> pd.DataFrame:
    """Load verified Tata Motors Commercial Vehicles corporate/BRSR metrics."""
    path = csv_path or METRICS_CSV_PATH
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def load_tata_motors_plants(csv_path: Path | None = None) -> pd.DataFrame:
    """Load verified Tata Motors Commercial Vehicles plant-level disclosures."""
    path = csv_path or PLANTS_CSV_PATH
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def load_tata_motors_sources(json_path: Path | None = None) -> dict[str, Any]:
    """Load structured official source metadata and multi-period historical series."""
    path = json_path or SOURCES_JSON_PATH
    if not path.exists():
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def suggest_column_mapping(source_columns: list[str]) -> dict[str, str | None]:
    """Suggest mappings from uploaded plant log columns to IIPCS schema fields."""
    normalized_lookup = {str(c).strip().lower(): str(c) for c in source_columns}
    mapping: dict[str, str | None] = {}
    for target_col in REQUIRED_COLUMNS:
        matched: str | None = None
        for alias in COMMON_COLUMN_ALIASES.get(target_col, [target_col]):
            if alias.lower() in normalized_lookup:
                matched = normalized_lookup[alias.lower()]
                break
        mapping[target_col] = matched
    return mapping


def _normalize_optional_maintenance(val: Any) -> Any:
    if pd.isna(val) or str(val).strip() == "":
        return np.nan
    text = str(val).strip().lower()
    if text in {"yes", "y", "true", "1", "overdue"}:
        return "Yes"
    if text in {"no", "n", "false", "0", "ok", "on_time"}:
        return "No"
    return np.nan


def map_authorized_machine_log(
    raw_df: pd.DataFrame,
    column_mapping: dict[str, str | None],
) -> tuple[pd.DataFrame, DataValidationReport]:
    """Map an authorized plant CSV log onto the IIPCS schema WITHOUT manufacturing missing readings.

    Unmapped or missing telemetry fields remain NaN so the risk engine scores only
    verifiably observed indicators and flags missing fields transparently.
    """
    report = DataValidationReport(is_valid=False)
    if raw_df is None or raw_df.empty:
        report.errors.append("The uploaded machine log CSV is empty.")
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    ts_col = column_mapping.get("timestamp")
    line_col = column_mapping.get("line_id")
    if not ts_col or ts_col not in raw_df.columns or not line_col or line_col not in raw_df.columns:
        report.errors.append(
            "Both 'timestamp' and 'line_id' (or equivalent asset/line column) must be mapped."
        )
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    mapped = pd.DataFrame(index=raw_df.index)
    mapped["timestamp"] = pd.to_datetime(raw_df[ts_col], errors="coerce")
    mapped["line_id"] = raw_df[line_col].astype(str).str.strip()

    invalid_core = mapped["timestamp"].isna() | mapped["line_id"].isin(["", "nan", "None", "NaN"])
    if invalid_core.any():
        dropped = int(invalid_core.sum())
        report.dropped_rows = dropped
        report.warnings.append(
            f"Dropped {dropped} row(s) with invalid or missing timestamp / line_id."
        )
        mapped = mapped.loc[~invalid_core].copy()

    if mapped.empty:
        report.errors.append("No valid rows remain after timestamp and line_id validation.")
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    valid_idx = mapped.index

    # Map text metadata conservatively (never invent sensor telemetry)
    for text_col, default_label in [
        ("line_name", "Authorized Plant Asset"),
        ("machine_status", "Not Reported"),
        ("issue_notes", "No operator remarks provided in log."),
    ]:
        src = column_mapping.get(text_col)
        if src and src in raw_df.columns:
            series = raw_df.loc[valid_idx, src].fillna(default_label).astype(str).str.strip()
            series = series.replace({"": default_label, "nan": default_label, "None": default_label})
            mapped[text_col] = series
        else:
            mapped[text_col] = default_label

    maint_src = column_mapping.get("maintenance_overdue")
    if maint_src and maint_src in raw_df.columns:
        mapped["maintenance_overdue"] = raw_df.loc[valid_idx, maint_src].apply(_normalize_optional_maintenance)
    else:
        mapped["maintenance_overdue"] = np.nan

    # Map numeric telemetry strictly: unmapped or invalid entries stay NaN (never fabricated!)
    unmapped_numeric: list[str] = []
    for num_col in NUMERIC_COLUMNS:
        src = column_mapping.get(num_col)
        if not src or src not in raw_df.columns:
            mapped[num_col] = np.nan
            unmapped_numeric.append(num_col)
            continue

        raw_series = raw_df.loc[valid_idx, src]
        was_blank = raw_series.isna() | (raw_series.astype(str).str.strip() == "")
        coerced = pd.to_numeric(raw_series, errors="coerce")
        invalid_cnt = int((coerced.isna() & (~was_blank)).sum())
        if invalid_cnt > 0:
            report.invalid_numeric_cells += invalid_cnt
            report.warnings.append(
                f"Column '{src}' (mapped to '{num_col}') had {invalid_cnt} non-numeric cell(s) preserved as missing (NaN)."
            )

        if num_col in {"defect_rate_pct", "inventory_pct", "worker_availability_pct"}:
            coerced = coerced.clip(lower=0.0, upper=100.0)
        elif num_col in {"downtime_hours", "production_output", "production_target"}:
            coerced = coerced.clip(lower=0.0)
        if num_col == "production_target":
            coerced = coerced.mask(coerced <= 0, np.nan)

        mapped[num_col] = coerced

    if unmapped_numeric:
        report.warnings.append(
            "Unmapped indicators kept as missing (not fabricated): " + ", ".join(unmapped_numeric)
        )

    # Compute target achievement only where both output and positive target are present
    both_present = mapped["production_output"].notna() & mapped["production_target"].notna() & (mapped["production_target"] > 0)
    mapped["target_achievement_pct"] = np.where(
        both_present,
        (mapped["production_output"] / mapped["production_target"]) * 100.0,
        np.nan,
    )

    mapped = mapped.sort_values(["timestamp", "line_id"]).reset_index(drop=True)
    report.is_valid = True
    report.row_count = int(len(mapped))
    report.line_count = int(mapped["line_id"].nunique())
    return mapped, report


def read_raw_csv_safely(file_obj: Union[IO[bytes], IO[str], str, Path]) -> tuple[pd.DataFrame, str | None]:
    """Read an arbitrary CSV file safely and return (DataFrame, error_message)."""
    try:
        df = pd.read_csv(file_obj)
        df.columns = [str(c).strip() for c in df.columns]
        return df, None
    except Exception as exc:  # noqa: BLE001
        return pd.DataFrame(), f"Unable to parse CSV file: {exc}"


def get_authorized_log_template_csv_bytes() -> bytes:
    """Return an empty headers-only CSV template for future authorized Tata Motors plant logs."""
    empty_df = pd.DataFrame(columns=REQUIRED_COLUMNS)
    return empty_df.to_csv(index=False).encode("utf-8")


# ---------------------------------------------------------------------------
# Plotly Charts for Tata Motors Industry Intelligence
# ---------------------------------------------------------------------------
def _style_chart(fig: Any, title: str, yaxis_title: str, height: int = 330) -> Any:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#F1F5F9"), x=0.01),
        paper_bgcolor="#111827",
        plot_bgcolor="#0F172A",
        font=dict(color="#CBD5E1", size=12),
        height=height,
        margin=dict(l=48, r=20, t=48, b=42),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, bgcolor="rgba(0,0,0,0)"),
        xaxis=dict(gridcolor="#1E293B"),
        yaxis=dict(title=yaxis_title, gridcolor="#1E293B"),
    )
    return fig


def chart_tm_segment_volumes(sources: dict[str, Any]) -> Any:
    """Grouped bar chart of FY25 vs FY26 CV wholesale volumes by vehicle segment."""
    rows = sources.get("historical_series", {}).get("cv_segment_volumes_fy25_fy26", {}).get("rows", [])
    df = pd.DataFrame(rows)
    fig = go.Figure()
    if not df.empty:
        fig.add_trace(
            go.Bar(
                name="FY25",
                x=df["segment_category"],
                y=df["fy25_units"],
                marker_color="#475569",
                text=[f"{int(v):,}" for v in df["fy25_units"]],
                textposition="outside",
            )
        )
        fig.add_trace(
            go.Bar(
                name="FY26",
                x=df["segment_category"],
                y=df["fy26_units"],
                marker_color="#22D3EE",
                text=[f"{int(v):,}" for v in df["fy26_units"]],
                textposition="outside",
            )
        )
    fig.update_layout(barmode="group")
    return _style_chart(fig, "CV Wholesale Volume by Segment (FY25 vs FY26)", "Units Sold")


def chart_tm_multiyear_financials(sources: dict[str, Any]) -> Any:
    """Multi-year Standalone + Tata Cummins Revenue and EBITDA Margin trajectory (FY23-FY26)."""
    rows = sources.get("historical_series", {}).get("standalone_jo_financials_fy23_fy26", {}).get("rows", [])
    df = pd.DataFrame(rows)
    fig = go.Figure()
    if not df.empty:
        fig.add_trace(
            go.Bar(
                name="Revenue (₹ Cr)",
                x=df["period"],
                y=df["revenue_inr_cr"],
                marker_color="#0EA5E9",
                text=[f"₹{int(v):,}" for v in df["revenue_inr_cr"]],
                textposition="outside",
                yaxis="y",
            )
        )
        fig.add_trace(
            go.Scatter(
                name="EBITDA Margin (%)",
                x=df["period"],
                y=df["ebitda_margin_pct"],
                mode="lines+markers+text",
                text=[f"{v:.1f}%" for v in df["ebitda_margin_pct"]],
                textposition="top center",
                line=dict(color="#10B981", width=3),
                marker=dict(size=8),
                yaxis="y2",
            )
        )
    fig.update_layout(
        title=dict(text="Standalone + Tata Cummins Revenue & EBITDA % (FY23–FY26)", font=dict(size=15, color="#F1F5F9"), x=0.01),
        paper_bgcolor="#111827",
        plot_bgcolor="#0F172A",
        font=dict(color="#CBD5E1", size=12),
        height=330,
        margin=dict(l=52, r=52, t=52, b=42),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1.0, bgcolor="rgba(0,0,0,0)"),
        xaxis=dict(gridcolor="#1E293B"),
        yaxis=dict(title="Revenue (₹ Crore)", gridcolor="#1E293B", range=[0, 95000]),
        yaxis2=dict(title="EBITDA Margin (%)", overlaying="y", side="right", range=[0, 18], showgrid=False),
    )
    return fig


def chart_tm_plant_solar(plants_df: pd.DataFrame) -> Any:
    """Bar chart of verified rooftop solar PV capacity (MWp) at disclosed TML plants."""
    disclosed = plants_df.dropna(subset=["rooftop_solar_mwp"]).sort_values("rooftop_solar_mwp", ascending=True)
    fig = go.Figure(
        go.Bar(
            x=disclosed["rooftop_solar_mwp"],
            y=disclosed["site_name"],
            orientation="h",
            marker_color="#10B981",
            text=[f"{v:.1f} MWp" for v in disclosed["rooftop_solar_mwp"]],
            textposition="outside",
        )
    )
    _style_chart(fig, "Disclosed On-Site Rooftop Solar PV Capacity (FY26)", "Capacity (MWp)", height=320)
    fig.update_layout(xaxis=dict(range=[0, 23], gridcolor="#1E293B"), showlegend=False)
    return fig


def chart_tm_quarterly_wholesales(sources: dict[str, Any]) -> Any:
    """Stacked bar chart of Q2 FY26, Q1 FY27, and Q2 FY27 segment wholesales."""
    rows = sources.get("historical_series", {}).get("quarterly_wholesales_q2_fy27", {}).get("rows", [])
    df = pd.DataFrame(rows)
    fig = go.Figure()
    if not df.empty:
        segments = [
            ("scv_pu", "SCV & Pickups", "#22D3EE"),
            ("hcv", "HCV", "#0EA5E9"),
            ("ilmcv", "ILMCV", "#6366F1"),
            ("cv_passenger", "CV Passenger", "#F59E0B"),
            ("international_business", "International Business", "#10B981"),
        ]
        for col, label, color in segments:
            fig.add_trace(go.Bar(name=label, x=df["period"], y=df[col], marker_color=color))
    fig.update_layout(barmode="stack")
    return _style_chart(fig, "Recent Quarterly CV Wholesales Trajectory (Q2 FY26 – Q2 FY27)", "Units", height=320)
