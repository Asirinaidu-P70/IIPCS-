"""FastAPI serverless backend for IIPCS on Vercel + Neon PostgreSQL.

Reuses all existing Python business logic modules without modification:
  - risk_engine.py
  - predictive_engine.py
  - production_agent.py
  - tata_motors_intelligence.py
  - data_manager.py
  - data_generator.py
"""

from __future__ import annotations

import io
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from data_generator import REQUIRED_COLUMNS
from data_manager import (
    get_sample_template_csv_bytes,
    load_built_in_dataset,
    load_uploaded_csv,
)
from db.neon_store import (
    ensure_seeded,
    get_alerts_from_db,
    get_datasets_history_from_db,
    get_escalations_from_db,
    get_latest_continuity_report_from_db,
    get_simulations_from_db,
    get_tata_motors_from_db,
    load_active_telemetry_df,
    persist_dataset_snapshot,
    record_escalation_in_db,
    save_continuity_report_in_db,
    save_simulation_in_db,
    update_alert_status_in_db,
)
from predictive_engine import estimate_line_business_impact, run_predictive_intelligence
from production_agent import (
    _determine_escalation,
    analyze_line_continuity,
    run_production_continuity_agent,
)
from risk_engine import (
    RiskThresholds,
    compute_risk_history,
    evaluate_all_lines,
    evaluate_snapshot,
)
from tata_motors_intelligence import (
    get_authorized_log_template_csv_bytes,
    map_authorized_machine_log,
    read_raw_csv_safely,
    suggest_column_mapping,
)


app = FastAPI(
    title="IIPCS — Integrated Industrial Production Continuity API",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _clean_value(v: Any) -> Any:
    if isinstance(v, dict):
        return {str(k): _clean_value(val) for k, val in v.items()}
    if isinstance(v, list):
        return [_clean_value(item) for item in v]
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d %H:%M:%S")
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    return v.isoformat() if hasattr(v, "isoformat") else v


def _clean_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{str(k): _clean_value(v) for k, v in row.items()} for row in records]


class AlertStatusUpdate(BaseModel):
    status: str


class SimulationRequest(BaseModel):
    line_id: str
    machine_temp_c: float
    downtime_hours: float
    defect_rate_pct: float
    inventory_pct: float
    worker_availability_pct: float
    maintenance_overdue: str
    production_output: float
    include_trends: bool = True


class EscalationRequest(BaseModel):
    triggered_by: str = "operator"


@app.get("/api/health")
def health_check() -> dict[str, Any]:
    ds_id = ensure_seeded()
    tm = get_tata_motors_from_db()
    return {
        "status": "ok",
        "database": "neon_postgresql",
        "active_dataset_id": ds_id,
        "tata_motors_metrics_count": len(tm["metrics"]),
        "tata_motors_plants_count": len(tm["plants"]),
    }


