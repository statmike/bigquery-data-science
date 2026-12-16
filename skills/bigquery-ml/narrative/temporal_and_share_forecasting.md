> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/temporal_and_share_forecasting/temporal_and_share_forecasting.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/temporal_and_share_forecasting/temporal_and_share_forecasting.ipynb)

# Temporal Reconciliation, Weather Regressors & Market-Share Forecasting — BigQuery ML

Production demand and commercial planning break vanilla time-series models in three predictable ways. First, regional load responds nonlinearly to temperature swings and moving-holiday lead and lag windows that univariate seasonality cannot anticipate. Second, independent forecasts trained at daily, weekly, and 4-week planning cadences rarely add up to the same totals, creating immediate friction in Sales and Operations Planning (`S&OP`). Third, forecasting individual market shares independently causes daily channel totals to drift away from `100%` and lets declining channels drop below `0%`.

This workflow solves all three constraints using **pure BigQuery SQL modeling** with `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, SQL window functions, and model-free `ML.METRICS` — with no external Python forecasting libraries required.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    DATA["1. Deterministic SQL Time-Series Tables<br/>(Demand + Weather + Holidays · 4-Channel Shares)"] --> S1["2a. Deterministic SQL Regressors<br/>(Holiday Ramps · Fourier · HDD / CDD)<br/>ARIMA_PLUS vs ARIMA_PLUS_XREG"]
    DATA --> S2["2b. Temporal Reconciliation (THieF)<br/>(Daily k=1 · Weekly k=7 · 4-Week k=28)<br/>Closed-Form Structural WLS in SQL"]
    DATA --> S3["2c. Compositional Share Forecasting<br/>(CLR Transform -> ARIMA_PLUS -> Softmax)<br/>Exact 100% Sum & Strict (0, 100) Bounds"]
    S1 --> EVAL["3. Holdout Verification & Decision Guide<br/>(WAPE · MAE · RMSE · ML.METRICS · Parity Checks)"]
    S2 --> EVAL
    S3 --> EVAL
```

### Methods compared in this workflow

All patterns and model variants are introduced once below and referenced by their short names throughout the notebook:

| Short Name | BigQuery ML Pattern | Constraint Addressed | Core SQL Mechanism |
| --- | --- | --- | --- |
| `ARIMA_PLUS` | Univariate daily `ARIMA_PLUS` baseline | None (reference baseline) | Automatic trend, weekly seasonality, and order selection |
| `ARIMA_PLUS_XREG` | Multivariate `ARIMA_PLUS_XREG` with reusable feature view | Nonlinear weather load and moving-holiday build-up ramps | Heating Degree Days (`HDD`), Cooling Degree Days (`CDD`), Fourier harmonics, and lead/lag ramps |
| `THieF WLS` | Three independent `ARIMA_PLUS` cadences plus Structural Weighted Least Squares (`WLS`) | Daily sums disagreeing with weekly and 4-week `S&OP` rollups | Cutoff-aligned `(1, 7, 28)` buckets reconciled via `SUM() OVER` window functions |
| `Raw Independent` | Multi-series `ARIMA_PLUS` on raw `share_pct` | None (unconstrained baseline) | Independent channel forecasts that drift off `100%` and can cross `0%` |
| `CLR Softmax` | Multi-series `ARIMA_PLUS` on Centered Log-Ratio (`CLR`) values plus softmax closure | Simplex sum-to-`100%` and strict `(0, 100)` share bounds | `LN(share) - AVG(LN(share)) OVER` at train time; `EXP(z) / SUM(EXP(z)) OVER` at forecast time |

### Workflow map

1. **Step 1 — Deterministic SQL regressors (`HDD`, `CDD`, holiday ramps, and Fourier harmonics):** Generate a 758-day regional demand and temperature series (`730` training days plus a `28`-day holdout covering Thanksgiving and late-autumn temperature fronts), build a reusable feature view, compare `ARIMA_PLUS` against `ARIMA_PLUS_XREG` via Weighted Absolute Percentage Error (`WAPE`), Mean Absolute Error (`MAE`), Root Mean Squared Error (`RMSE`), and `ML.METRICS`, and audit regressor signs in `ML.ARIMA_COEFFICIENTS`.
2. **Step 2 — Temporal Hierarchies for Forecasting (`THieF`) in pure SQL:** Aggregate the aligned `728`-day history into non-overlapping daily (`k = 1`), weekly (`k = 7`), and 4-week (`k = 28`) buckets anchored strictly to the forecast cutoff, measure cross-cadence discrepancies, apply closed-form Athanasopoulos et al. (2017) Structural `WLS` reconciliation in SQL, verify `< 1e-10` parity against explicit matrix projection, and inspect **Chart 1**.
3. **Step 3 — Compositional market-share forecasting (`CLR` transform and softmax closure):** Generate a 4-channel daily market-share panel (`420` training days plus a `28`-day holdout, summing to `100.0%` daily) where a small `Social` channel declines steadily toward `1%`, contrast `Raw Independent` against `CLR Softmax` on sum drift, `< 0%` violations, and accuracy, and inspect **Chart 2**.
4. **Step 4 — Decision guide and cleanup:** Summarize when to apply each SQL-native pattern alongside spatial reconciliation and rolling-origin backtesting, then drop all `workflow_tsf_*` objects and verify zero leftover artifacts.

**Models used:** `models/arima_plus` (`ARIMA_PLUS`) | `models/arima_plus_xreg` (`ARIMA_PLUS_XREG`)
**Functions used:** `ML.FORECAST` | `ML.ARIMA_COEFFICIENTS` | `ML.ARIMA_EVALUATE` | `functions/evaluation` (`ML.METRICS`)

**Compare with BigQuery ML / AI:** `workflows/hierarchical_forecasting` (`Hierarchical Forecasting`) (spatial bottom-up vs. top-down reconciliation) | `workflows/arima_backtesting` (`ARIMA Backtesting`) (multi-fold rolling-origin backtesting for trainable models) | `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`) (zero-training foundation-model backtesting)

**Data:** Two self-contained deterministic BigQuery SQL panels generated in-notebook (`workflow_tsf_demand` with `758` daily demand and temperature rows; `workflow_tsf_shares` with `1,792` daily rows across `4` channels summing strictly to `100.0%`).

**Launch stage:** `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, `ML.FORECAST`, `ML.ARIMA_COEFFICIENTS`, and `ML.ARIMA_EVALUATE` are General Availability (`GA`); `ML.METRICS` is in Preview.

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
PREFIX = 'workflow_tsf_'
HORIZON = 28
```

---
## Step 1 — Deterministic SQL regressors: holiday ramps, Fourier harmonics, and degree days

Univariate time-series models treat temperature shocks and multi-day holiday ramps as unexplained residual noise. Because `ARIMA_PLUS_XREG` fits a linear regression on external covariates before modeling the residuals with `ARIMA_PLUS`, engineering the right deterministic features in SQL captures nonlinear weather physics and moving-holiday shapes directly.

Before training any model, we generate `workflow_tsf_demand` — `758` daily observations of regional utility and retail electricity demand (`demand_mwh`) and temperature (`temp_f`) from `2023-11-11` through `2025-12-07`:

- **Train / holdout cutoff:** Days `1` through `730` (`2023-11-11` to `2025-11-09`) form the `TRAIN` window (`2` full years). Days `731` through `758` (`2025-11-10` to `2025-12-07`) form a `28`-day `HOLDOUT` window containing Thanksgiving (`2025-11-27`) and late-autumn cold fronts.
- **V-shaped nonlinear weather load:** Demand rises whenever temperatures fall below `65°F` (heating load) or climb above `65°F` (cooling load). A raw linear `temp_f` column misses this V-shape, so our reusable SQL feature view `workflow_tsf_features` splits temperature into **Heating Degree Days (`HDD`)** (`GREATEST(0.0, 65.0 - temp_f)`) and **Cooling Degree Days (`CDD`)** (`GREATEST(0.0, temp_f - 65.0)`).
- **Moving-holiday lead and lag ramps:** Commercial demand builds over the `5` days before major fixed and moving holidays (Thanksgiving, Year-End, Easter, Memorial Day, Independence Day, and Labor Day) and dips for `2` days afterward. Computing `pre_holiday_ramp` (`0.2` to `1.0` build-up plus `0.6` on holiday day) and `post_holiday_dip` (`1.0` then `0.5`) from a holiday lookup table lets one SQL view handle moving dates across years cleanly.
- **Annual Fourier harmonics:** Two sine/cosine pairs (`sin_annual_1`, `cos_annual_1`, `sin_annual_2`, `cos_annual_2`) represent smooth yearly baseline cycles with just four deterministic columns.

