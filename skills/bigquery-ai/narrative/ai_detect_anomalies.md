> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_detect_anomalies/ai_detect_anomalies.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_detect_anomalies/ai_detect_anomalies.ipynb) · **SQL:** [`bigquery-ai/functions/ai_detect_anomalies/ai_detect_anomalies.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_detect_anomalies/ai_detect_anomalies.sql)

# AI.DETECT_ANOMALIES — BigQuery AI Functions

`AI.DETECT_ANOMALIES` is a GA table-valued function that detects anomalies in time series data using TimesFM. It forecasts expected values from historical data, then flags data points that deviate significantly.

**When to use it:**
- You want to detect unusual spikes or drops in time series data
- You need anomaly probability scores for each data point
- You want to detect anomalies across multiple time series simultaneously
- You can pass a **single combined table** with `target_last_n_points` (`[1, 10000]` on both `TimesFM 2.5` and `TimesFM 3.0`) or `target_start_timestamp` (no manual history/target split required)
- You can choose between TimesFM 2.5 (the default) and TimesFM 3.0 (Preview) via the `model` parameter
- You can control how much history the model sees with `context_window` (`64–15,360` power-of-two grid on TimesFM 2.5; any integer in `64–14,336` on TimesFM 3.0)

**Alternatives:**
- `functions/ai_forecast` (`AI.FORECAST`) — Generate forecasts without anomaly detection
- `functions/ai_evaluate` (`AI.EVALUATE`) — Evaluate forecast accuracy instead of detecting anomalies
- `bigquery-ml/functions/time_series` (`ML.DETECT_CHANGE_POINTS`) — finds *sustained* level shifts rather than individual outlying points, with no model and no forecast baseline. A spike that returns to normal the next day is an anomaly, not a change point; a permanent step up in volume is a change point that may never register as an anomaly. Different questions on the same series — see also `ML.TREND` and `ML.SEASONALITY` there for model-free decomposition.

**Featured in:** `workflows/time_series_intelligence` (Time Series Intelligence)

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-detect-anomalies) | [`GAP_FILL` reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) | `setup` (Setup guide)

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

### Setup: Create historical and target data

Anomaly detection needs two inputs:
1. **Historical data** — used to build a forecast baseline
2. **Target data** — checked for anomalies against the baseline

We create data with a realistic pattern (upward trend + weekly seasonality), then inject two clear anomalies into the target period: a spike on Dec 15 and a drop on Dec 25.

```python
# Create historical data (Jan-Nov 2024): upward trend + weekly seasonality + noise
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history` AS
WITH dates AS (
  SELECT date FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-11-30')) AS date
)
SELECT date,
  GREATEST(0,
    1000
    + EXTRACT(DAYOFYEAR FROM date) * 2  -- upward trend (~2/day)
    + CASE EXTRACT(DAYOFWEEK FROM date)
        WHEN 1 THEN -200  -- Sunday dip
        WHEN 7 THEN 300   -- Saturday peak
        ELSE 0
      END
    + CAST(100 * (RAND() - 0.5) AS INT64)  -- noise
  ) AS daily_sales
FROM dates
'''
client.query(query).result()

# Create target data (Dec 2024): same pattern but with 2 injected anomalies
# IMPORTANT: target must follow the same pattern as history, otherwise
# the model flags every deviation from the learned seasonality.
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target` AS
WITH dates AS (
  SELECT date FROM UNNEST(GENERATE_DATE_ARRAY('2024-12-01', '2024-12-31')) AS date
)
SELECT date,
  CASE
    WHEN date = '2024-12-15' THEN 5000  -- injected spike anomaly (Sunday)
    WHEN date = '2024-12-25' THEN 50    -- injected drop anomaly (Wednesday)
    ELSE GREATEST(0,
      1000
      + EXTRACT(DAYOFYEAR FROM date) * 2  -- same trend
      + CASE EXTRACT(DAYOFWEEK FROM date)
          WHEN 1 THEN -200  -- same weekly seasonality
          WHEN 7 THEN 300
          ELSE 0
        END
      + CAST(100 * (RAND() - 0.5) AS INT64)  -- same noise
    )
  END AS daily_sales
FROM dates
'''
client.query(query).result()
print('Historical and target data created')
```

### 1. Basic anomaly detection

Pass historical and target tables. Returns each target point with `is_anomaly`, bounds, and probability.

```python
query = f'''
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob,
  ROUND(lower_bound, 0) AS lower_bound,
  ROUND(upper_bound, 0) AS upper_bound
FROM AI.DETECT_ANOMALIES(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`,
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
ORDER BY time_series_timestamp
'''
df = client.query(query).to_dataframe()

anomalies = df[df['is_anomaly'] == True]
print(f'Total points: {len(df)}, Anomalies detected: {len(anomalies)}')
print(f'\nAnomalous points:')
print(anomalies[['time_series_timestamp', 'time_series_data', 'anomaly_prob', 'lower_bound', 'upper_bound']].to_string(index=False))
```

### 2. Adjusting the anomaly threshold

The `anomaly_prob_threshold` controls sensitivity (default: 0.95). A data point is flagged as anomalous if its anomaly probability exceeds this threshold.

- **Higher threshold** (e.g., 0.99) → fewer, more extreme anomalies only
- **Lower threshold** (e.g., 0.8) → more anomalies, catches subtler deviations

Here we show all points sorted by anomaly probability to see the full distribution.

```python
query = f'''
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob,
  ROUND(lower_bound, 0) AS lower,
  ROUND(upper_bound, 0) AS upper
FROM AI.DETECT_ANOMALIES(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`,
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  anomaly_prob_threshold => 0.99  -- stricter: only the most extreme anomalies
)
ORDER BY anomaly_prob DESC
'''
df = client.query(query).to_dataframe()

anomalies = df[df['is_anomaly'] == True]
print(f'With threshold=0.99: {len(anomalies)} anomalies (vs default 0.95)')
df.head(10)
```

### 3. Using a query for history (subset)

Pass a query instead of a table reference to filter historical data.

```python
query = f'''
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`
   WHERE date >= '2024-09-01'),  -- use only recent history
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
WHERE is_anomaly = TRUE
ORDER BY anomaly_prob DESC
'''
client.query(query).to_dataframe()
```

### 4. Setting the context window

The `context_window` controls how many historical time points the model uses to learn patterns. Supported values depend on the model:
- **TimesFM 2.5** (default): fixed power-of-two grid `64, 128, 256, 512, 1024, 2048, 4096, 8192, 15360` — the smallest window covering your input data is auto-selected when unspecified
- **TimesFM 3.0** (Preview): any integer in `[64, 14336]` — passes all available historical points up to `14,336` when unspecified; pass an explicit smaller value when capping a longer history to control token spend

A larger window can capture longer-term patterns but uses more compute and tokens.

```python
query = f'''
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`,
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  context_window => 128
)
WHERE is_anomaly = TRUE
ORDER BY anomaly_prob DESC
'''
client.query(query).to_dataframe()
```

### 5. Pinning the TimesFM model version

The `model` parameter selects which TimesFM version to use. **The default is TimesFM 2.5**; `'TimesFM 3.0'` (Preview) is the other accepted value. Pin `model` explicitly so a future default move cannot shift your anomaly probabilities.

Pinning does not make the function reproducible, though. `AI.DETECT_ANOMALIES` returns a different result on a minority of runs even with `model` and `context_window` both pinned and the query cache off — the same behavior measured in detail on `functions/ai_evaluate` (`AI.EVALUATE`), where 2 of 16 pinned runs moved the reported error by ~32%. Materialize the anomaly table once and read the stored rows rather than re-running the function.

TimesFM 3.0 takes the same arguments on this function, with nearly matching reach: up to `14,336` history points (any integer in `[64, 14336]`, compared to 2.5's `15,360`) and `target_last_n_points` in `[1, 10000]` on both versions.

```python
query = f'''
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`,
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  model => 'TimesFM 2.5'
)
WHERE is_anomaly = TRUE
ORDER BY anomaly_prob DESC
'''
client.query(query).to_dataframe()
```