@app.get("/api/dashboard")
def get_dashboard_state() -> dict[str, Any]:
    ds_id, df, meta = load_active_telemetry_df()
    thresholds = RiskThresholds()
    assessments = evaluate_all_lines(df, thresholds=thresholds)
    risk_history_df = compute_risk_history(df, thresholds=thresholds)
    predictive = run_predictive_intelligence(df)
    alerts = get_alerts_from_db(ds_id)
    escalations = get_escalations_from_db(ds_id)
    latest_report = get_latest_continuity_report_from_db(ds_id)
    simulations = get_simulations_from_db(ds_id)

    latest_df = (
        df.sort_values("timestamp")
        .groupby("line_id", as_index=False)
        .last()
        .sort_values("line_id")
        .reset_index(drop=True)
    )
    latest_rows_by_line = {
        str(row["line_id"]): row for row in latest_df.to_dict(orient="records")
    }
    impacts = {
        a.line_id: estimate_line_business_impact(
            a,
            latest_rows_by_line.get(a.line_id, {}),
            predictive.line_anomalies.get(a.line_id),
        )
        for a in assessments
    }

    total_lines = int(latest_df["line_id"].nunique()) if not latest_df.empty else 0
    latest_output = (
        float(latest_df["production_output"].dropna().sum())
        if not latest_df.empty and latest_df["production_output"].notna().any()
        else None
    )
    latest_target = (
        float(latest_df["production_target"].dropna().sum())
        if not latest_df.empty and latest_df["production_target"].notna().any()
        else None
    )
    target_ach = (
        round((latest_output / latest_target) * 100.0, 1)
        if (latest_output is not None and latest_target is not None and latest_target > 0)
        else None
    )
    avg_defect = (
        round(float(latest_df["defect_rate_pct"].dropna().mean()), 2)
        if not latest_df.empty and latest_df["defect_rate_pct"].notna().any()
        else None
    )
    total_downtime = (
        round(float(latest_df["downtime_hours"].dropna().sum()), 2)
        if not latest_df.empty and latest_df["downtime_hours"].notna().any()
        else None
    )
    active_warnings = sum(1 for a in alerts if a["status"] != "Resolved")
    high_risk_lines = sum(1 for a in assessments if a.risk_category in {"HIGH", "CRITICAL"})

    max_cat = "LOW"
    if any(a.risk_category == "CRITICAL" for a in assessments):
        max_cat = "CRITICAL"
    elif any(a.risk_category == "HIGH" for a in assessments):
        max_cat = "HIGH"
    elif any(a.risk_category == "MEDIUM" for a in assessments):
        max_cat = "MEDIUM"

    return {
        "dataset_meta": _clean_records([meta])[0],
        "kpis": {
            "total_lines": total_lines,
            "latest_output": latest_output,
            "latest_target": latest_target,
            "target_achievement_pct": target_ach,
            "avg_defect_pct": avg_defect,
            "total_downtime_hours": total_downtime,
            "active_warnings": active_warnings,
            "high_risk_lines": high_risk_lines,
            "overall_plant_risk_status": max_cat,
            "peak_risk_score": max((a.final_risk_score for a in assessments), default=0.0),
        },
        "assessments": [
            {
                **asdict(a),
                "context": _clean_records([latest_rows_by_line.get(a.line_id, {})])[0],
            }
            for a in assessments
        ],
        "risk_history": _clean_records(risk_history_df.to_dict(orient="records")),
        "telemetry_history": _clean_records(df.to_dict(orient="records")),
        "ml_summary": {
            "line_anomalies": {k: asdict(v) for k, v in predictive.line_anomalies.items()},
            "supervised_result": asdict(predictive.supervised_result),
            "model_notes": predictive.model_notes,
        },
        "impacts": {k: asdict(v) for k, v in impacts.items()},
        "alerts": _clean_records(alerts),
        "escalations": _clean_records(escalations),
        "latest_continuity_report": (
            _clean_records([latest_report])[0] if latest_report else None
        ),
        "simulations": _clean_records(simulations),
        "thresholds": asdict(thresholds),
    }


@app.post("/api/agent/analyze")
def analyze_production() -> dict[str, Any]:
    ds_id, df, _ = load_active_telemetry_df()
    assessments = evaluate_all_lines(df)
    predictive = run_predictive_intelligence(df)
    latest_df = (
        df.sort_values("timestamp")
        .groupby("line_id", as_index=False)
        .last()
        .sort_values("line_id")
    )
    latest_rows_by_line = {
        str(row["line_id"]): row for row in latest_df.to_dict(orient="records")
    }
    impacts = {
        a.line_id: estimate_line_business_impact(
            a,
            latest_rows_by_line.get(a.line_id, {}),
            predictive.line_anomalies.get(a.line_id),
        )
        for a in assessments
    }
    report = run_production_continuity_agent(
        assessments,
        anomalies_by_line=predictive.line_anomalies,
        latest_rows_by_line=latest_rows_by_line,
        impacts_by_line=impacts,
    )
    save_continuity_report_in_db(ds_id, report)
    return asdict(report)


@app.patch("/api/alerts/{alert_id}")
def update_alert_status(alert_id: str, body: AlertStatusUpdate) -> dict[str, Any]:
    allowed = {"New", "Acknowledged", "In Progress", "Escalated", "Resolved"}
    if body.status not in allowed:
        raise HTTPException(status_code=400, detail=f"Invalid status. Allowed: {sorted(allowed)}")
    ds_id, _, _ = load_active_telemetry_df()
    updated = update_alert_status_in_db(ds_id, alert_id, body.status)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Alert {alert_id} not found for active dataset.")
    return {"alert_id": alert_id, "status": body.status, "persisted": True}


