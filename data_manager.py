"""Data loading, CSV schema validation, missing-value handling, and template export."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Union

import numpy as np
import pandas as pd

from data_generator import REQUIRED_COLUMNS, generate_synthetic_production_data, save_sample_dataset


NUMERIC_COLUMNS = [
    "machine_temp_c",
    "downtime_hours",
    "defect_rate_pct",
    "inventory_pct",
    "worker_availability_pct",
    "production_output",
    "production_target",
]

DEFAULT_SAMPLE_PATH = Path(__file__).resolve().parent / "sample_data" / "production_history.csv"


@dataclass
class DataValidationReport:
    """Structured summary of CSV ingestion and cleaning results."""

    is_valid: bool
    row_count: int = 0
    line_count: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    imputed_cells: int = 0
    invalid_numeric_cells: int = 0
    dropped_rows: int = 0


def _normalize_maintenance_flag(value: object) -> str:
    """Normalize boolean-like maintenance overdue values to 'Yes' or 'No'."""
    if pd.isna(value):
        return "No"
    text = str(value).strip().lower()
    if text in {"yes", "y", "true", "1", "overdue"}:
        return "Yes"
    return "No"


def validate_and_clean_dataframe(raw_df: pd.DataFrame) -> tuple[pd.DataFrame, DataValidationReport]:
    """Validate required columns, coerce numeric types, and handle missing values safely.

    Args:
        raw_df: Raw DataFrame parsed from CSV or generated in memory.

    Returns:
        Tuple of (cleaned DataFrame, DataValidationReport).
    """
    report = DataValidationReport(is_valid=False)
    if raw_df is None or raw_df.empty:
        report.errors.append("The uploaded dataset is empty.")
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    df = raw_df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    missing_cols = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing_cols:
        report.errors.append(
            "Missing required CSV columns: " + ", ".join(missing_cols)
        )
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    # Parse timestamps and drop rows without valid timestamps or line_id
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce")
    df["line_id"] = df["line_id"].astype(str).str.strip()
    invalid_core_mask = df["timestamp"].isna() | df["line_id"].isin(["", "nan", "None", "NaN"])
    if invalid_core_mask.any():
        dropped = int(invalid_core_mask.sum())
        report.dropped_rows += dropped
        report.warnings.append(
            f"Dropped {dropped} row(s) with invalid or missing timestamp / line_id."
        )
        df = df.loc[~invalid_core_mask].copy()

    if df.empty:
        report.errors.append("No valid rows remain after timestamp and line_id validation.")
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    # Fill string metadata defaults
    df["line_name"] = df["line_name"].fillna("Manufacturing Line").astype(str).str.strip()
    df.loc[df["line_name"].isin(["", "nan", "None"]), "line_name"] = "Manufacturing Line"

    df["machine_status"] = df["machine_status"].fillna("Running").astype(str).str.strip()
    df.loc[df["machine_status"].isin(["", "nan", "None"]), "machine_status"] = "Running"

    df["issue_notes"] = df["issue_notes"].fillna("No operational notes recorded.").astype(str).str.strip()
    df.loc[df["issue_notes"].isin(["", "nan", "None"]), "issue_notes"] = "No operational notes recorded."

    df["maintenance_overdue"] = df["maintenance_overdue"].apply(_normalize_maintenance_flag)

    # Sort before forward-fill per line
    df = df.sort_values(["line_id", "timestamp"]).reset_index(drop=True)

    # Coerce numeric columns and track invalid/missing entries
    fallback_medians = {
        "machine_temp_c": 70.0,
        "downtime_hours": 0.5,
        "defect_rate_pct": 2.0,
        "inventory_pct": 60.0,
        "worker_availability_pct": 90.0,
        "production_output": 900.0,
        "production_target": 1000.0,
    }

    for col in NUMERIC_COLUMNS:
        raw_series = df[col]
        was_missing = raw_series.isna() | (raw_series.astype(str).str.strip() == "")
        coerced = pd.to_numeric(raw_series, errors="coerce")
        became_nan = coerced.isna() & (~was_missing)

        if became_nan.any():
            cnt = int(became_nan.sum())
            report.invalid_numeric_cells += cnt
            report.warnings.append(
                f"Column '{col}' contained {cnt} non-numeric value(s) that were coerced and imputed."
            )

        # Apply domain bounds (non-negative, percentages capped at 0..100 where appropriate)
        if col in {"defect_rate_pct", "inventory_pct", "worker_availability_pct"}:
            coerced = coerced.clip(lower=0.0, upper=100.0)
        elif col in {"downtime_hours", "production_output", "production_target"}:
            coerced = coerced.clip(lower=0.0)

        # Ensure production_target > 0 to avoid division by zero
        if col == "production_target":
            zero_targets = coerced <= 0
            if zero_targets.any():
                coerced = coerced.mask(zero_targets, np.nan)
                report.warnings.append(
                    f"Replaced {int(zero_targets.sum())} non-positive production_target value(s) with imputed targets."
                )

        # Track missing cells before imputation
        missing_after_coerce = int(coerced.isna().sum())
        if missing_after_coerce > 0:
            report.imputed_cells += missing_after_coerce
            # Forward-fill then back-fill within each line, then global median, then safe default
            coerced = coerced.groupby(df["line_id"]).ffill()
            coerced = coerced.groupby(df["line_id"]).bfill()
            global_med = coerced.median()
            fill_val = float(global_med) if pd.notna(global_med) else fallback_medians[col]
            coerced = coerced.fillna(fill_val)

        df[col] = coerced

    if report.imputed_cells > 0:
        report.warnings.append(
            f"Imputed {report.imputed_cells} missing numeric cell(s) using line history / column median."
        )

    # Derived helper column: production target achievement percentage
    df["target_achievement_pct"] = (
        (df["production_output"] / df["production_target"]) * 100.0
    ).round(2)

    # Clean optional extended operational context columns if present (backward-compatible)
    for opt_num, fallback in [
        ("supply_delay_hours", 0.0),
        ("delivery_commitment_units", np.nan),
        ("line_capacity_units", np.nan),
    ]:
        if opt_num in df.columns:
            coerced_opt = pd.to_numeric(df[opt_num], errors="coerce").clip(lower=0.0)
            if not pd.isna(fallback):
                coerced_opt = coerced_opt.fillna(fallback)
            df[opt_num] = coerced_opt

    for opt_txt, default_txt in [
        ("shift_id", "Unspecified Shift"),
        ("demand_priority", "Standard"),
        ("line_constraint", "None recorded"),
    ]:
        if opt_txt in df.columns:
            cleaned_txt = df[opt_txt].fillna(default_txt).astype(str).str.strip()
            cleaned_txt = cleaned_txt.replace({"": default_txt, "nan": default_txt, "None": default_txt})
            df[opt_txt] = cleaned_txt

    df = df.sort_values(["timestamp", "line_id"]).reset_index(drop=True)

    report.is_valid = True
    report.row_count = int(len(df))
    report.line_count = int(df["line_id"].nunique())
    return df, report


def load_built_in_dataset(csv_path: Path | None = None) -> tuple[pd.DataFrame, DataValidationReport]:
    """Load the built-in demonstration dataset (generating it first if absent)."""
    path = csv_path or DEFAULT_SAMPLE_PATH
    if not path.exists():
        save_sample_dataset(path)
    raw_df = pd.read_csv(path)
    return validate_and_clean_dataframe(raw_df)


def load_uploaded_csv(file_obj: Union[IO[bytes], IO[str], str, Path]) -> tuple[pd.DataFrame, DataValidationReport]:
    """Read and validate an uploaded CSV file safely without crashing on malformed input."""
    try:
        raw_df = pd.read_csv(file_obj)
    except Exception as exc:  # noqa: BLE001
        report = DataValidationReport(
            is_valid=False,
            errors=[f"Unable to parse CSV file: {exc}"],
        )
        return pd.DataFrame(columns=REQUIRED_COLUMNS), report

    return validate_and_clean_dataframe(raw_df)


def get_sample_template_csv_bytes() -> bytes:
    """Return a clean sample CSV template encoded as UTF-8 bytes for download."""
    df = generate_synthetic_production_data(num_intervals=6, interval_hours=4)
    return df.to_csv(index=False).encode("utf-8")