### 6. Single-table syntax (`target_last_n_points` & `target_start_timestamp`)

Instead of passing two separate `HISTORY_TABLE` and `TARGET_TABLE` relations, `AI.DETECT_ANOMALIES` accepts a **single combined table or query** and splits history vs target inline:
- **`target_last_n_points => N`**: evaluates the most recent `N` data points per series (`[1, 10000]` on both `TimesFM 2.5` and `TimesFM 3.0`).
- **`target_start_timestamp => TIMESTAMP`**: evaluates points `>= cutoff` against history `< cutoff`, and accepts rolling expressions such as `TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)`.

Both arguments are mutually exclusive with `TARGET_TABLE` and with each other.

```python
# Single-table split via target_last_n_points on TimesFM 2.5
query_last_n = f'''
WITH combined AS (
  SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`
  UNION ALL
  SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`
)
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM combined),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  target_last_n_points => 14,
  model => 'TimesFM 2.5'
)
WHERE is_anomaly = TRUE
ORDER BY time_series_timestamp
'''
print('=== target_last_n_points => 14 (TimesFM 2.5) ===')
display(client.query(query_last_n).to_dataframe())

# Rolling expression split via target_start_timestamp on TimesFM 3.0 (Preview)
query_ts = f'''
WITH combined AS (
  SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`
  UNION ALL
  SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`
)
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM combined),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  target_start_timestamp => TIMESTAMP_SUB(TIMESTAMP '2025-01-01 00:00:00 UTC', INTERVAL 14 DAY),
  model => 'TimesFM 3.0'
)
WHERE is_anomaly = TRUE
ORDER BY time_series_timestamp
'''
print('=== target_start_timestamp expression (TimesFM 3.0) ===')
display(client.query(query_ts).to_dataframe())
```

