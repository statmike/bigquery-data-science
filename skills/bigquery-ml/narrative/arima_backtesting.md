> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/arima_backtesting/arima_backtesting.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/arima_backtesting/arima_backtesting.ipynb)

# Rolling-Origin Backtesting for `ARIMA_PLUS` & `ARIMA_PLUS_XREG` — BigQuery ML

A single 14-day holdout split cannot prove whether a forecasting model holds up across promotions, holiday turns, and reporting delays. A model that looks accurate on one quiet fortnight can drift badly when a promotion starts or when recent actuals arrive three days late.

This workflow builds a complete, leak-free **multi-fold rolling-origin backtesting** and **prediction-interval calibration** harness in BigQuery ML using `ARIMA_PLUS` and `ARIMA_PLUS_XREG`. Every metric, Sales and Operations Planning (`S&OP`) scorecard view, and calibration check runs directly in SQL on a self-contained 8-store retail demand panel (`3,360` daily rows) that matches `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`) row-for-row so BigQuery ML and BigQuery AI results compare directly.

### When to choose trainable BigQuery ML models vs. zero-training `TimesFM`

Choose **`ARIMA_PLUS` / `ARIMA_PLUS_XREG`** when you need explicit per-regressor weights (`ML.ARIMA_COEFFICIENTS`), additive component attribution (`ML.EXPLAIN_FORECAST`), custom holiday calendars, horizons beyond `1,024` steps, or deterministic persisted model artifacts under General Availability (`GA`). Choose zero-training **`TimesFM`** (`AI.FORECAST`) when you want immediate multi-series forecasts with no `CREATE MODEL` step, or when you want to leverage past-only observed signals (like historical foot traffic) that are unavailable during the future horizon.

### Approaches compared in this workflow

All model variants are introduced once below and referenced by their short names throughout the notebook:

| Short Name | Model Type & Settings | Regressors Used | Role in Backtest |
|---|---|---|---|
| `Seasonal Naive` | Pure-SQL weekly lag (`LAG(daily_units, 7)` strictly `<= cutoff_date`) | None | Zero-model Forecast Value Added (`FVA`) baseline |
| `ARIMA_PLUS` | `ARIMA_PLUS` (default seasonality and trend, no regional holidays) | None | Clean univariate trainable baseline |
| `ARIMA_PLUS (US Holidays)` | `ARIMA_PLUS` with `holiday_region = 'US'` | Built-in US calendar | Tests whether regional holiday modeling helps or overfits on ~1 year of daily data |
| `ARIMA_PLUS_XREG` | `ARIMA_PLUS_XREG` with `holiday_region = 'US'` | `promo_flag`, `is_weekend` | Multivariate trainable candidate using known-future covariates |
| `ARIMA_PLUS_XREG (Gap=3)` | `ARIMA_PLUS_XREG` trained with `horizon = 17` and a 3-day embargo | `promo_flag`, `is_weekend` | Quantifies the accuracy cost of a 3-day operational reporting lag on identical validation dates |
| `ARIMA_PLUS_XREG (OOF-Calibrated)` | `ARIMA_PLUS_XREG` plus Out-of-Fold (`OOF`) empirical residual quantiles in SQL | `promo_flag`, `is_weekend` | Fixes `ML.FORECAST` interval under-coverage under promotional variance spikes, validated strictly on untouched holdout `fold_id = 3` |

### Workflow map

1. **Step 1 — Shared 8-store panel and rolling-origin fold geometry:** Materialize `workflow_abt_panel` (`8` stores spanning `80` to `1,150` base units/day across `420` days) and `workflow_abt_folds` (`4` anchored-from-end folds, `H = 14`, `step = 14`, `gap = 0` and `gap = 3`), introducing the BigQuery ML `trained_horizon = gap + H` rule.
2. **Step 2 — Per-fold backtest loop and live composite-ID trade-off check:** Run a leak-free per-fold loop with guaranteed `DROP MODEL IF EXISTS` cleanup, then test single-`CREATE MODEL` composite `time_series_id_col = ['series_id', 'fold_key']` live for wall-clock latency, forecast parity, and regressor isolation.
3. **Step 3 — Cross-fold stability, `ML.EXPLAIN_FORECAST`, and reporting-lag embargo (`gap = 3`):** Audit `(p, d, q)` orders, Akaike Information Criterion (`AIC`), and `promo_flag` weights across folds; inspect additive component decomposition on holdout `fold_id = 3`; and measure the `gap = 3` embargo cost on identical validation dates.
4. **Step 4 — Pure-SQL `Seasonal Naive` baseline, `S&OP` diagnostic views, and `ML.METRICS`:** Build unified out-of-fold table `workflow_abt_oof` plus three reusable SQL views (`workflow_abt_v_fva_waterfall`, `workflow_abt_v_horizon_decay`, `workflow_abt_v_bias_exceptions`) reporting pooled Weighted Absolute Percentage Error (`WAPE`), `FVA`, Mean Absolute Scaled Error (`MASE`), signed Bias, Brown's Tracking Signal, `80%` empirical coverage, Winkler interval score, and pinball loss — plus model-free `ML.METRICS` verification and **Chart 1**.
5. **Step 5 — Out-of-fold empirical residual and interval calibration in SQL:** Fit per-horizon-band (`1-3`, `4-7`, `8-14`) empirical residual quantiles strictly on inner folds (`fold_id IN (0, 1, 2)`), prove why scale-aware calibration beats naive raw-unit quantiles on multi-scale panels, and validate on untouched holdout `fold_id = 3` (**Chart 2**).
6. **Step 6 — Final `100%`-history persisted model and production forecast:** Train the separate all-history production `ARIMA_PLUS_XREG` artifact, generate true beyond-data 14-day forecasts with OOF-calibrated bounds, and summarize selection trade-offs in a closing `**Best for**` table.

**Models used:** `models/arima_plus` (`ARIMA_PLUS`) | `models/arima_plus_xreg` (`ARIMA_PLUS_XREG`)
**Functions used:** `ML.FORECAST` | `ML.EXPLAIN_FORECAST` | `ML.ARIMA_EVALUATE` | `ML.ARIMA_COEFFICIENTS` | `functions/evaluation` (`ML.METRICS`)

**Compare with BigQuery AI:** `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`) (identical 8-store panel and `S&OP` views for zero-training `TimesFM 2.5` and `TimesFM 3.0`) | `bigquery-ai/workflows/cold_start_forecasting` (`Cold-Start & Demand-Regime Forecasting`) (Syntetos-Boylan Classification pre-flight routing and donor warm-start for `< 14`-day launches) | `bigquery-ai/functions/ai_forecast` (`AI.FORECAST`)
**Related BigQuery ML workflows:** `workflows/cross_validation` (`Cross-Validation`) | `workflows/causal_effect` (`Causal Effect`) (includes the verified `ML.FORECAST` interval multiplier analysis) | `workflows/hierarchical_forecasting` (`Hierarchical Forecasting`) | `workflows/temporal_and_share_forecasting` (`Temporal Reconciliation, Weather Regressors & Market-Share Forecasting`)

**Data:** Self-contained deterministic 8-store × 420-day daily retail demand panel (`3,360` rows from `2025-01-01` through `2026-02-24`) with multi-scale store volumes, weekly and yearly seasonality, US holiday spikes, known-future `promo_flag` and `is_weekend` covariates, past-only `store_foot_traffic`, and heteroscedastic promotional noise.

**Launch stage:** `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, `ML.FORECAST`, `ML.EXPLAIN_FORECAST`, `ML.ARIMA_EVALUATE`, and `ML.ARIMA_COEFFICIENTS` are GA; `ML.METRICS` is in Preview.

**References:** `RESOURCES.md` (Full reference) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate with Application Default Credentials (`ADC`), and ensure the shared `bq_ml` dataset exists. No Cloud resource connection is required because every `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, and `ML.METRICS` call runs natively inside BigQuery.

```python
import os
from pathlib import Path
import google.auth

PROJECT_ID = 'your-gcp-project-id'  # <-- Replace with your project ID (or leave to auto-detect)
if PROJECT_ID == 'your-gcp-project-id':
    for _p in [Path.cwd(), *Path.cwd().parents]:
        if (_p / '.env').is_file():
            for _k, _v in (l.split('=', 1) for l in (_p / '.env').read_text().splitlines() if '=' in l and not l.strip().startswith('#')):
                os.environ.setdefault(_k.strip(), _v.strip().strip('\'"'))
            break
    PROJECT_ID = os.environ.get('GOOGLE_CLOUD_PROJECT') or google.auth.default()[1] or 'your-gcp-project-id'
LOCATION = 'US'  # BigQuery dataset location
DATASET_ID = 'bq_ml'  # Shared dataset across all bigquery-ml notebooks
```

### Environment

> **Already set up the project environment?** The cell below is a no-op — packages are already in your kernel. See the `setup` (Setup Reference) for details.
>
> **Running standalone** (Colab, Colab Enterprise, Vertex AI Workbench)? The cell below installs required packages into your current kernel.

```python
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from google.cloud import bigquery

client = bigquery.Client(project=PROJECT_ID, location=LOCATION)
pd.set_option('display.max_colwidth', None)
pd.set_option('display.max_columns', 20)
plt.rcParams.update({
    'figure.facecolor': 'white',
    'axes.facecolor': 'white',
    'axes.grid': True,
    'grid.alpha': 0.25,
    'axes.spines.top': False,
    'axes.spines.right': False,
    'font.size': 10,
})

# Create the shared dataset (idempotent)
dataset_ref = bigquery.DatasetReference(PROJECT_ID, DATASET_ID)
dataset = bigquery.Dataset(dataset_ref)
dataset.location = LOCATION
client.create_dataset(dataset, exists_ok=True)
print(f'Dataset {PROJECT_ID}.{DATASET_ID} ready')

NO_CACHE = bigquery.QueryJobConfig(use_query_cache=False)
PREFIX = 'workflow_abt_'
HORIZON = 14
```

---
## Step 1 — Generate the 8-store panel and anchored-from-end fold geometry

Before training any model, define the dataset, covariates, and temporal split contract explicitly. Every store series in `workflow_abt_panel` runs daily from `2025-01-01` through `2026-02-24` (`420` days across `8` stores = `3,360` rows) using deterministic `FARM_FINGERPRINT` noise so results reproduce cleanly:

