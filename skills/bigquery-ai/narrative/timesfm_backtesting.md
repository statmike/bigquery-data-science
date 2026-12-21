> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/workflows/timesfm_backtesting/timesfm_backtesting.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/timesfm_backtesting/timesfm_backtesting.ipynb)

# Rolling-Origin Backtesting with TimesFM — BigQuery AI Functions

A single 14-day holdout cannot certify a forecasting foundation model for production. One quiet fortnight hides promotional volatility, reporting lags, lookahead covariate leakage, and prediction-interval miscalibration across horizons. Worse, evaluating only against raw point accuracy tells Sales and Operations Planning (S&OP) teams nothing about whether a foundation model actually beats a zero-cost seasonal benchmark.

This workflow builds a complete, pure-SQL **multi-fold rolling-origin backtesting** and **out-of-fold (OOF) interval calibration** pipeline inside BigQuery using **TimesFM 2.5** and **TimesFM 3.0** (`AI.FORECAST`, `AI.EVALUATE`, and `AI.AGG`). Using a single composite-ID query (`id_cols => ['series_id', 'fold_id']`), BigQuery scores all `8` retail stores across `4` rolling origins (`32` series-fold forecasts) in one SQL statement without any training loop or external compute.

> **Golden production invariant:** Every backtest fold ends at a historical cutoff date (`cutoff_date`) solely to measure honest out-of-sample error and calibrate residuals. The forecast shipped to production is always a **separate `100%`-history pass** forecasting true beyond-data dates, never a backtest fold.

### Compared methods and variants

All methods below are introduced once here and referenced by their short names throughout the notebook:

| Short name | Engine & setup | Covariates & window | Role in this workflow |
| :--- | :--- | :--- | :--- |
| **Seasonal Naive** | Pure SQL `LAG(daily_units, 7)` (causal multi-week lag) | None (expanding history up to `cutoff_date`) | Zero-cost benchmark for Forecast Value Added (FVA) |
| **TimesFM 2.5 (expanding)** | `AI.FORECAST(..., model => 'TimesFM 2.5')` | Univariate; all history `<= cutoff_date` | Default zero-training foundation baseline |
| **TimesFM 2.5 (sliding 180d)** | `AI.FORECAST(..., model => 'TimesFM 2.5')` | Univariate; trailing `180` days `<= cutoff_date` | Tests whether discarding older history hurts annual seasonality |
| **TimesFM 3.0 (honest)** | `AI.FORECAST(..., model => 'TimesFM 3.0')` | Past-only `store_foot_traffic` (masked after cutoff) + known-future `promo_flag`, `is_weekend` | Primary covariate-aware candidate |
| **TimesFM 3.0 (cw=192)** | `AI.FORECAST(..., model => 'TimesFM 3.0', context_window => 192)` | Same honest covariates; context capped at `192` days | Measures live token reduction vs. accuracy trade-off |
| **TimesFM 3.0 (gap=3 embargo)** | `AI.FORECAST(..., model => 'TimesFM 3.0', horizon => 17)` | Same honest covariates; `3`-day reporting lag before validation | Measures real degradation from delayed actuals on identical test dates |
| **TimesFM 3.0 (leaked traffic)** | `AI.FORECAST(..., model => 'TimesFM 3.0')` | Deliberate leakage audit: `store_foot_traffic` mistakenly placed in `future_covariate_cols` | Demonstrates how lookahead leakage fakes accuracy in backtests |
| **TimesFM 3.0 (OOF calibrated)** | SQL empirical residual quantiles fit on inner folds `0–2` | Applied strictly to untouched holdout `fold_id = 3` and production | Corrects signed bias and recalibrates `80%` prediction intervals |

### Walkthrough stages

1. **Generate the 8-series demand panel and fold calendar** — create a deterministic `8`-store by `420`-day retail panel (`3,360` rows) spanning `80` to `1,150` base units per day, and anchor `4` rolling `14`-day folds (`gap = 0` and `gap = 3`) from the end of history while holding `fold_id = 3` strictly untouched for calibration testing.
2. **Contrast single-origin `AI.EVALUATE` against single-query multi-fold `AI.FORECAST`** — confirm `AI.EVALUATE`'s univariate, single-cutoff, and status-column limits (`WHERE ai_evaluate_status IS NULL`), then score all `32` rolling forecasts in one SQL query via `id_cols => ['series_id', 'fold_id']`.
3. **Run leakage, embargo, and `context_window` token audits** — quantify past-covariate leakage, `3`-day reporting-lag cost (`horizon => 17`), and real billed token savings (`context_window => 192`) in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.
4. **Build the Seasonal Naive baseline and S&OP diagnostic views** — materialize unified out-of-fold predictions (`workflow_tfbt_oof`) and three reusable SQL views (`workflow_tfbt_v_fva_waterfall`, `workflow_tfbt_v_horizon_decay`, `workflow_tfbt_v_bias_exceptions`) computing pooled Weighted Absolute Percentage Error (WAPE), Mean Absolute Scaled Error (MASE), signed Bias, Brown's Tracking Signal, `80%` empirical coverage, interval width, Winkler score, and pinball loss.
5. **Calibrate residuals and `80%` intervals strictly out-of-fold in SQL** — fit per-horizon-band (`h1-3`, `h4-7`, `h8-14`) empirical residual quantiles (`PERCENTILE_CONT`) on inner folds `0–2`, evaluate on untouched holdout `fold_id = 3`, and inspect the impact of unmodeled holiday outliers plus median vs. mean residual shifts.
6. **Issue the `100%`-history production forecast and typed `AI.AGG` brief** — forecast true future dates (`2026-02-25` through `2026-03-10`) with calibrated bounds, synthesize S&OP readiness via typed `AI.AGG` on `gemini-3.8-flash`, and compare all approaches in a closing decision table.
7. **Clean up workflow resources** — drop all `workflow_tfbt_*` tables and views and verify zero leftover artifacts.

**Functions used:** `functions/ai_forecast` (`AI.FORECAST`) | `functions/ai_evaluate` (`AI.EVALUATE`) | `functions/ai_agg` (`AI.AGG`)

**Compare with BigQuery ML:** `bigquery-ml/workflows/arima_backtesting` (`ARIMA Backtesting`) | `bigquery-ml/functions/evaluation` (`ML.METRICS`)

**Related workflows:** `workflows/cold_start_forecasting` (`Cold-Start & Demand-Regime Forecasting`) (Syntetos-Boylan Classification pre-flight routing and semantic donor warm-start for `< 14`-day launches) | `bigquery-ml/workflows/temporal_and_share_forecasting` (`Temporal Reconciliation, Weather Regressors & Market-Share Forecasting`) (deterministic weather/holiday regressors, pure-SQL temporal reconciliation, and simplex-closed market shares)

**Launch stage:** Univariate `AI.FORECAST` (`TimesFM 2.5`), the TimesFM branch of `AI.EVALUATE`, and `AI.AGG` are GA; multivariate `AI.FORECAST` (`TimesFM 3.0`, `target_cols`, covariates) and `ML.METRICS` are Preview.

**Prerequisites:** `setup` (Setup guide) | `RESOURCES.md` (Function reference)

---
## Setup

Set your project and location, authenticate with Application Default Credentials (ADC), and ensure the shared `bq_ai_functions` dataset exists.

> `AI.FORECAST`, `AI.EVALUATE`, `AI.AGG`, and `ML.METRICS` all run on End-User Credentials (EUC) directly inside BigQuery — no Cloud resource connection, `CREATE MODEL`, or Vertex AI endpoint is required.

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
DATASET_ID = 'bq_ai_functions'  # Shared dataset across all notebooks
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

# Published reference token pricing (USD per 1M tokens)
TIMESFM3_INPUT_USD_PER_1M = 0.05
TIMESFM3_OUTPUT_USD_PER_1M = 0.20
GEMINI_FLASH_INPUT_USD_PER_1M = 0.75
GEMINI_FLASH_OUTPUT_USD_PER_1M = 3.75

