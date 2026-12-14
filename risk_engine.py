"""Explainable rule-based production risk assessment and historical trend engine for IIPCS.

Distinction note:
    This engine implements a transparent, deterministic, rule-based operational risk
    scoring model with normalized severity curves and historical drift adjustments.
    It is NOT a probabilistic machine-learning predictor trained on real plant outcomes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class RiskThresholds:
    """Configurable thresholds and weights for normalized operational risk scoring."""

    # Warning thresholds (demonstration defaults)
    temp_warning_c: float = 80.0
    temp_baseline_c: float = 70.0
    temp_critical_span_c: float = 20.0  # 80 + 20 = 100°C reaches max severity

    downtime_warning_h: float = 2.0
    downtime_baseline_h: float = 0.5
    downtime_critical_span_h: float = 4.0  # 2 + 4 = 6h reaches max severity

    defect_warning_pct: float = 5.0
    defect_baseline_pct: float = 2.0
    defect_critical_span_pct: float = 6.0  # 5 + 6 = 11% reaches max severity

    inventory_warning_pct: float = 20.0
    inventory_baseline_pct: float = 40.0
    inventory_critical_span_pct: float = 18.0  # 20 - 18 = 2% reaches max severity

    worker_warning_pct: float = 80.0
    worker_baseline_pct: float = 90.0
    worker_critical_span_pct: float = 25.0  # 80 - 25 = 55% reaches max severity

    target_warning_pct: float = 85.0
    target_baseline_pct: float = 95.0
    target_critical_span_pct: float = 35.0  # 85 - 35 = 50% reaches max severity

    # Indicator weights (sum = 100)
    weight_temp: float = 20.0
    weight_downtime: float = 15.0
    weight_defect: float = 20.0
    weight_inventory: float = 15.0
    weight_worker: float = 10.0
    weight_maintenance: float = 10.0
    weight_target: float = 10.0

    # Trend sensitivity parameters
    trend_max_adjustment: float = 20.0
    trend_per_indicator_max: float = 4.0


@dataclass
class IndicatorAssessment:
    """Detailed breakdown for a single operational risk indicator."""

    key: str
    label: str
    value: Optional[float | str]
    unit: str
    threshold_desc: str
    weight: float
    normalized_severity: float  # 0.0 to 1.0
    weighted_points: float
    triggered: bool
    is_missing: bool = False
    explanation: str = ""


@dataclass
class TrendSignal:
    """Historical deterioration analysis for one operational metric."""

    key: str
    label: str
    recent_avg: float
    previous_avg: float
    delta: float
    unit: str
    worsening: bool
    trend_points: float
    summary: str


@dataclass
class LineRiskAssessment:
    """Complete risk evaluation for a single production line."""

    line_id: str
    line_name: str
    timestamp: str
    machine_status: str
    base_risk_score: float
    trend_adjustment: float
    final_risk_score: float
    risk_category: str
    triggered_warnings: list[str] = field(default_factory=list)
    worsening_trends: list[str] = field(default_factory=list)
    indicators: list[IndicatorAssessment] = field(default_factory=list)
    trends: list[TrendSignal] = field(default_factory=list)
    missing_indicators: list[str] = field(default_factory=list)
    raw_metrics: dict[str, Any] = field(default_factory=dict)


def classify_risk_score(score: float) -> str:
    """Map a 0-100 risk score to standard IIPCS operational risk categories."""
    if score >= 80.0:
        return "CRITICAL"
    if score >= 60.0:
        return "HIGH"
    if score >= 30.0:
        return "MEDIUM"
    return "LOW"


def _is_missing(val: Any) -> bool:
    if val is None:
        return True
    try:
        return bool(pd.isna(val))
    except (TypeError, ValueError):
        return False


def _score_upper_bound(
    value: Any,
    baseline: float,
    warning: float,
    critical_span: float,
) -> tuple[float, bool, bool]:
    """Normalize severity (0..1) when higher values indicate higher operational risk."""
    if _is_missing(value):
        return 0.0, False, True
    v = float(value)
    if v <= baseline:
        return 0.0, False, False
    if v <= warning:
        denom = max(1e-6, warning - baseline)
        sev = 0.35 * ((v - baseline) / denom)
        return float(np.clip(sev, 0.0, 0.35)), False, False
    denom = max(1e-6, critical_span)
    sev = 0.35 + 0.65 * ((v - warning) / denom)
    return float(np.clip(sev, 0.35, 1.0)), True, False


def _score_lower_bound(
    value: Any,
    baseline: float,
    warning: float,
    critical_span: float,
) -> tuple[float, bool, bool]:
    """Normalize severity (0..1) when lower values indicate higher operational risk."""
    if _is_missing(value):
        return 0.0, False, True
    v = float(value)
    if v >= baseline:
        return 0.0, False, False
    if v >= warning:
        denom = max(1e-6, baseline - warning)
        sev = 0.35 * ((baseline - v) / denom)
        return float(np.clip(sev, 0.0, 0.35)), False, False
    denom = max(1e-6, critical_span)
    sev = 0.35 + 0.65 * ((warning - v) / denom)
    return float(np.clip(sev, 0.35, 1.0)), True, False


def analyze_historical_trends(
    line_df: pd.DataFrame,
    thresholds: RiskThresholds = RiskThresholds(),
    recent_window: int = 3,
) -> tuple[list[TrendSignal], float]:
    """Compare recent observations against prior observations for deterioration signals.

    Evaluates:
      - Increasing machine temperature
      - Increasing downtime
      - Increasing defect rates
      - Decreasing inventory
      - Decreasing worker availability
    """
    if line_df is None or len(line_df) < 2:
        return [], 0.0

    ordered = line_df.sort_values("timestamp").reset_index(drop=True)
    n = len(ordered)
    split_idx = max(1, n - min(recent_window, max(1, n // 2)))
    prev_slice = ordered.iloc[max(0, split_idx - 12) : split_idx]
    recent_slice = ordered.iloc[split_idx:]

    if prev_slice.empty or recent_slice.empty:
        return [], 0.0

    trend_specs = [
        ("machine_temp_c", "Machine Temperature", "°C", "up", 1.5, 10.0),
        ("downtime_hours", "Machine Downtime", "h", "up", 0.3, 2.0),
        ("defect_rate_pct", "Defect Rate", "%", "up", 0.5, 3.5),
        ("inventory_pct", "Inventory Availability", "%", "down", 3.0, 25.0),
        ("worker_availability_pct", "Worker Availability", "%", "down", 2.5, 15.0),
    ]

    signals: list[TrendSignal] = []
    total_points = 0.0

    for col, label, unit, bad_dir, min_delta, full_delta in trend_specs:
        prev_vals = pd.to_numeric(prev_slice[col], errors="coerce").dropna()
        rec_vals = pd.to_numeric(recent_slice[col], errors="coerce").dropna()
        if prev_vals.empty or rec_vals.empty:
            continue

        prev_avg = float(prev_vals.mean())
        rec_avg = float(rec_vals.mean())
        delta = rec_avg - prev_avg

        if bad_dir == "up":
            worsening = delta >= min_delta
            magnitude = max(0.0, delta) / max(1e-6, full_delta)
            direction_word = "increased"
        else:
            worsening = delta <= -min_delta
            magnitude = max(0.0, -delta) / max(1e-6, full_delta)
            direction_word = "decreased"

        pts = (
            float(np.clip(magnitude, 0.25, 1.0) * thresholds.trend_per_indicator_max)
            if worsening
            else 0.0
        )
        total_points += pts

        if worsening:
            summary = (
                f"{label} {direction_word} from {prev_avg:.1f}{unit} to {rec_avg:.1f}{unit} "
                f"({delta:+.1f}{unit})"
            )
        else:
            summary = f"{label} stable ({prev_avg:.1f}{unit} -> {rec_avg:.1f}{unit})"

        signals.append(
            TrendSignal(
                key=col,
                label=label,
                recent_avg=round(rec_avg, 2),
                previous_avg=round(prev_avg, 2),
                delta=round(delta, 2),
                unit=unit,
                worsening=worsening,
                trend_points=round(pts, 2),
                summary=summary,
            )
        )

    capped_adjustment = float(min(thresholds.trend_max_adjustment, total_points))
    return signals, round(capped_adjustment, 1)


def evaluate_snapshot(
    snapshot: dict[str, Any],
    history_df: Optional[pd.DataFrame] = None,
    thresholds: RiskThresholds = RiskThresholds(),
) -> LineRiskAssessment:
    """Evaluate normalized risk score, category, warnings, and trend adjustments for a line snapshot."""
    line_id = str(snapshot.get("line_id", "Line ??"))
    line_name = str(snapshot.get("line_name", "Manufacturing Line"))
    ts_val = snapshot.get("timestamp", "")
    timestamp = str(ts_val)
    machine_status = str(snapshot.get("machine_status", "Unknown"))

    # Compute target achievement safely
    output_val = snapshot.get("production_output")
    target_val = snapshot.get("production_target")
    if _is_missing(output_val) or _is_missing(target_val) or float(target_val) <= 0:
        target_ach_pct: Optional[float] = None
    else:
        target_ach_pct = (float(output_val) / float(target_val)) * 100.0

    # Evaluate each indicator
    indicators: list[IndicatorAssessment] = []

    temp_val = snapshot.get("machine_temp_c")
    sev, trig, miss = _score_upper_bound(
        temp_val,
        thresholds.temp_baseline_c,
        thresholds.temp_warning_c,
        thresholds.temp_critical_span_c,
    )
    indicators.append(
        IndicatorAssessment(
            key="machine_temp_c",
            label="Machine Temperature",
            value=None if miss else round(float(temp_val), 1),
            unit="°C",
            threshold_desc=f"> {thresholds.temp_warning_c:.0f}°C",
            weight=thresholds.weight_temp,
            normalized_severity=round(sev, 3),
            weighted_points=round(sev * thresholds.weight_temp, 2),
            triggered=trig,
            is_missing=miss,
            explanation=(
                "Missing temperature reading."
                if miss
                else (
                    f"Temperature at {float(temp_val):.1f}°C exceeds {thresholds.temp_warning_c:.0f}°C limit."
                    if trig
                    else f"Temperature at {float(temp_val):.1f}°C is within safe limit."
                )
            ),
        )
    )

    down_val = snapshot.get("downtime_hours")
    sev, trig, miss = _score_upper_bound(
        down_val,
        thresholds.downtime_baseline_h,
        thresholds.downtime_warning_h,
        thresholds.downtime_critical_span_h,
    )
    indicators.append(
        IndicatorAssessment(
            key="downtime_hours",
            label="Machine Downtime",
            value=None if miss else round(float(down_val), 2),
            unit="h",
            threshold_desc=f"> {thresholds.downtime_warning_h:.1f}h",
            weight=thresholds.weight_downtime,
            normalized_severity=round(sev, 3),
            weighted_points=round(sev * thresholds.weight_downtime, 2),
            triggered=trig,
            is_missing=miss,
            explanation=(
                "Missing downtime record."
                if miss
                else (
                    f"Downtime of {float(down_val):.2f}h exceeds {thresholds.downtime_warning_h:.1f}h limit."
                    if trig
                    else f"Downtime at {float(down_val):.2f}h is within acceptable tolerance."
                )
            ),
        )
    )

    def_val = snapshot.get("defect_rate_pct")
    sev, trig, miss = _score_upper_bound(
        def_val,
        thresholds.defect_baseline_pct,
        thresholds.defect_warning_pct,
        thresholds.defect_critical_span_pct,
    )
    indicators.append(
        IndicatorAssessment(
            key="defect_rate_pct",
            label="Defect Rate",
            value=None if miss else round(float(def_val), 2),
            unit="%",
            threshold_desc=f"> {thresholds.defect_warning_pct:.1f}%",
            weight=thresholds.weight_defect,
            normalized_severity=round(sev, 3),
            weighted_points=round(sev * thresholds.weight_defect, 2),
            triggered=trig,
            is_missing=miss,
            explanation=(
                "Missing defect rate inspection."
                if miss
                else (
                    f"Defect rate of {float(def_val):.2f}% exceeds {thresholds.defect_warning_pct:.1f}% limit."
                    if trig
                    else f"Defect rate at {float(def_val):.2f}% is within quality target."
                )
            ),
        )
    )

    inv_val = snapshot.get("inventory_pct")
    sev, trig, miss = _score_lower_bound(
        inv_val,
        thresholds.inventory_baseline_pct,
        thresholds.inventory_warning_pct,
        thresholds.inventory_critical_span_pct,
    )
    indicators.append(
        IndicatorAssessment(
            key="inventory_pct",
            label="Inventory Availability",
            value=None if miss else round(float(inv_val), 1),
            unit="%",
            threshold_desc=f"< {thresholds.inventory_warning_pct:.0f}%",
            weight=thresholds.weight_inventory,
            normalized_severity=round(sev, 3),
            weighted_points=round(sev * thresholds.weight_inventory, 2),
            triggered=trig,
            is_missing=miss,
            explanation=(
                "Missing inventory telemetry."
                if miss
                else (
                    f"Material inventory at {float(inv_val):.1f}% is below {thresholds.inventory_warning_pct:.0f}% buffer."
                    if trig
                    else f"Material inventory at {float(inv_val):.1f}% is adequate."
                )
            ),
        )
    )

    work_val = snapshot.get("worker_availability_pct")
    sev, trig, miss = _score_lower_bound(
        work_val,
        thresholds.worker_baseline_pct,
        thresholds.worker_warning_pct,
        thresholds.worker_critical_span_pct,
    )
    indicators.append(
        IndicatorAssessment(
            key="worker_availability_pct",
            label="Worker Availability",
            value=None if miss else round(float(work_val), 1),
            unit="%",
            threshold_desc=f"< {thresholds.worker_warning_pct:.0f}%",
            weight=thresholds.weight_worker,
            normalized_severity=round(sev, 3),
            weighted_points=round(sev * thresholds.weight_worker, 2),
            triggered=trig,
            is_missing=miss,
            explanation=(
                "Missing shift staffing data."
                if miss
                else (
                    f"Worker availability at {float(work_val):.1f}% is below {thresholds.worker_warning_pct:.0f}% staffing floor."
                    if trig
                    else f"Worker availability at {float(work_val):.1f}% meets staffing requirement."
                )
            ),
        )
    )

    maint_val = snapshot.get("maintenance_overdue")
    maint_missing = _is_missing(maint_val)
    maint_overdue = (not maint_missing) and str(maint_val).strip().lower() in {"yes", "y", "true", "1"}
    maint_sev = 1.0 if maint_overdue else 0.0
    indicators.append(
        IndicatorAssessment(
            key="maintenance_overdue",
            label="Maintenance Overdue",
            value=None if maint_missing else ("Yes" if maint_overdue else "No"),
            unit="",
            threshold_desc="Yes",
            weight=thresholds.weight_maintenance,
            normalized_severity=maint_sev,
            weighted_points=round(maint_sev * thresholds.weight_maintenance, 2),
            triggered=maint_overdue,
            is_missing=maint_missing,
            explanation=(
                "Missing maintenance schedule flag."
                if maint_missing
                else (
                    "Scheduled preventive maintenance is overdue."
                    if maint_overdue
                    else "Preventive maintenance is up to date."
                )
            ),
        )
    )

    sev, trig, miss = _score_lower_bound(
        target_ach_pct,
        thresholds.target_baseline_pct,
        thresholds.target_warning_pct,
        thresholds.target_critical_span_pct,
    )
    indicators.append(
        IndicatorAssessment(
            key="target_achievement_pct",
            label="Production Target Achievement",
            value=None if miss else round(float(target_ach_pct), 1),
            unit="%",
            threshold_desc=f"< {thresholds.target_warning_pct:.0f}%",
            weight=thresholds.weight_target,
            normalized_severity=round(sev, 3),
            weighted_points=round(sev * thresholds.weight_target, 2),
            triggered=trig,
            is_missing=miss,
            explanation=(
                "Missing output or target values."
                if miss
                else (
                    f"Target achievement at {float(target_ach_pct):.1f}% is below {thresholds.target_warning_pct:.0f}% threshold."
                    if trig
                    else f"Target achievement at {float(target_ach_pct):.1f}% is on track."
                )
            ),
        )
    )

    observed_weight = sum(ind.weight for ind in indicators if not ind.is_missing)
    raw_points = sum(ind.weighted_points for ind in indicators if not ind.is_missing)
    if observed_weight > 0:
        base_score = float(np.clip((raw_points / observed_weight) * 100.0, 0.0, 100.0))
    else:
        base_score = 0.0

    trends, trend_adj = (
        analyze_historical_trends(history_df, thresholds=thresholds)
        if history_df is not None and not history_df.empty
        else ([], 0.0)
    )

    final_score = float(np.clip(base_score + trend_adj, 0.0, 100.0))
    risk_category = classify_risk_score(final_score)

    triggered_warnings = [ind.label for ind in indicators if ind.triggered]
    worsening_trends = [t.label for t in trends if t.worsening]
    missing_indicators = [ind.label for ind in indicators if ind.is_missing]

    raw_metrics = {
        "machine_temp_c": None if _is_missing(temp_val) else round(float(temp_val), 1),
        "downtime_hours": None if _is_missing(down_val) else round(float(down_val), 2),
        "defect_rate_pct": None if _is_missing(def_val) else round(float(def_val), 2),
        "inventory_pct": None if _is_missing(inv_val) else round(float(inv_val), 1),
        "worker_availability_pct": None if _is_missing(work_val) else round(float(work_val), 1),
        "maintenance_overdue": "Unknown" if maint_missing else ("Yes" if maint_overdue else "No"),
        "production_output": None if _is_missing(output_val) else float(output_val),
        "production_target": None if _is_missing(target_val) else float(target_val),
        "target_achievement_pct": None if target_ach_pct is None else round(float(target_ach_pct), 1),
        "issue_notes": str(snapshot.get("issue_notes", "")),
    }

    return LineRiskAssessment(
        line_id=line_id,
        line_name=line_name,
        timestamp=timestamp,
        machine_status=machine_status,
        base_risk_score=round(base_score, 1),
        trend_adjustment=round(trend_adj, 1),
        final_risk_score=round(final_score, 1),
        risk_category=risk_category,
        triggered_warnings=triggered_warnings,
        worsening_trends=worsening_trends,
        indicators=indicators,
        trends=trends,
        missing_indicators=missing_indicators,
        raw_metrics=raw_metrics,
    )


def evaluate_all_lines(
    df: pd.DataFrame,
    thresholds: RiskThresholds = RiskThresholds(),
) -> list[LineRiskAssessment]:
    """Evaluate the latest operational state and historical trend for every line in df."""
    if df is None or df.empty:
        return []

    assessments: list[LineRiskAssessment] = []
    for line_id, line_df in df.groupby("line_id", sort=True):
        ordered = line_df.sort_values("timestamp").reset_index(drop=True)
        latest_row = ordered.iloc[-1].to_dict()
        assessment = evaluate_snapshot(latest_row, history_df=ordered, thresholds=thresholds)
        assessments.append(assessment)

    return assessments


def compute_risk_history(
    df: pd.DataFrame,
    thresholds: RiskThresholds = RiskThresholds(),
) -> pd.DataFrame:
    """Compute time-series risk scores per line across all historical timestamps."""
    if df is None or df.empty:
        return pd.DataFrame(
            columns=["timestamp", "line_id", "base_risk_score", "trend_adjustment", "final_risk_score", "risk_category"]
        )

    records: list[dict[str, Any]] = []
    for line_id, line_df in df.groupby("line_id", sort=True):
        ordered = line_df.sort_values("timestamp").reset_index(drop=True)
        for idx in range(len(ordered)):
            prefix = ordered.iloc[: idx + 1]
            row_dict = ordered.iloc[idx].to_dict()
            res = evaluate_snapshot(row_dict, history_df=prefix, thresholds=thresholds)
            records.append(
                {
                    "timestamp": ordered.iloc[idx]["timestamp"],
                    "line_id": str(line_id),
                    "base_risk_score": res.base_risk_score,
                    "trend_adjustment": res.trend_adjustment,
                    "final_risk_score": res.final_risk_score,
                    "risk_category": res.risk_category,
                }
            )

    return pd.DataFrame(records).sort_values(["timestamp", "line_id"]).reset_index(drop=True)