### 7. Production guardrail: `STDDEV_POP` flatline quarantine

**Empirical gotcha (verified live):** What happens when a sensor or telemetry stream goes completely flat (e.g., stuck at `100.0`)?
- A **permanently flat** series (`100.0` across all history and target rows) does **not** raise an error (`ai_detect_anomalies_status IS NULL`) — on `TimesFM 2.5`, its prediction interval silently collapses to **`[100.0, 100.0]`** with `is_anomaly = FALSE` and `anomaly_probability = 0.0` (and a near-zero-width band around `100.0` on `TimesFM 3.0`). A dead sensor silently disappears unless you screen for it!
- By contrast, a **recently frozen** series (healthy baseline followed by a flat 7-day stretch) triggers `is_anomaly = TRUE, prob = 1.0`.

**Best practice:** Run a cheap pre-flight SQL guardrail checking **both** full-baseline `STDDEV_POP(val) = 0` and rolling recent-window `STDDEV_POP(val) OVER (... ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) = 0` to quarantine stuck series into a dedicated data-quality alert table before calling `AI.DETECT_ANOMALIES`.

```python
# 1. Demonstrate the silent [100.0, 100.0] collapse on a permanently flat series
flat_demo = '''
WITH raw_sensors AS (
  SELECT 'permanently_flat' AS sensor_id, TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY) AS ts, 100.0 AS val
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  UNION ALL
  SELECT 'recently_frozen', TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY),
         IF(d >= 53, 100.0, 100.0 + 10.0 * SIN(d * 0.9))
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  UNION ALL
  SELECT 'healthy_with_spike', TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY),
         IF(d = 56, 220.0, 100.0 + 10.0 * SIN(d * 0.9))
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
)
SELECT
  sensor_id,
  COUNT(*) AS target_pts,
  COUNTIF(is_anomaly) AS anomalies_flagged,
  ROUND(MIN(lower_bound), 4) AS min_lower,
  ROUND(MAX(upper_bound), 4) AS max_upper,
  COUNTIF(ai_detect_anomalies_status IS NOT NULL) AS error_rows
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM raw_sensors),
  data_col => 'val',
  timestamp_col => 'ts',
  id_cols => ['sensor_id'],
  target_last_n_points => 7,
  model => 'TimesFM 2.5'
)
GROUP BY sensor_id
ORDER BY sensor_id
'''
print('=== Without quarantine: permanently_flat collapses to [100.0, 100.0] with 0 errors & 0 alerts ===')
display(client.query(flat_demo).to_dataframe())

# 2. Pre-flight full + rolling 7-day STDDEV_POP quarantine screen
quarantine_sql = '''
WITH raw_sensors AS (
  SELECT 'permanently_flat' AS sensor_id, TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY) AS ts, 100.0 AS val
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  UNION ALL
  SELECT 'recently_frozen', TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY),
         IF(d >= 53, 100.0, 100.0 + 10.0 * SIN(d * 0.9))
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  UNION ALL
  SELECT 'healthy_with_spike', TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY),
         IF(d = 56, 220.0, 100.0 + 10.0 * SIN(d * 0.9))
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
),
screened AS (
  SELECT
    *,
    STDDEV_POP(val) OVER (PARTITION BY sensor_id) AS full_std,
    COUNT(*) OVER (PARTITION BY sensor_id ORDER BY ts ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS win_cnt,
    STDDEV_POP(val) OVER (PARTITION BY sensor_id ORDER BY ts ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS rolling_7d_std
  FROM raw_sensors
)
SELECT
  sensor_id,
  ROUND(ANY_VALUE(full_std), 3) AS full_baseline_std,
  ROUND(MIN(IF(win_cnt = 7, rolling_7d_std, NULL)), 3) AS min_rolling_7d_std,
  CASE
    WHEN ANY_VALUE(full_std) = 0 THEN 'QUARANTINE: permanently flat'
    WHEN MIN(IF(win_cnt = 7, rolling_7d_std, NULL)) = 0 THEN 'QUARANTINE: recently frozen 7d window'
    ELSE 'PASS -> AI.DETECT_ANOMALIES'
  END AS guardrail_action
FROM screened
GROUP BY sensor_id
ORDER BY sensor_id
'''
print('=== Pre-flight STDDEV_POP quarantine catches BOTH stuck-sensor failure modes ===')
display(client.query(quarantine_sql).to_dataframe())
```

