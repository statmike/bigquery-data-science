> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_forecast/ai_forecast.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_forecast/ai_forecast.ipynb) · **SQL:** [`bigquery-ai/functions/ai_forecast/ai_forecast.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_forecast/ai_forecast.sql)

# AI.FORECAST — BigQuery AI Functions

`AI.FORECAST` is a table-valued function that forecasts future time series values using BigQuery ML's built-in TimesFM model. No model creation or training required. Univariate forecasting is GA; multivariate forecasting and the TimesFM 3.0 model are Preview.

**When to use it:**
- You want to forecast future values from historical time series data
- You need prediction intervals (confidence bounds) for forecasts
- You want to forecast multiple independent time series at once
- You need a zero-setup forecasting solution (no CREATE MODEL)
- You can specify a target date with `forecast_end_timestamp` instead of a numeric `horizon`
- You can control how much history the model sees with `context_window` (64–15,360 on TimesFM 2.5; 64–2,048 on TimesFM 3.0)
- You have related series to forecast together, or covariates that should shape the forecast — TimesFM 3.0 (Preview) adds multivariate forecasting with `target_cols`, `past_covariate_cols` and `future_covariate_cols`

**Alternatives:**
- `functions/ai_detect_anomalies` (`AI.DETECT_ANOMALIES`) — Detect anomalies by comparing data against a forecast baseline
- `functions/ai_evaluate` (`AI.EVALUATE`) — Evaluate forecast accuracy against actual values
- `bigquery-ml/models/arima_plus` (`ARIMA_PLUS`) — the trainable, in-BigQuery classical statistical alternative: custom holiday effects, hierarchical reconciliation across a real dimension hierarchy, decomposable and explainable components (`ML.EXPLAIN_FORECAST`), and forecast bounds — none of which the TimesFM functions expose. External regressors are no longer the dividing line: `bigquery-ml/models/arima_plus_xreg` (`ARIMA_PLUS_XREG`) and TimesFM 3.0's covariates (section 9 below) both take them. Use `AI.FORECAST` for a fast, no-training baseline — with 3.0, a covariate-aware one; reach for `ARIMA_PLUS` when you need that level of control and explanation.
- `bigquery-ml/functions/time_series` (`ML.TREND` / `ML.SEASONALITY` / `ML.DETECT_CHANGE_POINTS`) — model-free decomposition rather than forecasting: trend, seasonal components, and sustained structural change points, with no `CREATE MODEL` and no foundation model. Reach for these when the question is *what has this series been doing* rather than *what will it do next*.
- `bigquery-ml/workflows/causal_effect` (`AI.CAUSAL_EFFECT`) — **the same forecasting idea aimed backwards.** It is not TimesFM: it wraps `ARIMA_PLUS`, and the sibling notebook reproduces its counterfactual bit-for-bit with a plain `CREATE MODEL ... ARIMA_PLUS`. Instead of forecasting past the end of the data, it forecasts past a point *inside* the data — the intervention date — and reports how far the observed values ran from that counterfactual. Reach for it when the question is *what would have happened without the change*, and for `AI.FORECAST` when the question is *what happens next*.

**Featured in:** `workflows/time_series_intelligence` (Time Series Intelligence) | `workflows/timesfm_backtesting` (TimesFM Rolling-Origin Backtesting) | `workflows/cold_start_forecasting` (Cold-Start & Demand-Regime Forecasting)

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and create a temporary dataset for this notebook.

> This function doesn't require a connection or model — it uses end-user credentials automatically. See the `setup` (Setup Reference) for details.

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
from google.cloud import bigquery
import pandas as pd

client = bigquery.Client(project=PROJECT_ID)
pd.set_option('display.max_colwidth', None)

# Create the shared dataset (idempotent)
dataset_ref = bigquery.DatasetReference(PROJECT_ID, DATASET_ID)
dataset = bigquery.Dataset(dataset_ref)
dataset.location = LOCATION
client.create_dataset(dataset, exists_ok=True)
print(f'Dataset {PROJECT_ID}.{DATASET_ID} ready')

# Register %%bigquery cell magic (auto-loaded in Colab, needed elsewhere)
%load_ext bigquery_magics
```

---
## Examples — SQL

Progressive examples from simplest to most advanced. Each cell adds one new concept.

### Setup: Create sample time series data

Generate synthetic daily sales data with realistic patterns using SQL.

```python
# Create synthetic daily sales data with trend and weekly seasonality
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales` AS
WITH dates AS (
  SELECT date
  FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-12-31')) AS date
)
SELECT
  date,
  -- Base sales + trend + weekly seasonality + noise
  GREATEST(0,
    1000
    + EXTRACT(DAYOFYEAR FROM date) * 2  -- upward trend
    + CASE EXTRACT(DAYOFWEEK FROM date)
        WHEN 1 THEN -200  -- Sunday dip
        WHEN 7 THEN 300   -- Saturday peak
        WHEN 6 THEN 200   -- Friday boost
        ELSE 0
      END
    + CAST(200 * (RAND() - 0.5) AS INT64)  -- random noise
  ) AS daily_sales
FROM dates
'''
client.query(query).result()

# Preview the data
df = client.query(f'SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales` ORDER BY date LIMIT 10').to_dataframe()
print(f'Rows: {client.query(f"SELECT COUNT(*) AS n FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`").to_dataframe().iloc[0]["n"]}')
df
```

### 1. Basic forecast

`AI.FORECAST` requires `data_col` and `timestamp_col`. Default horizon is 10 time steps.

```python
query = f'''
SELECT *
FROM AI.FORECAST(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
'''
client.query(query).to_dataframe()
```

### 2. Custom horizon

Forecast more time steps into the future.

```python
query = f'''
SELECT *
FROM AI.FORECAST(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 30
)
'''
client.query(query).to_dataframe()
```

### 3. Include historical data

Set `output_historical_time_series => TRUE` to get historical + forecasted data in one result for comparison.

```python
query = f'''
SELECT *
FROM AI.FORECAST(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`
   WHERE date >= '2024-11-01'),  -- last 2 months for context
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14,
  output_historical_time_series => TRUE
)
ORDER BY time_series_timestamp
'''
df = client.query(query).to_dataframe()
print(f'Historical rows: {(df["time_series_type"] == "history").sum()}')
print(f'Forecast rows: {(df["time_series_type"] == "forecast").sum()}')
df.tail(20)
```

### 4. Multi-series forecasting with id_cols

Forecast multiple independent time series at once by specifying `id_cols`.

```python
# Create multi-series data
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_multi_series` AS
WITH dates AS (
  SELECT date
  FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-12-31')) AS date
),
stores AS (
  SELECT * FROM UNNEST([
    STRUCT('downtown' AS store_id, 1500 AS base_sales),
    STRUCT('suburban', 800),
    STRUCT('airport', 2000)
  ])
)
SELECT
  s.store_id,
  d.date,
  GREATEST(0, s.base_sales + EXTRACT(DAYOFYEAR FROM d.date) * 1 + CAST(100 * (RAND() - 0.5) AS INT64)) AS daily_sales
FROM dates d CROSS JOIN stores s
'''
client.query(query).result()
print('Multi-series data created')
```

```python
# Forecast each store independently
query = f'''
SELECT *
FROM AI.FORECAST(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_multi_series`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  id_cols => ['store_id'],
  horizon => 14
)
ORDER BY store_id, forecast_timestamp
'''
client.query(query).to_dataframe()
```

### 5. Confidence level and TimesFM model version

Control prediction interval width with `confidence_level`, and pin the model version with `model`.

**The default is TimesFM 2.5.** The other accepted value is `'TimesFM 3.0'` (Preview) — section 8 covers what it adds. Pin `model` whenever the numbers have to be reproducible: an unpinned call follows the default, and the default moves when Google advances it.

```python
query = f'''
SELECT *
FROM AI.FORECAST(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14,
  confidence_level => 0.99,
  model => 'TimesFM 2.5'
)
'''
client.query(query).to_dataframe()
```

### 6. Forecast to a specific date

Use `forecast_end_timestamp` instead of `horizon` to forecast up to a target date. The horizon is calculated automatically from the data's frequency. Mutually exclusive with `horizon`.

```python
query = f'''
SELECT *
FROM AI.FORECAST(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  forecast_end_timestamp => '2025-01-15'
)
'''
df = client.query(query).to_dataframe()
print(f'Forecasted {len(df)} days (through {df["forecast_timestamp"].max().strftime("%Y-%m-%d")})')
df
```

### 7. Setting the context window

The `context_window` controls how many of the most recent historical points the model sees. Both model versions auto-select the smallest supported grid bucket covering your input data when omitted, up to their respective caps:

- **TimesFM 2.5** (default): `64, 128, 256, 512, 1024, 2048, 4096, 8192, 15360`. When unspecified, the smallest bucket covering your data is auto-selected (up to `15,360`). Any off-grid value is rejected.
- **TimesFM 3.0** (Preview): `n * 32` for `n` in `[2, 64]` (`64` to `2,048`). When unspecified, BigQuery also auto-selects the **smallest supported `n * 32` bucket `>=` your historical length** (capped at `2,048`; points older than that are ignored). *(Note: the prose on the public `AI.FORECAST` reference page currently states a `2,048` default, whereas the sizing table directly beneath it maps `(1, 64] -> 64`, `(65, 128] -> 128`, etc. for both `TimesFM 2.5` and `TimesFM 3.0`.)* Values above `2,048` are rejected; off-grid values like `100` are accepted rather than rejected, so stay on the `n * 32` grid if you want deterministic bounds.

> **TimesFM 3.0 token billing & `context_window` sizing rule:** TimesFM 3.0 moves to token-based pricing (**`$0.05` / 1M input tokens**, **`$0.20` / 1M output tokens**, plus BigQuery compute; `1 data point = 1 token`: `input = S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)`) **as early as `2026-12-01`** (public pricing target enforcement date; `INFORMATION_SCHEMA.JOBS.gen_ai_stats` already logs `endpoint = 'TimesFM 3.0'` with token arrays ready to populate once metering activates). Because omitting `context_window` auto-fits the smallest covering bucket `>= N`, passing an explicit `context_window` **reduces input tokens only when capping a longer history** (`historical_points > context_window` — e.g., pinning `192` on a `352`-day table cuts input tokens ~45%, and up to ~10× on multi-year or hourly histories `>= 2,048` points). On a shorter series (`N <= target_window`), omitting it already picks the tightest covering bucket, so an explicit window does not lower cost.

```python
query = f'''
SELECT
  forecast_timestamp,
  ROUND(forecast_value, 0) AS forecast,
  ROUND(prediction_interval_lower_bound, 0) AS lower,
  ROUND(prediction_interval_upper_bound, 0) AS upper
FROM AI.FORECAST(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 7,
  context_window => 128
)
'''
client.query(query).to_dataframe()
```

#### Verifying `context_window` truncation vs. auto-sizing on `TimesFM 3.0`

To verify how `context_window` behaves empirically on `TimesFM 3.0`, run isolated uncached jobs (`use_query_cache=False`, one variant per job) on a **100-day slice** of `ai_forecast_sales` (`date > '2024-09-22'`, `N = 100` points):
- `context_window => 64` and `96` (`< 100`) **truncate** the history and shift the forecast.
- `context_window => 100` (off-grid), `128` (smallest covering `n * 32` bucket `>= 100`), and `2048` (`>= 100`) match **omitted** — confirming that truncation only happens when `context_window < historical_points`, and that shorter series already fit inside their smallest covering bucket when `context_window` is omitted.

```python
import pandas as pd

# Isolated uncached runs (one variant per job) on a 100-day slice of ai_forecast_sales
variants = [None, 64, 96, 100, 128, 2048]
job_config = bigquery.QueryJobConfig(use_query_cache=False)
forecasts = {}

for cw in variants:
    cw_clause = f",\n  context_window => {cw}" if cw is not None else ""
    sql = f'''
SELECT forecast_timestamp, forecast_value
FROM AI.FORECAST(
  (SELECT date, daily_sales FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales`
   WHERE date > '2024-09-22'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  model => 'TimesFM 3.0',
  horizon => 5{cw_clause}
)
ORDER BY forecast_timestamp
'''
    df_v = client.query(sql, job_config=job_config).to_dataframe()
    forecasts[cw] = df_v['forecast_value'].tolist()

base = forecasts[None]
rows = []
for cw in variants:
    vals = forecasts[cw]
    max_diff = max(abs(a - b) for a, b in zip(vals, base))
    rows.append({
        'context_window_arg': 'omitted (auto 128)' if cw is None else str(cw),
        'truncates_100d_history': (cw is not None and cw < 100),
        'day1_forecast': round(vals[0], 2),
        'day5_forecast': round(vals[-1], 2),
        'max_abs_diff_vs_omitted': round(max_diff, 4),
    })

print('=== Live TimesFM 3.0 truncation check on 100-day slice (use_query_cache=False) ===')
display(pd.DataFrame(rows))
```

### 8. TimesFM 3.0 (Preview): multivariate forecasting with `target_cols`

TimesFM 3.0 is selected with `model => 'TimesFM 3.0'`. On a single series it is a drop-in alternative to 2.5 with the same output columns, and a shorter reach: `horizon` is capped at 1,024 and the context window at 2,048 points.

What it adds is **multivariate forecasting**: pass `target_cols` (an array of column names) instead of `data_col`, and the model forecasts the series jointly. This syntax requires `model => 'TimesFM 3.0'` — with any other model, or with no `model` at all, the call fails with the generic `Invalid table-valued function AI.FORECAST`.

The output is restructured for multiple targets:
- the timestamp column **keeps its input name** (`date` here, not `forecast_timestamp`) and comes back as a `TIMESTAMP`
- each target becomes a `STRUCT<value, prediction_interval_lower_bound, prediction_interval_upper_bound>` under its own name
- `time_series_type` (`forecast`, or `history` when `output_historical_time_series => TRUE`), `confidence_level` and `ai_forecast_status` complete the row

`forecast_end_timestamp` is accepted in this form too, although the documented multivariate syntax lists only `horizon`.

First, a second table with two related daily series — sales and web visits — plus two columns that will serve as covariates in section 9. It covers 2024 as history and includes **14 future dates with the targets left NULL**; section 9 explains why.

```python
# Two related daily series (sales, web visits) plus two covariates (promo flag, weekend flag).
# History: 2024. Future: 14 days with the targets NULL and the future covariates populated.
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv` AS
WITH days AS (
  SELECT date,
    EXTRACT(DAYOFWEEK FROM date) AS dow,
    DATE_DIFF(date, DATE '2024-01-01', DAY) AS t
  FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2025-01-14')) AS date
)
SELECT
  date,
  IF(date <= '2024-12-31', GREATEST(0,
    1000 + t * 2
    + CASE dow WHEN 1 THEN -200 WHEN 7 THEN 300 WHEN 6 THEN 200 ELSE 0 END
    + IF(MOD(t + 20, 30) < 3, 400, 0)            -- promotion lift
    + CAST(200 * (RAND() - 0.5) AS INT64)), NULL) AS daily_sales,
  IF(date <= '2024-12-31', GREATEST(0,
    5000 + t * 5
    + CASE dow WHEN 1 THEN -800 WHEN 7 THEN 1200 WHEN 6 THEN 800 ELSE 0 END
    + CAST(600 * (RAND() - 0.5) AS INT64)), NULL) AS web_visits,
  IF(MOD(t + 20, 30) < 3, 1, 0) AS promo_flag,   -- known in advance: the promotion calendar
  IF(dow IN (1, 7), 1, 0) AS is_weekend          -- known in advance: the calendar
FROM days
'''
client.query(query).result()

# The seam between history and future: targets stop, future covariates continue
df = client.query(f'''
SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv`
WHERE date BETWEEN '2024-12-29' AND '2025-01-03' ORDER BY date''').to_dataframe()
df
```

Forecast both series jointly from the history rows. Each target comes back as its own `STRUCT`; the query below flattens the fields it wants.

```python
query = f'''
SELECT
  date,
  ROUND(daily_sales.value) AS sales_forecast,
  ROUND(daily_sales.prediction_interval_lower_bound) AS sales_lower,
  ROUND(daily_sales.prediction_interval_upper_bound) AS sales_upper,
  ROUND(web_visits.value) AS visits_forecast,
  time_series_type,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT date, daily_sales, web_visits
   FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv`
   WHERE date <= '2024-12-31'),
  target_cols => ['daily_sales', 'web_visits'],
  timestamp_col => 'date',
  model => 'TimesFM 3.0',
  horizon => 7
)
ORDER BY date
'''
client.query(query).to_dataframe()
```

### 9. Past and future covariates

Covariates are extra columns the model may use to shape the forecast. TimesFM 3.0 distinguishes two kinds by *when they are known*:

- **`past_covariate_cols`** — known only historically. Web visits influence sales, but tomorrow's visits are not known today: populated for history rows, NULL for the future rows.
- **`future_covariate_cols`** — known for the past *and* the future. The promotion calendar and the day of the week are fixed in advance: populated on every row, including the 14 future dates.

That is why the input table carries future rows with NULL targets: the future covariates have to be supplied for every timestamp you want forecast. Covariates require the `target_cols` form — `data_col` plus a covariate argument is rejected. Three things measured here that the syntax does not say:

- `horizon` is **capped by the future rows you supply** — ask for 30 with 14 future rows and you get 14, silently.
- Without `horizon`, the default of 10 applies even when more future rows are available.
- A past covariate alone, with no future rows at all, also works — it simply conditions the forecast on the history.

```python
query = f'''
WITH forecast AS (
  SELECT
    date,
    ROUND(daily_sales.value) AS sales_forecast,
    ROUND(daily_sales.prediction_interval_lower_bound) AS lower,
    ROUND(daily_sales.prediction_interval_upper_bound) AS upper
  FROM AI.FORECAST(
    TABLE `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv`,
    target_cols => ['daily_sales'],
    timestamp_col => 'date',
    model => 'TimesFM 3.0',
    horizon => 14,
    past_covariate_cols => ['web_visits'],
    future_covariate_cols => ['promo_flag', 'is_weekend']
  )
)
SELECT f.date, f.sales_forecast, f.lower, f.upper, c.promo_flag, c.is_weekend
FROM forecast f
JOIN `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv` c ON DATE(f.date) = c.date
ORDER BY f.date
'''
client.query(query).to_dataframe()
```

### 10. Multivariate holdout backtesting (`NULL`-masked targets → `ML.METRICS`) & `context_window` cost sizing

`functions/ai_evaluate` (`AI.EVALUATE`) does **not** accept `target_cols`, `past_covariate_cols`, or `future_covariate_cols` — so how do you evaluate a covariate-aware `TimesFM 3.0` forecast?

**Production pattern (verified live):**
1. Mask the last `H` dates' target and past-covariate values to `NULL` (`IF(date > cutoff, NULL, daily_sales)`) while keeping known `future_covariate_cols` (`promo_flag`, `is_weekend`) populated on the holdout dates.
2. Run `AI.FORECAST(..., model => 'TimesFM 3.0', ...)` and compare **omitted `context_window`** (auto-sized to `352` for this table's `352` historical days) against an explicit cap (`context_window => 192`). On a `352`-day series, capping to `192` trims ~45% of input tokens (`1.80×` lower); on multi-year or hourly tables (`>= 2,048` historical points), capping to `192` cuts input tokens by up to **`10.3×`** once TimesFM 3.0 token billing activates (target enforcement as early as `2026-12-01`). On shorter series (`N <= 192`), omitting `context_window` already selects the tightest covering bucket.
3. Join the forecasted values back to the true unmasked holdout actuals and score deterministically via model-free `bigquery-ml/functions/evaluation` (`ML.METRICS(..., task_type => 'regression')`).

> **Gotcha (verified live):** When `future_covariate_cols` is supplied, `horizon` is **silently truncated** to the number of future covariate rows present (`horizon => 14` with only `7` future rows returns `7` rows with zero errors and `ai_forecast_status = ''`).

```python
# Backtest TimesFM 3.0 with covariates over the last 14 days of 2024 (352 historical days)
# Compare omitted context_window (auto-sized to 352) vs explicit cap context_window => 192
backtest_rows = []
last_job_id = None
for label, cw_clause in [
    ('omitted (auto 352d)', ''),
    ('explicit cap (context_window => 192)', '    context_window => 192,\n'),
]:
    backtest_sql = f'''
WITH masked_input AS (
  SELECT
    date,
    IF(date > '2024-12-17', NULL, daily_sales) AS daily_sales,
    IF(date > '2024-12-17', NULL, web_visits) AS web_visits,
    promo_flag,
    is_weekend
  FROM `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv`
  WHERE date <= '2024-12-31'
),
backtest_preds AS (
  SELECT
    DATE(f.date) AS date,
    CAST(a.daily_sales AS FLOAT64) AS actual_sales,
    f.daily_sales.value AS predicted_sales
  FROM AI.FORECAST(
    (SELECT * FROM masked_input),
    target_cols => ['daily_sales'],
    timestamp_col => 'date',
    model => 'TimesFM 3.0',
    horizon => 14,
{cw_clause}    past_covariate_cols => ['web_visits'],
    future_covariate_cols => ['promo_flag', 'is_weekend']
  ) AS f
  JOIN `{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales_mv` AS a
    ON DATE(f.date) = a.date
  WHERE a.daily_sales IS NOT NULL
)
SELECT
  '{label}' AS config,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(SQRT(mean_squared_error), 2) AS rmse,
  ROUND(median_absolute_error, 2) AS median_ae,
  ROUND(r2_score, 4) AS r2_score
FROM ML.METRICS(
  (SELECT actual_sales, predicted_sales FROM backtest_preds),
  task_type => 'regression',
  actual_col => 'actual_sales',
  predicted_col => 'predicted_sales'
)
'''
    job = client.query(backtest_sql, job_config=bigquery.QueryJobConfig(use_query_cache=False))
    backtest_rows.append(job.to_dataframe())
    last_job_id = job.job_id

print('=== Covariate-aware TimesFM 3.0 14-day holdout backtest (352d history, ML.METRICS) ===')
display(pd.concat(backtest_rows, ignore_index=True))

# Token-footprint sizing formula across short, 1-year, and multi-year histories
# Formula (1 data point = 1 token): input = S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)
sizing_sql = '''
WITH scenarios AS (
  SELECT '1. Short (100 pts) — omitted' AS scenario, 100 AS history_pts, CAST(NULL AS INT64) AS explicit_cw, 'Auto-fits smallest bucket >= 100 (explicit cw >= 128 adds no savings)' AS takeaway UNION ALL
  SELECT '2. Short (100 pts) — cw => 64', 100, 64, 'Explicit cap < N truncates history (cuts tokens ~47% vs omitted 128)' UNION ALL
  SELECT '3. This table (352 pts) — omitted', 352, NULL, 'Auto-fits smallest bucket >= 352 (352 = 11 * 32)' UNION ALL
  SELECT '4. This table (352 pts) — cw => 192', 352, 192, 'Explicit cap < N trims 352 -> 192 (~45% fewer input tokens)' UNION ALL
  SELECT '5. Multi-year (2,500 pts) — omitted', 2500, NULL, 'Hits TimesFM 3.0 2,048 cap (older points ignored)' UNION ALL
  SELECT '6. Multi-year (2,500 pts) — cw => 192', 2500, 192, 'Explicit cap < N trims 2,048 -> 192 (~90% fewer / 10.3x lower)'
),
resolved AS (
  SELECT
    scenario,
    history_pts,
    COALESCE(CAST(explicit_cw AS STRING), 'omitted') AS context_window_arg,
    LEAST(
      GREATEST(64, CAST(CEIL(LEAST(history_pts, COALESCE(explicit_cw, 2048)) / 32.0) * 32 AS INT64)),
      2048
    ) AS effective_L,
    takeaway
  FROM scenarios
)
SELECT
  scenario,
  history_pts,
  context_window_arg,
  effective_L,
  (effective_L * (1 + 1) + (effective_L + 14) * 2) AS input_tokens_per_series,
  (14 * (1 + 1)) AS output_tokens_per_series,
  ROUND((effective_L * 2 + (effective_L + 14) * 2) / (192 * 2 + (192 + 14) * 2), 2) AS vs_cw192_x,
  takeaway
FROM resolved
ORDER BY scenario
'''
print('=== TimesFM 3.0 context_window token scaling (1 target, 1 past cov, 2 future covs, H=14) ===')
display(client.query(sizing_sql).to_dataframe())

# Inspect INFORMATION_SCHEMA.JOBS.gen_ai_stats placeholder on the TimesFM 3.0 backtest job
telemetry_sql = f'''
SELECT
  es.endpoint,
  ARRAY_LENGTH(es.prompt_tokens_details) AS prompt_token_entries,
  ARRAY_LENGTH(es.candidates_tokens_details) AS candidate_token_entries
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id = '{last_job_id}'
'''
print('=== INFORMATION_SCHEMA.JOBS.gen_ai_stats for TimesFM 3.0 backtest job ===')
display(client.query(telemetry_sql).to_dataframe())
```

---
## Examples — `%%bigquery` Magics

The same examples using IPython magic commands. Magics let you write SQL directly in notebook cells without Python string wrapping.

Key patterns:
- `%%bigquery` — run SQL, display results inline
- `%%bigquery df` — run SQL, capture results into a pandas DataFrame

### Basic forecast with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

SELECT *
FROM AI.FORECAST(
  TABLE `bq_ai_functions.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 7
)
```

---
## Examples — BigFrames

BigFrames wraps `AI.FORECAST` via `bbq.ai.forecast()`. No model object needed. Pass `model` explicitly: the wrapper's own default is `'TimesFM 2.0'`, a version the SQL reference page no longer lists, so an unpinned wrapper call and an unpinned SQL call run different models.

```python
import bigframes.pandas as bpd
import bigframes.bigquery as bbq

bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

### Basic forecast

```python
# Load the time series data
df = bpd.read_gbq(f'{PROJECT_ID}.{DATASET_ID}.ai_forecast_sales')

# Forecast
forecast = bbq.ai.forecast(
    df,
    data_col='daily_sales',
    timestamp_col='date',
    horizon=14,
    model='TimesFM 2.5'
)
forecast.to_pandas()
```
