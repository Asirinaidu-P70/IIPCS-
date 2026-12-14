"""Neon PostgreSQL persistence layer for IIPCS.

Uses DIRECT_DATABASE_URL for schema migrations and pooled DATABASE_URL for
serverless runtime requests. Never hardcodes credentials.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
from typing import Any, Iterator, Optional

import pandas as pd
import psycopg2
import psycopg2.extras

IIPCS_ROOT = Path(__file__).resolve().parents[1]
if str(IIPCS_ROOT) not in sys.path:
    sys.path.insert(0, str(IIPCS_ROOT))

from data_manager import load_built_in_dataset
from predictive_engine import estimate_line_business_impact, run_predictive_intelligence
from production_agent import generate_alerts_from_assessments, run_production_continuity_agent
from risk_engine import evaluate_all_lines
from tata_motors_intelligence import (
    load_tata_motors_metrics,
    load_tata_motors_plants,
    load_tata_motors_sources,
)


MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def _load_dotenv_if_present() -> None:
    env_path = IIPCS_ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _get_database_url(direct: bool = False) -> str:
    _load_dotenv_if_present()
    if direct:
        url = os.environ.get("DIRECT_DATABASE_URL") or os.environ.get("DATABASE_URL")
    else:
        url = os.environ.get("DATABASE_URL") or os.environ.get("DIRECT_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "DATABASE_URL / DIRECT_DATABASE_URL environment variable is not configured."
        )
    return url.strip()


@contextmanager
def get_connection(direct: bool = False) -> Iterator[psycopg2.extensions.connection]:
    conn = psycopg2.connect(_get_database_url(direct=direct))
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def apply_migrations() -> list[str]:
    """Execute SQL migrations using DIRECT_DATABASE_URL and record applied versions."""
    applied: list[str] = []
    migration_files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    with get_connection(direct=True) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version TEXT PRIMARY KEY,
                    description TEXT NOT NULL,
                    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                );
                """
            )
            cur.execute("SELECT version FROM schema_migrations;")
            existing = {row[0] for row in cur.fetchall()}

            for sql_file in migration_files:
                version = sql_file.stem.split("_")[0]
                if version in existing:
                    continue
                cur.execute(sql_file.read_text(encoding="utf-8"))
                cur.execute(
                    "INSERT INTO schema_migrations (version, description) VALUES (%s, %s) ON CONFLICT DO NOTHING;",
                    (version, sql_file.name),
                )
                applied.append(sql_file.name)
    return applied


def _nan_to_none(val: Any) -> Any:
    if val is None:
        return None
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    return val


