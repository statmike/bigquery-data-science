> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_forecast/ai_forecast.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_forecast/ai_forecast.ipynb) · **SQL:** [`bigquery-ai/functions/ai_forecast/ai_forecast.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_forecast/ai_forecast.sql)

# AI.FORECAST — BigQuery AI Functions

`AI.FORECAST` is a table-valued function that forecasts future time series values using BigQuery ML's built-in TimesFM model. No model creation or training required. Univariate forecasting is GA; multivariate forecasting and the TimesFM 3.0 model are Preview.

**When to use it:**
- You want to forecast future values from historical time series data
- You need prediction intervals (confidence bounds) for forecasts
- You want to forecast multiple independent time series at once
- You need a zero-setup forecasting solution (no CREATE MODEL)
- You can specify a target date with `forecast_end_timestamp` instead of a numeric `horizon` (supported on both univariate and multivariate calls)
- You can control how much history the model sees with `context_window` (`64–15,360` power-of-two grid on TimesFM 2.5; any integer in `64–14,336` on TimesFM 3.0) and forecast up to `10,000` steps on both versions
- You have related series to forecast together, or covariates that should shape the forecast — TimesFM 3.0 (Preview) adds multivariate forecasting with `target_cols`, `past_covariate_cols`, and `future_covariate_cols`

**Alternatives:**
- `functions/ai_detect_anomalies` (`AI.DETECT_ANOMALIES`) — Detect anomalies by comparing data against a forecast baseline
- `functions/ai_evaluate` (`AI.EVALUATE`) — Evaluate forecast accuracy against actual values
- `bigquery-ml/models/arima_plus` (`ARIMA_PLUS`) — the trainable, in-BigQuery classical statistical alternative: custom holiday effects, hierarchical reconciliation across a real dimension hierarchy, decomposable and explainable components (`ML.EXPLAIN_FORECAST`), and forecast bounds — none of which the TimesFM functions expose. External regressors are no longer the dividing line: `bigquery-ml/models/arima_plus_xreg` (`ARIMA_PLUS_XREG`) and TimesFM 3.0's covariates (section 9 below) both take them. Use `AI.FORECAST` for a fast, no-training baseline — with 3.0, a covariate-aware one; reach for `ARIMA_PLUS` when you need that level of control and explanation.
- `bigquery-ml/functions/time_series` (`ML.TREND` / `ML.SEASONALITY` / `ML.DETECT_CHANGE_POINTS`) — model-free decomposition rather than forecasting: trend, seasonal components, and sustained structural change points, with no `CREATE MODEL` and no foundation model. Reach for these when the question is *what has this series been doing* rather than *what will it do next*.
- `bigquery-ml/workflows/causal_effect` (`AI.CAUSAL_EFFECT`) — **the same forecasting idea aimed backwards.** It is not TimesFM: it wraps `ARIMA_PLUS`, and the sibling notebook reproduces its counterfactual bit-for-bit with a plain `CREATE MODEL ... ARIMA_PLUS`. Instead of forecasting past the end of the data, it forecasts past a point *inside* the data — the intervention date — and reports how far the observed values ran from that counterfactual. Reach for it when the question is *what would have happened without the change*, and for `AI.FORECAST` when the question is *what happens next*.

**Featured in:** `workflows/time_series_intelligence` (Time Series Intelligence) | `workflows/timesfm_backtesting` (TimesFM Rolling-Origin Backtesting) | `workflows/cold_start_forecasting` (Cold-Start & Demand-Regime Forecasting)

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast) | [Multivariate single-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-single-time-series-forecasting-tutorial) | [Multivariate multi-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-multi-time-series-forecasting-tutorial) | [`GAP_FILL` reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) | `setup` (Setup guide)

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

The `context_window` argument controls how many of the most recent historical points the model reads before forecasting. Supported values and default sizing differ by model version:

- **TimesFM 2.5** (default): fixed power-of-two grid `64, 128, 256, 512, 1024, 2048, 4096, 8192, 15360`. When omitted, BigQuery selects the smallest grid bucket covering your history up to `15,360`. Any off-grid value is rejected.
- **TimesFM 3.0** (Preview): **any integer in `[64, 14336]`** (values `< 64` or `> 14,336` are rejected). When omitted, BigQuery passes **all available historical points up to `14,336`** and meters the exact historical length in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.

> **TimesFM 3.0 token billing and `context_window` cost control:** TimesFM 3.0 uses active token-based pricing (**`$0.05` / 1M input tokens**, **`$0.20` / 1M output tokens**, plus BigQuery compute; `1 data point = 1 token`: `input = S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)`), logged per job in `INFORMATION_SCHEMA.JOBS.gen_ai_stats` under `endpoint = 'TimesFM-3.0'`. Because omitting `context_window` now passes up to `14,336` historical points, setting an explicit `context_window` cuts input tokens whenever `historical_points > context_window` (for example, capping a `352`-day series to `192` cuts input tokens ~`45%`, and capping a multi-year or hourly table up to `14,336` points down to `192` cuts input tokens by `12x`–`72x`). On shorter series (`N <= target_window`), omitting `context_window` already bills exact length `N`, so setting a larger explicit window neither raises nor lowers token spend.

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

#### Verifying `context_window` truncation and exact-length billing on `TimesFM 3.0`

To verify how `TimesFM 3.0` treats integer `context_window` values and omitted defaults, run isolated uncached jobs (`use_query_cache=False`, one variant per job) on a **100-day slice** of `ai_forecast_sales` (`date > '2024-09-22'`, `N = 100` points) and inspect `INFORMATION_SCHEMA.JOBS.gen_ai_stats`:
- `context_window => 64` and `90` (a non-multiple of `32` that confirms arbitrary integers are accepted) both **truncate** history below `100`, shift the forecast, and bill `64` and `90` input tokens respectively.
- `context_window => 100`, `128`, `2048`, and **omitted** all pass and bill the exact `100` available historical points — confirming that truncation and token savings happen only when `context_window < historical_points`.

```python
import time
import pandas as pd