# Track uncached BigQuery job IDs and wall-clock latency for gen_ai_stats auditing
job_ledger: dict[str, dict[str, object]] = {}
```

---
## Step 1 — Generate the 8-series retail demand panel and anchored-from-end fold calendar

Before running any model, we construct a deterministic synthetic panel (`workflow_tfbt_panel`) covering `8` retail stores across `420` consecutive daily observations (`2025-01-01` through `2026-02-24`, `3,360` total rows). Using synthetic SQL data with `FARM_FINGERPRINT` makes every experiment 100% reproducible across projects while encoding three real-world forecasting challenges:

- **Wide cross-store volume scales (`80` to `1,150` base units/day):** Store `store_08` sells roughly `14x` more daily units than `store_01`. This scale spread immediately exposes why volume-weighted **Weighted Absolute Percentage Error (WAPE)** differs from unweighted **Mean Absolute Percentage Error (MAPE)** when planning aggregate inventory.
- **Two known-future covariates and one past-only signal:** `promo_flag` (a recurring 3-day promotion every 21 days, staggered per store) and `is_weekend` are scheduled in advance and known for future dates. By contrast, `store_foot_traffic` is observed historically up to `cutoff_date` and shares the same daily demand shock (`z_shock`), so it is never known for future dates in production.
- **Seasonality, holidays, and promotional heteroscedasticity:** Each store combines a linear trend, day-of-week seasonality, a 365.25-day yearly sine wave, major calendar holiday spikes (`+28%`), and wider random variance on promotional (`+7.5%` shock scale) and holiday (`+6.0%` shock scale) days.

### Anchored-from-end rolling-origin calendar (`workflow_tfbt_folds`)

We define `4` contiguous `14`-day validation windows (`horizon = 14`, `step = 14`, `fold_id` `0` through `3`) anchored backward from the end of history (`2026-02-24`):

- **Expanding vs. sliding window (`gap = 0`):** An expanding window feeds every day `<= cutoff_date` (`364` to `406` days), while a sliding window keeps only the trailing `180` days before `cutoff_date`.
- **Reporting-lag embargo (`gap = 3`):** In retail supply chains, store point-of-sale actuals often take `3` days to close and reconcile. Setting `cutoff_date = DATE_SUB(val_start, INTERVAL 1 + gap DAY)` shifts the last observed training day back by `3` days (`train_end + gap == val_start`, where `train_end = cutoff_date + 1`) while holding the `14` validation dates (`val_start..val_end`) identical. The model must then forecast `horizon = 14 + 3 = 17` steps ahead and discard the `3` embargo days before scoring.
- **Untouched calibration holdout (`fold_id = 3`):** Inner folds `0, 1, 2` fit out-of-fold residual calibration quantiles in Step 5; `fold_id = 3` (`2026-02-11` through `2026-02-24`) stays strictly untouched to verify calibration honestly.

| Fold | Role | Cutoff (`gap=0` / `gap=3`) | History (`gap=0` / `gap=3`) | Validation or Forecast Window |
| --- | --- | --- | --- | --- |
| `fold_id = 0` | Inner (FVA + OOF fit) | `2025-12-30` / `2025-12-27` | `364d` / `361d` | `2025-12-31` to `2026-01-13` (`14d`) |
| `fold_id = 1` | Inner (FVA + OOF fit) | `2026-01-13` / `2026-01-10` | `378d` / `375d` | `2026-01-14` to `2026-01-27` (`14d`) |
| `fold_id = 2` | Inner (FVA + OOF fit) | `2026-01-27` / `2026-01-24` | `392d` / `389d` | `2026-01-28` to `2026-02-10` (`14d`) |
| `fold_id = 3` | Untouched calibration holdout | `2026-02-10` / `2026-02-07` | `406d` / `403d` | `2026-02-11` to `2026-02-24` (`14d`) |
| **Production** | Separate `100%`-history pass | `2026-02-24` (full history) | `420d` | `2026-02-25` to `2026-03-10` (`14d` future) |

```python
panel_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS
WITH stores AS (
  SELECT * FROM UNNEST([
    STRUCT('store_01' AS series_id,   80.0 AS base_level, 0.06 AS trend_per_day,  0 AS phase_offset),
    STRUCT('store_02',               140.0,               0.10,                   3),
    STRUCT('store_03',               220.0,               0.14,                   6),
    STRUCT('store_04',               350.0,               0.20,                   9),
    STRUCT('store_05',               500.0,               0.26,                  12),
    STRUCT('store_06',               680.0,               0.32,                  15),
    STRUCT('store_07',               900.0,               0.38,                  18),
    STRUCT('store_08',              1150.0,               0.45,                  21)
  ])
),
calendar AS (
  SELECT
    d AS date,
    DATE_DIFF(d, DATE('2025-01-01'), DAY) AS day_idx,
    EXTRACT(DAYOFWEEK FROM d) AS dow
  FROM UNNEST(GENERATE_DATE_ARRAY(DATE('2025-01-01'), DATE('2026-02-24'))) AS d
),
base AS (
  SELECT
    s.series_id,
    c.date,
    c.day_idx,
    c.dow,
    s.base_level,
    s.trend_per_day,
    IF(c.dow IN (1, 7), 1.0, 0.0) AS is_weekend,
    IF(MOD(c.day_idx + s.phase_offset, 21) IN (0, 1, 2), 1.0, 0.0) AS promo_flag,
    IF(FORMAT_DATE('%m-%d', c.date) IN ('01-01', '07-04', '11-27', '11-28', '12-24', '12-25'), 1.0, 0.0) AS is_major_holiday,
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
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|u1|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
      + (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|u2|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
      + (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|u3|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
    ) AS z_shock,
    2.0 * (
      (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|f1|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
      + (MOD(ABS(FARM_FINGERPRINT(CONCAT(s.series_id, '|f2|', CAST(c.date AS STRING)))), 1000000) / 1000000.0 - 0.5)
    ) AS z_traffic
  FROM stores AS s
  CROSS JOIN calendar AS c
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
      (base_level + trend_per_day * day_idx)
      * 1.4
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
FROM base
'''
client.query(panel_sql, job_config=NO_CACHE).result()

folds_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS
WITH fold_grid AS (
  SELECT
    fold_id,
    gap,
    DATE_SUB(DATE('2026-02-24'), INTERVAL (3 - fold_id) * 14 DAY) AS val_end
  FROM UNNEST([0, 1, 2, 3]) AS fold_id
  CROSS JOIN UNNEST([0, 3]) AS gap
)
SELECT
  fold_id,
  gap,
  DATE_SUB(DATE_SUB(val_end, INTERVAL 13 DAY), INTERVAL 1 + gap DAY) AS cutoff_date,
  DATE_SUB(val_end, INTERVAL 13 DAY) AS val_start,
  val_end,
  DATE_DIFF(DATE_SUB(DATE_SUB(val_end, INTERVAL 13 DAY), INTERVAL 1 + gap DAY), DATE('2025-01-01'), DAY) + 1 AS expanding_days,
  14 AS horizon,
  14 + gap AS effective_horizon,
  IF(fold_id = 3, 'holdout', 'inner') AS fold_role
FROM fold_grid
ORDER BY gap, fold_id
'''
client.query(folds_sql, job_config=NO_CACHE).result()

store_profile_df = client.query(f'''
SELECT
  series_id,
  COUNT(*) AS days,
  ROUND(MIN(daily_units), 1) AS min_units,
  ROUND(AVG(daily_units), 1) AS mean_units,
  ROUND(MAX(daily_units), 1) AS max_units,
  CAST(SUM(promo_flag) AS INT64) AS promo_days,
  ROUND(CORR(daily_units, store_foot_traffic), 4) AS corr_traffic
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel`
GROUP BY series_id
ORDER BY series_id
''').to_dataframe()

folds_df = client.query(f'''
SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds`
ORDER BY gap, fold_id
''').to_dataframe()

print('=== 8-Store Synthetic Retail Panel Profile (3,360 total rows) ===')
display(store_profile_df)
print('=== 4-Fold Anchored-from-End Calendar (gap = 0 and gap = 3) ===')
display(folds_df)
```

The panel spans a `13.5x` average volume spread across stores — from `store_01` averaging `98.4` daily units (`61.9` to `177.9`) up to `store_08` averaging `1,333.3` daily units (`877.4` to `2,399.2`) — with `60` scheduled promotional days per store and tight contemporaneous correlation between `daily_units` and `store_foot_traffic` (`0.9486` to `0.9696`). Every `gap = 3` fold shares the exact same `val_start` and `val_end` dates as its `gap = 0` counterpart while ending training `3` days earlier (`361` to `403` days vs. `364` to `406`), isolating the pure accuracy cost of a `3`-day reporting lag.

---
## Step 2 — Single-origin `AI.EVALUATE` limits vs. single-query multi-fold `AI.FORECAST`

BigQuery provides `AI.EVALUATE` as a quick single-split accuracy check for TimesFM. Before building a full backtest, it helps to verify its three production blind spots directly:

1. **Univariate only:** `AI.EVALUATE` accepts `data_col` and `timestamp_col`, not `target_cols`, `past_covariate_cols`, or `future_covariate_cols`. It cannot score covariate-aware `TimesFM 3.0` models.
2. **One origin and no interval metrics:** It evaluates a single history/actual split and returns only point metrics (`MAE`, `MSE`, `RMSE`, `MAPE`, `sMAPE`, `MASE`) — no `80%` prediction-interval coverage, width, Winkler score, or pinball loss.
3. **Status-column asymmetry (`IS NULL` vs. `= ''`) and run-to-run stability:** `ai_evaluate_status` returns **`NULL`** on success, whereas `ai_forecast_status` returns an empty string `''`. Filtering `WHERE ai_evaluate_status = ''` silently drops every successful row. Materializing `AI.FORECAST` predictions once and scoring them in SQL also gives deterministic, auditable evaluation metrics.

### The BigQuery-native multi-fold pattern (`id_cols => ['series_id', 'fold_id']`)

Instead of looping over folds in Python and launching `4` separate jobs per model, join `workflow_tfbt_panel` against `workflow_tfbt_folds` in a CTE and pass **`id_cols => ['series_id', 'fold_id']`** directly to `AI.FORECAST`. BigQuery treats every `(series_id, fold_id)` pair as an independent time series and executes all `8 stores x 4 folds = 32` rolling forecasts in **one single SQL query** — for both univariate `TimesFM 2.5` (expanding and `180`-day sliding windows) and covariate-aware `TimesFM 3.0` (`target_cols`, `past_covariate_cols`, and `future_covariate_cols` with `daily_units` and `store_foot_traffic` masked to `NULL` after `cutoff_date`).

```python
# 1. Single-origin AI.EVALUATE check on fold 3 (TimesFM 2.5) verifying NULL status behavior
eval_sql = f'''
WITH eval_raw AS (
  SELECT *
  FROM AI.EVALUATE(
    (SELECT series_id, date, daily_units
     FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel`
     WHERE date <= DATE('2026-02-10')),
    (SELECT series_id, date, daily_units
     FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel`
     WHERE date > DATE('2026-02-10')),
    data_col => 'daily_units',
    timestamp_col => 'date',
    id_cols => ['series_id'],
    model => 'TimesFM 2.5',
    horizon => 14
  )
)
SELECT
  COUNT(*) AS total_series,
  COUNTIF(ai_evaluate_status IS NULL) AS ok_using_is_null,
  COUNTIF(ai_evaluate_status = '') AS ok_using_empty_string,
  ROUND(AVG(mean_absolute_error), 2) AS avg_mae,
  ROUND(AVG(mean_absolute_percentage_error), 2) AS avg_mape_pct,
  ROUND(AVG(mean_absolute_scaled_error), 4) AS avg_mase
FROM eval_raw
'''
eval_df = client.query(eval_sql, job_config=NO_CACHE).to_dataframe()
print('=== Single-Origin AI.EVALUATE on Fold 3 (TimesFM 2.5) ===')
display(eval_df)


def run_forecast_table(run_key: str, table_name: str, sql: str) -> dict[str, object]:
    """Execute one uncached single-query multi-fold AI.FORECAST job and verify row/status counts."""
    t0 = time.time()
    job = client.query(sql, job_config=NO_CACHE)
    job.result()
    elapsed_s = round(time.time() - t0, 2)
    check_df = client.query(f'''
    SELECT
      COUNT(*) AS rows_scored,
      COUNT(DISTINCT series_id) AS n_series,
      COUNT(DISTINCT fold_id) AS n_folds,
      COUNTIF(ai_forecast_status = '') AS ok_empty_string,
      COUNTIF(ai_forecast_status IS NULL) AS ok_is_null
    FROM `{PROJECT_ID}.{DATASET_ID}.{table_name}`
    ''').to_dataframe()
    row = check_df.iloc[0].to_dict()
    job_ledger[run_key] = {'job_id': job.job_id, 'latency_s': elapsed_s}
    return {'run_key': run_key, 'latency_s': elapsed_s, **row}


# 2a. TimesFM 2.5 (expanding) — all 8 stores x 4 folds = 32 rolling forecasts in ONE query
tf25_exp_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf25_exp` AS
WITH fold_inputs AS (
  SELECT
    p.series_id,
    CAST(f.fold_id AS STRING) AS fold_id,
    p.date,
    p.daily_units
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 0 AND p.date <= f.cutoff_date
)
SELECT
  'TimesFM 2.5 (expanding)' AS model_name,
  series_id,
  CAST(fold_id AS INT64) AS fold_id,
  0 AS gap,
  DATE(forecast_timestamp) AS date,
  forecast_value AS y_hat,
  prediction_interval_lower_bound AS y_lo,
  prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM fold_inputs),
  data_col => 'daily_units',
  timestamp_col => 'date',
  id_cols => ['series_id', 'fold_id'],
  model => 'TimesFM 2.5',
  horizon => 14,
  confidence_level => 0.80
)
'''

# 2b. TimesFM 2.5 (sliding 180d) — trailing 180-day window per fold in ONE query
tf25_slide_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf25_slide` AS
WITH fold_inputs AS (
  SELECT
    p.series_id,
    CAST(f.fold_id AS STRING) AS fold_id,
    p.date,
    p.daily_units
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 0
   AND p.date > DATE_SUB(f.cutoff_date, INTERVAL 180 DAY)
   AND p.date <= f.cutoff_date
)
SELECT
  'TimesFM 2.5 (sliding 180d)' AS model_name,
  series_id,
  CAST(fold_id AS INT64) AS fold_id,
  0 AS gap,
  DATE(forecast_timestamp) AS date,
  forecast_value AS y_hat,
  prediction_interval_lower_bound AS y_lo,
  prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM fold_inputs),
  data_col => 'daily_units',
  timestamp_col => 'date',
  id_cols => ['series_id', 'fold_id'],
  model => 'TimesFM 2.5',
  horizon => 14,
  confidence_level => 0.80
)
'''

# 2c. TimesFM 3.0 (honest covariates) — target & past covariate masked to NULL after cutoff_date
tf30_honest_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_honest` AS
WITH fold_inputs AS (
  SELECT
    p.series_id,
    CAST(f.fold_id AS STRING) AS fold_id,
    p.date,
    IF(p.date > f.cutoff_date, NULL, p.daily_units) AS daily_units,
    IF(p.date > f.cutoff_date, NULL, p.store_foot_traffic) AS store_foot_traffic,
    p.promo_flag,
    p.is_weekend
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 0 AND p.date <= f.val_end
)
SELECT
  'TimesFM 3.0 (honest)' AS model_name,
  series_id,
  CAST(fold_id AS INT64) AS fold_id,
  0 AS gap,
  DATE(date) AS date,
  daily_units.value AS y_hat,
  daily_units.prediction_interval_lower_bound AS y_lo,
  daily_units.prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM fold_inputs),
  target_cols => ['daily_units'],
  timestamp_col => 'date',
  id_cols => ['series_id', 'fold_id'],
  model => 'TimesFM 3.0',
  horizon => 14,
  confidence_level => 0.80,
  past_covariate_cols => ['store_foot_traffic'],
  future_covariate_cols => ['promo_flag', 'is_weekend']
)
'''

step2_runs = [
    run_forecast_table('TimesFM 2.5 (expanding)', 'workflow_tfbt_pred_tf25_exp', tf25_exp_sql),
    run_forecast_table('TimesFM 2.5 (sliding 180d)', 'workflow_tfbt_pred_tf25_slide', tf25_slide_sql),
    run_forecast_table('TimesFM 3.0 (honest)', 'workflow_tfbt_pred_tf30_honest', tf30_honest_sql),
]
print('=== Single-Query Multi-Fold AI.FORECAST Execution Checks (32 series-folds each) ===')
display(pd.DataFrame(step2_runs))
```

The live status audit confirms the exact column asymmetry: `AI.EVALUATE` returned `8` of `8` series with `ai_evaluate_status IS NULL` and `0` rows matching `= ''` (reporting fold-3 averages of `39.32` MAE, `5.83%` MAPE, and `0.6162` MASE, with no prediction-interval scores). By contrast, every multi-fold `AI.FORECAST` job returned `448` of `448` rows (`8 stores x 4 folds x 14 days`) with `ai_forecast_status = ''` and `0` `NULL` rows, completing all `32` rolling forecasts in one SQL job (`4.33s` for `TimesFM 2.5 (expanding)`, `5.63s` for `TimesFM 2.5 (sliding 180d)`, and `15.27s` for multivariate `TimesFM 3.0 (honest)`).

---
## Step 3 — Past-covariate leakage audit, reporting-lag embargo (`gap = 3`), and `context_window` token sizing

Before scoring accuracy, we run three production-readiness experiments on the exact same `4` folds and `448` validation dates:

1. **Three-tier covariate leakage audit:** Covariates fall into three strict tiers — *known-future* (`promo_flag`, `is_weekend`), *past-only* (`store_foot_traffic`, observed historically and masked to `NULL` after `cutoff_date`), and *leaky future placement* (accidentally placing `store_foot_traffic` in `future_covariate_cols` without masking). Because historical tables contain realized foot traffic for past backtest dates, this is the single most common forecasting backtest bug. Masking `past_covariate_cols` to `NULL` on future rows is mandatory — leaving them non-null silently shifts the inferred forecast origin forward to the last non-null row (or errors with horizon `0` if every future row is populated, as verified in `functions/ai_forecast/ai_forecast.ipynb` (`ai_forecast.ipynb`)). For externally forecasted covariates such as weather placed in `future_covariate_cols`, backtest with historical as-of-origin forecast vintages rather than realized weather so error reflects real production accuracy.
2. **Reporting-lag embargo (`gap = 3`):** On `gap = 3` folds, `daily_units` and `store_foot_traffic` are masked after `cutoff_date` (`3` days earlier than `val_start`), `AI.FORECAST` predicts `horizon => 17`, and the first `3` embargo days are discarded so we score the exact same `448` validation dates.
3. **`context_window` sizing and live `gen_ai_stats` token billing:** `TimesFM 3.0` meters token usage (`$0.05` per `1M` input tokens and `$0.20` per `1M` output tokens; `1` data point equals `1` token, with `output = S * H * (N_target + N_past_cov)`). Comparing omitted `context_window` (auto-covering `364` to `406` historical days) against `context_window => 192` shows exact live token savings in `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (always filtering `WHERE statement_type != 'SCRIPT'` so parent script jobs never double-count child statements).

```python
# 3a. Deliberate past-covariate leakage audit (store_foot_traffic mistakenly placed in future_covariate_cols)
tf30_leaked_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_leaked` AS
WITH fold_inputs AS (
  SELECT
    p.series_id,
    CAST(f.fold_id AS STRING) AS fold_id,
    p.date,
    IF(p.date > f.cutoff_date, NULL, p.daily_units) AS daily_units,
    p.store_foot_traffic,  -- Deliberate leakage: unmasked realized traffic supplied on validation dates
    p.promo_flag,
    p.is_weekend
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 0 AND p.date <= f.val_end
)
SELECT
  'TimesFM 3.0 (leaked traffic)' AS model_name,
  series_id,
  CAST(fold_id AS INT64) AS fold_id,
  0 AS gap,
  DATE(date) AS date,
  daily_units.value AS y_hat,
  daily_units.prediction_interval_lower_bound AS y_lo,
  daily_units.prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM fold_inputs),
  target_cols => ['daily_units'],
  timestamp_col => 'date',
  id_cols => ['series_id', 'fold_id'],
  model => 'TimesFM 3.0',
  horizon => 14,
  confidence_level => 0.80,
  future_covariate_cols => ['promo_flag', 'is_weekend', 'store_foot_traffic']
)
'''

# 3b. Reporting-lag embargo (gap = 3): forecast horizon => 17, drop first 3 embargo steps
tf30_gap3_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_gap3` AS
WITH fold_inputs AS (
  SELECT
    p.series_id,
    CAST(f.fold_id AS STRING) AS fold_id,
    p.date,
    IF(p.date > f.cutoff_date, NULL, p.daily_units) AS daily_units,
    IF(p.date > f.cutoff_date, NULL, p.store_foot_traffic) AS store_foot_traffic,
    p.promo_flag,
    p.is_weekend
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 3 AND p.date <= f.val_end
),
raw_fc AS (
  SELECT
    series_id,
    CAST(fold_id AS INT64) AS fold_id,
    DATE(date) AS date,
    daily_units.value AS y_hat,
    daily_units.prediction_interval_lower_bound AS y_lo,
    daily_units.prediction_interval_upper_bound AS y_hi,
    ai_forecast_status
  FROM AI.FORECAST(
    (SELECT * FROM fold_inputs),
    target_cols => ['daily_units'],
    timestamp_col => 'date',
    id_cols => ['series_id', 'fold_id'],
    model => 'TimesFM 3.0',
    horizon => 17,
    confidence_level => 0.80,
    past_covariate_cols => ['store_foot_traffic'],
    future_covariate_cols => ['promo_flag', 'is_weekend']
  )
)
SELECT
  'TimesFM 3.0 (gap=3 embargo)' AS model_name,
  r.series_id,
  r.fold_id,
  3 AS gap,
  r.date,
  r.y_hat,
  r.y_lo,
  r.y_hi,
  r.ai_forecast_status
FROM raw_fc AS r
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
  ON f.gap = 3 AND f.fold_id = r.fold_id
WHERE r.date BETWEEN f.val_start AND f.val_end
'''