- **Wide store volume spread (`80` to `1,150` base daily units):** A `14x` volume ratio between `store_01` and `store_08` exposes why volume-pooled Weighted Absolute Percentage Error (`WAPE`) reflects total business impact while unweighted percentage errors or raw-unit residual intervals distort small and large stores.
- **Two known-future covariates (`promo_flag`, `is_weekend`):** Planned promotions (`+24%` lift every 21-day cycle, staggered by store) and weekend flags are known ahead of time, so `ARIMA_PLUS_XREG` can use them cleanly at both `CREATE MODEL` and `ML.FORECAST` time.
- **One past-only observed signal (`store_foot_traffic`):** Observed historically up to `cutoff_date` but unknown over future horizons. `ARIMA_PLUS_XREG` requires every training regressor to be supplied for the full forecast horizon, so `store_foot_traffic` is excluded here and used as a `past_covariate_cols` contrast in `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`).
- **Heteroscedastic promotional and holiday noise:** Variance widens on promotion days (`+7.5%` noise multiplier) and major US holidays (`+6.0%`), testing whether `ML.FORECAST`'s parametric intervals maintain nominal `80%` coverage.

### Anchored-from-end folds and the BigQuery ML `trained_horizon = gap + H` rule

We slice `4` contiguous non-overlapping 14-day validation folds working backward from `2026-02-24` (`fold_id = 0, 1, 2, 3`). Inner folds `0..2` fit empirical interval calibration parameters in Step 5, while **`fold_id = 3` (`2026-02-11` through `2026-02-24`) stays strictly untouched** until final calibration validation.

Unlike zero-training `AI.FORECAST`, BigQuery ML **locks `horizon` inside `CREATE MODEL`**. When an operational reporting lag introduces a `gap = 3` day embargo (`cutoff_date = val_start - 1 - gap`), training with `horizon = 14` stops three days short of `val_end`. You must train with **`trained_horizon = gap + H = 17`**, forecast `17` steps forward, and discard the first `3` embargo steps (`date < val_start`) so `gap = 0` and `gap = 3` are scored on the exact same validation dates. Finally, the golden production invariant holds throughout: **never ship a backtest fold model to production** — always fit a separate `100%`-history model (Step 6).

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    PANEL["1. Deterministic 8-Store x 420-Day Panel<br/>(workflow_abt_panel · 3,360 daily rows)"] --> FOLDS["2. Anchored-from-End Fold Calendar<br/>(4 folds x 14d · gap=0 horizon=14 · gap=3 horizon=17)"]
    FOLDS --> INNER["3a. Inner Folds 0..2 (Train <= cutoff_date)<br/>Per-fold ARIMA_PLUS & ARIMA_PLUS_XREG<br/>+ OOF empirical residual quantile fit"]
    FOLDS --> HOLD["3b. Untouched Holdout Fold 3<br/>(2026-02-11 to 2026-02-24)<br/>Native vs OOF-calibrated 80% intervals"]
    INNER --> VIEWS["4. Unified OOF Table & 3 S&OP SQL Views<br/>(FVA Waterfall · Horizon Decay · Bias Exceptions)"]
    HOLD --> VIEWS
    PANEL --> PROD["5. Separate 100%-History Final Model<br/>(workflow_abt_final_model -> Next 14 Days)"]
    VIEWS --> PROD
```

```python
panel_sql = f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` AS
WITH stores AS (
  SELECT * FROM UNNEST([
    STRUCT('store_01' AS series_id, 80.0 AS base_level, 0.06 AS trend_per_day, 0 AS phase_offset),
    STRUCT('store_02', 140.0, 0.10, 3),
    STRUCT('store_03', 220.0, 0.14, 6),
    STRUCT('store_04', 350.0, 0.20, 9),
    STRUCT('store_05', 500.0, 0.26, 12),
    STRUCT('store_06', 680.0, 0.32, 15),
    STRUCT('store_07', 900.0, 0.38, 18),
    STRUCT('store_08', 1150.0, 0.45, 21)
  ])
),
calendar AS (
  SELECT
    date,
    DATE_DIFF(date, DATE('2025-01-01'), DAY) AS day_idx,
    EXTRACT(DAYOFWEEK FROM date) AS dow
  FROM UNNEST(GENERATE_DATE_ARRAY(DATE('2025-01-01'), DATE('2026-02-24'))) AS date
),
raw_grid AS (
  SELECT
    s.series_id,
    c.date,
    c.day_idx,
    c.dow,
    s.base_level,
    s.trend_per_day,
    IF(c.dow IN (1, 7), 1.0, 0.0) AS is_weekend,
    IF(MOD(c.day_idx + s.phase_offset, 21) IN (0, 1, 2), 1.0, 0.0) AS promo_flag,
    IF(
      FORMAT_DATE('%m-%d', c.date) IN ('01-01', '07-04', '11-27', '11-28', '12-24', '12-25'),
      1.0,
      0.0
    ) AS is_major_holiday,
    CASE c.dow
      WHEN 1 THEN 0.08
      WHEN 2 THEN -0.14
      WHEN 3 THEN -0.10
      WHEN 4 THEN -0.02
      WHEN 5 THEN 0.04
      WHEN 6 THEN 0.12
      WHEN 7 THEN 0.18
    END AS weekly_mult,
    0.12 * SIN(2.0 * ACOS(-1.0) * c.day_idx / 365.25) AS yearly_mult,
    2.0 * (
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|u1|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5) +
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|u2|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5) +
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|u3|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
    ) AS z_shock,
    2.0 * (
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|f1|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5) +
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|f2|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
    ) AS z_traffic
  FROM stores s
  CROSS JOIN calendar c
)
SELECT
  series_id,
  date,
  day_idx,
  is_weekend,
  promo_flag,
  is_major_holiday,
  ROUND(
    GREATEST(
      10.0,
      (base_level + trend_per_day * day_idx) * 1.4
      * (1.0 + weekly_mult + yearly_mult + 0.22 * promo_flag + 0.20 * is_major_holiday)
      * (1.0 + 0.08 * z_shock + 0.04 * z_traffic)
    ),
    2
  ) AS store_foot_traffic,
  ROUND(
    GREATEST(
      5.0,
      (base_level + trend_per_day * day_idx)
      * (1.0 + weekly_mult + yearly_mult + 0.24 * promo_flag + 0.28 * is_major_holiday)
      * (1.0 + (0.055 + 0.075 * promo_flag + 0.06 * is_major_holiday) * z_shock)
    ),
    2
  ) AS daily_units
FROM raw_grid
ORDER BY series_id, date
"""
client.query(panel_sql).result()

folds_sql = f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}folds` AS
WITH fold_grid AS (
  SELECT
    fold_id,
    gap,
    DATE_SUB(DATE('2026-02-24'), INTERVAL (3 - fold_id) * {HORIZON} DAY) AS val_end
  FROM UNNEST([0, 1, 2, 3]) AS fold_id
  CROSS JOIN UNNEST([0, 3]) AS gap
)
SELECT
  fold_id,
  gap,
  DATE_SUB(DATE_SUB(val_end, INTERVAL {HORIZON - 1} DAY), INTERVAL 1 + gap DAY) AS cutoff_date,
  DATE_SUB(val_end, INTERVAL {HORIZON - 1} DAY) AS val_start,
  val_end,
  {HORIZON} AS horizon,
  {HORIZON} + gap AS trained_horizon,
  fold_id = 3 AS is_holdout_fold