```python
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}holidays` AS
SELECT holiday_name, holiday_date
FROM UNNEST([
  STRUCT('Thanksgiving' AS holiday_name, DATE('2023-11-23') AS holiday_date),
  STRUCT('YearEnd',      DATE('2023-12-25')),
  STRUCT('Easter',       DATE('2024-03-31')),
  STRUCT('MemorialDay',  DATE('2024-05-27')),
  STRUCT('July4',        DATE('2024-07-04')),
  STRUCT('LaborDay',     DATE('2024-09-02')),
  STRUCT('Thanksgiving', DATE('2024-11-28')),
  STRUCT('YearEnd',      DATE('2024-12-25')),
  STRUCT('Easter',       DATE('2025-04-20')),
  STRUCT('MemorialDay',  DATE('2025-05-26')),
  STRUCT('July4',        DATE('2025-07-04')),
  STRUCT('LaborDay',     DATE('2025-09-01')),
  STRUCT('Thanksgiving', DATE('2025-11-27')),
  STRUCT('YearEnd',      DATE('2025-12-25'))
])
""").result()

client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}demand` AS
WITH cal AS (
  SELECT
    date,
    DATE_DIFF(date, DATE('2023-11-11'), DAY) AS day_idx,
    EXTRACT(DAYOFYEAR FROM date) AS doy,
    EXTRACT(DAYOFWEEK FROM date) AS dow,
    IF(date <= DATE('2025-11-09'), 'TRAIN', 'HOLDOUT') AS split
  FROM UNNEST(GENERATE_DATE_ARRAY(DATE('2023-11-11'), DATE('2025-12-07'))) AS date
),
weather AS (
  SELECT
    c.*,
    -- Deterministic Box-Muller normal draws seeded with FARM_FINGERPRINT
    SQRT(-2.0 * LN(GREATEST(1e-6, (ABS(MOD(FARM_FINGERPRINT(CONCAT('t1_', CAST(c.date AS STRING))), 1000000)) + 1) / 1000001.0)))
      * COS(2.0 * ACOS(-1) * (ABS(MOD(FARM_FINGERPRINT(CONCAT('t2_', CAST(c.date AS STRING))), 1000000)) / 1000000.0)) AS temp_z,
    SQRT(-2.0 * LN(GREATEST(1e-6, (ABS(MOD(FARM_FINGERPRINT(CONCAT('d1_', CAST(c.date AS STRING))), 1000000)) + 1) / 1000001.0)))
      * COS(2.0 * ACOS(-1) * (ABS(MOD(FARM_FINGERPRINT(CONCAT('d2_', CAST(c.date AS STRING))), 1000000)) / 1000000.0)) AS dem_z
  FROM cal c
),
with_temp AS (
  SELECT
    w.*,
    ROUND(
      60.0
      - 23.5 * COS(2.0 * ACOS(-1) * (w.doy - 18) / 365.25)
      + 8.5 * SIN(2.0 * ACOS(-1) * w.day_idx / 17.0)
      + 6.0 * COS(2.0 * ACOS(-1) * w.day_idx / 29.0)
      + 2.5 * w.temp_z,
      2
    ) AS temp_f
  FROM weather w
),
hol AS (
  SELECT
    t.date,
    COALESCE(MAX(
      CASE
        WHEN DATE_DIFF(h.holiday_date, t.date, DAY) BETWEEN 1 AND 5
          THEN (6.0 - DATE_DIFF(h.holiday_date, t.date, DAY)) / 5.0
        WHEN DATE_DIFF(h.holiday_date, t.date, DAY) = 0
          THEN 0.6
        ELSE 0.0
      END
    ), 0.0) AS pre_holiday_ramp,
    COALESCE(MAX(
      CASE
        WHEN DATE_DIFF(t.date, h.holiday_date, DAY) = 1 THEN 1.0
        WHEN DATE_DIFF(t.date, h.holiday_date, DAY) = 2 THEN 0.5
        ELSE 0.0
      END
    ), 0.0) AS post_holiday_dip
  FROM with_temp t
  LEFT JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}holidays` h
    ON ABS(DATE_DIFF(t.date, h.holiday_date, DAY)) <= 5
  GROUP BY t.date
)
SELECT
  t.date,
  t.day_idx,
  t.split,
  t.temp_f,
  ROUND(
    1200.0
    + 0.22 * t.day_idx
    + CASE t.dow
        WHEN 1 THEN -95.0
        WHEN 2 THEN  25.0
        WHEN 3 THEN  45.0
        WHEN 4 THEN  55.0
        WHEN 5 THEN  65.0
        WHEN 6 THEN  85.0
        WHEN 7 THEN -35.0
      END
    + 48.0 * SIN(2.0 * ACOS(-1) * t.doy / 365.25)
    - 32.0 * COS(2.0 * ACOS(-1) * t.doy / 365.25)
    + 20.0 * SIN(4.0 * ACOS(-1) * t.doy / 365.25)
    + 14.0 * COS(4.0 * ACOS(-1) * t.doy / 365.25)
    + 12.0 * GREATEST(0.0, 65.0 - t.temp_f)
    + 14.5 * GREATEST(0.0, t.temp_f - 65.0)
    + 185.0 * h.pre_holiday_ramp
    - 125.0 * h.post_holiday_dip
    + 26.0 * t.dem_z,
    2
  ) AS demand_mwh
FROM with_temp t
JOIN hol h USING (date)
ORDER BY t.date
""").result()

# Reusable SQL feature view for both training and future-horizon forecasting
client.query(f"""
CREATE OR REPLACE VIEW `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features` AS
WITH hol AS (
  SELECT
    d.date,
    COALESCE(MAX(
      CASE
        WHEN DATE_DIFF(h.holiday_date, d.date, DAY) BETWEEN 1 AND 5
          THEN (6.0 - DATE_DIFF(h.holiday_date, d.date, DAY)) / 5.0
        WHEN DATE_DIFF(h.holiday_date, d.date, DAY) = 0
          THEN 0.6
        ELSE 0.0
      END
    ), 0.0) AS pre_holiday_ramp,
    COALESCE(MAX(
      CASE
        WHEN DATE_DIFF(d.date, h.holiday_date, DAY) = 1 THEN 1.0
        WHEN DATE_DIFF(d.date, h.holiday_date, DAY) = 2 THEN 0.5
        ELSE 0.0
      END
    ), 0.0) AS post_holiday_dip
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}demand` d
  LEFT JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}holidays` h
    ON ABS(DATE_DIFF(d.date, h.holiday_date, DAY)) <= 5
  GROUP BY d.date
)
SELECT
  d.date,
  d.day_idx,
  d.split,
  d.temp_f,
  d.demand_mwh,
  h.pre_holiday_ramp,
  h.post_holiday_dip,
  SIN(2.0 * ACOS(-1) * EXTRACT(DAYOFYEAR FROM d.date) / 365.25) AS sin_annual_1,
  COS(2.0 * ACOS(-1) * EXTRACT(DAYOFYEAR FROM d.date) / 365.25) AS cos_annual_1,
  SIN(4.0 * ACOS(-1) * EXTRACT(DAYOFYEAR FROM d.date) / 365.25) AS sin_annual_2,
  COS(4.0 * ACOS(-1) * EXTRACT(DAYOFYEAR FROM d.date) / 365.25) AS cos_annual_2,
  GREATEST(0.0, 65.0 - d.temp_f) AS hdd,
  GREATEST(0.0, d.temp_f - 65.0) AS cdd
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}demand` d
JOIN hol h USING (date)
""").result()

split_summary = client.query(f"""
SELECT
  split,
  COUNT(*) AS n_days,
  MIN(date) AS start_date,
  MAX(date) AS end_date,
  ROUND(AVG(demand_mwh), 1) AS avg_mwh,
  ROUND(MIN(temp_f), 1) AS min_temp_f,
  ROUND(MAX(temp_f), 1) AS max_temp_f,
  ROUND(AVG(hdd), 1) AS avg_hdd,
  ROUND(AVG(cdd), 1) AS avg_cdd,
  COUNTIF(pre_holiday_ramp > 0) AS ramp_days,
  COUNTIF(post_holiday_dip > 0) AS dip_days
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features`
GROUP BY split
ORDER BY start_date
""").to_dataframe()

holiday_window = client.query(f"""
SELECT
  date,
  temp_f,
  ROUND(hdd, 1) AS hdd,
  ROUND(cdd, 1) AS cdd,
  pre_holiday_ramp,
  post_holiday_dip,
  demand_mwh
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features`
WHERE date BETWEEN DATE('2025-11-21') AND DATE('2025-11-30')
ORDER BY date
""").to_dataframe()