# 3c. Explicit context_window => 192 on honest TimesFM 3.0
tf30_cw192_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_cw192` AS
WITH fold_inputs AS (
  SELECT
    p.series_id,
    CAST(f.fold_id AS STRING) AS fold_id,
    p.date,
    IF(p.date > f.cutoff_date, NULL, p.daily_units) AS daily_units,
    IF(p.date > f.cutoff_date, NULL, p.store_foot_traffic) AS store_foot_traffic,
    p.promo_flag,
    p.is_weekend
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 0 AND p.date <= f.val_end
)
SELECT
  'TimesFM 3.0 (cw=192)' AS model_name,
  series_id,
  CAST(fold_id AS INT64) AS fold_id,
  0 AS gap,
  DATE(date) AS date,
  daily_units.value AS y_hat,
  daily_units.prediction_interval_lower_bound AS y_lo,
  daily_units.prediction_interval_upper_bound AS y_hi,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT * FROM fold_inputs),
  target_cols => ['daily_units'],
  timestamp_col => 'date',
  id_cols => ['series_id', 'fold_id'],
  model => 'TimesFM 3.0',
  horizon => 14,
  confidence_level => 0.80,
  context_window => 192,
  past_covariate_cols => ['store_foot_traffic'],
  future_covariate_cols => ['promo_flag', 'is_weekend']
)
'''

step3_runs = [
    run_forecast_table('TimesFM 3.0 (leaked traffic)', 'workflow_tfbt_pred_tf30_leaked', tf30_leaked_sql),
    run_forecast_table('TimesFM 3.0 (gap=3 embargo)', 'workflow_tfbt_pred_tf30_gap3', tf30_gap3_sql),
    run_forecast_table('TimesFM 3.0 (cw=192)', 'workflow_tfbt_pred_tf30_cw192', tf30_cw192_sql),
]
print('=== Step 3 Audit Execution Checks ===')
display(pd.DataFrame(step3_runs))

# Audit live billed tokens across all 6 multi-fold AI.FORECAST jobs via INFORMATION_SCHEMA.JOBS.gen_ai_stats
job_case = '\n'.join(
    f"    WHEN '{meta['job_id']}' THEN '{name}'" for name, meta in job_ledger.items()
)
job_in = ', '.join(f"'{meta['job_id']}'" for meta in job_ledger.values())

stats_sql = f'''
SELECT
  CASE job_id
{job_case}
  END AS backtest_run,
  STRING_AGG(DISTINCT REGEXP_EXTRACT(es.endpoint, r'[^/]+$'), ', ' ORDER BY REGEXP_EXTRACT(es.endpoint, r'[^/]+$')) AS endpoints_logged,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d)) AS prompt_tokens,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d)) AS candidates_tokens,
  ANY_VALUE(total_bytes_processed) AS bytes_processed,
  ANY_VALUE(total_slot_ms) AS slot_ms
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({job_in})
  AND statement_type != 'SCRIPT'
GROUP BY job_id
ORDER BY backtest_run
'''

telemetry_df = pd.DataFrame()
for _ in range(10):
    time.sleep(2)
    telemetry_df = client.query(stats_sql).to_dataframe()
    if len(telemetry_df) >= len(job_ledger):
        break

telemetry_df['est_token_usd'] = (
    telemetry_df['prompt_tokens'] / 1_000_000.0 * TIMESFM3_INPUT_USD_PER_1M
    + telemetry_df['candidates_tokens'] / 1_000_000.0 * TIMESFM3_OUTPUT_USD_PER_1M
).round(6)
telemetry_df['usd_per_10k_series'] = (telemetry_df['est_token_usd'] * (10_000 / 32.0)).round(2)

print('=== Live INFORMATION_SCHEMA.JOBS.gen_ai_stats Telemetry (32 Series-Folds per Job) ===')
display(telemetry_df)
```

