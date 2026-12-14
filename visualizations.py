"""Interactive Plotly charts styled for the IIPCS dark industrial operations interface."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from risk_engine import LineRiskAssessment


CATEGORY_COLORS = {
    "LOW": "#10B981",       # Emerald green
    "MEDIUM": "#F59E0B",    # Amber
    "HIGH": "#F97316",      # Orange-red
    "CRITICAL": "#EF4444",  # Red
}

LINE_PALETTE = [
    "#22D3EE",  # Cyan
    "#F43F5E",  # Rose
    "#F59E0B",  # Amber
    "#10B981",  # Emerald
    "#818CF8",  # Indigo
    "#A855F7",  # Purple
]


def _apply_industrial_layout(fig: go.Figure, title: str, yaxis_title: str = "", height: int = 340) -> go.Figure:
    fig.update_layout(
        title=dict(text=title, font=dict(size=15, color="#F1F5F9"), x=0.01),
        paper_bgcolor="#111827",
        plot_bgcolor="#0F172A",
        font=dict(color="#CBD5E1", size=12),
        height=height,
        margin=dict(l=48, r=20, t=48, b=42),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(size=11),
        ),
        xaxis=dict(gridcolor="#1E293B", zerolinecolor="#334155"),
        yaxis=dict(title=yaxis_title, gridcolor="#1E293B", zerolinecolor="#334155"),
        hovermode="x unified",
    )
    return fig


def chart_output_vs_target(latest_df: pd.DataFrame) -> go.Figure:
    """Grouped bar chart comparing latest production output against target per line."""
    ordered = latest_df.sort_values("line_id")
    out_labels = [f"{int(round(v)):,}" if pd.notna(v) else "N/A" for v in ordered["production_output"]]
    tgt_labels = [f"{int(round(v)):,}" if pd.notna(v) else "N/A" for v in ordered["production_target"]]
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Actual Output",
            x=ordered["line_id"],
            y=ordered["production_output"],
            marker_color="#22D3EE",
            text=out_labels,
            textposition="outside",
        )
    )
    fig.add_trace(
        go.Bar(
            name="Production Target",
            x=ordered["line_id"],
            y=ordered["production_target"],
            marker_color="#475569",
            text=tgt_labels,
            textposition="outside",
        )
    )
    fig.update_layout(barmode="group")
    _apply_industrial_layout(fig, "Latest Production Output vs. Target", yaxis_title="Units")
    fig.update_layout(hovermode="closest")
    return fig


def chart_risk_by_line(assessments: list[LineRiskAssessment]) -> go.Figure:
    """Horizontal bar chart of current risk scores colored by risk category."""
    ordered = sorted(assessments, key=lambda a: a.final_risk_score)
    colors = [CATEGORY_COLORS.get(a.risk_category, "#22D3EE") for a in ordered]
    labels = [f"{a.final_risk_score:.1f} ({a.risk_category})" for a in ordered]

    fig = go.Figure(
        go.Bar(
            x=[a.final_risk_score for a in ordered],
            y=[a.line_id for a in ordered],
            orientation="h",
            marker_color=colors,
            text=labels,
            textposition="outside",
            name="Risk Score",
        )
    )
    fig.add_vline(x=30, line_dash="dot", line_color="#F59E0B", opacity=0.6)
    fig.add_vline(x=60, line_dash="dot", line_color="#F97316", opacity=0.7)
    fig.add_vline(x=80, line_dash="dash", line_color="#EF4444", opacity=0.8)
    _apply_industrial_layout(fig, "Current Risk Score by Production Line", yaxis_title="")
    fig.update_layout(
        xaxis=dict(range=[0, 112], title="Risk Score (0-100)", gridcolor="#1E293B"),
        hovermode="closest",
        showlegend=False,
    )
    return fig


def chart_temperature_trends(df: pd.DataFrame, temp_threshold: float = 80.0) -> go.Figure:
    """Multi-line chart of machine temperature over time with warning threshold."""
    fig = go.Figure()
    for idx, (line_id, grp) in enumerate(df.groupby("line_id", sort=True)):
        ordered = grp.sort_values("timestamp")
        fig.add_trace(
            go.Scatter(
                x=ordered["timestamp"],
                y=ordered["machine_temp_c"],
                mode="lines+markers",
                name=str(line_id),
                line=dict(color=LINE_PALETTE[idx % len(LINE_PALETTE)], width=2.2),
                marker=dict(size=5),
            )
        )
    fig.add_hline(
        y=temp_threshold,
        line_dash="dash",
        line_color="#EF4444",
        annotation_text=f"Warning ({temp_threshold:.0f}°C)",
        annotation_position="top left",
    )
    return _apply_industrial_layout(fig, "Machine Temperature Trends", yaxis_title="Temperature (°C)")


def chart_defect_trends(df: pd.DataFrame, defect_threshold: float = 5.0) -> go.Figure:
    """Multi-line chart of quality defect rate percentage over time."""
    fig = go.Figure()
    for idx, (line_id, grp) in enumerate(df.groupby("line_id", sort=True)):
        ordered = grp.sort_values("timestamp")
        fig.add_trace(
            go.Scatter(
                x=ordered["timestamp"],
                y=ordered["defect_rate_pct"],
                mode="lines+markers",
                name=str(line_id),
                line=dict(color=LINE_PALETTE[idx % len(LINE_PALETTE)], width=2.2),
                marker=dict(size=5),
            )
        )
    fig.add_hline(
        y=defect_threshold,
        line_dash="dash",
        line_color="#EF4444",
        annotation_text=f"Warning ({defect_threshold:.1f}%)",
        annotation_position="top left",
    )
    return _apply_industrial_layout(fig, "Quality Defect Rate Trends", yaxis_title="Defect Rate (%)")


def chart_inventory_availability(latest_df: pd.DataFrame, inv_threshold: float = 20.0) -> go.Figure:
    """Bar chart of latest material inventory availability per line with safety floor."""
    ordered = latest_df.sort_values("line_id")
    colors = [
        "#475569"
        if pd.isna(v)
        else ("#EF4444" if float(v) < inv_threshold else ("#F59E0B" if float(v) < 35.0 else "#10B981"))
        for v in ordered["inventory_pct"]
    ]
    fig = go.Figure(
        go.Bar(
            x=ordered["line_id"],
            y=ordered["inventory_pct"],
            marker_color=colors,
            text=["N/A" if pd.isna(v) else f"{float(v):.1f}%" for v in ordered["inventory_pct"]],
            textposition="outside",
            name="Inventory %",
        )
    )
    fig.add_hline(
        y=inv_threshold,
        line_dash="dash",
        line_color="#EF4444",
        annotation_text=f"Critical Buffer ({inv_threshold:.0f}%)",
        annotation_position="top right",
    )
    _apply_industrial_layout(fig, "Material Inventory Availability", yaxis_title="Inventory (%)")
    fig.update_layout(yaxis=dict(range=[0, 110], gridcolor="#1E293B"), hovermode="closest", showlegend=False)
    return fig


def chart_disruption_risk_over_time(risk_history_df: pd.DataFrame) -> go.Figure:
    """Time-series chart showing calculated production disruption risk over time."""
    fig = go.Figure()
    for idx, (line_id, grp) in enumerate(risk_history_df.groupby("line_id", sort=True)):
        ordered = grp.sort_values("timestamp")
        fig.add_trace(
            go.Scatter(
                x=ordered["timestamp"],
                y=ordered["final_risk_score"],
                mode="lines+markers",
                name=str(line_id),
                line=dict(color=LINE_PALETTE[idx % len(LINE_PALETTE)], width=2.4),
                marker=dict(size=5),
            )
        )
    fig.add_hline(y=60, line_dash="dot", line_color="#F97316", annotation_text="High Risk (60)")
    fig.add_hline(y=80, line_dash="dash", line_color="#EF4444", annotation_text="Critical (80)")
    _apply_industrial_layout(fig, "Production Disruption Risk Over Time", yaxis_title="Risk Score (0-100)")
    fig.update_layout(yaxis=dict(range=[0, 105], gridcolor="#1E293B"))
    return fig


def chart_line_indicator_contributions(assessment: LineRiskAssessment, title: str = "Risk Score Breakdown by Indicator") -> go.Figure:
    """Horizontal bar chart showing weighted risk contribution of each indicator."""
    inds = assessment.indicators
    labels = [ind.label for ind in inds]
    points = [ind.weighted_points for ind in inds]
    colors = [
        "#EF4444" if ind.triggered else ("#F59E0B" if ind.weighted_points > 0 else "#334155")
        for ind in inds
    ]
    fig = go.Figure(
        go.Bar(
            x=points,
            y=labels,
            orientation="h",
            marker_color=colors,
            text=[f"{p:.1f} / {ind.weight:.0f}" for p, ind in zip(points, inds)],
            textposition="outside",
        )
    )
    _apply_industrial_layout(fig, title, yaxis_title="", height=310)
    fig.update_layout(
        xaxis=dict(range=[0, 25], title="Weighted Risk Points", gridcolor="#1E293B"),
        hovermode="closest",
        showlegend=False,
    )
    return fig


def chart_line_history_panel(line_df: pd.DataFrame, line_id: str) -> go.Figure:
    """Dual-metric historical trend chart for a selected production line."""
    ordered = line_df.sort_values("timestamp")
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=ordered["timestamp"],
            y=ordered["machine_temp_c"],
            name="Temp (°C)",
            line=dict(color="#F43F5E", width=2.2),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ordered["timestamp"],
            y=ordered["inventory_pct"],
            name="Inventory (%)",
            line=dict(color="#22D3EE", width=2.2),
        )
    )
    fig.add_trace(
        go.Scatter(
            x=ordered["timestamp"],
            y=ordered["defect_rate_pct"] * 10.0,
            name="Defect Rate (% x10)",
            line=dict(color="#F59E0B", width=2.0, dash="dot"),
        )
    )
    return _apply_industrial_layout(fig, f"{line_id} Telemetry Trajectory", yaxis_title="Scaled Value", height=320)


def chart_simulator_comparison(original_score: float, simulated_score: float) -> go.Figure:
    """Visual comparison bar chart of original vs simulated risk scores."""
    def _color(s: float) -> str:
        if s >= 80:
            return CATEGORY_COLORS["CRITICAL"]
        if s >= 60:
            return CATEGORY_COLORS["HIGH"]
        if s >= 30:
            return CATEGORY_COLORS["MEDIUM"]
        return CATEGORY_COLORS["LOW"]

    fig = go.Figure(
        go.Bar(
            x=["Original Baseline", "Simulated Scenario"],
            y=[original_score, simulated_score],
            marker_color=[_color(original_score), _color(simulated_score)],
            text=[f"{original_score:.1f}", f"{simulated_score:.1f}"],
            textposition="outside",
            width=[0.45, 0.45],
        )
    )
    fig.add_hline(y=30, line_dash="dot", line_color="#F59E0B", opacity=0.6)
    fig.add_hline(y=60, line_dash="dot", line_color="#F97316", opacity=0.7)
    fig.add_hline(y=80, line_dash="dash", line_color="#EF4444", opacity=0.85)
    _apply_industrial_layout(fig, "Baseline vs. Simulated Risk Score", yaxis_title="Risk Score (0-100)", height=310)
    fig.update_layout(yaxis=dict(range=[0, 112], gridcolor="#1E293B"), hovermode="closest", showlegend=False)
    return fig
