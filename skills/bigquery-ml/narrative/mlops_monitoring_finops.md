> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb)

# Model-Free Production Monitoring, Drift Triage & GenAI FinOps — BigQuery ML + BigQuery AI

Production models do not always live inside BigQuery. Classifiers deployed on Vertex AI Online Endpoints, Cloud Run microservices, GKE clusters, or vendor APIs routinely stream inference requests, predicted scores, and delayed ground-truth outcomes into BigQuery tables. Because BigQuery's `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.BUCKETIZE`, and `ML.METRICS` operate directly on tables with **zero `MODEL` object required**, one SQL observability plane can monitor native BigQuery ML models, BigQuery AI foundation outputs, and external serving endpoints identically.

This workflow builds an end-to-end **model-free monitoring, delayed evaluation, automated incident triage, and GenAI FinOps** pipeline on `bigquery-public-data.ml_datasets.census_adult_income`:

1. **Step 1 — Simulated production inference logs and delayed labels (then drop the generator model):** Generate realistic logged requests, predicted probabilities, and binary decisions across three cohorts (`workflow_mlops_baseline_logs`, `workflow_mlops_prod_clean`, and `workflow_mlops_prod_drifted` combining genuine covariate shift with `1` extreme numeric outlier row) plus asynchronously arriving `workflow_mlops_delayed_labels` — then **immediately drop the ephemeral generator model** so Steps 2–5 execute with zero `MODEL` artifact in BigQuery.
2. **Step 2 — Universal model-free drift gate (`ML.VALIDATE_DATA_DRIFT` + `ML.DESCRIBE_DATA` + `ML.BUCKETIZE`):** Run 3-argument `ML.VALIDATE_DATA_DRIFT` across baseline vs. clean vs. drifted cohorts, prove live how a single extreme numeric outlier distorts the 10-bucket equal-width numeric JSD histogram, catch the range shift with `ML.DESCRIBE_DATA`, and eliminate outlier sensitivity with fixed-bin `ML.BUCKETIZE`.
3. **Step 3 — Delayed ground-truth evaluation (`ML.METRICS` + SQL `Brier`):** Join logged predictions with arrived labels, score each cohort with model-free `ML.METRICS`, verify the `BOOL` (positive-class binary) vs. `STRING` (2-class macro-averaged) column-type contract live on identical rows, and measure calibration shift (`Brier` and `mean_p` vs. actual positive rate).
4. **Step 4 — Automated typed incident triage (`AI.AGG` with `output_schema` `NOT NULL OPTIONS`):** Feed structured Step 2 drift rows and Step 3 `ML.METRICS` deltas into `AI.AGG` across both `gemini-4-neon` and `gemini-3.8-flash` so the LLM synthesizes a typed operational brief without inventing arithmetic.
5. **Step 5 — Live GenAI FinOps and governance telemetry (`INFORMATION_SCHEMA.JOBS.gen_ai_stats`):** Audit this session's actual `prompt_tokens`, `candidates_tokens`, and reasoning `thoughts_token_count` (`WHERE statement_type != 'SCRIPT'`), compare SQL-only vs. LLM-assisted monitoring spend, and run a read-only reservation/billing governance check referencing `governance-iam-and-finops.md`.

**Models used:** `models/logistic_regression` (`LOGISTIC_REG`) *(ephemeral Step 1 log generator only — dropped before Steps 2–5 prove model-free monitoring)*
**Functions used:** `functions/model_monitoring` (`ML.VALIDATE_DATA_DRIFT`) | `functions/exploration` (`ML.DESCRIBE_DATA`) | `functions/bucketizing` (`ML.BUCKETIZE`) | `functions/evaluation` (`ML.METRICS`) | `bigquery-ai/functions/ai_agg` (`AI.AGG`)

**Related workflows and guides:** `functions/model_monitoring` (`Model Monitoring Functions`) (histogram JSD mechanics and TFDV protos) | `functions/evaluation` (`Model-Free Evaluation (ML.METRICS)`) (`BOOL` vs. `STRING` mechanics and `TABLE` form) | `bigquery-ai/workflows/enterprise_search_rerank` (`Enterprise Search & Rerank (BigQuery AI)`) (multi-function `gen_ai_stats` audit) | `pipelines` (`Production Pipelines`) (9 orchestrators for scheduled drift-gated retraining)

