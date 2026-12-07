> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb)

# Probability Calibration & Cost-Sensitive Decision Thresholding — BigQuery ML

Strong ranking (`ROC-AUC`, `PR-AUC`) does not guarantee calibrated probabilities. On imbalanced classification tasks, training with `auto_class_weights = TRUE` balances the effective class prior to `50/50` and preserves those reweighted odds at `ML.PREDICT` time, while boosted trees also compress or stretch log-odds slopes. Whenever downstream decisions depend on probability scale — expected dollar loss, risk pricing, alert-volume forecasting, or model blending — uncalibrated scores misprice risk and misplace decision cutoffs.

This workflow builds, calibrates, audits, and threshold-optimizes a fraud classifier entirely inside BigQuery SQL on `284,807` real credit-card transactions using a strict **3-way chronological (`Time`) split** (`Train` 60% / `Cal` 20% / `Test` 20%):

1. **Step 1 — 3-way chronological split and uncalibrated baseline (`BOOSTED_TREE_CLASSIFIER`):** Train `BOOSTED_TREE_CLASSIFIER` (`auto_class_weights = TRUE`, `xgboost_version = '2.1'`) on `Train`, score held-out `Cal` and `Test`, and measure raw probability inflation (`mean_p`, `SUM(p)` vs. actual frauds, `Brier`, `log_loss`, and `0.50` metrics).
2. **Step 2 — Closed-form Bayes prior-odds inversion (zero-fit SQL):** Shift raw log-odds inline by `LN(pi_train / (1 - pi_train))` to undo the `50/50` reweighting intercept with zero extra model training, and measure what residual slope distortion remains.
3. **Step 3 — Native BigQuery ML Platt scaling (1-feature `LOGISTIC_REG` on held-out `Cal` logits):** Fit a 1-feature `LOGISTIC_REG` (`auto_class_weights = FALSE`, `l2_reg = 0`) on held-out `Cal` logits (`logit_raw -> is_fraud`), inspect convergence (`ML.TRAINING_INFO`) and learned slope/intercept (`ML.WEIGHTS`), and contrast it live against an in-sample `Train`-fit calibrator to demonstrate calibration overfitting.
4. **Step 4 — SQL quantile reliability curves and Expected Calibration Error (ECE):** Compute reliability curves and ECE in pure SQL and render a reliability diagram comparing Raw, Bayes, and Platt scores on `Test`.
5. **Step 5 — Cost-sensitive thresholding and fixed queue capacity:** Compare four decision policies via `ML.ROC_CURVE` and SQL cost sweeps — default `0.50`, `F1`-optimal, Bayes expected-dollar-loss (`p* = C_FP / (C_FP + C_FN)` with `$15` review cost vs. transaction `Amount`), and fixed Top-K review capacity — proving why Bayes cost rules fail on raw scores and succeed after calibration.

**Models used:** `models/boosted_tree_classifier` (`BOOSTED_TREE_CLASSIFIER`) | `models/logistic_regression` (`LOGISTIC_REG`)
**Functions used:** `ML.PREDICT` | `ML.ROC_CURVE` | `ML.TRAINING_INFO` | `ML.WEIGHTS` | `functions/evaluation` (`ML.METRICS`)

**Related fraud workflows:** `workflows/anomaly_fraud_detection` (`Anomaly / Fraud Detection`) (unsupervised vs. supervised fraud detection and Step 4 Bayes recalibration) | `workflows/two_stage_fraud_cascade` (`Two-Stage Fraud Cascade`) (Stage-1 `BOOSTED_TREE_CLASSIFIER` + Stage-2 `TabFM 1.1` cascade) | `bigquery-ai/workflows/rare_fraud_detection` (`Rare-Event Fraud Detection`) (zero-training `TabFM 1.1` deep dive)