# Isolated uncached runs (one variant per job) on a 100-day slice of ai_forecast_sales
variants = [None, 64, 90, 100, 128, 2048]
job_config = bigquery.QueryJobConfig(use_query_cache=False)
forecasts = {}
job_ids = {}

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
    job = client.query(sql, job_config=job_config)
    df_v = job.to_dataframe()
    forecasts[cw] = df_v['forecast_value'].tolist()
    job_ids[cw] = job.job_id

# Fetch billed input/output tokens from INFORMATION_SCHEMA.JOBS.gen_ai_stats (endpoint = 'TimesFM-3.0')
id_list = ', '.join(f"'{jid}'" for jid in job_ids.values())
stats_sql = f'''
SELECT
  job_id,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({id_list})
  AND statement_type != 'SCRIPT'
  AND STARTS_WITH(es.endpoint, 'TimesFM')
  AND ARRAY_LENGTH(es.prompt_tokens_details) > 0
'''
stats_df = pd.DataFrame()
for _ in range(8):
    time.sleep(2)
    stats_df = client.query(stats_sql).to_dataframe()
    if len(stats_df) >= len(variants):
        break
token_map = stats_df.set_index('job_id')['billed_input_tokens'].to_dict() if not stats_df.empty else {}

base = forecasts[None]
rows = []
for cw in variants:
    vals = forecasts[cw]
    max_diff = max(abs(a - b) for a, b in zip(vals, base))
    rows.append({
        'context_window_arg': 'omitted (all 100 pts)' if cw is None else str(cw),
        'truncates_100d_history': (cw is not None and cw < 100),
        'billed_input_tokens': token_map.get(job_ids[cw]),
        'day1_forecast': round(vals[0], 2),
        'day5_forecast': round(vals[-1], 2),
        'max_abs_diff_vs_omitted': round(max_diff, 4),
    })