def persist_dataset_snapshot(
    df: pd.DataFrame,
    label: str,
    origin_type: str,
    warnings: Optional[list[str]] = None,
    dataset_id: Optional[str] = None,
) -> str:
    """Persist telemetry, risk assessments, ML outputs, alerts, impact, and agent report to Neon."""
    ds_id = dataset_id or f"ds-{uuid.uuid4().hex[:10]}"
    assessments = evaluate_all_lines(df)
    predictive = run_predictive_intelligence(df)
    alerts = generate_alerts_from_assessments(assessments)

    latest_rows = {
        str(row["line_id"]): row
        for row in df.sort_values("timestamp")
        .groupby("line_id", as_index=False)
        .last()
        .to_dict(orient="records")
    }
    impacts = {
        a.line_id: estimate_line_business_impact(
            a, latest_rows.get(a.line_id, {}), predictive.line_anomalies.get(a.line_id)
        )
        for a in assessments
    }
    agent_report = run_production_continuity_agent(
        assessments,
        anomalies_by_line=predictive.line_anomalies,
        latest_rows_by_line=latest_rows,
        impacts_by_line=impacts,
    )

    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE datasets SET is_active = FALSE WHERE is_active = TRUE;")
            cur.execute(
                """
                INSERT INTO datasets (dataset_id, label, origin_type, row_count, line_count, validation_warnings_json, is_active)
                VALUES (%s, %s, %s, %s, %s, %s::jsonb, TRUE)
                ON CONFLICT (dataset_id) DO UPDATE SET
                    label = EXCLUDED.label,
                    origin_type = EXCLUDED.origin_type,
                    row_count = EXCLUDED.row_count,
                    line_count = EXCLUDED.line_count,
                    validation_warnings_json = EXCLUDED.validation_warnings_json,
                    is_active = TRUE;
                """,
                (
                    ds_id,
                    label,
                    origin_type,
                    int(len(df)),
                    int(df["line_id"].nunique()),
                    json.dumps(warnings or []),
                ),
            )

            cur.execute("DELETE FROM production_telemetry WHERE dataset_id = %s;", (ds_id,))
            telemetry_rows = []
            for _, r in df.iterrows():
                telemetry_rows.append(
                    (
                        ds_id,
                        pd.to_datetime(r["timestamp"]).to_pydatetime(),
                        str(r["line_id"]),
                        str(r.get("line_name", "Manufacturing Line")),
                        str(r.get("machine_status", "Unknown")),
                        _nan_to_none(r.get("machine_temp_c")),
                        _nan_to_none(r.get("downtime_hours")),
                        _nan_to_none(r.get("defect_rate_pct")),
                        _nan_to_none(r.get("inventory_pct")),
                        _nan_to_none(r.get("worker_availability_pct")),
                        _nan_to_none(r.get("maintenance_overdue")),
                        _nan_to_none(r.get("production_output")),
                        _nan_to_none(r.get("production_target")),
                        _nan_to_none(r.get("target_achievement_pct")),
                        _nan_to_none(r.get("issue_notes")),
                        _nan_to_none(r.get("shift_id")),
                        _nan_to_none(r.get("supply_delay_hours")),
                        _nan_to_none(r.get("delivery_commitment_units")),
                        _nan_to_none(r.get("demand_priority")),
                        _nan_to_none(r.get("line_capacity_units")),
                        _nan_to_none(r.get("line_constraint")),
                        _nan_to_none(r.get("disruption_label")),
                    )
                )
            psycopg2.extras.execute_values(
                cur,
                """
                INSERT INTO production_telemetry (
                    dataset_id, timestamp, line_id, line_name, machine_status,
                    machine_temp_c, downtime_hours, defect_rate_pct, inventory_pct,
                    worker_availability_pct, maintenance_overdue, production_output,
                    production_target, target_achievement_pct, issue_notes, shift_id,
                    supply_delay_hours, delivery_commitment_units, demand_priority,
                    line_capacity_units, line_constraint, disruption_label
                ) VALUES %s;
                """,
                telemetry_rows,
            )

            for a in assessments:
                cur.execute(
                    """
                    INSERT INTO risk_assessments (
                        dataset_id, line_id, base_risk_score, trend_adjustment,
                        final_risk_score, risk_category, triggered_warnings_json,
                        worsening_trends_json, indicators_json, trends_json
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s::jsonb)
                    ON CONFLICT (dataset_id, line_id) DO UPDATE SET
                        base_risk_score = EXCLUDED.base_risk_score,
                        trend_adjustment = EXCLUDED.trend_adjustment,
                        final_risk_score = EXCLUDED.final_risk_score,
                        risk_category = EXCLUDED.risk_category,
                        triggered_warnings_json = EXCLUDED.triggered_warnings_json,
                        worsening_trends_json = EXCLUDED.worsening_trends_json,
                        indicators_json = EXCLUDED.indicators_json,
                        trends_json = EXCLUDED.trends_json,
                        evaluated_at = NOW();
                    """,
                    (
                        ds_id,
                        a.line_id,
                        a.base_risk_score,
                        a.trend_adjustment,
                        a.final_risk_score,
                        a.risk_category,
                        json.dumps(a.triggered_warnings),
                        json.dumps(a.worsening_trends),
                        json.dumps([asdict(ind) for ind in a.indicators]),
                        json.dumps([asdict(tr) for tr in a.trends]),
                    ),
                )

            sup_dict = asdict(predictive.supervised_result)
            for line_id, anom in predictive.line_anomalies.items():
                cur.execute(
                    """
                    INSERT INTO ml_analysis_results (
                        dataset_id, line_id, is_anomaly, anomaly_score, raw_decision_score,
                        top_anomalous_features_json, feature_zscores_json, forecast_notes_json,
                        holdout_temp_mae, supervised_active, supervised_summary_json
                    ) VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb, %s, %s, %s::jsonb)
                    ON CONFLICT (dataset_id, line_id) DO UPDATE SET
                        is_anomaly = EXCLUDED.is_anomaly,
                        anomaly_score = EXCLUDED.anomaly_score,
                        raw_decision_score = EXCLUDED.raw_decision_score,
                        top_anomalous_features_json = EXCLUDED.top_anomalous_features_json,
                        feature_zscores_json = EXCLUDED.feature_zscores_json,
                        forecast_notes_json = EXCLUDED.forecast_notes_json,
                        holdout_temp_mae = EXCLUDED.holdout_temp_mae,
                        supervised_active = EXCLUDED.supervised_active,
                        supervised_summary_json = EXCLUDED.supervised_summary_json;
                    """,
                    (
                        ds_id,
                        line_id,
                        anom.is_anomaly,
                        anom.anomaly_score,
                        anom.raw_decision_score,
                        json.dumps(anom.top_anomalous_features),
                        json.dumps(anom.feature_zscores),
                        json.dumps(anom.forecast_notes),
                        anom.holdout_temp_mae,
                        predictive.supervised_result.active,
                        json.dumps(sup_dict),
                    ),
                )

            for al in alerts:
                cur.execute(
                    """
                    INSERT INTO alerts (
                        dataset_id, alert_id, line_id, severity, detected_issue, reason,
                        recommended_action, responsible_department, alert_timestamp, status
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (dataset_id, alert_id) DO NOTHING;
                    """,
                    (
                        ds_id,
                        al.alert_id,
                        al.line_id,
                        al.severity,
                        al.detected_issue,
                        al.reason,
                        al.recommended_action,
                        al.responsible_department,
                        al.timestamp,
                        al.status,
                    ),
                )

            for line_id, imp in impacts.items():
                measured = {
                    "target_shortfall_units": imp.measured_target_shortfall_units,
                    "commitment_gap_units": imp.measured_commitment_gap_units,
                    "scrap_units": imp.measured_scrap_units,
                    "downtime_hours": imp.measured_downtime_hours,
                    "inventory_deficit_pct": imp.measured_inventory_deficit_pct,
                    "supply_delay_hours": imp.measured_supply_delay_hours,
                }
                estimated = {
                    "delayed_order_units": imp.estimated_delayed_order_units,
                    "additional_scrap_units": imp.estimated_additional_scrap_units,
                    "additional_downtime_hours": imp.estimated_additional_downtime_hours,
                    "stockout_window_hours": imp.estimated_stockout_window_hours,
                }
                cur.execute(
                    """
                    INSERT INTO business_impact_assessments (
                        dataset_id, line_id, demand_priority, impact_severity,
                        measured_json, estimated_json, assumptions_json
                    ) VALUES (%s, %s, %s, %s, %s::jsonb, %s::jsonb, %s::jsonb)
                    ON CONFLICT (dataset_id, line_id) DO UPDATE SET
                        demand_priority = EXCLUDED.demand_priority,
                        impact_severity = EXCLUDED.impact_severity,
                        measured_json = EXCLUDED.measured_json,
                        estimated_json = EXCLUDED.estimated_json,
                        assumptions_json = EXCLUDED.assumptions_json;
                    """,
                    (
                        ds_id,
                        line_id,
                        imp.demand_priority,
                        imp.impact_severity,
                        json.dumps(measured),
                        json.dumps(estimated),
                        json.dumps(imp.assumptions),
                    ),
                )

            cur.execute(
                """
                INSERT INTO continuity_reports (
                    dataset_id, overall_status, plant_risk_score, highest_risk_line_id,
                    highest_risk_score, highest_risk_category, executive_summary, line_reports_json
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb);
                """,
                (
                    ds_id,
                    agent_report.overall_status,
                    agent_report.plant_risk_score,
                    agent_report.highest_risk_line_id,
                    agent_report.highest_risk_score,
                    agent_report.highest_risk_category,
                    agent_report.executive_summary,
                    json.dumps([asdict(lr) for lr in agent_report.line_reports]),
                ),
            )
    return ds_id


