"""Automated unit tests for IIPCS risk engine, continuity agent, and data manager."""

from __future__ import annotations

import io
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from data_generator import EXTENDED_OPERATIONAL_COLUMNS, generate_synthetic_production_data
from data_manager import load_uploaded_csv, validate_and_clean_dataframe
from predictive_engine import estimate_line_business_impact, run_predictive_intelligence
from production_agent import generate_alerts_from_assessments, run_production_continuity_agent
from risk_engine import (
    classify_risk_score,
    compute_risk_history,
    evaluate_all_lines,
    evaluate_snapshot,
)
from tata_motors_intelligence import (
    load_tata_motors_metrics,
    load_tata_motors_plants,
    load_tata_motors_sources,
    map_authorized_machine_log,
    suggest_column_mapping,
)


def test_healthy_operational_data() -> None:
    healthy = {
        "line_id": "Line 01",
        "line_name": "Stamping",
        "timestamp": "2026-12-14 12:00:00",
        "machine_status": "Running",
        "machine_temp_c": 66.0,
        "downtime_hours": 0.2,
        "defect_rate_pct": 1.2,
        "inventory_pct": 85.0,
        "worker_availability_pct": 96.0,
        "maintenance_overdue": "No",
        "production_output": 990,
        "production_target": 1000,
    }
    res = evaluate_snapshot(healthy)
    assert res.final_risk_score < 30.0
    assert res.risk_category == "LOW"
    assert res.triggered_warnings == []


def test_high_risk_operational_data() -> None:
    high_risk = {
        "line_id": "Line 02",
        "line_name": "CNC Machining",
        "timestamp": "2026-12-14 12:00:00",
        "machine_status": "Degraded",
        "machine_temp_c": 88.0,
        "downtime_hours": 3.2,
        "defect_rate_pct": 7.5,
        "inventory_pct": 14.0,
        "worker_availability_pct": 75.0,
        "maintenance_overdue": "Yes",
        "production_output": 770,
        "production_target": 1000,
    }
    res = evaluate_snapshot(high_risk)
    assert 60.0 <= res.final_risk_score < 80.0
    assert res.risk_category == "HIGH"
    assert "Machine Temperature" in res.triggered_warnings
    assert "Defect Rate" in res.triggered_warnings
    assert "Inventory Availability" in res.triggered_warnings


def test_critical_operational_data() -> None:
    critical = {
        "line_id": "Line 02",
        "line_name": "CNC Machining",
        "timestamp": "2026-12-14 12:00:00",
        "machine_status": "Stopped",
        "machine_temp_c": 102.0,
        "downtime_hours": 6.0,
        "defect_rate_pct": 12.0,
        "inventory_pct": 2.0,
        "worker_availability_pct": 52.0,
        "maintenance_overdue": "Yes",
        "production_output": 450,
        "production_target": 1000,
    }
    res = evaluate_snapshot(critical)
    assert 80.0 <= res.final_risk_score <= 100.0
    assert res.risk_category == "CRITICAL"


def test_missing_input_values_handled_gracefully() -> None:
    partial = {
        "line_id": "Line 99",
        "line_name": "Test Line",
        "timestamp": "2026-12-14 12:00:00",
        "machine_status": "Running",
        "machine_temp_c": np.nan,
        "downtime_hours": None,
        "defect_rate_pct": 8.0,
        "inventory_pct": 10.0,
        "worker_availability_pct": None,
        "maintenance_overdue": "No",
        "production_output": None,
        "production_target": 1000,
    }
    res = evaluate_snapshot(partial)
    assert 0.0 <= res.final_risk_score <= 100.0
    assert "Machine Temperature" in res.missing_indicators
    assert "Machine Downtime" in res.missing_indicators
    assert "Defect Rate" in res.triggered_warnings


def test_worsening_historical_trends_increase_risk() -> None:
    df = generate_synthetic_production_data(num_intervals=24, seed=42)
    line2_df = df[df["line_id"] == "Line 02"].sort_values("timestamp")
    latest = line2_df.iloc[-1].to_dict()

    without_history = evaluate_snapshot(latest, history_df=None)
    with_history = evaluate_snapshot(latest, history_df=line2_df)

    assert with_history.trend_adjustment > 0.0
    assert with_history.final_risk_score > without_history.final_risk_score
    assert len(with_history.worsening_trends) >= 3
    assert with_history.final_risk_score <= 100.0