FROM fold_grid
ORDER BY gap, fold_id
"""
client.query(folds_sql).result()

store_summary = client.query(f"""
SELECT
  series_id,
  COUNT(*) AS days,
  ROUND(MIN(daily_units), 1) AS min_units,
  ROUND(AVG(daily_units), 1) AS mean_units,
  ROUND(MAX(daily_units), 1) AS max_units,
  ROUND(100.0 * AVG(promo_flag), 1) AS promo_day_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel`
GROUP BY series_id
ORDER BY series_id
""").to_dataframe()

folds_df = client.query(f"""
SELECT fold_id, gap, cutoff_date, val_start, val_end, horizon, trained_horizon, is_holdout_fold
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}folds`
ORDER BY gap, fold_id
""").to_dataframe()

print(f'Panel rows: {int(store_summary["days"].sum()):,} across {len(store_summary)} stores')
display(store_summary)
print('\nAnchored-from-end rolling-origin calendar (gap=0 vs gap=3):')
display(folds_df)
```

**Step 1 takeaway:** The materialized panel contains `3,360` daily rows across `8` stores whose mean daily demand spans `98.4` units (`store_01`) to `1,333.3` units (`store_08`) — a `13.6x` scale ratio — with `14.3%` promotion days per store. Every `gap = 3` fold scores the exact same `val_start`..`val_end` dates as its `gap = 0` counterpart by moving `cutoff_date` back `3` days (`2025-12-27`..`2026-02-07`) and raising `trained_horizon` from `14` to `17`. Notice also that `fold_id = 0` (`2025-12-31`..`2026-01-13`) crosses New Year's Day (`2026-01-01`), while `fold_id = 3` (`2026-02-11`..`2026-02-24`) serves as the untouched calibration holdout.

---
## Step 2 — Per-fold `ARIMA_PLUS` and `ARIMA_PLUS_XREG` backtest loop (+ composite-ID check)

Standard rolling-origin backtesting for trainable BigQuery ML models runs a strict loop over each fold:

1. **Train strictly up to `cutoff_date`:** Run `CREATE OR REPLACE MODEL` filtering `date <= cutoff_date` so no future target or regressor leaks into model estimation.
2. **Forecast and extract diagnostics before teardown:** Call `ML.FORECAST(..., STRUCT(horizon, 0.80 AS confidence_level))`, `ML.ARIMA_EVALUATE`, and `ML.ARIMA_COEFFICIENTS` (plus `ML.EXPLAIN_FORECAST` on untouched holdout `fold_id = 3`). Notice that `ARIMA_PLUS_XREG` requires a **third future-covariates subquery** in `ML.FORECAST` and `ML.EXPLAIN_FORECAST` supplying `promo_flag` and `is_weekend` for every forecast date.
3. **Guaranteed cleanup in `finally:`:** Drop every temporary fold model immediately after its predictions and diagnostics are captured so backtesting never leaves orphan model artifacts in `bq_ml`.

Below we run the clean 4-fold loop for `ARIMA_PLUS`, `ARIMA_PLUS (US Holidays)`, and `ARIMA_PLUS_XREG` (`gap = 0`), then test whether BigQuery ML's **single-`CREATE MODEL` composite-ID shortcut** (`time_series_id_col = ['series_id', 'fold_key']`) reproduces the same predictions faster without leaking across folds.

```python
def run_per_fold_backtest(
    model_label: str,
    model_tag: str,
    model_type: str,
    holiday_region: str | None,
    gap: int,
    with_xreg: bool,
    collect_diagnostics: bool = False,
    collect_holdout_explain: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, float]:
    """Run leak-free per-fold rolling-origin backtesting with guaranteed DROP MODEL cleanup."""
    fold_rows = folds_df[folds_df['gap'] == gap].sort_values('fold_id')
    oof_parts: list[pd.DataFrame] = []
    eval_parts: list[pd.DataFrame] = []
    coef_parts: list[pd.DataFrame] = []
    explain_parts: list[pd.DataFrame] = []

    hol_opt = f"holiday_region = '{holiday_region}'," if holiday_region else ""
    xreg_select = ", promo_flag, is_weekend" if with_xreg else ""
    t_start = time.time()

    for row in fold_rows.itertuples(index=False):
        fid = int(row.fold_id)
        cutoff = str(row.cutoff_date)
        val_start = str(row.val_start)
        val_end = str(row.val_end)
        trained_h = int(row.trained_horizon)
        tmp_model = f"`{PROJECT_ID}.{DATASET_ID}.{PREFIX}tmp_{model_tag}_f{fid}`"

        try:
            create_sql = f"""
            CREATE OR REPLACE MODEL {tmp_model}
            OPTIONS(
              model_type = '{model_type}',
              time_series_timestamp_col = 'date',
              time_series_data_col = 'daily_units',
              time_series_id_col = 'series_id',
              {hol_opt}
              horizon = {trained_h}
            ) AS
            SELECT series_id, date, daily_units{xreg_select}
            FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel`
            WHERE date <= DATE('{cutoff}')
            """
            client.query(create_sql, job_config=NO_CACHE).result()

            if with_xreg:
                future_subquery = f"""
                (
                  SELECT series_id, date, promo_flag, is_weekend
                  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel`
                  WHERE date > DATE('{cutoff}') AND date <= DATE('{val_end}')
                )
                """
                fc_sql = f"""
                SELECT
                  '{model_label}' AS model_name,
                  {fid} AS fold_id,
                  {gap} AS gap,
                  series_id,
                  DATE(forecast_timestamp) AS date,
                  DATE_DIFF(DATE(forecast_timestamp), DATE('{val_start}'), DAY) + 1 AS horizon_step,
                  forecast_value AS y_hat,
                  standard_error,
                  prediction_interval_lower_bound AS y_lo,
                  prediction_interval_upper_bound AS y_hi
                FROM ML.FORECAST(
                  MODEL {tmp_model},
                  STRUCT({trained_h} AS horizon, 0.80 AS confidence_level),
                  {future_subquery}
                )
                WHERE DATE(forecast_timestamp) BETWEEN DATE('{val_start}') AND DATE('{val_end}')
                """
            else:
                fc_sql = f"""
                SELECT
                  '{model_label}' AS model_name,
                  {fid} AS fold_id,
                  {gap} AS gap,
                  series_id,
                  DATE(forecast_timestamp) AS date,
                  DATE_DIFF(DATE(forecast_timestamp), DATE('{val_start}'), DAY) + 1 AS horizon_step,
                  forecast_value AS y_hat,
                  standard_error,
                  prediction_interval_lower_bound AS y_lo,
                  prediction_interval_upper_bound AS y_hi
                FROM ML.FORECAST(
                  MODEL {tmp_model},
                  STRUCT({trained_h} AS horizon, 0.80 AS confidence_level)
                )
                WHERE DATE(forecast_timestamp) BETWEEN DATE('{val_start}') AND DATE('{val_end}')
                """
            oof_parts.append(client.query(fc_sql, job_config=NO_CACHE).to_dataframe())

            if collect_diagnostics:
                ev_df = client.query(f"""
                SELECT
                  '{model_label}' AS model_name,
                  {fid} AS fold_id,
                  series_id,
                  non_seasonal_p,
                  non_seasonal_d,
                  non_seasonal_q,
                  has_drift,
                  AIC,
                  variance,
                  has_holiday_effect,
                  has_spikes_and_dips,
                  has_step_changes
                FROM ML.ARIMA_EVALUATE(MODEL {tmp_model})
                """, job_config=NO_CACHE).to_dataframe()
                eval_parts.append(ev_df)

                if with_xreg:
                    co_df = client.query(f"""
                    SELECT
                      '{model_label}' AS model_name,
                      {fid} AS fold_id,
                      series_id,
                      processed_input,
                      weight
                    FROM ML.ARIMA_COEFFICIENTS(MODEL {tmp_model})
                    WHERE processed_input IS NOT NULL
                    """, job_config=NO_CACHE).to_dataframe()
                    coef_parts.append(co_df)

            if collect_holdout_explain and fid == 3 and with_xreg:
                ex_df = client.query(f"""
                SELECT
                  series_id,
                  DATE(time_series_timestamp) AS date,
                  time_series_type,
                  time_series_data,
                  trend,
                  COALESCE(seasonal_period_weekly, 0.0) AS seasonal_period_weekly,
                  COALESCE(seasonal_period_yearly, 0.0) AS seasonal_period_yearly,
                  COALESCE(holiday_effect, 0.0) AS holiday_effect,
                  COALESCE(attribution_promo_flag, 0.0) AS attribution_promo_flag,
                  COALESCE(attribution_is_weekend, 0.0) AS attribution_is_weekend,
                  COALESCE(attribution___INTERCEPT__, 0.0) AS attribution_intercept,
                  standard_error,
                  prediction_interval_lower_bound AS y_lo,
                  prediction_interval_upper_bound AS y_hi
                FROM ML.EXPLAIN_FORECAST(
                  MODEL {tmp_model},
                  STRUCT({trained_h} AS horizon, 0.80 AS confidence_level),
                  (
                    SELECT series_id, date, promo_flag, is_weekend
                    FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel`
                    WHERE date > DATE('{cutoff}') AND date <= DATE('{val_end}')
                  )
                )
                WHERE time_series_type = 'forecast'
                  AND DATE(time_series_timestamp) BETWEEN DATE('{val_start}') AND DATE('{val_end}')
                """, job_config=NO_CACHE).to_dataframe()
                explain_parts.append(ex_df)
        finally:
            client.query(f"DROP MODEL IF EXISTS {tmp_model}").result()

    elapsed_s = time.time() - t_start
    return (
        pd.concat(oof_parts, ignore_index=True),
        pd.concat(eval_parts, ignore_index=True) if eval_parts else pd.DataFrame(),
        pd.concat(coef_parts, ignore_index=True) if coef_parts else pd.DataFrame(),
        pd.concat(explain_parts, ignore_index=True) if explain_parts else pd.DataFrame(),
        elapsed_s,
    )

oof_ap_base, eval_ap_base, _, _, t_ap_base = run_per_fold_backtest(
    'ARIMA_PLUS', 'ap_base', 'ARIMA_PLUS', None, gap=0, with_xreg=False, collect_diagnostics=True
)
oof_ap_us, eval_ap_us, _, _, t_ap_us = run_per_fold_backtest(
    'ARIMA_PLUS (US Holidays)', 'ap_us', 'ARIMA_PLUS', 'US', gap=0, with_xreg=False, collect_diagnostics=True
)
oof_xreg, eval_xreg, coef_xreg, explain_f3, t_xreg = run_per_fold_backtest(
    'ARIMA_PLUS_XREG', 'xreg', 'ARIMA_PLUS_XREG', 'US', gap=0, with_xreg=True,
    collect_diagnostics=True, collect_holdout_explain=True
)

# Materialize per-fold OOF predictions and diagnostic tables into bq_ml
oof_models_df = pd.concat([oof_ap_base, oof_ap_us, oof_xreg], ignore_index=True)
eval_all_df = pd.concat([eval_ap_base, eval_ap_us, eval_xreg], ignore_index=True)

client.load_table_from_dataframe(
    oof_models_df, f"{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof_models",
    job_config=bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE'),
).result()
client.load_table_from_dataframe(
    eval_all_df, f"{PROJECT_ID}.{DATASET_ID}.{PREFIX}arima_eval",
    job_config=bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE'),
).result()
client.load_table_from_dataframe(
    coef_xreg, f"{PROJECT_ID}.{DATASET_ID}.{PREFIX}arima_coef",
    job_config=bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE'),
).result()
client.load_table_from_dataframe(
    explain_f3, f"{PROJECT_ID}.{DATASET_ID}.{PREFIX}explain_f3",
    job_config=bigquery.LoadJobConfig(write_disposition='WRITE_TRUNCATE'),
).result()

# Verify zero temporary fold models remain in bq_ml
leftover_tmp = [m.model_id for m in client.list_models(f"{PROJECT_ID}.{DATASET_ID}") if m.model_id.startswith(f"{PREFIX}tmp_")]
runtime_df = pd.DataFrame([
    {'model_name': 'ARIMA_PLUS', 'folds_trained': 4, 'oof_rows': len(oof_ap_base), 'wall_seconds': round(t_ap_base, 2)},
    {'model_name': 'ARIMA_PLUS (US Holidays)', 'folds_trained': 4, 'oof_rows': len(oof_ap_us), 'wall_seconds': round(t_ap_us, 2)},
    {'model_name': 'ARIMA_PLUS_XREG', 'folds_trained': 4, 'oof_rows': len(oof_xreg), 'wall_seconds': round(t_xreg, 2)},
])
print(f'Remaining temporary fold models after finally cleanup: {len(leftover_tmp)}')
display(runtime_df)
```

```python
def benchmark_composite_id(
    model_label: str,
    model_name_suffix: str,
    model_type: str,
    with_xreg: bool,
    per_fold_oof: pd.DataFrame,
    per_fold_seconds: float,
) -> tuple[dict, pd.DataFrame]:
    """Train all 8 stores x 4 folds in ONE CREATE MODEL using composite time_series_id_col."""
    comp_model = f"`{PROJECT_ID}.{DATASET_ID}.{PREFIX}{model_name_suffix}`"
    xreg_cols = ", p.promo_flag, p.is_weekend" if with_xreg else ""
    t0 = time.time()
    coef_check = pd.DataFrame()
    try:
        client.query(f"""
        CREATE OR REPLACE MODEL {comp_model}
        OPTIONS(
          model_type = '{model_type}',
          time_series_timestamp_col = 'date',
          time_series_data_col = 'daily_units',
          time_series_id_col = ['series_id', 'fold_key'],
          holiday_region = 'US',
          horizon = {HORIZON}
        ) AS
        SELECT
          p.series_id,
          CONCAT('fold_', CAST(f.fold_id AS STRING)) AS fold_key,
          p.date,
          p.daily_units{xreg_cols}
        FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
        JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}folds` f
          ON f.gap = 0 AND p.date <= f.cutoff_date
        """, job_config=NO_CACHE).result()

        if with_xreg:
            fc_sql = f"""
            SELECT
              series_id,
              CAST(REPLACE(fold_key, 'fold_', '') AS INT64) AS fold_id,
              DATE(forecast_timestamp) AS date,
              forecast_value AS comp_y_hat,
              prediction_interval_lower_bound AS comp_y_lo,
              prediction_interval_upper_bound AS comp_y_hi
            FROM ML.FORECAST(
              MODEL {comp_model},
              STRUCT({HORIZON} AS horizon, 0.80 AS confidence_level),
              (
                SELECT
                  p.series_id,
                  CONCAT('fold_', CAST(f.fold_id AS STRING)) AS fold_key,
                  p.date,
                  p.promo_flag,
                  p.is_weekend
                FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
                JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}folds` f
                  ON f.gap = 0 AND p.date BETWEEN f.val_start AND f.val_end
              )
            )
            """
            coef_check = client.query(f"""
            SELECT series_id, fold_key, processed_input, ROUND(weight, 6) AS weight
            FROM ML.ARIMA_COEFFICIENTS(MODEL {comp_model})
            WHERE series_id IN ('store_01', 'store_08')
              AND fold_key IN ('fold_0', 'fold_3')
              AND processed_input = 'promo_flag'
            ORDER BY series_id, fold_key
            """, job_config=NO_CACHE).to_dataframe()
        else:
            fc_sql = f"""
            SELECT
              series_id,
              CAST(REPLACE(fold_key, 'fold_', '') AS INT64) AS fold_id,
              DATE(forecast_timestamp) AS date,
              forecast_value AS comp_y_hat,
              prediction_interval_lower_bound AS comp_y_lo,
              prediction_interval_upper_bound AS comp_y_hi
            FROM ML.FORECAST(
              MODEL {comp_model},
              STRUCT({HORIZON} AS horizon, 0.80 AS confidence_level)
            )
            """
        comp_df = client.query(fc_sql, job_config=NO_CACHE).to_dataframe()
        comp_seconds = time.time() - t0
    finally:
        client.query(f"DROP MODEL IF EXISTS {comp_model}").result()

    joined = per_fold_oof.merge(comp_df, on=['series_id', 'fold_id', 'date'], how='inner')
    abs_diff = (joined['y_hat'] - joined['comp_y_hat']).abs()
    summary = {
        'model_name': model_label,
        'per_fold_4jobs_s': round(per_fold_seconds, 2),
        'composite_1job_s': round(comp_seconds, 2),
        'speedup_x': round(per_fold_seconds / comp_seconds, 2),
        'matched_rows': len(joined),
        'max_abs_diff': round(float(abs_diff.max()), 6),
        'mean_abs_diff': round(float(abs_diff.mean()), 6),
    }
    return summary, coef_check

comp_ap_res, _ = benchmark_composite_id(
    'ARIMA_PLUS (US Holidays)', 'comp_ap_us', 'ARIMA_PLUS', False, oof_ap_us, t_ap_us
)
comp_xreg_res, comp_xreg_coefs = benchmark_composite_id(
    'ARIMA_PLUS_XREG', 'comp_xreg', 'ARIMA_PLUS_XREG', True, oof_xreg, t_xreg
)

comp_bench_df = pd.DataFrame([comp_ap_res, comp_xreg_res])
print('Single-CREATE MODEL composite ID (time_series_id_col = [series_id, fold_key]) vs 4-job per-fold loop:')
display(comp_bench_df)
print('\nComposite ARIMA_PLUS_XREG promo_flag weights across fold_0 vs fold_3 (proving per-ID isolation):')
display(comp_xreg_coefs)
```

**Step 2 takeaway:** Both `ARIMA_PLUS` and `ARIMA_PLUS_XREG` support multi-fold composite IDs (`time_series_id_col = ['series_id', 'fold_key']`) natively in a single `CREATE MODEL` job:
- **`ARIMA_PLUS (US Holidays)`:** `4.19x` faster (`44.03s` across 4 jobs down to `10.52s` in 1 job) with **exact `0.000000` difference** across all `448` out-of-fold rows.
- **`ARIMA_PLUS_XREG`:** `4.16x` faster (`73.59s` down to `17.71s`) with `0.055479` max difference (`0.00208` mean difference across `448` rows) and zero cross-fold leakage — BigQuery ML fits an independent linear regression for each `(series_id, fold_key)` pair (`store_01` `promo_flag` weight `28.051542` on `fold_0` vs. `28.418961` on `fold_3`; `store_08` `413.170329` vs. `422.840379`).

Keep the per-fold `CREATE MODEL` loop whenever folds require **different `horizon` values** (such as `gap = 0` vs. `gap = 3`), **different `CREATE MODEL` options**, independent fold checkpointing, or when `series_count * fold_count` approaches per-model ID limits (`100,000` for `ARIMA_PLUS_XREG`; `1,000,000` for `ARIMA_PLUS`).

---
## Step 3 — Cross-fold parameter stability, `ML.EXPLAIN_FORECAST`, and reporting-lag embargo (`gap = 3`)

Trainable time-series models earn their `CREATE MODEL` step when planners and model-risk teams need transparent diagnostics rather than black-box point forecasts:

1. **Cross-fold parameter stability (`ML.ARIMA_EVALUATE` and `ML.ARIMA_COEFFICIENTS`):** Check whether auto-ARIMA orders `(p, d, q)`, drift flags, Akaike Information Criterion (`AIC`), and `promo_flag` / `is_weekend` linear weights stay consistent as new weeks enter the training window. Wild coefficient swings across consecutive folds signal misspecified regressors or structural breaks.
2. **Additive forecast decomposition (`ML.EXPLAIN_FORECAST`):** On untouched holdout `fold_id = 3`, decompose `ARIMA_PLUS_XREG` forecasts into `attribution___INTERCEPT__`, `trend`, `seasonal_period_weekly`, `holiday_effect`, `attribution_promo_flag`, and `attribution_is_weekend`.
   > **Verified `forecast_limit_lower_bound` gotcha:** Never combine `forecast_limit_lower_bound` with `ML.EXPLAIN_FORECAST` or `ARIMA_PLUS_XREG`. As verified in `models/arima_plus` (`ARIMA_PLUS`) and `models/arima_plus_xreg` (`ARIMA_PLUS_XREG`), `ARIMA_PLUS` accepts `forecast_limit_lower_bound` at training time but breaks `ML.EXPLAIN_FORECAST`, while `ARIMA_PLUS_XREG` rejects `forecast_limit_lower_bound` outright at `CREATE MODEL` time.
3. **Reporting-lag embargo (`gap = 3`, `trained_horizon = 17`):** Measure how much accuracy degrades when actuals arrive three days late, holding validation dates identical to `gap = 0`.

```python
stability_eval = client.query(f"""
SELECT
  series_id,
  STRING_AGG(
    CONCAT('(', CAST(non_seasonal_p AS STRING), ',', CAST(non_seasonal_d AS STRING), ',', CAST(non_seasonal_q AS STRING), ')'),
    ' -> ' ORDER BY fold_id
  ) AS pdq_across_folds,
  COUNT(DISTINCT CONCAT(CAST(non_seasonal_p AS STRING), ',', CAST(non_seasonal_d AS STRING), ',', CAST(non_seasonal_q AS STRING))) AS unique_orders,
  COUNTIF(has_drift) AS folds_with_drift,
  ROUND(MIN(AIC), 1) AS min_aic,
  ROUND(MAX(AIC), 1) AS max_aic
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}arima_eval`
WHERE model_name = 'ARIMA_PLUS_XREG'
GROUP BY series_id
ORDER BY series_id
""").to_dataframe()

stability_coef = client.query(f"""
SELECT
  series_id,
  processed_input,
  ROUND(MIN(weight), 2) AS min_weight,
  ROUND(AVG(weight), 2) AS mean_weight,
  ROUND(MAX(weight), 2) AS max_weight,
  ROUND(100.0 * SAFE_DIVIDE(MAX(weight) - MIN(weight), ABS(AVG(weight))), 2) AS range_pct_of_mean
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}arima_coef`
WHERE processed_input IN ('promo_flag', 'is_weekend')
GROUP BY series_id, processed_input
ORDER BY processed_input, series_id
""").to_dataframe()

explain_store5 = client.query(f"""
SELECT
  e.date,
  p.daily_units AS actual_units,
  ROUND(e.time_series_data, 2) AS forecast_units,
  ROUND(e.attribution_intercept + e.trend, 2) AS base_plus_trend,
  ROUND(e.seasonal_period_weekly, 2) AS weekly_effect,
  ROUND(e.holiday_effect, 2) AS raw_holiday_sum,
  ROUND(
    e.time_series_data - (
      e.attribution_intercept + e.trend + e.seasonal_period_weekly
      + e.seasonal_period_yearly + e.attribution_promo_flag + e.attribution_is_weekend
    ),
    2
  ) AS applied_holiday,
  ROUND(e.attribution_promo_flag, 2) AS promo_attr,
  ROUND(e.attribution_is_weekend, 2) AS weekend_attr
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}explain_f3` e
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
  USING (series_id, date)
WHERE e.series_id = 'store_05'
ORDER BY e.date
""").to_dataframe()

print('ARIMA_PLUS_XREG (p, d, q) and AIC stability across folds 0..3:')
display(stability_eval)
print('\nARIMA_PLUS_XREG regressor weight stability across folds 0..3:')
display(stability_coef)
print('\nHoldout fold_id = 3 ML.EXPLAIN_FORECAST decomposition (store_05):')
display(explain_store5)
```

```python
oof_xreg_gap3, _, _, _, t_xreg_gap3 = run_per_fold_backtest(
    'ARIMA_PLUS_XREG (Gap=3)', 'xreg_gap3', 'ARIMA_PLUS_XREG', 'US', gap=3, with_xreg=True
)

# Append gap=3 OOF rows to workflow_abt_oof_models
client.load_table_from_dataframe(
    oof_xreg_gap3, f"{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof_models",
    job_config=bigquery.LoadJobConfig(write_disposition='WRITE_APPEND'),
).result()

embargo_cmp = client.query(f"""
SELECT
  m.model_name,
  m.gap,
  COUNT(*) AS eval_rows,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(p.daily_units - m.y_hat)), SUM(ABS(p.daily_units))), 2) AS wape_pct,
  ROUND(100.0 * SAFE_DIVIDE(SUM(m.y_hat - p.daily_units), SUM(ABS(p.daily_units))), 2) AS bias_pct,
  ROUND(100.0 * AVG(IF(p.daily_units BETWEEN m.y_lo AND m.y_hi, 1.0, 0.0)), 1) AS coverage_80_pct,
  ROUND(AVG(m.y_hi - m.y_lo), 2) AS mean_width,
  ROUND(
    AVG((m.y_hi - m.y_lo) + 10.0 * GREATEST(0.0, m.y_lo - p.daily_units) + 10.0 * GREATEST(0.0, p.daily_units - m.y_hi)),
    2
  ) AS winkler_80
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof_models` m
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
  USING (series_id, date)
WHERE m.model_name IN ('ARIMA_PLUS_XREG', 'ARIMA_PLUS_XREG (Gap=3)')
GROUP BY m.model_name, m.gap
ORDER BY m.gap
""").to_dataframe()

print(f'ARIMA_PLUS_XREG (Gap=3, trained_horizon=17) completed 4 folds in {t_xreg_gap3:.2f}s')
display(embargo_cmp)
```