print('=== Live TimesFM 3.0 truncation & token check on 100-day slice (use_query_cache=False) ===')
display(pd.DataFrame(rows))
```

### 8. TimesFM 3.0 (Preview): multivariate forecasting with `target_cols`

TimesFM 3.0 is selected with `model => 'TimesFM 3.0'`. On a single series it is a drop-in alternative to 2.5 with the same output columns and nearly matching reach: `horizon` supports `[1, 10000]` (matching 2.5) and `context_window` accepts any integer in `[64, 14336]` (passing all available historical points up to `14,336` when omitted, compared to 2.5's `15,360` cap).

What it adds is **multivariate forecasting**: pass `target_cols` (an array of column names) instead of `data_col`, and the model forecasts the series jointly (up to `32` total columns across targets and covariates). This syntax requires `model => 'TimesFM 3.0'` — with any other model, or with no `model` at all, the call fails with `Invalid table-valued function AI.FORECAST`.

The output is restructured for multiple targets:
- The timestamp column **keeps its input name** (`date` here, not `forecast_timestamp`) and comes back as a `TIMESTAMP`
- Each target becomes a `STRUCT<value, prediction_interval_lower_bound, prediction_interval_upper_bound>` under its own name
- `time_series_type` (`forecast`, or `history` when `output_historical_time_series => TRUE`), `confidence_level`, and `ai_forecast_status` complete the row

`forecast_end_timestamp` is officially supported on multivariate `AI.FORECAST` as well (mutually exclusive with `horizon`, and silently capped by supplied future rows when `future_covariate_cols` is present).

First, create a second table with two related daily series — sales and web visits — plus two columns that serve as covariates in section 9. It covers 2024 as history and includes **14 future dates with the targets left NULL**; section 9 explains why.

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

Covariates are extra columns the model uses to shape the forecast (counting toward the `32`-column combined limit with `target_cols`). Picking the right argument depends on **when you know the covariate's future values — and whether those future values are certain or forecasted**:

| Covariate category | Real-world examples | `AI.FORECAST` argument | How `TimesFM 3.0` uses it & key guardrail |
| :--- | :--- | :--- | :--- |
| **1. Observed only historically** | Web visits, store foot traffic, call volume, inventory counts | `past_covariate_cols` | Co-forecasted internally alongside targets (empirically verified bit-identical to adding the column to `target_cols` in section 12). Keep `NULL` on future rows. |
| **2. Known with certainty in advance** | Promotion calendar, holiday flags, scheduled price changes, day-of-week | `future_covariate_cols` | Supplied on both historical and future rows. Shapes horizon forecasts directly without covariate forecast-error risk. |
| **3. Externally forecasted** | 7-day weather forecasts, macroeconomic projections, traffic forecasts | `future_covariate_cols` | Supplied on historical rows (actuals or historical forecasts) and future rows (external forecast). Because `TimesFM 3.0` treats supplied future covariates as exact truth, `80%` intervals narrow ~`20%–25%` (verified live in section 12): backtest with as-of-origin forecast vintages and apply out-of-fold (`OOF`) interval calibration. |

Because one unified input table carries both history and future covariate values, the [multivariate single-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-single-time-series-forecasting-tutorial) documents a strict **row-level `NULL` contract** (while the [multi-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-multi-time-series-forecasting-tutorial) shows that past-only covariates need only historical rows):

| Row period | `target_cols` | `past_covariate_cols` | `future_covariate_cols` |
| :--- | :--- | :--- | :--- |
| **Historical rows** (`t <= origin`) | Populated | Populated | Populated |
| **Future rows** (`t > origin`) | **`NULL`** | **`NULL`** *(non-null values shift the origin forward or raise a horizon-0 error — section 12)* | **Populated** for every future timestamp you want forecasted |

Covariates require the `target_cols` form (`data_col` plus any covariate argument is rejected). Three additional behaviors empirically verified live against BigQuery:
- `horizon` (and `forecast_end_timestamp`) are **silently capped by the non-null future covariate rows supplied** — asking for `30` days with `14` future rows returns `14` rows with zero error.
- Omitting `horizon` applies the default of `10` even when more future rows are present.
- Using `past_covariate_cols` alone works with historical rows only — no future rows are needed.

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
2. Run `AI.FORECAST(..., model => 'TimesFM 3.0', ...)` and compare **omitted `context_window`** (passing all `352` historical days in this table) against an explicit cap (`context_window => 192`). Under active `TimesFM 3.0` token billing (`INFORMATION_SCHEMA.JOBS.gen_ai_stats`, `endpoint = 'TimesFM-3.0'`), capping `352` days to `192` trims input tokens by ~`45%` (`1,436` to `796` tokens, `1.80x` lower). Because omitting `context_window` now passes up to `14,336` historical points, capping a `2,500`-point table to `192` cuts input tokens by `12.6x`, and capping a `14,336`-point hourly series to `192` cuts input tokens by `72.1x`. On shorter series (`N <= 192`), omitting `context_window` already bills exact length `N`.
3. Join the forecasted values back to the true unmasked holdout actuals and score deterministically via model-free `bigquery-ml/functions/evaluation` (`ML.METRICS(..., task_type => 'regression')`).

> **Gotcha (empirically verified live):** When `future_covariate_cols` is supplied, both `horizon` and `forecast_end_timestamp` are **silently truncated** to the number of non-null future covariate rows present (`horizon => 14` with only `7` future rows returns `7` rows with zero errors and `ai_forecast_status = ''`).

```python
# Backtest TimesFM 3.0 with covariates over the last 14 days of 2024 (352 historical days)
# Compare omitted context_window (all 352 pts) vs explicit cap context_window => 192
backtest_rows = []
job_labels = []
for label, cw_clause in [
    ('omitted (all 352 pts)', ''),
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
    job_labels.append((label, job.job_id))

print('=== Covariate-aware TimesFM 3.0 14-day holdout backtest (352d history, ML.METRICS) ===')
display(pd.concat(backtest_rows, ignore_index=True))

# Token-footprint sizing formula across short, 1-year, multi-year, and hourly max histories
# Exact-length billing (1 data point = 1 token): input = S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)
sizing_sql = '''
WITH scenarios AS (
  SELECT '1. Short (100 pts) — omitted' AS scenario, 100 AS history_pts, CAST(NULL AS INT64) AS explicit_cw, 'Bills exact 100 pts (explicit cw >= 100 adds no savings)' AS takeaway UNION ALL
  SELECT '2. Short (100 pts) — cw => 64', 100, 64, 'Explicit cap < N truncates history (cuts input tokens ~34%)' UNION ALL
  SELECT '3. This table (352 pts) — omitted', 352, NULL, 'Passes and bills all 352 historical points' UNION ALL
  SELECT '4. This table (352 pts) — cw => 192', 352, 192, 'Explicit cap < N trims 352 -> 192 (~45% fewer / 1.80x lower)' UNION ALL
  SELECT '5. Multi-year (2,500 pts) — omitted', 2500, NULL, 'Passes and bills all 2,500 historical points' UNION ALL
  SELECT '6. Multi-year (2,500 pts) — cw => 192', 2500, 192, 'Explicit cap < N trims 2,500 -> 192 (~92% fewer / 12.60x lower)' UNION ALL
  SELECT '7. Hourly max (14,336 pts) — omitted', 14336, NULL, 'Hits TimesFM 3.0 14,336 context ceiling' UNION ALL
  SELECT '8. Hourly max (14,336 pts) — cw => 192', 14336, 192, 'Explicit cap < N trims 14,336 -> 192 (~99% fewer / 72.08x lower)'
),
resolved AS (
  SELECT
    scenario,
    history_pts,
    COALESCE(CAST(explicit_cw AS STRING), 'omitted') AS context_window_arg,
    LEAST(history_pts, COALESCE(explicit_cw, 14336)) AS effective_L,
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

# Inspect active billed tokens in INFORMATION_SCHEMA.JOBS.gen_ai_stats for both backtest jobs
id_list = ', '.join(f"'{jid}'" for _, jid in job_labels)
telemetry_sql = f'''
SELECT
  job_id,
  es.endpoint,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({id_list})
  AND statement_type != 'SCRIPT'
  AND STARTS_WITH(es.endpoint, 'TimesFM')
  AND ARRAY_LENGTH(es.prompt_tokens_details) > 0
'''
telemetry_df = pd.DataFrame()
for _ in range(8):
    time.sleep(2)
    telemetry_df = client.query(telemetry_sql).to_dataframe()
    if len(telemetry_df) >= len(job_labels):
        break
label_df = pd.DataFrame(job_labels, columns=['config', 'job_id'])
print('=== Live INFORMATION_SCHEMA.JOBS.gen_ai_stats billed tokens (endpoint = TimesFM-3.0) ===')
display(label_df.merge(telemetry_df, on='job_id', how='left').drop(columns=['job_id']))
```

### 11. Handling `NULL`s, missing timestamps, and custom SQL preparation

Real operational tables rarely arrive with unbroken calendars: stores close on holidays, sensors drop packets, new products launch mid-year, and ingestion jobs lag behind the clock. `AI.FORECAST` repairs missing timestamps and `NULL` values automatically so queries keep running, which is helpful as a fail-safe but risky when a missing point carries a specific business meaning.

The [official `AI.FORECAST` reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast) documents the function syntax and the [`GAP_FILL` reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) documents SQL-side gap filling, while the exact internal `NULL` repair behaviors below are **empirically verified live against BigQuery** across both `TimesFM 2.5` and `TimesFM 3.0`:

1. **Interior `NULL`s and missing dates** vs. manual linear interpolation
2. **Leading `NULL`s** vs. manual backward flat-fill from the first non-null point
3. **Trailing `NULL`s** vs. manual forward flat-fill from the last non-null point (showing how a trailing plateau pulls Day-1 forecasts off trend)
4. **Duplicate timestamps** (`AVG`) and **`NULL` timestamps** (dropped silently)
5. **`output_historical_time_series => TRUE`** echoing raw `NULL`s even though BigQuery filled them internally
6. **Trailing `NULL`s in `future_covariate_cols`** silently truncating `horizon` (and `forecast_end_timestamp`), plus an **all-`NULL` series** failing per-series in `ai_forecast_status`
7. **Custom multi-series SQL preparation** with `GAP_FILL` (`'null'` + `COALESCE` for closures, `'locf'` — last observation carried forward — for prices, `'linear'` for temperature) plus edge trimming before calling `AI.FORECAST`

```python
# Stateless live verification of internal NULL/gap repair across TimesFM 2.5 and TimesFM 3.0
no_cache = bigquery.QueryJobConfig(use_query_cache=False)

null_probe_template = '''
WITH base AS (
  SELECT
    d,
    DATE_ADD(DATE '2025-01-01', INTERVAL d DAY) AS dt,
    100.0 + 1.5 * d + 20.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) AS clean_val
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
),
cases AS (
  -- 1. Clean baseline
  SELECT '1_clean' AS case_id, dt, clean_val AS val FROM base
  UNION ALL
  -- 2. Interior NULLs (days 30-32) vs manual linear interpolation
  SELECT '2_interior_nulls', dt, IF(d BETWEEN 30 AND 32, NULL, clean_val) FROM base
  UNION ALL
  SELECT '2b_manual_linear_interior', dt,
    CASE
      WHEN d = 30 THEN (SELECT clean_val FROM base WHERE d = 29) + 0.25 * ((SELECT clean_val FROM base WHERE d = 33) - (SELECT clean_val FROM base WHERE d = 29))
      WHEN d = 31 THEN (SELECT clean_val FROM base WHERE d = 29) + 0.50 * ((SELECT clean_val FROM base WHERE d = 33) - (SELECT clean_val FROM base WHERE d = 29))
      WHEN d = 32 THEN (SELECT clean_val FROM base WHERE d = 29) + 0.75 * ((SELECT clean_val FROM base WHERE d = 33) - (SELECT clean_val FROM base WHERE d = 29))
      ELSE clean_val
    END
  FROM base
  UNION ALL
  -- 3. Leading NULLs (days 0-4) vs manual backward flat-fill from day 5
  SELECT '3_leading_nulls', dt, IF(d <= 4, NULL, clean_val) FROM base
  UNION ALL
  SELECT '3b_manual_bfill_leading', dt, IF(d <= 4, (SELECT clean_val FROM base WHERE d = 5), clean_val) FROM base
  UNION ALL
  -- 4. Trailing NULLs (days 57-59) right after a quiet valley at day 56 (120.0 vs ~190.0)
  SELECT '4_trailing_nulls', dt,
    CASE WHEN d = 56 THEN 120.0 WHEN d >= 57 THEN NULL ELSE clean_val END
  FROM base
  UNION ALL
  SELECT '4b_manual_ffill_trailing', dt,
    CASE WHEN d >= 56 THEN 120.0 ELSE clean_val END
  FROM base
  UNION ALL
  -- 5. Duplicate timestamp on day 59 (val - 40 and val + 40 -> AVG equals clean_val)
  SELECT '5_duplicate_ts', dt, IF(d = 59, clean_val - 40.0, clean_val) FROM base
  UNION ALL
  SELECT '5_duplicate_ts', dt, clean_val + 40.0 FROM base WHERE d = 59
  UNION ALL
  -- 6. NULL timestamp row (silently dropped)
  SELECT '6_null_timestamp', dt, clean_val FROM base
  UNION ALL
  SELECT '6_null_timestamp', CAST(NULL AS DATE), 9999.0
  UNION ALL
  -- 7. All-NULL series (fails per-series in ai_forecast_status)
  SELECT '7_all_null', dt, CAST(NULL AS FLOAT64) FROM base
)
SELECT
  '{model_name}' AS model,
  case_id,
  COUNTIF(time_series_type = 'forecast') AS forecast_rows,
  ROUND(MAX(IF(time_series_type = 'forecast' AND DATE(time_series_timestamp) = DATE '2025-03-02', time_series_data, NULL)), 4) AS day1_forecast,
  COUNTIF(time_series_type = 'history' AND time_series_data IS NULL) AS hist_nulls_echoed,
  MAX(ai_forecast_status) AS status