The live `gen_ai_stats` audit surfaces three concrete billing mechanics:

- **Active `TimesFM 3.0` token metering (`TimesFM-3.0`):** `TimesFM 2.5` jobs log `0` billed tokens (`87,552` bytes processed, billed on BigQuery ML compute rates). Every `TimesFM 3.0` job logs active token counts under `TimesFM-3.0` alongside a zero-token `TimesFM 3.0` entry, so aggregating `SUM(token_count)` per `job_id` avoids duplicate zero rows.
- **Exact `context_window => 192` token savings:** Capping context from the full expanding history (`364` to `406` days) down to `192` days cuts prompt tokens by `49.2%` (`50,176` down to `25,472`), lowering estimated token spend from `$0.002688` to `$0.001453` per `32`-series-fold backtest (`$0.84` down to `$0.45` per `10,000` series). Both counts match `S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)` down to the single token.
- **Horizon and covariate signature in output tokens:** Extending `horizon` from `14` to `17` for `TimesFM 3.0 (gap=3 embargo)` increases candidate tokens from `896` to `1,088` (`32 * 17 * 2`, `$0.002717`), while moving `store_foot_traffic` out of `past_covariate_cols` in the leaked run drops candidate tokens to `448` (`32 * 14 * 1`, `$0.002621`).

---
## Step 4 — Pure-SQL Seasonal Naive baseline and S&OP diagnostic views

To compare every foundation model run on equal footing, we compute a leak-free **Seasonal Naive** baseline (`LAG(daily_units, 7)` applied causally by stepping back `7 * CEIL(h / 7)` days so `h = 1..7` reads one week prior and `h = 8..14` reads two weeks prior, always `<= cutoff_date`) and stack all `7` methods (`3,136` total out-of-fold rows) into one unified table, `workflow_tfbt_oof`.

From `workflow_tfbt_oof`, we publish three reusable **Sales and Operations Planning (S&OP)** SQL views:

1. **`workflow_tfbt_v_fva_waterfall`** — Ranks every model by volume-pooled **Weighted Absolute Percentage Error (WAPE)**, **Forecast Value Added (FVA)** (`Seasonal Naive WAPE - model WAPE` in percentage points), unweighted **Mean Absolute Percentage Error (MAPE)**, **Mean Absolute Scaled Error (MASE)** scaled by each store-fold's in-sample `7`-day seasonal naive Mean Absolute Error (MAE), signed **Bias** (`+` means over-forecasting), empirical **`80%` interval coverage**, **mean interval width**, **Winkler interval score** (`alpha = 0.20`, penalizing misses by `2 / alpha = 10x`), and average **`10th/90th` pinball loss**.
2. **`workflow_tfbt_v_horizon_decay`** — Tracks pooled WAPE, MASE, empirical `80%` coverage, and interval width across each individual forecast lead day (`h = 1..14`).
3. **`workflow_tfbt_v_bias_exceptions`** — Computes **Brown's Tracking Signal** (`SUM(y_hat - y_true) / MAD`, where MAD is Mean Absolute Deviation) per `(model_name, series_id)` and flags systematic one-sided drift whenever `|TS| > 4.0`.

We also cross-check deterministic regression error on `workflow_tfbt_oof` using model-free `bigquery-ml/functions/evaluation` (`ML.METRICS`) at zero extra AI token cost.

```python
# 1. Materialize unified Out-of-Fold (OOF) evaluation table combining Seasonal Naive + all 6 AI.FORECAST variants
oof_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof` AS
WITH seasonal_naive AS (
  SELECT
    'Seasonal Naive' AS model_name,
    p.series_id,
    f.fold_id,
    0 AS gap,
    p.date,
    src.daily_units AS y_hat,
    CAST(NULL AS FLOAT64) AS y_lo,
    CAST(NULL AS FLOAT64) AS y_hi
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON f.gap = 0 AND p.date BETWEEN f.val_start AND f.val_end
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS src
    ON src.series_id = p.series_id
   AND src.date = DATE_SUB(
         p.date,
         INTERVAL 7 * CAST(CEIL(DATE_DIFF(p.date, f.cutoff_date, DAY) / 7.0) AS INT64) DAY
       )
),
all_preds AS (
  SELECT * FROM seasonal_naive
  UNION ALL
  SELECT model_name, series_id, fold_id, gap, date, y_hat, y_lo, y_hi FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf25_exp`
  UNION ALL
  SELECT model_name, series_id, fold_id, gap, date, y_hat, y_lo, y_hi FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf25_slide`
  UNION ALL
  SELECT model_name, series_id, fold_id, gap, date, y_hat, y_lo, y_hi FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_honest`
  UNION ALL
  SELECT model_name, series_id, fold_id, gap, date, y_hat, y_lo, y_hi FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_cw192`
  UNION ALL
  SELECT model_name, series_id, fold_id, gap, date, y_hat, y_lo, y_hi FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_gap3`
  UNION ALL
  SELECT model_name, series_id, fold_id, gap, date, y_hat, y_lo, y_hi FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_pred_tf30_leaked`
),
in_sample_diffs AS (
  SELECT
    p.series_id,
    f.fold_id,
    f.gap,
    ABS(p.daily_units - LAG(p.daily_units, 7) OVER (PARTITION BY p.series_id, f.fold_id, f.gap ORDER BY p.date)) AS s7_abs_diff
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
    ON p.date <= f.cutoff_date
),
mase_scale AS (
  SELECT
    series_id,
    fold_id,
    gap,
    AVG(s7_abs_diff) AS in_sample_s7_mae
  FROM in_sample_diffs
  WHERE s7_abs_diff IS NOT NULL
  GROUP BY series_id, fold_id, gap
)
SELECT
  a.model_name,
  a.series_id,
  a.fold_id,
  a.gap,
  f.fold_role,
  a.date,
  DATE_DIFF(a.date, f.val_start, DAY) + 1 AS horizon_step,
  CASE
    WHEN DATE_DIFF(a.date, f.val_start, DAY) + 1 <= 3 THEN 'h1-3'
    WHEN DATE_DIFF(a.date, f.val_start, DAY) + 1 <= 7 THEN 'h4-7'
    ELSE 'h8-14'
  END AS horizon_band,
  p.daily_units AS y_true,
  p.promo_flag,
  p.is_weekend,
  p.is_major_holiday,
  a.y_hat,
  a.y_lo,
  a.y_hi,
  m.in_sample_s7_mae
FROM all_preds AS a
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_folds` AS f
  ON f.fold_id = a.fold_id AND f.gap = a.gap
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel` AS p
  ON p.series_id = a.series_id AND p.date = a.date
JOIN mase_scale AS m
  ON m.series_id = a.series_id AND m.fold_id = a.fold_id AND m.gap = a.gap