**Step 3 takeaway:** Three practical diagnostics emerge directly from the live tables:
- **Stable structure across folds:** `ARIMA_PLUS_XREG` converges mainly on `(0,1,1)` / `(1,1,1)` across stores, and `is_weekend` / `promo_flag` weights stay within `1.51%`–`11.01%` of their 4-fold mean (`store_01` promo lift `~27.85` units; `store_08` `~414.69` units).
- **Overlapping built-in US holidays in `ML.EXPLAIN_FORECAST`:** On `2026-02-16` and `2026-02-17` (where Mardi Gras and Presidents' Day overlap in `holiday_region = 'US'`), the summary `holiday_effect` column (`67.17` and `90.53`) sums both overlapping holiday columns, whereas `time_series_data` applies only the dominant single holiday (`applied_holiday = 50.01` and `52.75`). Fitting single-observation minor US holidays on ~13 months of data also explains why `holiday_region = 'US'` adds noise on dates that have no true lift in this panel.
- **Modest reporting-lag cost (`gap = 3`):** Pulling `cutoff_date` back 3 days (`trained_horizon = 17`) nudges pooled `WAPE` up by only `0.05` percentage points (`7.48%` to `7.53%`) on identical validation dates because known-future `promo_flag` and `is_weekend` regressors carry the primary short-horizon lift.

---
## Step 4 — Pure-SQL `Seasonal Naive` baseline, `S&OP` diagnostic views, and `ML.METRICS`

Raw error averages hide whether a trainable model truly beats a zero-effort rule of thumb. To build a production Sales and Operations Planning (`S&OP`) scorecard that matches `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`) verbatim, we unite a **pure-SQL leak-free `Seasonal Naive` baseline** (`DATE_SUB(date, INTERVAL 7 * CAST(CEIL(h / 7.0) AS INT64) DAY)`, ensuring every lagged observation sits strictly on or before `cutoff_date`) with all four `ARIMA_*` model runs into `workflow_abt_oof`, then expose three reusable SQL views:

- **`workflow_abt_v_fva_waterfall`:** Pooled Weighted Absolute Percentage Error (`WAPE`), Forecast Value Added (`FVA`) in percentage points versus `Seasonal Naive`, Mean Absolute Scaled Error (`MASE`, scaled per store and fold by in-sample 7-day naive Mean Absolute Error), signed Bias (`%`), `80%` empirical interval coverage, mean width, Winkler interval score (`alpha = 0.20`), and average pinball loss across the 10th and 90th quantiles.
- **`workflow_abt_v_horizon_decay`:** Pooled `WAPE`, signed Bias, and `80%` coverage step-by-step across forecast horizons `h = 1..14`.
- **`workflow_abt_v_bias_exceptions`:** Per-store cumulative bias audit using Brown's Tracking Signal (`SUM(y_hat - y_true) / MAD`), flagging sustained directional drift whenever `ABS(tracking_signal) > 4.0`.

We also cross-verify standard regression metrics (`MAE`, `RMSE`, `R²`) using model-free `functions/evaluation` (`ML.METRICS`) on a materialized `TABLE` (never an inline subquery, avoiding the verified `80038528` internal-error gotcha documented in `evaluation.ipynb`).

```python
oof_sql = f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof` AS
WITH in_sample_scales AS (
  SELECT
    f.fold_id,
    f.gap,
    p.series_id,
    AVG(ABS(p.daily_units - prev.daily_units)) AS in_sample_s7_mae
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}folds` f
  JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
    ON p.date <= f.cutoff_date
  JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` prev
    ON prev.series_id = p.series_id
   AND prev.date = DATE_SUB(p.date, INTERVAL 7 DAY)
  GROUP BY f.fold_id, f.gap, p.series_id
),
seasonal_naive AS (
  SELECT
    'Seasonal Naive' AS model_name,
    f.fold_id,
    0 AS gap,
    p.series_id,
    p.date,
    DATE_DIFF(p.date, f.val_start, DAY) + 1 AS horizon_step,
    p_lag.daily_units AS y_hat,
    CAST(NULL AS FLOAT64) AS standard_error,
    CAST(NULL AS FLOAT64) AS y_lo,
    CAST(NULL AS FLOAT64) AS y_hi
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}folds` f
  JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
    ON p.date BETWEEN f.val_start AND f.val_end
  JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p_lag
    ON p_lag.series_id = p.series_id
   AND p_lag.date = DATE_SUB(
         p.date,
         INTERVAL 7 * CAST(CEIL(DATE_DIFF(p.date, f.cutoff_date, DAY) / 7.0) AS INT64) DAY
       )
  WHERE f.gap = 0
),
all_preds AS (
  SELECT * FROM seasonal_naive
  UNION ALL
  SELECT
    model_name, fold_id, gap, series_id, date, horizon_step,
    y_hat, standard_error, y_lo, y_hi
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof_models`
)
SELECT
  a.model_name,
  a.fold_id,
  a.gap,
  a.series_id,
  a.date,
  a.horizon_step,
  p.promo_flag,
  p.is_weekend,
  p.is_major_holiday,
  p.daily_units AS y_true,
  a.y_hat,
  a.standard_error,
  a.y_lo,
  a.y_hi,
  s.in_sample_s7_mae
FROM all_preds a
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel` p
  USING (series_id, date)
JOIN in_sample_scales s
  ON s.fold_id = a.fold_id
 AND s.gap = a.gap
 AND s.series_id = a.series_id
"""
client.query(oof_sql).result()

# View 1: FVA Waterfall
client.query(f"""
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.{PREFIX}v_fva_waterfall` AS
WITH agg AS (
  SELECT
    model_name,
    COUNT(*) AS n_obs,
    100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))) AS wape_pct,
    AVG(SAFE_DIVIDE(ABS(y_true - y_hat), in_sample_s7_mae)) AS mase,
    100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))) AS bias_pct,
    100.0 * AVG(IF(y_lo IS NOT NULL, IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0), NULL)) AS coverage_80_pct,
    AVG(IF(y_lo IS NOT NULL, y_hi - y_lo, NULL)) AS mean_width,
    AVG(
      IF(
        y_lo IS NOT NULL,
        (y_hi - y_lo)
        + 10.0 * GREATEST(0.0, y_lo - y_true)
        + 10.0 * GREATEST(0.0, y_true - y_hi),
        NULL
      )
    ) AS winkler_80,
    AVG(
      IF(
        y_lo IS NOT NULL,
        0.5 * (
          IF(y_true >= y_lo, 0.10 * (y_true - y_lo), 0.90 * (y_lo - y_true))
          + IF(y_true >= y_hi, 0.90 * (y_true - y_hi), 0.10 * (y_hi - y_true))
        ),
        NULL
      )
    ) AS pinball_10_90
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof`
  GROUP BY model_name
),
naive_ref AS (
  SELECT wape_pct AS naive_wape_pct
  FROM agg
  WHERE model_name = 'Seasonal Naive'
)
SELECT
  a.model_name,
  a.n_obs,
  ROUND(a.wape_pct, 2) AS wape_pct,
  ROUND(n.naive_wape_pct - a.wape_pct, 2) AS fva_wape_pts,
  ROUND(a.mase, 3) AS mase,
  ROUND(a.bias_pct, 2) AS bias_pct,
  ROUND(a.coverage_80_pct, 1) AS coverage_80_pct,
  ROUND(a.mean_width, 2) AS mean_width,
  ROUND(a.winkler_80, 2) AS winkler_80,
  ROUND(a.pinball_10_90, 2) AS pinball_10_90
FROM agg a
CROSS JOIN naive_ref n
ORDER BY a.wape_pct DESC
""").result()

# View 2: Horizon Decay (h = 1..14)
client.query(f"""
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.{PREFIX}v_horizon_decay` AS
SELECT
  model_name,
  horizon_step,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))), 2) AS bias_pct,
  ROUND(100.0 * AVG(IF(y_lo IS NOT NULL, IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0), NULL)), 1) AS coverage_80_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof`
GROUP BY model_name, horizon_step
ORDER BY model_name, horizon_step
""").result()

# View 3: Bias Exceptions (Brown's Tracking Signal per store)
client.query(f"""
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.{PREFIX}v_bias_exceptions` AS
SELECT
  model_name,
  series_id,
  COUNT(*) AS eval_days,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))), 2) AS bias_pct,
  ROUND(AVG(ABS(y_hat - y_true)), 2) AS mad,
  ROUND(SAFE_DIVIDE(SUM(y_hat - y_true), AVG(ABS(y_hat - y_true))), 2) AS tracking_signal,
  ABS(SAFE_DIVIDE(SUM(y_hat - y_true), AVG(ABS(y_hat - y_true)))) > 4.0 AS is_bias_exception
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof`
GROUP BY model_name, series_id
ORDER BY model_name, ABS(tracking_signal) DESC
""").result()

# Materialize single-model OOF table for model-free ML.METRICS verification (TABLE form avoids 80038528)
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}xreg_oof_eval` AS
SELECT y_true, y_hat
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof`
WHERE model_name = 'ARIMA_PLUS_XREG'
""").result()

fva_df = client.query(f"SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}v_fva_waterfall`").to_dataframe()
decay_df = client.query(f"SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}v_horizon_decay`").to_dataframe()
bias_exc_df = client.query(f"""
SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}v_bias_exceptions`
WHERE model_name = 'ARIMA_PLUS_XREG'
ORDER BY ABS(tracking_signal) DESC
""").to_dataframe()

ml_metrics_df = client.query(f"""
SELECT
  ROUND(mean_absolute_error, 4) AS mae,
  ROUND(SQRT(mean_squared_error), 4) AS rmse,
  ROUND(r2_score, 4) AS r2_score,
  ROUND(mean_squared_log_error, 6) AS msle
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}xreg_oof_eval`,
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)
""").to_dataframe()

print('View 1 — workflow_abt_v_fva_waterfall (all 4 folds, 448 store-days per model):')
display(fva_df)
print('\nView 3 — workflow_abt_v_bias_exceptions (ARIMA_PLUS_XREG, |TS| > 4.0 flagged):')
display(bias_exc_df)
print('\nModel-free ML.METRICS regression verification on materialized ARIMA_PLUS_XREG OOF table:')
display(ml_metrics_df)
```

```python
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.8, 5.6), dpi=150)