FROM AI.FORECAST(
  (SELECT * FROM cases),
  data_col => 'val',
  timestamp_col => 'dt',
  id_cols => ['case_id'],
  horizon => 3,
  model => '{model_name}',
  output_historical_time_series => TRUE
)
GROUP BY case_id
ORDER BY case_id
'''

frames = []
for m in ['TimesFM 2.5', 'TimesFM 3.0']:
    frames.append(client.query(null_probe_template.format(model_name=m), job_config=no_cache).to_dataframe())
print('=== Internal NULL, duplicate, and edge-fill verification (TimesFM 2.5 & 3.0) ===')
display(pd.concat(frames, ignore_index=True))

# Trailing future_covariate_cols NULLs silently truncate horizon (and forecast_end_timestamp)
fut_trunc_sql = '''
WITH grid AS (
  SELECT
    d,
    DATE_ADD(DATE '2025-01-01', INTERVAL d DAY) AS dt,
    IF(d < 60, 100.0 + 1.5 * d + 20.0 * SIN(d * 2.0 * ACOS(-1) / 7.0), NULL) AS sales,
    IF(d < 64, IF(MOD(d, 7) IN (5, 6), 1.0, 0.0), NULL) AS promo_trailing_null
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
)
SELECT
  'horizon => 7 (last 3 future cov rows NULL)' AS test_case,
  COUNT(*) AS rows_returned,
  MIN(DATE(dt)) AS first_forecast_date,
  MAX(DATE(dt)) AS last_forecast_date,
  MAX(ai_forecast_status) AS status