print('Demand panel summary (758 total daily observations):')
display(split_summary)
print('\nSample holdout rows across the Thanksgiving 2025 holiday ramp and dip:')
display(holiday_window)
```

### Train `ARIMA_PLUS` vs. `ARIMA_PLUS_XREG` and audit regressor weights

Now we train both models on the identical `730`-day `TRAIN` window (`2023-11-11` through `2025-11-09`) with `horizon = 28`:

- **`ARIMA_PLUS`** sees only `date` and `demand_mwh`.
- **`ARIMA_PLUS_XREG`** reads all eight engineered SQL regressors from `workflow_tsf_features` (`pre_holiday_ramp`, `post_holiday_dip`, four annual Fourier harmonics, `hdd`, and `cdd`). At forecast time, `ARIMA_PLUS_XREG` requires the mandatory third argument to `ML.FORECAST` supplying future covariate values across the `28`-day holdout.

We materialize each model's holdout predictions into tables (`workflow_tsf_step1_ap_eval` and `workflow_tsf_step1_xreg_eval`) so we can compute Weighted Absolute Percentage Error (`WAPE`), Mean Absolute Error (`MAE`), and Root Mean Squared Error (`RMSE`) in SQL, confirm exact parity with model-free `ML.METRICS` using the recommended `TABLE` form, and inspect `ML.ARIMA_COEFFICIENTS` to verify that every regressor carries an economically sensible sign.

```python
# 1. Univariate baseline: ARIMA_PLUS
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}ap_daily`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'date',
  time_series_data_col = 'demand_mwh',
  data_frequency = 'DAILY',
  horizon = {HORIZON}
) AS
SELECT date, demand_mwh
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features`
WHERE split = 'TRAIN'
""", job_config=NO_CACHE).result()

# 2. Multivariate model: ARIMA_PLUS_XREG with deterministic SQL regressors
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}xreg_daily`
OPTIONS(
  model_type = 'ARIMA_PLUS_XREG',
  time_series_timestamp_col = 'date',
  time_series_data_col = 'demand_mwh',
  data_frequency = 'DAILY',
  horizon = {HORIZON}
) AS
SELECT
  date,
  demand_mwh,
  pre_holiday_ramp,
  post_holiday_dip,
  sin_annual_1,
  cos_annual_1,
  sin_annual_2,
  cos_annual_2,
  hdd,
  cdd
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features`
WHERE split = 'TRAIN'
""", job_config=NO_CACHE).result()

# Materialize holdout predictions (TABLE form ensures deterministic ML.METRICS scoring)
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}step1_ap_eval` AS
SELECT
  DATE(fc.forecast_timestamp) AS date,
  f.demand_mwh AS y_true,
  fc.forecast_value AS y_hat
FROM ML.FORECAST(
  MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}ap_daily`,
  STRUCT({HORIZON} AS horizon, 0.80 AS confidence_level)
) fc
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features` f
  ON f.date = DATE(fc.forecast_timestamp)
""", job_config=NO_CACHE).result()

client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}step1_xreg_eval` AS
SELECT
  DATE(fc.forecast_timestamp) AS date,
  f.demand_mwh AS y_true,
  fc.forecast_value AS y_hat
FROM ML.FORECAST(
  MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}xreg_daily`,
  STRUCT({HORIZON} AS horizon, 0.80 AS confidence_level),
  (
    SELECT
      date,
      pre_holiday_ramp,
      post_holiday_dip,
      sin_annual_1,
      cos_annual_1,
      sin_annual_2,
      cos_annual_2,
      hdd,
      cdd
    FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features`
    WHERE split = 'HOLDOUT'
  )
) fc
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}features` f
  ON f.date = DATE(fc.forecast_timestamp)
""", job_config=NO_CACHE).result()

step1_scores = client.query(f"""
WITH combined AS (
  SELECT 'ARIMA_PLUS' AS model_name, date, y_true, y_hat
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}step1_ap_eval`
  UNION ALL
  SELECT 'ARIMA_PLUS_XREG' AS model_name, date, y_true, y_hat
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}step1_xreg_eval`
)
SELECT
  model_name,
  COUNT(*) AS holdout_days,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - y_hat)), SUM(ABS(y_true))), 2) AS wape_pct,
  ROUND(AVG(ABS(y_true - y_hat)), 2) AS mae_mwh,
  ROUND(SQRT(AVG(POW(y_true - y_hat, 2))), 2) AS rmse_mwh,
  ROUND(100.0 * SAFE_DIVIDE(SUM(y_hat - y_true), SUM(ABS(y_true))), 2) AS bias_pct
FROM combined
GROUP BY model_name
ORDER BY wape_pct DESC
""", job_config=NO_CACHE).to_dataframe()

step1_ml_metrics = client.query(f"""
SELECT
  'ARIMA_PLUS' AS model_name,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(SQRT(mean_squared_error), 2) AS rmse,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}step1_ap_eval`,
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)
UNION ALL
SELECT
  'ARIMA_PLUS_XREG' AS model_name,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(SQRT(mean_squared_error), 2) AS rmse,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}step1_xreg_eval`,
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)
""", job_config=NO_CACHE).to_dataframe()

xreg_coefs = client.query(f"""
SELECT
  processed_input AS regressor,
  ROUND(weight, 4) AS estimated_weight,
  CASE processed_input
    WHEN 'hdd' THEN '+12.0 (heating load)'
    WHEN 'cdd' THEN '+14.5 (cooling load)'
    WHEN 'pre_holiday_ramp' THEN '+185.0 (5-day build-up)'
    WHEN 'post_holiday_dip' THEN '-125.0 (2-day cool-down)'
    WHEN 'sin_annual_1' THEN '+48.0 (annual harmonic)'
    WHEN 'cos_annual_1' THEN '-32.0 (annual harmonic)'
    WHEN 'sin_annual_2' THEN '+20.0 (semi-annual harmonic)'
    WHEN 'cos_annual_2' THEN '+14.0 (semi-annual harmonic)'
    ELSE 'Baseline offset'
  END AS true_driver_reference
FROM ML.ARIMA_COEFFICIENTS(MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}xreg_daily`)
WHERE processed_input IS NOT NULL
ORDER BY ABS(weight) DESC
""", job_config=NO_CACHE).to_dataframe()

print('Step 1 — 28-day holdout accuracy (SQL scorecard):')
display(step1_scores)
print('\nStep 1 — Model-free ML.METRICS verification (TABLE form):')
display(step1_ml_metrics)
print('\nStep 1 — ML.ARIMA_COEFFICIENTS linear regressor weights:')
display(xreg_coefs)
```

**Step 1 takeaway:** Adding the deterministic SQL feature view cuts 28-day holdout `WAPE` by more than `4.6x` — from `7.66%` (`MAE = 118.11` MWh, `RMSE = 174.94` MWh, `R² = -0.3621`) for plain `ARIMA_PLUS` down to **`1.66%`** (`MAE = 25.51` MWh, `RMSE = 32.24` MWh, `R² = 0.9537`) for `ARIMA_PLUS_XREG`, with exact `MAE` and `RMSE` parity confirmed by model-free `ML.METRICS`. In `ML.ARIMA_COEFFICIENTS`, every engineered driver recovers the right economic sign and magnitude: positive weights on `pre_holiday_ramp` (`+179.6452`), `cdd` (`+14.8370`), and `hdd` (`+11.7011`), a negative weight on `post_holiday_dip` (`-96.9159`), and clean recovery across all four annual Fourier harmonics.

---
## Step 2 — Temporal hierarchy reconciliation (`THieF`) in pure BigQuery SQL

Even when every forecast comes from the same demand table, planning teams operate on different clocks. Dispatch teams schedule daily (`k = 1`), regional planners allocate weekly (`k = 7`), and finance teams lock 4-week Sales and Operations Planning (`S&OP`) budgets (`k = 28`). Training three independent `ARIMA_PLUS` models — one at each cadence — creates an immediate reconciliation failure: the `28` daily forecasts do not sum to the `4` weekly forecasts, and the `4` weekly forecasts do not sum to the `4`-week forecast.

**Temporal Hierarchies for Forecasting (`THieF`)** (Athanasopoulos et al., 2017) fixes this incoherence while pooling signal across frequencies. High-frequency daily series preserve sharp day-of-week structure, while weekly and 4-week aggregations average out daily noise to track multi-week levels more smoothly.

### Why cutoff-aligned buckets matter

Calendar weeks (Monday–Sunday) and calendar months (`28` to `31` days) rarely align cleanly with an arbitrary forecast cutoff date, creating partial trailing buckets that bias coarse models. To prevent partial-bucket leakage:

1. Anchor every coarse bucket strictly backward from `train_end = 2025-11-09` so every `7`-day week and `28`-day block ends cleanly on the forecast cutoff.
2. Trim the oldest `T MOD 28` training rows (`730 MOD 28 = 2` days: `2023-11-11` and `2023-11-12`), leaving `728` aligned training days (`104` complete weeks = `26` complete 4-week blocks) and `28` aligned holdout days (`4` complete weeks = `1` complete 4-week block).

Below we build `workflow_tsf_thief_buckets`, train all three independent univariate `ARIMA_PLUS` models (`Daily`, `Weekly`, and `4-Week`), verify that `data_frequency = 'AUTO_FREQUENCY'` detects the exact 28-day cadence natively on the 4-week series, and measure the raw sum discrepancies across the `28`-day holdout.

```python
# Build cutoff-aligned non-overlapping buckets (trims oldest 730 MOD 28 = 2 days)
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_buckets` AS
WITH aligned AS (
  SELECT
    date,
    split,
    demand_mwh,
    DATE_DIFF(date, DATE('2025-11-09'), DAY) AS rel_day
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}demand`
  WHERE date >= DATE_SUB(DATE('2025-11-09'), INTERVAL 727 DAY)
)
SELECT
  date,
  split,
  demand_mwh,
  CAST(FLOOR((rel_day - 1) / 7) AS INT64) AS week_idx,
  CAST(FLOOR((rel_day - 1) / 28) AS INT64) AS block4w_idx
FROM aligned
ORDER BY date
""").result()