**Data:** [`bigquery-public-data.ml_datasets.ulb_fraud_detection`](https://console.cloud.google.com/marketplace/product/bigquery-public-datasets) — `284,807` European cardholder transactions, `492` frauds (`0.173%`), features `V1`–`V28` and `Amount` (`Time` used strictly for chronological splitting and excluded from model features).

**Launch stage:** `BOOSTED_TREE_CLASSIFIER`, `LOGISTIC_REG`, `ML.PREDICT`, `ML.ROC_CURVE`, `ML.TRAINING_INFO`, and `ML.WEIGHTS` are GA; `ML.METRICS` is in Preview.

**References:** `RESOURCES.md` (Full reference) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ml` dataset exists. No Cloud resource connection is required — every model and function runs natively inside BigQuery on end-user credentials.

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
import math
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from google.cloud import bigquery
from sklearn.metrics import average_precision_score, roc_auc_score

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

# 29 model features (Time is excluded from modeling to prevent temporal leakage)
FEATURE_COLS = [f'V{i}' for i in range(1, 29)] + ['Amount']
FEATURE_SQL = ', '.join(FEATURE_COLS)

# Asymmetric review cost for Step 5 ($15 false-positive review/friction vs. transaction Amount)
REVIEW_COST_USD = 15.0
```

---
## Step 1 — 3-way chronological split and uncalibrated baseline (`BOOSTED_TREE_CLASSIFIER`)

A post-hoc probability calibrator must be fitted on predictions the base classifier **did not train on**. If you fit Platt scaling on `Train` predictions, a high-capacity tree model has already memorized training examples and separated its in-sample logits far more sharply than on unseen data. Fitting a calibrator on those near-separable training scores learns distorted slope and intercept parameters (an overly steep slope and shifted intercept) that misprice risk and degrade log loss on unseen future traffic.

To keep training, calibration, and final evaluation strictly isolated, we divide `ulb_fraud_detection` chronologically by `Time` into three non-overlapping tables:
- **`workflow_cal_train` (first `60%`):** Fits the base `BOOSTED_TREE_CLASSIFIER` and estimates `pi_train`.
- **`workflow_cal_cal` (next `20%`):** Fits the Platt scaling calibrator and selects out-of-sample thresholds.
- **`workflow_cal_test` (final `20%`):** Untouched out-of-time (OOT) evaluation set used strictly for final reporting.

We assign a deterministic `row_id` via `ROW_NUMBER()` (guarding against `1,081` exact duplicate rows in `ulb_fraud_detection`), cast `Class = 1` to `BOOL` (`is_fraud`), and exclude `Time` from all model features.

```python
for split_name, where_clause in [
    ('workflow_cal_train', 'row_id <= CAST(FLOOR(total_n * 0.6) AS INT64)'),
    ('workflow_cal_cal', 'row_id > CAST(FLOOR(total_n * 0.6) AS INT64) AND row_id <= CAST(FLOOR(total_n * 0.8) AS INT64)'),
    ('workflow_cal_test', 'row_id > CAST(FLOOR(total_n * 0.8) AS INT64)'),
]:
    client.query(f'''
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{split_name}` AS
    WITH ordered AS (
      SELECT
        ROW_NUMBER() OVER (ORDER BY Time, Amount, V1, V2, V3) AS row_id,
        COUNT(*) OVER () AS total_n,
        Time AS tx_time,
        {FEATURE_SQL},
        (Class = 1) AS is_fraud
      FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`
    )
    SELECT row_id, tx_time, {FEATURE_SQL}, is_fraud
    FROM ordered
    WHERE {where_clause}
    ''').result()

split_df = client.query(f'''
SELECT
  '1_train (first 60%)' AS split,
  COUNT(*) AS n_rows,
  COUNTIF(is_fraud) AS frauds,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4) AS fraud_pct,
  ROUND(AVG(IF(is_fraud, Amount, NULL)), 2) AS avg_fraud_usd,
  ROUND(SUM(IF(is_fraud, Amount, 0.0)), 2) AS total_fraud_usd,
  MIN(tx_time) AS min_time,
  MAX(tx_time) AS max_time
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_train`
UNION ALL
SELECT
  '2_cal (next 20%)' AS split,
  COUNT(*) AS n_rows,
  COUNTIF(is_fraud) AS frauds,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4) AS fraud_pct,
  ROUND(AVG(IF(is_fraud, Amount, NULL)), 2) AS avg_fraud_usd,
  ROUND(SUM(IF(is_fraud, Amount, 0.0)), 2) AS total_fraud_usd,
  MIN(tx_time) AS min_time,
  MAX(tx_time) AS max_time
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal`
UNION ALL
SELECT
  '3_test (final 20%)' AS split,
  COUNT(*) AS n_rows,
  COUNTIF(is_fraud) AS frauds,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4) AS fraud_pct,
  ROUND(AVG(IF(is_fraud, Amount, NULL)), 2) AS avg_fraud_usd,
  ROUND(SUM(IF(is_fraud, Amount, 0.0)), 2) AS total_fraud_usd,
  MIN(tx_time) AS min_time,
  MAX(tx_time) AS max_time
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test`
ORDER BY split
''', job_config=NO_CACHE).to_dataframe()

TRAIN_PRIOR = float(split_df.loc[0, 'frauds']) / float(split_df.loc[0, 'n_rows'])
CAL_PRIOR = float(split_df.loc[1, 'frauds']) / float(split_df.loc[1, 'n_rows'])
TEST_ROWS = int(split_df.loc[2, 'n_rows'])
TEST_FRAUDS = int(split_df.loc[2, 'frauds'])
TEST_FRAUD_USD = float(split_df.loc[2, 'total_fraud_usd'])
CAL_AVG_FRAUD_USD = float(split_df.loc[1, 'avg_fraud_usd'])
TRAIN_AVG_FRAUD_USD = float(split_df.loc[0, 'avg_fraud_usd'])

print(f'Training base rate pi_train = {TRAIN_PRIOR:.6f} ({TRAIN_PRIOR * 100:.4f}%)')
print(f'Calibration base rate pi_cal = {CAL_PRIOR:.6f} ({CAL_PRIOR * 100:.4f}%)')
print(f'Test OOT holdout: {TEST_ROWS:,} rows, {TEST_FRAUDS} frauds, ${TEST_FRAUD_USD:,.2f} fraud exposure')
display(split_df)
```

```python
t0 = time.time()
xgb_job = client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_xgb`
OPTIONS(
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['is_fraud'],
  auto_class_weights = TRUE,
  xgboost_version = '2.1',
  data_split_method = 'NO_SPLIT'
) AS
SELECT {FEATURE_SQL}, is_fraud
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_train`
''')
xgb_job.result()
xgb_train_s = round(time.time() - t0, 2)
print(f'Trained workflow_cal_xgb on workflow_cal_train in {xgb_train_s}s')
```

```python
# Score Train (for the leaky-calibrator contrast in Step 3), Cal, and Test
for src_tbl, dst_tbl in [
    ('workflow_cal_train', 'workflow_cal_train_scores'),
    ('workflow_cal_cal', 'workflow_cal_cal_scores'),
    ('workflow_cal_test', 'workflow_cal_test_scores'),
]:
    client.query(f'''
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.{dst_tbl}` AS
    WITH raw AS (
      SELECT
        row_id,
        Amount,
        is_fraud,
        COALESCE(
          (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
          0.0
        ) AS p_raw
      FROM ML.PREDICT(
        MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_xgb`,
        (SELECT row_id, {FEATURE_SQL}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.{src_tbl}`)
      )
    ),
    clamped AS (
      SELECT
        row_id,
        Amount,
        is_fraud,
        p_raw,
        LEAST(GREATEST(p_raw, 1e-12), 1.0 - 1e-12) AS p_c
      FROM raw
    )
    SELECT
      row_id,
      Amount,
      is_fraud,
      p_raw,
      LN(p_c / (1.0 - p_c)) AS logit_raw
    FROM clamped
    ''', job_config=NO_CACHE).result()

raw_baseline_df = client.query(f'''
WITH stacked AS (
  SELECT '1_train (in-sample)' AS split, is_fraud, p_raw FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_train_scores`
  UNION ALL
  SELECT '2_cal (held-out)' AS split, is_fraud, p_raw FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_scores`
  UNION ALL
  SELECT '3_test (OOT holdout)' AS split, is_fraud, p_raw FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_scores`
)
SELECT
  split,
  COUNT(*) AS n_rows,
  COUNTIF(is_fraud) AS actual_frauds,
  ROUND(AVG(p_raw), 6) AS mean_p_raw,
  ROUND(SUM(p_raw), 2) AS expected_frauds_raw,
  ROUND(AVG(POW(IF(is_fraud, 1.0, 0.0) - p_raw, 2)), 6) AS brier,
  ROUND(-AVG(
    IF(is_fraud, 1.0, 0.0) * LN(LEAST(GREATEST(p_raw, 1e-12), 1.0 - 1e-12))
    + IF(is_fraud, 0.0, 1.0) * LN(1.0 - LEAST(GREATEST(p_raw, 1e-12), 1.0 - 1e-12))
  ), 6) AS log_loss,
  COUNTIF(p_raw >= 0.50) AS alerts_0_50,
  ROUND(SAFE_DIVIDE(COUNTIF(p_raw >= 0.50 AND is_fraud), COUNTIF(p_raw >= 0.50)), 4) AS precision_0_50,
  ROUND(SAFE_DIVIDE(COUNTIF(p_raw >= 0.50 AND is_fraud), COUNTIF(is_fraud)), 4) AS recall_0_50
FROM stacked
GROUP BY split
ORDER BY split
''', job_config=NO_CACHE).to_dataframe()

print('=== Uncalibrated Baseline Across Splits (BOOSTED_TREE_CLASSIFIER, auto_class_weights = TRUE) ===')
display(raw_baseline_df)
```

**Step 1 takeaway (verified live across the 3-way chronological split):**

- **Base-rate drift across time:** `1_train` (`170,884` rows, `360` frauds, `0.2107%`), `2_cal` (`56,961` rows, `57` frauds, `0.1001%`), and `3_test` (`56,962` rows, `75` frauds, `0.1317%`, `$7,729.26` fraud exposure) partition `ulb_fraud_detection` with zero temporal overlap.
- **Severe raw probability inflation from `auto_class_weights = TRUE`:** On `3_test`, `workflow_cal_xgb` (`292.17s` training) predicts `mean_p_raw = 0.007668` and **`expected_frauds_raw = 436.79` against `75` actual frauds (`5.8x` inflation)**, driving `brier = 0.000877`, `log_loss = 0.008797`, and `0.50` precision of `0.7432` (`74` alerts, `55` TP).
- **In-sample memorization disqualifies `Train` for calibration:** On `1_train`, the tree achieves `recall_0_50 = 1.0000` (`360/360` frauds) vs. `0.7368` on `2_cal` and `0.7333` on `3_test` — fitting a calibrator on those memorized training logits causes calibration overfitting (measured directly in Step 3).

---
## Step 2 — Closed-form Bayes prior-odds inversion (zero-fit SQL)

Because `auto_class_weights = TRUE` reweights the training objective to an effective `50/50` class prior ($\operatorname{logit}(0.50) = 0$), Bayes' rule gives an exact closed-form intercept shift back to the training base rate $\pi_{\text{train}}$ with **zero additional fitting**:

$$\operatorname{logit}(p_{\text{bayes}}) = \operatorname{logit}(p_{\text{raw}}) + \ln\left(\frac{\pi_{\text{train}}}{1 - \pi_{\text{train}}}\right)$$

Here we apply that single inline SQL expression using only `pi_train` (never touching `Cal` or `Test` labels) and inspect how much probability error disappears immediately — and how much residual calibration error remains from logit slope distortion.

```python
BAYES_SHIFT = math.log(TRAIN_PRIOR / (1.0 - TRAIN_PRIOR))
print(f'Closed-form Bayes log-odds shift using pi_train ({TRAIN_PRIOR:.6f}): {BAYES_SHIFT:.6f}')

