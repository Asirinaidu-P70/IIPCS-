export interface IndicatorAssessment {
  key: string;
  label: string;
  value: number | string | null;
  unit: string;
  threshold_desc: string;
  weight: number;
  normalized_severity: number;
  weighted_points: number;
  triggered: boolean;
  is_missing: boolean;
  explanation: string;
}

export interface TrendSignal {
  key: string;
  label: string;
  recent_avg: number;
  previous_avg: number;
  delta: number;
  unit: string;
  worsening: boolean;
  trend_points: number;
  summary: string;
}

export interface LineAssessment {
  line_id: string;
  line_name: string;
  timestamp: string;
  machine_status: string;
  base_risk_score: number;
  trend_adjustment: number;
  final_risk_score: number;
  risk_category: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  triggered_warnings: string[];
  worsening_trends: string[];
  indicators: IndicatorAssessment[];
  trends: TrendSignal[];
  missing_indicators: string[];
  raw_metrics: Record<string, number | string | null>;
  context?: Record<string, number | string | null>;
}

export interface LineAnomaly {
  line_id: string;
  is_anomaly: boolean;
  anomaly_score: number;
  raw_decision_score: number;
  top_anomalous_features: string[];
  feature_zscores: Record<string, number>;
  time_aware_train_rows: number;
  forecast_notes: string[];
  holdout_temp_mae: number | null;
}

export interface SupervisedResult {
  active: boolean;
  status_message: string;
  train_rows: number;
  test_rows: number;
  holdout_f1: number | null;
  holdout_precision: number | null;
  holdout_recall: number | null;
  feature_importances: Record<string, number>;
  line_predicted_labels: Record<string, number>;
}

export interface BusinessImpact {
  line_id: string;
  demand_priority: string;
  measured_target_shortfall_units: number | null;
  measured_commitment_gap_units: number | null;
  measured_scrap_units: number | null;
  measured_downtime_hours: number | null;
  measured_inventory_deficit_pct: number | null;
  measured_supply_delay_hours: number | null;
  estimated_delayed_order_units: number | null;
  estimated_additional_scrap_units: number | null;
  estimated_additional_downtime_hours: number | null;
  estimated_stockout_window_hours: number | null;
  impact_severity: string;
  assumptions: string[];
}

export interface AlertItem {
  alert_id: string;
  line_id: string;
  severity: "CRITICAL" | "HIGH" | "MEDIUM" | "LOW";
  detected_issue: string;
  reason: string;
  recommended_action: string;
  responsible_department: string;
  timestamp: string;
  status: "New" | "Acknowledged" | "In Progress" | "Escalated" | "Resolved";
}

export interface LineContinuityReport {
  line_id: string;
  line_name: string;
  risk_score: number;
  risk_category: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  urgency: string;
  identified_warnings: string[];
  worsening_trends: string[];
  explanation: string;
  potential_consequences: string[];
  recommended_actions: string[];
  responsible_departments: string[];
  anomaly_detected: boolean;
  anomaly_score: number | null;
  escalation_tier: string;
  escalation_path: string[];
  evidence_summary: string[];
  business_impact: BusinessImpact | null;
}

export interface PlantContinuityReport {
  overall_status: string;
  plant_risk_score: number;
  highest_risk_line_id: string;
  highest_risk_score: number;
  highest_risk_category: string;
  executive_summary: string;
  line_reports: LineContinuityReport[];
}

export interface DashboardResponse {
  dataset_meta: {
    dataset_id: string;
    label: string;
    origin_type: string;
    row_count: number;
    line_count: number;
    validation_warnings_json: string[];
    created_at: string;
  };
  kpis: {
    total_lines: number;
    latest_output: number | null;
    latest_target: number | null;
    target_achievement_pct: number | null;
    avg_defect_pct: number | null;
    total_downtime_hours: number | null;
    active_warnings: number;
    high_risk_lines: number;
    overall_plant_risk_status: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
    peak_risk_score: number;
  };
  assessments: LineAssessment[];
  risk_history: Array<{
    timestamp: string;
    line_id: string;
    base_risk_score: number;
    trend_adjustment: number;
    final_risk_score: number;
    risk_category: string;
  }>;
  telemetry_history: Array<Record<string, number | string | null>>;
  ml_summary: {
    line_anomalies: Record<string, LineAnomaly>;
    supervised_result: SupervisedResult;
    model_notes: string[];
  };
  impacts: Record<string, BusinessImpact>;
  alerts: AlertItem[];
  escalations: Array<{
    id: number;
    line_id: string;
    escalation_tier: string;
    escalation_path_json: string[];
    alerts_escalated_count: number;
    triggered_by: string;
    created_at: string;
  }>;
  latest_continuity_report: {
    overall_status: string;
    plant_risk_score: number;
    highest_risk_line_id: string;
    highest_risk_score: number;
    highest_risk_category: string;
    executive_summary: string;
    line_reports_json: LineContinuityReport[];
    created_at: string;
  } | null;
  simulations: Array<{
    id: number;
    line_id: string;
    original_score: number;
    simulated_score: number;
    original_category: string;
    simulated_category: string;
    newly_triggered_json: string[];
    cleared_triggers_json: string[];
    created_at: string;
  }>;
  thresholds: Record<string, number>;
}

export interface TataMotorsMetric {
  metric_id: string;
  category: string;
  indicator_name: string;
  business_segment: string;
  reporting_period: string;
  value: number;
  unit: string;
  prior_period: string | null;
  prior_value: number | null;
  source_document: string;
  source_url: string;
  report_page: string;
  assurance_status: string;
  notes: string | null;
}

export interface TataMotorsPlant {
  site_name: string;
  location: string;
  entity: string;
  rooftop_solar_mwp: number | null;
  cii_water_positive: string;
  cii_zero_waste_to_landfill: string;
  water_stress_status: string;
  notable_disclosed_initiative: string;
  source_document: string;
  source_url: string;
  report_page: string;
}

export interface TataMotorsResponse {
  metrics: TataMotorsMetric[];
  plants: TataMotorsPlant[];
  sources: {
    metadata?: {
      entity?: string;
      corporate_context?: string;
    };
    official_sources?: Array<{
      source_id: string;
      title: string;
      period_covered: string;
      url: string;
      key_pages: string;
    }>;
    historical_series?: {
      standalone_jo_financials_fy23_fy26?: {
        rows: Array<{
          period: string;
          revenue_inr_cr: number;
          ebitda_margin_pct: number;
          auto_roce_pct: number;
        }>;
      };
      cv_segment_volumes_fy25_fy26?: {
        rows: Array<{
          segment_category: string;
          fy25_units: number;
          fy26_units: number;
          fy26_share_pct: number;
        }>;
      };
      quarterly_wholesales_q2_fy27?: {
        rows: Array<{
          period: string;
          total_wholesales: number;
          hcv: number;
          ilmcv: number;
          scv_pu: number;
          cv_passenger: number;
          international_business: number;
        }>;
      };
    };
  };
}