# Panel A: Horizon-decay WAPE curve with overall FVA summary in legend
fva_lookup = fva_df.set_index('model_name').to_dict('index')
plot_specs = [
    ('Seasonal Naive', '#70757A', '--', 'o', 2.0),
    ('ARIMA_PLUS (US Holidays)', '#EA4335', ':', 's', 1.9),
    ('ARIMA_PLUS', '#F9AB00', '-.', '^', 2.0),
    ('ARIMA_PLUS_XREG (Gap=3)', '#34A853', '--', 'D', 2.0),
    ('ARIMA_PLUS_XREG', '#1A73E8', '-', 'o', 2.6),
]

for name, color, ls, marker, lw in plot_specs:
    sub = decay_df[decay_df['model_name'] == name].sort_values('horizon_step')
    meta = fva_lookup[name]
    fva_str = f"+{meta['fva_wape_pts']:.2f}" if meta['fva_wape_pts'] > 0 else f"{meta['fva_wape_pts']:.2f}"
    label = f"{name} (WAPE {meta['wape_pct']:.2f}%, FVA {fva_str} pts)"
    ax1.plot(
        sub['horizon_step'], sub['wape_pct'],
        color=color, linestyle=ls, marker=marker, markersize=4.5, linewidth=lw, label=label
    )

ax1.set_title('A. Horizon-Decay WAPE & Overall Forecast Value Added (FVA)', fontweight='bold', pad=10)
ax1.set_xlabel('Forecast Horizon Step (h = 1..14 days)')
ax1.set_ylabel('Pooled WAPE (%)')
ax1.set_xticks(range(1, 15))
ax1.set_ylim(0, 27.5)
ax1.legend(loc='upper left', fontsize=8.3, frameon=True, framealpha=0.95)

# Panel B: ML.EXPLAIN_FORECAST additive attribution for store_05 (holdout fold 3)
ex5 = explain_store5.copy()
ex5['date_lbl'] = pd.to_datetime(ex5['date']).dt.strftime('%m-%d')
x_pos = np.arange(len(ex5))

baseline_wk = (ex5['base_plus_trend'] + ex5['weekly_effect']).to_numpy(dtype=float)
promo_vals = ex5['promo_attr'].to_numpy(dtype=float)
wknd_vals = ex5['weekend_attr'].to_numpy(dtype=float)
hol_vals = ex5['applied_holiday'].to_numpy(dtype=float)

# Base (Intercept + Trend + Weekly) is strictly positive; stack Promo & Weekend upward cleanly
ax2.bar(
    x_pos, baseline_wk, width=0.62, color='#DCE4F0', edgecolor='#8FA4BF', linewidth=0.7,
    label='Baseline (Intercept + Trend + Weekly)'
)
top_stack = baseline_wk.copy()
ax2.bar(x_pos, promo_vals, width=0.62, bottom=top_stack, color='#34A853', label='Promo Attribution')
top_stack = top_stack + promo_vals
ax2.bar(x_pos, wknd_vals, width=0.62, bottom=top_stack, color='#F9AB00', label='Weekend Attribution')
top_stack = top_stack + wknd_vals

hol_pos = np.maximum(hol_vals, 0.0)
hol_neg = np.minimum(hol_vals, 0.0)
ax2.bar(x_pos, hol_pos, width=0.62, bottom=top_stack, color='#EA4335', label='Holiday Effect (+)')
ax2.bar(
    x_pos, -hol_neg, width=0.62, bottom=top_stack + hol_neg,
    color='#FAD2CF', edgecolor='#C5221F', hatch='///', linewidth=0.8, label='Holiday Effect (-)'
)

ax2.plot(x_pos, ex5['forecast_units'], color='#1A73E8', linewidth=2.2, marker='s', markersize=4.5, zorder=4, label='Forecast Total')
ax2.scatter(x_pos, ex5['actual_units'], color='#202124', s=36, zorder=5, label='Actual Units')

ax2.set_title('B. ML.EXPLAIN_FORECAST Attribution — store_05 (Holdout Fold 3)', fontweight='bold', pad=10)
ax2.set_xlabel('Validation Date (2026)')
ax2.set_ylabel('Daily Units')
ax2.set_xticks(x_pos)
ax2.set_xticklabels(ex5['date_lbl'], rotation=45, ha='right', fontsize=8.5)
ax2.set_ylim(0, 1260)
ax2.legend(loc='upper left', ncol=2, fontsize=8.0, frameon=True, framealpha=0.95)

plt.tight_layout(w_pad=2.5)
plt.show()
```

**Step 4 takeaway:** Across all `448` out-of-fold store-days, every trainable BigQuery ML model beats `Seasonal Naive` (`12.17%` `WAPE`, `1.233` `MASE`):
- **`ARIMA_PLUS_XREG` leads the waterfall** at **`7.48%` `WAPE`** (`+4.69` percentage points `FVA`, `0.768` `MASE`, verified by model-free `ML.METRICS` at `MAE = 49.8295`, `RMSE = 87.8755`, and `R² = 0.9654`).
- **Regional holiday over-parameterization on short history:** Plain `ARIMA_PLUS` (`8.52%` `WAPE`, `+3.65` pts `FVA`) outperforms `ARIMA_PLUS (US Holidays)` (`9.24%` `WAPE`, `+2.93` pts `FVA`) because estimating 20 built-in US holidays from ~13 months of daily history adds noise on minor holidays that have zero true demand lift.
- **Interval under-coverage and directional bias:** Despite strong point accuracy, `ARIMA_PLUS_XREG`'s native `80%` prediction intervals cover only **`65.4%`** of actuals (`Winkler = 289.13`), and Brown's Tracking Signal flags `7` of `8` stores (`|TS| > 4.0`, ranging from `-18.85` to `-46.16`) for modest negative seasonal-turn bias (`-3.64%` overall). Step 5 corrects that interval gap strictly out-of-fold.

---
## Step 5 — Out-of-fold empirical residual and interval calibration in SQL (held-out fold 3)

Step 4 showed a classic production gap: `ARIMA_PLUS_XREG` delivers strong point forecasts, yet its native `80%` prediction intervals cover only `65.4%` overall under promotional variance spikes and seasonal-turn bias. As verified in `workflows/causal_effect` (`Causal Effect`), `ML.FORECAST` builds symmetric Gaussian intervals `forecast_value +/- q * standard_error` using a constant multiplier (`1.2823` at `confidence_level = 0.80`, matching the inverse of Abramowitz and Stegun 26.2.18 to six significant digits). That parametric formula assumes symmetric, homoscedastic, zero-mean Gaussian residuals — an assumption that breaks whenever variance expands on promotional days or forecast bias shifts across horizons.

To fix coverage without touching the underlying `CREATE MODEL` job, we fit **Out-of-Fold (`OOF`) empirical residual quantiles (`PERCENTILE_CONT`) strictly on inner folds `fold_id IN (0, 1, 2)`** grouped into three horizon bands (`1-3`, `4-7`, `8-14`) and evaluate them strictly on **untouched holdout `fold_id = 3`**.

### Why residual scaling matters on a `14x` multi-store panel

We compare three SQL calibration formulations side by side on untouched holdout `fold_id = 3`:
1. **Raw additive residual quantiles (`y_hat + q10`, `y_hat + q90`):** Pools raw unit residuals (`y_true - y_hat`) across stores of size `80` and `1,150`. Because one fixed unit band is far too wide for small stores and too narrow for flagship stores, it can actually **worsen** the Winkler interval score.
2. **`standard_error`-normalized conformal quantiles (`y_hat + z_q10 * SE`, `y_hat + z_q90 * SE`):** Standardizes inner-fold residuals by `ML.FORECAST`'s own `standard_error` (`z = (y_true - y_hat) / standard_error`). This preserves store-specific scale while replacing the symmetric Gaussian multiplier (`+/- 1.2823`) with asymmetric empirical `10th`/`90th` percentiles learned from inner-fold errors.
3. **Relative residual quantiles (`y_hat * (1 + r_q10)`, `y_hat * (1 + r_q90)`):** Expresses residuals as fractions of predicted volume (`r = (y_true - y_hat) / y_hat`), scaling intervals smoothly with demand level and also letting us compare **median (`r_q50`) vs. mean (`r_mean`) residual bias correction** for `WAPE` vs. `RMSE`.

```python
cal_q_sql = f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}cal_quantiles` AS
WITH inner_res AS (
  SELECT
    CASE
      WHEN horizon_step BETWEEN 1 AND 3 THEN '1-3'
      WHEN horizon_step BETWEEN 4 AND 7 THEN '4-7'
      ELSE '8-14'
    END AS horizon_band,
    y_true - y_hat AS add_res,
    SAFE_DIVIDE(y_true - y_hat, standard_error) AS std_res,
    SAFE_DIVIDE(y_true - y_hat, y_hat) AS rel_res
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof`
  WHERE model_name = 'ARIMA_PLUS_XREG'
    AND fold_id IN (0, 1, 2)
),
band_quantiles AS (
  SELECT DISTINCT
    horizon_band,
    PERCENTILE_CONT(add_res, 0.10) OVER (PARTITION BY horizon_band) AS add_q10,
    PERCENTILE_CONT(add_res, 0.50) OVER (PARTITION BY horizon_band) AS add_q50,
    PERCENTILE_CONT(add_res, 0.90) OVER (PARTITION BY horizon_band) AS add_q90,
    PERCENTILE_CONT(std_res, 0.10) OVER (PARTITION BY horizon_band) AS std_q10,
    PERCENTILE_CONT(std_res, 0.50) OVER (PARTITION BY horizon_band) AS std_q50,
    PERCENTILE_CONT(std_res, 0.90) OVER (PARTITION BY horizon_band) AS std_q90,
    PERCENTILE_CONT(rel_res, 0.10) OVER (PARTITION BY horizon_band) AS rel_q10,
    PERCENTILE_CONT(rel_res, 0.50) OVER (PARTITION BY horizon_band) AS rel_q50,
    PERCENTILE_CONT(rel_res, 0.90) OVER (PARTITION BY horizon_band) AS rel_q90
  FROM inner_res
),
band_means AS (
  SELECT
    horizon_band,
    COUNT(*) AS inner_obs,
    AVG(std_res) AS std_mean,
    AVG(rel_res) AS rel_mean
  FROM inner_res
  GROUP BY horizon_band
)
SELECT
  q.horizon_band,
  m.inner_obs,
  q.add_q10, q.add_q50, q.add_q90,
  q.std_q10, q.std_q50, m.std_mean, q.std_q90,
  q.rel_q10, q.rel_q50, m.rel_mean, q.rel_q90