FROM AI.FORECAST(
  (SELECT dt, sales, promo_trailing_null FROM grid),
  target_cols => ['sales'],
  timestamp_col => 'dt',
  future_covariate_cols => ['promo_trailing_null'],
  horizon => 7,
  model => 'TimesFM 3.0'
)
UNION ALL
SELECT
  'forecast_end_timestamp (requested 14d, 4 non-null future rows)' AS test_case,
  COUNT(*) AS rows_returned,
  MIN(DATE(dt)) AS first_forecast_date,
  MAX(DATE(dt)) AS last_forecast_date,
  MAX(ai_forecast_status) AS status
FROM AI.FORECAST(
  (SELECT dt, sales, promo_trailing_null FROM grid),
  target_cols => ['sales'],
  timestamp_col => 'dt',
  future_covariate_cols => ['promo_trailing_null'],
  forecast_end_timestamp => TIMESTAMP '2025-03-15 00:00:00 UTC',
  model => 'TimesFM 3.0'
)
'''
print('=== Trailing future_covariate_cols NULLs silently shorten forecast horizon (TimesFM 3.0) ===')
display(client.query(fut_trunc_sql, job_config=no_cache).to_dataframe())

# Multi-series custom SQL preparation with GAP_FILL + COALESCE + edge trimming before AI.FORECAST
gapfill_prep_sql = '''
WITH raw_store_data AS (
  -- store_a: pre-launch leading NULLs (d < 5), omitted closed day (d = 35), delayed tail (d = 59 NULL), temp gap (d = 36)
  SELECT
    'store_a' AS store_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE WHEN d < 5 OR d = 59 THEN NULL ELSE 200.0 + d * 1.5 END AS sales,
    IF(d < 30, 19.99, 21.99) AS price,
    IF(d = 36, NULL, 60.0 + 8.0 * SIN(d * 0.2)) AS temp_f
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  WHERE d != 35
  UNION ALL
  -- store_b: clean launch, NULL closed day (d = 35), delayed tail (d = 58..59 NULL), price step, temp gap (d = 40)
  SELECT
    'store_b' AS store_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE WHEN d IN (35, 58, 59) THEN NULL ELSE 350.0 + d * 1.2 END AS sales,
    IF(d < 25, 24.99, 26.99) AS price,
    IF(d = 40, NULL, 55.0 + 6.0 * COS(d * 0.2)) AS temp_f
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
),
bounds AS (
  SELECT
    store_id,
    MIN(IF(sales IS NOT NULL, ts, NULL)) AS first_active_ts,
    MAX(IF(sales IS NOT NULL, ts, NULL)) AS last_reported_ts
  FROM raw_store_data
  GROUP BY store_id
),
trimmed AS (
  SELECT r.store_id, r.ts, r.sales, r.price, r.temp_f
  FROM raw_store_data AS r
  JOIN bounds AS b USING (store_id)
  WHERE r.ts BETWEEN b.first_active_ts AND b.last_reported_ts
),
prepared AS (
  SELECT
    store_id,
    ts,
    COALESCE(sales, 0.0) AS sales,
    price,
    temp_f
  FROM GAP_FILL(
    (SELECT store_id, ts, sales, price, temp_f FROM trimmed),
    ts_column => 'ts',
    bucket_width => INTERVAL 1 DAY,
    partitioning_columns => ['store_id'],
    value_columns => [
      ('sales', 'null'),
      ('price', 'locf'),
      ('temp_f', 'linear')
    ]
  )
)
SELECT
  p.store_id,
  p.prepared_rows,
  p.start_dt,
  p.end_dt,
  p.zero_filled_closures,
  p.remaining_nulls,
  ROUND(f.day1_forecast, 2) AS day1_forecast
