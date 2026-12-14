# IIPCS — Integrated Industrial Production Continuity System

**Tagline:** An Integrated Early-Warning, Risk Intelligence & Response Mechanism for Manufacturing Operations.

IIPCS is a locally runnable industrial operations monitoring and decision-support application built with Python and Streamlit. It detects early warning signals across production lines, calculates explainable multi-factor risk scores, identifies worsening historical trends, generates contextual corrective action plans via a deterministic **Production Continuity Agent**, manages operational alerts, and provides an interactive **What-If Scenario Simulator**.

---

## Project Structure

```text
iipcs/
├── .streamlit/
│   └── config.toml               # Dark industrial UI theme configuration
├── app.py                        # Main Streamlit dashboard application
├── risk_engine.py                # Explainable normalized risk scoring & trend engine
├── predictive_engine.py          # Time-aware Isolation Forest, conditional RF & business impact
├── production_agent.py           # Contextual Production Continuity Agent, escalation & alerts
├── data_generator.py             # Synthetic multi-line manufacturing telemetry generator
├── data_manager.py               # CSV validation, missing/invalid value handling & template export
├── visualizations.py             # Interactive Plotly charts
├── tata_motors_intelligence.py   # Verified Tata Motors CV loader & authorized log mapper
├── requirements.txt              # Python dependencies
├── README.md                     # Setup, architecture, CSV schema & scoring guide
├── official_data/
│   ├── tata_motors_cv_metrics.csv # Verified FY25/FY26/H1 FY27 metrics with citations
│   ├── tata_motors_cv_plants.csv  # Verified 11 India manufacturing site disclosures
│   └── tata_motors_cv_sources.json# Official source catalog & multi-year historical series
├── sample_data/
│   └── production_history.csv    # Generated demonstration dataset (4 lines x 24 intervals)
└── tests/
    └── test_engine.py            # Automated unit tests for risk scoring, trends, data & agent
```

---

## Installation & Launch

1. Navigate to the `iipcs` directory:
   ```bash
   cd iipcs
   ```
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. (Optional) Regenerate the sample dataset:
   ```bash
   python data_generator.py
   ```
4. Launch the Streamlit application:
   ```bash
   streamlit run app.py
   ```
5. Run automated unit tests:
   ```bash
   pytest -v
   ```

---

## Explainable Risk Scoring Logic

IIPCS evaluates seven operational indicators using configurable thresholds (`RiskThresholds` in `risk_engine.py`):

| Indicator | Warning Threshold | Weight |
|---|---:|---:|
| Machine temperature | Above 80°C | 20 |
| Machine downtime | Above 2 hours | 15 |
| Defect rate | Above 5% | 20 |
| Inventory availability | Below 20% | 15 |
| Worker availability | Below 80% | 10 |
| Maintenance overdue | Yes | 10 |
| Production target achievement | Below 85% | 10 |

### Base Normalized Severity (0–100)
- Instead of binary step jumps, each numeric indicator maps to a continuous normalized severity `[0.0, 1.0]`.
- Values between a safe baseline and the warning threshold ramp smoothly from `0.0` to `0.35` to provide early-warning sensitivity.
- Values breaching the warning threshold scale progressively from `0.35` to `1.0` as deviations widen.
- Missing indicators are safely excluded from the denominator so missing telemetry neither crashes the engine nor artificially hides risk on remaining indicators.

### Historical Trend Adjustment (0 to +20)
- Compares the most recent observation window against the preceding observation window for:
  1. Increasing machine temperature
  2. Increasing downtime
  3. Increasing defect rates
  4. Decreasing inventory availability
  5. Decreasing worker availability
- Worsening trends add up to `+4.0` points each (`+20.0` max), and the final risk score is capped at `100.0`.

### Risk Categories
- `0–29`: **LOW**
- `30–59`: **MEDIUM**
- `60–79`: **HIGH**
- `80–100`: **CRITICAL**

### Scientific & Operational Transparency
- This system uses **transparent, rule-based operational risk scoring** and **synthetic demonstration data**.
- It is **not** a scientifically validated probabilistic failure prediction model, and does not claim live plant/PLC connectivity or real factory measurements.

---

## CSV Schema (`production_history.csv`)

Uploaded CSV files must include the following columns:

| Column | Type | Description |
|---|---|---|
| `timestamp` | Datetime string | Observation timestamp (e.g. `2026-12-14 12:00:00`) |
| `line_id` | String | Production line identifier (e.g. `Line 01`) |
| `line_name` | String | Production line area/name |
| `machine_status` | String | Operating status (`Running`, `Degraded`, `Idle`, `Stopped`) |
| `machine_temp_c` | Float | Machine temperature in °C |
| `downtime_hours` | Float | Downtime hours in the interval |
| `defect_rate_pct` | Float | Quality defect percentage (`0–100`) |
| `inventory_pct` | Float | Raw material inventory availability (`0–100`) |
| `worker_availability_pct` | Float | Shift worker availability (`0–100`) |
| `maintenance_overdue` | String | `Yes` or `No` |
| `production_output` | Float/Int | Actual units produced |
| `production_target` | Float/Int | Target units for the interval |
| `issue_notes` | String | Operational issue notes |

Missing numeric cells and non-numeric entries are safely coerced and imputed per line/column median with user-facing validation warnings.