@app.post("/api/escalate/{line_id}")
def escalate_line_alerts(line_id: str, body: EscalationRequest = EscalationRequest()) -> dict[str, Any]:
    ds_id, df, _ = load_active_telemetry_df()
    assessments = evaluate_all_lines(df)
    target_assessment = next((a for a in assessments if a.line_id == line_id), None)
    if target_assessment is None:
        raise HTTPException(status_code=404, detail=f"Line {line_id} not found.")

    predictive = run_predictive_intelligence(df)
    latest_row = (
        df[df["line_id"] == line_id].sort_values("timestamp").iloc[-1].to_dict()
    )
    demand_priority = str(latest_row.get("demand_priority", "Standard") or "Standard")
    anom = predictive.line_anomalies.get(line_id)
    tier, path = _determine_escalation(
        target_assessment.risk_category,
        demand_priority,
        bool(anom and anom.is_anomaly),
    )
    cnt = record_escalation_in_db(ds_id, line_id, tier, path, triggered_by=body.triggered_by)
    return {
        "line_id": line_id,
        "escalation_tier": tier,
        "escalation_path": path,
        "alerts_escalated": cnt,
        "persisted": True,
    }


@app.post("/api/simulate")
def simulate_scenario(req: SimulationRequest) -> dict[str, Any]:
    ds_id, df, _ = load_active_telemetry_df()
    thresholds = RiskThresholds()
    assessments = evaluate_all_lines(df, thresholds=thresholds)
    baseline = next((a for a in assessments if a.line_id == req.line_id), None)
    if baseline is None:
        raise HTTPException(status_code=404, detail=f"Production line '{req.line_id}' not found.")

    line_history = df[df["line_id"] == req.line_id].sort_values("timestamp")
    target_units = float(baseline.raw_metrics.get("production_target") or 1000.0)

    sim_snapshot = {
        "line_id": baseline.line_id,
        "line_name": baseline.line_name,
        "timestamp": baseline.timestamp,
        "machine_status": (
            "Degraded"
            if (req.machine_temp_c > 80 or req.defect_rate_pct > 5 or req.inventory_pct < 20)
            else "Running"
        ),
        "machine_temp_c": req.machine_temp_c,
        "downtime_hours": req.downtime_hours,
        "defect_rate_pct": req.defect_rate_pct,
        "inventory_pct": req.inventory_pct,
        "worker_availability_pct": req.worker_availability_pct,
        "maintenance_overdue": req.maintenance_overdue,
        "production_output": req.production_output,
        "production_target": target_units,
        "issue_notes": "Simulated what-if scenario parameters.",
    }
    all_normal = (
        req.machine_temp_c <= thresholds.temp_warning_c
        and req.downtime_hours <= thresholds.downtime_warning_h
        and req.defect_rate_pct <= thresholds.defect_warning_pct
        and req.inventory_pct >= thresholds.inventory_warning_pct
        and req.worker_availability_pct >= thresholds.worker_warning_pct
        and req.maintenance_overdue == "No"
        and (req.production_output / max(1.0, target_units) * 100.0) >= thresholds.target_warning_pct
    )
    sim_history = line_history if (req.include_trends and not all_normal) else None
    sim_assessment = evaluate_snapshot(sim_snapshot, history_df=sim_history, thresholds=thresholds)
    sim_report = analyze_line_continuity(sim_assessment)

    orig_triggers = set(baseline.triggered_warnings)
    new_triggers = set(sim_assessment.triggered_warnings)
    newly_triggered = sorted(new_triggers - orig_triggers)
    cleared_triggers = sorted(orig_triggers - new_triggers)

    save_simulation_in_db(
        dataset_id=ds_id,
        line_id=req.line_id,
        parameters=req.model_dump(),
        original_score=baseline.final_risk_score,
        simulated_score=sim_assessment.final_risk_score,
        original_category=baseline.risk_category,
        simulated_category=sim_assessment.risk_category,
        newly_triggered=newly_triggered,
        cleared_triggers=cleared_triggers,
    )

    return {
        "original_score": baseline.final_risk_score,
        "original_category": baseline.risk_category,
        "simulated_score": sim_assessment.final_risk_score,
        "simulated_category": sim_assessment.risk_category,
        "delta": round(sim_assessment.final_risk_score - baseline.final_risk_score, 1),
        "newly_triggered": newly_triggered,
        "cleared_triggers": cleared_triggers,
        "simulated_report": asdict(sim_report),
        "simulated_assessment": asdict(sim_assessment),
    }