def test_scenario_changes_and_recovery() -> None:
    df = generate_synthetic_production_data(num_intervals=24, seed=42)
    assessments = evaluate_all_lines(df)
    line2 = next(a for a in assessments if a.line_id == "Line 02")
    line2_hist = df[df["line_id"] == "Line 02"]

    # Worsen scenario: spike temp and drop inventory further
    worse_snap = dict(line2.raw_metrics)
    worse_snap.update(
        {
            "line_id": "Line 02",
            "line_name": line2.line_name,
            "timestamp": line2.timestamp,
            "machine_status": "Degraded",
            "machine_temp_c": 99.0,
            "inventory_pct": 4.0,
        }
    )
    worse_res = evaluate_snapshot(worse_snap, history_df=line2_hist)
    assert worse_res.final_risk_score > line2.final_risk_score
    assert worse_res.risk_category == "CRITICAL"

    # Restore normal conditions
    normal_snap = {
        "line_id": "Line 02",
        "line_name": line2.line_name,
        "timestamp": line2.timestamp,
        "machine_status": "Running",
        "machine_temp_c": 68.0,
        "downtime_hours": 0.2,
        "defect_rate_pct": 1.5,
        "inventory_pct": 80.0,
        "worker_availability_pct": 95.0,
        "maintenance_overdue": "No",
        "production_output": 990,
        "production_target": 1000,
    }
    restored_res = evaluate_snapshot(normal_snap, history_df=None)
    assert restored_res.risk_category == "LOW"
    assert restored_res.final_risk_score < 30.0


def test_demonstration_dataset_profiles_and_agent() -> None:
    df = generate_synthetic_production_data(num_intervals=24, seed=42)
    assessments = evaluate_all_lines(df)
    by_line = {a.line_id: a for a in assessments}

    assert by_line["Line 01"].risk_category == "LOW"
    assert by_line["Line 02"].risk_category in {"HIGH", "CRITICAL"}
    assert by_line["Line 03"].risk_category == "MEDIUM"
    assert by_line["Line 04"].risk_category == "LOW"

    report = run_production_continuity_agent(assessments)
    assert report.highest_risk_line_id == "Line 02"
    assert len(report.line_reports) == 4
    assert len(report.line_reports[0].recommended_actions) >= 1

    alerts = generate_alerts_from_assessments(assessments)
    assert any(a.line_id == "Line 02" for a in alerts)
    # Deterministic IDs prevent duplicate alerts on rerun
    alerts_repeat = generate_alerts_from_assessments(assessments)
    assert [a.alert_id for a in alerts] == [a.alert_id for a in alerts_repeat]

    history = compute_risk_history(df)
    assert len(history) == len(df)


def test_csv_validation_handles_invalid_and_missing_values() -> None:
    bad_csv = io.StringIO(
        "timestamp,line_id,line_name,machine_status,machine_temp_c,downtime_hours,"
        "defect_rate_pct,inventory_pct,worker_availability_pct,maintenance_overdue,"
        "production_output,production_target,issue_notes\n"
        "2026-12-14 08:00:00,Line 01,Stamping,Running,70.0,0.2,1.5,80,95,No,980,1000,OK\n"
        "2026-12-14 12:00:00,Line 01,Stamping,Running,NOT_A_NUM,,2.0,75,94,No,970,1000,\n"
        "INVALID_DATE,Line 01,Stamping,Running,70,0,1,80,95,No,980,1000,Bad row\n"
    )
    cleaned, report = load_uploaded_csv(bad_csv)
    assert report.is_valid
    assert report.row_count == 2
    assert report.dropped_rows == 1
    assert report.invalid_numeric_cells == 1
    assert cleaned["machine_temp_c"].isna().sum() == 0
    assert cleaned["downtime_hours"].isna().sum() == 0


def test_risk_category_boundaries() -> None:
    assert classify_risk_score(0.0) == "LOW"
    assert classify_risk_score(29.9) == "LOW"
    assert classify_risk_score(30.0) == "MEDIUM"
    assert classify_risk_score(59.9) == "MEDIUM"
    assert classify_risk_score(60.0) == "HIGH"
    assert classify_risk_score(79.9) == "HIGH"
    assert classify_risk_score(80.0) == "CRITICAL"
    assert classify_risk_score(100.0) == "CRITICAL"


def test_tata_motors_official_data_provenance() -> None:
    metrics_df = load_tata_motors_metrics()
    plants_df = load_tata_motors_plants()
    sources = load_tata_motors_sources()

    assert not metrics_df.empty
    assert not plants_df.empty
    assert len(plants_df) == 11
    assert len(sources.get("official_sources", [])) >= 4

    # Every extracted metric must preserve period, unit, business segment, source URL, and page
    for col in ["reporting_period", "unit", "business_segment", "source_url", "report_page"]:
        assert metrics_df[col].isna().sum() == 0
        assert (metrics_df[col].astype(str).str.strip() == "").sum() == 0

    # Check specific verified FY26 figures from AnnualReportFY26.pdf
    rev = metrics_df.loc[metrics_df["metric_id"] == "TM-FIN-001", "value"].iloc[0]
    vol = metrics_df.loc[metrics_df["metric_id"] == "TM-VOL-001", "value"].iloc[0]
    assert float(rev) == 83855.0
    assert float(vol) == 435227.0