'''
client.query(oof_sql, job_config=NO_CACHE).result()

# 2. View 1: FVA waterfall across all 4 folds
client.query(f'''
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_fva_waterfall` AS
WITH agg AS (
  SELECT
    model_name,
    COUNT(*) AS n_rows,
    100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))) AS wape_pct,
    100.0 * AVG(SAFE_DIVIDE(ABS(y_true - y_hat), ABS(y_true))) AS unweighted_mape_pct,
    AVG(SAFE_DIVIDE(ABS(y_true - y_hat), in_sample_s7_mae)) AS mase,
    100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))) AS bias_pct,
    100.0 * AVG(IF(y_lo IS NOT NULL, IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0), NULL)) AS coverage_80_pct,
    AVG(IF(y_lo IS NOT NULL, y_hi - y_lo, NULL)) AS mean_width,
    AVG(IF(y_lo IS NOT NULL,
      (y_hi - y_lo) + 10.0 * GREATEST(0.0, y_lo - y_true) + 10.0 * GREATEST(0.0, y_true - y_hi),
      NULL)) AS winkler_80,
    AVG(IF(y_lo IS NOT NULL,
      0.5 * (
        IF(y_true >= y_lo, 0.10 * (y_true - y_lo), 0.90 * (y_lo - y_true))
        + IF(y_true >= y_hi, 0.90 * (y_true - y_hi), 0.10 * (y_hi - y_true))
      ),
      NULL)) AS pinball_10_90
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
  GROUP BY model_name
),
naive AS (
  SELECT wape_pct AS naive_wape_pct FROM agg WHERE model_name = 'Seasonal Naive'
)
SELECT
  a.model_name,
  a.n_rows,
  ROUND(a.wape_pct, 2) AS wape_pct,
  ROUND(n.naive_wape_pct - a.wape_pct, 2) AS fva_wape_pts,
  ROUND(a.unweighted_mape_pct, 2) AS unweighted_mape_pct,
  ROUND(a.mase, 3) AS mase,
  ROUND(a.bias_pct, 2) AS bias_pct,
  ROUND(a.coverage_80_pct, 1) AS coverage_80_pct,
  ROUND(a.mean_width, 2) AS mean_width,
  ROUND(a.winkler_80, 2) AS winkler_80,
  ROUND(a.pinball_10_90, 2) AS pinball_10_90
FROM agg AS a
CROSS JOIN naive AS n
ORDER BY a.wape_pct ASC
''', job_config=NO_CACHE).result()

# 3. View 2: Horizon decay across h = 1..14
client.query(f'''
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_horizon_decay` AS
SELECT
  model_name,
  horizon_step,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(AVG(SAFE_DIVIDE(ABS(y_true - y_hat), in_sample_s7_mae)), 3) AS mase,
  ROUND(100.0 * AVG(IF(y_lo IS NOT NULL, IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0), NULL)), 1) AS coverage_80_pct,
  ROUND(AVG(IF(y_lo IS NOT NULL, y_hi - y_lo, NULL)), 2) AS mean_width
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
GROUP BY model_name, horizon_step
ORDER BY model_name, horizon_step
''', job_config=NO_CACHE).result()

# 4. View 3: Per-store bias and Brown's Tracking Signal exceptions (|TS| > 4.0)
client.query(f'''
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_bias_exceptions` AS
WITH stats AS (
  SELECT
    model_name,
    series_id,
    COUNT(*) AS n_obs,
    100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))) AS wape_pct,
    100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))) AS bias_pct,
    SAFE_DIVIDE(SUM(y_hat - y_true), AVG(ABS(y_hat - y_true))) AS tracking_signal,
    100.0 * AVG(IF(y_lo IS NOT NULL, IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0), NULL)) AS coverage_80_pct
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
  GROUP BY model_name, series_id
)
SELECT
  model_name,
  series_id,
  n_obs,
  ROUND(wape_pct, 2) AS wape_pct,
  ROUND(bias_pct, 2) AS bias_pct,
  ROUND(tracking_signal, 2) AS tracking_signal,
  ABS(tracking_signal) > 4.0 AS is_ts_exception,
  ROUND(coverage_80_pct, 1) AS coverage_80_pct
FROM stats
ORDER BY ABS(tracking_signal) DESC
''', job_config=NO_CACHE).result()

fva_df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_fva_waterfall`').to_dataframe()
horizon_df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_horizon_decay`').to_dataframe()
bias_df = client.query(f'''
SELECT *
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_bias_exceptions`
WHERE model_name = 'TimesFM 3.0 (honest)'
ORDER BY ABS(tracking_signal) DESC
''').to_dataframe()

promo_cov_df = client.query(f'''
SELECT
  IF(promo_flag = 1.0, 'Promo days', 'Non-promo days') AS day_regime,
  COUNT(*) AS n_rows,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(100.0 * AVG(IF(y_true BETWEEN y_lo AND y_hi, 1.0, 0.0)), 1) AS coverage_80_pct,
  ROUND(AVG(y_hi - y_lo), 2) AS mean_width
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
WHERE model_name = 'TimesFM 3.0 (honest)'
GROUP BY day_regime
ORDER BY day_regime
''').to_dataframe()

# Deterministic ML.METRICS regression verification across primary models (zero extra AI tokens)
ml_metrics_parts = []
for m_label in [
    'Seasonal Naive',
    'TimesFM 2.5 (expanding)',
    'TimesFM 3.0 (honest)',
    'TimesFM 3.0 (cw=192)',
]:
    ml_metrics_parts.append(f'''
SELECT
  '{m_label}' AS model_name,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(SQRT(mean_squared_error), 2) AS rmse,
  ROUND(median_absolute_error, 2) AS median_ae,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  (SELECT y_true, y_hat
   FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
   WHERE model_name = '{m_label}'),
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)''')
ml_metrics_df = client.query('\nUNION ALL\n'.join(ml_metrics_parts) + '\nORDER BY mae ASC').to_dataframe()

print('=== View 1: Forecast Value Added (FVA) Waterfall Across All 4 Folds (448 rows/model) ===')
display(fva_df)
print('=== View 3: Per-Store Bias & Brown Tracking Signal — TimesFM 3.0 (honest) ===')
display(bias_df)
print('=== Heteroscedasticity Check: Non-Promo vs. Promo 80% Coverage — TimesFM 3.0 (honest) ===')
display(promo_cov_df)
print('=== Deterministic ML.METRICS Verification on Materialized OOF Predictions ===')
display(ml_metrics_df)
```

```python
# Chart 1: (Left) FVA Pooled WAPE Bar Chart | (Right) Horizon-Decay WAPE & 80% Coverage (h = 1..14)
fig, (ax_left, ax_right) = plt.subplots(1, 2, figsize=(12.2, 4.7), dpi=130)

# --- Left Panel: Horizontal FVA WAPE Waterfall ---
bar_order = [
    'Seasonal Naive',
    'TimesFM 2.5 (sliding 180d)',
    'TimesFM 2.5 (expanding)',
    'TimesFM 3.0 (cw=192)',
    'TimesFM 3.0 (gap=3 embargo)',
    'TimesFM 3.0 (honest)',
    'TimesFM 3.0 (leaked traffic)',
]
plot_fva = fva_df.set_index('model_name').loc[bar_order].reset_index()
colors = ['#80868b', '#8ab4f8', '#1a73e8', '#129eaf', '#e37400', '#188038', '#fce8e6']
edge_colors = ['#5f6368', '#4285f4', '#174ea6', '#007b83', '#b06000', '#0d652d', '#d93025']
hatches = ['', '', '', '', '', '', '///']
y_pos = np.arange(len(plot_fva))

bars = ax_left.barh(y_pos, plot_fva['wape_pct'], height=0.62, color=colors, edgecolor=edge_colors, linewidth=1.1)
for bar, h in zip(bars, hatches):
    if h:
        bar.set_hatch(h)

ax_left.set_yticks(y_pos)
y_labels = [
    'TimesFM 3.0 (leaked)*' if m == 'TimesFM 3.0 (leaked traffic)' else m
    for m in plot_fva['model_name']
]
ax_left.set_yticklabels(y_labels, fontsize=9)
ax_left.invert_yaxis()
ax_left.set_xlabel('Pooled WAPE (%) — lower is better')
ax_left.set_title('Forecast Value Added (FVA) Across All 4 Folds', fontsize=11, fontweight='bold', pad=10)
ax_left.set_xlim(0, float(plot_fva['wape_pct'].max()) * 1.48)
ax_left.grid(axis='y', visible=False)

for idx, row in plot_fva.iterrows():
    if row['model_name'] == 'Seasonal Naive':
        txt = f"{row['wape_pct']:.2f}% (baseline)"
        col = '#3c4043'
    elif row['model_name'] == 'TimesFM 3.0 (leaked traffic)':
        txt = f"{row['wape_pct']:.2f}% (invalid leak)"
        col = '#c5221f'
    else:
        txt = f"{row['wape_pct']:.2f}% (+{row['fva_wape_pts']:.2f} pts)"
        col = '#202124'
    ax_left.text(row['wape_pct'] + 0.22, idx, txt, va='center', ha='left', fontsize=8.5, color=col)

ax_left.text(
    0.0, -0.17, '*Invalid audit run: past-only foot traffic leaked into future_covariate_cols.',
    transform=ax_left.transAxes, fontsize=8, color='#c5221f', style='italic'
)

# --- Right Panel: Horizon-Decay WAPE (left axis) & Empirical 80% Coverage (right axis) ---
h_naive = horizon_df[horizon_df['model_name'] == 'Seasonal Naive']
h_tf25 = horizon_df[horizon_df['model_name'] == 'TimesFM 2.5 (expanding)']
h_tf30 = horizon_df[horizon_df['model_name'] == 'TimesFM 3.0 (honest)']

l1, = ax_right.plot(h_naive['horizon_step'], h_naive['wape_pct'], 'o:', color='#80868b', linewidth=1.6, markersize=4.5, label='Seasonal Naive WAPE')
l2, = ax_right.plot(h_tf25['horizon_step'], h_tf25['wape_pct'], 's-', color='#1a73e8', linewidth=1.9, markersize=4.5, label='TimesFM 2.5 WAPE')
l3, = ax_right.plot(h_tf30['horizon_step'], h_tf30['wape_pct'], 'o-', color='#188038', linewidth=2.3, markersize=5.0, label='TimesFM 3.0 (honest) WAPE')

ax_right.set_xlabel('Forecast horizon step h (days ahead)')
ax_right.set_ylabel('Pooled WAPE (%)', color='#202124')
ax_right.set_xticks(range(1, 15))
ax_right.set_ylim(0, max(float(h_naive['wape_pct'].max()) * 1.25, 20.0))
ax_right.set_title('Horizon Decay: WAPE and 80% Coverage (h = 1..14)', fontsize=11, fontweight='bold', pad=10)

ax_cov = ax_right.twinx()
ax_cov.spines['top'].set_visible(False)
ax_cov.grid(False)
l4, = ax_cov.plot(h_tf30['horizon_step'], h_tf30['coverage_80_pct'], '^--', color='#7b1fa2', linewidth=1.8, markersize=5.0, label='TimesFM 3.0 80% coverage')
l5 = ax_cov.axhline(80.0, color='#7b1fa2', linestyle=':', linewidth=1.2, alpha=0.65, label='80% nominal target')
ax_cov.set_ylabel('Empirical 80% coverage (%)', color='#7b1fa2')
ax_cov.tick_params(axis='y', colors='#7b1fa2')
ax_cov.set_ylim(35, 112)

lines = [l1, l2, l3, l4, l5]
labels = [ln.get_label() for ln in lines]
ax_right.legend(lines, labels, loc='lower left', ncol=2, frameon=True, facecolor='white', framealpha=0.92, edgecolor='#dadce0', fontsize=7.8)

plt.tight_layout()
plt.show()
```

The S&OP scorecard and Chart 1 reveal four operational takeaways that a single holdout metric would miss:

- **Clear Forecast Value Added (FVA) hierarchy:** `TimesFM 3.0 (honest)` delivers the lowest valid pooled WAPE at `6.48%` (`+5.69` percentage points FVA over `Seasonal Naive` at `12.17%`), the lowest valid MASE at `0.678` (vs. `1.233`), and deterministic `ML.METRICS` MAE of `43.15` (`R² = 0.9741` vs. `81.04` and `0.9021` for `Seasonal Naive`). Univariate `TimesFM 2.5 (expanding)` reaches `7.42%` WAPE (`+4.75` pts FVA, `249.48` Winkler), beating `TimesFM 2.5 (sliding 180d)` (`7.61%` WAPE, `283.42` Winkler) because the `180`-day sliding window cuts off the panel's `365.25`-day yearly cycle.
- **Lookahead leakage creates a `48.8%` mirage:** Mistakenly placing realized `store_foot_traffic` into `future_covariate_cols` drops backtest WAPE from `6.48%` to `3.32%` (`+8.84` pts illusionary FVA, `105.64` Winkler), making an undeployable query look nearly twice as accurate as the honest model.
- **Quantified embargo and context-window trade-offs:** A `3`-day reporting lag (`TimesFM 3.0 (gap=3 embargo)`) adds just `0.15` WAPE points (`6.63%`, `219.15` Winkler vs. `215.33`) on identical validation dates, while `TimesFM 3.0 (cw=192)` trades `0.30` WAPE points (`6.78%`, `224.63` Winkler) for `49.2%` fewer input tokens. Notice Chart 1's isolated `h = 2` WAPE spike and coverage dip: New Year's Day (`2026-01-01`, carrying a `+28%` unmodeled holiday jump) falls at `h = 2` in Fold `0`.
- **Systematic bias and promotional under-coverage motivate Step 5:** Even though aggregate `TimesFM 3.0 (honest)` coverage sits at `84.4%`, `workflow_tfbt_v_bias_exceptions` flags every store (`|TS| > 4.0`, ranging from `-7.60` on `store_05` to `-41.06` on `store_01`, `-3.41%` aggregate bias) as demand climbs along the winter-to-spring seasonal ramp. Splitting by promotional regime exposes sharp heteroscedastic miscalibration: `80%` coverage drops to `66.1%` on promotional days (`11.18%` WAPE) while over-covering at `87.3%` on non-promotional days (`5.60%` WAPE).

---
## Step 5 — Out-of-fold empirical residual calibration in SQL (held-out fold 3 discipline)

Step 4 showed two structural flaws in raw prediction intervals: persistent under-forecasting bias across stores (`|TS| > 4.0`) and uneven coverage across horizons and promotional days. Native TimesFM intervals can be recalibrated directly in BigQuery SQL without retraining anything by using **Out-of-Fold (OOF) empirical residual quantiles**.

Because our `8` stores span a `14x` unit-volume spread, we normalize each inner-fold residual by the point forecast (`r_rel = (y_true - y_hat) / y_hat`) and compute per-horizon-band (`h1-3`, `h4-7`, `h8-14`) quantiles via `PERCENTILE_CONT` **strictly on inner folds (`fold_id IN (0, 1, 2)`)**:

- **Empirical `80%` interval bounds:** `y_lo_cal = y_hat * (1 + q10_rel)` and `y_hi_cal = y_hat * (1 + q90_rel)`.
- **Median vs. mean point bias shift:** Adjusting the point forecast by the median residual (`q50_rel`) targets L1 loss (**WAPE** and **MAE**), whereas adjusting by the mean residual (`mean_rel`) targets L2 loss (**RMSE**).
- **Unmodeled-holiday calibration hygiene:** In our panel, New Year's Day (`2026-01-01`, carrying a `+28%` unmodeled holiday spike) lands at `h = 2` inside Fold `0`, representing `8` of the `72` rows (`11.1%`) in the inner `h1-3` bucket. Comparing calibration fit on **all inner-fold rows** against **non-holiday inner-fold rows** (`is_major_holiday = 0`) demonstrates why unmodeled calendar spikes should be isolated before fitting empirical `90th`-percentile interval tails for ordinary calendar periods.
- **Externally forecasted covariate uncertainty:** When `future_covariate_cols` carries an external forecast (such as weather), `TimesFM 3.0` treats those inputs as exact known truth and narrows native `80%` intervals (measured `-22.1%` mean width in `functions/ai_forecast/ai_forecast.ipynb` (`ai_forecast.ipynb`)). Fitting the same OOF residual quantiles across historical forecast vintages restores covariate uncertainty to the calibrated bounds.

We apply every calibration parameter strictly to the untouched holdout **`fold_id = 3`** (`2026-02-11` through `2026-02-24`, `112` observations).

```python
# 1. Fit per-horizon-band scale-normalized residual quantiles strictly on inner folds (0, 1, 2)
cal_quantiles_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_cal_quantiles` AS
WITH inner_all AS (
  SELECT
    'all_inner' AS cal_scope,
    horizon_band,
    SAFE_DIVIDE(y_true - y_hat, y_hat) AS r_rel
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
  WHERE model_name = 'TimesFM 3.0 (honest)'
    AND fold_id IN (0, 1, 2)
),
inner_non_holiday AS (
  SELECT
    'non_holiday_inner' AS cal_scope,
    horizon_band,
    SAFE_DIVIDE(y_true - y_hat, y_hat) AS r_rel
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
  WHERE model_name = 'TimesFM 3.0 (honest)'
    AND fold_id IN (0, 1, 2)
    AND is_major_holiday = 0.0
),
combined AS (
  SELECT * FROM inner_all
  UNION ALL
  SELECT * FROM inner_non_holiday
)
SELECT DISTINCT
  cal_scope,
  horizon_band,
  COUNT(*) OVER (PARTITION BY cal_scope, horizon_band) AS inner_n,
  ROUND(PERCENTILE_CONT(r_rel, 0.10) OVER (PARTITION BY cal_scope, horizon_band), 5) AS q10_rel,
  ROUND(PERCENTILE_CONT(r_rel, 0.50) OVER (PARTITION BY cal_scope, horizon_band), 5) AS q50_rel,
  ROUND(PERCENTILE_CONT(r_rel, 0.90) OVER (PARTITION BY cal_scope, horizon_band), 5) AS q90_rel,
  ROUND(AVG(r_rel) OVER (PARTITION BY cal_scope, horizon_band), 5) AS mean_rel
FROM combined
ORDER BY cal_scope, horizon_band
'''
client.query(cal_quantiles_sql, job_config=NO_CACHE).result()

