"""IIPCS — Integrated Industrial Production Continuity System.

Streamlit application providing executive production oversight, line-level telemetry
monitoring, explainable early-warning risk scoring, deterministic Production Continuity
Agent recommendations, alert workflow management, what-if simulation, and CSV ingestion.
"""

from __future__ import annotations

import hashlib
from typing import Any

import pandas as pd
import streamlit as st

from data_generator import REQUIRED_COLUMNS, generate_synthetic_production_data
from data_manager import (
    DataValidationReport,
    get_sample_template_csv_bytes,
    load_built_in_dataset,
    load_uploaded_csv,
)
from production_agent import (
    EarlyWarningAlert,
    analyze_line_continuity,
    generate_alerts_from_assessments,
    run_production_continuity_agent,
)
from predictive_engine import (
    BusinessImpactAssessment,
    PredictiveIntelligenceSummary,
    estimate_line_business_impact,
    run_predictive_intelligence,
)
from risk_engine import (
    LineRiskAssessment,
    RiskThresholds,
    compute_risk_history,
    evaluate_all_lines,
    evaluate_snapshot,
)
from tata_motors_intelligence import (
    chart_tm_multiyear_financials,
    chart_tm_plant_solar,
    chart_tm_quarterly_wholesales,
    chart_tm_segment_volumes,
    get_authorized_log_template_csv_bytes,
    load_tata_motors_metrics,
    load_tata_motors_plants,
    load_tata_motors_sources,
    map_authorized_machine_log,
    read_raw_csv_safely,
    suggest_column_mapping,
)
from visualizations import (
    CATEGORY_COLORS,
    chart_defect_trends,
    chart_disruption_risk_over_time,
    chart_inventory_availability,
    chart_line_history_panel,
    chart_line_indicator_contributions,
    chart_output_vs_target,
    chart_risk_by_line,
    chart_simulator_comparison,
    chart_temperature_trends,
)