FROM (
  SELECT
    store_id,
    COUNT(*) AS prepared_rows,
    MIN(DATE(ts)) AS start_dt,
    MAX(DATE(ts)) AS end_dt,
    COUNTIF(sales = 0.0) AS zero_filled_closures,
    COUNTIF(sales IS NULL OR price IS NULL OR temp_f IS NULL) AS remaining_nulls
  FROM prepared
  GROUP BY store_id
) AS p
JOIN (
  SELECT
    store_id,
    sales.value AS day1_forecast
  FROM AI.FORECAST(
    (SELECT store_id, ts, sales, price, temp_f FROM prepared),
    target_cols => ['sales'],
    timestamp_col => 'ts',
    id_cols => ['store_id'],
    past_covariate_cols => ['price', 'temp_f'],
    horizon => 3,
    model => 'TimesFM 3.0'
  )
  QUALIFY ROW_NUMBER() OVER (PARTITION BY store_id ORDER BY ts) = 1
) AS f USING (store_id)
ORDER BY p.store_id
'''
print('=== Multi-series GAP_FILL + edge-trimming prep feeding AI.FORECAST (TimesFM 3.0) ===')
display(client.query(gapfill_prep_sql, job_config=no_cache).to_dataframe())
```

**What the live output confirms (empirically verified on both `TimesFM 2.5` and `TimesFM 3.0`):**

- **Interior `NULL`s match linear interpolation** to 4 decimal places (`181.8413` on `2.5`; `181.7360` on `3.0`), **leading `NULL`s match backward flat-fill** (`180.8173` on `2.5`; `181.3278` on `3.0`), and **trailing `NULL`s match forward flat-fill** (`114.5476` vs. `179.8076` clean on `2.5`; `117.2466` vs. `181.5557` clean on `3.0` — pulling Day-1 forecasts down by `64–65` units).
- **Duplicate timestamps average (`AVG`) and `NULL` timestamps drop silently**, both matching the clean baseline (`179.8076` on `2.5`; `181.5557` on `3.0`). Even after filling internally, `output_historical_time_series => TRUE` still echoes the original `NULL`s (`3`, `5`, `3`, and `60` historical `NULL`s).
- **All-`NULL` series fail per-series** (`ai_forecast_status = 'The time series data is too short.'`) without aborting sibling series, while **trailing `NULL`s in `future_covariate_cols` silently shorten the horizon** (`4` rows returned instead of `7` under `horizon => 7` or `14` under `forecast_end_timestamp`, with empty `ai_forecast_status`).
- **Multi-series `GAP_FILL` preparation restores clean inputs:** Trimming pre-launch and trailing `NULL`s while filling closures (`'null'` + `COALESCE(sales, 0.0)`), prices (`'locf'`), and temperatures (`'linear'`) leaves `0` remaining `NULL`s across `store_a` (`54` rows, Day-1 forecast `287.13`) and `store_b` (`58` rows, Day-1 forecast `418.41`).

#### Custom SQL preparation best practice (match the fill rule to the business reason)

Treat built-in `NULL` handling as a fail-safe against accidental gaps rather than a data-cleaning pipeline. Because `AI.FORECAST` cannot know *why* a date or value is missing, prepare each column explicitly upfront with [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill), `COALESCE`, and date bounds:

| Business reason value is missing | Risk of leaving `NULL` for default handling | Recommended custom SQL preparation |
| :--- | :--- | :--- |
| **Store closure or zero-demand day** | `AI.FORECAST` linearly interpolates fake demand across closed days | Build a complete calendar spine (or `GAP_FILL(..., 'null')`) and apply `COALESCE(sales, 0)` |
| **Stockout (out-of-stock censorship)** | Zero-filling understates unconstrained demand; blind interpolation misses day-of-week shape | Apply an explicit business rule (for example, impute from unconstrained periods or add a stockout indicator) |
| **Pre-launch leading `NULL`s** *(new Stock Keeping Unit (SKU) or store)* | Backward flat-fill invents fake pre-launch history and spends `context_window` tokens | Trim rows before the first active date (`WHERE ts >= first_active_ts`); warm-start `< 14`-day launches (`workflows/cold_start_forecasting` (Cold-Start Forecasting)) |
| **Delayed ingestion / trailing `NULL`s** | Forward flat-fill injects a plateau right before the forecast origin and skews Day-1 forecasts | Trim trailing `NULL` target rows and align each series to its latest verified reporting cutoff |
| **Dead sensor or missing future covariate** | Trailing `future_covariate_cols` `NULL`s silently shorten the forecast horizon; all-`NULL` series fail | Audit missingness per series upfront (`COUNTIF(val IS NULL)`), alert on dead feeds, and fill each column by its own `GAP_FILL` rule (`'linear'` for telemetry, `'locf'` for price, `COALESCE(promo, 0)` for flags) |

### 12. Past covariate contracts, joint-target parity, and externally forecasted covariates

Two practical questions come up quickly when moving `TimesFM 3.0` covariates into production:

1. **What happens if `past_covariate_cols` is accidentally non-null on future rows, and how does `past_covariate_cols` differ from joint `target_cols`?**
2. **How should you handle an externally forecasted driver (such as a 7-day weather forecast) in `future_covariate_cols`?**

The stateless cell below tests both questions live against BigQuery:
- **Part (a):** Compares properly `NULL`-masked `past_covariate_cols` (`7` forecast rows) against partially populated future rows (`3` non-null future rows shifting the forecast origin forward) and fully populated future rows (`0`-step horizon error).
- **Part (b):** Compares `past_covariate_cols => ['temp_f']` against joint `target_cols => ['sales', 'temp_f']` (checking prediction and `80%` interval parity), then compares both against a **two-stage externally forecasted weather covariate** (Stage 1 forecasts `temp_f`; Stage 2 passes historical `temp_f` plus Stage-1 forecasted `temp_f` in `future_covariate_cols`) to quantify how much treating forecasted weather as exact truth narrows prediction intervals.

```python
# (a) Empirically verify the past_covariate_cols NULL contract on future rows
past_cov_rows = []
for label, past_expr in [
    ('1. Proper NULL masking on all 7 future rows', 'IF(d < 60, 500.0 + 3.0 * d, NULL)'),
    ('2. Accidentally non-null on first 3 future rows', 'IF(d < 63, 500.0 + 3.0 * d, NULL)'),
    ('3. Accidentally non-null on all 7 future rows', '500.0 + 3.0 * d'),
]:
    sql = f'''
