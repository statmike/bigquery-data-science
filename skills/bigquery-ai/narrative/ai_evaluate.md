> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_evaluate/ai_evaluate.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_evaluate/ai_evaluate.ipynb) · **SQL:** [`bigquery-ai/functions/ai_evaluate/ai_evaluate.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_evaluate/ai_evaluate.sql)

# AI.EVALUATE — BigQuery AI Functions

`AI.EVALUATE` is a table-valued function with two branches. Given `data_col` and `timestamp_col`, it evaluates a **TimesFM forecast** against actual observed values and returns Mean Absolute Error (MAE), Mean Squared Error (MSE), Root Mean Squared Error (RMSE), Mean Absolute Percentage Error (MAPE), Symmetric Mean Absolute Percentage Error (sMAPE), and Mean Absolute Scaled Error (MASE). Given `label_col`, it evaluates **TabFM tabular predictions** against ground-truth labels — from the same training and prediction relations `AI.PREDICT` takes — and returns regression or classification metrics depending on the label column's type.

**When to use it:**
- You want to measure how accurate a forecast is before deploying it
- You need standard forecasting metrics (`MAE`, `RMSE`, `MAPE`, `MASE`, etc.)
- You want to compare different model configurations or context windows
- You can control how much history the model sees with `context_window` (`64–15,360` power-of-two grid on TimesFM 2.5; any integer in `64–14,336` on TimesFM 3.0) and evaluate `horizon` up to `10,000` on both versions
- You want to score a zero-shot TabFM regression or classification setup before rolling it out

**Alternatives:**
- `functions/ai_forecast` (`AI.FORECAST`) — Generate forecasts (no evaluation)
- `functions/ai_detect_anomalies` (`AI.DETECT_ANOMALIES`) — Detect anomalies instead of evaluating accuracy
- `functions/ai_predict` (`AI.PREDICT`) — Generate the TabFM predictions themselves; `AI.EVALUATE` returns aggregate metrics only, never per-row predictions
- `bigquery-ml/functions/evaluation` (`ML.METRICS`) — the sibling project's model-free scorer, and the closest thing to a direct counterpart. The structural difference matters more than the metric lists: **`AI.EVALUATE` regenerates the forecast or prediction internally on every call; `ML.METRICS` scores a saved artifact** you already hold, so it works after the model is gone and returns the same number every time. The two metric sets barely overlap — MAE and MSE are the only names in common (measured once as identical on one saved forecast, with the reproducibility caveat below attached). `AI.EVALUATE` alone gives RMSE, MAPE, sMAPE and MASE; `ML.METRICS` alone gives r², MSLE, median absolute error and explained variance.

**Launch stage:** the TimesFM branch is GA, with the `TimesFM 3.0` model option in Preview. The TabFM branch is Preview per the 2026-08-31 BigQuery release note, though the reference page carries no Preview banner.

**Multi-fold rolling-origin backtesting:** `AI.EVALUATE` scores a single univariate holdout split without prediction intervals or external covariates. When you need multi-fold rolling-origin evaluation across reporting lags, covariates, Forecast Value Added (FVA), and out-of-fold (OOF) prediction-interval calibration, call `AI.FORECAST` with composite series and fold IDs as shown in `workflows/timesfm_backtesting` (TimesFM Rolling-Origin Backtesting).

**Featured in:** `workflows/time_series_intelligence` (Time Series Intelligence) | `workflows/timesfm_backtesting` (TimesFM Rolling-Origin Backtesting) | `workflows/tabular_prediction` (Zero-Shot Tabular Prediction) | `workflows/rare_fraud_detection` (Rare-Event Fraud Detection)

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-evaluate) | [`GAP_FILL` reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) | `setup` (Setup guide)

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

### Two syntaxes, one function

The arguments you pass select the branch:

| Arguments | Branch | What gets evaluated |
|---|---|---|
| `data_col` + `timestamp_col` (optional `model`, `id_cols`, `horizon`, `context_window`) | **TimesFM** | a forecast generated from the history relation, scored against the actuals relation |
| `label_col` (optional `model`, `n_ensembles`) | **TabFM** | tabular predictions scored against ground-truth labels, from the same two relations `AI.PREDICT` takes |

The branches are mutually exclusive. Supplying arguments from both raises `AI.EVALUATE expects either timestamp_col and data_col to be provided for TimesFM forecasting tasks, or label_col for tabular classification/regression tasks.`

Examples 1–4 use the TimesFM branch; examples 5–7 use the TabFM branch. Neither branch needs a connection, a `CREATE MODEL`, or an endpoint.

### Setup: Split data into history and actuals

For the TimesFM branch, `AI.EVALUATE` needs two inputs:
1. **History** — used to generate a forecast
2. **Actuals** — the real values to compare the forecast against

We split existing time series data at a cutoff date.

```python
# Create full time series
query = f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` AS
WITH dates AS (
  SELECT date FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-12-31')) AS date
)
SELECT date,
  GREATEST(0, 1000 + EXTRACT(DAYOFYEAR FROM date) * 2
    + CASE EXTRACT(DAYOFWEEK FROM date) WHEN 1 THEN -200 WHEN 7 THEN 300 ELSE 0 END
    + CAST(100 * (RAND() - 0.5) AS INT64)
  ) AS daily_sales
FROM dates
'''
client.query(query).result()
print('Full time series created (365 days)')
```

### 1. Basic evaluation

Split at November 1 — use Jan-Oct as history, Nov-Dec as actuals.

Every TimesFM example in this notebook pins `model => 'TimesFM 2.5'`. The argument is optional: the default is TimesFM 2.5, and `'TimesFM 3.0'` (Preview) is the other accepted value. An unpinned call evaluates whatever version is current, so any metric you record from one can shift without your query changing. Pin the version whenever the number matters.

Pinning is not the same as reproducibility, though. `AI.EVALUATE` returns a different answer on a minority of runs even with `model` **and** `context_window` both pinned and the query cache off — measured at 2 of 16 runs on a deterministic synthetic series, a ~32% swing in `mean_absolute_error`. The majority value is the correct one: it matches MAE computed by hand from `AI.FORECAST` output over the same history and horizon. `AI.FORECAST` is the steadier of the two but not bit-stable either — with the cache off, 10 pinned TimesFM 2.5 runs on one synthetic series produced 2 distinct forecast vectors (9 + 1) differing in the third significant figure; 10 TimesFM 3.0 runs produced 2 (7 + 3) that differ only from the seventh. So pin `model` to protect against a future default move, and **materialize the metric once** rather than re-running this function whenever the number has to be defensible.

```python
query = f'''
SELECT *
FROM AI.EVALUATE(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  model => 'TimesFM 2.5'
)
'''
df = client.query(query).to_dataframe()
for col in ['mean_absolute_error', 'root_mean_squared_error', 'mean_absolute_percentage_error']:
    print(f'{col}: {df.iloc[0][col]:.2f}')
df
```

### 2. Limiting the forecast horizon

Evaluate only the first N forecasted time steps.

```python
query = f'''
SELECT *
FROM AI.EVALUATE(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14,  -- evaluate only first 14 days
  model => 'TimesFM 2.5'
)
'''
client.query(query).to_dataframe()
```

### 3. Comparing TimesFM model versions

Evaluate the same data with both accepted versions — TimesFM 2.5 (the default) and TimesFM 3.0 (Preview). The newer version is not automatically the more accurate one on a given series, and the base table here is `RAND()`-generated, so the gap and even its direction move between runs — the cell computes and prints which version wins rather than stating it.

On this branch the two versions take the same arguments and share nearly identical reach: both support `horizon` in `[1, 10000]`, while TimesFM 3.0 reads up to `14,336` history points (any integer `context_window` in `[64, 14336]`, compared to TimesFM 2.5's `15,360` cap). Multivariate evaluation is not available — `AI.EVALUATE` has no `target_cols` argument, so a multivariate `AI.FORECAST` is scored one target at a time (or via `ML.METRICS` as shown in `functions/ai_forecast` (`AI.FORECAST`) section 10).

```python
# TimesFM 2.5
query_25 = f'''
SELECT 'TimesFM 2.5' AS model,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse,
  ROUND(mean_absolute_percentage_error, 4) AS mape
FROM AI.EVALUATE(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales', timestamp_col => 'date',
  horizon => 30, model => 'TimesFM 2.5'
)
'''

# TimesFM 3.0 (Preview)
query_30 = f'''
SELECT 'TimesFM 3.0' AS model,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse,
  ROUND(mean_absolute_percentage_error, 4) AS mape
FROM AI.EVALUATE(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales', timestamp_col => 'date',
  horizon => 30, model => 'TimesFM 3.0'
)
'''

df_25 = client.query(query_25).to_dataframe()
df_30 = client.query(query_30).to_dataframe()
import pandas as pd

comparison = pd.concat([df_25, df_30]).reset_index(drop=True)
best = comparison.loc[comparison['mae'].idxmin()]
other = comparison.loc[comparison['mae'].idxmax()]
gap = (other['mae'] - best['mae']) / other['mae']
print(f"Lower MAE on this series: {best['model']} "
      f"({best['mae']} vs {other['mae']} — {gap:.1%} lower)")
comparison
```

### 4. Setting the context window

The `context_window` controls how many historical time points the model uses. Compare evaluation metrics across different context sizes to find the best fit for your data.

Supported values:
- **TimesFM 2.5:** fixed power-of-two grid `64, 128, 256, 512, 1024, 2048, 4096, 8192, 15360` — auto-selects the smallest window covering the history when unspecified
- **TimesFM 3.0:** any integer in `[64, 14336]` — passes all available historical points up to `14,336` when unspecified; pass an explicit smaller value when capping a longer history to control token spend

The legal set depends on the model, so `context_window` and `model` belong together — the sweep below pins `model => 'TimesFM 2.5'`. The four windows it uses are legal on both versions; `15360` is 2.5-only (`3.0` caps at `14,336`), while any integer off the 2.5 power-of-two grid (such as `96` or `100`) is rejected on 2.5 but accepted on 3.0. A window larger than the history you pass in is not an error — the model simply sees all of it, and the metrics stop changing once the window covers the whole relation.

```python
import pandas as pd

results = []
for cw in [64, 128, 256, 512]:
    query = f'''
    SELECT {cw} AS context_window,
      ROUND(mean_absolute_error, 2) AS mae,
      ROUND(root_mean_squared_error, 2) AS rmse,
      ROUND(mean_absolute_percentage_error, 4) AS mape
    FROM AI.EVALUATE(
      (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date < '2024-11-01'),
      (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date >= '2024-11-01'),
      data_col => 'daily_sales', timestamp_col => 'date',
      horizon => 30, context_window => {cw}, model => 'TimesFM 2.5'
    )
    '''
    results.append(client.query(query).to_dataframe())

pd.concat(results).reset_index(drop=True)
```

### 4b. How `NULL`s in history and actuals affect TimesFM metrics

Before trusting a backtest score from `AI.EVALUATE`, check for `NULL`s and missing dates in **both** input relations. **Empirically verified live against BigQuery**, `AI.EVALUATE` handles missing values differently in history vs. actuals:

- **Trailing `NULL`s in history** are forward flat-filled (just like `AI.FORECAST`), flattening the forecast baseline and inflating `MAE` by an order of magnitude (`11x–22x`).
- **`NULL` or omitted rows in actuals** are **silently excluded** before computing `MAE`, `RMSE`, and `MAPE` (matching hand-computed dropped-row metrics rather than interpolating), and a series whose actuals are **all `NULL` vanishes completely (`0` rows returned, no `ai_evaluate_status` row)**.

The stateless cell below verifies both rules live across `TimesFM 2.5` and `TimesFM 3.0` and confirms exact parity against hand-computed dropped-row `MAE` from `AI.FORECAST`.

```python
# Stateless live proof: trailing history NULL MAE inflation + silent actuals exclusion (TimesFM 2.5 & 3.0)
no_cache = bigquery.QueryJobConfig(use_query_cache=False)

eval_null_template = '''
WITH base AS (
  SELECT
    d,
    DATE_ADD(DATE '2025-01-01', INTERVAL d DAY) AS dt,
    100.0 + 1.0 * d + 15.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
),
hist_cases AS (
  SELECT '1_clean_baseline' AS case_id, dt, val FROM base WHERE d < 60
  UNION ALL
  -- Days 57-59 NULL right after a natural weekly trough -> forward flat-fills the trough
  SELECT '2_trailing_hist_nulls', dt, IF(d BETWEEN 57 AND 59, NULL, val) FROM base WHERE d < 60
  UNION ALL
  SELECT '3_actuals_3_nulls', dt, val FROM base WHERE d < 60
  UNION ALL
  SELECT '4_actuals_3_omitted', dt, val FROM base WHERE d < 60
  UNION ALL
  SELECT '5_actuals_all_null', dt, val FROM base WHERE d < 60
),
actual_cases AS (
  SELECT '1_clean_baseline' AS case_id, dt, val FROM base WHERE d >= 60
  UNION ALL
  SELECT '2_trailing_hist_nulls', dt, val FROM base WHERE d >= 60
  UNION ALL
  -- 3 days NULL + day 66 shifted by +25 so dropped-row MAE stands out clearly
  SELECT '3_actuals_3_nulls', dt, IF(d IN (60, 62, 64), NULL, IF(d = 66, val + 25.0, val)) FROM base WHERE d >= 60
  UNION ALL
  SELECT '4_actuals_3_omitted', dt, IF(d = 66, val + 25.0, val) FROM base WHERE d >= 60 AND d NOT IN (60, 62, 64)
  UNION ALL
  SELECT '5_actuals_all_null', dt, CAST(NULL AS FLOAT64) FROM base WHERE d >= 60
),
eval_out AS (
  SELECT
    case_id,
    ROUND(mean_absolute_error, 4) AS mae,
    ROUND(root_mean_squared_error, 4) AS rmse,
    ROUND(mean_absolute_percentage_error, 4) AS mape,
    ai_evaluate_status AS status
  FROM AI.EVALUATE(
    (SELECT * FROM hist_cases),
    (SELECT * FROM actual_cases),
    data_col => 'val',
    timestamp_col => 'dt',
    id_cols => ['case_id'],
    horizon => 7,
    model => '{model_name}'
  )
),
fcst AS (
  SELECT DATE(forecast_timestamp) AS dt, forecast_value
  FROM AI.FORECAST(
    (SELECT dt, val FROM base WHERE d < 60),
    data_col => 'val',
    timestamp_col => 'dt',
    horizon => 7,
    model => '{model_name}'
  )
),
hand_check AS (
  SELECT
    '6_hand_dropped_4_actuals' AS case_id,
    ROUND(AVG(ABS(a.val - f.forecast_value)), 4) AS mae,
    ROUND(SQRT(AVG(POW(a.val - f.forecast_value, 2))), 4) AS rmse,
    ROUND(AVG(ABS(a.val - f.forecast_value) / ABS(a.val)) * 100.0, 4) AS mape,
    CAST(NULL AS STRING) AS status
  FROM actual_cases AS a
  JOIN fcst AS f USING (dt)
  WHERE a.case_id = '3_actuals_3_nulls' AND a.val IS NOT NULL
)
SELECT
  '{model_name}' AS model,
  c.case_id,
  e.mae,
  e.rmse,
  e.mape,
  IF(e.case_id IS NULL, 'VANISHED (0 rows)', COALESCE(e.status, 'OK (NULL)')) AS result_state
FROM (SELECT DISTINCT case_id FROM hist_cases) AS c
LEFT JOIN eval_out AS e USING (case_id)
UNION ALL
SELECT '{model_name}', case_id, mae, rmse, mape, 'HAND CHECK (dropped-row)' FROM hand_check
ORDER BY case_id
'''

eval_frames = [
    client.query(eval_null_template.format(model_name=m), job_config=no_cache).to_dataframe()
    for m in ['TimesFM 2.5', 'TimesFM 3.0']
]
print('=== Live AI.EVALUATE NULL behavior: trailing history flat-fill vs. silent actuals exclusion ===')
display(pd.concat(eval_frames, ignore_index=True))
```

**What the live output confirms (both `TimesFM 2.5` and `TimesFM 3.0`):**

- **Trailing history `NULL`s inflate `MAE` by more than an order of magnitude:** Leaving the last `3` historical days `NULL` right after a weekly trough inflates `MAE` by **`12.9x`** on `TimesFM 2.5` (`1.1043` to `14.2055`) and **`16.5x`** on `TimesFM 3.0` (`0.5327` to `8.7962`) — with `ai_evaluate_status` still `NULL` (`OK`).
- **`NULL` and omitted actuals are silently excluded before scoring:** `3_actuals_3_nulls`, `4_actuals_3_omitted`, and `6_hand_dropped_4_actuals` match to 4 decimal places (`7.0528` `MAE` on `TimesFM 2.5`; `6.8269` `MAE` on `TimesFM 3.0`). Meanwhile, `5_actuals_all_null` **vanishes completely (`0` rows returned, no error status)**.
- **Production preparation rule:** Trim trailing `NULL` target rows from history so flat-filling never poisons the forecast origin, and fill zero-demand closure days explicitly with [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) + `COALESCE(val, 0)` in actuals so closed days are scored honestly instead of silently dropped from `MAE`.

### 5. TabFM: evaluating a regression prediction

Passing `label_col` instead of `data_col` and `timestamp_col` switches to the TabFM branch. The two positional relations become a **training** relation and a **prediction** relation — exactly the pair `AI.PREDICT` takes — and TabFM learns the task in-context, with no `CREATE MODEL` and no connection.

The label column's type picks the task. `body_mass_g` is `FLOAT64`, so this is regression and six metrics come back: `mean_absolute_error`, `mean_squared_error`, `mean_squared_log_error`, `median_absolute_error`, `r2_score`, and `explained_variance`.

- `label_col` is **required** on `AI.EVALUATE`, while `AI.PREDICT` defaults it to `'label'` — the same call that works there fails here if you drop it
- The prediction relation must carry the ground-truth label column; that is what the metrics are computed against
- Hand this identical relation pair and the identical `label_col` to `AI.PREDICT` and these metrics describe that run
- The split uses `FARM_FINGERPRINT`, not `RAND()`, so the same rows land in the same partition on every run — 239 training rows and 94 held-out rows
- **Model version, ensembles & billing (TabFM 1.1):** optional `model => 'TabFM 1.1' | 'TabFM 1.0'` (default `'TabFM 1.1'`) and `n_ensembles => INT64` (`[1, 32]`, default `4`, TabFM 1.1 only; example 7). TabFM 1.1 supports up to **`80,000` sampled training rows** and **`128` feature columns** at `~1–3 seconds` interactive latency; active token billing (effective `2026-11-17`) appears per job in `INFORMATION_SCHEMA.JOBS.gen_ai_stats` under `endpoint = 'TabFM-1.1'` (or `'TabFM-1.0'`).

```python
query = """
WITH penguins AS (
  SELECT
    species, island, culmen_length_mm, culmen_depth_mm, flipper_length_mm, sex, body_mass_g,
    IF(ABS(MOD(FARM_FINGERPRINT(FORMAT('%t', t)), 10)) < 7, 'TRAIN', 'TEST') AS split
  FROM `bigquery-public-data.ml_datasets.penguins` AS t
  WHERE body_mass_g IS NOT NULL AND sex IN ('MALE', 'FEMALE')
)
SELECT *
FROM AI.EVALUATE(
  (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TRAIN'),
  (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TEST'),
  label_col => 'body_mass_g'
)
"""
df = client.query(query).to_dataframe()
print(f'Metrics returned: {list(df.columns)}')
df
```

### 6. TabFM: evaluating a classification prediction

Same two relations, same call — only `label_col` changes. `sex` is a `STRING`, so TabFM evaluates classification and returns four metrics instead of six.

`precision`, `recall`, and `f1_score` are **macro-averaged across classes** *when the label column is a `STRING`*: the metric is computed per class and then averaged with equal weight, so a rare class counts exactly as much as a common one. **A `BOOL` label is not averaged at all** — it is scored as binary, reporting the positive (`TRUE`) class alone. Same rows, same predictions, different numbers: measured side by side in `bigquery-ml/functions/evaluation` (Evaluation Without a Model), where an imbalanced problem reads precision **0.5217** as `BOOL` and **0.7609** as `STRING`. `accuracy` is the plain fraction of correct predictions across all rows and is identical under either type. There is no `log_loss` and no `roc_auc` here — `ML.EVALUATE` on a trained classification model returns those two, the TabFM branch does not.

**Limits (TabFM 1.1):** up to `80,000` sampled training rows, at most **`128` feature columns** (up from 50), and at most `10` classes. Both are documented on the `AI.PREDICT` reference page and are not restated on the `AI.EVALUATE` page, but the TabFM branch runs the same model on the same inputs. Penguins has 6 feature columns, and `sex` has 2 classes.

```python
query = """
WITH penguins AS (
  SELECT
    species, island, culmen_length_mm, culmen_depth_mm, flipper_length_mm, sex, body_mass_g,
    IF(ABS(MOD(FARM_FINGERPRINT(FORMAT('%t', t)), 10)) < 7, 'TRAIN', 'TEST') AS split
  FROM `bigquery-public-data.ml_datasets.penguins` AS t
  WHERE body_mass_g IS NOT NULL AND sex IN ('MALE', 'FEMALE')
)
SELECT *
FROM AI.EVALUATE(
  (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TRAIN'),
  (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TEST'),
  label_col => 'sex'
)
"""
df = client.query(query).to_dataframe()
print(f'Metrics returned: {list(df.columns)}')
df
```

### 7. TabFM: pinning `model` and tuning `n_ensembles`

The TabFM branch accepts optional `model` and `n_ensembles` arguments alongside `label_col`:

```sql
AI.EVALUATE(
  { TABLE TRAINING_TABLE | (TRAINING_QUERY) },
  { TABLE PREDICTION_TABLE | (PREDICTION_QUERY) },
  label_col => 'LABEL_COL'
  [, model => 'TabFM 1.1' | 'TabFM 1.0']
  [, n_ensembles => INT64]
)
```

- `model` defaults to `'TabFM 1.1'` and also accepts `'TabFM 1.0'`.
- `n_ensembles` accepts `[1, 32]` (default `4`, **TabFM 1.1 only**) and scales billed tokens linearly (`1x`, `4x`, `8x`) in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`. Passing `n_ensembles` with `model => 'TabFM 1.0'` fails at analysis time with `Ensemble is not supported for model TabFM 1.0.`.

Even with explicit `model` pinning, `AI.EVALUATE` still runs a fresh TabFM inference pass on every call and omits per-row predictions, `roc_auc`, and per-slice breakdowns. When you already need predictions, materialize `AI.PREDICT` once and score that table with `bigquery-ml/functions/evaluation` (`ML.METRICS`) to avoid paying TabFM token billing twice and to compute sliced (`segment_by_cols`) or custom-cutoff metrics (or `roc_auc` over `predicted_<label>_probs`).

The cell below evaluates the penguins regression split (`239` training rows × `7` columns + `94` evaluation rows × `6` feature columns = `2,237` input tokens and `94` output tokens per pass) across `TabFM 1.0` and `TabFM 1.1` (`n_ensembles` `1`, default `4`, and `8`) alongside `gen_ai_stats` token counts.

```python
import time

base_eval_sql = """
WITH penguins AS (
  SELECT
    species, island, culmen_length_mm, culmen_depth_mm, flipper_length_mm, sex, body_mass_g,
    IF(ABS(MOD(FARM_FINGERPRINT(FORMAT('%t', t)), 10)) < 7, 'TRAIN', 'TEST') AS split
  FROM `bigquery-public-data.ml_datasets.penguins` AS t
  WHERE body_mass_g IS NOT NULL AND sex IN ('MALE', 'FEMALE')
)
SELECT *
FROM AI.EVALUATE(
  (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TRAIN'),
  (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TEST'),
  label_col => 'body_mass_g'{extra_args}
)
"""

configs = [
    ('TabFM 1.0 (pinned)', ", model => 'TabFM 1.0'"),
    ('TabFM 1.1 (n_ensembles=1)', ", model => 'TabFM 1.1', n_ensembles => 1"),
    ('TabFM 1.1 (default / 4)', ", model => 'TabFM 1.1'"),
    ('TabFM 1.1 (n_ensembles=8)', ", model => 'TabFM 1.1', n_ensembles => 8"),
]

no_cache = bigquery.QueryJobConfig(use_query_cache=False)
runs = []
for label, extra in configs:
    t0 = time.time()
    job = client.query(base_eval_sql.format(extra_args=extra), job_config=no_cache)
    row = job.to_dataframe().iloc[0]
    runs.append({
        'config': label,
        'job_id': job.job_id,
        'latency_s': round(time.time() - t0, 2),
        'mae': round(float(row['mean_absolute_error']), 2),
        'r2_score': round(float(row['r2_score']), 4),
    })

id_list = ', '.join(f"'{r['job_id']}'" for r in runs)
stats_sql = f"""
SELECT
  job_id,
  es.endpoint,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-us`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({id_list})
  AND statement_type != 'SCRIPT'
  AND es.endpoint LIKE 'TabFM%'
"""
stats_df = pd.DataFrame()
for _ in range(8):
    time.sleep(2)
    stats_df = client.query(stats_sql).to_dataframe()
    if len(stats_df) >= len(runs):
        break

summary = pd.DataFrame(runs).merge(stats_df, on='job_id', how='left').drop(columns=['job_id'])
base_in = int(summary['billed_input_tokens'].min())
summary['token_scale'] = summary['billed_input_tokens'].apply(
    lambda x: f'{int(round(x / base_in))}x' if pd.notna(x) else None
)
display(summary)

# Analysis-time guard: n_ensembles is rejected on TabFM 1.0
try:
    client.query(
        base_eval_sql.format(extra_args=", model => 'TabFM 1.0', n_ensembles => 4"),
        job_config=no_cache,
    ).result()
except Exception as e:
    print('TabFM 1.0 + n_ensembles ->', str(e).splitlines()[0])
```

### Two branches, two output shapes

| | TimesFM branch | TabFM branch |
|---|---|---|
| Selected by | `data_col` + `timestamp_col` | `label_col` |
| Model & tuning args | `model` (`'TimesFM 2.5'` / `'TimesFM 3.0'`), `id_cols`, `horizon`, `context_window` | `model` (`'TabFM 1.1'` / `'TabFM 1.0'`), `n_ensembles` (`1`–`32`, TabFM 1.1 only) |
| Rows returned | one per `id_cols` combination, one when `id_cols` is omitted | always one |
| Numeric metrics | `mean_absolute_error`, `mean_squared_error`, `root_mean_squared_error`, `mean_absolute_percentage_error`, `symmetric_mean_absolute_percentage_error`, `mean_absolute_scaled_error` | `mean_absolute_error`, `mean_squared_error`, `mean_squared_log_error`, `median_absolute_error`, `r2_score`, `explained_variance` |
| Categorical metrics | — | `precision`, `recall`, `accuracy`, `f1_score` |
| Status column | `ai_evaluate_status` — NULL on success | none |

Only the TimesFM branch returns `ai_evaluate_status`. On success it is **NULL**, not an empty string; on failure it carries the error string for that series, such as `The time series data is too short.` for a series with fewer than 3 data points. Per-series failures are therefore reported in the output rather than failing the query.

Select the failures with `WHERE ai_evaluate_status IS NOT NULL`. `= ''` matches nothing and `<> ''` silently drops every successful series, because a comparison against NULL evaluates to NULL rather than TRUE. The sibling functions are not consistent here: `ai_forecast_status` comes back as a zero-length empty string on success, so a predicate written for one function does not port to the other.

The TabFM branch has no status column at all: the query either returns its single row of metrics or fails outright. The two branches also share only two metric names (`mean_absolute_error` and `mean_squared_error`), so a query written against one branch's output cannot be pointed at the other.

---
## Examples — `%%bigquery` Magics

The same examples using IPython magic commands. Magics let you write SQL directly in notebook cells without Python string wrapping.

Key patterns:
- `%%bigquery` — run SQL, display results inline
- `%%bigquery df` — run SQL, capture results into a pandas DataFrame

### Evaluation with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

SELECT
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse,
  ROUND(mean_absolute_percentage_error, 4) AS mape,
  ROUND(symmetric_mean_absolute_percentage_error, 4) AS smape
FROM AI.EVALUATE(
  (SELECT * FROM `bq_ai_functions.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `bq_ai_functions.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 30,
  model => 'TimesFM 2.5'
)
```

---
## Examples — BigFrames

`bigframes.bigquery.ai.evaluate()` (available in `bigframes 2.51.0`, alongside `bigframes.bigquery.ai.predict()`) wraps `AI.EVALUATE`, though in `bigframes 2.51.0` its TabFM mode (`label_col`) does not forward `model` and does not expose `n_ensembles`. Execute the SQL directly via `bpd.read_gbq_query()` (as shown below) or `%%bigquery` when pinning TabFM `model`, setting `n_ensembles`, or pairing `WITH` splits.

**Note:** `bigframes.ml.forecasting.ARIMAPlus.evaluate()` exists but uses ARIMA_PLUS, not TimesFM.

```python
import bigframes.pandas as bpd

bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

### Running AI.EVALUATE via read_gbq_query

```python
query = f"""
SELECT *
FROM AI.EVALUATE(
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `{PROJECT_ID}.{DATASET_ID}.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 30,
  model => 'TimesFM 2.5'
)
"""
df = bpd.read_gbq_query(query)
df.to_pandas()
```