### 8. Handling `NULL`s and missing timestamps (`TimesFM 2.5` & `3.0`)

Missing values and dropped timestamps are the twin operational failure mode to Section 7's flatline sensor. **Empirically verified live against BigQuery**, `AI.DETECT_ANOMALIES` applies two very different rules to history vs. target windows:

- **In the history window:** Interior `NULL`s are linearly interpolated, leading `NULL`s are backward flat-filled, and trailing `NULL`s are forward flat-filled — so trailing history `NULL`s right before the target window flatten the baseline and trigger false anomalies on normal target points.
- **In the target window:** `NULL` values and omitted rows are **silently dropped** (never interpolated and never flagged as anomalies). Under `target_last_n_points => N`, `NULL` rows inside the last `N` timestamps shrink returned rows below `N`, and a series whose target window is **all `NULL` vanishes completely (`0` rows returned, zero error status)**.

The stateless cell below demonstrates both behaviors live on `TimesFM 2.5` and `TimesFM 3.0`, then shows a pre-flight SQL missingness check paired with [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) and `COALESCE` preparation alongside Section 7's `STDDEV_POP` flatline quarantine.

```python
# Stateless live proof of history NULL fill-in and silent target dropping on TimesFM 2.5 & 3.0
no_cache = bigquery.QueryJobConfig(use_query_cache=False)

# (a) History NULLs: interior linear interpolation, leading backward flat-fill, trailing forward flat-fill
hist_null_template = '''
WITH base AS (
  SELECT
    d,
    DATE_ADD(DATE '2025-01-01', INTERVAL d DAY) AS dt,
    100.0 + 1.0 * d + 15.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
),
cases AS (
  -- History: d in 0..59; Target: d in 60..66 (normal, anomaly-free target points)
  SELECT '1_clean_history' AS case_id, dt, val FROM base
  UNION ALL
  SELECT '2_interior_hist_nulls', dt, IF(d BETWEEN 30 AND 32, NULL, val) FROM base
  UNION ALL
  SELECT '3_leading_hist_nulls', dt, IF(d <= 4, NULL, val) FROM base
  UNION ALL
  -- Days 57-59 NULL right after a natural weekly trough -> forward flat-fills the trough
  SELECT '4_trailing_hist_nulls', dt, IF(d BETWEEN 57 AND 59, NULL, val) FROM base
)
SELECT
  '{model_name}' AS model,
  case_id,
  COUNT(*) AS target_rows_returned,
  COUNTIF(is_anomaly) AS false_anomalies_flagged,
  ROUND(MAX(anomaly_probability), 4) AS max_anomaly_prob,
  COUNTIF(ai_detect_anomalies_status IS NOT NULL) AS error_rows
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM cases),
  data_col => 'val',
  timestamp_col => 'dt',
  id_cols => ['case_id'],
  target_last_n_points => 7,
  model => '{model_name}'
)
GROUP BY case_id
ORDER BY case_id
'''

hist_frames = [
    client.query(hist_null_template.format(model_name=m), job_config=no_cache).to_dataframe()
    for m in ['TimesFM 2.5', 'TimesFM 3.0']
]
print('=== (a) Trailing history NULLs flat-fill baseline and trigger false anomalies ===')
display(pd.concat(hist_frames, ignore_index=True))

# (b) Target NULLs & omitted rows silently shrink target_last_n_points output; all-NULL target vanishes
tgt_null_template = '''
WITH base AS (
  SELECT
    d,
    DATE_ADD(DATE '2025-01-01', INTERVAL d DAY) AS dt,
    100.0 + 1.0 * d + 15.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
),
cases AS (
  SELECT '1_clean_7_targets' AS case_id, dt, val FROM base
  UNION ALL
  SELECT '2_last7_has_3_nulls', dt, IF(d IN (61, 63, 65), NULL, val) FROM base
  UNION ALL
  SELECT '3_target_3_omitted', dt, val FROM base WHERE d NOT IN (61, 63, 65)
  UNION ALL
  SELECT '4_all_null_target', dt, IF(d >= 60, NULL, val) FROM base
),
detected_last_n AS (
  SELECT case_id, COUNT(*) AS rows_returned_last7, COUNTIF(ai_detect_anomalies_status IS NOT NULL) AS error_rows
  FROM AI.DETECT_ANOMALIES(
    (SELECT * FROM cases WHERE case_id != '3_target_3_omitted'),
    data_col => 'val',
    timestamp_col => 'dt',
    id_cols => ['case_id'],
    target_last_n_points => 7,
    model => '{model_name}'
  )
  GROUP BY case_id
),
detected_start_ts AS (
  SELECT case_id, COUNT(*) AS rows_returned_start_ts
  FROM AI.DETECT_ANOMALIES(
    (SELECT * FROM cases),
    data_col => 'val',
    timestamp_col => 'dt',
    id_cols => ['case_id'],
    target_start_timestamp => TIMESTAMP '2025-03-02 00:00:00 UTC',
    model => '{model_name}'
  )
  GROUP BY case_id
)
SELECT
  '{model_name}' AS model,
  c.case_id,
  IF(c.case_id = '3_target_3_omitted', CAST(NULL AS INT64), COALESCE(ln.rows_returned_last7, 0)) AS rows_via_target_last_7,
  COALESCE(st.rows_returned_start_ts, 0) AS rows_via_target_start_ts,
  COALESCE(ln.error_rows, 0) AS error_rows
FROM (SELECT DISTINCT case_id FROM cases) AS c
LEFT JOIN detected_last_n AS ln USING (case_id)
LEFT JOIN detected_start_ts AS st USING (case_id)
ORDER BY c.case_id
'''

tgt_frames = [
    client.query(tgt_null_template.format(model_name=m), job_config=no_cache).to_dataframe()
    for m in ['TimesFM 2.5', 'TimesFM 3.0']
]
print('=== (b) NULL/omitted target rows drop silently; all-NULL target series vanishes (0 rows, 0 errors) ===')
display(pd.concat(tgt_frames, ignore_index=True))

# (c) Pre-flight missingness + flatline audit and GAP_FILL/COALESCE preparation
guardrail_sql = '''
WITH raw_feeds AS (
  SELECT
    'store_healthy_gap' AS feed_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE WHEN d = 64 THEN 240.0 WHEN d = 30 THEN NULL ELSE 100.0 + d + 12.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) END AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
  WHERE d != 62  -- omitted closed day in target window
  UNION ALL
  SELECT
    'sensor_dead_target' AS feed_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    IF(d >= 60, NULL, 100.0 + d + 12.0 * SIN(d * 2.0 * ACOS(-1) / 7.0)) AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
),
audit AS (
  SELECT
    feed_id,
    COUNTIF(ts >= TIMESTAMP '2025-03-02' AND val IS NULL) AS target_nulls,
    7 - COUNTIF(ts >= TIMESTAMP '2025-03-02' AND val IS NOT NULL) AS missing_target_days,
    STDDEV_POP(val) AS full_std
  FROM raw_feeds
  GROUP BY feed_id
),
prepared AS (
  SELECT
    feed_id,
    ts,
    COALESCE(val, 0.0) AS val
  FROM GAP_FILL(
    (SELECT feed_id, ts, val FROM raw_feeds
     WHERE feed_id IN (SELECT feed_id FROM audit WHERE missing_target_days < 7 AND full_std > 0)),
    ts_column => 'ts',
    bucket_width => INTERVAL 1 DAY,
    partitioning_columns => ['feed_id'],
    value_columns => [('val', 'null')]
  )
)
SELECT
  a.feed_id,
  a.missing_target_days,
  CASE
    WHEN a.missing_target_days = 7 THEN 'ALERT: all-NULL target feed (quarantined before AI.DETECT_ANOMALIES)'
    WHEN a.full_std = 0 THEN 'ALERT: flatline feed'
    ELSE 'GAP_FILL + COALESCE -> AI.DETECT_ANOMALIES'
  END AS action,
  COALESCE(d.scored_rows, 0) AS scored_target_rows,
  COALESCE(d.anomalies_flagged, 0) AS anomalies_flagged
FROM audit AS a
LEFT JOIN (
  SELECT feed_id, COUNT(*) AS scored_rows, COUNTIF(is_anomaly) AS anomalies_flagged
  FROM AI.DETECT_ANOMALIES(
    (SELECT * FROM prepared),
    data_col => 'val',
    timestamp_col => 'ts',
    id_cols => ['feed_id'],
    target_last_n_points => 7,
    model => 'TimesFM 3.0'
  )
  GROUP BY feed_id
) AS d USING (feed_id)
ORDER BY a.feed_id
'''
print('=== (c) Combined missingness + flatline audit with GAP_FILL/COALESCE preparation ===')
display(client.query(guardrail_sql, job_config=no_cache).to_dataframe())
```