# 2. Apply strictly to untouched holdout fold_id = 3
fold3_cal_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_fold3_calibrated` AS
WITH f3 AS (
  SELECT *
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_oof`
  WHERE model_name = 'TimesFM 3.0 (honest)'
    AND fold_id = 3
),
q_all AS (
  SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_cal_quantiles` WHERE cal_scope = 'all_inner'
),
q_clean AS (
  SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_cal_quantiles` WHERE cal_scope = 'non_holiday_inner'
)
SELECT '1. Raw Native 80%' AS method, f3.series_id, f3.date, f3.horizon_step, f3.horizon_band, f3.y_true,
       f3.y_hat AS y_pt, f3.y_lo AS lo80, f3.y_hi AS hi80
FROM f3
UNION ALL
SELECT '2. OOF Calibrated (Median Shift, All Inner)' AS method, f3.series_id, f3.date, f3.horizon_step, f3.horizon_band, f3.y_true,
       f3.y_hat * (1.0 + qa.q50_rel) AS y_pt,
       f3.y_hat * (1.0 + qa.q10_rel) AS lo80,
       f3.y_hat * (1.0 + qa.q90_rel) AS hi80
FROM f3 JOIN q_all AS qa USING (horizon_band)
UNION ALL
SELECT '3. OOF Calibrated (Mean Shift, All Inner)' AS method, f3.series_id, f3.date, f3.horizon_step, f3.horizon_band, f3.y_true,
       f3.y_hat * (1.0 + qa.mean_rel) AS y_pt,
       f3.y_hat * (1.0 + qa.q10_rel) AS lo80,
       f3.y_hat * (1.0 + qa.q90_rel) AS hi80
FROM f3 JOIN q_all AS qa USING (horizon_band)
UNION ALL
SELECT '4. OOF Calibrated (Holiday-Clean Inner)' AS method, f3.series_id, f3.date, f3.horizon_step, f3.horizon_band, f3.y_true,
       f3.y_hat * (1.0 + qc.q50_rel) AS y_pt,
       f3.y_hat * (1.0 + qc.q10_rel) AS lo80,
       f3.y_hat * (1.0 + qc.q90_rel) AS hi80