bucket_audit = client.query(f"""
SELECT
  split,
  COUNT(*) AS n_days,
  COUNT(DISTINCT week_idx) AS n_weeks,
  COUNT(DISTINCT block4w_idx) AS n_blocks_4w,
  MIN(date) AS min_date,
  MAX(date) AS max_date
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_buckets`
GROUP BY split
ORDER BY min_date
""").to_dataframe()

# Train 3 independent univariate ARIMA_PLUS models: Daily (k=1), Weekly (k=7), 4-Week (k=28)
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_daily`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'date',
  time_series_data_col = 'demand_mwh',
  data_frequency = 'DAILY',
  horizon = 28
) AS
SELECT date, demand_mwh
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_buckets`
WHERE split = 'TRAIN'
""", job_config=NO_CACHE).result()

client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_weekly`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'week_end',
  time_series_data_col = 'weekly_mwh',
  data_frequency = 'WEEKLY',
  horizon = 4
) AS
SELECT
  MAX(date) AS week_end,
  SUM(demand_mwh) AS weekly_mwh
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_buckets`
WHERE split = 'TRAIN'
GROUP BY week_idx
""", job_config=NO_CACHE).result()

# AUTO_FREQUENCY natively detects exact 28-day spacing on cutoff-aligned 4-week blocks
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_4w`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'block_end',
  time_series_data_col = 'block4w_mwh',
  data_frequency = 'AUTO_FREQUENCY',
  horizon = 1
) AS
SELECT
  MAX(date) AS block_end,
  SUM(demand_mwh) AS block4w_mwh
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_buckets`
WHERE split = 'TRAIN'
GROUP BY block4w_idx
""", job_config=NO_CACHE).result()

# Join all three raw independent forecasts onto the 28 aligned holdout days
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_raw` AS
WITH daily_fc AS (
  SELECT
    DATE(forecast_timestamp) AS date,
    forecast_value AS d_hat
  FROM ML.FORECAST(MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_daily`, STRUCT(28 AS horizon))
),
weekly_fc AS (
  SELECT
    ROW_NUMBER() OVER (ORDER BY forecast_timestamp) - 1 AS week_idx,
    DATE(forecast_timestamp) AS week_end,
    forecast_value AS w_hat
  FROM ML.FORECAST(MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_weekly`, STRUCT(4 AS horizon))
),
block4w_fc AS (
  SELECT
    0 AS block4w_idx,
    DATE(forecast_timestamp) AS block_end,
    forecast_value AS m_hat
  FROM ML.FORECAST(MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_4w`, STRUCT(1 AS horizon))
)
SELECT
  b.date,
  b.week_idx,
  b.block4w_idx,
  b.demand_mwh AS y_true,
  d.d_hat,
  w.week_end,
  w.w_hat,
  m.block_end,
  m.m_hat
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_buckets` b
JOIN daily_fc d USING (date)
JOIN weekly_fc w USING (week_idx)
JOIN block4w_fc m USING (block4w_idx)
WHERE b.split = 'HOLDOUT'
ORDER BY b.date
""", job_config=NO_CACHE).result()

raw_discrepancy = client.query(f"""
WITH weekly_check AS (
  SELECT
    CONCAT('Week ', CAST(week_idx + 1 AS STRING)) AS bucket,
    week_idx AS sort_key,
    ROUND(SUM(y_true), 2) AS actual_mwh,
    ROUND(SUM(d_hat), 2) AS sum_daily_mwh,
    ROUND(ANY_VALUE(w_hat), 2) AS weekly_model_mwh,
    ROUND(ABS(SUM(d_hat) - ANY_VALUE(w_hat)), 2) AS raw_discrepancy_mwh
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_raw`
  GROUP BY week_idx
),
total_check AS (
  SELECT
    '4-Week Total' AS bucket,
    99 AS sort_key,
    ROUND(SUM(y_true), 2) AS actual_mwh,
    ROUND(SUM(d_hat), 2) AS sum_daily_mwh,
    ROUND(SUM(w_hat) / 7.0, 2) AS weekly_model_mwh,
    ROUND(ABS(SUM(w_hat) / 7.0 - ANY_VALUE(m_hat)), 2) AS raw_discrepancy_mwh
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_raw`
)
SELECT bucket, actual_mwh, sum_daily_mwh, weekly_model_mwh, raw_discrepancy_mwh
FROM (
  SELECT * FROM weekly_check
  UNION ALL
  SELECT * FROM total_check
)
ORDER BY sort_key
""", job_config=NO_CACHE).to_dataframe()

m_4w_check = client.query(f"""
SELECT
  ANY_VALUE(block_end) AS inferred_4w_end_date,
  ROUND(SUM(y_true), 2) AS actual_4w_mwh,
  ROUND(SUM(d_hat), 2) AS sum_28_daily_mwh,
  ROUND(SUM(w_hat) / 7.0, 2) AS sum_4_weekly_mwh,
  ROUND(ANY_VALUE(m_hat), 2) AS direct_4w_model_mwh,
  ROUND(ABS(SUM(d_hat) - SUM(w_hat) / 7.0), 2) AS daily_vs_weekly_gap_mwh,
  ROUND(ABS(SUM(w_hat) / 7.0 - ANY_VALUE(m_hat)), 2) AS weekly_vs_4w_gap_mwh
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_raw`
""", job_config=NO_CACHE).to_dataframe()

print('Cutoff-aligned THieF bucket counts (2 oldest raw days trimmed so 728 = 26 x 28):')
display(bucket_audit)
print('\n4-week total cadence disagreement (note AUTO_FREQUENCY lands on exact 2025-12-07):')
display(m_4w_check)
print('\nRaw weekly and 4-week parent-child discrepancies before reconciliation:')
display(raw_discrepancy)
```

### Exact closed-form Structural Weighted Least Squares (`wls_struct`) in SQL

For any hierarchy with summing matrix $S$, Weighted Least Squares (`WLS`) reconciliation solves $\tilde{y} = S (S^\top W^{-1} S)^{-1} S^\top W^{-1} \hat{y}$. Under **Athanasopoulos et al. (2017) Structural Scaling (`wls_struct`)**, each node's diagonal weight equals the number of bottom-level days aggregated into it: $W = \text{diag}(28, 7, 7, 7, 7, 1, \dots, 1)$.

Because the `(1, 7, 28)` temporal hierarchy is a balanced nested tree, $(S^\top W^{-1} S)^{-1}$ decomposes into three orthogonal projections with closed-form eigenvalues (`1/3`, `1/2`, and `1`). That means BigQuery SQL computes the **exact** `wls_struct` matrix projection in three algebraic lines using only `SUM() OVER (PARTITION BY week_idx)` and `SUM() OVER ()` — zero linear algebra libraries required:

1. **Reconciled 4-week total:** $\tilde{M} = \frac{1}{3}\left(\hat{M} + \sum_{w=1}^{4}\hat{W}_w + \sum_{w,t}\hat{d}_{w,t}\right)$
2. **Reconciled weekly totals:** $\tilde{W}_w = \frac{1}{2}\left(\hat{W}_w + \sum_{t=1}^{7}\hat{d}_{w,t}\right) + \frac{1}{4}\left(\tilde{M} - \frac{1}{2}\left(\sum_{w=1}^{4}\hat{W}_w + \sum_{w,t}\hat{d}_{w,t}\right)\right)$
3. **Reconciled daily values:** $\tilde{d}_{w,t} = \hat{d}_{w,t} + \frac{1}{7}\left(\tilde{W}_w - \sum_{t=1}^{7}\hat{d}_{w,t}\right)$

Below we materialize the SQL-reconciled table `workflow_tsf_thief_reconciled`, prove `< 1e-10` numerical identity against explicit matrix inversion `S @ inv(S.T @ W^-1 @ S) @ S.T @ W^-1 @ y_hat` in NumPy, confirm `< 1e-6` temporal coherence across all three cadences, and compare holdout `WAPE` and `MAE` before versus after reconciliation.

```python
# Closed-form Athanasopoulos et al. (2017) Structural WLS reconciliation in pure BigQuery SQL
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_reconciled` AS
WITH week_sums AS (
  SELECT
    date,
    week_idx,
    block4w_idx,
    y_true,
    d_hat,
    w_hat,
    m_hat,
    SUM(d_hat) OVER (PARTITION BY week_idx) AS d_week_sum
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_raw`
),
totals AS (
  SELECT
    *,
    SUM(d_hat) OVER () AS d_total_sum,
    SUM(w_hat) OVER () / 7.0 AS w_total_sum
  FROM week_sums
),
reconciled_top_mid AS (
  SELECT
    *,
    (m_hat + w_total_sum + d_total_sum) / 3.0 AS m_tilde,
    0.5 * (w_hat + d_week_sum)
      + 0.25 * (
          ((m_hat + w_total_sum + d_total_sum) / 3.0)
          - 0.5 * (w_total_sum + d_total_sum)
        ) AS w_tilde
  FROM totals
)
SELECT
  date,
  week_idx,
  block4w_idx,
  y_true,
  d_hat,
  w_hat,
  m_hat,
  m_tilde,
  w_tilde,
  d_hat + (w_tilde - d_week_sum) / 7.0 AS d_tilde