FROM band_quantiles q
JOIN band_means m USING (horizon_band)
ORDER BY CASE q.horizon_band WHEN '1-3' THEN 1 WHEN '4-7' THEN 2 ELSE 3 END
"""
client.query(cal_q_sql).result()

cal_f3_sql = f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated` AS
SELECT
  o.series_id,
  o.date,
  o.horizon_step,
  CASE
    WHEN o.horizon_step BETWEEN 1 AND 3 THEN '1-3'
    WHEN o.horizon_step BETWEEN 4 AND 7 THEN '4-7'
    ELSE '8-14'
  END AS horizon_band,
  o.y_true,
  o.y_hat,
  o.standard_error,
  o.y_lo AS native_lo,
  o.y_hi AS native_hi,
  o.y_hat + q.add_q10 AS add_lo,
  o.y_hat + q.add_q90 AS add_hi,
  o.y_hat + q.std_q10 * o.standard_error AS se_lo,
  o.y_hat + q.std_q90 * o.standard_error AS se_hi,
  o.y_hat * (1.0 + q.rel_q10) AS rel_lo,
  o.y_hat * (1.0 + q.rel_q90) AS rel_hi,
  o.y_hat * (1.0 + q.rel_q50) AS y_hat_median_shifted,
  o.y_hat * (1.0 + q.rel_mean) AS y_hat_mean_shifted
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}oof` o
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}cal_quantiles` q
  ON q.horizon_band = CASE
    WHEN o.horizon_step BETWEEN 1 AND 3 THEN '1-3'
    WHEN o.horizon_step BETWEEN 4 AND 7 THEN '4-7'
    ELSE '8-14'
  END
WHERE o.model_name = 'ARIMA_PLUS_XREG'
  AND o.fold_id = 3
"""
client.query(cal_f3_sql).result()

cal_quantiles_df = client.query(f"""
SELECT
  horizon_band,
  inner_obs,
  ROUND(std_q10, 3) AS se_z10,
  ROUND(std_q50, 3) AS se_z50,
  ROUND(std_q90, 3) AS se_z90,
  ROUND(100.0 * rel_q10, 2) AS rel_q10_pct,
  ROUND(100.0 * rel_q50, 2) AS rel_q50_pct,
  ROUND(100.0 * rel_mean, 2) AS rel_mean_pct,
  ROUND(100.0 * rel_q90, 2) AS rel_q90_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}cal_quantiles`
ORDER BY CASE horizon_band WHEN '1-3' THEN 1 WHEN '4-7' THEN 2 ELSE 3 END
""").to_dataframe()

interval_eval_sql = f"""
WITH unpivoted AS (
  SELECT horizon_band, 'Native ML.FORECAST' AS method, y_true, native_lo AS lo, native_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT horizon_band, 'Raw Additive OOF' AS method, y_true, add_lo AS lo, add_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT horizon_band, 'SE-Normalized OOF' AS method, y_true, se_lo AS lo, se_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT horizon_band, 'Relative-Scale OOF' AS method, y_true, rel_lo AS lo, rel_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
)
SELECT
  method,
  COUNT(*) AS holdout_obs,
  ROUND(100.0 * AVG(IF(y_true BETWEEN lo AND hi, 1.0, 0.0)), 1) AS coverage_80_pct,
  ROUND(AVG(hi - lo), 2) AS mean_width,
  ROUND(AVG((hi - lo) + 10.0 * GREATEST(0.0, lo - y_true) + 10.0 * GREATEST(0.0, y_true - hi)), 2) AS winkler_80,
  ROUND(
    AVG(
      0.5 * (
        IF(y_true >= lo, 0.10 * (y_true - lo), 0.90 * (lo - y_true))
        + IF(y_true >= hi, 0.90 * (y_true - hi), 0.10 * (hi - y_true))
      )
    ),
    2
  ) AS pinball_10_90
FROM unpivoted
GROUP BY method
ORDER BY winkler_80 ASC
"""
interval_eval_df = client.query(interval_eval_sql).to_dataframe()

band_eval_df = client.query(f"""
WITH unpivoted AS (
  SELECT horizon_band, 'Native ML.FORECAST' AS method, y_true, native_lo AS lo, native_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT horizon_band, 'SE-Normalized OOF' AS method, y_true, se_lo AS lo, se_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT horizon_band, 'Relative-Scale OOF' AS method, y_true, rel_lo AS lo, rel_hi AS hi FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
)
SELECT
  horizon_band,
  method,
  ROUND(100.0 * AVG(IF(y_true BETWEEN lo AND hi, 1.0, 0.0)), 1) AS coverage_80_pct,
  ROUND(AVG(hi - lo), 2) AS mean_width,
  ROUND(AVG((hi - lo) + 10.0 * GREATEST(0.0, lo - y_true) + 10.0 * GREATEST(0.0, y_true - hi)), 2) AS winkler_80
FROM unpivoted
GROUP BY horizon_band, method
ORDER BY CASE horizon_band WHEN '1-3' THEN 1 WHEN '4-7' THEN 2 ELSE 3 END, method
""").to_dataframe()

shift_eval_df = client.query(f"""
WITH pts AS (
  SELECT 'Unshifted ML.FORECAST' AS point_variant, y_true, y_hat AS pred FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT 'Median-Shifted OOF (q50)' AS point_variant, y_true, y_hat_median_shifted AS pred FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
  UNION ALL
  SELECT 'Mean-Shifted OOF (mean)' AS point_variant, y_true, y_hat_mean_shifted AS pred FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}fold3_calibrated`
)
SELECT
  point_variant,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - pred)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(SQRT(AVG(POW(y_true - pred, 2))), 2) AS rmse,
  ROUND(100.0 * SAFE_DIVIDE(SUM(pred - y_true), SUM(ABS(y_true))), 2) AS bias_pct
FROM pts
GROUP BY point_variant
ORDER BY wape_pct ASC
""").to_dataframe()

print('Inner-fold (fold_id 0..2) empirical residual quantiles per horizon band:')
display(cal_quantiles_df)
print('\nUntouched holdout fold_id = 3 interval comparison (112 store-days):')
display(interval_eval_df)
print('\nHoldout fold_id = 3 point-forecast residual shift (median q50 vs mean):')
display(shift_eval_df)
```

```python
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14.6, 5.2), dpi=150)

bands = ['1-3', '4-7', '8-14', 'Overall']
methods = ['Native ML.FORECAST', 'SE-Normalized OOF', 'Relative-Scale OOF']
colors = {'Native ML.FORECAST': '#EA4335', 'SE-Normalized OOF': '#1A73E8', 'Relative-Scale OOF': '#34A853'}

overall_map = interval_eval_df.set_index('method').to_dict('index')
band_map = band_eval_df.set_index(['horizon_band', 'method']).to_dict('index')

x = np.arange(len(bands))
w = 0.27

# Panel A: Coverage by horizon band (labels placed cleanly inside top of bar to avoid 80% dashed line clash)
for idx, method in enumerate(methods):
    cov_vals = [
        overall_map[method]['coverage_80_pct'] if b == 'Overall' else band_map[(b, method)]['coverage_80_pct']
        for b in bands
    ]
    bars = ax1.bar(x + (idx - 1) * w, cov_vals, width=w * 0.92, color=colors[method], label=method)
    for bar, val in zip(bars, cov_vals):
        ax1.text(
            bar.get_x() + bar.get_width() / 2.0, val - 3.2, f'{val:.1f}%',
            ha='center', va='top', fontsize=7.8, fontweight='bold', color='white'
        )

ax1.axhline(80.0, color='#202124', linestyle='--', linewidth=1.5, label='80% Nominal Target')
ax1.set_title('A. Holdout Fold 3 — Empirical 80% Coverage by Horizon Band', fontweight='bold', pad=10)
ax1.set_xlabel('Forecast Horizon Band (days)')
ax1.set_ylabel('Empirical Coverage (%)')
ax1.set_xticks(x)
ax1.set_xticklabels(bands)
ax1.set_ylim(0, 100)
ax1.legend(loc='upper left', ncol=2, fontsize=8.1, frameon=True, framealpha=0.95)

# Panel B: Winkler score (top bold label) + Mean Width (crisp white label inside bar)
for idx, method in enumerate(methods):
    wink_vals = [
        overall_map[method]['winkler_80'] if b == 'Overall' else band_map[(b, method)]['winkler_80']
        for b in bands
    ]
    width_vals = [
        overall_map[method]['mean_width'] if b == 'Overall' else band_map[(b, method)]['mean_width']
        for b in bands
    ]
    bars = ax2.bar(x + (idx - 1) * w, wink_vals, width=w * 0.92, color=colors[method], label=method)
    for bar, wv, mv in zip(bars, wink_vals, width_vals):
        cx = bar.get_x() + bar.get_width() / 2.0
        ax2.text(
            cx, wv + 7.5, f'{wv:.0f}',
            ha='center', va='bottom', fontsize=8.3, fontweight='bold', color='#202124'
        )
        ax2.text(
            cx, wv * 0.50, f'w={mv:.0f}',
            ha='center', va='center', fontsize=7.6, fontweight='bold', color='white'
        )

ax2.set_title('B. Holdout Fold 3 — Winkler Score (Top) & Mean Width (Inside Bar)', fontweight='bold', pad=10)
ax2.set_xlabel('Forecast Horizon Band (days)')
ax2.set_ylabel('Winkler Interval Score (alpha = 0.20, lower is better)')
ax2.set_xticks(x)
ax2.set_xticklabels(bands)
ax2.set_ylim(0, max(band_eval_df['winkler_80'].max(), interval_eval_df['winkler_80'].max()) * 1.24)
ax2.legend(loc='upper right', fontsize=8.2, frameon=True, framealpha=0.95)

