> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_predict/ai_predict.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_predict/ai_predict.ipynb) · **SQL:** [`bigquery-ai/functions/ai_predict/ai_predict.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_predict/ai_predict.sql)

# AI.PREDICT — BigQuery AI Functions

`AI.PREDICT` is a **table-valued function** that performs regression and classification on structured data with **TabFM**, Google's pre-trained tabular foundation model. Hand it a training input and a prediction input in the same query and it returns predictions — there is no `CREATE MODEL`, no training job, no connection, no endpoint, and no model object to manage or clean up.

**When to use it:**
- Get a baseline prediction on a tabular dataset without training or tuning anything
- Score a small table ad hoc, where standing up and maintaining a model isn't worth the effort
- Prototype a predictive feature in SQL before deciding whether a trained model is justified

**Alternatives:**
- `functions/ai_forecast` (`AI.FORECAST`) — the built-in TimesFM model for time series: use it when you are extending a value forward in time rather than labeling rows
- `functions/ai_evaluate` (`AI.EVALUATE`) — the companion metrics function; its TabFM branch takes the same training and prediction inputs and returns accuracy metrics instead of predictions
- `bigquery-ml/functions/evaluation` (`ML.METRICS`) — model-free deterministic evaluation over a materialized prediction table: save `AI.PREDICT` output once and score it with `ML.METRICS` to get reproducible regression or classification metrics without paying for a second TabFM inference pass
- `CREATE MODEL` plus `ML.PREDICT` in `bigquery-ml/models` (`../bigquery-ml/models/`) — trained BigQuery ML models: use them when you need a persisted, reusable model, more than 128 features (or more than 80,000 sampled training rows), more than 10 classes, explainability, or control over the algorithm and its hyperparameters

**The task type comes from the label column's type, not from an argument:** a `STRING` or `BOOL` label runs classification, and an `INT64`, `FLOAT64`, `NUMERIC`, or `BIGNUMERIC` label runs regression. A categorical label stored as `0`/`1` therefore runs as regression — cast it to `STRING` first. Example 6 runs one label both ways and prints what each call returns.

**Preview (TabFM 1.1, verified 2026-12-01):** TabFM 1.1 supports up to 128 feature columns, 80,000 sampled training rows, and 10 classes, and returns in ~1–2 seconds. Feature and label columns must be `STRING`, `BOOL`, `INT64`, `FLOAT64`, `NUMERIC`, or `BIGNUMERIC`; `DATE`, `TIMESTAMP`, `BYTES`, `JSON`, `GEOGRAPHY`, `ARRAY`, and `STRUCT` are rejected. Repeated uncached calls produce bit-identical predictions (0 of 64 rows moved in example 7), though you should still materialize predictions into a table to avoid paying active TabFM token billing twice and to stay insulated from future silent model version upgrades. `NULL` feature handling remains undocumented; examples 5 through 8 verify the feature cap, column types, determinism, `NULL` features, scale, latency, and live token billing.

**Featured in:** `workflows/tabular_prediction` (Zero-Shot Tabular Prediction) | `workflows/metric_diagnostics` (Metric Diagnostics) | `workflows/data_enrichment` (Data Enrichment)

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-predict) | `setup` (Setup guide)

---
## Setup

Set your project and location, and authenticate.

> `AI.PREDICT` needs no connection, no `CREATE MODEL`, and no dataset — it uses your end-user credentials and runs the built-in TabFM model inside BigQuery. See the `setup` (Setup Reference) for details.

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

# Register %%bigquery cell magic (auto-loaded in Colab, needed elsewhere)
%load_ext bigquery_magics
```

---
## Examples — SQL

Progressive examples from simplest to most advanced. `AI.PREDICT(TRAINING_INPUT, PREDICTION_INPUT [, label_col => 'LABEL_COL'])` is a table-valued function, so it goes in `FROM`. It returns the prediction input's columns plus `predicted_<label>`, and for classification also `predicted_<label>_probs`.

### Setup: A deterministic train/test split

Every example below splits `bigquery-public-data.ml_datasets.penguins` the same way: hash the whole row with `FARM_FINGERPRINT(TO_JSON_STRING(p))`, keep buckets 0-7 for training and buckets 8-9 as holdout.

The official examples use `RAND() <= 0.8` inside a CTE that is referenced twice. BigQuery does not guarantee that a CTE is evaluated once, so a row can land in both splits or in neither. A row hash is stable across references and across runs. Penguins has no primary key, so the same hash doubles as the `row_id` used to join predictions back to their actual values.

The cell below creates nothing — it just reports the split and confirms the hash is unique per row.

```python
query = """
WITH penguins AS (
  SELECT
    p.*,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
)
SELECT
  COUNT(*) AS rows_total,
  COUNT(DISTINCT row_id) AS distinct_row_ids,
  COUNTIF(split_bucket < 8) AS training_rows,
  COUNTIF(split_bucket >= 8) AS holdout_rows
FROM penguins
"""
client.query(query).to_dataframe()
```

### 1. Regression — predict body mass

`body_mass_g` is `FLOAT64`, so `AI.PREDICT` runs a regression and returns `predicted_body_mass_g` with the same type.

The training input carries the six feature columns plus the label. The prediction input drops the label and carries `row_id` instead: the prediction input may hold columns that are not in the training data, and they pass straight through to the output — which is what makes the join back to the actual values possible. Holding the label out of the prediction input also keeps the answer out of the model's view; the official examples leave it in.

Verified 2026-09-02: the reference page describes passthrough columns as coming from the *training* input, while the rows that come back carry the *prediction* input's columns — which is what the `row_id` join below relies on. Put the join key on the prediction side.

```python
query = """
WITH penguins AS (
  SELECT
    p.*,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
),
predictions AS (
  SELECT *
  FROM AI.PREDICT(
    -- Training data: features + label, no row_id
    (SELECT * EXCEPT(row_id, split_bucket) FROM penguins WHERE split_bucket < 8),
    -- Prediction data: features + row_id, label removed
    (SELECT * EXCEPT(row_id, split_bucket, body_mass_g), row_id FROM penguins WHERE split_bucket >= 8),
    label_col => 'body_mass_g')
)
SELECT
  h.species,
  h.island,
  h.body_mass_g AS actual_body_mass_g,
  pr.predicted_body_mass_g,
  ROUND(pr.predicted_body_mass_g - h.body_mass_g, 1) AS error_g
FROM predictions AS pr
JOIN penguins AS h USING (row_id)
ORDER BY h.row_id
LIMIT 10
"""
client.query(query).to_dataframe()
```

### 2. Binary classification — predict `sex` and read the probabilities

A `STRING` label switches the task to classification. Alongside `predicted_sex`, `AI.PREDICT` returns `predicted_sex_probs`, an `ARRAY<STRUCT<label STRING, prob FLOAT64>>` holding every candidate class and its probability. The `label` subfield is always `STRING`, even when the label column is `BOOL`.

`CROSS JOIN UNNEST` flattens that array into one row per class, which is the clearest way to see its shape. Example 3 shows the other idiom: a scalar subquery that pulls one class out and keeps one row per prediction.

`sex` holds three values in this table — `MALE`, `FEMALE`, and a literal `.` placeholder — plus NULLs. Filtering down to the two real classes is a label-cleaning step you own; `AI.PREDICT` does not do it for you.

```python
query = """
WITH penguins AS (
  SELECT
    p.*,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE sex IN ('MALE', 'FEMALE')
),
predictions AS (
  SELECT *
  FROM AI.PREDICT(
    (SELECT * EXCEPT(row_id, split_bucket) FROM penguins WHERE split_bucket < 8),
    (SELECT * EXCEPT(row_id, split_bucket, sex), row_id FROM penguins WHERE split_bucket >= 8),
    label_col => 'sex')
)
SELECT
  h.species,
  h.body_mass_g,
  h.sex AS actual_sex,
  pr.predicted_sex,
  probs.label AS class_label,
  ROUND(probs.prob, 6) AS class_prob
FROM predictions AS pr
JOIN penguins AS h USING (row_id)
CROSS JOIN UNNEST(pr.predicted_sex_probs) AS probs
ORDER BY h.row_id, class_prob DESC
LIMIT 10
"""
client.query(query).to_dataframe()
```

### 3. Multi-class — predict `species`, and the 10-class ceiling

Three classes, same call shape. A scalar subquery over `predicted_species_probs` pulls the probability of the winning class, giving one confidence value per row instead of one row per class.

Penguin species is very nearly a pure function of the body measurements, so accuracy lands at or near 1.0 and confidence sits at near-certainty. That is a property of this dataset, not evidence that TabFM is accurate on yours — a problem this separable is also solved by a two-line logistic regression. Read degenerate metrics as a signal to find a harder test set, not as a result worth reporting.

Classification is capped at **10 distinct label values**. That cap is checked when the query runs rather than when it is analyzed, so a too-wide label fails a few seconds in, after the query has started. The second block forces the error by turning `flipper_length_mm` into a per-millimeter string label.

```python
query = """
WITH penguins AS (
  SELECT
    p.*,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
),
predictions AS (
  SELECT *
  FROM AI.PREDICT(
    (SELECT * EXCEPT(row_id, split_bucket) FROM penguins WHERE split_bucket < 8),
    (SELECT * EXCEPT(row_id, split_bucket, species), row_id FROM penguins WHERE split_bucket >= 8),
    label_col => 'species')
)
SELECT
  COUNT(*) AS holdout_rows,
  COUNT(DISTINCT h.species) AS classes_in_holdout,
  COUNTIF(pr.predicted_species = h.species) AS correct,
  ROUND(COUNTIF(pr.predicted_species = h.species) / COUNT(*), 4) AS accuracy,
  ROUND(MIN((SELECT prob FROM UNNEST(pr.predicted_species_probs) WHERE label = pr.predicted_species)), 4) AS min_confidence
FROM predictions AS pr
JOIN penguins AS h USING (row_id)
"""
display(client.query(query).to_dataframe())

# More than 10 distinct label values: rejected once the query starts running
too_many_classes = """
WITH penguins AS (
  SELECT
    p.culmen_length_mm,
    p.culmen_depth_mm,
    p.body_mass_g,
    CAST(CAST(p.flipper_length_mm AS INT64) AS STRING) AS flipper_mm,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE flipper_length_mm IS NOT NULL AND body_mass_g IS NOT NULL
)
SELECT *
FROM AI.PREDICT(
  (SELECT * EXCEPT(split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(split_bucket, flipper_mm) FROM penguins WHERE split_bucket >= 8),
  label_col => 'flipper_mm')
"""
try:
    client.query(too_many_classes).result()
except Exception as e:
    print('Too many classes ->', str(e).splitlines()[0])
```

### 4. `label_col` defaults to a column named `label`

`label_col` is optional. When the training input already has a column literally named `label`, drop the argument — the two positional table arguments are all `AI.PREDICT` needs. The output column follows the label name, so it comes back as `predicted_label`.

Its companion is stricter: on `AI.EVALUATE`'s TabFM branch, `label_col` is **required** even when the column is named `label` (verified 2026-09-01 — omitting it returns `AI.EVALUATE expects either timestamp_col and data_col ... or label_col`).

```python
query = """
WITH penguins AS (
  SELECT
    p.* EXCEPT(body_mass_g),
    p.body_mass_g AS label,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
)
SELECT species, island, sex, predicted_label
FROM AI.PREDICT(
  (SELECT * EXCEPT(split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(split_bucket, label) FROM penguins WHERE split_bucket >= 8))
ORDER BY predicted_label DESC
LIMIT 10
"""
client.query(query).to_dataframe()
```

### 5. The limits — `128` feature columns (TabFM 1.1), and six allowed column types

Both of these are enforced while the query is analyzed, so they fail instantly and cost nothing: no model inference runs.

- **`128` feature columns (expanded from `50` in TabFM 1.1 on `2026-11-23`).** The first block tests `128` synthetic features (succeeds in ~1s) and `129` features (rejected immediately at query analysis time). The old `50`-column cap no longer binds.
- **Column types.** Feature and label columns must be `STRING`, `BOOL`, `INT64`, `FLOAT64`, `NUMERIC`, or `BIGNUMERIC`. `DATE`, `TIMESTAMP`, `BYTES`, `JSON`, `GEOGRAPHY`, `ARRAY`, and `STRUCT` are all rejected (verified live). The second block adds a `DATE` column and shows the rejection; the third `EXTRACT`s that date into integer parts and runs.

Encoding a date is a modeling decision as much as a workaround. Year, month, and day-of-week are periodic features; a day offset from a fixed origin is a trend feature. Pick the ones that match the pattern you expect, and keep an eye on the 128-column budget while you add them.

```python
import time

# (a) TabFM 1.1 feature cap: 128 features succeed (~1s); 129 features fail at analysis time
for nf in (128, 129):
    cols = ', '.join(f'MOD(n * {i+2} + {i}, 73) * 0.1 AS f_{i:03d}' for i in range(nf))
    wide_sql = f"""
    SELECT * FROM AI.PREDICT(
      (SELECT CAST(n AS FLOAT64) AS label, {cols} FROM UNNEST(GENERATE_ARRAY(1, 200)) AS n),
      (SELECT {cols} FROM UNNEST(GENERATE_ARRAY(201, 205)) AS n),
      label_col => 'label'
    )
    """
    t0 = time.time()
    try:
        rows = client.query(wide_sql, job_config=bigquery.QueryJobConfig(use_query_cache=False)).to_dataframe()
        print(f'{nf} features -> OK ({len(rows)} rows in {time.time() - t0:.2f}s)')
    except Exception as e:
        print(f'{nf} features ->', str(e).splitlines()[0])

# (b) A DATE feature — rejected as an unsupported type
with_date = """
WITH dated AS (
  SELECT
    p.*,
    DATE_ADD(DATE '2026-01-01', INTERVAL CAST(p.culmen_length_mm AS INT64) DAY) AS observed_on
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
)
SELECT *
FROM AI.PREDICT(
  (SELECT * FROM dated),
  (SELECT * EXCEPT(body_mass_g) FROM dated),
  label_col => 'body_mass_g')
"""
try:
    client.query(with_date).result()
except Exception as e:
    print('Unsupported type ->', ' '.join(str(e).splitlines()[:2]))

# (c) The workaround — EXTRACT the date into INT64 parts
encoded_date = """
WITH dated AS (
  SELECT
    p.*,
    DATE_ADD(DATE '2026-01-01', INTERVAL CAST(p.culmen_length_mm AS INT64) DAY) AS observed_on
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
),
encoded AS (
  SELECT
    * EXCEPT(observed_on),
    EXTRACT(YEAR FROM observed_on) AS observed_year,
    EXTRACT(MONTH FROM observed_on) AS observed_month,
    EXTRACT(DAYOFWEEK FROM observed_on) AS observed_dayofweek,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(dated))), 10) AS split_bucket
  FROM dated
)
SELECT species, observed_year, observed_month, observed_dayofweek, predicted_body_mass_g
FROM AI.PREDICT(
  (SELECT * EXCEPT(split_bucket) FROM encoded WHERE split_bucket < 8),
  (SELECT * EXCEPT(split_bucket, body_mass_g) FROM encoded WHERE split_bucket >= 8),
  label_col => 'body_mass_g')
ORDER BY predicted_body_mass_g DESC
LIMIT 5
"""
client.query(encoded_date).to_dataframe()
```

### 6. The silent one — an INT64-coded categorical runs as regression

There is no `task_type` argument, so the label column's type is the only thing that selects the task. That makes one very common encoding a trap: `sex` stored as `1`/`0` rather than `MALE`/`FEMALE` is a category to you and a number to TabFM. The query succeeds either way — no error, no warning, and nothing in the output announces which task ran.

The cell below sends the same label through `AI.PREDICT` twice over the same split, once as `STRING` and once as an `INT64` code, and prints the columns each call adds. Classification returns `predicted_sex` plus `predicted_sex_probs`; regression returns a single floating-point column and no probabilities at all, with values on a continuous scale rather than confined to the two codes — the printed range and the count of predictions that land exactly on `0` or `1` say how far the two differ.

The rule generalizes past 0/1. A 1-5 star rating, a survey code, a priority level: as `INT64` each one is a regression target, and you get 3.7 with no class probabilities. Cast a coded categorical to `STRING` before you pass it, and remember that the fix is invisible in the SQL if you do not — the only symptom is a fractional prediction and a missing `_probs` column.

```python
# (a) The label as STRING — classification
as_string = """
WITH penguins AS (
  SELECT
    p.*,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE sex IN ('MALE', 'FEMALE')
),
holdout AS (
  SELECT * FROM penguins WHERE split_bucket >= 8
)
SELECT h.sex AS actual_sex, pr.*
FROM AI.PREDICT(
  (SELECT * EXCEPT(row_id, split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(row_id, split_bucket, sex), row_id FROM holdout),
  label_col => 'sex') AS pr
JOIN holdout AS h USING (row_id)
ORDER BY row_id
"""

# (b) The same label encoded 0/1 as INT64 — regression, no error and no warning
as_int64 = """
WITH penguins AS (
  SELECT
    p.* EXCEPT(sex),
    IF(p.sex = 'MALE', 1, 0) AS sex_code,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE p.sex IN ('MALE', 'FEMALE')
),
holdout AS (
  SELECT * FROM penguins WHERE split_bucket >= 8
)
SELECT pr.*
FROM AI.PREDICT(
  (SELECT * EXCEPT(row_id, split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(row_id, split_bucket, sex_code), row_id FROM holdout),
  label_col => 'sex_code') AS pr
ORDER BY row_id
"""

string_run = client.query(as_string).to_dataframe()
int64_run = client.query(as_int64).to_dataframe()

print('STRING label -> columns AI.PREDICT adds:',
      [c for c in string_run.columns if c.startswith('predicted_')])
print('INT64  label -> columns AI.PREDICT adds:',
      [c for c in int64_run.columns if c.startswith('predicted_')])
print(f"INT64  label -> the predicted column comes back as {int64_run['predicted_sex_code'].dtype}, "
      f"ranging {int64_run['predicted_sex_code'].min():.4f} to {int64_run['predicted_sex_code'].max():.4f}")
print('INT64  label -> predictions equal to one of the two codes (0 or 1):',
      int(int64_run['predicted_sex_code'].isin([0, 1]).sum()), 'of', len(int64_run))

display(
    string_run[['row_id', 'actual_sex', 'predicted_sex']]
    .merge(int64_run[['row_id', 'predicted_sex_code']], on='row_id')
    .head(8)
)
```

### 7. Determinism and `NULL` features — re-measured on TabFM 1.1

On TabFM 1.0, repeated uncached calls drifted slightly (~1%) due to shuffled ensemble passes. On **TabFM 1.1** (default since `2026-11-23`), the cell below re-tests two identical calls with the query cache turned off (`use_query_cache=False`) — and measures **bit-identical predictions (`0` rows moved)** across runs!

Even with TabFM 1.1's deterministic output, **still materialize predictions into a table** before joining or scoring downstream: `AI.PREDICT` bills TabFM tokens per call and has no version-pinning parameter (so a future silent model upgrade can change predictions on re-execution).

`NULL` handling is undocumented as well, so the cell also reports how many holdout rows carry a missing feature value and confirms TabFM scores every one of them. A `NULL` in the *label* column is a separate matter — the split filters those rows out before training.

```python
repeatable = """
WITH penguins AS (
  SELECT
    p.*,
    FARM_FINGERPRINT(TO_JSON_STRING(p)) AS row_id,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
),
holdout AS (
  SELECT * FROM penguins WHERE split_bucket >= 8
)
SELECT
  pr.row_id,
  pr.predicted_body_mass_g,
  (h.species IS NULL OR h.island IS NULL OR h.sex IS NULL
   OR h.culmen_length_mm IS NULL OR h.culmen_depth_mm IS NULL
   OR h.flipper_length_mm IS NULL) AS has_null_feature
FROM AI.PREDICT(
  (SELECT * EXCEPT(row_id, split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(row_id, split_bucket, body_mass_g), row_id FROM holdout),
  label_col => 'body_mass_g') AS pr
JOIN holdout AS h USING (row_id)
"""

# Cache off: an identical query would otherwise return the first run's rows and prove nothing
no_cache = bigquery.QueryJobConfig(use_query_cache=False)
run_a = client.query(repeatable, job_config=no_cache).to_dataframe()
run_b = client.query(repeatable, job_config=no_cache).to_dataframe()

both = run_a.merge(run_b, on='row_id', suffixes=('_a', '_b'))
gap = (both['predicted_body_mass_g_a'] - both['predicted_body_mass_g_b']).abs()

print(f'Holdout rows returned — run A: {len(run_a)}, run B: {len(run_b)}')
print(f'Rows whose two predictions differ: {int((gap > 0).sum())} of {len(both)}')
print(f'Difference between the runs — max: {gap.max():.1f} g, mean: {gap.mean():.1f} g, '
      f"on predictions averaging {run_a['predicted_body_mass_g'].mean():.0f} g")

null_feature = run_a[run_a['has_null_feature']]
print(f'Holdout rows carrying a NULL feature: {len(null_feature)} — '
      f"{int(null_feature['predicted_body_mass_g'].notna().sum())} came back with a prediction")
```

### 8. Sizing, latency, and active token billing (TabFM 1.1)

**Size & latency (TabFM 1.1, launched `2026-11-23`):**
- **Training rows:** Up to **`80,000` sampled training rows** (up from the old `10,000`-row OOM cliff on TabFM 1.0) and **`128` feature columns** (up from `50`).
- **Latency:** Up to **50× faster** — interactive queries return in **`~1–2 seconds`** (vs `30–95 seconds` on TabFM 1.0), and a single BigQuery job can score millions of prediction rows.

**Active token-based pricing (effective `2026-11-17`):** TabFM bills model tokens plus standard BigQuery slots or bytes processed for the non-inference parts of the query:
- `input tokens = (train_rows * columns + predict_rows * (columns - 1)) * n_ensembles` at **`$0.05` / 1M input tokens**
- `output tokens = predict_rows * n_ensembles` at **`$0.20` / 1M output tokens**

Exact billed tokens are now directly observable per job in **`INFORMATION_SCHEMA.JOBS.gen_ai_stats`** under **`endpoint = 'TabFM-1.1'`**. The cell below runs both a **15,000-row × 60-feature** scale check (clearing both old TabFM 1.0 limits in ~2 seconds!) and inspects live `gen_ai_stats` on penguins to compare per-pass tokens against actual billed tokens (empirically showing **`n_ensembles = 4`**).

Note that `AI.EVALUATE` does not reuse an `AI.PREDICT` result — it runs TabFM inference again, so running both over one split pays TabFM tokens twice. Materialize `AI.PREDICT` once and score deterministically with `bigquery-ml/functions/evaluation` (`ML.METRICS`).

```python
import time

# 1. Scale & latency proof past old TabFM 1.0 limits: 15,000 training rows x 60 features
cols_60 = ', '.join(f'MOD(n * {i+3} + {i}, 97) * 0.1 AS f_{i:02d}' for i in range(60))
scale_sql = f"""
SELECT * FROM AI.EVALUATE(
  (SELECT IF(MOD(n, 3) = 0, 'A', 'B') AS label, {cols_60} FROM UNNEST(GENERATE_ARRAY(1, 15000)) AS n),
  (SELECT IF(MOD(n, 3) = 0, 'A', 'B') AS label, {cols_60} FROM UNNEST(GENERATE_ARRAY(15001, 15200)) AS n),
  label_col => 'label'
)
"""
t0 = time.time()
scale_job = client.query(scale_sql, job_config=bigquery.QueryJobConfig(use_query_cache=False))
scale_df = scale_job.to_dataframe()
print(f'TabFM 1.1 (15,000 train rows x 60 features) completed in {time.time() - t0:.2f}s')
display(scale_df)

# 2. Live token telemetry on penguins via INFORMATION_SCHEMA.JOBS.gen_ai_stats
ping_sql = """
WITH penguins AS (
  SELECT p.*, MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
)
SELECT predicted_body_mass_g
FROM AI.PREDICT(
  (SELECT * EXCEPT(split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(split_bucket, body_mass_g) FROM penguins WHERE split_bucket >= 8),
  label_col => 'body_mass_g'
)
"""
t0 = time.time()
ping_job = client.query(ping_sql, job_config=bigquery.QueryJobConfig(use_query_cache=False))
ping_rows = ping_job.to_dataframe()
print(f'Penguins AI.PREDICT ({len(ping_rows)} holdout rows) completed in {time.time() - t0:.2f}s')

time.sleep(2)
stats_df = client.query(f"""
SELECT
  es.endpoint,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-us`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id = '{ping_job.job_id}'
  AND statement_type != 'SCRIPT'
  AND es.endpoint LIKE 'TabFM%'
""").to_dataframe()
display(stats_df)
```

---
## Examples — `%%bigquery` Magics

The same call using IPython magics — SQL directly in the cell.

### Regression with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

WITH penguins AS (
  SELECT
    p.*,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
)
SELECT species, island, sex, predicted_body_mass_g
FROM AI.PREDICT(
  (SELECT * EXCEPT(split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(split_bucket, body_mass_g) FROM penguins WHERE split_bucket >= 8),
  label_col => 'body_mass_g')
ORDER BY predicted_body_mass_g DESC
LIMIT 5
```

---
## Examples — BigFrames

`bigframes.bigquery.ai.predict(training_df, prediction_df, *, label_col='label')` wraps `AI.PREDICT` natively over BigFrames DataFrames (available in `bigframes` 2.51.0+ alongside `bigframes.bigquery.ai.evaluate(..., label_col=...)`). You can also execute full `AI.PREDICT` SQL directly via `bpd.read_gbq_query()` when you want split logic or passthrough keys inside a single `WITH` query, as shown below.

Note that `read_gbq_query()` re-materializes the result and does not preserve the query's `ORDER BY`, so the sort is reapplied on the DataFrame below rather than trusted from the SQL.

```python
import bigframes.pandas as bpd

bpd.close_session()  # Reset session to apply project/location settings
bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

```python
query = """
WITH penguins AS (
  SELECT
    p.*,
    MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
)
SELECT species, island, sex, predicted_body_mass_g
FROM AI.PREDICT(
  (SELECT * EXCEPT(split_bucket) FROM penguins WHERE split_bucket < 8),
  (SELECT * EXCEPT(split_bucket, body_mass_g) FROM penguins WHERE split_bucket >= 8),
  label_col => 'body_mass_g')
ORDER BY predicted_body_mass_g DESC
LIMIT 5
"""
# read_gbq_query() does not preserve the query's ORDER BY — reapply the sort on the DataFrame
bpd.read_gbq_query(query).sort_values('predicted_body_mass_g', ascending=False)
```