def seed_tata_motors_data() -> dict[str, int]:
    """Import verified Tata Motors CV metrics, plants, and sources into Neon."""
    metrics_df = load_tata_motors_metrics()
    plants_df = load_tata_motors_plants()
    sources = load_tata_motors_sources()

    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            for _, r in metrics_df.iterrows():
                cur.execute(
                    """
                    INSERT INTO tata_motors_metrics (
                        metric_id, category, indicator_name, business_segment, reporting_period,
                        value, unit, prior_period, prior_value, source_document, source_url,
                        report_page, assurance_status, notes
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (metric_id) DO UPDATE SET
                        value = EXCLUDED.value,
                        prior_value = EXCLUDED.prior_value,
                        notes = EXCLUDED.notes;
                    """,
                    (
                        str(r["metric_id"]),
                        str(r["category"]),
                        str(r["indicator_name"]),
                        str(r["business_segment"]),
                        str(r["reporting_period"]),
                        float(r["value"]),
                        str(r["unit"]),
                        _nan_to_none(r.get("prior_period")),
                        _nan_to_none(r.get("prior_value")),
                        str(r["source_document"]),
                        str(r["source_url"]),
                        str(r["report_page"]),
                        str(r["assurance_status"]),
                        _nan_to_none(r.get("notes")),
                    ),
                )

            for _, r in plants_df.iterrows():
                cur.execute(
                    """
                    INSERT INTO tata_motors_plants (
                        site_name, location, entity, rooftop_solar_mwp,
                        cii_water_positive, cii_zero_waste_to_landfill,
                        water_stress_status, notable_disclosed_initiative,
                        source_document, source_url, report_page
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (site_name) DO UPDATE SET
                        rooftop_solar_mwp = EXCLUDED.rooftop_solar_mwp,
                        notable_disclosed_initiative = EXCLUDED.notable_disclosed_initiative;
                    """,
                    (
                        str(r["site_name"]),
                        str(r["location"]),
                        str(r["entity"]),
                        _nan_to_none(r.get("rooftop_solar_mwp")),
                        str(r["cii_water_positive"]),
                        str(r["cii_zero_waste_to_landfill"]),
                        str(r["water_stress_status"]),
                        str(r["notable_disclosed_initiative"]),
                        str(r["source_document"]),
                        str(r["source_url"]),
                        str(r["report_page"]),
                    ),
                )

            cur.execute(
                """
                INSERT INTO tata_motors_sources (source_key, payload_json)
                VALUES (%s, %s::jsonb)
                ON CONFLICT (source_key) DO UPDATE SET
                    payload_json = EXCLUDED.payload_json,
                    updated_at = NOW();
                """,
                ("tata_motors_cv_sources", json.dumps(sources)),
            )

    return {"metrics": len(metrics_df), "plants": len(plants_df), "sources": 1}