plt.tight_layout(w_pad=2.5)
plt.show()
```

**Step 5 takeaway:** On untouched holdout `fold_id = 3` (`112` store-days), the empirical quantile comparison proves two essential multi-scale calibration lessons:
- **Naive raw-unit additive quantiles fail on multi-scale panels:** Pooling unscaled `y_true - y_hat` residuals across stores spanning `98` to `1,333` daily units worsens the Winkler score from `344.56` (`Native ML.FORECAST`) to `397.73` (`+15.4%` worse) and raises average pinball loss from `17.23` to `19.89`.
- **Scale-aware OOF quantiles sharply improve both coverage and interval scoring:** Replacing `ML.FORECAST`'s symmetric `+/- 1.2823` multiplier with inner-fold `SE-Normalized OOF` quantiles (`se_z10` from `-1.464` to `-0.948`; `se_z90` from `+2.173` to `+3.420`) raises holdout `80%` coverage from `63.4%` to **`70.5%`** while cutting Winkler score by **`14.2%`** (`344.56` to **`295.77`**) and average pinball loss from `17.23` to **`14.79`**. `Relative-Scale OOF` pushes coverage even closer to nominal at **`74.1%`** with nearly identical Winkler (`296.95`) and pinball (`14.85`) scores.
- **Median vs. mean point shift:** Because 4-fold bias (`-3.64%`, driven by steeper inner-fold under-forecasting across folds `0–2`) is steeper than holdout fold-3 bias (`-1.86%`), `Median-Shifted OOF (q50)` trims `RMSE` slightly (`97.28` to `96.42`) while holding `WAPE` nearly flat (`8.57%` vs. `8.64%`), whereas `Mean-Shifted OOF (mean)` overshoots (`+2.44%` bias, `8.95%` `WAPE`) — confirming why median shifts are safer than mean shifts when guarding `WAPE`.

---
## Step 6 — Separate `100%`-history production model and beyond-data 14-day forecast

Backtest folds certify accuracy and calibrate intervals, but they must never be deployed directly because every fold drops the newest weeks of actuals. Now we execute the final production pass:

1. Fit `workflow_abt_final_model` (`ARIMA_PLUS_XREG`, `holiday_region = 'US'`, `horizon = 14`) on **`100%` of historical observations (`2025-01-01` through `2026-02-24`, all `3,360` rows)**.
2. Generate the deterministic future covariate calendar (`2026-02-25` through `2026-03-10`) carrying planned `promo_flag` and `is_weekend` values.
3. Run `ML.FORECAST` and join the inner-fold `SE-Normalized OOF` multipliers (`workflow_abt_cal_quantiles`) inline to emit production-ready `80%` prediction bounds alongside native bounds.

Unlike `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`), which calls zero-training `AI.FORECAST` at scoring time with no stored model object, `workflow_abt_final_model` persists inside `bq_ml` so downstream SQL pipelines can call `ML.FORECAST`, `ML.EXPLAIN_FORECAST`, and `ML.ARIMA_COEFFICIENTS` reproducibly without retraining until the next scheduled refresh.

```python
t_final = time.time()
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}final_model`
OPTIONS(
  model_type = 'ARIMA_PLUS_XREG',
  time_series_timestamp_col = 'date',
  time_series_data_col = 'daily_units',
  time_series_id_col = 'series_id',
  holiday_region = 'US',
  horizon = {HORIZON}
) AS
SELECT series_id, date, daily_units, promo_flag, is_weekend
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}panel`
""", job_config=NO_CACHE).result()
final_train_s = time.time() - t_final

# Deterministic future known covariates for 2026-02-25 .. 2026-03-10
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}future_features` AS
WITH stores AS (
  SELECT * FROM UNNEST([
    STRUCT('store_01' AS series_id, 0 AS phase_offset),
    STRUCT('store_02', 3),
    STRUCT('store_03', 6),
    STRUCT('store_04', 9),
    STRUCT('store_05', 12),
    STRUCT('store_06', 15),
    STRUCT('store_07', 18),
    STRUCT('store_08', 21)
  ])
),
future_dates AS (
  SELECT
    date,
    DATE_DIFF(date, DATE('2025-01-01'), DAY) AS day_idx,
    EXTRACT(DAYOFWEEK FROM date) AS dow
  FROM UNNEST(GENERATE_DATE_ARRAY(DATE('2026-02-25'), DATE('2026-03-10'))) AS date
)
SELECT
  s.series_id,
  f.date,
  IF(MOD(f.day_idx + s.phase_offset, 21) IN (0, 1, 2), 1.0, 0.0) AS promo_flag,
  IF(f.dow IN (1, 7), 1.0, 0.0) AS is_weekend
FROM stores s
CROSS JOIN future_dates f
ORDER BY s.series_id, f.date
""").result()

client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}prod_forecast` AS
WITH fc AS (
  SELECT
    series_id,
    DATE(forecast_timestamp) AS date,
    DATE_DIFF(DATE(forecast_timestamp), DATE('2026-02-25'), DAY) + 1 AS horizon_step,
    forecast_value AS y_hat,
    standard_error,
    prediction_interval_lower_bound AS native_lo,
    prediction_interval_upper_bound AS native_hi
  FROM ML.FORECAST(
    MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}final_model`,
    STRUCT({HORIZON} AS horizon, 0.80 AS confidence_level),
    (
      SELECT series_id, date, promo_flag, is_weekend
      FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}future_features`
    )
  )
)
SELECT
  fc.series_id,
  fc.date,
  fc.horizon_step,
  ff.promo_flag,
  ff.is_weekend,
  ROUND(fc.y_hat, 1) AS forecast_units,
  ROUND(fc.native_lo, 1) AS native_lo_80,
  ROUND(fc.native_hi, 1) AS native_hi_80,
  ROUND(GREATEST(0.0, fc.y_hat + q.std_q10 * fc.standard_error), 1) AS cal_lo_80,
  ROUND(fc.y_hat + q.std_q90 * fc.standard_error, 1) AS cal_hi_80
FROM fc
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}future_features` ff
  USING (series_id, date)
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}cal_quantiles` q
  ON q.horizon_band = CASE
    WHEN fc.horizon_step BETWEEN 1 AND 3 THEN '1-3'
    WHEN fc.horizon_step BETWEEN 4 AND 7 THEN '4-7'
    ELSE '8-14'
  END
ORDER BY fc.series_id, fc.date
""").result()

prod_summary = client.query(f"""
SELECT
  series_id,
  COUNT(*) AS forecast_days,
  CAST(SUM(promo_flag) AS INT64) AS planned_promo_days,
  ROUND(SUM(forecast_units), 1) AS total_14d_units,
  ROUND(AVG(native_hi_80 - native_lo_80), 1) AS avg_native_width,
  ROUND(AVG(cal_hi_80 - cal_lo_80), 1) AS avg_cal_width
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}prod_forecast`
GROUP BY series_id
ORDER BY series_id
""").to_dataframe()

prod_store5 = client.query(f"""
SELECT date, horizon_step, promo_flag, is_weekend, forecast_units, native_lo_80, native_hi_80, cal_lo_80, cal_hi_80
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}prod_forecast`
WHERE series_id = 'store_05'
ORDER BY date
""").to_dataframe()

print(f'Persisted 100%-history production model trained in {final_train_s:.2f}s (2026-02-25 to 2026-03-10):')
display(prod_summary)
print('\nDaily production forecast with native vs OOF-calibrated 80% bounds (store_05):')
display(prod_store5)
```

**Step 6 takeaway:** Training the separate `100%`-history `ARIMA_PLUS_XREG` artifact (`workflow_abt_final_model`) takes `12.74s` across all `3,360` rows and emits `14`-day beyond-data store totals from `1,653.2` units (`store_01`) up to `22,396.6` units (`store_08`). Joining the inner-fold `SE-Normalized OOF` multipliers widens average `80%` production intervals proportionally across store scales — from `16.7` to `22.8` units on `store_01`, `110.6` to `152.1` units on `store_05`, and `226.4` to `311.6` units on `store_08` — reflecting asymmetric promotional risk.

### Decision table across rolling-origin forecasting options

All metrics below come directly from this notebook's live BigQuery execution across the **`448`-row 4-fold backtest** (`8` stores × `4` folds × `14` days) and the **`112`-row untouched holdout `fold_id = 3`** interval calibration check.

| Dimension | `Seasonal Naive` | `ARIMA_PLUS` | `ARIMA_PLUS (US Holidays)` | `ARIMA_PLUS_XREG` | `ARIMA_PLUS_XREG (Gap=3)` | `ARIMA_PLUS_XREG (OOF-Calibrated)` |
|---|---|---|---|---|---|---|
| **Training required** | None (pure SQL) | `CREATE MODEL` (`horizon = 14`) | `CREATE MODEL` (`holiday_region = 'US'`) | `CREATE MODEL` + future covariates | `CREATE MODEL` (`horizon = 17`) | `CREATE MODEL` + inner-fold SQL quantiles |
| **4-fold `WAPE` / `FVA`** | `12.17%` / `0.00` pts | `8.52%` / `+3.65` pts | `9.24%` / `+2.93` pts | **`7.48%`** / **`+4.69` pts** | `7.53%` / `+4.64` pts | `7.48%` base (`8.57%` on fold 3) |
| **4-fold `MASE` / Bias** | `1.233` / `-1.40%` | `0.921` / `-4.44%` | `0.974` / `-4.08%` | **`0.768`** / `-3.64%` | `0.784` / `-3.74%` | `0.768` base (`-1.86%` fold 3; `+1.15%` with `q50`) |
| **80% Coverage & Winkler** | None | `74.3%` / `299.54` (4-fold) | `69.4%` / `348.46` (4-fold) | `65.4%` / `289.13` (`63.4%` / `344.56` on fold 3) | `62.9%` / `288.19` (4-fold) | **`70.5%`** / **`295.77`** (`SE-Normalized`) or **`74.1%`** / `296.95` (`Relative`) on fold 3 |
| **Pinball Loss (`10th`/`90th`)** | None | `14.98` (4-fold) | `17.42` (4-fold) | `14.46` (`17.23` on fold 3) | `14.41` (4-fold) | **`14.79`** (`SE-Normalized`) / `14.85` (`Relative`) on fold 3 (`-14.2%` vs. native) |
| **Interpretability** | Simple 7-day lag | Trend + weekly seasonality | Trend + weekly + US holidays | Per-regressor weights + `ML.EXPLAIN_FORECAST` | Same attribution under 3-day reporting lag | Same attribution + honest calibrated safety-stock bounds |
| **Best for** | Mandatory zero-effort `FVA` benchmark on every forecasting project | Fast univariate multi-series baselines on short (`< 2`-year) daily histories | Multi-year univariate series with strong regional public-holiday spikes | Operational demand planning with known-future promos and stakeholder attribution | Teams whose actuals arrive with a multi-day reporting lag needing honest embargoed backtests | Production inventory and safety-stock planning needing honest `80%` prediction intervals under promotional volatility |

---
## Related content

- `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting (BigQuery AI)`) — evaluates zero-training `TimesFM 2.5` and covariate-aware `TimesFM 3.0` (`past_covariate_cols` + `future_covariate_cols`) on the exact same 8-store × 420-day panel and `S&OP` SQL views.
- `models/arima_plus` (`models/arima_plus/`) and `models/arima_plus_xreg` (`models/arima_plus_xreg/`) — full option references, custom holiday syntax, `ML.ARIMA_EVALUATE`, `ML.ARIMA_COEFFICIENTS`, and the verified `forecast_limit_lower_bound` limitations.
- `functions/evaluation` (`functions/evaluation/`) — model-free `ML.METRICS` contract and the `TABLE` vs. inline-subquery `80038528` gotcha.
- `workflows/causal_effect` (`workflows/causal_effect/`) — verified analysis of `ML.FORECAST`'s Abramowitz and Stegun 26.2.18 Gaussian prediction-interval multiplier.
- `workflows/cross_validation` (`workflows/cross_validation/`) and `workflows/hierarchical_forecasting` (`workflows/hierarchical_forecasting/`) — tabular K-fold cross-validation and top-down spatial forecast reconciliation in BigQuery ML.