**Data:** [`bigquery-public-data.ml_datasets.census_adult_income`](https://console.cloud.google.com/marketplace/product/bigquery-public-datasets) — `32,561` adult census records with demographic/employment features and binary `income_bracket` (`<=50K` vs. `>50K`).

**Launch stage:** `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.BUCKETIZE`, `AI.AGG` (`gemini-4-neon`, `gemini-3.8-flash`), and `INFORMATION_SCHEMA.JOBS.gen_ai_stats` are GA; `ML.METRICS` is in Preview.

**References:** `RESOURCES.md` (Full reference) | `setup` (Setup guide) | [Governance, IAM & FinOps guide](https://github.com/statmike/bigquery-data-science/blob/main/skills/bigquery-mlops/reference/governance-iam-and-finops.md)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ml` dataset exists. No Cloud resource connection is required — `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.BUCKETIZE`, `ML.METRICS`, and `AI.AGG` (text) all run directly inside BigQuery on end-user credentials.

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

# Configurable list-price parameters for Step 5 FinOps attribution (USD per 1M tokens)
# Output rates apply to both candidates_tokens and thoughts_token_count
TOKEN_RATES_USD_PER_1M = {
    'gemini-4-neon': {'input': 3.00, 'output': 15.00},
    'gemini-3.8-flash': {'input': 0.75, 'output': 3.75},
}
BQ_USD_PER_TIB = 6.25
BYTES_PER_TIB = float(1024 ** 4)

job_ledger = {}
sql_bytes_ledger = {}
```

---
## Step 1 — Simulated production inference logs and delayed labels

To simulate an external classifier (such as a Vertex AI Endpoint or Cloud Run service writing request-response logs to BigQuery), we clean `census_adult_income` strings with `TRIM()`, fit an ephemeral generator model (`workflow_mlops_ephemeral_gen`) on a reference split, materialize four production tables, and **immediately drop the model**:

- **`workflow_mlops_baseline_logs`:** Historical reference serving window (deterministic hash slice of the general non-`Self-emp-inc` population).
- **`workflow_mlops_prod_clean`:** Disjoint recent serving window drawn from the same underlying population (healthy traffic baseline).
- **`workflow_mlops_prod_drifted`:** Shifted serving window experiencing **genuine covariate shift** (high-earning / incorporated self-employed & older professional mix) **plus `1` corrupted outlier payload** (`request_id = -1`, `age = 240`, `hours_per_week = 300`, simulating an unvalidated upstream telemetry bug).
- **`workflow_mlops_delayed_labels`:** Ground-truth outcomes (`actual_high_income` as `BOOL` and `actual_label_str` as `STRING`) arriving asynchronously on `request_id`.

Dropping `workflow_mlops_ephemeral_gen` right at the end of Step 1 guarantees that every check in Steps 2–5 runs **100% model-free**.

```python
# 1. Clean census table with deterministic request_id and normalized strings
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_source` AS
SELECT
  ROW_NUMBER() OVER (ORDER BY FARM_FINGERPRINT(TO_JSON_STRING(t))) AS request_id,
  age,
  education_num,
  hours_per_week,
  TRIM(workclass) AS workclass,
  TRIM(education) AS education,
  TRIM(marital_status) AS marital_status,
  TRIM(occupation) AS occupation,
  TRIM(relationship) AS relationship,
  TRIM(race) AS race,
  TRIM(sex) AS sex,
  (TRIM(income_bracket) = '>50K') AS actual_high_income
FROM `bigquery-public-data.ml_datasets.census_adult_income` AS t
''').result()

# 2. Ephemeral generator model (trained ONLY to produce realistic external probability logs, then dropped)
client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_ephemeral_gen`
OPTIONS(
  model_type = 'LOGISTIC_REG',
  input_label_cols = ['actual_high_income'],
  data_split_method = 'NO_SPLIT',
  max_iterations = 25
) AS
SELECT
  age, education_num, hours_per_week, workclass, marital_status, occupation, relationship, race, sex,
  actual_high_income
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_source`
WHERE workclass != 'Self-emp-inc'
  AND MOD(request_id, 10) < 4
''').result()

# 3. Materialize baseline_logs (40% of general pop), prod_clean (20% disjoint), prod_drifted (real covariate shift + 1 outlier row)
def write_logged_cohort(table_name: str, where_sql: str, append_outlier: bool = False) -> None:
    outlier_union = '''
    UNION ALL
    SELECT
      -1 AS request_id,
      240 AS age,
      13 AS education_num,
      300 AS hours_per_week,
      'Self-emp-inc' AS workclass,
      'Married-civ-spouse' AS marital_status,
      'Exec-managerial' AS occupation,
      'Husband' AS relationship,
      'White' AS race,
      'Male' AS sex,
      0.9920 AS predicted_prob,
      TRUE AS predicted_high_income,
      'true' AS predicted_label_str
    ''' if append_outlier else ''

    client.query(f'''
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{table_name}` AS
    WITH scored AS (
      SELECT
        request_id,
        age,
        education_num,
        hours_per_week,
        workclass,
        marital_status,
        occupation,
        relationship,
        race,
        sex,
        ROUND(
          COALESCE(
            (SELECT p.prob FROM UNNEST(predicted_actual_high_income_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
            0.0
          ),
          6
        ) AS predicted_prob
      FROM ML.PREDICT(
        MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_ephemeral_gen`,
        (
          SELECT request_id, age, education_num, hours_per_week, workclass, marital_status, occupation, relationship, race, sex
          FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_source`
          WHERE {where_sql}
        )
      )
    )
    SELECT
      request_id,
      age,
      education_num,
      hours_per_week,
      workclass,
      marital_status,
      occupation,
      relationship,
      race,
      sex,
      predicted_prob,
      (predicted_prob >= 0.50) AS predicted_high_income,
      IF(predicted_prob >= 0.50, 'true', 'false') AS predicted_label_str
    FROM scored
    {outlier_union}
    ''', job_config=NO_CACHE).result()

write_logged_cohort('workflow_mlops_baseline_logs', "workclass != 'Self-emp-inc' AND MOD(request_id, 10) BETWEEN 4 AND 7")
write_logged_cohort('workflow_mlops_prod_clean', "workclass != 'Self-emp-inc' AND MOD(request_id, 10) IN (8, 9)")
write_logged_cohort(
    'workflow_mlops_prod_drifted',
    "workclass = 'Self-emp-inc' OR (workclass = 'Federal-gov' AND age >= 40)",
    append_outlier=True,
)

# 4. Materialize delayed ground-truth labels table (joined asynchronously in Step 3)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_delayed_labels` AS
SELECT
  request_id,
  actual_high_income,
  IF(actual_high_income, 'true', 'false') AS actual_label_str
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_source`
''').result()

# 5. Drop ephemeral generator model & raw source table immediately — Steps 2-5 run 100% model-free
client.query(f'DROP MODEL IF EXISTS `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_ephemeral_gen`').result()
client.delete_table(f'{PROJECT_ID}.{DATASET_ID}.workflow_mlops_source', not_found_ok=True)
print('Dropped workflow_mlops_ephemeral_gen — zero MODEL objects remain in bq_ml for Steps 2-5')

cohort_summary = client.query(f'''
SELECT '1_baseline_logs' AS cohort, COUNT(*) AS n_requests, ROUND(AVG(age), 1) AS avg_age, MAX(age) AS max_age,
       ROUND(AVG(hours_per_week), 1) AS avg_hours, MAX(hours_per_week) AS max_hours, ROUND(AVG(predicted_prob), 4) AS mean_pred_prob
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`
UNION ALL
SELECT '2_prod_clean', COUNT(*), ROUND(AVG(age), 1), MAX(age), ROUND(AVG(hours_per_week), 1), MAX(hours_per_week), ROUND(AVG(predicted_prob), 4)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_clean`
UNION ALL
SELECT '3_prod_drifted (+1 outlier)', COUNT(*), ROUND(AVG(age), 1), MAX(age), ROUND(AVG(hours_per_week), 1), MAX(hours_per_week), ROUND(AVG(predicted_prob), 4)
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted`
ORDER BY cohort
''', job_config=NO_CACHE).to_dataframe()
display(cohort_summary)
```

**Step 1 takeaway (verified live):** With `workflow_mlops_ephemeral_gen` dropped, `bq_ml` holds zero `MODEL` objects for Steps 2–5 — only logged inference tables and delayed labels matching an external Vertex AI Endpoint or Cloud Run microservice. Notice the cohort contrast: `1_baseline_logs` (`12,562` requests, `mean_pred_prob = 0.2205`) and `2_prod_clean` (`6,307` requests, `mean_pred_prob = 0.2289`) match closely, whereas `3_prod_drifted` (`1,691` requests, `mean_pred_prob = 0.4843`) combines genuine demographic/employment shift with the single corrupted outlier row (`max_age = 240`, `max_hours = 300`).

---
## Step 2 — Universal model-free drift gate (`ML.VALIDATE_DATA_DRIFT` + `ML.DESCRIBE_DATA` + `ML.BUCKETIZE`)

Using the 3-argument form of `ML.VALIDATE_DATA_DRIFT(base_query, compare_query, STRUCT(...))` requires **no `MODEL` object** and works on any logged request/prediction table.

However, numeric `ML.VALIDATE_DATA_DRIFT` builds an independent **10-bucket equal-width histogram** over each input table's own `[min, max]` range before computing base-2 Jensen-Shannon divergence (JSD). That creates a sharp operational failure mode when upstream pipelines emit even **one corrupted extreme value** (`age = 240`, `hours_per_week = 300`):
- The single outlier stretches the comparison histogram's `[min, max]` range, misaligning all 10 bucket edges against the baseline histogram and **inflating numeric JSD dramatically** even though `99.9%+` of rows were untouched.
- **Two-part production defense:**
  1. Pair `ML.VALIDATE_DATA_DRIFT` with **`ML.DESCRIBE_DATA`** to surface `min` / `max` / `stddev` range shifts in one pass (remember: the column is named `stddev`, not `stdev`, and `min`/`max` return as `STRING`).
  2. Monitor critical numeric columns via **fixed-boundary `ML.BUCKETIZE`** string labels (`L_INFTY` or categorical `JSD`) so bucket edges stay locked across every window regardless of single-row outliers.

```python
MONITOR_COLS = 'age, education_num, hours_per_week, workclass, marital_status, relationship, sex, predicted_prob'
DRIFT_OPTS = "STRUCT(0.10 AS categorical_default_threshold, 0.10 AS numerical_default_threshold, 'L_INFTY' AS categorical_metric_type)"

def run_drift(compare_sql: str, label: str) -> pd.DataFrame:
    job = client.query(f'''
    SELECT
      '{label}' AS comparison,
      input,
      metric,
      ROUND(value, 4) AS drift_score,
      threshold,
      is_anomaly
    FROM ML.VALIDATE_DATA_DRIFT(
      (SELECT {MONITOR_COLS} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`),
      ({compare_sql}),
      {DRIFT_OPTS}
    )
    ORDER BY input
    ''', job_config=NO_CACHE)
    df = job.to_dataframe()
    sql_bytes_ledger[f'drift_{label}'] = int(job.total_bytes_processed or 0)
    return df

drift_clean = run_drift(
    f'SELECT {MONITOR_COLS} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_clean`',
    '1_clean_prod',
)
drift_drifted_no_outlier = run_drift(
    f'SELECT {MONITOR_COLS} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted` WHERE request_id != -1',
    '2_drifted_no_outlier',
)
drift_drifted_with_outlier = run_drift(
    f'SELECT {MONITOR_COLS} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted`',
    '3_drifted_plus_1_outlier',
)

drift_all_df = pd.concat([drift_clean, drift_drifted_no_outlier, drift_drifted_with_outlier], ignore_index=True)
drift_pivot = drift_all_df.pivot(index=['input', 'metric'], columns='comparison', values='drift_score').reset_index()
drift_pivot['outlier_delta'] = (drift_pivot['3_drifted_plus_1_outlier'] - drift_pivot['2_drifted_no_outlier']).round(4)

print('=== Model-Free 3-Arg ML.VALIDATE_DATA_DRIFT (Threshold = 0.10) ===')
display(drift_pivot)

# Materialize drifted anomalies for Step 4 AI.AGG triage
_ = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_drift_report` AS
SELECT
  input AS feature_name,
  metric,
  ROUND(value, 4) AS drift_score,
  threshold,
  is_anomaly
FROM ML.VALIDATE_DATA_DRIFT(
  (SELECT {MONITOR_COLS} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`),
  (SELECT {MONITOR_COLS} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted`),
  {DRIFT_OPTS}
)
''', job_config=NO_CACHE).result()
```

```python
# 1. Pair numeric drift with ML.DESCRIBE_DATA min/max/stddev audit (catches the 1-row range explosion immediately)
desc_job = client.query(f'''
SELECT '1_baseline' AS cohort, name, num_rows, num_nulls, min, max, ROUND(mean, 2) AS mean, ROUND(stddev, 2) AS stddev, ROUND(median, 2) AS median
FROM ML.DESCRIBE_DATA(
  (SELECT age, education_num, hours_per_week, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`)
)
UNION ALL
SELECT '2_prod_drifted (+1 outlier)', name, num_rows, num_nulls, min, max, ROUND(mean, 2), ROUND(stddev, 2), ROUND(median, 2)
FROM ML.DESCRIBE_DATA(
  (SELECT age, education_num, hours_per_week, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted`)
)
ORDER BY name, cohort
''', job_config=NO_CACHE)
desc_df = desc_job.to_dataframe()
sql_bytes_ledger['describe_data'] = int(desc_job.total_bytes_processed or 0)
print('=== ML.DESCRIBE_DATA Range & Distribution Audit (Note: column is stddev, min/max are STRING) ===')
display(desc_df)

# 2. Fixed-bin ML.BUCKETIZE defense: monitor numeric features with locked domain bin edges as categorical columns
BUCKET_SELECT = '''
  ML.BUCKETIZE(age, [25, 35, 45, 55, 65], FALSE, 'bucket_ranges') AS age_bucket,
  ML.BUCKETIZE(hours_per_week, [20, 35, 40, 50, 60], FALSE, 'bucket_ranges') AS hours_bucket,
  ML.BUCKETIZE(education_num, [9, 10, 13, 14], FALSE, 'bucket_ranges') AS edu_bucket
'''

bucket_compare_df = client.query(f'''
SELECT '1_clean_prod' AS cohort, input, metric, ROUND(value, 4) AS bucket_drift, is_anomaly
FROM ML.VALIDATE_DATA_DRIFT(
  (SELECT {BUCKET_SELECT} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`),
  (SELECT {BUCKET_SELECT} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_clean`),
  STRUCT(0.10 AS categorical_default_threshold, 'JENSEN_SHANNON_DIVERGENCE' AS categorical_metric_type)
)
UNION ALL
SELECT '2_drifted_no_outlier', input, metric, ROUND(value, 4), is_anomaly
FROM ML.VALIDATE_DATA_DRIFT(
  (SELECT {BUCKET_SELECT} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`),
  (SELECT {BUCKET_SELECT} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted` WHERE request_id != -1),
  STRUCT(0.10 AS categorical_default_threshold, 'JENSEN_SHANNON_DIVERGENCE' AS categorical_metric_type)
)
UNION ALL
SELECT '3_drifted_plus_1_outlier', input, metric, ROUND(value, 4), is_anomaly
FROM ML.VALIDATE_DATA_DRIFT(
  (SELECT {BUCKET_SELECT} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_baseline_logs`),
  (SELECT {BUCKET_SELECT} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted`),
  STRUCT(0.10 AS categorical_default_threshold, 'JENSEN_SHANNON_DIVERGENCE' AS categorical_metric_type)
)
ORDER BY input, cohort
''', job_config=NO_CACHE).to_dataframe()

bucket_pivot = bucket_compare_df.pivot(index='input', columns='cohort', values='bucket_drift').reset_index()
bucket_pivot['outlier_delta'] = (bucket_pivot['3_drifted_plus_1_outlier'] - bucket_pivot['2_drifted_no_outlier']).round(4)
print('=== Fixed-Bin ML.BUCKETIZE Categorical JSD (Immune to 1-Row Outlier Range Distortion) ===')
display(bucket_pivot)

# Chart 1: Feature Drift Comparison (Left) + Outlier Sensitivity Raw Numeric vs. Fixed-Bin ML.BUCKETIZE (Right)
fig, axes = plt.subplots(1, 2, figsize=(12.8, 4.6), dpi=120)

# Left panel: All 8 monitored columns (Clean vs. Drifted No-Outlier vs. Drifted +1 Outlier)
ax = axes[0]
ordered_feats = drift_pivot.sort_values('3_drifted_plus_1_outlier', ascending=True)
y_pos = np.arange(len(ordered_feats))
h = 0.26
ax.barh(y_pos - h, ordered_feats['1_clean_prod'], height=h, color='#188038', label='Clean Prod')
ax.barh(y_pos, ordered_feats['2_drifted_no_outlier'], height=h, color='#f9ab00', label='Drifted Prod (no outlier)')
ax.barh(y_pos + h, ordered_feats['3_drifted_plus_1_outlier'], height=h, color='#ea4335', label='Drifted Prod (+1 outlier)')
ax.axvline(0.10, color='#1a73e8', linestyle='--', linewidth=1.6, label='Alert threshold (0.10)')
ax.set_yticks(y_pos)
ax.set_yticklabels(ordered_feats['input'], fontsize=9)
ax.set_xlabel('Drift Score (Numeric JSD / Categorical L_INFTY)')
ax.set_title('Model-Free ML.VALIDATE_DATA_DRIFT Across Cohorts')
ax.legend(frameon=False, fontsize=8.0, loc='lower right')

# Right panel: 1-row outlier jump on raw 10-bucket JSD vs. fixed-bin ML.BUCKETIZE JSD
ax = axes[1]
sens_labels = ['age\n(Raw 10-Bin)', 'age\n(ML.BUCKETIZE)', 'hours_per_week\n(Raw 10-Bin)', 'hours_per_week\n(ML.BUCKETIZE)']
raw_map = drift_pivot.set_index('input')
bkt_map = bucket_pivot.set_index('input')
no_out_vals = [
    float(raw_map.loc['age', '2_drifted_no_outlier']),
    float(bkt_map.loc['age_bucket', '2_drifted_no_outlier']),
    float(raw_map.loc['hours_per_week', '2_drifted_no_outlier']),
    float(bkt_map.loc['hours_bucket', '2_drifted_no_outlier']),
]
with_out_vals = [
    float(raw_map.loc['age', '3_drifted_plus_1_outlier']),
    float(bkt_map.loc['age_bucket', '3_drifted_plus_1_outlier']),
    float(raw_map.loc['hours_per_week', '3_drifted_plus_1_outlier']),
    float(bkt_map.loc['hours_bucket', '3_drifted_plus_1_outlier']),
]
xs = np.arange(len(sens_labels))
w = 0.34
b1 = ax.bar(xs - w/2, no_out_vals, width=w, color='#f9ab00', label='Drifted (no outlier)')
b2 = ax.bar(xs + w/2, with_out_vals, width=w, color='#ea4335', label='Drifted (+1 outlier row)')
for bars in (b1, b2):
    for b in bars:
        v = b.get_height()
        ax.text(b.get_x() + b.get_width() / 2, v + 0.012, f'{v:.3f}', ha='center', va='bottom', fontsize=8.2, fontweight='bold')
ax.axhline(0.10, color='#1a73e8', linestyle='--', linewidth=1.4, label='Threshold (0.10)')
ax.set_xticks(xs)
ax.set_xticklabels(sens_labels, fontsize=8.5)
ax.set_ylim(0, max(with_out_vals) * 1.40)
ax.set_ylabel('Jensen-Shannon Divergence (base-2)')
ax.set_title('1-Outlier Range-Shift Sensitivity vs. Fixed-Bin ML.BUCKETIZE')
ax.legend(frameon=False, fontsize=8.2, loc='upper left')

plt.tight_layout()
plt.show()
```

**Step 2 takeaway (verified live, zero `MODEL` object required):**

- **Zero false alarms on healthy traffic:** `1_clean_prod` stays below `0.02` across all `8` monitored columns (`age = 0.0009`, `hours_per_week = 0.0007`, `predicted_prob = 0.0043`, `workclass = 0.0107`) against the `0.10` threshold.
- **Single-row outlier 10-bucket range-shift proof (`hours_per_week`):** Without the corrupted outlier (`1,690` rows), `hours_per_week` sits at `0.0447` (`is_anomaly = FALSE`). Adding **one single row** (`hours_per_week = 300`, `0.06%` of requests) stretches the comparison table's `[min, max]` range from `[1, 99]` to `[1, 300]` and multiplies reported JSD **`4.0x` to `0.1774`** (`+0.1327`), flipping `is_anomaly` to `TRUE`. Notice `education_num` exhibits the same edge-offset effect (`min = 1` in baseline vs. `min = 2` in drifted -> `0.1793` raw JSD vs. `0.0325` fixed-bin `ML.BUCKETIZE`).
- **Two-layer defense (`ML.DESCRIBE_DATA` + fixed-bin `ML.BUCKETIZE`):** `ML.DESCRIBE_DATA` immediately exposes the range explosion (`max = '240'` on `age`, `max = '300'` on `hours_per_week`, while medians remain normal at `47.00` and `40.00`), and fixed-bin `ML.BUCKETIZE` holds `hours_bucket` steady at `0.0525` vs. `0.0527` (`outlier_delta = +0.0002`) while still catching the real shift in `age_bucket` (`0.1172` vs. `0.1173`).

---
## Step 3 — Delayed ground-truth evaluation (`ML.METRICS` + SQL `Brier`)

Once delayed ground-truth outcomes arrive in `workflow_mlops_delayed_labels`, we materialize the joined prediction-and-actual tables (`TABLE` form — avoiding the `(QUERY)` subquery internal error `80038528` documented in `functions/evaluation/`) and evaluate all three cohorts model-free:

- **`ML.METRICS` (`BOOL` columns):** Computes positive-class binary `precision`, `recall`, `accuracy`, and `f1_score` per cohort.
- **`BOOL` vs. `STRING` type-parity verification:** On the exact same `prod_drifted` table, we also call `ML.METRICS` on the `STRING` label columns (`predicted_label_str`, `actual_label_str`) to show live how switching from `BOOL` to `STRING` silently converts binary positive-class metrics into 2-class macro-averaged metrics while leaving `accuracy` unchanged.
- **SQL calibration shift (`Brier` and `mean_p` vs. `actual_rate`):** Measures whether the external model's predicted probabilities remain calibrated under covariate shift.

```python
# Materialize per-cohort joined eval tables (TABLE form for reliable ML.METRICS execution)
for cohort_key, log_tbl in [
    ('baseline', 'workflow_mlops_baseline_logs'),
    ('prod_clean', 'workflow_mlops_prod_clean'),
    ('prod_drifted', 'workflow_mlops_prod_drifted'),
]:
    client.query(f'''
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_{cohort_key}` AS
    SELECT
      p.request_id,
      p.predicted_prob,
      p.predicted_high_income,
      p.predicted_label_str,
      y.actual_high_income,
      y.actual_label_str
    FROM `{PROJECT_ID}.{DATASET_ID}.{log_tbl}` AS p
    INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_delayed_labels` AS y
      USING (request_id)
    ''', job_config=NO_CACHE).result()

# 1. Model-free ML.METRICS across all three cohorts (BOOL positive-class binary contract)
metrics_job = client.query(f'''
SELECT '1_baseline' AS cohort, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_baseline`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
UNION ALL
SELECT '2_prod_clean' AS cohort, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_clean`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
UNION ALL
SELECT '3_prod_drifted' AS cohort, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_drifted`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
ORDER BY cohort
''', job_config=NO_CACHE)
cohort_metrics_df = metrics_job.to_dataframe()
sql_bytes_ledger['ml_metrics_cohorts'] = int(metrics_job.total_bytes_processed or 0)

# 2. Live BOOL vs. STRING type-parity check on the exact same prod_drifted rows
type_parity_df = client.query(f'''
SELECT 'BOOL (positive-class binary)' AS column_type, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_drifted`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
UNION ALL
SELECT 'STRING (2-class macro-averaged)' AS column_type, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_drifted`, predicted_col => 'predicted_label_str', actual_col => 'actual_label_str', task_type => 'classification')
''', job_config=NO_CACHE).to_dataframe()

# 3. Calibration shift (Brier, mean_p vs. actual_rate) across cohorts
cal_shift_df = client.query(f'''
WITH stacked AS (
  SELECT '1_baseline' AS cohort, actual_high_income, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_baseline`
  UNION ALL
  SELECT '2_prod_clean', actual_high_income, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_clean`
  UNION ALL
  SELECT '3_prod_drifted', actual_high_income, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_drifted`
)
SELECT
  cohort,
  COUNT(*) AS labeled_rows,
  ROUND(AVG(IF(actual_high_income, 1.0, 0.0)), 4) AS actual_pos_rate,
  ROUND(AVG(predicted_prob), 4) AS mean_pred_prob,
  ROUND(AVG(predicted_prob) - AVG(IF(actual_high_income, 1.0, 0.0)), 4) AS calibration_bias,
  ROUND(AVG(POW(IF(actual_high_income, 1.0, 0.0) - predicted_prob, 2)), 4) AS brier_score
FROM stacked
GROUP BY cohort
ORDER BY cohort
''', job_config=NO_CACHE).to_dataframe()

eval_merged = cohort_metrics_df.merge(cal_shift_df, on='cohort')
print('=== Delayed Ground-Truth Evaluation Across Cohorts (ML.METRICS BOOL + SQL Brier) ===')
display(eval_merged.round(4))
print('=== Live ML.METRICS Column-Type Parity Check on Identical prod_drifted Rows ===')
display(type_parity_df.round(4))
```

**Step 3 takeaway (verified live via model-free `ML.METRICS` + SQL `Brier`):**

- **Delayed ground-truth degradation matches the Step 2 drift gate:** `1_baseline` (`12,562` rows: `accuracy = 0.8326`, `brier_score = 0.1141`, `calibration_bias = -0.0109`) and `2_prod_clean` (`6,307` rows: `accuracy = 0.8253`, `brier_score = 0.1171`, `calibration_bias = -0.0056`) stay stable, whereas `3_prod_drifted` (`1,690` labeled rows) loses **`9.18` percentage points of accuracy** (`0.8326` → `0.7408`), degrades **`brier_score` by `49.3%`** (`0.1141` → `0.1704`), and under-predicts the shifted positive rate (`mean_pred_prob = 0.4840` vs. `actual_pos_rate = 0.5296`, `calibration_bias = -0.0456`).
- **Live `BOOL` vs. `STRING` column-type parity check:** On the exact same `1,690` `prod_drifted` rows, passing `BOOL` columns computes binary positive-class metrics (`precision = 0.7623`, `recall = 0.7419`, `f1_score = 0.7520`), whereas casting the identical predictions to `STRING` (`'true'`/`'false'`) silently switches `ML.METRICS` to 2-class macro averages (`precision = 0.7401`, `recall = 0.7408`, `f1_score = 0.7403`) while leaving `accuracy` unchanged (`0.7408`).

---
## Step 4 — Automated typed incident triage (`AI.AGG` with `output_schema` `NOT NULL OPTIONS`)

With exact SQL drift metrics (Step 2) and delayed ground-truth metrics (Step 3) materialized in BigQuery, we never ask an LLM to compute statistics from raw logs. Instead, we pack the structured telemetry rows into `workflow_mlops_triage_evidence` and call **`AI.AGG`** with a strict `output_schema` using **`NOT NULL OPTIONS(description="...")`** annotations.

To benchmark quality and reasoning-token spend directly in Step 5, we run the identical typed incident-triage query on both **`gemini-4-neon`** and **`gemini-3.8-flash`**, recording both `job_id`s in `job_ledger`.

```python
# Materialize concise structured telemetry evidence rows combining Step 2 drift, range bounds, and Step 3 ML.METRICS/Brier
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_triage_evidence` AS
SELECT
  'feature_drift' AS signal_type,
  CONCAT(
    'feature=', feature_name,
    ', metric=', metric,
    ', drift_score=', CAST(drift_score AS STRING),
    ', threshold=', CAST(threshold AS STRING),
    ', is_anomaly=', CAST(is_anomaly AS STRING)
  ) AS evidence_line
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_drift_report`

UNION ALL

SELECT
  'outlier_range_check' AS signal_type,
  CONCAT(
    'cohort=prod_drifted, column=', name,
    ', min=', min, ', max=', max,
    ', mean=', CAST(ROUND(mean, 2) AS STRING),
    ', stddev=', CAST(ROUND(stddev, 2) AS STRING)
  ) AS evidence_line
FROM ML.DESCRIBE_DATA(
  (SELECT age, education_num, hours_per_week, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_prod_drifted`)
)