WITH grid AS (
  SELECT
    d,
    DATE_ADD(DATE '2025-01-01', INTERVAL d DAY) AS dt,
    IF(d < 60, 100.0 + 1.5 * d + 20.0 * SIN(d * 2.0 * ACOS(-1) / 7.0), NULL) AS sales,
    {past_expr} AS foot_traffic,
    IF(MOD(d, 7) IN (5, 6), 1.0, 0.0) AS is_weekend
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
)
SELECT
  '{label}' AS scenario,
  COUNT(*) AS forecast_rows,
  MIN(DATE(dt)) AS first_forecast_date,
  MAX(DATE(dt)) AS last_forecast_date,
  MAX(ai_forecast_status) AS status
FROM AI.FORECAST(
  (SELECT dt, sales, foot_traffic, is_weekend FROM grid),
  target_cols => ['sales'],
  timestamp_col => 'dt',
  past_covariate_cols => ['foot_traffic'],
  future_covariate_cols => ['is_weekend'],
  horizon => 7,
  model => 'TimesFM 3.0'
)
'''
    past_cov_rows.append(client.query(sql, job_config=no_cache).to_dataframe())

print('=== (a) Non-null past_covariate_cols on future rows shifts origin or raises horizon-0 error ===')
display(pd.concat(past_cov_rows, ignore_index=True))

# (b) past_covariate_cols vs joint target_cols parity vs two-stage externally forecasted weather
weather_sql = '''
WITH raw AS (
  SELECT
    d,
    DATE_ADD(DATE '2024-07-01', INTERVAL d DAY) AS dt,
    65.0
      + 10.0 * SIN(d * 2.0 * ACOS(-1) / 365.0)
      + 8.0 * ((MOD(ABS(FARM_FINGERPRINT(CAST(d AS STRING))), 1000) / 500.0) - 1.0) AS temp_f,
    10.0 * ((MOD(ABS(FARM_FINGERPRINT(CONCAT('n_', CAST(d AS STRING)))), 1000) / 500.0) - 1.0) AS eps
  FROM UNNEST(GENERATE_ARRAY(0, 179)) AS d
),
hist AS (
  SELECT
    dt,
    100.0 + 0.3 * d + 1.3 * temp_f + 12.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) + eps AS sales,
    temp_f
  FROM raw
),
f_past AS (
  SELECT
    DATE(dt) AS dt,
    sales.value AS pred,
    sales.prediction_interval_upper_bound - sales.prediction_interval_lower_bound AS width_80
  FROM AI.FORECAST(
    (SELECT dt, sales, temp_f FROM hist),
    target_cols => ['sales'],
    timestamp_col => 'dt',
    past_covariate_cols => ['temp_f'],
    horizon => 7,
    confidence_level => 0.80,
    model => 'TimesFM 3.0'
  )
),
f_joint AS (
  SELECT
    DATE(dt) AS dt,
    sales.value AS pred,
    sales.prediction_interval_upper_bound - sales.prediction_interval_lower_bound AS width_80
  FROM AI.FORECAST(
    (SELECT dt, sales, temp_f FROM hist),
    target_cols => ['sales', 'temp_f'],
    timestamp_col => 'dt',
    horizon => 7,
    confidence_level => 0.80,
    model => 'TimesFM 3.0'
  )
),
-- Stage 1: externally forecast weather (temp_f) over the 7-day horizon
weather_stage1 AS (
  SELECT
    DATE(forecast_timestamp) AS dt,
    forecast_value AS temp_f
  FROM AI.FORECAST(
    (SELECT dt, temp_f FROM hist),
    data_col => 'temp_f',
    timestamp_col => 'dt',
    horizon => 7,
    model => 'TimesFM 3.0'
  )
),
-- Stage 2: pass historical actuals + forecasted weather in future_covariate_cols
combined_stage2 AS (
  SELECT dt, sales, temp_f FROM hist
  UNION ALL
  SELECT dt, CAST(NULL AS FLOAT64) AS sales, temp_f FROM weather_stage1
),
f_fut_weather AS (
  SELECT
    DATE(dt) AS dt,
    sales.value AS pred,
    sales.prediction_interval_upper_bound - sales.prediction_interval_lower_bound AS width_80
  FROM AI.FORECAST(
    (SELECT * FROM combined_stage2),
    target_cols => ['sales'],
    timestamp_col => 'dt',
    future_covariate_cols => ['temp_f'],
    horizon => 7,
    confidence_level => 0.80,
    model => 'TimesFM 3.0'
  )
)
SELECT
  ROW_NUMBER() OVER (ORDER BY p.dt) AS horizon_day,
  p.dt,
  ROUND(p.pred, 4) AS past_cov_pred,
  ROUND(j.pred, 4) AS joint_target_pred,
  ROUND(ABS(p.pred - j.pred), 6) AS pred_abs_diff,
  ROUND(ABS(p.width_80 - j.width_80), 6) AS width_abs_diff,
  ROUND(p.width_80, 2) AS past_cov_w80,
  ROUND(w.width_80, 2) AS two_stage_fut_w80,
  ROUND(100.0 * (w.width_80 - p.width_80) / p.width_80, 1) AS width_change_pct
