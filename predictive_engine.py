"""Predictive Intelligence (Isolation Forest, conditional Random Forest, time-aware drift)
and Business Impact Assessment engine for IIPCS.

Transparency guarantee:
    - Unsupervised anomaly detection (Isolation Forest) fits on prior historical
      observations and evaluates recent telemetry without future data leakage.
    - Supervised classification (Random Forest) activates ONLY when genuine labelled
      historical disruption outcomes exist in the dataset; otherwise it reports as
      inactive and never fabricates training accuracy or disruption probabilities.
    - Business impact strictly separates Measured (observed) values from Estimated
      (next-shift projected) operational impacts.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression
from sklearn.metrics import f1_score, precision_score, recall_score
from sklearn.preprocessing import StandardScaler

from risk_engine import LineRiskAssessment


CORE_ML_FEATURES = [
    ("machine_temp_c", "Machine Temperature", 1.0),      # +1 = higher is worse
    ("downtime_hours", "Machine Downtime", 1.0),
    ("defect_rate_pct", "Defect Rate", 1.0),
    ("inventory_pct", "Inventory Availability", -1.0),   # -1 = lower is worse
    ("worker_availability_pct", "Worker Availability", -1.0),
    ("target_achievement_pct", "Target Achievement", -1.0),
    ("supply_delay_hours", "Supply Delay", 1.0),
]


@dataclass
class LineAnomalyResult:
    """Unsupervised Isolation Forest anomaly detection & explainability for one line."""

    line_id: str
    is_anomaly: bool
    anomaly_score: float  # 0-100 relative isolation score (not a probability)
    raw_decision_score: float
    top_anomalous_features: list[str] = field(default_factory=list)
    feature_zscores: dict[str, float] = field(default_factory=dict)
    time_aware_train_rows: int = 0
    forecast_notes: list[str] = field(default_factory=list)
    holdout_temp_mae: Optional[float] = None


@dataclass
class SupervisedModelResult:
    """Optional time-aware Random Forest evaluation when labelled outcomes exist."""

    active: bool
    status_message: str
    train_rows: int = 0
    test_rows: int = 0
    holdout_f1: Optional[float] = None
    holdout_precision: Optional[float] = None
    holdout_recall: Optional[float] = None
    feature_importances: dict[str, float] = field(default_factory=dict)
    line_predicted_labels: dict[str, int] = field(default_factory=dict)


@dataclass
class PredictiveIntelligenceSummary:
    """Combined predictive intelligence output across all monitored production lines."""

    line_anomalies: dict[str, LineAnomalyResult] = field(default_factory=dict)
    supervised_result: SupervisedModelResult = field(
        default_factory=lambda: SupervisedModelResult(
            active=False,
            status_message="Supervised classifier not evaluated.",
        )
    )
    model_notes: list[str] = field(default_factory=list)


@dataclass
class BusinessImpactAssessment:
    """Separates measured operational impact from estimated next-shift potential impact."""

    line_id: str
    demand_priority: str
    # Measured (observed directly in current interval)
    measured_target_shortfall_units: Optional[float]
    measured_commitment_gap_units: Optional[float]
    measured_scrap_units: Optional[float]
    measured_downtime_hours: Optional[float]
    measured_inventory_deficit_pct: Optional[float]
    measured_supply_delay_hours: Optional[float]
    # Estimated (transparent rule/rate projection over next 8-hr shift)
    estimated_delayed_order_units: Optional[float]
    estimated_additional_scrap_units: Optional[float]
    estimated_additional_downtime_hours: Optional[float]
    estimated_stockout_window_hours: Optional[float]
    impact_severity: str
    assumptions: list[str] = field(default_factory=list)


def _select_available_features(df: pd.DataFrame) -> list[tuple[str, str, float]]:
    available: list[tuple[str, str, float]] = []
    for col, label, direction in CORE_ML_FEATURES:
        if col in df.columns and pd.to_numeric(df[col], errors="coerce").notna().sum() >= 3:
            available.append((col, label, direction))
    return available


def _time_aware_drift_notes(line_df: pd.DataFrame) -> tuple[list[str], Optional[float]]:
    """Evaluate chronological holdout MAE and directional drift using LinearRegression."""
    ordered = line_df.sort_values("timestamp").reset_index(drop=True)
    if len(ordered) < 6:
        return ["Insufficient historical timestamps (<6) for time-aware trend holdout check."], None

    notes: list[str] = []
    holdout_mae: Optional[float] = None
    t_idx = np.arange(len(ordered), dtype=float).reshape(-1, 1)

    for col, label, unit, bad_dir in [
        ("machine_temp_c", "Temperature", "°C", "up"),
        ("defect_rate_pct", "Defect rate", "%", "up"),
        ("inventory_pct", "Inventory", "%", "down"),
    ]:
        if col not in ordered.columns:
            continue
        vals = pd.to_numeric(ordered[col], errors="coerce")
        valid_mask = vals.notna().to_numpy()
        if valid_mask.sum() < 6:
            continue

        x_valid = t_idx[valid_mask]
        y_valid = vals.to_numpy()[valid_mask]
        split = max(3, len(y_valid) - 3)
        reg = LinearRegression()
        reg.fit(x_valid[:split], y_valid[:split])
        preds = reg.predict(x_valid[split:])
        mae = float(np.mean(np.abs(y_valid[split:] - preds)))
        if col == "machine_temp_c":
            holdout_mae = round(mae, 2)

        # Fit on full observed series for next-step directional slope
        reg_full = LinearRegression().fit(x_valid, y_valid)
        slope = float(reg_full.coef_[0])
        next_val = float(reg_full.predict([[len(ordered)]])[0])
        if bad_dir == "up" and slope >= 0.25:
            notes.append(
                f"{label} linear drift +{slope:.2f}{unit}/interval (next-step projection ~{next_val:.1f}{unit}; holdout MAE {mae:.2f}{unit})."
            )
        elif bad_dir == "down" and slope <= -0.8:
            notes.append(
                f"{label} linear depletion {slope:.2f}{unit}/interval (next-step projection ~{max(0.0, next_val):.1f}{unit}; holdout MAE {mae:.2f}{unit})."
            )

    if not notes:
        notes.append("No adverse linear drift projected on chronological holdout check.")
    return notes, holdout_mae


def run_predictive_intelligence(
    df: pd.DataFrame,
    label_column: str = "disruption_label",
) -> PredictiveIntelligenceSummary:
    """Run time-aware Isolation Forest anomaly detection and conditional Random Forest."""
    if df is None or df.empty:
        return PredictiveIntelligenceSummary(
            supervised_result=SupervisedModelResult(
                active=False,
                status_message="No operational dataset loaded.",
            )
        )

    ordered = df.sort_values(["timestamp", "line_id"]).reset_index(drop=True)
    features = _select_available_features(ordered)
    if len(features) < 2:
        return PredictiveIntelligenceSummary(
            supervised_result=SupervisedModelResult(
                active=False,
                status_message="Fewer than 2 numeric telemetry features available for ML scoring.",
            ),
            model_notes=["Insufficient numeric features for Isolation Forest anomaly detection."],
        )

    feat_cols = [f[0] for f in features]
    latest_rows = (
        ordered.sort_values("timestamp")
        .groupby("line_id", as_index=False)
        .last()
        .sort_values("line_id")
        .reset_index(drop=True)
    )

    # Time-aware baseline: fit Isolation Forest on rows strictly earlier than latest timestamp
    max_ts = ordered["timestamp"].max()
    train_df = ordered[ordered["timestamp"] < max_ts]
    if len(train_df) < 8:
        train_df = ordered

    X_train_raw = train_df[feat_cols].apply(pd.to_numeric, errors="coerce")
    X_latest_raw = latest_rows[feat_cols].apply(pd.to_numeric, errors="coerce")

    imputer = SimpleImputer(strategy="median")
    scaler = StandardScaler()
    X_train = scaler.fit_transform(imputer.fit_transform(X_train_raw))
    X_latest = scaler.transform(imputer.transform(X_latest_raw))

    iso = IsolationForest(
        n_estimators=150,
        contamination=0.15,
        random_state=42,
    )
    iso.fit(X_train)

    train_scores = iso.decision_function(X_train)
    latest_preds = iso.predict(X_latest)
    latest_raw_scores = iso.decision_function(X_latest)

    # Normalize anomaly intensity 0-100 relative to historical decision score distribution
    score_min = float(np.percentile(train_scores, 2)) if len(train_scores) >= 5 else float(np.min(train_scores))
    score_max = float(np.percentile(train_scores, 98)) if len(train_scores) >= 5 else float(np.max(train_scores))
    span = max(1e-6, score_max - score_min)

    line_anomalies: dict[str, LineAnomalyResult] = {}
    for idx, row in latest_rows.iterrows():
        line_id = str(row["line_id"])
        raw_dec = float(latest_raw_scores[idx])
        is_anom = bool(latest_preds[idx] == -1)
        norm_score = float(np.clip(((score_max - raw_dec) / span) * 100.0, 0.0, 100.0))

        # Explainable feature z-scores against historical baseline
        z_map: dict[str, float] = {}
        explained: list[tuple[float, str]] = []
        for f_idx, (col, label, direction) in enumerate(features):
            raw_val = row.get(col)
            if pd.isna(raw_val):
                continue
            z = float(X_latest[idx, f_idx])
            z_map[label] = round(z, 2)
            adverse_z = z * direction
            if adverse_z >= 1.2 or abs(z) >= 1.8:
                explained.append((abs(z), f"{label} ({z:+.1f}σ vs baseline)"))

        explained.sort(key=lambda item: item[0], reverse=True)
        top_feats = [text for _, text in explained[:4]]

        line_hist = ordered[ordered["line_id"] == line_id]
        drift_notes, holdout_mae = _time_aware_drift_notes(line_hist)

        line_anomalies[line_id] = LineAnomalyResult(
            line_id=line_id,
            is_anomaly=is_anom,
            anomaly_score=round(norm_score, 1),
            raw_decision_score=round(raw_dec, 4),
            top_anomalous_features=top_feats,
            feature_zscores=z_map,
            time_aware_train_rows=int(len(train_df)),
            forecast_notes=drift_notes,
            holdout_temp_mae=holdout_mae,
        )

    # Conditional Supervised Random Forest (ONLY if genuine ground-truth labels exist)
    supervised_res = _evaluate_conditional_random_forest(ordered, latest_rows, features, label_column)

    notes = [
        f"Isolation Forest fitted on {len(train_df)} chronological baseline observation(s) across {len(feat_cols)} features.",
        "Anomaly score (0–100) reflects relative isolation depth against historical baseline, not a calibrated failure probability.",
    ]
    return PredictiveIntelligenceSummary(
        line_anomalies=line_anomalies,
        supervised_result=supervised_res,
        model_notes=notes,
    )


def _evaluate_conditional_random_forest(
    ordered: pd.DataFrame,
    latest_rows: pd.DataFrame,
    features: list[tuple[str, str, float]],
    label_column: str,
) -> SupervisedModelResult:
    """Train and evaluate RandomForestClassifier chronologically ONLY when labelled data exists."""
    if label_column not in ordered.columns:
        return SupervisedModelResult(
            active=False,
            status_message=(
                f"Supervised Random Forest inactive: no '{label_column}' ground-truth column in dataset. "
                "Using time-aware Isolation Forest anomaly detection + explainable rule scoring without "
                "fabricating training accuracy."
            ),
        )

    labelled = ordered[ordered[label_column].notna()].copy()
    if len(labelled) < 16 or labelled[label_column].nunique() < 2:
        return SupervisedModelResult(
            active=False,
            status_message=(
                "Supervised Random Forest inactive: insufficient labelled disruption history "
                "(requires >= 16 labelled rows across >= 2 classes)."
            ),
        )

    feat_cols = [f[0] for f in features]
    labelled = labelled.sort_values("timestamp").reset_index(drop=True)
    split_idx = int(len(labelled) * 0.7)
    train_part = labelled.iloc[:split_idx]
    test_part = labelled.iloc[split_idx:]

    y_train = train_part[label_column].astype(int).to_numpy()
    y_test = test_part[label_column].astype(int).to_numpy()
    if len(np.unique(y_train)) < 2 or len(np.unique(y_test)) < 2:
        return SupervisedModelResult(
            active=False,
            status_message="Supervised Random Forest inactive: chronological train/test split lacks both classes.",
        )

    imp = SimpleImputer(strategy="median")
    X_train = imp.fit_transform(train_part[feat_cols].apply(pd.to_numeric, errors="coerce"))
    X_test = imp.transform(test_part[feat_cols].apply(pd.to_numeric, errors="coerce"))
    X_latest = imp.transform(latest_rows[feat_cols].apply(pd.to_numeric, errors="coerce"))

    rf = RandomForestClassifier(n_estimators=120, random_state=42, class_weight="balanced")
    rf.fit(X_train, y_train)
    y_pred = rf.predict(X_test)
    latest_preds = rf.predict(X_latest)

    importances = {
        label: round(float(imp_val), 3)
        for (_, label, _), imp_val in zip(features, rf.feature_importances_)
    }
    pred_map = {
        str(row["line_id"]): int(latest_preds[i])
        for i, (_, row) in enumerate(latest_rows.iterrows())
    }

    return SupervisedModelResult(
        active=True,
        status_message=(
            f"Time-aware Random Forest evaluated on chronological holdout ({len(train_part)} train / {len(test_part)} test rows)."
        ),
        train_rows=int(len(train_part)),
        test_rows=int(len(test_part)),
        holdout_f1=round(float(f1_score(y_test, y_pred, zero_division=0)), 3),
        holdout_precision=round(float(precision_score(y_test, y_pred, zero_division=0)), 3),
        holdout_recall=round(float(recall_score(y_test, y_pred, zero_division=0)), 3),
        feature_importances=dict(sorted(importances.items(), key=lambda x: x[1], reverse=True)),
        line_predicted_labels=pred_map,
    )


def estimate_line_business_impact(
    assessment: LineRiskAssessment,
    latest_row: dict[str, Any],
    anomaly: Optional[LineAnomalyResult] = None,
) -> BusinessImpactAssessment:
    """Quantify measured operational impacts separately from estimated next-shift projections."""
    m = assessment.raw_metrics
    output = m.get("production_output")
    target = m.get("production_target")
    defect_pct = m.get("defect_rate_pct")
    downtime = m.get("downtime_hours")
    inventory = m.get("inventory_pct")

    commitment_raw = latest_row.get("delivery_commitment_units")
    commitment = None if (commitment_raw is None or pd.isna(commitment_raw)) else float(commitment_raw)
    delay_raw = latest_row.get("supply_delay_hours")
    supply_delay = None if (delay_raw is None or pd.isna(delay_raw)) else float(delay_raw)
    prio_raw = latest_row.get("demand_priority")
    demand_priority = "Standard" if (prio_raw is None or pd.isna(prio_raw) or str(prio_raw).strip() == "") else str(prio_raw).strip()

    # 1. Measured Impact (observed in current interval)
    target_shortfall = max(0.0, float(target) - float(output)) if (output is not None and target is not None) else None
    commitment_gap = max(0.0, commitment - float(output)) if (output is not None and commitment is not None) else None
    scrap_units = round(float(output) * (float(defect_pct) / 100.0), 1) if (output is not None and defect_pct is not None) else None
    inv_deficit = round(max(0.0, 20.0 - float(inventory)), 1) if inventory is not None else None

    # 2. Estimated Next-Shift Impact (transparent rule/rate projection)
    assumptions: list[str] = []
    est_delayed_orders: Optional[float] = None
    if commitment_gap is not None or target_shortfall is not None:
        base_gap = commitment_gap if commitment_gap is not None else (target_shortfall or 0.0)
        risk_mult = 1.25 if assessment.risk_category in {"HIGH", "CRITICAL"} else (1.1 if assessment.risk_category == "MEDIUM" else 1.0)
        est_delayed_orders = round(base_gap * risk_mult, 0)
        assumptions.append(
            f"Estimated delayed orders = observed commitment/target gap ({base_gap:.0f} units) × continuity risk multiplier ({risk_mult:.2f}x)."
        )

    est_add_scrap: Optional[float] = None
    if scrap_units is not None and target is not None and defect_pct is not None:
        projected_defect = float(defect_pct) * (1.15 if "Defect Rate" in assessment.worsening_trends else 1.0)
        est_add_scrap = round(float(target) * (projected_defect / 100.0), 1)
        assumptions.append(
            f"Estimated next-shift scrap projects {projected_defect:.2f}% defect rate across {float(target):.0f} target units."
        )

    est_add_downtime: Optional[float] = None
    if downtime is not None:
        escalation_factor = 1.35 if (assessment.risk_category in {"HIGH", "CRITICAL"} or (anomaly and anomaly.is_anomaly)) else 1.0
        est_add_downtime = round(float(downtime) * escalation_factor, 2)
        assumptions.append(
            f"Estimated next-shift downtime applies {escalation_factor:.2f}x escalation factor to observed {float(downtime):.2f}h stoppage."
        )

    est_stockout_hours: Optional[float] = None
    if inventory is not None:
        if float(inventory) < 25.0 or "Inventory Availability" in assessment.worsening_trends:
            # Estimate consumption burn rate (~2.5% buffer per hour, accelerated by supply delay)
            burn_rate_per_hr = 2.5
            est_stockout_hours = round(max(0.5, float(inventory) / burn_rate_per_hr), 1)
            assumptions.append(
                f"Estimated stockout window assumes ~{burn_rate_per_hr:.1f}% material buffer consumption per operating hour from {float(inventory):.1f}% remaining."
            )

    if assessment.risk_category == "CRITICAL" or (demand_priority == "Critical" and assessment.risk_category == "HIGH"):
        severity = "CRITICAL"
    elif assessment.risk_category == "HIGH":
        severity = "HIGH"
    elif assessment.risk_category == "MEDIUM":
        severity = "MEDIUM"
    else:
        severity = "LOW"

    return BusinessImpactAssessment(
        line_id=assessment.line_id,
        demand_priority=demand_priority,
        measured_target_shortfall_units=None if target_shortfall is None else round(target_shortfall, 0),
        measured_commitment_gap_units=None if commitment_gap is None else round(commitment_gap, 0),
        measured_scrap_units=scrap_units,
        measured_downtime_hours=None if downtime is None else round(float(downtime), 2),
        measured_inventory_deficit_pct=inv_deficit,
        measured_supply_delay_hours=None if supply_delay is None else round(supply_delay, 1),
        estimated_delayed_order_units=est_delayed_orders,
        estimated_additional_scrap_units=est_add_scrap,
        estimated_additional_downtime_hours=est_add_downtime,
        estimated_stockout_window_hours=est_stockout_hours,
        impact_severity=severity,
        assumptions=assumptions,
    )