@app.post("/api/datasets/demo")
def restore_demo_dataset() -> dict[str, Any]:
    demo_df, report = load_built_in_dataset()
    ds_id = persist_dataset_snapshot(
        demo_df,
        label="Built-in Demonstration Dataset (Synthetic)",
        origin_type="synthetic_demo",
        warnings=report.warnings,
    )
    return {"dataset_id": ds_id, "row_count": report.row_count, "line_count": report.line_count}


@app.post("/api/datasets/upload")
async def upload_production_csv(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_bytes = await file.read()
    up_df, up_report = load_uploaded_csv(io.BytesIO(raw_bytes))
    if not up_report.is_valid:
        raise HTTPException(status_code=400, detail="; ".join(up_report.errors))
    ds_id = persist_dataset_snapshot(
        up_df,
        label=f"Uploaded: {file.filename}",
        origin_type="uploaded_csv",
        warnings=up_report.warnings,
    )
    return {
        "dataset_id": ds_id,
        "row_count": up_report.row_count,
        "line_count": up_report.line_count,
        "warnings": up_report.warnings,
    }


@app.post("/api/datasets/authorized-preview")
async def preview_authorized_log(file: UploadFile = File(...)) -> dict[str, Any]:
    raw_bytes = await file.read()
    raw_df, err = read_raw_csv_safely(io.BytesIO(raw_bytes))
    if err or raw_df.empty:
        raise HTTPException(status_code=400, detail=err or "Uploaded CSV has no rows.")
    suggestions = suggest_column_mapping(list(raw_df.columns))
    return {
        "filename": file.filename,
        "row_count": len(raw_df),
        "columns": list(raw_df.columns),
        "required_columns": REQUIRED_COLUMNS,
        "suggested_mapping": suggestions,
    }


@app.post("/api/datasets/authorized-apply")
async def apply_authorized_log(
    file: UploadFile = File(...),
    mapping_json: str = Form(...),
) -> dict[str, Any]:
    raw_bytes = await file.read()
    raw_df, err = read_raw_csv_safely(io.BytesIO(raw_bytes))
    if err or raw_df.empty:
        raise HTTPException(status_code=400, detail=err or "Uploaded CSV has no rows.")
    try:
        col_map = json.loads(mapping_json)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid mapping_json: {exc}") from exc

    mapped_df, map_report = map_authorized_machine_log(raw_df, col_map)
    if not map_report.is_valid:
        raise HTTPException(status_code=400, detail="; ".join(map_report.errors))

    ds_id = persist_dataset_snapshot(
        mapped_df,
        label=f"Authorized Log: {file.filename}",
        origin_type="authorized_machine_log",
        warnings=map_report.warnings,
    )
    return {
        "dataset_id": ds_id,
        "row_count": map_report.row_count,
        "line_count": map_report.line_count,
        "warnings": map_report.warnings,
    }


@app.get("/api/datasets/history")
def list_datasets_history() -> dict[str, Any]:
    return {"datasets": _clean_records(get_datasets_history_from_db())}


@app.get("/api/datasets/template")
def download_sample_template() -> Response:
    return Response(
        content=get_sample_template_csv_bytes(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=iipcs_sample_template.csv"},
    )


@app.get("/api/datasets/authorized-template")
def download_authorized_template() -> Response:
    return Response(
        content=get_authorized_log_template_csv_bytes(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=authorized_plant_log_template.csv"},
    )


@app.get("/api/tata-motors")
def get_tata_motors_intelligence() -> dict[str, Any]:
    data = get_tata_motors_from_db()
    return {
        "metrics": _clean_records(data["metrics"]),
        "plants": _clean_records(data["plants"]),
        "sources": data["sources"],
    }