FROM f_past AS p
JOIN f_joint AS j USING (dt)
JOIN f_fut_weather AS w USING (dt)
ORDER BY p.dt
'''
weather_df = client.query(weather_sql, job_config=no_cache).to_dataframe()
print('=== (b) past_covariate_cols vs joint target_cols parity & two-stage weather interval narrowing ===')
display(weather_df)
print(f"Max pred diff (past_cov vs joint): {weather_df['pred_abs_diff'].max():.6f}")
print(f"Max 80% width diff (past_cov vs joint): {weather_df['width_abs_diff'].max():.6f}")
print(f"Mean 80% width change (two-stage future_cov vs past_cov): {weather_df['width_change_pct'].mean():.1f}%")
```

**Key takeaways (empirically verified live on `TimesFM 3.0`):**

- **Always mask `past_covariate_cols` to `NULL` on future rows:** Leaving `foot_traffic` populated on the first `3` future dates silently shifts the inferred history cutoff forward from `2025-03-02` to `2025-03-05` (returning only `4` rows with empty `ai_forecast_status`), and leaving it populated on all `7` future dates fails with `The calculated forecast horizon is too small. Expected at least 1, found 0.`
- **`past_covariate_cols` and joint `target_cols` are bit-identical:** Across all `7` horizon days, `past_covariate_cols => ['temp_f']` and `target_cols => ['sales', 'temp_f']` return identical point forecasts (`0.0` max abs diff) and identical `80%` prediction interval widths (`0.0` max abs diff). Internally, `TimesFM 3.0` co-forecasts past-only covariates alongside your targets and simply omits their forecast structs from the output.
- **Externally forecasted covariates in `future_covariate_cols` narrow prediction intervals:** Passing the Stage-1 weather forecast through `future_covariate_cols` narrows the `80%` prediction interval by an average of **`22.1%`** across Days 1–7 (`23.09` to `18.26` on Day 1, `-20.9%`; `24.21` to `18.65` on Day 7, `-23.0%`) compared with `past_covariate_cols`, because `TimesFM 3.0` treats supplied future covariates as exact known truth rather than uncertain forecasts. In production, evaluate forecasted covariates using **historical as-of-origin forecast vintages** (never realized future actuals) and apply **out-of-fold (`OOF`) residual calibration** to restore nominal interval coverage (see `workflows/timesfm_backtesting` (TimesFM Rolling-Origin Backtesting)).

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