**What the live output shows:**

- **Trailing history `NULL`s trigger false anomalies:** Clean, interior-`NULL`, and leading-`NULL` histories flag `0` false anomalies on both `TimesFM 2.5` and `TimesFM 3.0`. Leaving days `57–59` `NULL` right after a weekly trough causes forward flat-fill to pull the baseline down, triggering `7` false anomalies on `TimesFM 2.5` (`max_anomaly_prob = 0.9973`) and `1` false anomaly on `TimesFM 3.0` (`max_anomaly_prob = 0.9645`) on completely normal target days.
- **`NULL` and omitted target rows disappear without warning:** With `3` of `7` target rows set to `NULL` (or omitted under `target_start_timestamp`), `AI.DETECT_ANOMALIES` returns only `4` rows with `0` errors (shrinking `target_last_n_points => 7` output from `7` to `4`). When all `7` target rows are `NULL`, the series **vanishes completely (`0` rows returned, `0` error rows)** on both model versions.
- **Production pattern:** Pair Section 7's `STDDEV_POP` flatline quarantine with a per-series target missingness audit (`COUNTIF(val IS NULL)` plus expected calendar count). In part (c), the audit quarantines `sensor_dead_target` (`7` missing target days) before calling `AI.DETECT_ANOMALIES`, while [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) + `COALESCE(val, 0.0)` restores `store_healthy_gap` to all `7` target rows and catches both the zero-filled drop and the `240.0` spike.