FROM reconciled_top_mid
ORDER BY date
""", job_config=NO_CACHE).result()

thief_df = client.query(
    f"SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_reconciled` ORDER BY date",
    job_config=NO_CACHE,
).to_dataframe()

# Compact NumPy sanity check: explicit matrix projection S @ inv(S.T @ W^-1 @ S) @ S.T @ W^-1 @ y_hat
S = np.zeros((33, 28), dtype=np.float64)
S[0, :] = 1.0
for w in range(4):
    S[1 + w, w * 7 : (w + 1) * 7] = 1.0
S[5:, :] = np.eye(28, dtype=np.float64)
W_inv = np.diag([1.0 / 28.0] + [1.0 / 7.0] * 4 + [1.0] * 28)

m_hat_val = float(thief_df['m_hat'].iloc[0])
w_hat_vec = thief_df.groupby('week_idx')['w_hat'].first().to_numpy(dtype=np.float64)
d_hat_vec = thief_df['d_hat'].to_numpy(dtype=np.float64)
y_hat_vec = np.concatenate([[m_hat_val], w_hat_vec, d_hat_vec])

y_tilde_matrix = S @ np.linalg.inv(S.T @ W_inv @ S) @ S.T @ W_inv @ y_hat_vec
y_tilde_sql = np.concatenate([
    [float(thief_df['m_tilde'].iloc[0])],
    thief_df.groupby('week_idx')['w_tilde'].first().to_numpy(dtype=np.float64),
    thief_df['d_tilde'].to_numpy(dtype=np.float64),
])

max_matrix_parity_err = float(np.max(np.abs(y_tilde_matrix - y_tilde_sql)))
max_week_coherence_err = float(
    np.max(np.abs(thief_df.groupby('week_idx')['d_tilde'].sum().to_numpy() - thief_df.groupby('week_idx')['w_tilde'].first().to_numpy()))
)
total_coherence_err = float(
    abs(thief_df.groupby('week_idx')['w_tilde'].first().sum() - thief_df['m_tilde'].iloc[0])
)
assert max_matrix_parity_err < 1e-10, f'Matrix parity failed: {max_matrix_parity_err}'
assert max_week_coherence_err < 1e-6 and total_coherence_err < 1e-6, 'Coherence failed'

print(f'Exact SQL vs. matrix projection max abs diff: {max_matrix_parity_err:.2e} (< 1e-10 PASS)')
print(f'Max Daily-to-Weekly coherence error after THieF:  {max_week_coherence_err:.2e} MWh (< 1e-6 PASS)')
print(f'Weekly-to-4-Week coherence error after THieF:     {total_coherence_err:.2e} MWh (< 1e-6 PASS)')

# Holdout WAPE and MAE comparison across all 3 temporal cadences
thief_metrics = client.query(f"""
WITH daily_lvl AS (
  SELECT
    'Daily (k=1)' AS cadence,
    1 AS sort_order,
    COUNT(*) AS n_buckets,
    ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - d_hat)), SUM(y_true)), 2) AS raw_wape_pct,
    ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_true - d_tilde)), SUM(y_true)), 2) AS thief_wape_pct,
    ROUND(AVG(ABS(y_true - d_hat)), 2) AS raw_mae_mwh,
    ROUND(AVG(ABS(y_true - d_tilde)), 2) AS thief_mae_mwh
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_reconciled`
),
weekly_agg AS (
  SELECT
    week_idx,
    SUM(y_true) AS y_w,
    ANY_VALUE(w_hat) AS w_hat,
    ANY_VALUE(w_tilde) AS w_tilde
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_reconciled`
  GROUP BY week_idx
),
weekly_lvl AS (
  SELECT
    'Weekly (k=7)' AS cadence,
    2 AS sort_order,
    COUNT(*) AS n_buckets,
    ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_w - w_hat)), SUM(y_w)), 2) AS raw_wape_pct,
    ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(y_w - w_tilde)), SUM(y_w)), 2) AS thief_wape_pct,
    ROUND(AVG(ABS(y_w - w_hat)), 2) AS raw_mae_mwh,
    ROUND(AVG(ABS(y_w - w_tilde)), 2) AS thief_mae_mwh
  FROM weekly_agg
),
block_lvl AS (
  SELECT
    '4-Week (k=28)' AS cadence,
    3 AS sort_order,
    1 AS n_buckets,
    ROUND(100.0 * SAFE_DIVIDE(ABS(SUM(y_true) - ANY_VALUE(m_hat)), SUM(y_true)), 2) AS raw_wape_pct,
    ROUND(100.0 * SAFE_DIVIDE(ABS(SUM(y_true) - ANY_VALUE(m_tilde)), SUM(y_true)), 2) AS thief_wape_pct,
    ROUND(ABS(SUM(y_true) - ANY_VALUE(m_hat)), 2) AS raw_mae_mwh,
    ROUND(ABS(SUM(y_true) - ANY_VALUE(m_tilde)), 2) AS thief_mae_mwh
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}thief_reconciled`
)
SELECT
  cadence,
  n_buckets,
  raw_wape_pct,
  thief_wape_pct,
  ROUND(thief_wape_pct - raw_wape_pct, 2) AS wape_delta_pts,
  raw_mae_mwh,
  thief_mae_mwh
FROM (
  SELECT * FROM daily_lvl
  UNION ALL SELECT * FROM weekly_lvl
  UNION ALL SELECT * FROM block_lvl
)
ORDER BY sort_order
""", job_config=NO_CACHE).to_dataframe()

print('\nStep 2 — Holdout accuracy before vs. after THieF Structural WLS reconciliation:')
display(thief_metrics)
```