FROM f3 JOIN q_clean AS qc USING (horizon_band)
'''
client.query(fold3_cal_sql, job_config=NO_CACHE).result()

cal_params_df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_cal_quantiles` ORDER BY cal_scope, horizon_band').to_dataframe()

fold3_overall_df = client.query(f'''
SELECT
  method,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_pt)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(SQRT(AVG(POW(y_true - y_pt, 2))), 2) AS rmse,
  ROUND(100.0 * SAFE_DIVIDE(SUM(y_pt - y_true), SUM(ABS(y_true))), 2) AS bias_pct,
  ROUND(100.0 * AVG(IF(y_true BETWEEN lo80 AND hi80, 1.0, 0.0)), 1) AS coverage_80_pct,
  ROUND(AVG(hi80 - lo80), 2) AS mean_width,
  ROUND(AVG((hi80 - lo80) + 10.0 * GREATEST(0.0, lo80 - y_true) + 10.0 * GREATEST(0.0, y_true - hi80)), 2) AS winkler_80,
  ROUND(AVG(0.5 * (
    IF(y_true >= lo80, 0.10 * (y_true - lo80), 0.90 * (lo80 - y_true))
    + IF(y_true >= hi80, 0.90 * (y_true - hi80), 0.10 * (hi80 - y_true))
  )), 2) AS pinball_10_90
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_fold3_calibrated`
GROUP BY method
ORDER BY method
''').to_dataframe()

fold3_band_df = client.query(f'''
SELECT
  method,
  horizon_band,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_pt)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(100.0 * AVG(IF(y_true BETWEEN lo80 AND hi80, 1.0, 0.0)), 1) AS coverage_80_pct,
  ROUND(AVG(hi80 - lo80), 2) AS mean_width,
  ROUND(AVG((hi80 - lo80) + 10.0 * GREATEST(0.0, lo80 - y_true) + 10.0 * GREATEST(0.0, y_true - hi80)), 2) AS winkler_80
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_fold3_calibrated`
WHERE method IN (
  '1. Raw Native 80%',
  '2. OOF Calibrated (Median Shift, All Inner)',
  '4. OOF Calibrated (Holiday-Clean Inner)'
)
GROUP BY method, horizon_band
ORDER BY horizon_band, method
''').to_dataframe()

print('=== Inner-Fold (0, 1, 2) Empirical Relative Residual Quantiles ===')
display(cal_params_df)
print('=== Untouched Holdout Fold 3 (112 rows): Raw vs. OOF Calibrated Summary ===')
display(fold3_overall_df)
print('=== Untouched Holdout Fold 3: Breakdown by Horizon Band ===')
display(fold3_band_df)
```

```python
# Chart 2: Raw vs. OOF Calibrated 80% Coverage and Interval Width Across Horizon Bands (Untouched Holdout Fold 3)
fig, (ax_cov, ax_wid) = plt.subplots(1, 2, figsize=(12.6, 4.7), dpi=130)

bands = ['h1-3', 'h4-7', 'h8-14', 'Overall']
method_specs = [
    ('1. Raw Native 80%', 'Raw Native 80%', '#1a73e8'),
    ('2. OOF Calibrated (Median Shift, All Inner)', 'OOF Calibrated (All Inner)', '#e37400'),
    ('4. OOF Calibrated (Holiday-Clean Inner)', 'OOF Calibrated (Holiday-Clean)', '#188038'),
]

x = np.arange(len(bands))
width = 0.27

for idx, (m_key, m_label, m_color) in enumerate(method_specs):
    cov_vals = []
    wid_vals = []
    for b in bands:
        if b == 'Overall':
            row = fold3_overall_df[fold3_overall_df['method'] == m_key].iloc[0]
        else:
            row = fold3_band_df[(fold3_band_df['method'] == m_key) & (fold3_band_df['horizon_band'] == b)].iloc[0]
        cov_vals.append(float(row['coverage_80_pct']))
        wid_vals.append(float(row['mean_width']))

    offset = (idx - 1) * width
    b1 = ax_cov.bar(x + offset, cov_vals, width=width * 0.92, label=m_label, color=m_color, alpha=0.92, zorder=3)
    b2 = ax_wid.bar(x + offset, wid_vals, width=width * 0.92, label=m_label, color=m_color, alpha=0.92, zorder=3)

    for bar, val in zip(b1, cov_vals):
        # Put labels cleanly inside tall bars or clearly above shorter bars so the 80% dashed line never cuts text
        if 74.0 <= val <= 82.0:
            ax_cov.text(
                bar.get_x() + bar.get_width() / 2.0, val - 5.5, f'{val:.1f}%',
                ha='center', va='top', fontsize=7.0, color='white', fontweight='bold', zorder=5
            )
        else:
            ax_cov.text(
                bar.get_x() + bar.get_width() / 2.0, val + 1.8, f'{val:.1f}%',
                ha='center', va='bottom', fontsize=7.2, color='#202124', zorder=5
            )
    for bar, val in zip(b2, wid_vals):
        ax_wid.text(
            bar.get_x() + bar.get_width() / 2.0, val + 3.5, f'{val:.0f}',
            ha='center', va='bottom', fontsize=7.8, color='#202124', zorder=5
        )

ax_cov.axhline(80.0, color='#d93025', linestyle='--', linewidth=1.4, label='80.0% nominal target', zorder=4)
ax_cov.set_xticks(x)
ax_cov.set_xticklabels(bands)
ax_cov.set_ylim(0, 126)
ax_cov.set_ylabel('Empirical 80% coverage (%)')
ax_cov.set_title('Holdout Fold 3: Empirical Coverage by Horizon Band', fontsize=11, fontweight='bold', pad=10)
ax_cov.grid(axis='x', visible=False)
ax_cov.legend(loc='upper right', ncol=2, frameon=True, facecolor='white', framealpha=0.95, edgecolor='#dadce0', fontsize=7.6)

ax_wid.set_xticks(x)
ax_wid.set_xticklabels(bands)
max_w = max(float(fold3_band_df['mean_width'].max()), float(fold3_overall_df['mean_width'].max()))
ax_wid.set_ylim(0, max_w * 1.24)
ax_wid.set_ylabel('Mean 80% interval width (daily units)')
ax_wid.set_title('Holdout Fold 3: Mean Interval Width by Horizon Band', fontsize=11, fontweight='bold', pad=10)
ax_wid.grid(axis='x', visible=False)
ax_wid.legend(loc='upper right', frameon=True, facecolor='white', framealpha=0.95, edgecolor='#dadce0', fontsize=8.0)

plt.tight_layout()
plt.show()
```

Untouched holdout `fold_id = 3` (`112` rows) demonstrates both the value of out-of-fold residual calibration and the importance of holiday hygiene before fitting tail quantiles:

- **Bias elimination and point accuracy lift:** Relative to raw `TimesFM 3.0` (`5.93%` WAPE, `60.52` RMSE, `-2.72%` signed bias), applying the inner-fold median residual shift (`q50_rel`, all inner folds) cuts WAPE to `5.64%` (`-0.29` pts), reduces RMSE by `6.8%` to `56.40`, and neutralizes signed bias to `+0.02%`. The median shift beats the mean shift (`5.76%` WAPE, `56.74` RMSE, `+1.46%` bias) because the mean is pulled upward by New Year's Day's right-tail residual spike.
- **Unmodeled holiday isolation sharpens intervals and improves Winkler score:** When all `72` inner rows in `h1-3` are pooled, the `8` New Year's Day rows (`11.1%` of that bucket) push `q90_rel` to `0.27212`, inflating Fold `3` `h1-3` interval width from `127.90` to `234.06` and worsening overall Winkler score from `177.35` to `188.58` (`9.43` pinball). Filtering `is_major_holiday = 0.0` on inner folds drops `h1-3` `q90_rel` to `0.11654`, cuts `h1-3` Winkler from `164.99` to `148.72`, trims overall mean width by `8.4%` (`128.74` down to `117.90`), and delivers `5.70%` WAPE, `-0.17%` bias, `76.8%` empirical coverage, **`169.52` Winkler** (`-4.4%` vs. raw), and **`8.48` pinball loss** (vs. `8.87`).

---
## Step 6 — Separate `100%`-history production forecast and typed `AI.AGG` executive brief

Following the golden production invariant, we never promote a backtest fold to downstream inventory systems. Instead, we run a dedicated `100%`-history `AI.FORECAST` (`TimesFM 3.0`) pass over all `420` observed days (`2025-01-01` through `2026-02-24`) to forecast the `14` true future dates (`2026-02-25` through `2026-03-10`) using the known upcoming promotion and weekend calendar, then attach the holiday-clean out-of-fold calibrated `80%` bounds directly in SQL.

Finally, we feed the structured summary rows from `workflow_tfbt_v_fva_waterfall` (tagging the leaked audit run explicitly as invalid) and `workflow_tfbt_v_bias_exceptions` into typed **`AI.AGG(..., output_schema => ..., endpoint => 'gemini-3.8-flash')`** to generate a schema-enforced executive S&OP readiness brief and audit its live token footprint in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.

```python
# 1. Separate 100%-history production forecast (2026-02-25 through 2026-03-10) with OOF calibrated bounds
prod_sql = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_prod_forecast` AS
WITH stores AS (
  SELECT * FROM UNNEST([
    STRUCT('store_01' AS series_id,  0 AS phase_offset),
    STRUCT('store_02',               3),
    STRUCT('store_03',               6),
    STRUCT('store_04',               9),
    STRUCT('store_05',              12),
    STRUCT('store_06',              15),
    STRUCT('store_07',              18),
    STRUCT('store_08',              21)
  ])
),
future_rows AS (
  SELECT
    s.series_id,
    d AS date,
    CAST(NULL AS FLOAT64) AS daily_units,
    CAST(NULL AS FLOAT64) AS store_foot_traffic,
    IF(MOD(DATE_DIFF(d, DATE('2025-01-01'), DAY) + s.phase_offset, 21) IN (0, 1, 2), 1.0, 0.0) AS promo_flag,
    IF(EXTRACT(DAYOFWEEK FROM d) IN (1, 7), 1.0, 0.0) AS is_weekend
  FROM stores AS s
  CROSS JOIN UNNEST(GENERATE_DATE_ARRAY(DATE('2026-02-25'), DATE('2026-03-10'))) AS d
),
prod_input AS (
  SELECT series_id, date, daily_units, store_foot_traffic, promo_flag, is_weekend
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_panel`
  UNION ALL
  SELECT * FROM future_rows
),
raw_prod AS (
  SELECT
    series_id,
    DATE(date) AS forecast_date,
    DATE_DIFF(DATE(date), DATE('2026-02-24'), DAY) AS horizon_step,
    CASE
      WHEN DATE_DIFF(DATE(date), DATE('2026-02-24'), DAY) <= 3 THEN 'h1-3'
      WHEN DATE_DIFF(DATE(date), DATE('2026-02-24'), DAY) <= 7 THEN 'h4-7'
      ELSE 'h8-14'
    END AS horizon_band,
    daily_units.value AS raw_forecast,
    daily_units.prediction_interval_lower_bound AS raw_lo80,
    daily_units.prediction_interval_upper_bound AS raw_hi80
  FROM AI.FORECAST(
    (SELECT * FROM prod_input),
    target_cols => ['daily_units'],
    timestamp_col => 'date',
    id_cols => ['series_id'],
    model => 'TimesFM 3.0',
    horizon => 14,
    confidence_level => 0.80,
    past_covariate_cols => ['store_foot_traffic'],
    future_covariate_cols => ['promo_flag', 'is_weekend']
  )
)
SELECT
  r.series_id,
  r.forecast_date,
  r.horizon_step,
  r.horizon_band,
  f.promo_flag,
  f.is_weekend,
  ROUND(r.raw_forecast, 2) AS raw_forecast,
  ROUND(r.raw_forecast * (1.0 + q.q50_rel), 2) AS calibrated_forecast,
  ROUND(r.raw_lo80, 2) AS raw_lo80,
  ROUND(r.raw_hi80, 2) AS raw_hi80,
  ROUND(r.raw_forecast * (1.0 + q.q10_rel), 2) AS calibrated_lo80,
  ROUND(r.raw_forecast * (1.0 + q.q90_rel), 2) AS calibrated_hi80
FROM raw_prod AS r
JOIN future_rows AS f
  ON f.series_id = r.series_id AND f.date = r.forecast_date
JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_cal_quantiles` AS q
  ON q.cal_scope = 'non_holiday_inner' AND q.horizon_band = r.horizon_band
ORDER BY r.series_id, r.forecast_date
'''
t0 = time.time()
prod_job = client.query(prod_sql, job_config=NO_CACHE)
prod_job.result()
prod_lat = round(time.time() - t0, 2)

prod_summary_df = client.query(f'''
SELECT
  series_id,
  COUNT(*) AS forecast_days,
  CAST(SUM(promo_flag) AS INT64) AS upcoming_promo_days,
  ROUND(SUM(raw_forecast), 1) AS total_14d_raw_units,
  ROUND(SUM(calibrated_forecast), 1) AS total_14d_cal_units,
  ROUND(AVG(raw_hi80 - raw_lo80), 1) AS avg_raw_width80,
  ROUND(AVG(calibrated_hi80 - calibrated_lo80), 1) AS avg_cal_width80
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_prod_forecast`
GROUP BY series_id
ORDER BY series_id
''').to_dataframe()
print(f'=== 100%-History Production Forecast Summary (2026-02-25..2026-03-10, {prod_lat}s) ===')
display(prod_summary_df)