UNION ALL

SELECT
  'delayed_metrics' AS signal_type,
  CONCAT(
    'cohort=', cohort,
    ', accuracy=', CAST(ROUND(accuracy, 4) AS STRING),
    ', precision_bool=', CAST(ROUND(precision, 4) AS STRING),
    ', recall_bool=', CAST(ROUND(recall, 4) AS STRING),
    ', f1_bool=', CAST(ROUND(f1_score, 4) AS STRING)
  ) AS evidence_line
FROM (
  SELECT 'baseline' AS cohort, * FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_baseline`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
  UNION ALL
  SELECT 'prod_clean' AS cohort, * FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_clean`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
  UNION ALL
  SELECT 'prod_drifted' AS cohort, * FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_drifted`, predicted_col => 'predicted_high_income', actual_col => 'actual_high_income', task_type => 'classification')
)

UNION ALL

SELECT
  'calibration_shift' AS signal_type,
  CONCAT(
    'cohort=', cohort,
    ', actual_pos_rate=', CAST(ROUND(AVG(IF(actual_high_income, 1.0, 0.0)), 4) AS STRING),
    ', mean_pred_prob=', CAST(ROUND(AVG(predicted_prob), 4) AS STRING),
    ', brier=', CAST(ROUND(AVG(POW(IF(actual_high_income, 1.0, 0.0) - predicted_prob, 2)), 4) AS STRING)
  ) AS evidence_line
FROM (
  SELECT 'baseline' AS cohort, actual_high_income, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_baseline`
  UNION ALL
  SELECT 'prod_drifted' AS cohort, actual_high_income, predicted_prob FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_eval_prod_drifted`
)
GROUP BY cohort
''', job_config=NO_CACHE).result()

TRIAGE_SCHEMA = (
    'severity_tier STRING NOT NULL OPTIONS(description="LOW, MEDIUM, or HIGH"), '
    'root_cause_summary STRING NOT NULL OPTIONS(description="2-sentence synthesis citing exact drifted features and metric shifts"), '
    'outlier_vs_drift_verdict STRING NOT NULL OPTIONS(description="1-sentence separation of corrupted numeric outlier vs genuine population shift"), '
    'retraining_required BOOL NOT NULL OPTIONS(description="TRUE if model recalibration or retraining is warranted"), '
    'recommended_actions ARRAY<STRING> OPTIONS(description="3 concise, prioritized engineering actions")'
)

def run_ai_agg_triage(endpoint_name: str):
    sql = f'''
    SELECT
      '{endpoint_name}' AS endpoint,
      AI.AGG(
        CONCAT('[', signal_type, '] ', evidence_line),
        'You are an ML reliability engineer triaging a production monitoring alert. '
        'Using ONLY the supplied metrics, distinguish single-row outlier range anomalies from genuine covariate shift '
        'and delayed ground-truth degradation, decide whether retraining or data-validation fixes are needed, '
        'and output a concise structured incident brief without inventing any numbers.',
        endpoint => '{endpoint_name}',
        output_schema => '{TRIAGE_SCHEMA}'
      ).*
    FROM `{PROJECT_ID}.{DATASET_ID}.workflow_mlops_triage_evidence`
    '''
    t0 = time.time()
    job = client.query(sql, job_config=NO_CACHE)
    df = job.to_dataframe()
    lat = round(time.time() - t0, 2)
    return job.job_id, lat, df

neon_id, neon_lat, neon_df = run_ai_agg_triage('gemini-4-neon')
flash_id, flash_lat, flash_df = run_ai_agg_triage('gemini-3.8-flash')

job_ledger['triage_gemini_4_neon'] = neon_id
job_ledger['triage_gemini_3_8_flash'] = flash_id
triage_latencies = {'gemini-4-neon': neon_lat, 'gemini-3.8-flash': flash_lat}

triage_df = pd.concat([neon_df, flash_df], ignore_index=True)
print(f'Completed typed AI.AGG incident triage: gemini-4-neon ({neon_lat}s) vs. gemini-3.8-flash ({flash_lat}s)')
for row in triage_df.itertuples():
    print(f'\n--- {row.endpoint} (severity={row.severity_tier}, retraining_required={row.retraining_required}) ---')
    print(f'Root cause:   {row.root_cause_summary}')
    print(f'Outlier note: {row.outlier_vs_drift_verdict}')
    print(f'Actions:      {list(row.recommended_actions)}')
```

**Step 4 takeaway (verified live):** Both `gemini-4-neon` (`32.27s`) and `gemini-3.8-flash` (`10.09s`) returned valid typed `STRUCT` outputs satisfying every `NOT NULL OPTIONS` constraint across all `17` structured evidence rows. Both models classified the incident as `severity = HIGH`, set `retraining_required = True`, cited exact upstream SQL values (`workclass = 0.7261`, `accuracy` `0.8326` → `0.7408`, `brier` `0.1141` → `0.1704`) without inventing metrics, and cleanly separated upstream data-validation failures (`age max = 240`, `hours_per_week max = 300`) from genuine covariate/base-rate shift.

---
## Step 5 — Live GenAI FinOps & governance telemetry (`INFORMATION_SCHEMA.JOBS.gen_ai_stats`)

Every `AI.*` job writes endpoint-level token and function telemetry to `region-<REGION>.INFORMATION_SCHEMA.JOBS.gen_ai_stats`. Always filter with **`WHERE statement_type != 'SCRIPT'`** so parent multi-statement scripts never double-count child statement stats.

Below we query the exact Step 4 `AI.AGG` jobs from this session to audit:
1. **`prompt_tokens`, `candidates_tokens`, and `thoughts_token_count`:** Gemini 4 models (`gemini-4-neon`) emit internal reasoning tokens (`thoughts_token_count`) billed at output token rates and counted against `GenAiOutputTokensPerUserPerDay` quotas.
2. **SQL-only vs. LLM-assisted monitoring economics:** Comparing Step 2–3 pure SQL scan spend (`$6.25 / TiB`) against Step 4 `AI.AGG` triage spend scaled to `1,000` scheduled monitoring runs (e.g., daily checks for ~`3` years, or hourly checks for ~`42` days).
3. **Read-only governance check:** Inspecting `reservation_id` and `statement_type` on this session's jobs in `INFORMATION_SCHEMA.JOBS` to verify whether workloads ran on-demand or under an Editions reservation (see [`governance-iam-and-finops.md`](https://github.com/statmike/bigquery-data-science/blob/main/skills/bigquery-mlops/reference/governance-iam-and-finops.md) for connection-scoped IAM isolation, `GenAiOutputTokensPerUserPerDay` caps, Custom Org Policies on `bigquery.googleapis.com/Model`, and `disable_on_demand_billing`).

```python
job_case = '\n'.join(f"    WHEN '{jid}' THEN '{stage}'" for stage, jid in job_ledger.items())
job_in = ', '.join(f"'{jid}'" for jid in job_ledger.values())

stats_sql = f'''
SELECT
  CASE job_id
{job_case}
  END AS triage_run,
  REGEXP_EXTRACT(es.endpoint, r'[^/]+$') AS endpoint,
  es.traffic_type,
  COALESCE(reservation_id, 'ON_DEMAND (no reservation)') AS reservation_binding,
  (SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d) AS prompt_tokens,
  (SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d) AS candidates_tokens,
  COALESCE(es.thoughts_token_count, 0) AS thoughts_token_count,
  (SELECT fs.num_processed_rows FROM UNNEST(gen_ai_stats.function_stats) AS fs LIMIT 1) AS agg_rows_processed,
  total_bytes_processed,
  total_slot_ms
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({job_in})
  AND statement_type != 'SCRIPT'
ORDER BY endpoint
'''

finops_df = pd.DataFrame()
for _ in range(12):
    time.sleep(2)
    finops_df = client.query(stats_sql).to_dataframe()
    if len(finops_df) >= len(job_ledger):
        break

for col in ['prompt_tokens', 'candidates_tokens', 'thoughts_token_count']:
    finops_df[col] = finops_df[col].fillna(0).astype(int)
finops_df['total_tokens'] = finops_df['prompt_tokens'] + finops_df['candidates_tokens'] + finops_df['thoughts_token_count']
finops_df['latency_s'] = finops_df['endpoint'].map(triage_latencies)

def calc_usd(row) -> float:
    rates = TOKEN_RATES_USD_PER_1M.get(row['endpoint'], {'input': 0.75, 'output': 3.75})
    out_billed = row['candidates_tokens'] + row['thoughts_token_count']
    return (row['prompt_tokens'] * rates['input'] + out_billed * rates['output']) / 1_000_000.0

finops_df['est_usd_per_run'] = finops_df.apply(calc_usd, axis=1).round(6)
finops_df['est_usd_per_1k_runs'] = (finops_df['est_usd_per_run'] * 1_000.0).round(2)

# Pure SQL monitoring scan bytes per run (Step 2 drift + describe + Step 3 ML.METRICS)
sql_bytes_per_run = sum(sql_bytes_ledger.values())
sql_usd_per_run = (sql_bytes_per_run / BYTES_PER_TIB) * BQ_USD_PER_TIB
sql_usd_per_1k_runs = sql_usd_per_run * 1_000.0

print('=== Live Session GenAI FinOps Telemetry (INFORMATION_SCHEMA.JOBS.gen_ai_stats, statement_type != SCRIPT) ===')
display(finops_df[[
    'endpoint', 'traffic_type', 'reservation_binding', 'agg_rows_processed',
    'prompt_tokens', 'candidates_tokens', 'thoughts_token_count', 'total_tokens',
    'latency_s', 'est_usd_per_run', 'est_usd_per_1k_runs',
]])
print(
    f'SQL-only monitoring scan (drift + describe + ML.METRICS): '
    f'{sql_bytes_per_run / 1e6:.2f} MB/run (${sql_usd_per_run:.6f}/run, ${sql_usd_per_1k_runs:.4f} / 1,000 runs at $6.25/TiB)'
)

# Chart 2: Live Token Breakdown (Left) + Estimated Spend per 1,000 Monitoring Runs (Right)
fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.4), dpi=120)

# Left panel: Stacked token breakdown (prompt vs. candidates vs. thoughts)
ax = axes[0]
ep_order = ['gemini-3.8-flash', 'gemini-4-neon']
sub_f = finops_df.set_index('endpoint').reindex(ep_order)
x_ep = np.arange(len(ep_order))
p_tok = sub_f['prompt_tokens'].to_numpy()
c_tok = sub_f['candidates_tokens'].to_numpy()
t_tok = sub_f['thoughts_token_count'].to_numpy()

ax.bar(x_ep, p_tok, width=0.48, color='#1a73e8', label='Prompt tokens (input)')
ax.bar(x_ep, c_tok, width=0.48, bottom=p_tok, color='#188038', label='Candidate tokens (output)')
ax.bar(x_ep, t_tok, width=0.48, bottom=p_tok + c_tok, color='#ea4335', label='Thoughts tokens (billed as output)')
for i, (pt, ct, tt) in enumerate(zip(p_tok, c_tok, t_tok)):
    tot = pt + ct + tt
    ax.text(i, tot + max(p_tok + c_tok + t_tok) * 0.03, f'{tot:,} total\n({tt:,} thoughts)', ha='center', va='bottom', fontsize=8.8, fontweight='bold')
ax.set_xticks(x_ep)
ax.set_xticklabels(ep_order, fontsize=9.5)
ax.set_ylim(0, max(p_tok + c_tok + t_tok) * 1.25)
ax.set_ylabel('Live Tokens per AI.AGG Incident Triage Run')
ax.set_title('Live gen_ai_stats Token Breakdown (Prompt vs. Output vs. Thoughts)')
ax.legend(frameon=False, fontsize=8.2, loc='upper left')

# Right panel: Estimated USD per 1,000 scheduled monitoring runs
ax = axes[1]
mon_labels = ['SQL-Only Gate\n(Drift + Metrics)', 'SQL + AI.AGG\n(gemini-3.8-flash)', 'SQL + AI.AGG\n(gemini-4-neon)']
mon_usd = [
    sql_usd_per_1k_runs,
    sql_usd_per_1k_runs + float(sub_f.loc['gemini-3.8-flash', 'est_usd_per_1k_runs']),
    sql_usd_per_1k_runs + float(sub_f.loc['gemini-4-neon', 'est_usd_per_1k_runs']),
]
mon_colors = ['#188038', '#1a73e8', '#ea4335']
bars = ax.bar(mon_labels, mon_usd, color=mon_colors, width=0.52)
for b, val in zip(bars, mon_usd):
    lbl = f'${val:.4f}' if val < 0.10 else f'${val:.2f}'
    ax.text(b.get_x() + b.get_width() / 2, val + max(mon_usd) * 0.03, lbl, ha='center', va='bottom', fontsize=9.5, fontweight='bold')
ax.set_ylim(0, max(mon_usd) * 1.22)
ax.set_ylabel('Estimated Spend per 1,000 Monitoring Runs (USD)')
ax.set_title('Projected Spend per 1,000 Scheduled Monitoring Runs')

plt.tight_layout()
plt.show()
```

**Step 5 takeaway (verified live in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`, `WHERE statement_type != 'SCRIPT'`):**

- **Reasoning tokens dominate output billing:** On the identical `17`-row `AI.AGG` triage query, **`gemini-3.8-flash`** used `1,449` prompt + `329` candidate + **`806` thoughts** = `2,584` total tokens (`$0.005343/run`, `$5.34` per `1,000` runs at configurable rates of `$0.75/1M` in, `$3.75/1M` out), whereas **`gemini-4-neon`** used `1,579` prompt + `633` candidate + **`2,780` thoughts** = `4,992` total tokens (`$0.055932/run`, `$55.93` per `1,000` runs at `$3.00/1M` in, `$15.00/1M` out — **`10.5x` higher spend** and `3.2x` slower). Thoughts tokens accounted for `71.0%` of billed output tokens on `gemini-3.8-flash` and `81.5%` on `gemini-4-neon`.
- **Gate LLM triage behind the pure-SQL drift trigger:** Running Steps 2–3 in pure SQL scanned just `4.12 MB/run` (`$0.000023/run`, `$0.0234` per `1,000` runs at `$6.25/TiB`). Triggering `AI.AGG` only when `WHERE is_anomaly = TRUE` keeps healthy windows at SQL-only cost while giving on-call engineers typed incident summaries when drift actually fires.

### Enterprise governance guardrails for production monitoring pipelines

The live `reservation_binding` column above confirms whether queries executed on-demand or on a dedicated reservation. Before promoting a monitoring + AI triage job to an unattended schedule (`scheduled_queries`, `cloud_workflows`, `vertex_kfp`, or `composer_airflow` in `pipelines` (`pipelines/`)), combine four governance controls detailed in [`governance-iam-and-finops.md`](https://github.com/statmike/bigquery-data-science/blob/main/skills/bigquery-mlops/reference/governance-iam-and-finops.md):

| Control Layer | Mechanism | What It Protects Against |
|---|---|---|
| **Daily GenAI Token Quotas** | Cloud Quotas (`GenAiInputTokensPerUserPerDay`, `GenAiOutputTokensPerUserPerDay`) | Runaway `AI.*` loops or unguarded `thoughts_token_count` growth (output quotas include reasoning tokens; excludes `AI.EMBED`) |
| **Connection-Scoped IAM** | Grant `roles/bigquery.connectionUser` on one connection via REST `:getIamPolicy` / `:setIamPolicy` (`etag`); withhold `roles/aiplatform.user` from humans | Direct out-of-band Vertex AI API calls by analysts (note: Authorized Views do not bypass `bigquery.connections.use`) |
| **Custom Org Policies** | CEL constraints on `bigquery.googleapis.com/Model` (Preview) | Enforces CMEK, `model_registry = 'VERTEX_AI'`, or approved `model_type` at `CREATE MODEL` time (does not intercept inline zero-DDL `AI.*`) |
| **Reservation Guardrails** | `ALTER PROJECT SET OPTIONS (region-us.disable_on_demand_billing = TRUE, region-us.reservation_override_mode = 'DISALLOWED')` | Prevents scheduled ML/AI jobs from silently spilling onto on-demand per-TiB billing or starving BI slot pools |

### Decision table across monitoring and triage layers

All drift scores, evaluation metrics, token counts, and spend projections below come directly from this notebook's live BigQuery runs with zero `MODEL` artifact in `bq_ml`.

| Dimension | SQL Drift Gate (`ML.VALIDATE_DATA_DRIFT` + `ML.DESCRIBE_DATA` + `ML.BUCKETIZE`) | Delayed Ground-Truth Audit (`ML.METRICS` + SQL `Brier`) | Typed AI Incident Triage (`AI.AGG`, `gemini-3.8-flash` vs. `gemini-4-neon`) |
|---|---|---|---|
| **Requires `MODEL` object?** | No (3-arg table-native form) | No (operates on materialized `TABLE`) | No (aggregates `17` structured evidence rows) |
| **Live measured signal** | `0` clean anomalies; `hours_per_week` jumped `4.0x` (`0.0447` → `0.1774`) from `1` outlier while `ML.BUCKETIZE` held at `0.0525` → `0.0527` | `accuracy` `0.8326` → `0.7408`, `brier` `0.1141` → `0.1704`; `BOOL` (`0.7520` F1) vs. `STRING` (`0.7403` macro F1) verified | Both returned `HIGH` severity + `retraining_required = True`, separating `max = 240/300` outliers from real covariate shift |
| **Live `gen_ai_stats` / scan cost** | `4.12 MB` combined SQL scan (`$0.0234` / `1,000` runs, `0` AI tokens) | Included in `4.12 MB` SQL scan (`0` AI tokens) | `gemini-3.8-flash`: `2,584` tok (`806` thoughts, `$5.34`/1k, `10.09s`) · `gemini-4-neon`: `4,992` tok (`2,780` thoughts, `$55.93`/1k, `32.27s`) |
| **Key operational gotcha** | Single numeric outlier shifts 10-bucket `[min, max]` JSD; pair with `ML.DESCRIBE_DATA` (`stddev`, `min`/`max`) + fixed-bin `ML.BUCKETIZE` | `BOOL` computes positive-class binary metrics whereas `STRING` computes 2-class macro averages; materialize `TABLE` first | Reasoning `thoughts_token_count` (`71%`–`82%` of output tokens) bills at output rates; filter `statement_type != 'SCRIPT'` in `gen_ai_stats` |
| **Best for** | Continuous hourly/daily drift gates on external or BQML serving logs with deterministic outlier defense | Objective accuracy, F1, and calibration tracking across native, foundation, and external models after labels arrive | Turning anomaly-gated drift + accuracy deltas into grounded, typed on-call incident tickets without letting an LLM invent arithmetic |

---
## Related content

- `functions/model_monitoring` (`functions/model_monitoring/`) — deep dive into `ML.VALIDATE_DATA_SKEW`, `ML.VALIDATE_DATA_DRIFT`, TFDV protos, and the exact 10-bucket histogram alignment math.
- `functions/exploration` (`functions/exploration/`) — `ML.DESCRIBE_DATA` profiling and hidden placeholder-null detection (`' ?'` in `census_adult_income`).
- `functions/bucketizing` (`functions/bucketizing/`) — `ML.BUCKETIZE` split points, `output_format`, and `exclude_boundaries` behavior.
- `functions/evaluation` (`functions/evaluation/`) — model-free `ML.METRICS` vs. `ML.EVALUATE`, `BOOL` vs. `STRING` parity, and `TABLE` materialization.
- `bigquery-ai/functions/ai_agg` (`AI.AGG (BigQuery AI)`) and `bigquery-ai/workflows/enterprise_search_rerank` (`Enterprise Search & Rerank (BigQuery AI)`) — typed `output_schema` (`NOT NULL OPTIONS`) and multi-job `gen_ai_stats` auditing.
- `pipelines` (`pipelines/`) — 9 production orchestrators wrapping drift-gated conditional retraining.