```python
# Chart 1: THieF cross-cadence discrepancy elimination (left) and WAPE by cadence (right)
fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.5, 4.8), dpi=130)

# Left panel: Parent-child sum discrepancy before vs. after THieF across 4 weeks + 4-week total
wk_grp = thief_df.groupby('week_idx').agg(
    d_raw=('d_hat', 'sum'),
    w_raw=('w_hat', 'first'),
    d_rec=('d_tilde', 'sum'),
    w_rec=('w_tilde', 'first'),
).reset_index()

buckets = [f'Week {i + 1}' for i in range(4)] + ['4-Week\nTotal']
raw_gaps = [abs(r.d_raw - r.w_raw) for r in wk_grp.itertuples()] + [
    abs(wk_grp['w_raw'].sum() - float(thief_df['m_hat'].iloc[0]))
]
rec_gaps = [abs(r.d_rec - r.w_rec) for r in wk_grp.itertuples()] + [
    abs(wk_grp['w_rec'].sum() - float(thief_df['m_tilde'].iloc[0]))
]

x1 = np.arange(len(buckets))
width = 0.36
bars_raw = ax1.bar(x1 - width / 2, raw_gaps, width, label='Before (Raw Independent)', color='#EA4335', alpha=0.88)
bars_rec = ax1.bar(x1 + width / 2, rec_gaps, width, label='After (THieF WLS)', color='#34A853', alpha=0.92)

y1_max = max(raw_gaps) * 1.25
ax1.set_ylim(0, y1_max)
for bar, val in zip(bars_raw, raw_gaps):
    ax1.text(bar.get_x() + bar.get_width() / 2, val + y1_max * 0.02, f'{val:,.0f}', ha='center', va='bottom', fontsize=9, fontweight='bold', color='#A50E0E')
for bar in bars_rec:
    ax1.text(bar.get_x() + bar.get_width() / 2, y1_max * 0.02, '0.0', ha='center', va='bottom', fontsize=9, fontweight='bold', color='#0D652D')

ax1.set_xticks(x1)
ax1.set_xticklabels(buckets)
ax1.set_ylabel('Absolute Parent-Child Discrepancy (MWh)')
ax1.set_title('Temporal Sum Discrepancy Before vs. After THieF WLS', fontsize=11, fontweight='bold', pad=10)
ax1.legend(loc='upper left', frameon=True, facecolor='white', edgecolor='#E0E0E0')

# Right panel: Holdout WAPE (%) before vs. after THieF across Daily, Weekly, and 4-Week cadences
cadences = thief_metrics['cadence'].tolist()
raw_wape = thief_metrics['raw_wape_pct'].to_numpy(dtype=float)
rec_wape = thief_metrics['thief_wape_pct'].to_numpy(dtype=float)

x2 = np.arange(len(cadences))
b2_raw = ax2.bar(x2 - width / 2, raw_wape, width, label='Before (Raw Independent)', color='#9AA0A6', alpha=0.9)
b2_rec = ax2.bar(x2 + width / 2, rec_wape, width, label='After (THieF WLS)', color='#4285F4', alpha=0.92)

y2_max = max(raw_wape.max(), rec_wape.max()) * 1.25
ax2.set_ylim(0, y2_max)
for bar, val in zip(b2_raw, raw_wape):
    ax2.text(bar.get_x() + bar.get_width() / 2, val + y2_max * 0.02, f'{val:.2f}%', ha='center', va='bottom', fontsize=9, color='#3C4043')
for bar, val in zip(b2_rec, rec_wape):
    ax2.text(bar.get_x() + bar.get_width() / 2, val + y2_max * 0.02, f'{val:.2f}%', ha='center', va='bottom', fontsize=9, fontweight='bold', color='#174EA6')

ax2.set_xticks(x2)
ax2.set_xticklabels(cadences)
ax2.set_ylabel('Holdout WAPE (%)')
ax2.set_title('Holdout WAPE Across Cadences Before vs. After THieF', fontsize=11, fontweight='bold', pad=10)
ax2.legend(loc='upper right', frameon=True, facecolor='white', edgecolor='#E0E0E0')

fig.tight_layout(pad=2.0)
plt.show()
```

**Step 2 takeaway:** Before reconciliation, the three independent `ARIMA_PLUS` models disagree sharply across planning cadences — weekly parent-child gaps run from `288.44` MWh (`Week 1`) up to `1,230.70` MWh (`Week 4`), and the 4-week totals diverge by `3,009.02` MWh between `SUM(Daily)` (`40,235.93` MWh) and `SUM(Weekly)` (`43,244.94` MWh) and by `1,848.97` MWh between `SUM(Weekly)` and the direct 4-week model (`41,395.97` MWh). Pure-SQL `THieF WLS` matches explicit NumPy matrix projection to **`3.64e-11`** (`< 1e-10`) and reduces cross-cadence discrepancy to `1.82e-12` MWh (Daily-to-Weekly) and `7.28e-12` MWh (Weekly-to-4-Week). Pooling signal across frequencies lowers holdout `WAPE` on both **Daily (`7.66%` to `6.93%`, `MAE` `118.08` to `106.85` MWh)** and **4-Week (`4.07%` to `3.54%`, `MAE` `1,756.54` to `1,526.90` MWh)**, trading a modest `0.36` percentage points on the intermediate **Weekly** level (`5.25%` to `5.61%`) in exchange for exact additive `S&OP` alignment.

---
## Step 3 — Compositional market-share forecasting (`CLR` transform and softmax closure)

Market shares, channel mixes, and portfolio weights live on a **simplex**: every component must stay strictly between `0%` and `100%`, and the components must sum to exactly `100.0%` on every forecast date. Forecasting each channel independently with `ARIMA_PLUS` violates both rules at once:

- **Sum drift (`SUM != 100%`):** Independent channel trends and seasonal components do not offset one another, so the daily total wanders above or below `100%`.
- **Negative-share boundary violations (`< 0%`):** A channel that has declined steadily toward `1–3%` gets extrapolated linearly below zero. Adding `forecast_limit_lower_bound = 0` clips negative predictions (and disables `ML.EXPLAIN_FORECAST`), yet still fails to keep daily channel totals at `100%`.

**Aitchison's Centered Log-Ratio (`CLR`) transform** solves both problems cleanly in SQL. Mapping daily shares into log-ratio space transforms the bounded simplex into unconstrained real numbers (`-infinity` to `+infinity`) where `ARIMA_PLUS` can fit trends and weekly oscillations freely. Closing the forecasted log-ratios back through a **softmax** guarantees exact `100.000000%` daily totals and strict `(0, 100)` bounds on every channel.

First we generate `workflow_tsf_shares` — a deterministic `4`-channel daily panel (`Direct`, `Search`, `Partner`, and `Social`) across `448` days (`420` training days `2024-09-16` through `2025-11-09` plus a `28`-day holdout `2025-11-10` through `2025-12-07`, `1,792` rows total). `Direct` grows with weekly oscillations while `Social` declines smoothly toward `~1%`.

```python
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}shares` AS
WITH cal AS (
  SELECT
    date,
    DATE_DIFF(date, DATE('2024-09-16'), DAY) AS day_idx,
    DATE_DIFF(date, DATE('2024-09-16'), DAY) / 447.0 AS t,
    IF(date <= DATE('2025-11-09'), 'TRAIN', 'HOLDOUT') AS split
  FROM UNNEST(GENERATE_DATE_ARRAY(DATE('2024-09-16'), DATE('2025-12-07'))) AS date
),
channels AS (
  SELECT channel
  FROM UNNEST(['Direct', 'Search', 'Partner', 'Social']) AS channel
),
latent AS (
  SELECT
    c.date,
    c.day_idx,
    c.split,
    ch.channel,
    CASE ch.channel
      WHEN 'Direct'  THEN  0.00 + 0.85 * c.t + 0.45 * POW(c.t, 2) + 0.16 * SIN(2.0 * ACOS(-1) * c.day_idx / 7.0) + 0.08 * COS(2.0 * ACOS(-1) * c.day_idx / 365.25)
      WHEN 'Search'  THEN  0.22 + 0.05 * c.t - 0.14 * SIN(2.0 * ACOS(-1) * c.day_idx / 7.0) + 0.10 * SIN(2.0 * ACOS(-1) * c.day_idx / 365.25)
      WHEN 'Partner' THEN -0.45 - 0.05 * c.t + 0.12 * COS(2.0 * ACOS(-1) * c.day_idx / 28.0)
      WHEN 'Social'  THEN  0.20 - 0.40 * c.t - 2.95 * POW(c.t, 2) + 0.10 * SIN(2.0 * ACOS(-1) * c.day_idx / 7.0)
    END
    + 0.03 * (
        SQRT(-2.0 * LN(GREATEST(1e-6, (ABS(MOD(FARM_FINGERPRINT(CONCAT('s1_', ch.channel, '_', CAST(c.date AS STRING))), 1000000)) + 1) / 1000001.0)))
        * COS(2.0 * ACOS(-1) * (ABS(MOD(FARM_FINGERPRINT(CONCAT('s2_', ch.channel, '_', CAST(c.date AS STRING))), 1000000)) / 1000000.0))
      ) AS eta
  FROM cal c
  CROSS JOIN channels ch
)
SELECT
  date,
  day_idx,
  split,
  channel,
  100.0 * EXP(eta) / SUM(EXP(eta)) OVER (PARTITION BY date) AS share_pct
FROM latent
ORDER BY date, channel
""").result()

share_profile = client.query(f"""
SELECT
  channel,
  COUNTIF(split = 'TRAIN') AS train_days,
  COUNTIF(split = 'HOLDOUT') AS holdout_days,
  ROUND(MIN(IF(split = 'TRAIN', share_pct, NULL)), 2) AS train_min_pct,
  ROUND(MAX(IF(split = 'TRAIN', share_pct, NULL)), 2) AS train_max_pct,
  ROUND(AVG(IF(date BETWEEN DATE('2025-11-03') AND DATE('2025-11-09'), share_pct, NULL)), 2) AS last_train_wk_pct,
  ROUND(AVG(IF(split = 'HOLDOUT', share_pct, NULL)), 2) AS holdout_avg_pct,
  ROUND(MIN(IF(split = 'HOLDOUT', share_pct, NULL)), 2) AS holdout_min_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}shares`
GROUP BY channel
ORDER BY holdout_avg_pct DESC
""").to_dataframe()

sum_invariant = client.query(f"""
WITH daily_tot AS (
  SELECT date, SUM(share_pct) AS total_pct
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}shares`
  GROUP BY date
)
SELECT
  COUNT(*) AS total_days,
  ROUND(MIN(total_pct), 6) AS min_daily_sum_pct,
  ROUND(MAX(total_pct), 6) AS max_daily_sum_pct,
  ROUND(MAX(ABS(total_pct - 100.0)), 10) AS max_abs_dev_pct