---
## Examples — `%%bigquery` Magics

The same examples using IPython magic commands. Magics let you write SQL directly in notebook cells without Python string wrapping.

Key patterns:
- `%%bigquery` — run SQL, display results inline
- `%%bigquery df` — run SQL, capture results into a pandas DataFrame

### Anomaly detection with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

SELECT time_series_timestamp, time_series_data, is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  TABLE `bq_ai_functions.ai_detect_anomalies_history`,
  TABLE `bq_ai_functions.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
WHERE is_anomaly = TRUE
ORDER BY anomaly_probability DESC
```

---
## Examples — BigFrames

`AI.DETECT_ANOMALIES` has no direct BigFrames equivalent for TimesFM. Use `session.read_gbq_query()` to execute the SQL from BigFrames.

**Note:** `bigframes.ml.forecasting.ARIMAPlus.detect_anomalies()` exists but uses ARIMA_PLUS, not TimesFM.

```python
import bigframes.pandas as bpd

bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

### Running AI.DETECT_ANOMALIES via read_gbq_query

```python
query = f"""
SELECT time_series_timestamp, time_series_data, is_anomaly, anomaly_probability
FROM AI.DETECT_ANOMALIES(
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_history`,
  TABLE `{PROJECT_ID}.{DATASET_ID}.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
ORDER BY time_series_timestamp
"""
df = bpd.read_gbq_query(query)
df.to_pandas()
```
