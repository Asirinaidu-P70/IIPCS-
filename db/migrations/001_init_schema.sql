-- IIPCS Neon PostgreSQL Schema Migration 001
-- Preserves all operational telemetry, risk assessments, ML outputs, alerts,
-- Continuity Agent reports, business impact assessments, escalations,
-- scenario simulations, uploaded dataset metadata, and Tata Motors disclosures.

CREATE TABLE IF NOT EXISTS schema_migrations (
    version TEXT PRIMARY KEY,
    description TEXT NOT NULL,
    applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    origin_type TEXT NOT NULL,
    row_count INTEGER NOT NULL,
    line_count INTEGER NOT NULL,
    validation_warnings_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS production_telemetry (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    timestamp TIMESTAMPTZ NOT NULL,
    line_id TEXT NOT NULL,
    line_name TEXT NOT NULL,
    machine_status TEXT NOT NULL,
    machine_temp_c DOUBLE PRECISION,
    downtime_hours DOUBLE PRECISION,
    defect_rate_pct DOUBLE PRECISION,
    inventory_pct DOUBLE PRECISION,
    worker_availability_pct DOUBLE PRECISION,
    maintenance_overdue TEXT,
    production_output DOUBLE PRECISION,
    production_target DOUBLE PRECISION,
    target_achievement_pct DOUBLE PRECISION,
    issue_notes TEXT,
    shift_id TEXT,
    supply_delay_hours DOUBLE PRECISION,
    delivery_commitment_units DOUBLE PRECISION,
    demand_priority TEXT,
    line_capacity_units DOUBLE PRECISION,
    line_constraint TEXT,
    disruption_label INTEGER
);

CREATE INDEX IF NOT EXISTS idx_telemetry_dataset_line_ts
    ON production_telemetry (dataset_id, line_id, timestamp);

CREATE TABLE IF NOT EXISTS risk_assessments (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    line_id TEXT NOT NULL,
    evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    base_risk_score DOUBLE PRECISION NOT NULL,
    trend_adjustment DOUBLE PRECISION NOT NULL,
    final_risk_score DOUBLE PRECISION NOT NULL,
    risk_category TEXT NOT NULL,
    triggered_warnings_json JSONB NOT NULL,
    worsening_trends_json JSONB NOT NULL,
    indicators_json JSONB NOT NULL,
    trends_json JSONB NOT NULL,
    UNIQUE (dataset_id, line_id)
);

CREATE TABLE IF NOT EXISTS ml_analysis_results (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    line_id TEXT NOT NULL,
    is_anomaly BOOLEAN NOT NULL,
    anomaly_score DOUBLE PRECISION NOT NULL,
    raw_decision_score DOUBLE PRECISION NOT NULL,
    top_anomalous_features_json JSONB NOT NULL,
    feature_zscores_json JSONB NOT NULL,
    forecast_notes_json JSONB NOT NULL,
    holdout_temp_mae DOUBLE PRECISION,
    supervised_active BOOLEAN NOT NULL DEFAULT FALSE,
    supervised_summary_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset_id, line_id)
);

CREATE TABLE IF NOT EXISTS alerts (
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    alert_id TEXT NOT NULL,
    line_id TEXT NOT NULL,
    severity TEXT NOT NULL,
    detected_issue TEXT NOT NULL,
    reason TEXT NOT NULL,
    recommended_action TEXT NOT NULL,
    responsible_department TEXT NOT NULL,
    alert_timestamp TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'New',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (dataset_id, alert_id)
);

CREATE TABLE IF NOT EXISTS continuity_reports (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    overall_status TEXT NOT NULL,
    plant_risk_score DOUBLE PRECISION NOT NULL,
    highest_risk_line_id TEXT NOT NULL,
    highest_risk_score DOUBLE PRECISION NOT NULL,
    highest_risk_category TEXT NOT NULL,
    executive_summary TEXT NOT NULL,
    line_reports_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS business_impact_assessments (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    line_id TEXT NOT NULL,
    demand_priority TEXT NOT NULL,
    impact_severity TEXT NOT NULL,
    measured_json JSONB NOT NULL,
    estimated_json JSONB NOT NULL,
    assumptions_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (dataset_id, line_id)
);

CREATE TABLE IF NOT EXISTS escalation_records (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    line_id TEXT NOT NULL,
    escalation_tier TEXT NOT NULL,
    escalation_path_json JSONB NOT NULL,
    alerts_escalated_count INTEGER NOT NULL DEFAULT 0,
    triggered_by TEXT NOT NULL DEFAULT 'user',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS scenario_simulations (
    id BIGSERIAL PRIMARY KEY,
    dataset_id TEXT NOT NULL REFERENCES datasets(dataset_id) ON DELETE CASCADE,
    line_id TEXT NOT NULL,
    parameters_json JSONB NOT NULL,
    original_score DOUBLE PRECISION NOT NULL,
    simulated_score DOUBLE PRECISION NOT NULL,
    original_category TEXT NOT NULL,
    simulated_category TEXT NOT NULL,
    newly_triggered_json JSONB NOT NULL,
    cleared_triggers_json JSONB NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS tata_motors_metrics (
    metric_id TEXT PRIMARY KEY,
    category TEXT NOT NULL,
    indicator_name TEXT NOT NULL,
    business_segment TEXT NOT NULL,
    reporting_period TEXT NOT NULL,
    value DOUBLE PRECISION NOT NULL,
    unit TEXT NOT NULL,
    prior_period TEXT,
    prior_value DOUBLE PRECISION,
    source_document TEXT NOT NULL,
    source_url TEXT NOT NULL,
    report_page TEXT NOT NULL,
    assurance_status TEXT NOT NULL,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS tata_motors_plants (
    site_name TEXT PRIMARY KEY,
    location TEXT NOT NULL,
    entity TEXT NOT NULL,
    rooftop_solar_mwp DOUBLE PRECISION,
    cii_water_positive TEXT NOT NULL,
    cii_zero_waste_to_landfill TEXT NOT NULL,
    water_stress_status TEXT NOT NULL,
    notable_disclosed_initiative TEXT NOT NULL,
    source_document TEXT NOT NULL,
    source_url TEXT NOT NULL,
    report_page TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tata_motors_sources (
    source_key TEXT PRIMARY KEY,
    payload_json JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