FROM daily_tot
""").to_dataframe()

print('4-channel daily market-share panel summary (1,792 rows across 448 days):')
display(share_profile)
print('\nExact 100.0% daily simplex invariant check on historical and holdout actuals:')
display(sum_invariant)
```

### Compare `Raw Independent` vs. `CLR Softmax` in BigQuery ML

Both workflows fit a single multi-series `ARIMA_PLUS` model (`time_series_id_col = 'channel'`, `horizon = 28`) on the `420`-day training window:

1. **`Raw Independent`** trains directly on `share_pct` and reads `ML.FORECAST` outputs unmodified.
2. **`CLR Softmax`** applies two pure-SQL window functions around the exact same `ARIMA_PLUS` call:
   - **Forward `CLR` transform (training):** `z_i = LN(GREATEST(share_pct, 1e-6)) - AVG(LN(GREATEST(share_pct, 1e-6))) OVER (PARTITION BY date)`
   - **Softmax closure (forecasting):** `share_hat_i = 100.0 * EXP(z_hat_i) / SUM(EXP(z_hat_i)) OVER (PARTITION BY forecast_date)`

Because softmax is shift-invariant ($\exp(\hat{z}_i - c) / \sum_j \exp(\hat{z}_j - c)$ cancels any common constant $c$), even if independent channel forecasts $\hat{z}_i$ drift slightly from zero sum in log-ratio space, the closed shares still add up to exactly `100.000000%` and remain strictly positive.

```python
# 1. Raw Independent multi-series ARIMA_PLUS
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_raw`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'date',
  time_series_data_col = 'share_pct',
  time_series_id_col = 'channel',
  data_frequency = 'DAILY',
  horizon = {HORIZON}
) AS
SELECT channel, date, share_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}shares`
WHERE split = 'TRAIN'
""", job_config=NO_CACHE).result()

# 2. CLR-transformed multi-series ARIMA_PLUS
client.query(f"""
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_clr`
OPTIONS(
  model_type = 'ARIMA_PLUS',
  time_series_timestamp_col = 'date',
  time_series_data_col = 'clr_z',
  time_series_id_col = 'channel',
  data_frequency = 'DAILY',
  horizon = {HORIZON}
) AS
SELECT
  channel,
  date,
  LN(GREATEST(share_pct, 1e-6))
    - AVG(LN(GREATEST(share_pct, 1e-6))) OVER (PARTITION BY date) AS clr_z
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}shares`
WHERE split = 'TRAIN'
""", job_config=NO_CACHE).result()

# Materialize holdout forecasts for both workflows
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval` AS
WITH raw_fc AS (
  SELECT
    'Raw Independent' AS method,
    channel,
    DATE(forecast_timestamp) AS date,
    forecast_value AS y_hat
  FROM ML.FORECAST(MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_raw`, STRUCT({HORIZON} AS horizon))
),
clr_fc AS (
  SELECT
    'CLR Softmax' AS method,
    channel,
    DATE(forecast_timestamp) AS date,
    100.0 * EXP(forecast_value)
      / SUM(EXP(forecast_value)) OVER (PARTITION BY DATE(forecast_timestamp)) AS y_hat
  FROM ML.FORECAST(MODEL `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_clr`, STRUCT({HORIZON} AS horizon))
),
both AS (
  SELECT * FROM raw_fc
  UNION ALL
  SELECT * FROM clr_fc
)
SELECT
  b.method,
  b.channel,
  b.date,
  s.share_pct AS y_true,
  b.y_hat
FROM both b
JOIN `{PROJECT_ID}.{DATASET_ID}.{PREFIX}shares` s
  USING (channel, date)
ORDER BY b.method, b.date, b.channel
""", job_config=NO_CACHE).result()

# Materialize single-method tables for model-free ML.METRICS verification
client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_raw_eval` AS
SELECT y_true, y_hat FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval`
WHERE method = 'Raw Independent'
""").result()

client.query(f"""
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_clr_eval` AS
SELECT y_true, y_hat FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval`
WHERE method = 'CLR Softmax'
""").result()

share_scorecard = client.query(f"""
WITH daily_sums AS (
  SELECT method, date, SUM(y_hat) AS daily_sum
  FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval`
  GROUP BY method, date
)
SELECT
  e.method,
  ROUND(100.0 * SAFE_DIVIDE(SUM(ABS(e.y_true - e.y_hat)), SUM(ABS(e.y_true))), 2) AS pooled_wape_pct,
  ROUND(AVG(ABS(e.y_true - e.y_hat)), 3) AS mae_pts,
  ROUND(SQRT(AVG(POW(e.y_true - e.y_hat, 2))), 3) AS rmse_pts,
  COUNTIF(e.y_hat < 0.0) AS negative_share_days,
  ROUND(MIN(e.y_hat), 3) AS min_forecast_pct,
  (SELECT ROUND(MAX(ABS(daily_sum - 100.0)), 6) FROM daily_sums d WHERE d.method = e.method) AS max_sum_drift_pts,
  (SELECT ROUND(MIN(daily_sum), 3) FROM daily_sums d WHERE d.method = e.method) AS min_daily_sum_pct,
  (SELECT ROUND(MAX(daily_sum), 3) FROM daily_sums d WHERE d.method = e.method) AS max_daily_sum_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval` e
GROUP BY e.method
ORDER BY pooled_wape_pct DESC
""", job_config=NO_CACHE).to_dataframe()

channel_breakdown = client.query(f"""
SELECT
  channel,
  ROUND(AVG(IF(method = 'Raw Independent', y_true, NULL)), 2) AS actual_avg_pct,
  ROUND(AVG(IF(method = 'Raw Independent', ABS(y_true - y_hat), NULL)), 3) AS raw_mae_pts,
  ROUND(AVG(IF(method = 'CLR Softmax', ABS(y_true - y_hat), NULL)), 3) AS clr_mae_pts,
  ROUND(MIN(IF(method = 'Raw Independent', y_hat, NULL)), 3) AS raw_min_pct,
  ROUND(MIN(IF(method = 'CLR Softmax', y_hat, NULL)), 3) AS clr_min_pct
FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval`
GROUP BY channel
ORDER BY actual_avg_pct DESC
""", job_config=NO_CACHE).to_dataframe()

share_ml_metrics = client.query(f"""
SELECT
  'Raw Independent' AS method,
  ROUND(mean_absolute_error, 4) AS mae,
  ROUND(SQRT(mean_squared_error), 4) AS rmse,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_raw_eval`,
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)
UNION ALL
SELECT
  'CLR Softmax' AS method,
  ROUND(mean_absolute_error, 4) AS mae,
  ROUND(SQRT(mean_squared_error), 4) AS rmse,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_clr_eval`,
  predicted_col => 'y_hat',
  actual_col => 'y_true',
  task_type => 'regression'
)
""", job_config=NO_CACHE).to_dataframe()

# Assert exact simplex properties for CLR Softmax
clr_row = share_scorecard.loc[share_scorecard['method'] == 'CLR Softmax'].iloc[0]
assert clr_row['negative_share_days'] == 0, 'CLR produced negative shares'
assert clr_row['max_sum_drift_pts'] == 0.0, f"CLR drifted: {clr_row['max_sum_drift_pts']}"

print('Step 3 — 28-day holdout market-share scorecard (112 channel-days per method):')
display(share_scorecard)
print('\nStep 3 — Per-channel holdout MAE and minimum forecast (highlighting declining Social):')
display(channel_breakdown)
print('\nStep 3 — Model-free ML.METRICS verification (TABLE form):')
display(share_ml_metrics)
```

```python
# Chart 2: CLR softmax-closed stacked shares vs. actuals (left) and daily total-sum drift (right)
import matplotlib.dates as mdates

share_eval_df = client.query(
    f"SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.{PREFIX}share_eval` ORDER BY method, date, channel",
    job_config=NO_CACHE,
).to_dataframe()
share_eval_df['date'] = pd.to_datetime(share_eval_df['date'])

clr_piv = share_eval_df[share_eval_df['method'] == 'CLR Softmax'].pivot(
    index='date', columns='channel', values='y_hat'
)[['Direct', 'Search', 'Partner', 'Social']]

act_piv = share_eval_df[share_eval_df['method'] == 'CLR Softmax'].pivot(
    index='date', columns='channel', values='y_true'
)[['Direct', 'Search', 'Partner', 'Social']]

daily_sum_piv = share_eval_df.groupby(['date', 'method'])['y_hat'].sum().unstack('method')
raw_social = share_eval_df[(share_eval_df['method'] == 'Raw Independent') & (share_eval_df['channel'] == 'Social')]
raw_neg_cnt = int((raw_social['y_hat'] < 0).sum())
raw_social_min = float(raw_social['y_hat'].min())
raw_sum_max = float(daily_sum_piv['Raw Independent'].max())

fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.8, 5.0), dpi=130)
date_ticks = clr_piv.index[::5]
date_fmt = mdates.DateFormatter('%b %d')

# Left panel: CLR Softmax stacked 4-channel share forecast vs. actual cumulative boundaries
colors = ['#4285F4', '#34A853', '#FBBC04', '#EA4335']
ax1.stackplot(
    clr_piv.index,
    [clr_piv[c].to_numpy() for c in clr_piv.columns],
    labels=[f'{c} (CLR)' for c in clr_piv.columns],
    colors=colors,
    alpha=0.78,
)

# Overlay actual cumulative share boundaries as crisp dashed lines
act_cum = act_piv.cumsum(axis=1)
for idx_c, col in enumerate(['Direct', 'Search', 'Partner']):
    ax1.plot(
        act_cum.index,
        act_cum[col].to_numpy(),
        linestyle='--',
        linewidth=1.5,
        color='#202124',
        label='Actual boundaries' if idx_c == 0 else None,
    )

ax1.set_ylim(0, 100)
ax1.set_xlim(clr_piv.index[0], clr_piv.index[-1])
ax1.set_xticks(date_ticks)
ax1.xaxis.set_major_formatter(date_fmt)
ax1.set_ylabel('Market Share (%)')
ax1.set_title('CLR Softmax Stacked Share Forecast vs. Actuals (28-Day Holdout)', fontsize=10.8, fontweight='bold', pad=10)
ax1.legend(loc='lower left', ncol=2, fontsize=8.5, frameon=True, facecolor='white', edgecolor='#E0E0E0')

# Right panel: Daily total-share sum trajectory (Raw Independent vs. CLR Softmax)
ax2.axhline(100.0, color='#5F6368', linestyle=':', linewidth=1.2)
ax2.plot(
    daily_sum_piv.index,
    daily_sum_piv['Raw Independent'].to_numpy(),
    color='#EA4335',
    linewidth=2.2,
    marker='o',
    markersize=3.5,
    label='Raw Independent (drifts off 100%)',
)
ax2.fill_between(
    daily_sum_piv.index,
    100.0,
    daily_sum_piv['Raw Independent'].to_numpy(),
    color='#EA4335',
    alpha=0.14,
)
ax2.plot(
    daily_sum_piv.index,
    daily_sum_piv['CLR Softmax'].to_numpy(),
    color='#1A73E8',
    linewidth=2.4,
    label='CLR Softmax (pinned at 100.00%)',
)

y2_hi = max(101.4, raw_sum_max + 0.45)
ax2.set_ylim(99.38, y2_hi)
ax2.set_xlim(daily_sum_piv.index[0], daily_sum_piv.index[-1])
ax2.set_xticks(date_ticks)
ax2.xaxis.set_major_formatter(date_fmt)
ax2.set_ylabel('Daily Sum Across All 4 Channels (%)')
ax2.set_title('Daily Total-Share Sum Trajectory (Simplex Closure Check)', fontsize=10.8, fontweight='bold', pad=10)
ax2.legend(loc='upper left', fontsize=9, frameon=True, facecolor='white', edgecolor='#E0E0E0')

callout = (
    f'Raw Independent violations:\n'
    f'- Peak daily sum: {raw_sum_max:.2f}% (never hits 100.00%)\n'
    f'- Social min forecast: {raw_social_min:.2f}% ({raw_neg_cnt}/28 days < 0%)\n'
    f'CLR Softmax: 100.00% daily sum, 0 negative days'
)
ax2.text(
    0.03,
    0.04,
    callout,
    transform=ax2.transAxes,
    fontsize=8.5,
    va='bottom',
    ha='left',
    bbox=dict(boxstyle='round,pad=0.45', facecolor='#F8F9FA', edgecolor='#DADCE0'),
)

fig.tight_layout(pad=2.0)
plt.show()
```

**Step 3 takeaway:** `Raw Independent` fails both simplex constraints at once — its daily channel totals drift from `100.316%` up to `100.962%` (`0.961626` percentage points max drift), and its linear downward slope pushes `Social` down to **`-0.694%`** across **`13` of `28`** holdout days. Switching to `CLR Softmax` locks every daily total to **`100.000%`** (`0.000000` pts max drift) with **`0`** negative-share days (`Social` minimum `0.794%` vs. actual `0.72%`), cuts pooled `WAPE` from `4.70%` to **`3.43%`** (`MAE` `1.174` to `0.857` pts; `ML.METRICS` `1.1739` to `0.8566`), and shrinks `Social` `MAE` by `12.9x` — from `0.827` down to **`0.064`** percentage points.

---
## Step 4 — Choosing the right SQL-native forecasting pattern

Each technique in this notebook solves a distinct structural constraint directly inside BigQuery SQL. Combine them with spatial reconciliation in `workflows/hierarchical_forecasting` (`Hierarchical Forecasting`) when reconciling across stores or regions, and certify model lifts across multiple cutoffs using `workflows/arima_backtesting` (`ARIMA Backtesting`) or `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting`).

| Dimension | Deterministic SQL Regressors (`ARIMA_PLUS_XREG`) | Temporal Reconciliation (`THieF WLS`) | Compositional Shares (`CLR Softmax`) | Spatial Reconciliation (`workflows/hierarchical_forecasting` (`Hierarchical Forecasting`)) | Multi-Fold Validation (`workflows/arima_backtesting` (`ARIMA`) & `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM`) Backtesting) |
| --- | --- | --- | --- | --- | --- |
| **Constraint solved** | Nonlinear weather response and moving-holiday lead/lag ramps | Daily, weekly, and 4-week forecasts disagreeing on totals | Channel shares drifting off `100%` or dropping below `0%` | Store, city, county, and state sums disagreeing spatially | Single-split optimism, reporting lags, and interval under-coverage |
| **BigQuery SQL pattern** | Reusable view (`hdd`, `cdd`, Fourier, ramps) + 3-arg `ML.FORECAST` | Cutoff-aligned `(1, 7, 28)` buckets + `SUM() OVER` `wls_struct` | `LN - AVG(LN) OVER` forward `CLR` + `EXP / SUM(EXP) OVER` softmax | Built-in `hierarchical_time_series_cols` (bottom-up) or top-down SQL | Anchored-from-end folds, Forecast Value Added (`FVA`) views, and out-of-fold interval calibration |
| **Measured live proof** | `WAPE` `7.66%` -> **`1.66%`** (`MAE` `118.11` -> `25.51` MWh); signed `ML.ARIMA_COEFFICIENTS` | `3.64e-11` matrix parity; `7.28e-12` MWh max gap; Daily `7.66%` -> **`6.93%`**, 4-Week `4.07%` -> **`3.54%`** | **`0.000000`** pts sum drift, `0` negative days (vs. `13`); `WAPE` `4.70%` -> **`3.43%`**; `Social` `MAE` `12.9x` lower | Exact parent = sum of children across a 4-level retail store hierarchy | Multi-fold `FVA` waterfall, horizon decay, and calibrated `80%` prediction intervals |
| **External libraries needed** | None (pure BigQuery SQL) | None (pure BigQuery SQL) | None (pure BigQuery SQL) | None (pure BigQuery SQL) | None (pure BigQuery SQL) |
| **Best for** | Weather-sensitive utility, retail, or calendar-driven demand with known future drivers | `S&OP` teams aligning daily dispatch, weekly plans, and 4-week finance rollups | Market-share, channel-mix, and portfolio-allocation forecasting with small or fading segments | Multi-region or store-to-chain hierarchies reconciled at one fixed time cadence | Certifying model value added, reporting-lag resilience, and calibrated safety-stock intervals before production |

---
## Related content

- `workflows/hierarchical_forecasting` (`workflows/hierarchical_forecasting/`) — spatial bottom-up (`hierarchical_time_series_cols`) vs. top-down forecast reconciliation across a 4-level retail store hierarchy.
- `workflows/arima_backtesting` (`workflows/arima_backtesting/`) — multi-fold rolling-origin backtesting, `ML.EXPLAIN_FORECAST` attribution, and out-of-fold prediction-interval calibration for `ARIMA_PLUS` and `ARIMA_PLUS_XREG`.
- `bigquery-ai/workflows/timesfm_backtesting` (`TimesFM Backtesting (BigQuery AI)`) — zero-training `TimesFM 2.5` and covariate-aware `TimesFM 3.0` (`AI.FORECAST`) evaluated across rolling folds with `gen_ai_stats` token tracking.
- `models/arima_plus` (`models/arima_plus/`) and `models/arima_plus_xreg` (`models/arima_plus_xreg/`) — full option syntax, custom holiday tables, and `forecast_limit_lower_bound` limitations.
- `functions/evaluation` (`functions/evaluation/`) — model-free `ML.METRICS` contract and why materializing a `TABLE` avoids inline-subquery edge cases.