def test_authorized_machine_log_mapping_does_not_manufacture_missing_values() -> None:
    raw_log = pd.DataFrame(
        {
            "recorded_at": ["2026-12-14 08:00:00", "2026-12-14 12:00:00"],
            "asset_id": ["PUNE-CNC-01", "PUNE-CNC-01"],
            "plant_name": ["TML Pimpri", "TML Pimpri"],
            "bearing_temp_c": [74.0, 89.0],
            "scrap_rate_pct": [2.2, 6.5],
        }
    )
    suggestions = suggest_column_mapping(list(raw_log.columns))
    assert suggestions["timestamp"] == "recorded_at"
    assert suggestions["line_id"] == "asset_id"
    assert suggestions["machine_temp_c"] == "bearing_temp_c"
    assert suggestions["defect_rate_pct"] == "scrap_rate_pct"
    assert suggestions["inventory_pct"] is None

    mapped_df, report = map_authorized_machine_log(raw_log, suggestions)
    assert report.is_valid
    assert report.row_count == 2
    # Unmapped columns must stay NaN (never manufactured)
    assert mapped_df["inventory_pct"].isna().all()
    assert mapped_df["downtime_hours"].isna().all()
    assert mapped_df["worker_availability_pct"].isna().all()
    assert mapped_df["production_output"].isna().all()

    # Risk engine evaluates observed indicators cleanly without crashing
    assessments = evaluate_all_lines(mapped_df)
    assert len(assessments) == 1
    assert assessments[0].line_id == "PUNE-CNC-01"
    assert "Machine Temperature" in assessments[0].triggered_warnings
    assert "Defect Rate" in assessments[0].triggered_warnings
    assert "Inventory Availability" in assessments[0].missing_indicators


def test_extended_operational_inputs_and_isolation_forest_anomaly_detection() -> None:
    df = generate_synthetic_production_data(num_intervals=24, seed=42)
    for col in EXTENDED_OPERATIONAL_COLUMNS:
        assert col in df.columns

    summary = run_predictive_intelligence(df)
    # Without ground-truth labels, supervised RF must stay inactive (no fabricated accuracy)
    assert summary.supervised_result.active is False
    assert "inactive" in summary.supervised_result.status_message.lower()

    # Line 02 should show high isolation anomaly score & explainable feature attributions
    l2_anom = summary.line_anomalies["Line 02"]
    l1_anom = summary.line_anomalies["Line 01"]
    assert l2_anom.is_anomaly is True
    assert l2_anom.anomaly_score > l1_anom.anomaly_score
    assert len(l2_anom.top_anomalous_features) >= 1
    assert l2_anom.time_aware_train_rows > 0


def test_conditional_random_forest_when_labelled_data_provided() -> None:
    df = generate_synthetic_production_data(num_intervals=24, seed=42)
    # Create explicit ground-truth label column for supervised test
    df["disruption_label"] = ((df["machine_temp_c"] > 80.0) | (df["defect_rate_pct"] > 5.0)).astype(int)

    summary = run_predictive_intelligence(df)
    assert summary.supervised_result.active is True
    assert summary.supervised_result.train_rows > 0
    assert summary.supervised_result.test_rows > 0
    assert summary.supervised_result.holdout_f1 is not None
    assert len(summary.supervised_result.feature_importances) >= 1


def test_enhanced_agent_business_impact_and_escalation() -> None:
    df = generate_synthetic_production_data(num_intervals=24, seed=42)
    assessments = evaluate_all_lines(df)
    summary = run_predictive_intelligence(df)
    latest_rows = {
        str(row["line_id"]): row
        for row in df.sort_values("timestamp").groupby("line_id", as_index=False).last().to_dict(orient="records")
    }
    impacts = {
        a.line_id: estimate_line_business_impact(
            a,
            latest_rows[a.line_id],
            summary.line_anomalies.get(a.line_id),
        )
        for a in assessments
    }

    report = run_production_continuity_agent(
        assessments,
        anomalies_by_line=summary.line_anomalies,
        latest_rows_by_line=latest_rows,
        impacts_by_line=impacts,
    )
    top = report.line_reports[0]
    assert top.line_id == "Line 02"
    assert top.anomaly_detected is True
    assert "Tier 3" in top.escalation_tier
    assert len(top.escalation_path) >= 2
    assert any("Shift Schedule" in ev for ev in top.evidence_summary)
    assert any("Demand Priority: Critical" in ev for ev in top.evidence_summary)
    assert top.business_impact is not None
    assert top.business_impact.measured_target_shortfall_units > 0
    assert top.business_impact.estimated_delayed_order_units >= top.business_impact.measured_commitment_gap_units