def ensure_seeded() -> str:
    """Idempotently ensure migrations, demo dataset, and Tata Motors data exist in Neon."""
    try:
        with get_connection(direct=False) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT dataset_id FROM datasets WHERE is_active = TRUE LIMIT 1;")
                row = cur.fetchone()
                cur.execute("SELECT COUNT(*) FROM tata_motors_metrics;")
                tm_count = cur.fetchone()[0]
        if row is not None and tm_count > 0:
            return str(row[0])
    except psycopg2.Error:
        pass

    apply_migrations()
    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT dataset_id FROM datasets WHERE is_active = TRUE LIMIT 1;")
            row = cur.fetchone()
            cur.execute("SELECT COUNT(*) FROM tata_motors_metrics;")
            tm_count = cur.fetchone()[0]

    if tm_count == 0:
        seed_tata_motors_data()

    if row is not None:
        return str(row[0])

    demo_df, report = load_built_in_dataset()
    return persist_dataset_snapshot(
        demo_df,
        label="Built-in Demonstration Dataset (Synthetic)",
        origin_type="synthetic_demo",
        warnings=report.warnings,
        dataset_id="ds-demo-default",
    )


def get_active_dataset_meta() -> dict[str, Any]:
    ds_id = ensure_seeded()
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM datasets WHERE dataset_id = %s;", (ds_id,))
            row = cur.fetchone()
    return dict(row) if row else {}