# 2. Typed AI.AGG executive S&OP brief over FVA waterfall + bias exceptions (gemini-3.8-flash)
agg_sql = f'''
WITH evidence_rows AS (
  SELECT
    CONCAT(
      'FVA_ROW | model=', model_name,
      IF(model_name = 'TimesFM 3.0 (leaked traffic)', ' [INVALID_LEAK_AUDIT]', ''),
      ' | wape_pct=', CAST(wape_pct AS STRING),
      ' | fva_pts=', CAST(fva_wape_pts AS STRING),
      ' | mase=', CAST(mase AS STRING),
      ' | bias_pct=', CAST(bias_pct AS STRING),
      ' | cov80_pct=', COALESCE(CAST(coverage_80_pct AS STRING), 'NA'),
      ' | winkler80=', COALESCE(CAST(winkler_80 AS STRING), 'NA')
    ) AS evidence_line
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_fva_waterfall`
  UNION ALL
  SELECT
    CONCAT(
      'BIAS_ROW | model=', model_name,
      ' | store=', series_id,
      ' | wape_pct=', CAST(wape_pct AS STRING),
      ' | bias_pct=', CAST(bias_pct AS STRING),
      ' | tracking_signal=', CAST(tracking_signal AS STRING),
      ' | ts_exception=', CAST(is_ts_exception AS STRING)
    ) AS evidence_line
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_tfbt_v_bias_exceptions`
  WHERE model_name = 'TimesFM 3.0 (honest)'
)
  SELECT
    AI.AGG(
      evidence_line,
      'Synthesize a grounded S&OP forecast readiness brief. Sign convention: negative bias_pct and negative tracking_signal mean UNDER-forecasting (y_hat < y_true); positive means over-forecasting. Exclude any [INVALID_LEAK_AUDIT] row from deployment recommendations, cite exact WAPE/FVA numbers, and summarize the Tracking Signal under-forecasting exceptions.',
      endpoint => 'gemini-3.8-flash',
    output_schema => """
      recommended_model STRING NOT NULL OPTIONS(description="Best valid deployable model short name"),
      readiness_status STRING NOT NULL OPTIONS(description="READY_WITH_CALIBRATION, READY, or BLOCKED"),
      executive_summary STRING NOT NULL OPTIONS(description="Two concise plain-English sentences citing exact WAPE and FVA"),
      bias_risk_note STRING NOT NULL OPTIONS(description="One sentence summarizing Tracking Signal findings"),
      action_items ARRAY<STRING>
    """
  ) AS sop_brief
FROM evidence_rows
'''
t0 = time.time()
agg_job = client.query(agg_sql, job_config=NO_CACHE)
agg_df = agg_job.to_dataframe()
agg_lat = round(time.time() - t0, 2)
brief = agg_df.iloc[0]['sop_brief']

print(f'=== Typed AI.AGG Executive S&OP Brief (gemini-3.8-flash, {agg_lat}s) ===')
print(f"Recommended model : {brief['recommended_model']}")
print(f"Readiness status  : {brief['readiness_status']}")
print(f"Executive summary : {brief['executive_summary']}")
print(f"Bias risk note    : {brief['bias_risk_note']}")
print('Action items      :')
for item in brief['action_items']:
    print(f'  - {item}')

# 3. Audit Step 6 gen_ai_stats telemetry (production TimesFM 3.0 + AI.AGG gemini-3.8-flash)
step6_jobs = {'prod_timesfm30': prod_job.job_id, 'sop_brief_ai_agg': agg_job.job_id}
s6_case = '\n'.join(f"    WHEN '{jid}' THEN '{name}'" for name, jid in step6_jobs.items())
s6_in = ', '.join(f"'{jid}'" for jid in step6_jobs.values())
s6_stats_sql = f'''
SELECT
  CASE job_id
{s6_case}
  END AS step6_job,
  STRING_AGG(DISTINCT REGEXP_EXTRACT(es.endpoint, r'[^/]+$'), ', ' ORDER BY REGEXP_EXTRACT(es.endpoint, r'[^/]+$')) AS endpoints_logged,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d)) AS prompt_tokens,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d)) AS candidates_tokens,
  SUM(COALESCE(es.thoughts_token_count, 0)) AS thoughts_tokens,
  ANY_VALUE(total_slot_ms) AS slot_ms
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({s6_in})
  AND statement_type != 'SCRIPT'
GROUP BY job_id
ORDER BY step6_job
'''
s6_df = pd.DataFrame()
for _ in range(10):
    time.sleep(2)
    s6_df = client.query(s6_stats_sql).to_dataframe()
    if len(s6_df) >= 2:
        break

def _calc_usd(row):
    if 'gemini' in str(row['endpoints_logged']).lower():
        out_tok = row['candidates_tokens'] + row['thoughts_tokens']
        return round(
            row['prompt_tokens'] / 1e6 * GEMINI_FLASH_INPUT_USD_PER_1M
            + out_tok / 1e6 * GEMINI_FLASH_OUTPUT_USD_PER_1M,
            6,
        )
    return round(
        row['prompt_tokens'] / 1e6 * TIMESFM3_INPUT_USD_PER_1M
        + row['candidates_tokens'] / 1e6 * TIMESFM3_OUTPUT_USD_PER_1M,
        6,
    )

s6_df['est_token_usd'] = s6_df.apply(_calc_usd, axis=1)
print('=== Step 6 Live gen_ai_stats Telemetry (Production Forecast + Executive Brief) ===')
display(s6_df)
```

The dedicated `100%`-history production pass (`6.7s`) forecasts all `8` stores over the true beyond-data dates (`2026-02-25` through `2026-03-10`) in a single query (`1,667.3` raw / `1,710.7` calibrated `14`-day units for `store_01` up to `22,249.2` raw / `22,825.3` calibrated units for `store_08`), applying the upward bias correction while tightening `80%` interval width across every store (`305.4` down to `282.6` on `store_08`) for `13,664` prompt tokens and `224` candidate tokens (`$0.000728`).

Feeding the `15` structured summary rows from `workflow_tfbt_v_fva_waterfall` and `workflow_tfbt_v_bias_exceptions` into typed `AI.AGG` (`gemini-3.8-flash`, `11.76s`) returns `recommended_model = TimesFM 3.0 (honest)` and `readiness_status = READY_WITH_CALIBRATION`, explicitly excluding the leaked audit run and calling out all `8` stores' under-forecasting Tracking Signal exceptions (`-7.60` to `-41.06`). That executive brief billed `1,640` prompt tokens, `282` candidate tokens, and `699` reasoning (`thoughts`) tokens (`$0.004909` total, with reasoning tokens representing `71.3%` of billed output tokens).

### Decision table across BigQuery AI forecasting backtest patterns

Every accuracy metric, interval score, and token count below comes directly from this notebook's live uncached BigQuery executions on the `8`-store by `420`-day retail panel (`448` out-of-fold rows across `4` folds; `112` rows on untouched holdout `fold_id = 3`).

| Dimension | Seasonal Naive (SQL) | Single-Origin `AI.EVALUATE` | `TimesFM 2.5` (expanding) | `TimesFM 3.0` (honest) | `TimesFM 3.0` (`cw=192`) | `TimesFM 3.0` + OOF Calibration (Fold `3`) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **SQL pattern** | `LAG(daily_units, 7)` causal join | `AI.EVALUATE` (`1` cutoff) | Single-query `id_cols => ['series_id', 'fold_id']` | Same + `NULL`-masked `target_cols` & covariates | Same + `context_window => 192` | Holiday-clean inner-fold `PERCENTILE_CONT` applied to Fold `3` & prod |
| **Covariates supported** | None | None (univariate only) | None (univariate only) | Past-only (`store_foot_traffic`) + known-future (`promo_flag`, `is_weekend`) | Past-only + known-future | Preserves all `TimesFM 3.0` covariates |
| **Pooled WAPE / FVA** | `12.17%` (`+0.00` pts) | Fold `3` only (`5.83%` avg MAPE) | `7.42%` (`+4.75` pts) | `6.48%` (`+5.69` pts) | `6.78%` (`+5.39` pts) | `5.70%` vs. `5.93%` raw (`-0.23` pts on Fold `3`) |
| **MASE / Signed Bias** | `1.233` / `-1.40%` | `0.6162` avg MASE / no bias | `0.776` / `-4.48%` | `0.678` / `-3.41%` | `0.709` / `-3.98%` | Bias `-0.17%` vs. `-2.72%` raw on Fold `3` |
| **`80%` Coverage / Width / Winkler** | Not returned | Not returned | `88.2%` / `162.01` / `249.48` | `84.4%` / `133.98` / `215.33` | `88.4%` / `160.47` / `224.63` | `76.8%` / `117.90` / `169.52` (vs. `83.9%` / `128.74` / `177.35` raw) |
| **Billed AI tokens (`gen_ai_stats`)** | `0` (pure SQL) | `0` (`TimesFM 2.5` compute) | `0` (`TimesFM 2.5` compute) | `50,176` in / `896` out (`$0.002688`) | `25,472` in / `896` out (`49.2%` fewer in, `$0.001453`) | `0` extra AI tokens (pure SQL calibration) |
| **Best for** | Mandatory zero-cost benchmark for every FVA waterfall | Quick univariate smoke check on one cutoff (`WHERE ai_evaluate_status IS NULL`) | Zero-training univariate baseline when no covariates exist | Primary covariate-aware zero-training backtest and production forecast | High-volume multi-year or hourly panels where input token spend dominates | Production S&OP forecasts requiring unbiased totals and sharper `80%` safety-stock bands |

### Compare with trainable BigQuery ML forecasting (`ARIMA_PLUS` and `ARIMA_PLUS_XREG`)

Zero-training `AI.FORECAST` (`TimesFM 3.0`) wins on operational simplicity: one composite-ID query evaluates `32` rolling origins with zero `CREATE MODEL` lifecycle, handles past-only covariates (`store_foot_traffic`), and adapts immediately to new series.

When you need **explicit US holiday modeling (`holiday_region = 'US'`)** (which prevents unmodeled calendar jumps like New Year's Day from distorting short-horizon residuals), **inspectable per-regressor weights (`ML.ARIMA_COEFFICIENTS`)**, **component-level decomposition (`ML.EXPLAIN_FORECAST`)**, or **deterministic persisted model artifacts** with zero per-token AI billing, see the sibling workflow **`bigquery-ml/workflows/arima_backtesting` (`ARIMA Backtesting`)**. It runs the exact same `8`-store panel, `4`-fold calendar, Seasonal Naive baseline, and three S&OP SQL views using `ARIMA_PLUS` and `ARIMA_PLUS_XREG`.
