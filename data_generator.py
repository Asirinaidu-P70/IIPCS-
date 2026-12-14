"""Synthetic manufacturing operations dataset generator for IIPCS.

Generates realistic multi-line time-series operational telemetry for demonstration
purposes. Clearly distinguishes synthetic demonstration data from live plant sensors.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd


REQUIRED_COLUMNS = [
    "timestamp",
    "line_id",
    "line_name",
    "machine_status",
    "machine_temp_c",
    "downtime_hours",
    "defect_rate_pct",
    "inventory_pct",
    "worker_availability_pct",
    "maintenance_overdue",
    "production_output",
    "production_target",
    "issue_notes",
]

EXTENDED_OPERATIONAL_COLUMNS = [
    "shift_id",
    "supply_delay_hours",
    "delivery_commitment_units",
    "demand_priority",
    "line_capacity_units",
    "line_constraint",
]

ALL_DEMO_COLUMNS = REQUIRED_COLUMNS + EXTENDED_OPERATIONAL_COLUMNS


def _shift_for_timestamp(ts: datetime) -> str:
    hour = ts.hour
    if 6 <= hour < 14:
        return "Shift A (06:00-14:00)"
    if 14 <= hour < 22:
        return "Shift B (14:00-22:00)"
    return "Shift C (22:00-06:00)"


def generate_synthetic_production_data(
    num_intervals: int = 24,
    interval_hours: int = 4,
    end_time: Optional[datetime] = None,
    seed: int = 42,
) -> pd.DataFrame:
    """Generate a synthetic historical manufacturing dataset across four lines.

    Line profiles:
      - Line 01: Normal operations (healthy, stable telemetry).
      - Line 02: Visibly worsening operational condition (rising temp, rising defects,
                 falling inventory, creeping downtime, overdue maintenance, supply delays,
                 critical demand priority).
      - Line 03: Moderate operational risk (overdue maintenance, minor staffing & defect pressure).
      - Line 04: Healthy production (optimal throughput and high material buffer).

    Args:
        num_intervals: Number of historical snapshots per production line.
        interval_hours: Hours between consecutive timestamps.
        end_time: Timestamp of the most recent record (defaults to a fixed recent anchor).
        seed: Random seed for reproducible synthetic variations.

    Returns:
        DataFrame sorted by timestamp and line_id conforming to ALL_DEMO_COLUMNS.
    """
    rng = np.random.default_rng(seed)
    anchor = end_time or datetime(2026, 12, 14, 12, 0, 0)
    timestamps = [
        anchor - timedelta(hours=interval_hours * (num_intervals - 1 - i))
        for i in range(num_intervals)
    ]

    rows: list[dict] = []

    for idx, ts in enumerate(timestamps):
        progress = idx / max(1, num_intervals - 1)  # 0.0 -> 1.0
        shift_label = _shift_for_timestamp(ts)

        # --- Line 01: Normal operations ---
        l1_temp = round(float(67.5 + rng.normal(0.0, 1.1)), 1)
        l1_down = round(float(max(0.0, 0.25 + rng.normal(0.0, 0.12))), 2)
        l1_def = round(float(max(0.4, 1.7 + rng.normal(0.0, 0.25))), 2)
        l1_inv = round(float(np.clip(78.0 - 4.0 * np.sin(progress * np.pi) + rng.normal(0.0, 1.2), 62, 92)), 1)
        l1_work = round(float(np.clip(95.0 + rng.normal(0.0, 1.5), 90, 100)), 1)
        l1_target = 1000
        l1_output = int(round(np.clip(975 + rng.normal(0, 15), 930, 1020)))
        rows.append(
            {
                "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "line_id": "Line 01",
                "line_name": "Stamping & Forming",
                "machine_status": "Running",
                "machine_temp_c": l1_temp,
                "downtime_hours": l1_down,
                "defect_rate_pct": l1_def,
                "inventory_pct": l1_inv,
                "worker_availability_pct": l1_work,
                "maintenance_overdue": "No",
                "production_output": l1_output,
                "production_target": l1_target,
                "issue_notes": "Routine operation within nominal parameters.",
                "shift_id": shift_label,
                "supply_delay_hours": 0.0,
                "delivery_commitment_units": 960,
                "demand_priority": "Standard",
                "line_capacity_units": 1050,
                "line_constraint": "Nominal press cycle speed (125 units/hr)",
            }
        )

        # --- Line 02: Multiple worsening operational indicators ---
        accel = progress ** 1.35
        l2_temp = round(float(73.0 + 15.0 * accel + rng.normal(0.0, 0.5)), 1)
        l2_down = round(float(max(0.1, 0.5 + 2.65 * accel + rng.normal(0.0, 0.08))), 2)
        l2_def = round(float(max(1.0, 2.4 + 4.9 * accel + rng.normal(0.0, 0.15))), 2)
        l2_inv = round(float(np.clip(64.0 - 50.5 * accel + rng.normal(0.0, 0.8), 10.0, 80.0)), 1)
        l2_work = round(float(np.clip(92.0 - 16.5 * accel + rng.normal(0.0, 0.7), 70.0, 98.0)), 1)
        l2_maint = "Yes" if progress >= 0.72 else "No"
        l2_target = 1000
        l2_output = int(round(np.clip(945 - 175 * accel + rng.normal(0, 8), 720, 990)))
        l2_delay = round(float(max(0.0, 0.4 + 4.6 * accel)), 1)
        l2_priority = "Critical" if progress >= 0.6 else "High"
        if progress < 0.45:
            l2_status = "Running"
            l2_note = "Slight thermal drift observed during peak cycle."
        elif progress < 0.75:
            l2_status = "Degraded"
            l2_note = "Spindle temperature climbing; quality checks show rising surface defects; inbound resin delayed."
        else:
            l2_status = "Degraded"
            l2_note = (
                "Elevated spindle temp (>80C), rising surface defect rate, inbound polymer resin delayed "
                "leaving <15% buffer, and overdue preventive maintenance under Critical OEM order priority."
            )
        rows.append(
            {
                "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "line_id": "Line 02",
                "line_name": "Precision CNC Machining",
                "machine_status": l2_status,
                "machine_temp_c": l2_temp,
                "downtime_hours": l2_down,
                "defect_rate_pct": l2_def,
                "inventory_pct": l2_inv,
                "worker_availability_pct": l2_work,
                "maintenance_overdue": l2_maint,
                "production_output": l2_output,
                "production_target": l2_target,
                "issue_notes": l2_note,
                "shift_id": shift_label,
                "supply_delay_hours": l2_delay,
                "delivery_commitment_units": 980,
                "demand_priority": l2_priority,
                "line_capacity_units": 1020,
                "line_constraint": "Spindle thermal ceiling 85C; single-source resin replenishment lag",
            }
        )

        # --- Line 03: Moderate operational risk ---
        l3_temp = round(float(77.5 + 1.8 * np.sin(progress * 2.0) + rng.normal(0.0, 0.7)), 1)
        l3_down = round(float(max(0.5, 2.35 + rng.normal(0.0, 0.15))), 2)
        l3_def = round(float(max(2.0, 4.6 + rng.normal(0.0, 0.25))), 2)
        l3_inv = round(float(np.clip(31.0 + rng.normal(0.0, 1.8), 22.0, 45.0)), 1)
        l3_work = round(float(np.clip(77.5 + rng.normal(0.0, 1.2), 72.0, 84.0)), 1)
        l3_maint = "Yes"
        l3_target = 900
        l3_output = int(round(np.clip(755 + rng.normal(0, 12), 710, 810)))
        rows.append(
            {
                "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "line_id": "Line 03",
                "line_name": "Automated Assembly",
                "machine_status": "Degraded",
                "machine_temp_c": l3_temp,
                "downtime_hours": l3_down,
                "defect_rate_pct": l3_def,
                "inventory_pct": l3_inv,
                "worker_availability_pct": l3_work,
                "maintenance_overdue": l3_maint,
                "production_output": l3_output,
                "production_target": l3_target,
                "issue_notes": "Preventive maintenance overdue; operator coverage below 80% target on assembly stations.",
                "shift_id": shift_label,
                "supply_delay_hours": 1.5,
                "delivery_commitment_units": 820,
                "demand_priority": "High",
                "line_capacity_units": 950,
                "line_constraint": "Certified robotic-cell technician shortage across shift rotation",
            }
        )

        # --- Line 04: Healthy production ---
        l4_temp = round(float(63.8 + rng.normal(0.0, 0.9)), 1)
        l4_down = round(float(max(0.0, 0.12 + rng.normal(0.0, 0.08))), 2)
        l4_def = round(float(max(0.2, 1.05 + rng.normal(0.0, 0.18))), 2)
        l4_inv = round(float(np.clip(88.0 + rng.normal(0.0, 1.5), 78.0, 96.0)), 1)
        l4_work = round(float(np.clip(97.5 + rng.normal(0.0, 1.0), 93.0, 100.0)), 1)
        l4_target = 1100
        l4_output = int(round(np.clip(1115 + rng.normal(0, 14), 1070, 1150)))
        rows.append(
            {
                "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
                "line_id": "Line 04",
                "line_name": "Final Packaging & QA",
                "machine_status": "Running",
                "machine_temp_c": l4_temp,
                "downtime_hours": l4_down,
                "defect_rate_pct": l4_def,
                "inventory_pct": l4_inv,
                "worker_availability_pct": l4_work,
                "maintenance_overdue": "No",
                "production_output": l4_output,
                "production_target": l4_target,
                "issue_notes": "Optimal throughput and high first-pass yield.",
                "shift_id": shift_label,
                "supply_delay_hours": 0.0,
                "delivery_commitment_units": 1050,
                "demand_priority": "Standard",
                "line_capacity_units": 1150,
                "line_constraint": "Nominal end-of-line palletizer capacity",
            }
        )

    df = pd.DataFrame(rows, columns=ALL_DEMO_COLUMNS)
    df = df.sort_values(["timestamp", "line_id"]).reset_index(drop=True)
    return df


def save_sample_dataset(output_path: Path | str | None = None) -> Path:
    """Generate and persist the sample production dataset CSV."""
    target_path = (
        Path(output_path)
        if output_path is not None
        else Path(__file__).resolve().parent / "sample_data" / "production_history.csv"
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    df = generate_synthetic_production_data()
    df.to_csv(target_path, index=False)
    return target_path


if __name__ == "__main__":
    saved = save_sample_dataset()
    print(f"Sample dataset generated at: {saved}")