bayes_compare_df = client.query(f'''
WITH scored AS (
  SELECT
    is_fraud,
    p_raw,
    1.0 / (1.0 + EXP(-(logit_raw + ({BAYES_SHIFT:.12f})))) AS p_bayes
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_scores`
),
stacked AS (
  SELECT '1_Raw (auto_class_weights = TRUE)' AS method, is_fraud, p_raw AS p FROM scored
  UNION ALL
  SELECT '2_Bayes Prior-Odds (inline SQL)' AS method, is_fraud, p_bayes AS p FROM scored
)
SELECT
  method,
  COUNTIF(is_fraud) AS actual_frauds,
  ROUND(AVG(p), 6) AS mean_p,
  ROUND(SUM(p), 2) AS expected_frauds,
  ROUND(AVG(POW(IF(is_fraud, 1.0, 0.0) - p, 2)), 6) AS brier,
  ROUND(-AVG(
    IF(is_fraud, 1.0, 0.0) * LN(LEAST(GREATEST(p, 1e-12), 1.0 - 1e-12))
    + IF(is_fraud, 0.0, 1.0) * LN(1.0 - LEAST(GREATEST(p, 1e-12), 1.0 - 1e-12))
  ), 6) AS log_loss,
  COUNTIF(p >= 0.50) AS alerts_0_50,
  COUNTIF(p >= 0.50 AND is_fraud) AS tp_0_50,
  ROUND(SAFE_DIVIDE(COUNTIF(p >= 0.50 AND is_fraud), COUNTIF(p >= 0.50)), 4) AS precision_0_50,
  ROUND(SAFE_DIVIDE(COUNTIF(p >= 0.50 AND is_fraud), COUNTIF(is_fraud)), 4) AS recall_0_50
FROM stacked
GROUP BY method
ORDER BY method
''', job_config=NO_CACHE).to_dataframe()

display(bayes_compare_df)
```

**Step 2 takeaway (verified live on `56,962` `Test` rows):**

- **Zero-fit intercept correction slashes probability error:** Adding the closed-form shift `LN(pi_train / (1 - pi_train)) = -6.160527` inline in SQL cuts `brier` **`27.0%`** (`0.000877` → `0.000640`) and `log_loss` **`48.5%`** (`0.008797` → `0.004532`), while raising `0.50`-threshold precision from `0.7432` to `1.0000` (`34/34` TP).
- **Residual distortion from fixed slope and base-rate shift:** Because closed-form Bayes keeps slope locked at `1.0` and relies solely on the `50/50` training assumption, `expected_frauds` undershoots truth (`29.23` vs. `75` actual frauds) and `0.50` recall drops to `0.4533`. Correcting both intercept and slope requires a 2-parameter calibrator fit on held-out `Cal` scores.

---
## Step 3 — Native BigQuery ML Platt scaling (`LOGISTIC_REG` on held-out `Cal` logits)

Platt scaling fits a two-parameter logistic map on the base model's out-of-sample logits:

$$p_{\text{platt}} = \sigma(a \cdot \operatorname{logit}(p_{\text{raw}}) + b)$$

In BigQuery ML, that is literally a 1-feature `LOGISTIC_REG` (`auto_class_weights = FALSE`, `l2_reg = 0`, `data_split_method = 'NO_SPLIT'`) trained on `workflow_cal_cal_scores` (`logit_raw -> is_fraud`).

Two BigQuery ML details matter here:
1. **`NORMAL_EQUATION` is `LINEAR_REG`-only:** `LOGISTIC_REG` optimizes binary cross-entropy iteratively via gradient descent (passing `optimize_strategy = 'NORMAL_EQUATION'` errors). Setting `max_iterations = 50` and `min_rel_progress = 1e-6` ensures full convergence, which we verify directly via `ML.TRAINING_INFO`.
2. **Why `Cal` must be held out:** Alongside the honest calibrator (`workflow_cal_platt`, fit on `Cal`), we train an identical 1-feature `LOGISTIC_REG` on in-sample `Train` predictions (`workflow_cal_platt_leaky`) so we can measure the leakage penalty on `Test`.

```python
# 1. Honest Platt scaling calibrator fit strictly on held-out Cal logits
#    and 2. Leaky diagnostic calibrator fit improperly on in-sample Train logits
#    (Submitted concurrently on distinct model names to cut wall-clock runtime)
t0 = time.time()
platt_job = client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt`
OPTIONS(
  model_type = 'LOGISTIC_REG',
  input_label_cols = ['is_fraud'],
  auto_class_weights = FALSE,
  l2_reg = 0,
  data_split_method = 'NO_SPLIT',
  max_iterations = 50,
  ls_init_learn_rate = 10.0,
  min_rel_progress = 1e-6
) AS
SELECT logit_raw, is_fraud
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_scores`
''')

leaky_job = client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt_leaky`
OPTIONS(
  model_type = 'LOGISTIC_REG',
  input_label_cols = ['is_fraud'],
  auto_class_weights = FALSE,
  l2_reg = 0,
  data_split_method = 'NO_SPLIT',
  max_iterations = 50,
  ls_init_learn_rate = 10.0,
  min_rel_progress = 1e-6
) AS
SELECT logit_raw, is_fraud
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_train_scores`
''')

platt_job.result()
platt_train_s = round(time.time() - t0, 2)
leaky_job.result()
both_train_s = round(time.time() - t0, 2)

print(f'Trained honest workflow_cal_platt on Cal (56,961 rows) in {platt_train_s}s (both models done in {both_train_s}s)')

# Verify convergence via ML.TRAINING_INFO
train_info_df = client.query(f'''
SELECT iteration, ROUND(loss, 6) AS loss, ROUND(learning_rate, 4) AS learning_rate, duration_ms
FROM ML.TRAINING_INFO(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt`)
ORDER BY iteration
''', job_config=NO_CACHE).to_dataframe()
print(f'ML.TRAINING_INFO converged in {len(train_info_df)} iterations (final loss = {train_info_df["loss"].iloc[-1]:.6f}):')
display(train_info_df.tail(5))