st.set_page_config(
    page_title="IIPCS | Industrial Production Continuity",
    page_icon="🏭",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = """
<style>
    .stApp {
        background-color: #0B1120;
        color: #E2E8F0;
    }
    section[data-testid="stSidebar"] {
        background-color: #0F172A;
        border-right: 1px solid #1E293B;
    }
    .iipcs-header {
        background: linear-gradient(135deg, #0F172A 0%, #172554 100%);
        border: 1px solid #1E3A5F;
        border-radius: 10px;
        padding: 16px 22px;
        margin-bottom: 18px;
    }
    .iipcs-title {
        font-size: 1.55rem;
        font-weight: 700;
        color: #F8FAFC;
        margin: 0;
        letter-spacing: 0.3px;
    }
    .iipcs-subtitle {
        font-size: 0.9rem;
        color: #94A3B8;
        margin-top: 4px;
    }
    .kpi-card {
        background-color: #111827;
        border: 1px solid #1E293B;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .kpi-label {
        font-size: 0.78rem;
        text-transform: uppercase;
        letter-spacing: 0.6px;
        color: #94A3B8;
        margin-bottom: 6px;
    }
    .kpi-value {
        font-size: 1.55rem;
        font-weight: 700;
        color: #F8FAFC;
        line-height: 1.15;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #64748B;
        margin-top: 5px;
    }
    .badge {
        display: inline-block;
        padding: 3px 10px;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 700;
        letter-spacing: 0.5px;
    }
    .badge-LOW { background-color: rgba(16, 185, 129, 0.16); color: #34D399; border: 1px solid #10B981; }
    .badge-MEDIUM { background-color: rgba(245, 158, 11, 0.16); color: #FBBF24; border: 1px solid #F59E0B; }
    .badge-HIGH { background-color: rgba(249, 115, 22, 0.18); color: #FB923C; border: 1px solid #F97316; }
    .badge-CRITICAL { background-color: rgba(239, 68, 68, 0.22); color: #F87171; border: 1px solid #EF4444; }
    .line-card {
        background-color: #111827;
        border: 1px solid #1E293B;
        border-radius: 10px;
        padding: 14px 16px;
        margin-bottom: 12px;
    }
    .alert-card-CRITICAL {
        background-color: rgba(127, 29, 29, 0.25);
        border: 1px solid #EF4444;
        border-left: 5px solid #EF4444;
        border-radius: 8px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .alert-card-HIGH {
        background-color: rgba(124, 45, 18, 0.22);
        border: 1px solid #F97316;
        border-left: 5px solid #F97316;
        border-radius: 8px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .alert-card-MEDIUM {
        background-color: rgba(120, 53, 15, 0.20);
        border: 1px solid #F59E0B;
        border-left: 5px solid #F59E0B;
        border-radius: 8px;
        padding: 14px 16px;
        margin-bottom: 10px;
    }
    .agent-box {
        background-color: #0F172A;
        border: 1px solid #1E3A5F;
        border-radius: 10px;
        padding: 16px 20px;
        margin-bottom: 14px;
    }
</style>
"""


def _dataset_signature(df: pd.DataFrame) -> str:
    payload = f"{len(df)}-{list(df.columns)}-{df['timestamp'].max()}-{df['line_id'].nunique()}"
    return hashlib.md5(payload.encode("utf-8")).hexdigest()[:12]


def _init_session_state() -> None:
    if "production_df" not in st.session_state:
        df, report = load_built_in_dataset()
        st.session_state["production_df"] = df
        st.session_state["data_report"] = report
        st.session_state["data_source_label"] = "Built-in Demonstration Dataset (Synthetic)"
        st.session_state["data_origin_type"] = "synthetic_demo"
        st.session_state["dataset_sig"] = _dataset_signature(df)

    if "alert_statuses" not in st.session_state:
        st.session_state["alert_statuses"] = {}

    if "agent_report" not in st.session_state:
        st.session_state["agent_report"] = None


def _fmt_val(val: Any, suffix: str = "", decimals: int = 1) -> str:
    if val is None or pd.isna(val):
        return "N/A"
    if decimals == 0:
        return f"{int(round(float(val))):,}{suffix}"
    return f"{float(val):.{decimals}f}{suffix}"


def _badge_html(category: str) -> str:
    cat = category.upper()
    return f'<span class="badge badge-{cat}">{cat}</span>'


def _kpi_card(label: str, value: str, subtext: str = "", accent: str = "#F8FAFC") -> None:
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-label">{label}</div>
            <div class="kpi-value" style="color:{accent};">{value}</div>
            <div class="kpi-sub">{subtext}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _sync_alerts(assessments: list[LineRiskAssessment]) -> list[EarlyWarningAlert]:
    """Generate alerts once per dataset state and preserve user status edits across reruns."""
    generated = generate_alerts_from_assessments(assessments)
    statuses: dict[str, str] = st.session_state["alert_statuses"]
    for alert in generated:
        if alert.alert_id not in statuses:
            statuses[alert.alert_id] = alert.status
        else:
            alert.status = statuses[alert.alert_id]
    return generated


def _latest_per_line(df: pd.DataFrame) -> pd.DataFrame:
    return (
        df.sort_values("timestamp")
        .groupby("line_id", as_index=False)
        .last()
        .sort_values("line_id")
        .reset_index(drop=True)
    )


def _render_header() -> None:
    st.markdown(
        """
        <div class="iipcs-header">
            <div class="iipcs-title">IIPCS — Integrated Industrial Production Continuity System</div>
            <div class="iipcs-subtitle">
                Early-Warning Risk Intelligence, Explainable Diagnostics &amp; Continuity Response Mechanism
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Page 1: Executive Overview
# ---------------------------------------------------------------------------
def page_executive_overview(
    df: pd.DataFrame,
    assessments: list[LineRiskAssessment],
    alerts: list[EarlyWarningAlert],
    thresholds: RiskThresholds,
) -> None:
    st.subheader("Executive Production Dashboard")
    if st.session_state.get("data_origin_type") == "synthetic_demo":
        st.caption(
            "Telemetry Stream: **Synthetic 4-Line Demonstration Dataset** (for early-warning engine testing). "
            "For verified public company & plant disclosures, open **Tata Motors Industry Intelligence**."
        )
    elif st.session_state.get("data_origin_type") == "authorized_machine_log":
        st.info(
            "Telemetry Stream: **Authorized Plant Machine Log (Mapped CSV)**. "
            "Missing or unmapped machine indicators are preserved as N/A and never manufactured."
        )

    latest_df = _latest_per_line(df)
    risk_history_df = compute_risk_history(df, thresholds=thresholds)

    total_lines = int(latest_df["line_id"].nunique())
    latest_output = float(latest_df["production_output"].dropna().sum()) if latest_df["production_output"].notna().any() else None
    latest_target = float(latest_df["production_target"].dropna().sum()) if latest_df["production_target"].notna().any() else None
    target_ach = (
        (latest_output / latest_target * 100.0)
        if (latest_output is not None and latest_target is not None and latest_target > 0)
        else None
    )
    avg_defect = float(latest_df["defect_rate_pct"].dropna().mean()) if latest_df["defect_rate_pct"].notna().any() else None
    total_downtime = float(latest_df["downtime_hours"].dropna().sum()) if latest_df["downtime_hours"].notna().any() else None
    active_warnings = sum(1 for a in alerts if a.status != "Resolved")
    high_risk_lines = sum(1 for a in assessments if a.risk_category in {"HIGH", "CRITICAL"})

    max_cat = "LOW"
    if any(a.risk_category == "CRITICAL" for a in assessments):
        max_cat = "CRITICAL"
    elif any(a.risk_category == "HIGH" for a in assessments):
        max_cat = "HIGH"
    elif any(a.risk_category == "MEDIUM" for a in assessments):
        max_cat = "MEDIUM"

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        _kpi_card("Total Production Lines", str(total_lines), "Active monitored plant assets", "#22D3EE")
    with c2:
        _kpi_card(
            "Latest Production Output",
            _fmt_val(latest_output, " units", 0),
            f"Combined target: {_fmt_val(latest_target, ' units', 0)}",
        )
    with c3:
        ach_color = (
            "#94A3B8"
            if target_ach is None
            else ("#10B981" if target_ach >= 90 else ("#F59E0B" if target_ach >= 85 else "#EF4444"))
        )
        _kpi_card("Target Achievement", _fmt_val(target_ach, "%", 1), "Plant-wide output efficiency", ach_color)
    with c4:
        def_color = (
            "#94A3B8"
            if avg_defect is None
            else ("#10B981" if avg_defect <= 3.0 else ("#F59E0B" if avg_defect <= 5.0 else "#EF4444"))
        )
        _kpi_card("Average Defect Rate", _fmt_val(avg_defect, "%", 2), "Mean across latest shift", def_color)

    c5, c6, c7, c8 = st.columns(4)
    with c5:
        _kpi_card("Total Machine Downtime", _fmt_val(total_downtime, " hrs", 2), "Latest reporting interval")
    with c6:
        warn_color = "#EF4444" if active_warnings > 0 else "#10B981"
        _kpi_card("Active Warnings", str(active_warnings), "Unresolved early-warning alerts", warn_color)
    with c7:
        hr_color = "#EF4444" if high_risk_lines > 0 else "#10B981"
        _kpi_card("High-Risk Lines", str(high_risk_lines), "Lines in HIGH or CRITICAL risk", hr_color)
    with c8:
        _kpi_card(
            "Overall Plant Risk Status",
            max_cat,
            f"Peak line score: {max((a.final_risk_score for a in assessments), default=0.0):.1f}/100",
            CATEGORY_COLORS[max_cat],
        )

    st.markdown("---")
    r1_c1, r1_c2 = st.columns(2)
    with r1_c1:
        st.plotly_chart(chart_output_vs_target(latest_df), use_container_width=True)
    with r1_c2:
        st.plotly_chart(chart_risk_by_line(assessments), use_container_width=True)

    r2_c1, r2_c2 = st.columns(2)
    with r2_c1:
        st.plotly_chart(
            chart_temperature_trends(df, temp_threshold=thresholds.temp_warning_c),
            use_container_width=True,
        )
    with r2_c2:
        st.plotly_chart(
            chart_defect_trends(df, defect_threshold=thresholds.defect_warning_pct),
            use_container_width=True,
        )

    r3_c1, r3_c2 = st.columns(2)
    with r3_c1:
        st.plotly_chart(
            chart_inventory_availability(latest_df, inv_threshold=thresholds.inventory_warning_pct),
            use_container_width=True,
        )
    with r3_c2:
        st.plotly_chart(chart_disruption_risk_over_time(risk_history_df), use_container_width=True)

    st.markdown("### Production Line Status Summary")
    summary_rows = []
    for a in assessments:
        m = a.raw_metrics
        summary_rows.append(
            {
                "Line ID": a.line_id,
                "Area": a.line_name,
                "Status": a.machine_status,
                "Risk Score": a.final_risk_score,
                "Risk Category": a.risk_category,
                "Temp (°C)": m["machine_temp_c"],
                "Downtime (h)": m["downtime_hours"],
                "Defect (%)": m["defect_rate_pct"],
                "Inventory (%)": m["inventory_pct"],
                "Workers (%)": m["worker_availability_pct"],
                "Maint. Overdue": m["maintenance_overdue"],
                "Target Ach (%)": m["target_achievement_pct"],
                "Active Triggers": len(a.triggered_warnings),
            }
        )
    st.dataframe(pd.DataFrame(summary_rows), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Page 2: Production Monitoring
# ---------------------------------------------------------------------------
def page_production_monitoring(
    df: pd.DataFrame,
    assessments: list[LineRiskAssessment],
    predictive_summary: PredictiveIntelligenceSummary,
    latest_rows_by_line: dict[str, dict[str, Any]],
) -> None:
    st.subheader("Production Line Monitoring")
    st.caption("Real-time view of the latest loaded telemetry snapshot and historical trend per line.")

    # Overview cards across all lines
    cols = st.columns(min(4, max(1, len(assessments))))
    for idx, a in enumerate(assessments):
        with cols[idx % len(cols)]:
            m = a.raw_metrics
            color = CATEGORY_COLORS.get(a.risk_category, "#22D3EE")
            st.markdown(
                f"""
                <div class="line-card" style="border-top: 3px solid {color};">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <strong style="font-size:1.05rem;">{a.line_id}</strong>
                        {_badge_html(a.risk_category)}
                    </div>
                    <div style="color:#94A3B8;font-size:0.82rem;margin:4px 0 8px 0;">{a.line_name} • {a.machine_status}</div>
                    <div style="font-size:0.86rem;">
                        Risk Score: <strong style="color:{color};">{a.final_risk_score:.1f}/100</strong><br/>
                        Temp: <strong>{_fmt_val(m['machine_temp_c'], '°C', 1)}</strong> | Defect: <strong>{_fmt_val(m['defect_rate_pct'], '%', 2)}</strong><br/>
                        Inventory: <strong>{_fmt_val(m['inventory_pct'], '%', 1)}</strong> | Output: <strong>{_fmt_val(m['production_output'], '', 0)}/{_fmt_val(m['production_target'], '', 0)}</strong>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    line_ids = [a.line_id for a in assessments]
    default_idx = line_ids.index("Line 02") if "Line 02" in line_ids else 0
    selected_line = st.selectbox("Select Production Line for Detailed Inspection", line_ids, index=default_idx)

    assessment = next(a for a in assessments if a.line_id == selected_line)
    m = assessment.raw_metrics
    line_df = df[df["line_id"] == selected_line].sort_values("timestamp")

    st.markdown(
        f"### {assessment.line_id} — {assessment.line_name} &nbsp; {_badge_html(assessment.risk_category)}",
        unsafe_allow_html=True,
    )

    m1, m2, m3, m4 = st.columns(4)
    with m1:
        _kpi_card("Machine Status", assessment.machine_status, f"Last reading: {assessment.timestamp}")
        _kpi_card("Machine Temperature", _fmt_val(m["machine_temp_c"], " °C", 1), "Threshold: > 80.0 °C")
        _kpi_card("Downtime Hours", _fmt_val(m["downtime_hours"], " hrs", 2), "Threshold: > 2.0 hrs")
    with m2:
        _kpi_card("Quality Defect Rate", _fmt_val(m["defect_rate_pct"], " %", 2), "Threshold: > 5.0 %")
        _kpi_card("Material Inventory", _fmt_val(m["inventory_pct"], " %", 1), "Threshold: < 20.0 %")
        _kpi_card("Worker Availability", _fmt_val(m["worker_availability_pct"], " %", 1), "Threshold: < 80.0 %")
    with m3:
        maint_label = (
            "Overdue"
            if m["maintenance_overdue"] == "Yes"
            else ("Up to Date" if m["maintenance_overdue"] == "No" else "Not Reported")
        )
        _kpi_card("Maintenance Status", maint_label, f"Overdue flag: {m['maintenance_overdue']}")
        _kpi_card("Production Output", _fmt_val(m["production_output"], " units", 0), f"Target: {_fmt_val(m['production_target'], ' units', 0)}")
        _kpi_card("Target Achievement", _fmt_val(m["target_achievement_pct"], " %", 1), "Threshold: < 85.0 %")
    with m4:
        score_color = CATEGORY_COLORS[assessment.risk_category]
        anom = predictive_summary.line_anomalies.get(selected_line)
        anom_str = (
            f"ML Anomaly: {'YES' if anom.is_anomaly else 'Normal'} ({anom.anomaly_score:.1f}/100)"
            if anom
            else "ML Anomaly: N/A"
        )
        _kpi_card(
            "Composite Risk Score",
            f"{assessment.final_risk_score:.1f} / 100",
            f"Base: {assessment.base_risk_score:.1f} + Trend: +{assessment.trend_adjustment:.1f} | {anom_str}",
            score_color,
        )
        row_ctx = latest_rows_by_line.get(selected_line, {})
        shift_val = row_ctx.get("shift_id", "N/A")
        prio_val = row_ctx.get("demand_priority", "Standard")
        delay_val = _fmt_val(row_ctx.get("supply_delay_hours"), " hrs", 1)
        commit_val = _fmt_val(row_ctx.get("delivery_commitment_units"), " units", 0)
        constraint_val = row_ctx.get("line_constraint", "None recorded")
        st.info(
            f"**Shift:** {shift_val} | **Priority:** {prio_val} (Commitment: {commit_val}) | "
            f"**Supply Delay:** {delay_val}\n\n"
            f"**Line Constraint:** {constraint_val}\n\n"
            f"**Operational Issue Notes:** {m['issue_notes']}"
        )

    left, right = st.columns(2)
    with left:
        st.plotly_chart(chart_line_indicator_contributions(assessment), use_container_width=True)
    with right:
        st.plotly_chart(chart_line_history_panel(line_df, selected_line), use_container_width=True)

    with st.expander(f"View Historical Telemetry Log ({selected_line})"):
        st.dataframe(line_df.sort_values("timestamp", ascending=False), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Page 3: Risk & Early Warnings
# ---------------------------------------------------------------------------
def _on_alert_status_change(alert_id: str) -> None:
    key = f"status_select_{alert_id}"
    if key in st.session_state:
        st.session_state["alert_statuses"][alert_id] = st.session_state[key]


def page_risk_and_warnings(
    assessments: list[LineRiskAssessment],
    alerts: list[EarlyWarningAlert],
    predictive_summary: PredictiveIntelligenceSummary,
    impacts_by_line: dict[str, BusinessImpactAssessment],
) -> None:
    st.subheader("Integrated Early-Warning Mechanism & Predictive Intelligence")
    st.info(
        "**Methodological Transparency:** Risk scores combine an explainable, rule-based normalized "
        "severity engine (0–100) with time-aware **Isolation Forest** anomaly detection. Supervised "
        "Random Forest activates only when labelled historical disruption outcomes exist—never fabricating "
        "training accuracy or probabilities."
    )

    tab_alerts, tab_scoring, tab_ml, tab_impact = st.tabs(
        [
            "Early-Warning Alerts Center",
            "Explainable Risk Scoring Matrix",
            "ML Predictive Intelligence",
            "Business Impact Assessment",
        ]
    )

    with tab_alerts:
        total_alerts = len(alerts)
        crit_alerts = sum(1 for a in alerts if a.severity == "CRITICAL" and a.status != "Resolved")
        in_prog = sum(1 for a in alerts if a.status == "In Progress")
        resolved = sum(1 for a in alerts if a.status == "Resolved")

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            _kpi_card("Total Generated Alerts", str(total_alerts), "Deduplicated across lines")
        with k2:
            _kpi_card("Active Critical Alerts", str(crit_alerts), "Immediate attention needed", "#EF4444" if crit_alerts else "#10B981")
        with k3:
            _kpi_card("In Progress", str(in_prog), "Being remediated", "#22D3EE")
        with k4:
            _kpi_card("Resolved", str(resolved), "Closed in current session", "#10B981")

        f1, f2, f3 = st.columns(3)
        with f1:
            sev_filter = st.multiselect(
                "Filter by Severity",
                ["CRITICAL", "HIGH", "MEDIUM"],
                default=["CRITICAL", "HIGH", "MEDIUM"],
            )
        with f2:
            status_filter = st.multiselect(
                "Filter by Status",
                ["New", "Acknowledged", "In Progress", "Escalated", "Resolved"],
                default=["New", "Acknowledged", "In Progress", "Escalated", "Resolved"],
            )
        with f3:
            line_options = sorted({a.line_id for a in alerts})
            line_filter = st.multiselect("Filter by Line", line_options, default=line_options)

        filtered = [
            a
            for a in alerts
            if a.severity in sev_filter and a.status in status_filter and a.line_id in line_filter
        ]

        if not filtered:
            st.success("No alerts match the selected filter criteria.")
        else:
            status_choices = ["New", "Acknowledged", "In Progress", "Escalated", "Resolved"]
            for alert in filtered:
                card_cls = f"alert-card-{alert.severity}"
                col_info, col_ctrl = st.columns([4, 1.3])
                with col_info:
                    st.markdown(
                        f"""
                        <div class="{card_cls}">
                            <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:6px;">
                                <span><strong>{alert.alert_id}</strong> &nbsp;|&nbsp; <strong>{alert.line_id}</strong> &nbsp;|&nbsp; {_badge_html(alert.severity)}</span>
                                <span style="font-size:0.8rem;color:#94A3B8;">{alert.timestamp}</span>
                            </div>
                            <div style="font-size:0.95rem;font-weight:600;color:#F8FAFC;margin-bottom:4px;">
                                {alert.detected_issue}
                            </div>
                            <div style="font-size:0.85rem;color:#CBD5E1;margin-bottom:4px;">
                                <strong>Reason:</strong> {alert.reason}
                            </div>
                            <div style="font-size:0.85rem;color:#A5F3FC;">
                                <strong>Recommended Action:</strong> {alert.recommended_action}
                                &nbsp;•&nbsp; <em>Dept: {alert.responsible_department}</em>
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with col_ctrl:
                    current_idx = status_choices.index(alert.status) if alert.status in status_choices else 0
                    st.selectbox(
                        f"Status ({alert.alert_id})",
                        status_choices,
                        index=current_idx,
                        key=f"status_select_{alert.alert_id}",
                        on_change=_on_alert_status_change,
                        args=(alert.alert_id,),
                    )

    with tab_scoring:
        line_ids = [a.line_id for a in assessments]
        sel_idx = line_ids.index("Line 02") if "Line 02" in line_ids else 0
        sel_line = st.selectbox("Inspect Risk Breakdown for Line", line_ids, index=sel_idx, key="risk_matrix_line")
        a = next(item for item in assessments if item.line_id == sel_line)

        s1, s2, s3, s4 = st.columns(4)
        with s1:
            _kpi_card("Base Risk Score", f"{a.base_risk_score:.1f} / 100", "Normalized indicator sum")
        with s2:
            _kpi_card("Trend Adjustment", f"+{a.trend_adjustment:.1f}", f"{len(a.worsening_trends)} worsening trend(s)")
        with s3:
            _kpi_card("Final Risk Score", f"{a.final_risk_score:.1f} / 100", "Capped at 100.0", CATEGORY_COLORS[a.risk_category])
        with s4:
            _kpi_card("Risk Category", a.risk_category, "0-29 LOW | 30-59 MED | 60-79 HIGH | 80+ CRIT", CATEGORY_COLORS[a.risk_category])

        ind_rows = [
            {
                "Indicator": ind.label,
                "Observed": "Missing" if ind.is_missing else f"{ind.value}{ind.unit}",
                "Warning Threshold": ind.threshold_desc,
                "Weight": ind.weight,
                "Normalized Severity": ind.normalized_severity,
                "Weighted Points": ind.weighted_points,
                "Triggered": "YES" if ind.triggered else "No",
                "Explanation": ind.explanation,
            }
            for ind in a.indicators
        ]
        st.dataframe(pd.DataFrame(ind_rows), use_container_width=True, hide_index=True)

        st.markdown("#### Historical Trend Signals (Recent vs. Prior Window)")
        trend_rows = [
            {
                "Metric": t.label,
                "Prior Window Avg": f"{t.previous_avg:.2f}{t.unit}",
                "Recent Window Avg": f"{t.recent_avg:.2f}{t.unit}",
                "Delta": f"{t.delta:+.2f}{t.unit}",
                "Worsening": "YES" if t.worsening else "No",
                "Trend Points": t.trend_points,
                "Assessment": t.summary,
            }
            for t in a.trends
        ]
        st.dataframe(pd.DataFrame(trend_rows), use_container_width=True, hide_index=True)

    with tab_ml:
        st.markdown("### Time-Aware Isolation Forest Anomaly Detection")
        for note in predictive_summary.model_notes:
            st.caption(note)

        anom_rows = []
        for a in assessments:
            anom = predictive_summary.line_anomalies.get(a.line_id)
            if anom is None:
                continue
            anom_rows.append(
                {
                    "Line ID": anom.line_id,
                    "ML Anomaly": "ANOMALY" if anom.is_anomaly else "Normal",
                    "Isolation Intensity (0-100)": anom.anomaly_score,
                    "Decision Score": anom.raw_decision_score,
                    "Baseline Train Rows": anom.time_aware_train_rows,
                    "Holdout Temp MAE (°C)": anom.holdout_temp_mae if anom.holdout_temp_mae is not None else "N/A",
                    "Top Feature Attributions": ", ".join(anom.top_anomalous_features) or "Within baseline SD",
                    "Time-Aware Trend Note": anom.forecast_notes[0] if anom.forecast_notes else "",
                }
            )
        if anom_rows:
            st.dataframe(pd.DataFrame(anom_rows), use_container_width=True, hide_index=True)

        st.markdown("### Conditional Supervised Classifier (Random Forest)")
        sup = predictive_summary.supervised_result
        if sup.active:
            st.success(sup.status_message)
            m_col1, m_col2, m_col3 = st.columns(3)
            with m_col1:
                _kpi_card("Chronological Holdout F1", f"{sup.holdout_f1:.3f}", f"{sup.train_rows} train / {sup.test_rows} test")
            with m_col2:
                _kpi_card("Precision", f"{sup.holdout_precision:.3f}", "Out-of-time evaluation")
            with m_col3:
                _kpi_card("Recall", f"{sup.holdout_recall:.3f}", "Out-of-time evaluation")
            if sup.feature_importances:
                st.dataframe(
                    pd.DataFrame(
                        [{"Feature": k, "RF Importance": v} for k, v in sup.feature_importances.items()]
                    ),
                    use_container_width=True,
                    hide_index=True,
                )
        else:
            st.warning(sup.status_message)

    with tab_impact:
        st.markdown("### Business Impact Assessment (Measured vs. Estimated)")
        st.caption(
            "Strictly distinguishes **Measured Impact** (directly observed in current shift data) from "
            "**Estimated Impact** (transparent rule-based next-shift projection if unmitigated)."
        )
        imp_rows = []
        for a in assessments:
            imp = impacts_by_line.get(a.line_id)
            if imp is None:
                continue
            imp_rows.append(
                {
                    "Line ID": imp.line_id,
                    "Demand Priority": imp.demand_priority,
                    "Impact Severity": imp.impact_severity,
                    "Measured Target Shortfall (units)": _fmt_val(imp.measured_target_shortfall_units, "", 0),
                    "Measured Commitment Gap (units)": _fmt_val(imp.measured_commitment_gap_units, "", 0),
                    "Measured Scrap (units)": _fmt_val(imp.measured_scrap_units, "", 1),
                    "Measured Downtime (hrs)": _fmt_val(imp.measured_downtime_hours, "", 2),
                    "Measured Supply Delay (hrs)": _fmt_val(imp.measured_supply_delay_hours, "", 1),
                    "Est. Delayed Orders (units)": _fmt_val(imp.estimated_delayed_order_units, "", 0),
                    "Est. Next-Shift Scrap (units)": _fmt_val(imp.estimated_additional_scrap_units, "", 1),
                    "Est. Additional Downtime (hrs)": _fmt_val(imp.estimated_additional_downtime_hours, "", 2),
                    "Est. Stockout Window (hrs)": _fmt_val(imp.estimated_stockout_window_hours, "", 1),
                }
            )
        if imp_rows:
            st.dataframe(pd.DataFrame(imp_rows), use_container_width=True, hide_index=True)

        with st.expander("View Transparent Estimation Assumptions by Line"):
            for a in assessments:
                imp = impacts_by_line.get(a.line_id)
                if imp and imp.assumptions:
                    st.markdown(f"**{imp.line_id} ({imp.impact_severity}):**")
                    for assump in imp.assumptions:
                        st.markdown(f"- {assump}")


# ---------------------------------------------------------------------------
# Page 4: Production Continuity Agent
# ---------------------------------------------------------------------------
def _escalate_line_alerts(line_id: str, alerts: list[EarlyWarningAlert]) -> None:
    statuses: dict[str, str] = st.session_state["alert_statuses"]
    for alert in alerts:
        if alert.line_id == line_id and alert.status != "Resolved":
            statuses[alert.alert_id] = "Escalated"


def page_production_continuity_agent(
    assessments: list[LineRiskAssessment],
    alerts: list[EarlyWarningAlert],
    predictive_summary: PredictiveIntelligenceSummary,
    latest_rows_by_line: dict[str, dict[str, Any]],
    impacts_by_line: dict[str, BusinessImpactAssessment],
) -> None:
    st.subheader("Production Continuity Agent")
    st.caption(
        "Integrated decision-support assistant combining ML anomaly detection, explainable risk scores, "
        "historical trends, shift/supply/commitment context, business impact, and escalation workflows."
    )

    col_btn, col_info = st.columns([1.4, 3.6])
    with col_btn:
        analyze_clicked = st.button(
            "Analyze Production",
            type="primary",
            use_container_width=True,
        )
    with col_info:
        st.markdown(
            "Click **Analyze Production** to evaluate all currently loaded production lines "
            "and generate a prioritized operational continuity report."
        )

    if analyze_clicked:
        st.session_state["agent_report"] = run_production_continuity_agent(
            assessments,
            anomalies_by_line=predictive_summary.line_anomalies,
            latest_rows_by_line=latest_rows_by_line,
            impacts_by_line=impacts_by_line,
        )

    report = st.session_state.get("agent_report")
    if report is None:
        st.info("Press **Analyze Production** above to generate the full plant continuity report.")
        return

    # Refresh report automatically if dataset signature changed while report already open
    st.markdown(
        f"""
        <div class="agent-box">
            <div style="font-size:0.8rem;text-transform:uppercase;color:#22D3EE;letter-spacing:0.6px;">
                Plant Continuity Assessment
            </div>
            <h3 style="margin:6px 0;color:#F8FAFC;">{report.overall_status}</h3>
            <p style="color:#CBD5E1;margin-bottom:6px;">{report.executive_summary}</p>
            <div style="font-size:0.88rem;color:#94A3B8;">
                Highest-Risk Line: <strong style="color:#F8FAFC;">{report.highest_risk_line_id}</strong>
                ({report.highest_risk_score:.1f}/100 — {_badge_html(report.highest_risk_category)})
                &nbsp;|&nbsp; Plant Average Score: <strong>{report.plant_risk_score:.1f}/100</strong>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### Prioritized Line Action Plans")
    for lr in report.line_reports:
        color = CATEGORY_COLORS.get(lr.risk_category, "#22D3EE")
        with st.container():
            st.markdown(
                f"""
                <div class="line-card" style="border-left: 4px solid {color};">
                    <div style="display:flex;justify-content:space-between;align-items:center;">
                        <span style="font-size:1.08rem;font-weight:700;">{lr.line_id} — {lr.line_name}</span>
                        <span>{_badge_html(lr.risk_category)} &nbsp; <strong>{lr.risk_score:.1f}/100</strong> &nbsp; • &nbsp; Urgency: <strong style="color:#22D3EE;">{lr.urgency}</strong></span>
                    </div>
                    <p style="margin:10px 0 8px 0;color:#E2E8F0;">{lr.explanation}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
            c1, c2, c3 = st.columns(3)
            with c1:
                st.markdown("**Identified Warnings & Trends**")
                if lr.identified_warnings:
                    for w in lr.identified_warnings:
                        st.markdown(f"- ⚠️ {w}")
                else:
                    st.markdown("- ✅ No threshold breaches")
                for wt in lr.worsening_trends:
                    st.markdown(f"- 📈 {wt}")
            with c2:
                st.markdown("**Potential Operational Consequences**")
                for cons in lr.potential_consequences:
                    st.markdown(f"- {cons}")
            with c3:
                st.markdown("**Prioritized Corrective Actions**")
                for i, act in enumerate(lr.recommended_actions, start=1):
                    st.markdown(f"{i}. {act}")
                st.caption(f"Responsible: {', '.join(lr.responsible_departments)}")

            ev_col, imp_col, esc_col = st.columns([1.4, 1.3, 1.3])
            with ev_col:
                st.markdown("**Observed Dataset Evidence**")
                for ev in lr.evidence_summary or ["Nominal operating telemetry."]:
                    st.markdown(f"- {ev}")
            with imp_col:
                st.markdown("**Measured vs. Estimated Impact**")
                imp = lr.business_impact
                if imp:
                    st.markdown(
                        f"- *Measured:* Shortfall **{_fmt_val(imp.measured_target_shortfall_units, ' u', 0)}**, "
                        f"Scrap **{_fmt_val(imp.measured_scrap_units, ' u', 1)}**, "
                        f"Downtime **{_fmt_val(imp.measured_downtime_hours, 'h', 2)}**"
                    )
                    st.markdown(
                        f"- *Estimated:* Delayed orders **{_fmt_val(imp.estimated_delayed_order_units, ' u', 0)}**, "
                        f"Next-shift scrap **{_fmt_val(imp.estimated_additional_scrap_units, ' u', 1)}**, "
                        f"Stockout window **{_fmt_val(imp.estimated_stockout_window_hours, 'h', 1)}**"
                    )
            with esc_col:
                st.markdown(f"**Escalation Workflow:** `{lr.escalation_tier}`")
                for step in lr.escalation_path:
                    st.markdown(f"- {step}")
                if lr.risk_category in {"MEDIUM", "HIGH", "CRITICAL"}:
                    st.button(
                        f"Escalate {lr.line_id} Alerts",
                        key=f"esc_btn_{lr.line_id}",
                        on_click=_escalate_line_alerts,
                        args=(lr.line_id, alerts),
                    )


# ---------------------------------------------------------------------------
# Page 5: Scenario Simulator
# ---------------------------------------------------------------------------
def _set_simulator_values(values: dict[str, Any]) -> None:
    def _num(val: Any, fallback: float) -> float:
        return fallback if (val is None or pd.isna(val)) else float(val)

    st.session_state["sim_temp"] = _num(values.get("machine_temp_c"), 70.0)
    st.session_state["sim_down"] = _num(values.get("downtime_hours"), 0.5)
    st.session_state["sim_defect"] = _num(values.get("defect_rate_pct"), 2.0)
    st.session_state["sim_inv"] = _num(values.get("inventory_pct"), 60.0)
    st.session_state["sim_worker"] = _num(values.get("worker_availability_pct"), 90.0)
    maint_raw = str(values.get("maintenance_overdue", "No"))
    st.session_state["sim_maint"] = maint_raw if maint_raw in {"Yes", "No"} else "No"
    st.session_state["sim_output"] = int(round(_num(values.get("production_output"), 900.0)))


def page_scenario_simulator(
    df: pd.DataFrame,
    assessments: list[LineRiskAssessment],
    thresholds: RiskThresholds,
) -> None:
    st.subheader("What-If Production Disruption Simulator")
    st.caption(
        "Adjust operational parameters to simulate emerging disruptions or recovery interventions "
        "and observe immediate risk score recalculation."
    )

    line_ids = [a.line_id for a in assessments]
    default_idx = line_ids.index("Line 02") if "Line 02" in line_ids else 0
    selected_line = st.selectbox("Select Production Line to Simulate", line_ids, index=default_idx, key="sim_line_select")

    baseline_assessment = next(a for a in assessments if a.line_id == selected_line)
    bm = baseline_assessment.raw_metrics
    line_history = df[df["line_id"] == selected_line].sort_values("timestamp")

    # Initialize or sync simulator controls when switching lines
    if st.session_state.get("sim_active_line") != selected_line:
        _set_simulator_values(bm)
        st.session_state["sim_active_line"] = selected_line

    healthy_preset = {
        "machine_temp_c": 68.0,
        "downtime_hours": 0.2,
        "defect_rate_pct": 1.5,
        "inventory_pct": 80.0,
        "worker_availability_pct": 95.0,
        "maintenance_overdue": "No",
        "production_output": int(round(float(bm["production_target"] or 1000))),
    }

    b1, b2, b3 = st.columns([1.2, 1.4, 2.4])
    with b1:
        st.button(
            "Reset to Baseline",
            on_click=_set_simulator_values,
            args=(bm,),
            use_container_width=True,
        )
    with b2:
        st.button(
            "Restore Normal Conditions",
            on_click=_set_simulator_values,
            args=(healthy_preset,),
            use_container_width=True,
        )
    with b3:
        include_trends = st.checkbox(
            "Include Historical Trend Adjustment",
            value=True,
            help="When checked, adds the line's historical worsening trend adjustment (set to 0 when normal conditions are restored).",
        )

    col_controls, col_results = st.columns([1.15, 1.45])
    with col_controls:
        st.markdown("#### Simulated Parameters")
        sim_temp = st.slider("Machine Temperature (°C)", 45.0, 115.0, step=0.5, key="sim_temp")
        sim_down = st.slider("Downtime Hours (hrs)", 0.0, 8.0, step=0.1, key="sim_down")
        sim_defect = st.slider("Defect Rate (%)", 0.0, 15.0, step=0.1, key="sim_defect")
        sim_inv = st.slider("Inventory Availability (%)", 0.0, 100.0, step=0.5, key="sim_inv")
        sim_worker = st.slider("Worker Availability (%)", 40.0, 100.0, step=1.0, key="sim_worker")
        sim_maint = st.selectbox("Maintenance Overdue", ["No", "Yes"], key="sim_maint")
        target_units = int(round(float(bm["production_target"] or 1000)))
        sim_output = st.slider(
            f"Production Output (Target: {target_units} units)",
            min_value=0,
            max_value=max(1200, int(target_units * 1.25)),
            step=10,
            key="sim_output",
        )

    sim_snapshot = {
        "line_id": baseline_assessment.line_id,
        "line_name": baseline_assessment.line_name,
        "timestamp": baseline_assessment.timestamp,
        "machine_status": "Degraded" if (sim_temp > 80 or sim_defect > 5 or sim_inv < 20) else "Running",
        "machine_temp_c": sim_temp,
        "downtime_hours": sim_down,
        "defect_rate_pct": sim_defect,
        "inventory_pct": sim_inv,
        "worker_availability_pct": sim_worker,
        "maintenance_overdue": sim_maint,
        "production_output": sim_output,
        "production_target": target_units,
        "issue_notes": "Simulated scenario parameters.",
    }

    # If parameters have been restored within normal bounds across all indicators, omit worsening penalty
    all_normal = (
        sim_temp <= thresholds.temp_warning_c
        and sim_down <= thresholds.downtime_warning_h
        and sim_defect <= thresholds.defect_warning_pct
        and sim_inv >= thresholds.inventory_warning_pct
        and sim_worker >= thresholds.worker_warning_pct
        and sim_maint == "No"
        and (sim_output / max(1, target_units) * 100.0) >= thresholds.target_warning_pct
    )
    sim_history = line_history if (include_trends and not all_normal) else None
    sim_assessment = evaluate_snapshot(sim_snapshot, history_df=sim_history, thresholds=thresholds)
    sim_report = analyze_line_continuity(sim_assessment)

    orig_score = baseline_assessment.final_risk_score
    new_score = sim_assessment.final_risk_score
    delta_score = new_score - orig_score

    orig_triggers = set(baseline_assessment.triggered_warnings)
    new_triggers = set(sim_assessment.triggered_warnings)
    newly_triggered = sorted(new_triggers - orig_triggers)
    cleared_triggers = sorted(orig_triggers - new_triggers)

    with col_results:
        r1, r2, r3 = st.columns(3)
        with r1:
            _kpi_card(
                "Original Risk Score",
                f"{orig_score:.1f} / 100",
                f"Category: {baseline_assessment.risk_category}",
                CATEGORY_COLORS[baseline_assessment.risk_category],
            )
        with r2:
            _kpi_card(
                "Simulated Risk Score",
                f"{new_score:.1f} / 100",
                f"Category: {sim_assessment.risk_category}",
                CATEGORY_COLORS[sim_assessment.risk_category],
            )
        with r3:
            d_color = "#EF4444" if delta_score > 0 else ("#10B981" if delta_score < 0 else "#94A3B8")
            _kpi_card(
                "Score Change",
                f"{delta_score:+.1f} pts",
                f"{baseline_assessment.risk_category} → {sim_assessment.risk_category}",
                d_color,
            )

        st.plotly_chart(chart_simulator_comparison(orig_score, new_score), use_container_width=True)

        if newly_triggered:
            st.error("**Newly Triggered Warning Conditions:** " + ", ".join(newly_triggered))
        if cleared_triggers:
            st.success("**Resolved Warning Conditions:** " + ", ".join(cleared_triggers))

        st.markdown("#### Simulated Continuity Recommendations")
        st.markdown(sim_report.explanation)
        for idx, act in enumerate(sim_report.recommended_actions, start=1):
            st.markdown(f"{idx}. {act}")


# ---------------------------------------------------------------------------
# Page 6: Data Management
# ---------------------------------------------------------------------------
def page_data_management(df: pd.DataFrame) -> None:
    st.subheader("Production Data Management")
    st.caption("Load built-in demonstration data, download a CSV template, or upload custom manufacturing records.")

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Built-in Demonstration Dataset")
        if st.button("Load Built-in Demonstration Data", type="primary"):
            demo_df, report = load_built_in_dataset()
            st.session_state["production_df"] = demo_df
            st.session_state["data_report"] = report
            st.session_state["data_source_label"] = "Built-in Demonstration Dataset (Synthetic)"
            st.session_state["data_origin_type"] = "synthetic_demo"
            st.session_state["dataset_sig"] = _dataset_signature(demo_df)
            st.session_state["alert_statuses"] = {}
            st.session_state["agent_report"] = None
            st.session_state.pop("sim_active_line", None)
            st.success("Loaded built-in 4-line demonstration dataset.")
            st.rerun()

        st.download_button(
            label="Download Sample CSV Template",
            data=get_sample_template_csv_bytes(),
            file_name="iipcs_sample_template.csv",
            mime="text/csv",
        )

    with c2:
        st.markdown("#### Upload Custom Production CSV")
        uploaded = st.file_uploader("Upload CSV matching the IIPCS schema", type=["csv"])
        if uploaded is not None:
            file_key = f"{uploaded.name}:{uploaded.size}"
            if st.session_state.get("last_uploaded_key") != file_key:
                up_df, up_report = load_uploaded_csv(uploaded)
                if not up_report.is_valid:
                    for err in up_report.errors:
                        st.error(err)
                else:
                    st.session_state["last_uploaded_key"] = file_key
                    st.session_state["production_df"] = up_df
                    st.session_state["data_report"] = up_report
                    st.session_state["data_source_label"] = f"Uploaded: {uploaded.name}"
                    st.session_state["data_origin_type"] = "uploaded_csv"
                    st.session_state["dataset_sig"] = _dataset_signature(up_df)
                    st.session_state["alert_statuses"] = {}
                    st.session_state["agent_report"] = None
                    st.session_state.pop("sim_active_line", None)
                    st.rerun()

    report: DataValidationReport = st.session_state["data_report"]
    st.markdown("---")
    st.markdown(f"**Active Dataset:** `{st.session_state['data_source_label']}` • **{len(df)}** rows • **{df['line_id'].nunique()}** lines")
    if report.warnings:
        for w in report.warnings:
            st.warning(w)

    st.markdown("#### Required CSV Schema")
    st.code(", ".join(REQUIRED_COLUMNS), language="text")

    st.markdown("#### Active Production Data Preview (Most Recent 20 Rows)")
    st.dataframe(df.sort_values(["timestamp", "line_id"], ascending=[False, True]).head(20), use_container_width=True, hide_index=True)


# ---------------------------------------------------------------------------
# Page 7: Tata Motors Industry Intelligence
# ---------------------------------------------------------------------------
def page_tata_motors_intelligence() -> None:
    st.subheader("Tata Motors Industry Intelligence (Commercial Vehicles)")
    st.info(
        "**Verified Public Data vs. Machine Telemetry Separation:** All figures on this page come strictly "
        "from official Tata Motors Limited (Commercial Vehicles) public filings — the 2nd Integrated Annual "
        "Report FY2025-26, KPMG BRSR Core Reasonable Assurance Report, Corporate Presentation 2026, and Q2 FY27 "
        "Investor Presentation. These company- and plant-level disclosures are kept strictly separate from the "
        "synthetic 4-line machine sensor dataset used to test the early-warning engine."
    )

    metrics_df = load_tata_motors_metrics()
    plants_df = load_tata_motors_plants()
    sources = load_tata_motors_sources()

    if metrics_df.empty or not sources:
        st.error("Official Tata Motors datasets were not found in `official_data/`.")
        return

    tab_overview, tab_mfg, tab_registry, tab_mapper = st.tabs(
        [
            "Company & Operational Overview",
            "Manufacturing Footprint & BRSR",
            "Verified Metrics & Source Citations",
            "Authorized Machine Log Mapper",
        ]
    )

    with tab_overview:
        st.caption(
            f"**Corporate Entity Context:** {sources.get('metadata', {}).get('corporate_context', '')}"
        )

        k1, k2, k3, k4 = st.columns(4)
        with k1:
            _kpi_card("FY26 Consolidated Revenue", "₹83,855 Cr", "+9.8% vs FY25 (₹76,359 Cr) | IAR p.8", "#22D3EE")
        with k2:
            _kpi_card("FY26 CV Sales Volume", "435,227 units", "+13.1% vs FY25 (384,704) | IAR p.213", "#10B981")
        with k3:
            _kpi_card("FY26 EBITDA Margin", "12.3%", "Auto ROCE: 72.3% | IAR p.8-9", "#F8FAFC")
        with k4:
            _kpi_card("H1 FY27 VAHAN Share", "36.2%", "Up +110 bps vs FY26 (35.1%) | Q2 FY27 Slide 14", "#22D3EE")

        k5, k6, k7, k8 = st.columns(4)
        with k5:
            _kpi_card("Renewable Electricity", "51.0%", "181 Mn kWh in CV ops (RE100 2030) | IAR p.59", "#10B981")
        with k6:
            _kpi_card("Safety LTIFR (FY26)", "0.13 / 0.14", "Employees 0.13 | Workers 0.14 (BRSR P3 E11)", "#10B981")
        with k7:
            _kpi_card("Workplace Fatalities", "0 (Zero)", "FY26 Employees & Workers (vs 1 in FY25 Q2-Q4)", "#10B981")
        with k8:
            _kpi_card("India Manufacturing Sites", "11 Sites", "3 R&D sites | 59.9 MWp Rooftop Solar | IAR p.7,192", "#F8FAFC")

        st.markdown("---")
        c_left, c_right = st.columns(2)
        with c_left:
            st.plotly_chart(chart_tm_multiyear_financials(sources), use_container_width=True)
        with c_right:
            st.plotly_chart(chart_tm_segment_volumes(sources), use_container_width=True)

        st.plotly_chart(chart_tm_quarterly_wholesales(sources), use_container_width=True)

    with tab_mfg:
        st.markdown("### Verified India Commercial Vehicles Manufacturing Sites (FY26)")
        st.caption(
            "Only publicly disclosed site-level attributes are populated. Unreported plant metrics remain blank / 'Not Disclosed' "
            "and are never extrapolated. Source: Integrated Annual Report FY2025-26, Report p.7, 63–64, 123, 192, 195–196."
        )
        if not plants_df.empty:
            st.dataframe(plants_df, use_container_width=True, hide_index=True)
            st.plotly_chart(chart_tm_plant_solar(plants_df), use_container_width=True)

        st.markdown("### BRSR Core Operational & Sustainability Comparison (FY26 12M vs. FY25 9M Q2–Q4)")
        st.warning(
            "**Reporting Period Caveat (Preserved from IAR p.190–194):** BRSR FY26 covers a full 12-month period "
            "(April 2025 – March 2026), whereas FY25 BRSR comparative disclosures cover 9 months (July 2024 – March 2025) "
            "due to the Company's incorporation timeline. Intensity metrics (per vehicle) are directly comparable YoY."
        )
        brsr_df = metrics_df[metrics_df["category"].isin(["Sustainability & BRSR", "Workforce & Safety", "Supply Chain & Sourcing"])]
        st.dataframe(
            brsr_df[
                [
                    "indicator_name",
                    "reporting_period",
                    "value",
                    "unit",
                    "prior_period",
                    "prior_value",
                    "assurance_status",
                    "report_page",
                    "notes",
                ]
            ],
            use_container_width=True,
            hide_index=True,
        )

    with tab_registry:
        st.markdown("### Complete Verified Metrics & Provenance Registry")
        cats = sorted(metrics_df["category"].unique().tolist())
        sel_cats = st.multiselect("Filter by Category", cats, default=cats, key="tm_cat_filter")
        filtered_tm = metrics_df[metrics_df["category"].isin(sel_cats)]

        st.dataframe(
            filtered_tm[
                [
                    "metric_id",
                    "category",
                    "indicator_name",
                    "business_segment",
                    "reporting_period",
                    "value",
                    "unit",
                    "prior_period",
                    "prior_value",
                    "source_document",
                    "report_page",
                    "source_url",
                    "assurance_status",
                ]
            ],
            use_container_width=True,
            hide_index=True,
            column_config={
                "source_url": st.column_config.LinkColumn("Source URL"),
            },
        )

        d1, d2 = st.columns(2)
        with d1:
            st.download_button(
                "Download Extracted Tata Motors Metrics (CSV)",
                data=metrics_df.to_csv(index=False).encode("utf-8"),
                file_name="tata_motors_cv_metrics.csv",
                mime="text/csv",
            )
        with d2:
            import json
            st.download_button(
                "Download Sources & Historical Series (JSON)",
                data=json.dumps(sources, indent=2).encode("utf-8"),
                file_name="tata_motors_cv_sources.json",
                mime="application/json",
            )

        st.markdown("#### Official Source Documents")
        for src in sources.get("official_sources", []):
            st.markdown(
                f"- **{src['title']}** ({src['period_covered']}) — *{src['key_pages']}* — [Official PDF]({src['url']})"
            )

    with tab_mapper:
        st.markdown("### Map Authorized Tata Motors Machine Logs into IIPCS Risk Engine")
        st.markdown(
            "Public annual reports disclose corporate/plant-level totals rather than real-time PLC/machine telemetry. "
            "When authorized plant machine logs become available (e.g., from Pimpri, Jamshedpur, Pantnagar, Lucknow, "
            "or Dharwad MES exports), upload them here to map columns onto the IIPCS risk engine **without manufacturing missing readings**."
        )

        t_col, u_col = st.columns([1.1, 1.9])
        with t_col:
            st.download_button(
                "Download Blank Authorized Log Template (CSV)",
                data=get_authorized_log_template_csv_bytes(),
                file_name="authorized_plant_log_template.csv",
                mime="text/csv",
            )
            if st.button("Restore 4-Line Synthetic Demo Dataset"):
                demo_df, report = load_built_in_dataset()
                st.session_state["production_df"] = demo_df
                st.session_state["data_report"] = report
                st.session_state["data_source_label"] = "Built-in Demonstration Dataset (Synthetic)"
                st.session_state["data_origin_type"] = "synthetic_demo"
                st.session_state["dataset_sig"] = _dataset_signature(demo_df)
                st.session_state["alert_statuses"] = {}
                st.session_state["agent_report"] = None
                st.session_state.pop("sim_active_line", None)
                st.success("Restored built-in 4-line demonstration dataset.")
                st.rerun()

        with u_col:
            auth_file = st.file_uploader(
                "Upload Authorized Plant Machine Log CSV",
                type=["csv"],
                key="auth_tm_log_uploader",
            )

        if auth_file is not None:
            raw_df, err = read_raw_csv_safely(auth_file)
            if err:
                st.error(err)
            elif raw_df.empty:
                st.error("Uploaded file contains no rows.")
            else:
                st.success(f"Detected {len(raw_df)} row(s) and {len(raw_df.columns)} column(s) in `{auth_file.name}`.")
                suggestions = suggest_column_mapping(list(raw_df.columns))
                options = ["<Not Mapped (Keep Missing / NaN)>"] + list(raw_df.columns)

                st.markdown("#### Column Mapping Configuration")
                col_map: dict[str, str | None] = {}
                map_cols = st.columns(3)
                for idx, target_col in enumerate(REQUIRED_COLUMNS):
                    with map_cols[idx % 3]:
                        default_src = suggestions.get(target_col)
                        default_idx = options.index(default_src) if default_src in options else 0
                        choice = st.selectbox(
                            f"Target: `{target_col}`",
                            options,
                            index=default_idx,
                            key=f"tm_map_{target_col}",
                        )
                        col_map[target_col] = None if choice.startswith("<Not Mapped") else choice

                mapped_df, map_report = map_authorized_machine_log(raw_df, col_map)
                if not map_report.is_valid:
                    for e in map_report.errors:
                        st.error(e)
                else:
                    for w in map_report.warnings:
                        st.warning(w)
                    st.markdown("#### Mapped Preview (Missing Telemetry Preserved as NaN)")
                    st.dataframe(mapped_df.head(15), use_container_width=True, hide_index=True)

                    if st.button("Apply Mapped Authorized Log to IIPCS Risk Engine", type="primary"):
                        st.session_state["production_df"] = mapped_df
                        st.session_state["data_report"] = map_report
                        st.session_state["data_source_label"] = f"Authorized Log: {auth_file.name}"
                        st.session_state["data_origin_type"] = "authorized_machine_log"
                        st.session_state["dataset_sig"] = _dataset_signature(mapped_df)
                        st.session_state["alert_statuses"] = {}
                        st.session_state["agent_report"] = None
                        st.session_state.pop("sim_active_line", None)
                        st.success(
                            f"Mapped {map_report.row_count} rows across {map_report.line_count} asset(s) into IIPCS."
                        )
                        st.rerun()


# ---------------------------------------------------------------------------
# Page 8: System Information
# ---------------------------------------------------------------------------
def page_system_information() -> None:
    st.subheader("System Information & Methodology")
    st.markdown(
        """
        ### IIPCS — Integrated Industrial Production Continuity System

        **IIPCS** is an operational intelligence prototype designed to detect early warning signals,
        quantify multi-factor production continuity risks, explain root contributors, and guide
        prioritized cross-departmental corrective actions.

        #### 1. Explainable Rule-Based Risk Engine
        Unlike opaque predictive models, IIPCS calculates a transparent **0–100 Risk Score** using
        normalized indicator severity curves plus historical deterioration adjustments:

        | Indicator | Warning Threshold | Weight |
        |---|---:|---:|
        | Machine Temperature | Above 80°C | 20 |
        | Machine Downtime | Above 2 hours | 15 |
        | Defect Rate | Above 5% | 20 |
        | Inventory Availability | Below 20% | 15 |
        | Worker Availability | Below 80% | 10 |
        | Maintenance Overdue | Yes | 10 |
        | Production Target Achievement | Below 85% | 10 |

        - **Normalized Severity Scoring:** Deviations begin contributing smoothly as indicators approach
          thresholds and scale progressively as deviations widen beyond warning boundaries.
        - **Historical Trend Adjustment:** Compares the recent observation window against the preceding
          window across temperature, downtime, defect rate, inventory, and worker availability.
          Up to **+20 points** can be added for multi-factor worsening trends, with the final score capped at **100**.
        - **Risk Categories:** `0–29 LOW` • `30–59 MEDIUM` • `60–79 HIGH` • `80–100 CRITICAL`.

        #### 2. Scientific & Operational Transparency
        - The built-in dataset (`sample_data/production_history.csv`) is **synthetic demonstration data**.
        - Risk assessments reflect **deterministic rule-based operational scoring**, not a scientifically
          validated probabilistic failure prediction model or live SCADA/PLC sensor integration.
        - The **Production Continuity Agent** operates completely locally using deterministic rules
          and contextual natural-language templates—no external LLM or paid cloud API is required.
        """
    )


# ---------------------------------------------------------------------------
# Main Application Entrypoint
# ---------------------------------------------------------------------------
def main() -> None:
    st.markdown(CUSTOM_CSS, unsafe_allow_html=True)
    _init_session_state()

    df: pd.DataFrame = st.session_state["production_df"]
    thresholds = RiskThresholds()
    assessments = evaluate_all_lines(df, thresholds=thresholds)
    alerts = _sync_alerts(assessments)
    predictive_summary = run_predictive_intelligence(df)
    latest_rows_by_line = {
        str(row["line_id"]): row
        for row in _latest_per_line(df).to_dict(orient="records")
    }
    impacts_by_line = {
        a.line_id: estimate_line_business_impact(
            a,
            latest_rows_by_line.get(a.line_id, {}),
            predictive_summary.line_anomalies.get(a.line_id),
        )
        for a in assessments
    }

    with st.sidebar:
        st.markdown("## 🏭 IIPCS")
        st.caption("Integrated Industrial Production Continuity System")
        st.markdown("---")
        page = st.radio(
            "Navigation",
            [
                "Executive Overview",
                "Production Monitoring",
                "Risk & Early Warnings",
                "Production Continuity Agent",
                "Scenario Simulator",
                "Data Management",
                "Tata Motors Industry Intelligence",
                "System Information",
            ],
        )
        st.markdown("---")
        active_crit = sum(1 for a in alerts if a.severity == "CRITICAL" and a.status != "Resolved")
        active_total = sum(1 for a in alerts if a.status != "Resolved")
        st.markdown(f"**Data Source:** {st.session_state['data_source_label']}")
        st.markdown(f"**Lines Monitored:** {df['line_id'].nunique()} ({len(df)} records)")
        st.markdown(f"**Active Alerts:** {active_total} ({active_crit} Critical)")

    _render_header()

    if page == "Executive Overview":
        page_executive_overview(df, assessments, alerts, thresholds)
    elif page == "Production Monitoring":
        page_production_monitoring(df, assessments, predictive_summary, latest_rows_by_line)
    elif page == "Risk & Early Warnings":
        page_risk_and_warnings(assessments, alerts, predictive_summary, impacts_by_line)
    elif page == "Production Continuity Agent":
        page_production_continuity_agent(
            assessments,
            alerts,
            predictive_summary,
            latest_rows_by_line,
            impacts_by_line,
        )
    elif page == "Scenario Simulator":
        page_scenario_simulator(df, assessments, thresholds)
    elif page == "Data Management":
        page_data_management(df)
    elif page == "Tata Motors Industry Intelligence":
        page_tata_motors_intelligence()
    else:
        page_system_information()


if __name__ == "__main__":
    main()