def load_active_telemetry_df() -> tuple[str, pd.DataFrame, dict[str, Any]]:
    meta = get_active_dataset_meta()
    ds_id = meta["dataset_id"]
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT timestamp, line_id, line_name, machine_status, machine_temp_c,
                       downtime_hours, defect_rate_pct, inventory_pct, worker_availability_pct,
                       maintenance_overdue, production_output, production_target,
                       target_achievement_pct, issue_notes, shift_id, supply_delay_hours,
                       delivery_commitment_units, demand_priority, line_capacity_units,
                       line_constraint, disruption_label
                FROM production_telemetry
                WHERE dataset_id = %s
                ORDER BY timestamp ASC, line_id ASC;
                """,
                (ds_id,),
            )
            rows = cur.fetchall()
    df = pd.DataFrame([dict(r) for r in rows])
    if not df.empty:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
        if df["disruption_label"].isna().all():
            df = df.drop(columns=["disruption_label"])
    return ds_id, df, meta


def get_alerts_from_db(dataset_id: str) -> list[dict[str, Any]]:
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT alert_id, line_id, severity, detected_issue, reason,
                       recommended_action, responsible_department, alert_timestamp AS timestamp,
                       status, updated_at
                FROM alerts
                WHERE dataset_id = %s
                ORDER BY
                    CASE severity WHEN 'CRITICAL' THEN 0 WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END,
                    line_id, alert_id;
                """,
                (dataset_id,),
            )
            return [dict(r) for r in cur.fetchall()]


def update_alert_status_in_db(dataset_id: str, alert_id: str, status: str) -> bool:
    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE alerts SET status = %s, updated_at = NOW()
                WHERE dataset_id = %s AND alert_id = %s;
                """,
                (status, dataset_id, alert_id),
            )
            return cur.rowcount > 0


def record_escalation_in_db(
    dataset_id: str,
    line_id: str,
    escalation_tier: str,
    escalation_path: list[str],
    triggered_by: str = "operator",
) -> int:
    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                UPDATE alerts SET status = 'Escalated', updated_at = NOW()
                WHERE dataset_id = %s AND line_id = %s AND status != 'Resolved';
                """,
                (dataset_id, line_id),
            )
            escalated_cnt = int(cur.rowcount)
            cur.execute(
                """
                INSERT INTO escalation_records (
                    dataset_id, line_id, escalation_tier, escalation_path_json,
                    alerts_escalated_count, triggered_by
                ) VALUES (%s, %s, %s, %s::jsonb, %s, %s);
                """,
                (
                    dataset_id,
                    line_id,
                    escalation_tier,
                    json.dumps(escalation_path),
                    escalated_cnt,
                    triggered_by,
                ),
            )
    return escalated_cnt