# Inspect learned slope (a) and intercept (b) via ML.WEIGHTS
weights_df = client.query(f'''
SELECT 'Honest Platt (fit on Cal)' AS calibrator, processed_input, ROUND(weight, 6) AS weight
FROM ML.WEIGHTS(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt`)
UNION ALL
SELECT 'Leaky Platt (fit on Train)' AS calibrator, processed_input, ROUND(weight, 6) AS weight
FROM ML.WEIGHTS(MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt_leaky`)
ORDER BY calibrator, processed_input
''', job_config=NO_CACHE).to_dataframe()
print(f'Learned Platt parameters vs. Bayes theoretical slope=1.000000, shift={BAYES_SHIFT:.6f}:')
display(weights_df)
```

```python
# Materialize unified Test table with all probability variants + 0.50 BOOL labels for ML.METRICS
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all` AS
WITH platt_honest AS (
  SELECT
    row_id,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS p_platt
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt`,
    (SELECT row_id, logit_raw FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_scores`)
  )
),
platt_leaky AS (
  SELECT
    row_id,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS p_platt_leaky
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt_leaky`,
    (SELECT row_id, logit_raw FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_scores`)
  )
)
SELECT
  t.row_id,
  t.Amount,
  t.is_fraud,
  t.p_raw,
  t.logit_raw,
  1.0 / (1.0 + EXP(-(t.logit_raw + ({BAYES_SHIFT:.12f})))) AS p_bayes,
  ph.p_platt,
  pl.p_platt_leaky,
  (t.p_raw >= 0.50) AS pred_raw_0_50,
  (1.0 / (1.0 + EXP(-(t.logit_raw + ({BAYES_SHIFT:.12f})))) >= 0.50) AS pred_bayes_0_50,
  (ph.p_platt >= 0.50) AS pred_platt_0_50,
  (pl.p_platt_leaky >= 0.50) AS pred_leaky_0_50
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_scores` AS t
INNER JOIN platt_honest AS ph USING (row_id)
INNER JOIN platt_leaky AS pl USING (row_id)
''', job_config=NO_CACHE).result()

# Also materialize Cal scores with Bayes & Platt so Step 5 thresholds can be tuned strictly on Cal
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_all` AS
WITH platt_cal AS (
  SELECT
    row_id,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS p_platt
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt`,
    (SELECT row_id, logit_raw FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_scores`)
  )
)
SELECT
  c.row_id,
  c.Amount,
  c.is_fraud,
  c.p_raw,
  1.0 / (1.0 + EXP(-(c.logit_raw + ({BAYES_SHIFT:.12f})))) AS p_bayes,
  pc.p_platt
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_scores` AS c
INNER JOIN platt_cal AS pc USING (row_id)
''', job_config=NO_CACHE).result()

# Model-free ML.METRICS at 0.50 across all four score types on identical Test rows (BOOL binary metrics)
ml_metrics_050 = client.query(f'''
SELECT '1_Raw (XGB auto_class_weights)' AS method, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`, predicted_col => 'pred_raw_0_50', actual_col => 'is_fraud', task_type => 'classification')
UNION ALL
SELECT '2_Bayes Prior-Odds (inline SQL)' AS method, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`, predicted_col => 'pred_bayes_0_50', actual_col => 'is_fraud', task_type => 'classification')
UNION ALL
SELECT '3_Platt Scaling (fit on Cal)' AS method, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`, predicted_col => 'pred_platt_0_50', actual_col => 'is_fraud', task_type => 'classification')
UNION ALL
SELECT '4_Leaky Platt (fit on Train)' AS method, *
FROM ML.METRICS(TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`, predicted_col => 'pred_leaky_0_50', actual_col => 'is_fraud', task_type => 'classification')
ORDER BY method
''', job_config=NO_CACHE).to_dataframe()

# Proper scoring rules (Brier, log_loss, expected frauds) on Test
cal_summary_df = client.query(f'''
WITH stacked AS (
  SELECT '1_Raw (XGB auto_class_weights)' AS method, is_fraud, p_raw AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT '2_Bayes Prior-Odds (inline SQL)' AS method, is_fraud, p_bayes AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT '3_Platt Scaling (fit on Cal)' AS method, is_fraud, p_platt AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT '4_Leaky Platt (fit on Train)' AS method, is_fraud, p_platt_leaky AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
)
SELECT
  method,
  COUNTIF(is_fraud) AS actual_frauds,
  ROUND(AVG(p), 6) AS mean_p,
  ROUND(SUM(p), 2) AS expected_frauds,
  ROUND(AVG(POW(IF(is_fraud, 1.0, 0.0) - p, 2)), 6) AS brier,
  ROUND(-AVG(
    IF(is_fraud, 1.0, 0.0) * LN(LEAST(GREATEST(p, 1e-12), 1.0 - 1e-12))
    + IF(is_fraud, 0.0, 1.0) * LN(1.0 - LEAST(GREATEST(p, 1e-12), 1.0 - 1e-12))
  ), 6) AS log_loss,
  COUNTIF(p >= 0.50) AS alerts_0_50
FROM stacked
GROUP BY method
ORDER BY method
''', job_config=NO_CACHE).to_dataframe()

# Confirm rank invariance (ROC-AUC and PR-AUC identical across all monotonic transforms)
test_arr = client.query(f'''
SELECT is_fraud, p_raw, p_bayes, p_platt, p_platt_leaky
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
''', job_config=NO_CACHE).to_dataframe()
for col in ['p_raw', 'p_bayes', 'p_platt', 'p_platt_leaky']:
    print(f'{col:14s} -> ROC-AUC = {roc_auc_score(test_arr["is_fraud"], test_arr[col]):.4f}, PR-AUC = {average_precision_score(test_arr["is_fraud"], test_arr[col]):.4f}')

print('\n=== Proper Scoring Rules on Identical 56,962 Test Rows (75 Frauds) ===')
display(cal_summary_df)
print('=== Model-Free ML.METRICS at 0.50 Threshold (BOOL Binary Positive Class) ===')
display(ml_metrics_050.round(4))
```

**Step 3 takeaway (verified live on identical `56,962` `Test` rows, `ROC-AUC = 0.9669`, `PR-AUC = 0.7456` invariant across all transforms):**

- **Convergence and learned weights (`ML.TRAINING_INFO` + `ML.WEIGHTS`):** Using `ls_init_learn_rate = 10.0`, `max_iterations = 50`, and `min_rel_progress = 1e-6`, `workflow_cal_platt` flattened cleanly at `loss = 0.002480` (`155.29s`) with slope `1.014335` and intercept `-3.363311` (versus Bayes's theoretical `-6.160527` shift).
- **Honest Platt (`Cal`) delivers the strongest proper scoring rules:** On untouched `Test`, Platt scaling cuts **`brier` by `46.5%`** vs. Raw (`0.000877` → **`0.000469`**, `26.7%` below Bayes), cuts **`log_loss` by `63.8%`** vs. Raw (`0.008797` → **`0.003186`**, `29.7%` below Bayes), moves `expected_frauds` to **`66.81`** (closest to `75` actual frauds), and reaches top `0.50` `ML.METRICS` `f1_score` (**`0.7727`**, `precision = 0.8947`, `recall = 0.6800`, vs. `0.7383` Raw and `0.6239` Bayes).
- **In-sample leakage penalty confirmed live:** `workflow_cal_platt_leaky` (improperly fit on memorized `Train` logits) learned a steeper slope (`1.179128`) and shifted intercept (`-3.707389`), degrading `Test` `log_loss` by `7.1%` (`0.003186` → `0.003412`), worsening `brier` (`0.000469` → `0.000475`), and pushing `expected_frauds` further from truth (`60.51`).

---
## Step 4 — SQL quantile reliability curves and Expected Calibration Error (ECE)

Summary losses like `Brier` and `log_loss` combine discrimination and calibration into one scalar. To inspect calibration directly across the probability spectrum, we compute **Expected Calibration Error (ECE)** and **reliability curves** in pure GoogleSQL:

$$\text{ECE} = \sum_{b=1}^{B} \frac{n_b}{N} \left| \bar{y}_b - \bar{p}_b \right|$$

On a `0.13%` rare-event table, naive equal-width `[0, 1]` deciles place more than `99.5%` of transactions into the lowest bin `[0.0, 0.1)`. We therefore compute **both**:
1. **10-bin equal-width ECE** across all `56,962` `Test` rows (standard benchmark definition, where probability miscalibration in the active alert tail shows up immediately).
2. **Risk-focused reliability bins** (`NTILE(10)` within the active upper risk tail plus `10` equal-width bins) so the reliability diagram clearly reveals where each method over-predicts or under-predicts actual fraud rates.

```python
# 1. Pure SQL equal-width 10-bin ECE and adaptive quantile (20-bin) ECE across all 56,962 Test rows
ece_df = client.query(f'''
WITH stacked AS (
  SELECT '1_Raw (XGB)' AS method, is_fraud, p_raw AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT '2_Bayes SQL' AS method, is_fraud, p_bayes AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT '3_Platt (Cal)' AS method, is_fraud, p_platt AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT '4_Platt (Leaky Train)' AS method, is_fraud, p_platt_leaky AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
),
eq_width AS (
  SELECT
    method,
    LEAST(CAST(FLOOR(p * 10) AS INT64), 9) AS bin_id,
    COUNT(*) AS n_bin,
    AVG(p) AS mean_p,
    AVG(IF(is_fraud, 1.0, 0.0)) AS obs_rate
  FROM stacked
  GROUP BY method, bin_id
),
eq_width_ece AS (
  SELECT
    method,
    ROUND(SUM(n_bin * ABS(obs_rate - mean_p)) / SUM(n_bin), 6) AS ece_10bin_width,
    ROUND(MAX(ABS(obs_rate - mean_p)), 4) AS mce_10bin_width
  FROM eq_width
  GROUP BY method
),
top_tail_quantiles AS (
  SELECT
    method,
    is_fraud,
    p,
    ROW_NUMBER() OVER (PARTITION BY method ORDER BY p DESC) AS rnk
  FROM stacked
),
tail_bins AS (
  SELECT
    method,
    NTILE(10) OVER (PARTITION BY method ORDER BY p ASC) AS tail_bin,
    is_fraud,
    p
  FROM top_tail_quantiles
  WHERE rnk <= 500
),
tail_ece AS (
  SELECT
    method,
    ROUND(SUM(n_bin * ABS(obs_rate - mean_p)) / SUM(n_bin), 4) AS top500_quantile_ece
  FROM (
    SELECT method, tail_bin, COUNT(*) AS n_bin, AVG(p) AS mean_p, AVG(IF(is_fraud, 1.0, 0.0)) AS obs_rate
    FROM tail_bins
    GROUP BY method, tail_bin
  )
  GROUP BY method
)
SELECT
  w.method,
  w.ece_10bin_width,
  w.mce_10bin_width,
  t.top500_quantile_ece
FROM eq_width_ece AS w
INNER JOIN tail_ece AS t USING (method)
ORDER BY w.method
''', job_config=NO_CACHE).to_dataframe()

print('=== Pure SQL Expected Calibration Error (ECE) on 56,962 Test Rows ===')
display(ece_df)

# 2. Pure SQL reliability curve points: 10 quantile bins over the Top 500 riskiest Test transactions
rel_df = client.query(f'''
WITH stacked AS (
  SELECT 'Raw (XGB auto_class_weights)' AS method, is_fraud, p_raw AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT 'Bayes Prior-Odds (inline SQL)' AS method, is_fraud, p_bayes AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
  UNION ALL
  SELECT 'Platt Scaling (fit on Cal)' AS method, is_fraud, p_platt AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
),
ranked AS (
  SELECT
    method,
    is_fraud,
    p,
    ROW_NUMBER() OVER (PARTITION BY method ORDER BY p DESC) AS rnk
  FROM stacked
),
binned AS (
  SELECT
    method,
    NTILE(10) OVER (PARTITION BY method ORDER BY p ASC) AS q_bin,
    is_fraud,
    p
  FROM ranked
  WHERE rnk <= 500
)
SELECT
  method,
  q_bin,
  COUNT(*) AS n_bin,
  COUNTIF(is_fraud) AS frauds,
  ROUND(AVG(p), 4) AS mean_pred_p,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)), 4) AS obs_fraud_rate
FROM binned
GROUP BY method, q_bin
ORDER BY method, q_bin
''', job_config=NO_CACHE).to_dataframe()

print('=== Top-500 Risk Tail Quantile Reliability Bins (50 rows/bin, Platt Scaling) ===')
display(rel_df[rel_df['method'] == 'Platt Scaling (fit on Cal)'])

# Chart 1: Reliability Diagram (Left) + Calibration Summary Bars (Right)
fig, axes = plt.subplots(1, 2, figsize=(12.2, 4.6), dpi=120)

styles = {
    'Raw (XGB auto_class_weights)': ('#ea4335', 'o', '--'),
    'Bayes Prior-Odds (inline SQL)': ('#f9ab00', 's', '-.'),
    'Platt Scaling (fit on Cal)': ('#188038', '^', '-'),
}

# Left panel: Reliability diagram on Top-500 active risk tail (10 equal-mass quantile bins)
ax = axes[0]
ax.plot([0, 1], [0, 1], color='#5f6368', linestyle=':', linewidth=1.4, label='Perfect calibration (y = x)')
for method_label, (color, marker, ls) in styles.items():
    sub = rel_df[rel_df['method'] == method_label].sort_values('q_bin')
    ax.plot(
        sub['mean_pred_p'], sub['obs_fraud_rate'],
        color=color, marker=marker, linestyle=ls, linewidth=2.0, markersize=6, label=method_label
    )
ax.set_xlim(-0.02, 1.02)
ax.set_ylim(-0.02, 1.02)
ax.set_xlabel('Mean Predicted Probability (10 Equal-Size Risk-Tail Bins)')
ax.set_ylabel('Observed Fraud Rate')
ax.set_title('Reliability Diagram on Test OOT Risk Tail (Top 500 Rows)')
ax.legend(frameon=False, fontsize=8.5, loc='upper left')

# Right panel: Expected fraud count SUM(p) vs. actual 75 frauds + full-table ECE annotation
ax = axes[1]
bar_methods = [
    '1_Raw (XGB auto_class_weights)',
    '2_Bayes Prior-Odds (inline SQL)',
    '3_Platt Scaling (fit on Cal)',
    '4_Leaky Platt (fit on Train)',
]
bar_labels = ['Raw XGB\n(auto_weights)', 'Bayes\nPrior-Odds', 'Platt Scaling\n(fit on Cal)', 'Leaky Platt\n(fit on Train)']
bar_colors = ['#ea4335', '#f9ab00', '#188038', '#5f6368']
inside_colors = ['white', '#202124', 'white', 'white']
exp_vals = [float(cal_summary_df.loc[cal_summary_df['method'] == m, 'expected_frauds'].iloc[0]) for m in bar_methods]

bars = ax.bar(bar_labels, exp_vals, color=bar_colors, width=0.55)
ax.axhline(TEST_FRAUDS, color='#1a73e8', linestyle='--', linewidth=1.8, label=f'Actual Test frauds ({TEST_FRAUDS})')
ymax = max(exp_vals) * 1.18
for b, val, ic in zip(bars, exp_vals, inside_colors):
    x_mid = b.get_x() + b.get_width() / 2
    near_truth = (TEST_FRAUDS - ymax * 0.11 <= val <= TEST_FRAUDS + ymax * 0.08)
    if near_truth and val >= ymax * 0.10:
        ax.text(x_mid, val * 0.48, f'{val:.1f}', ha='center', va='center', fontsize=9.5, fontweight='bold', color=ic)
    else:
        y_txt = max(val + ymax * 0.02, TEST_FRAUDS + ymax * 0.03) if val > TEST_FRAUDS else val + ymax * 0.02
        ax.text(x_mid, y_txt, f'{val:.1f}', ha='center', va='bottom', fontsize=9.5, fontweight='bold', color='#202124')
ax.set_ylim(0, ymax)
ax.set_ylabel('Expected Frauds on Test = SUM(p)')
ax.set_title(f'Predicted Fraud Volume vs. Truth ({TEST_ROWS:,} Test Rows)')
ax.legend(frameon=False, fontsize=9, loc='upper right')

plt.tight_layout()
plt.show()
```

**Step 4 takeaway (verified live in pure SQL on `56,962` `Test` rows):**

- **Massive ECE reduction across the full table and active tail:** Raw XGBoost records `ece_10bin_width = 0.006361` (`top500_quantile_ece = 0.1580`). Closed-form Bayes cuts full-table ECE **`7.9x`** to `0.000804` (`top500_quantile_ece = 0.0611`), and honest Platt scaling cuts full-table ECE **`25.8x`** to **`0.000247`** (`top500_quantile_ece = 0.0090` — vs. `0.000382` full-table ECE for leaky `Train`-fit Platt).
- **Reliability curve geometry:** In the Top-500 risk tail, Platt scaling hugs the `y = x` perfect-calibration line closely (bin 9: `mean_pred_p = 0.1394` vs. `obs_fraud_rate = 0.16`; bin 10: `mean_pred_p = 0.9502` vs. `obs_fraud_rate = 0.96`), whereas Raw XGB sits far below the diagonal (over-confident) and Bayes sits above the diagonal (under-confident).

---
## Step 5 — Cost-sensitive decision thresholding and fixed queue capacity

In production fraud operations, a decision rule balances two asymmetric dollar costs:
- **False positive review / customer friction cost:** $C_{\text{FP}} = \$15.00$ per flagged legitimate transaction.
- **False negative fraud loss:** $C_{\text{FN}} = \text{Amount}_i$ (the missed transaction dollar amount; average fraud on `Cal` is used for the global Bayes threshold, while each row's exact `Amount` drives the per-transaction Bayes rule).

Under this asymmetric loss matrix ($\text{Cost}(\text{TP}) = \text{Cost}(\text{TN}) = 0$), minimizing expected dollar loss flags a transaction whenever its true fraud probability exceeds the **Bayes-optimal decision boundary**:

$$p^* = \frac{C_{\text{FP}}}{C_{\text{FP}} + C_{\text{FN}}}$$

For a per-transaction rule, that is $p_i > \frac{\$15}{\$15 + \text{Amount}_i}$ — flagging low-dollar frauds only at high probability, and reviewing high-dollar transactions at much lower probability. **This rule depends directly on probability scale**: plugging inflated `p_raw` scores into $p^*$ triggers a flood of expensive false-positive reviews, whereas calibrated probabilities hit near-minimum dollar loss automatically.

Below we inspect `ML.ROC_CURVE` on both `workflow_cal_xgb` and `workflow_cal_platt`, tune an `F1`-optimal threshold strictly on `Cal`, and compare all four operational policies on untouched `Test`:
1. **(a) Default `0.50` cutoff**
2. **(b) `F1`-optimal cutoff** (selected on `Cal`, evaluated on `Test`)
3. **(c) Bayes expected-dollar-loss rules** (global $p^* = C_{\text{FP}} / (C_{\text{FP}} + \overline{\text{Amount}}_{\text{fraud, cal}})$ and per-transaction $p_i^* = C_{\text{FP}} / (C_{\text{FP}} + \text{Amount}_i)$)
4. **(d) Fixed investigator queue capacity** (`Top 0.2%` = `114` reviews, demonstrating rank invariance across monotonic calibrators)

```python
# Native BigQuery ML.ROC_CURVE on both models across clean probability thresholds on Test
roc_compare_df = client.query(f'''
SELECT
  'Raw XGB (auto_class_weights)' AS model,
  ROUND(threshold, 2) AS threshold,
  true_positives + false_positives AS alerts,
  true_positives AS tp,
  false_positives AS fp,
  ROUND(SAFE_DIVIDE(true_positives, true_positives + false_positives), 4) AS precision,
  ROUND(recall, 4) AS recall
FROM ML.ROC_CURVE(
  MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_xgb`,
  (SELECT {FEATURE_SQL}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test`),
  [0.05, 0.10, 0.25, 0.50, 0.75, 0.90]
)
UNION ALL
SELECT
  'Platt Calibrated (LOGISTIC_REG)' AS model,
  ROUND(threshold, 2) AS threshold,
  true_positives + false_positives AS alerts,
  true_positives AS tp,
  false_positives AS fp,
  ROUND(SAFE_DIVIDE(true_positives, true_positives + false_positives), 4) AS precision,
  ROUND(recall, 4) AS recall
FROM ML.ROC_CURVE(
  MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cal_platt`,
  (SELECT logit_raw, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_scores`),
  [0.05, 0.10, 0.25, 0.50, 0.75, 0.90]
)
ORDER BY model, threshold
''', job_config=NO_CACHE).to_dataframe()

print('=== Native ML.ROC_CURVE Operating Points on Test (Raw XGB vs. Platt LOGISTIC_REG) ===')
display(roc_compare_df)
```

```python
# 1. Select F1-optimal thresholds strictly on Cal (zero Test leakage)
cal_grid_df = client.query(f'''
WITH grid AS (
  SELECT t FROM UNNEST([0.005, 0.01, 0.02, 0.03, 0.05, 0.08, 0.10, 0.15, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 0.95, 0.98, 0.99]) AS t
),
stacked AS (
  SELECT 'raw' AS method, is_fraud, p_raw AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_all`
  UNION ALL
  SELECT 'bayes' AS method, is_fraud, p_bayes AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_all`
  UNION ALL
  SELECT 'platt' AS method, is_fraud, p_platt AS p FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_cal_all`
)
SELECT
  s.method,
  g.t AS threshold,
  SAFE_DIVIDE(
    2 * COUNTIF(s.p >= g.t AND s.is_fraud),
    COUNTIF(s.p >= g.t) + COUNTIF(s.is_fraud)
  ) AS f1_cal
FROM stacked AS s
CROSS JOIN grid AS g
GROUP BY s.method, g.t
QUALIFY ROW_NUMBER() OVER (PARTITION BY s.method ORDER BY f1_cal DESC, g.t DESC) = 1
ORDER BY s.method
''', job_config=NO_CACHE).to_dataframe()

f1_thresh = dict(zip(cal_grid_df['method'], cal_grid_df['threshold']))
GLOBAL_BAYES_PSTAR = REVIEW_COST_USD / (REVIEW_COST_USD + CAL_AVG_FRAUD_USD)
print(f'Cal-selected F1-optimal thresholds: {f1_thresh}')
print(f'Global Bayes threshold p* = C_FP / (C_FP + avg_fraud_cal) = ${REVIEW_COST_USD:.0f} / (${REVIEW_COST_USD:.0f} + ${CAL_AVG_FRAUD_USD:.2f}) = {GLOBAL_BAYES_PSTAR:.4f}')

# 2. Evaluate all four operational policies on untouched Test across Raw, Bayes, and Platt
TOP_K_ALERTS = int(round(TEST_ROWS * 0.002))  # Fixed Top 0.2% investigator queue (114 alerts)

policy_df = client.query(f'''
WITH base AS (
  SELECT
    row_id,
    Amount,
    is_fraud,
    p_raw,
    p_bayes,
    p_platt,
    ROW_NUMBER() OVER (ORDER BY p_raw DESC, row_id) AS rank_raw,
    ROW_NUMBER() OVER (ORDER BY p_bayes DESC, row_id) AS rank_bayes,
    ROW_NUMBER() OVER (ORDER BY p_platt DESC, row_id) AS rank_platt,
    SAFE_DIVIDE({REVIEW_COST_USD}, {REVIEW_COST_USD} + Amount) AS row_pstar
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
),
policies AS (
  -- (a) Default 0.50
  SELECT '1_Default 0.50' AS policy, 'Raw XGB' AS score_type, (p_raw >= 0.50) AS flag, is_fraud, Amount FROM base
  UNION ALL
  SELECT '1_Default 0.50', 'Bayes SQL', (p_bayes >= 0.50), is_fraud, Amount FROM base
  UNION ALL
  SELECT '1_Default 0.50', 'Platt (Cal)', (p_platt >= 0.50), is_fraud, Amount FROM base
  UNION ALL
  -- (b) Cal-selected F1-optimal threshold
  SELECT '2_F1-Optimal (Cal)', 'Raw XGB', (p_raw >= {f1_thresh["raw"]}), is_fraud, Amount FROM base
  UNION ALL
  SELECT '2_F1-Optimal (Cal)', 'Bayes SQL', (p_bayes >= {f1_thresh["bayes"]}), is_fraud, Amount FROM base
  UNION ALL
  SELECT '2_F1-Optimal (Cal)', 'Platt (Cal)', (p_platt >= {f1_thresh["platt"]}), is_fraud, Amount FROM base
  UNION ALL
  -- (c1) Global Bayes cost threshold p* = C_FP / (C_FP + avg_fraud_cal)
  SELECT '3a_Bayes Global p*', 'Raw XGB', (p_raw >= {GLOBAL_BAYES_PSTAR:.8f}), is_fraud, Amount FROM base
  UNION ALL
  SELECT '3a_Bayes Global p*', 'Bayes SQL', (p_bayes >= {GLOBAL_BAYES_PSTAR:.8f}), is_fraud, Amount FROM base
  UNION ALL
  SELECT '3a_Bayes Global p*', 'Platt (Cal)', (p_platt >= {GLOBAL_BAYES_PSTAR:.8f}), is_fraud, Amount FROM base
  UNION ALL
  -- (c2) Per-transaction Bayes expected-loss rule p_i > C_FP / (C_FP + Amount_i)
  SELECT '3b_Bayes Per-Tx p_i*', 'Raw XGB', (p_raw >= row_pstar), is_fraud, Amount FROM base
  UNION ALL
  SELECT '3b_Bayes Per-Tx p_i*', 'Bayes SQL', (p_bayes >= row_pstar), is_fraud, Amount FROM base
  UNION ALL
  SELECT '3b_Bayes Per-Tx p_i*', 'Platt (Cal)', (p_platt >= row_pstar), is_fraud, Amount FROM base
  UNION ALL
  -- (d) Fixed Top 0.2% capacity queue (114 alerts)
  SELECT '4_Top 0.2% Queue ({TOP_K_ALERTS})', 'Raw XGB', (rank_raw <= {TOP_K_ALERTS}), is_fraud, Amount FROM base
  UNION ALL
  SELECT '4_Top 0.2% Queue ({TOP_K_ALERTS})', 'Bayes SQL', (rank_bayes <= {TOP_K_ALERTS}), is_fraud, Amount FROM base
  UNION ALL
  SELECT '4_Top 0.2% Queue ({TOP_K_ALERTS})', 'Platt (Cal)', (rank_platt <= {TOP_K_ALERTS}), is_fraud, Amount FROM base
)
SELECT
  policy,
  score_type,
  COUNTIF(flag) AS alerts,
  COUNTIF(flag AND is_fraud) AS tp,
  COUNTIF(flag AND NOT is_fraud) AS fp,
  COUNTIF(NOT flag AND is_fraud) AS fn,
  ROUND(SAFE_DIVIDE(COUNTIF(flag AND is_fraud), COUNTIF(flag)), 4) AS precision,
  ROUND(SAFE_DIVIDE(COUNTIF(flag AND is_fraud), COUNTIF(is_fraud)), 4) AS recall,
  ROUND(COUNTIF(flag AND NOT is_fraud) * {REVIEW_COST_USD}, 2) AS fp_cost_usd,
  ROUND(SUM(IF(NOT flag AND is_fraud, Amount, 0.0)), 2) AS fn_fraud_loss_usd,
  ROUND(
    COUNTIF(flag AND NOT is_fraud) * {REVIEW_COST_USD}
    + SUM(IF(NOT flag AND is_fraud, Amount, 0.0)),
    2
  ) AS total_loss_usd
FROM policies
GROUP BY policy, score_type
ORDER BY policy, score_type
''', job_config=NO_CACHE).to_dataframe()

print(f'=== Decision Policy Dollar-Loss Comparison on Test (No-Review Baseline Loss = ${TEST_FRAUD_USD:,.2f}) ===')
display(policy_df)

# 3. Continuous threshold sweep for Chart 2 (expected total dollar loss vs. threshold)
sweep_thresholds = np.concatenate([
    np.geomspace(0.001, 0.05, 18),
    np.linspace(0.06, 0.98, 47),
])
test_full_df = client.query(f'''
SELECT is_fraud, Amount, p_raw, p_bayes, p_platt
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cal_test_all`
''', job_config=NO_CACHE).to_dataframe()

y_t = test_full_df['is_fraud'].to_numpy(dtype=bool)
amt_t = test_full_df['Amount'].to_numpy(dtype=np.float64)

sweep_rows = []
for col, label in [('p_raw', 'Raw XGB (auto_class_weights)'), ('p_bayes', 'Bayes Prior-Odds (SQL)'), ('p_platt', 'Platt Scaling (Cal)')]:
    p_t = test_full_df[col].to_numpy(dtype=np.float64)
    for thr in sweep_thresholds:
        flagged = p_t >= thr
        fp_cost = float((flagged & ~y_t).sum()) * REVIEW_COST_USD
        fn_loss = float(amt_t[(~flagged) & y_t].sum())
        sweep_rows.append({'method': label, 'threshold': float(thr), 'total_loss_usd': fp_cost + fn_loss})
sweep_df = pd.DataFrame(sweep_rows)

# Chart 2: Expected Dollar Loss vs. Threshold (Left) & Policy Cost Comparison (Right)
fig, axes = plt.subplots(1, 2, figsize=(12.6, 4.6), dpi=120)

# Left panel: Total Dollar Loss vs. Threshold
ax = axes[0]
curve_styles = {
    'Raw XGB (auto_class_weights)': ('#ea4335', '--'),
    'Bayes Prior-Odds (SQL)': ('#f9ab00', '-.'),
    'Platt Scaling (Cal)': ('#188038', '-'),
}
for label, (color, ls) in curve_styles.items():
    sub = sweep_df[sweep_df['method'] == label]
    ax.plot(sub['threshold'], sub['total_loss_usd'], color=color, linestyle=ls, linewidth=2.2, label=label)

ax.axhline(TEST_FRAUD_USD, color='#5f6368', linestyle=':', linewidth=1.4, label=f'No-review baseline (${TEST_FRAUD_USD:,.0f})')
ax.axvline(GLOBAL_BAYES_PSTAR, color='#1a73e8', linestyle='--', linewidth=1.5, label=f'Bayes p* = {GLOBAL_BAYES_PSTAR:.3f}')
ax.axvline(0.50, color='#9aa0a6', linestyle=':', linewidth=1.3, label='Default threshold = 0.50')
ax.set_xlim(0.0, 1.0)
ax.set_ylim(0, min(TEST_FRAUD_USD * 2.2, float(sweep_df[sweep_df['threshold'] >= 0.05]['total_loss_usd'].max()) * 1.05))
ax.set_xlabel('Decision Threshold (t)')
ax.set_ylabel('Total Test Dollar Loss in USD (FP review + missed fraud)')
ax.set_title('Expected Dollar Loss Across Thresholds (Test OOT)')
ax.legend(frameon=False, fontsize=8.2, loc='upper right')

# Right panel: Policy comparison grouped bars
ax = axes[1]
plot_policies = ['1_Default 0.50', '2_F1-Optimal (Cal)', '3a_Bayes Global p*', '3b_Bayes Per-Tx p_i*', f'4_Top 0.2% Queue ({TOP_K_ALERTS})']
short_policy_names = ['Default\n0.50', 'F1-Optimal\n(Cal)', 'Bayes\nGlobal p*', 'Bayes\nPer-Tx p_i*', 'Top 0.2%\nQueue']
x = np.arange(len(plot_policies))
w = 0.25

all_bar_vals = []
for offset, (stype, color) in zip([-w, 0.0, w], [('Raw XGB', '#ea4335'), ('Bayes SQL', '#f9ab00'), ('Platt (Cal)', '#188038')]):
    vals = [
        float(policy_df[(policy_df['policy'] == pol) & (policy_df['score_type'] == stype)]['total_loss_usd'].iloc[0])
        for pol in plot_policies
    ]
    all_bar_vals.extend(vals)
    bars = ax.bar(x + offset, vals, width=w, color=color, label=stype)
    for b, val in zip(bars, vals):
        lbl = f'${val/1000:.1f}k' if val >= 10000 else f'${val:,.0f}'
        ax.text(b.get_x() + b.get_width() / 2, val + 260, lbl, ha='center', va='bottom', fontsize=7.6, rotation=90)

ax.axhline(TEST_FRAUD_USD, color='#5f6368', linestyle=':', linewidth=1.4, label=f'No-review (${TEST_FRAUD_USD:,.0f})')
ax.set_xticks(x)
ax.set_xticklabels(short_policy_names, fontsize=8.5)
ax.set_ylim(0, max(max(all_bar_vals), TEST_FRAUD_USD) * 1.28)
ax.set_ylabel('Total Dollar Loss on Test (USD)')
ax.set_title('Dollar Loss by Operating Policy (Lower Is Better)')
ax.legend(frameon=False, fontsize=8.2, loc='upper left', ncol=1)

plt.tight_layout()
plt.show()
```

### Decision table across calibration methods

All metrics below come directly from this notebook's live BigQuery execution on the untouched **`56,962`-row chronological `Test` split** (`75` frauds, `$7,729.26` fraud exposure, `$15` false-positive review cost, invariant `ROC-AUC = 0.9669` / `PR-AUC = 0.7456`).

Look closely at the **Step 5 expected-dollar-loss proof**: plugging uncalibrated `p_raw` scores into the Bayes decision boundary $p^* = C_{\text{FP}} / (C_{\text{FP}} + C_{\text{FN}})$ produces **worse total loss than doing zero fraud review at all** (`$13,153.32` on global $p^* = 0.0653$ with `679` false positives; `$7,924.03` on per-transaction $p_i^*$ with `394` false positives, both above the `$7,729.26` no-review baseline). Applying the exact same rules to honest Platt-calibrated probabilities delivers the **lowest dollar loss across every policy tested** — **`$4,012.45`** on global $p^*$ (`-48.1%` vs. no-review, `$9,140.87` saved over Raw XGB) and **`$4,159.98`** on per-transaction $p_i^*$ (`-46.2%` vs. no-review, `$3,764.05` saved over Raw XGB). Meanwhile, fixed Top-`0.2%` capacity (`114` alerts) confirms exact rank invariance across all three (`56` TP, `58` FP, `$4,750.18` identical).

| Dimension | Raw `BOOSTED_TREE_CLASSIFIER` (`auto_class_weights = TRUE`) | Closed-Form Bayes Prior-Odds (Inline SQL) | Native BigQuery ML Platt Scaling (`LOGISTIC_REG` on `Cal`) |
|---|---|---|---|
| **Extra training required** | None (`292.17s` base XGBoost only) | None (`-6.160527` inline log-odds shift from `pi_train`) | 1-feature `LOGISTIC_REG` on held-out `Cal` (`155.29s`; slope `1.014335`, intercept `-3.363311`) |
| **Expected frauds `SUM(p)` vs. `75` actual** | `436.79` (`5.8x` inflation) | `29.23` (undershoots truth) | **`66.81`** (closest to `75`; leaky `Train` Platt gives `60.51`) |
| **`Brier` / `log_loss` on `Test`** | `0.000877` / `0.008797` | `0.000640` / `0.004532` | **`0.000469`** / **`0.003186`** (`-46.5%` Brier, `-63.8%` log loss vs. Raw) |
| **SQL `ECE` (full table / Top-500 tail)** | `0.006361` / `0.1580` | `0.000804` / `0.0611` | **`0.000247`** / **`0.0090`** (`25.8x` lower full-table ECE vs. Raw) |
| **Default `0.50` `ML.METRICS` (`BOOL`) P / R / F1** | `0.7432` / `0.7333` / `0.7383` (`74` alerts) | `1.0000` / `0.4533` / `0.6239` (`34` alerts) | **`0.8947` / `0.6800` / `0.7727`** (`57` alerts) |
| **Bayes Global $p^* = 0.0653$ total loss** | `$13,153.32` (`739` alerts — fails, worse than `$7,729.26` no-review) | `$4,238.35` (`54` alerts) | **`$4,012.45`** (`61` alerts — lowest total loss overall, `-48.1%` vs. no-review, `$9,140.87` saved vs. Raw) |
| **Bayes Per-Tx $p_i^* = \$15 / (\$15 + \text{Amount}_i)$ loss** | `$7,924.03` (`445` alerts — fails, worse than no-review) | `$4,306.69` (`19` alerts) | **`$4,159.98`** (`56` alerts — `-46.2%` vs. no-review, `$3,764.05` saved vs. Raw) |
| **Fixed `Top 0.2%` Queue (`114` alerts)** | `$4,750.18` (`56` TP, `58` FP) | `$4,750.18` (`56` TP, `58` FP) | `$4,750.18` (`56` TP, `58` FP) — exact rank invariance |
| **Best for** | Pure Top-K queue ranking where raw scores never enter probability formulas | Zero-fit, zero-artifact recalibration when no held-out `Cal` split exists or prior odds shift dynamically | Production expected-dollar-loss rules, risk pricing, expected-volume forecasting, and multi-model ensembles with a dedicated held-out calibration split |

---
## Related content

- `workflows/anomaly_fraud_detection` (`workflows/anomaly_fraud_detection/`) — unsupervised `PCA`/`AUTOENCODER` vs. supervised `BOOSTED_TREE_CLASSIFIER` and Step 4 `auto_class_weights = TRUE` Bayes recalibration on this dataset.
- `workflows/two_stage_fraud_cascade` (`workflows/two_stage_fraud_cascade/`) — fronts `TabFM 1.1` (`AI.PREDICT`) with a calibrated Stage-1 `BOOSTED_TREE_CLASSIFIER` filter on the exact same `56,962`-row chronological OOT holdout.
- `bigquery-ai/workflows/rare_fraud_detection` (`Rare-Event Fraud Detection (BigQuery AI)`) — zero-training `TabFM 1.1` fraud scoring with stratified context sampling and inline SQL Bayes recalibration.
- `models/boosted_tree_classifier` (`models/boosted_tree_classifier/`) and `models/logistic_regression` (`models/logistic_regression/`) — full model training, `ML.TRAINING_INFO`, `ML.WEIGHTS`, and `ML.ROC_CURVE` references.
- `functions/evaluation` (`functions/evaluation/`) — model-free `ML.METRICS` mechanics and `BOOL` vs. `STRING` positive-class conventions.