def get_escalations_from_db(dataset_id: str) -> list[dict[str, Any]]:
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, line_id, escalation_tier, escalation_path_json,
                       alerts_escalated_count, triggered_by, created_at
                FROM escalation_records
                WHERE dataset_id = %s
                ORDER BY created_at DESC
                LIMIT 25;
                """,
                (dataset_id,),
            )
            return [dict(r) for r in cur.fetchall()]


def save_continuity_report_in_db(dataset_id: str, report: Any) -> None:
    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO continuity_reports (
                    dataset_id, overall_status, plant_risk_score, highest_risk_line_id,
                    highest_risk_score, highest_risk_category, executive_summary, line_reports_json
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb);
                """,
                (
                    dataset_id,
                    report.overall_status,
                    report.plant_risk_score,
                    report.highest_risk_line_id,
                    report.highest_risk_score,
                    report.highest_risk_category,
                    report.executive_summary,
                    json.dumps([asdict(lr) for lr in report.line_reports]),
                ),
            )


def get_latest_continuity_report_from_db(dataset_id: str) -> Optional[dict[str, Any]]:
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, overall_status, plant_risk_score, highest_risk_line_id,
                       highest_risk_score, highest_risk_category, executive_summary,
                       line_reports_json, created_at
                FROM continuity_reports
                WHERE dataset_id = %s
                ORDER BY created_at DESC
                LIMIT 1;
                """,
                (dataset_id,),
            )
            row = cur.fetchone()
    return dict(row) if row else None


def save_simulation_in_db(
    dataset_id: str,
    line_id: str,
    parameters: dict[str, Any],
    original_score: float,
    simulated_score: float,
    original_category: str,
    simulated_category: str,
    newly_triggered: list[str],
    cleared_triggers: list[str],
) -> None:
    with get_connection(direct=False) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO scenario_simulations (
                    dataset_id, line_id, parameters_json, original_score,
                    simulated_score, original_category, simulated_category,
                    newly_triggered_json, cleared_triggers_json
                ) VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s, %s::jsonb, %s::jsonb);
                """,
                (
                    dataset_id,
                    line_id,
                    json.dumps(parameters),
                    original_score,
                    simulated_score,
                    original_category,
                    simulated_category,
                    json.dumps(newly_triggered),
                    json.dumps(cleared_triggers),
                ),
            )


def get_simulations_from_db(dataset_id: str) -> list[dict[str, Any]]:
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT id, line_id, parameters_json, original_score, simulated_score,
                       original_category, simulated_category, newly_triggered_json,
                       cleared_triggers_json, created_at
                FROM scenario_simulations
                WHERE dataset_id = %s
                ORDER BY created_at DESC
                LIMIT 20;
                """,
                (dataset_id,),
            )
            return [dict(r) for r in cur.fetchall()]


def get_datasets_history_from_db() -> list[dict[str, Any]]:
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(
                """
                SELECT dataset_id, label, origin_type, row_count, line_count,
                       validation_warnings_json, is_active, created_at
                FROM datasets
                ORDER BY created_at DESC
                LIMIT 20;
                """
            )
            return [dict(r) for r in cur.fetchall()]


def get_tata_motors_from_db() -> dict[str, Any]:
    ensure_seeded()
    with get_connection(direct=False) as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute("SELECT * FROM tata_motors_metrics ORDER BY metric_id;")
            metrics = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT * FROM tata_motors_plants ORDER BY site_name;")
            plants = [dict(r) for r in cur.fetchall()]
            cur.execute("SELECT payload_json FROM tata_motors_sources WHERE source_key = 'tata_motors_cv_sources';")
            src_row = cur.fetchone()
    return {
        "metrics": metrics,
        "plants": plants,
        "sources": src_row["payload_json"] if src_row else {},
    }


if __name__ == "__main__":
    applied_migs = apply_migrations()
    tm_counts = seed_tata_motors_data()
    active_ds = ensure_seeded()
    print("Migrations applied:", applied_migs)
    print("Tata Motors seeded:", tm_counts)
    print("Active dataset ID:", active_ds)
