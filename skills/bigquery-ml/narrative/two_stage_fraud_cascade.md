> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb)

# Two-Stage Rare-Event Fraud Cascade — BigQuery ML + BigQuery AI

Scoring every transaction with a tabular foundation model works well for rapid baselines and moderate tables, but on tens of millions of daily transactions paying per-token inference on the `95%`–`98%` of obviously legitimate traffic wastes both budget and latency. Conversely, a fast trained gradient-boosted tree in BigQuery ML scores millions of rows at pure BigQuery slot cost, leaving a compact grey zone of ambiguous transactions where a second-stage foundation model can add complementary signal.

This workflow builds and benchmarks a live **two-stage rare-event cascade** entirely inside BigQuery SQL on real credit-card fraud data (`284,807` transactions, `492` frauds, `0.173%` base rate) using a strict time-ordered `80/20` out-of-time (OOT) split:

1. **Step 1 — Time-ordered OOT split and base-rate baseline:** Materialize deterministic `workflow_cascade_train` (`80%`) and `workflow_cascade_oot` (`20%`, `56,962` rows) tables with a synthetic `row_id` (preventing join fan-out on duplicate transactions) and exclude `Time` from model features to prevent temporal leakage.
2. **Step 2 — Stage 1 fast filter (`BOOSTED_TREE_CLASSIFIER` + inline SQL Bayes recalibration):** Train an `auto_class_weights = TRUE` boosted tree (`xgboost_version = '2.1'`) on `workflow_cascade_train`, score all OOT rows via `ML.PREDICT`, recalibrate probabilities back to the training base rate, and measure gate recall at `Top 1%`, `Top 2%`, and `Top 5%` to clear `98%` of clear negatives at zero AI token cost.
3. **Step 3 — Stage 2 grey-zone re-ranker (`AI.PREDICT` `TabFM 1.1` + Bayes recalibration):** Construct a stratified all-frauds context (`workflow_cascade_tabfm_ctx`), score **only** the Stage-1 `Top 2%` grey zone with `AI.PREDICT(..., model => 'TabFM 1.1', n_ensembles => 4)`, apply inline SQL Bayes prior-odds recalibration, and evaluate both Stage-2 re-ranking and a calibrated Stage-1 + Stage-2 log-odds blend.
4. **Step 4 — Controlled full-table `TabFM 1.1` benchmark and live `gen_ai_stats` economics:** Score the full `56,962`-row OOT table once with identical `TabFM 1.1` settings, compare all architectures on identical rows with `ML.METRICS`, ranking metrics, and Brier calibration, and audit actual billed tokens in `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (measured and projected to `10M` rows).

**Models used:** `models/boosted_tree_classifier` (`BOOSTED_TREE_CLASSIFIER`)
**Functions used:** `ML.PREDICT` | `functions/evaluation` (`ML.METRICS`) | `bigquery-ai/functions/ai_predict` (`AI.PREDICT`)

**Related fraud workflows:** `workflows/anomaly_fraud_detection` (`Anomaly / Fraud Detection`) (unsupervised `PCA`/`AUTOENCODER` vs. supervised `BOOSTED_TREE_CLASSIFIER` + `auto_class_weights = TRUE` calibration audit) | `workflows/probability_calibration` (`Probability Calibration`) (held-out BigQuery ML Platt scaling, SQL reliability/ECE, and expected-dollar-loss thresholds on this dataset) | `bigquery-ai/workflows/rare_fraud_detection` (`Rare-Event Fraud Detection`) (zero-training `TabFM 1.1` deep dive, context-ratio sweep, and explainability)

**Data:** [`bigquery-public-data.ml_datasets.ulb_fraud_detection`](https://console.cloud.google.com/marketplace/product/bigquery-public-datasets) — `284,807` real European cardholder transactions, `492` frauds (`0.173%`), features `V1`–`V28` and `Amount` (`Time` used strictly for chronological splitting and excluded from modeling).

**Launch stage:** `BOOSTED_TREE_CLASSIFIER` and `ML.PREDICT` are GA; `ML.METRICS` and `AI.PREDICT` (`TabFM 1.1`) are in Preview.

**References:** `RESOURCES.md` (Full reference) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ml` dataset exists. No Cloud resource connection is required — `CREATE MODEL`, `ML.PREDICT`, `ML.METRICS`, and `AI.PREDICT` (`TabFM 1.1`) all run directly inside BigQuery on end-user credentials.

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
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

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

# 29 model features (Time is excluded to prevent chronological leakage)
FEATURE_COLS = [f'V{i}' for i in range(1, 29)] + ['Amount']
FEATURE_SQL = ', '.join(FEATURE_COLS)

# Active TabFM token pricing ($0.05 / 1M input, $0.20 / 1M output)
INPUT_USD_PER_1M = 0.05
OUTPUT_USD_PER_1M = 0.20
TABFM_ENSEMBLES = 4
GREY_ZONE_FRAC = 0.02  # Route Top 2% of Stage-1 risk scores to Stage 2


def scalar_logit(p: float) -> float:
    p_c = min(max(float(p), 1e-12), 1.0 - 1e-12)
    return math.log(p_c / (1.0 - p_c))


def sql_bayes_adjust_expr(prob_expr: str, ctx_prior: float, pop_prior: float) -> str:
    """Inline GoogleSQL expression for exact Bayes prior-odds recalibration."""
    shift = scalar_logit(pop_prior) - scalar_logit(ctx_prior)
    clamped = f'LEAST(GREATEST({prob_expr}, 1e-12), 1.0 - 1e-12)'
    return f'(1.0 / (1.0 + EXP(-(LN(({clamped}) / (1.0 - ({clamped}))) + ({shift:.12f})))))'


def compute_oot_metrics(y_true, probs, label: str) -> dict:
    """Compute rare-event ranking and calibration metrics on OOT predictions."""
    y = np.asarray(y_true, dtype=np.int64)
    p = np.clip(np.asarray(probs, dtype=np.float64), 0.0, 1.0)
    n = len(y)
    n_pos = int(y.sum())
    order = np.argsort(-p, kind='mergesort')
    y_sorted = y[order]

    def recall_at_top_pct(pct: float) -> float:
        k = max(1, int(round(n * pct)))
        return float(y_sorted[:k].sum() / n_pos) if n_pos > 0 else 0.0

    return {
        'architecture': label,
        'roc_auc': round(float(roc_auc_score(y, p)), 4),
        'pr_auc': round(float(average_precision_score(y, p)), 4),
        'recall_top_0_1pct': round(recall_at_top_pct(0.001), 4),
        'recall_top_0_5pct': round(recall_at_top_pct(0.005), 4),
        'recall_top_1_0pct': round(recall_at_top_pct(0.010), 4),
        'recall_top_2_0pct': round(recall_at_top_pct(0.020), 4),
        'brier': round(float(brier_score_loss(y, p)), 6),
        'expected_frauds': round(float(p.sum()), 2),
        'alerts_ge_0_50': int((p >= 0.50).sum()),
    }


job_ledger = {}
```

---
## Step 1 — Time-ordered OOT split and base-rate baseline

Production fraud models are trained on historical transactions and scored on future traffic. Splitting chronologically by `Time` (first `80%` train, final `20%` OOT holdout) enforces an honest out-of-time evaluation and naturally reflects real-world base-rate drift.

Two table-design details prevent silent evaluation bugs downstream:
1. **Synthetic `row_id`:** `ulb_fraud_detection` contains `1,081` exact duplicate rows (`283,726` distinct out of `284,807`). Assigning a unique `row_id` via `ROW_NUMBER()` guarantees `1:1` joins between Stage-1 and Stage-2 prediction tables with zero row fan-out.
2. **`BOOL` label (`is_fraud`):** Casting `Class = 1` to `BOOL` ensures `AI.PREDICT` (`TabFM 1.1`) runs classification rather than silently defaulting an `INT64` label to regression, and ensures `ML.METRICS` reports binary positive-class precision, recall, and F1 rather than macro-averaged multiclass metrics. `Time` is retained as `tx_time` for audit verification and excluded from every model's feature query.

```python
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_train` AS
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
WHERE row_id <= CAST(FLOOR(total_n * 0.8) AS INT64)
''').result()

client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_oot` AS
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
WHERE row_id > CAST(FLOOR(total_n * 0.8) AS INT64)
''').result()

split_df = client.query(f'''
SELECT
  'train (first 80%)' AS split,
  COUNT(*) AS n_rows,
  COUNTIF(is_fraud) AS frauds,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4) AS fraud_pct,
  MIN(tx_time) AS min_time,
  MAX(tx_time) AS max_time
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_train`
UNION ALL
SELECT
  'oot (final 20%)' AS split,
  COUNT(*) AS n_rows,
  COUNTIF(is_fraud) AS frauds,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)) * 100, 4) AS fraud_pct,
  MIN(tx_time) AS min_time,
  MAX(tx_time) AS max_time
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_oot`
''').to_dataframe()

TRAIN_PRIOR = float(split_df.loc[split_df['split'].str.startswith('train'), 'frauds'].iloc[0]) / float(
    split_df.loc[split_df['split'].str.startswith('train'), 'n_rows'].iloc[0]
)
OOT_ROWS = int(split_df.loc[split_df['split'].str.startswith('oot'), 'n_rows'].iloc[0])
OOT_FRAUDS = int(split_df.loc[split_df['split'].str.startswith('oot'), 'frauds'].iloc[0])
GREY_ZONE_ROWS = int(round(OOT_ROWS * GREY_ZONE_FRAC))

print(f'Training base rate pi_train = {TRAIN_PRIOR:.6f} ({TRAIN_PRIOR * 100:.4f}%)')
print(f'OOT holdout: {OOT_ROWS:,} rows, {OOT_FRAUDS} frauds; Top {GREY_ZONE_FRAC*100:.0f}% grey zone = {GREY_ZONE_ROWS:,} rows')
display(split_df)
```

The chronological boundary lands cleanly between `tx_time = 145,247` (train) and `tx_time = 145,248` (OOT) with zero overlap. Notice the genuine base-rate shift across time: `0.1830%` (`417` frauds in `227,845` rows) in training vs. `0.1317%` (`75` frauds in `56,962` rows) in OOT. Every recalibration step below uses only `pi_train` (`0.001830`) — never the unseen OOT label rate.

---
## Step 2 — Stage 1 fast filter (`BOOSTED_TREE_CLASSIFIER` + Bayes recalibration)

Stage 1 trains a supervised `BOOSTED_TREE_CLASSIFIER` (`auto_class_weights = TRUE`, `xgboost_version = '2.1'`, `data_split_method = 'NO_SPLIT'`) on all `227,845` historical rows using the `29` features (`V1`–`V28`, `Amount`).

As demonstrated in `workflows/anomaly_fraud_detection` (`anomaly_fraud_detection`) Step 4, `auto_class_weights = TRUE` balances the effective training prior to `50/50` ($\operatorname{logit}(0.50) = 0$) and preserves those prior odds at `ML.PREDICT` time. We score all `56,962` OOT rows in one `ML.PREDICT` pass, immediately apply the inline SQL Bayes shift back to `pi_train`, and rank every transaction (`s1_rank`) so we can inspect candidate grey-zone cutoffs.

```python
t0 = time.time()
s1_train_job = client.query(f'''
CREATE OR REPLACE MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_xgb`
OPTIONS(
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['is_fraud'],
  auto_class_weights = TRUE,
  xgboost_version = '2.1',
  data_split_method = 'NO_SPLIT'
) AS
SELECT {FEATURE_SQL}, is_fraud
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_train`
''')
s1_train_job.result()
s1_train_lat = round(time.time() - t0, 2)
job_ledger['stage1_train'] = s1_train_job.job_id
print(f'Trained workflow_cascade_stage1_xgb on 227,845 rows in {s1_train_lat}s')
```

```python
bayes_s1_expr = sql_bayes_adjust_expr('p_s1_raw', 0.50, TRAIN_PRIOR)

t0 = time.time()
s1_pred_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_oot_preds` AS
WITH raw_scores AS (
  SELECT
    row_id,
    is_fraud,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS p_s1_raw
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_xgb`,
    (SELECT row_id, {FEATURE_SQL}, is_fraud FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_oot`)
  )
)
SELECT
  row_id,
  is_fraud,
  p_s1_raw,
  {bayes_s1_expr} AS p_s1_adj,
  ROW_NUMBER() OVER (ORDER BY p_s1_raw DESC, row_id) AS s1_rank
FROM raw_scores
''', job_config=NO_CACHE)
s1_pred_job.result()
s1_pred_lat = round(time.time() - t0, 2)
job_ledger['stage1_predict'] = s1_pred_job.job_id
s1_bytes_billed = s1_pred_job.total_bytes_billed or 0

s1_cal_check = client.query(f'''
SELECT
  'Stage 1 Raw (auto_class_weights = TRUE)' AS score_type,
  ROUND(AVG(p_s1_raw), 6) AS mean_p,
  ROUND(SUM(p_s1_raw), 2) AS expected_frauds,
  ROUND(AVG(POW(IF(is_fraud, 1.0, 0.0) - p_s1_raw, 2)), 6) AS brier,
  COUNTIF(p_s1_raw >= 0.50) AS alerts_ge_0_50,
  COUNTIF(p_s1_raw >= 0.50 AND is_fraud) AS tp_ge_0_50
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_oot_preds`
UNION ALL
SELECT
  'Stage 1 Bayes-recalibrated (pi_train)' AS score_type,
  ROUND(AVG(p_s1_adj), 6) AS mean_p,
  ROUND(SUM(p_s1_adj), 2) AS expected_frauds,
  ROUND(AVG(POW(IF(is_fraud, 1.0, 0.0) - p_s1_adj, 2)), 6) AS brier,
  COUNTIF(p_s1_adj >= 0.50) AS alerts_ge_0_50,
  COUNTIF(p_s1_adj >= 0.50 AND is_fraud) AS tp_ge_0_50
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_oot_preds`
''', job_config=NO_CACHE).to_dataframe()

print(f'Scored {OOT_ROWS:,} OOT rows via ML.PREDICT in {s1_pred_lat}s ({s1_bytes_billed / 1e6:.1f} MB billed, $0.00 AI tokens)')
display(s1_cal_check)
```

```python
gate_df = client.query(f'''
WITH gates AS (
  SELECT 'Top 1%' AS gate, 0.01 AS frac UNION ALL
  SELECT 'Top 2%' AS gate, 0.02 AS frac UNION ALL
  SELECT 'Top 5%' AS gate, 0.05 AS frac
)
SELECT
  g.gate,
  ROUND((1.0 - g.frac) * 100, 1) AS cleared_pct,
  CAST(ROUND({OOT_ROWS} * g.frac) AS INT64) AS grey_zone_rows,
  COUNTIF(p.s1_rank <= ROUND({OOT_ROWS} * g.frac) AND p.is_fraud) AS frauds_passed_to_stage2,
  COUNTIF(p.s1_rank > ROUND({OOT_ROWS} * g.frac) AND p.is_fraud) AS frauds_missed_at_gate,
  ROUND(
    SAFE_DIVIDE(
      COUNTIF(p.s1_rank <= ROUND({OOT_ROWS} * g.frac) AND p.is_fraud),
      COUNTIF(p.is_fraud)
    ),
    4
  ) AS gate_recall,
  ROUND(MIN(IF(p.s1_rank <= ROUND({OOT_ROWS} * g.frac), p.p_s1_adj, NULL)), 6) AS min_adj_prob_in_gate
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_oot_preds` AS p
CROSS JOIN gates AS g
GROUP BY g.gate, g.frac
ORDER BY g.frac
''', job_config=NO_CACHE).to_dataframe()

print('=== Stage-1 Gate Recall vs. Cleared Traffic Volume ===')
display(gate_df)
```

**Stage-1 gate takeaway (verified live on `56,962` OOT rows, `75` frauds):**

- **Fast, zero-token screening:** `workflow_cascade_stage1_xgb` trained on `227,845` rows in `307.07s` and scored all `56,962` OOT rows in `2.05s` (`21.0 MB` billed, `$0.00` AI tokens).
- **Inline SQL Bayes recalibration fixes `auto_class_weights = TRUE` inflation:** Raw Stage-1 scores over-predicted expected frauds by `5.8x` (`431.79` vs. `75` actual, `mean_p = 0.007580`, `brier = 0.001035`, `97` alerts at `0.50` with `57` TP). Applying the closed-form shift back to `pi_train` (`0.001830`) cut `brier` by `39.6%` (`0.001035` → `0.000625`) and pushed `0.50`-threshold precision to `1.0000` (`40` TP out of `40` alerts).
- **Choosing the grey-zone gate:** Routing **`Top 2%`** (`1,139` rows) clears **`98.0%`** of transactions (`55,823` clear negatives) while forwarding **`85.33%`** of OOT frauds (`64` of `75`) to Stage 2 (`Top 1%` passes `61/75 = 81.33%`; `Top 5%` passes `68/75 = 90.67%` at `2.5x` the Stage-2 row volume).

---
## Step 3 — Stage 2 grey-zone re-ranker (`AI.PREDICT` `TabFM 1.1` + Bayes recalibration)

Instead of scoring all `56,962` OOT transactions with `TabFM 1.1`, Stage 2 scores **only the `Top 2%` Stage-1 grey zone** (`1,139` rows) while clearing the bottom `98%` directly from Stage 1.

For the in-context examples (`workflow_cascade_tabfm_ctx`), we follow the stratified all-frauds pattern established in `bigquery-ai/workflows/rare_fraud_detection` (`rare_fraud_detection`): keep **all `417` historical frauds** from `workflow_cascade_train` and pair them with **`834` deterministic legitimate training rows** (`1,251` total rows, `1:2` fraud-to-legit ratio, $\pi_{\text{ctx}} = 0.3333$). That stays compact so fixed context tokens stay small relative to scored volume while giving `TabFM 1.1` every historical fraud example and broad legitimate coverage.

Because both Stage 1 (`p_s1_adj`) and Stage 2 (`p_s2_adj`) are recalibrated to the identical population base rate `pi_train` via inline SQL Bayes prior-odds adjustment, we can evaluate two Stage-2 policies on the grey zone:
1. **Cascade (`TabFM 1.1` Re-Rank):** Replace Stage-1 scores inside the `Top 2%` grey zone with recalibrated `p_s2_adj`.
2. **Cascade (`XGB + TabFM` Logit Blend):** Average the calibrated log-odds of the tree model and tabular foundation model (`0.5 * logit(p_s1_adj) + 0.5 * logit(p_s2_adj)`) inside the grey zone, combining axis-aligned splits with in-context transformer attention.

```python
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_tabfm_ctx` AS
WITH ranked AS (
  SELECT
    row_id,
    {FEATURE_SQL},
    is_fraud,
    ROW_NUMBER() OVER (
      PARTITION BY is_fraud
      ORDER BY FARM_FINGERPRINT(CAST(row_id AS STRING))
    ) AS class_rn
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_train`
)
SELECT {FEATURE_SQL}, is_fraud
FROM ranked
WHERE is_fraud OR class_rn <= 834
''').result()

ctx_df = client.query(f'''
SELECT
  COUNT(*) AS ctx_rows,
  COUNTIF(is_fraud) AS ctx_frauds,
  COUNTIF(NOT is_fraud) AS ctx_legit,
  ROUND(AVG(IF(is_fraud, 1.0, 0.0)), 6) AS ctx_prior
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_tabfm_ctx`
''').to_dataframe()
CTX_PRIOR = float(ctx_df['ctx_prior'].iloc[0])
print(f'Context table workflow_cascade_tabfm_ctx ready (pi_ctx = {CTX_PRIOR:.6f})')
display(ctx_df)
```

```python
bayes_s2_expr = sql_bayes_adjust_expr('p_s2_raw', CTX_PRIOR, TRAIN_PRIOR)

t0 = time.time()
s2_grey_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage2_grey_preds` AS
WITH grey_inputs AS (
  SELECT
    o.row_id,
    o.is_fraud AS actual_fraud,
    {', '.join(f'o.{c}' for c in FEATURE_COLS)}
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_oot` AS o
  INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_oot_preds` AS s1
    ON o.row_id = s1.row_id
  WHERE s1.s1_rank <= {GREY_ZONE_ROWS}
),
scored AS (
  SELECT
    row_id,
    actual_fraud,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS p_s2_raw
  FROM AI.PREDICT(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_tabfm_ctx`,
    (SELECT * FROM grey_inputs),
    label_col => 'is_fraud',
    model => 'TabFM 1.1',
    n_ensembles => {TABFM_ENSEMBLES}
  )
)
SELECT
  row_id,
  actual_fraud,
  p_s2_raw,
  {bayes_s2_expr} AS p_s2_adj
FROM scored
''', job_config=NO_CACHE)
s2_grey_job.result()
s2_grey_lat = round(time.time() - t0, 2)
job_ledger['cascade_stage2_tabfm'] = s2_grey_job.job_id

grey_summary = client.query(f'''
SELECT
  COUNT(*) AS grey_rows_scored,
  COUNTIF(actual_fraud) AS frauds_in_grey_zone,
  ROUND(AVG(p_s2_raw), 6) AS raw_mean_p,
  ROUND(AVG(p_s2_adj), 6) AS adj_mean_p,
  ROUND(SUM(p_s2_raw), 2) AS raw_expected_frauds,
  ROUND(SUM(p_s2_adj), 2) AS adj_expected_frauds
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage2_grey_preds`
''', job_config=NO_CACHE).to_dataframe()

print(f'Scored {GREY_ZONE_ROWS:,} Stage-1 grey-zone rows with TabFM 1.1 (e={TABFM_ENSEMBLES}) in {s2_grey_lat}s')
display(grey_summary)
```

```python
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_combined_oot` AS
WITH joined AS (
  SELECT
    s1.row_id,
    s1.is_fraud,
    s1.s1_rank,
    (s2.row_id IS NOT NULL) AS in_grey_zone,
    LEAST(GREATEST(s1.p_s1_adj, 1e-12), 1.0 - 1e-12) AS p_s1_adj,
    LEAST(GREATEST(COALESCE(s2.p_s2_adj, s1.p_s1_adj), 1e-12), 1.0 - 1e-12) AS p_cascade_tabfm
  FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage1_oot_preds` AS s1
  LEFT JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_stage2_grey_preds` AS s2
    ON s1.row_id = s2.row_id
)
SELECT
  row_id,
  is_fraud,
  s1_rank,
  in_grey_zone,
  p_s1_adj,
  p_cascade_tabfm,
  IF(
    in_grey_zone,
    1.0 / (
      1.0 + EXP(-(
        0.5 * LN(p_s1_adj / (1.0 - p_s1_adj))
        + 0.5 * LN(p_cascade_tabfm / (1.0 - p_cascade_tabfm))
      ))
    ),
    p_s1_adj
  ) AS p_cascade_blend
FROM joined
''', job_config=NO_CACHE).result()

# Sanity-check 1:1 row preservation and inspect largest Stage-1 vs Stage-2 shifts in the grey zone
disagree_df = client.query(f'''
SELECT
  row_id,
  is_fraud,
  s1_rank,
  ROUND(p_s1_adj, 4) AS p_s1_adj,
  ROUND(p_cascade_tabfm, 4) AS p_s2_tabfm,
  ROUND(p_cascade_blend, 4) AS p_blend,
  ROUND(p_cascade_tabfm - p_s1_adj, 4) AS delta_s2_minus_s1
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_combined_oot`
WHERE in_grey_zone
ORDER BY ABS(p_cascade_tabfm - p_s1_adj) DESC
LIMIT 8
''', job_config=NO_CACHE).to_dataframe()

row_check = client.query(f'SELECT COUNT(*) AS n FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_combined_oot`').to_dataframe()['n'].iloc[0]
print(f'Reassembled {int(row_check):,} OOT rows (exact 1:1 match on row_id). Largest Stage-1 vs. Stage-2 shifts:')
display(disagree_df)
```

**Stage-2 re-ranking takeaway (verified live on the `1,139`-row grey zone):**

- **Fast targeted foundation scoring:** `AI.PREDICT` (`TabFM 1.1`, `n_ensembles => 4`, `1,251`-row all-frauds context) scored all `1,139` grey-zone transactions in `13.62s`.
- **Calibrated expected fraud count matches truth inside the grey zone:** Shifting `TabFM 1.1` scores from `pi_ctx = 0.333333` to `pi_train = 0.001830` reduced expected frauds inside the grey zone from `410.61` (`raw_mean_p = 0.360503`) to **`65.69`** (`adj_mean_p = 0.057678`) against **`64` actual frauds**.
- **Complementary signal across model families:** Joining strictly on `row_id` preserved all `56,962` rows `1:1`. Stage 2 rescued confirmed frauds that Stage 1 scored conservatively (for example, `row_id = 234702` moved from `p_s1_adj = 0.0319` to `p_s2_tabfm = 0.9878` and `p_blend = 0.6201`, and `row_id = 235616` moved from `0.1994` to `0.9800` and `0.7774`), while the calibrated log-odds blend damped Stage-2 false positives where Stage 1 assigned near-zero risk (such as `row_id = 229440`, held at `p_blend = 0.0343` despite `p_s2_tabfm = 0.8540`).

---
## Step 4 — Controlled full-table `TabFM 1.1` benchmark and live `gen_ai_stats` economics

To prove the cascade's exact quality-vs-cost trade-off with zero approximations, we score the **entire `56,962`-row OOT table** once using the identical `workflow_cascade_tabfm_ctx` context table, `model => 'TabFM 1.1'`, and `n_ensembles => 4`, apply the identical Bayes shift, and compare all four architectures side by side on the exact same OOT rows.

```python
t0 = time.time()
full_tabfm_job = client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_full_tabfm_oot` AS
WITH scored AS (
  SELECT
    row_id,
    actual_fraud,
    COALESCE(
      (SELECT p.prob FROM UNNEST(predicted_is_fraud_probs) AS p WHERE LOWER(CAST(p.label AS STRING)) = 'true'),
      0.0
    ) AS p_full_raw
  FROM AI.PREDICT(
    TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_tabfm_ctx`,
    (SELECT row_id, is_fraud AS actual_fraud, {FEATURE_SQL} FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_oot`),
    label_col => 'is_fraud',
    model => 'TabFM 1.1',
    n_ensembles => {TABFM_ENSEMBLES}
  )
)
SELECT
  row_id,
  actual_fraud,
  p_full_raw,
  {sql_bayes_adjust_expr('p_full_raw', CTX_PRIOR, TRAIN_PRIOR)} AS p_full_adj
FROM scored
''', job_config=NO_CACHE)
full_tabfm_job.result()
full_tabfm_lat = round(time.time() - t0, 2)
job_ledger['full_table_tabfm'] = full_tabfm_job.job_id

# Unified 56,962-row evaluation table across all four architectures (1:1 join on row_id)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_eval_table` AS
SELECT
  c.row_id,
  c.is_fraud,
  c.p_s1_adj,
  (c.p_s1_adj >= 0.50) AS pred_s1_0_50,
  f.p_full_adj,
  (f.p_full_adj >= 0.50) AS pred_full_0_50,
  c.p_cascade_tabfm,
  (c.p_cascade_tabfm >= 0.50) AS pred_cascade_tabfm_0_50,
  c.p_cascade_blend,
  (c.p_cascade_blend >= 0.50) AS pred_cascade_blend_0_50
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_combined_oot` AS c
INNER JOIN `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_full_tabfm_oot` AS f
  ON c.row_id = f.row_id
''', job_config=NO_CACHE).result()

print(f'Scored all {OOT_ROWS:,} OOT rows with full-table TabFM 1.1 (e={TABFM_ENSEMBLES}) in {full_tabfm_lat}s')
print('Materialized unified evaluation table workflow_cascade_eval_table')
```

```python
# 1. Model-free ML.METRICS at 0.50 calibrated threshold (BOOL positive-class metrics, zero AI tokens)
ml_metrics_df = client.query(f'''
SELECT 'Stage 1 Only (XGB + Bayes)' AS architecture, *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_eval_table`,
  predicted_col => 'pred_s1_0_50', actual_col => 'is_fraud', task_type => 'classification'
)
UNION ALL
SELECT 'Full-Table TabFM 1.1 (e=4 + Bayes)' AS architecture, *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_eval_table`,
  predicted_col => 'pred_full_0_50', actual_col => 'is_fraud', task_type => 'classification'
)
UNION ALL
SELECT 'Cascade: Top 2% -> TabFM 1.1 Re-Rank' AS architecture, *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_eval_table`,
  predicted_col => 'pred_cascade_tabfm_0_50', actual_col => 'is_fraud', task_type => 'classification'
)
UNION ALL
SELECT 'Cascade: Top 2% -> XGB + TabFM Blend' AS architecture, *
FROM ML.METRICS(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_eval_table`,
  predicted_col => 'pred_cascade_blend_0_50', actual_col => 'is_fraud', task_type => 'classification'
)
''', job_config=NO_CACHE).to_dataframe()

print('=== Model-Free ML.METRICS on Identical 56,962 OOT Rows (Calibrated 0.50 Threshold, BOOL) ===')
display(ml_metrics_df.round(4))

# 2. Full threshold-independent ranking and calibration metrics
eval_df = client.query(f'''
SELECT is_fraud, p_s1_adj, p_full_adj, p_cascade_tabfm, p_cascade_blend
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_cascade_eval_table`
''', job_config=NO_CACHE).to_dataframe()

metrics_df = pd.DataFrame([
    compute_oot_metrics(eval_df['is_fraud'], eval_df['p_s1_adj'], 'Stage 1 Only (XGB + Bayes)'),
    compute_oot_metrics(eval_df['is_fraud'], eval_df['p_full_adj'], 'Full-Table TabFM 1.1 (e=4 + Bayes)'),
    compute_oot_metrics(eval_df['is_fraud'], eval_df['p_cascade_tabfm'], 'Cascade: Top 2% -> TabFM 1.1 Re-Rank'),
    compute_oot_metrics(eval_df['is_fraud'], eval_df['p_cascade_blend'], 'Cascade: Top 2% -> XGB + TabFM Blend'),
])
print('=== Head-to-Head Ranking & Calibration Metrics on Identical 56,962 OOT Rows (75 Frauds) ===')
display(metrics_df)
```

```python
# Chart 1: Quality (PR-AUC / ROC-AUC) and Investigator-Queue Recall across Architectures
fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.4), dpi=120)

short_labels = ['Stage 1\nXGB', 'Full-Table\nTabFM 1.1', 'Cascade\nTabFM', 'Cascade\nBlend']
colors = ['#1a73e8', '#ea4335', '#f9ab00', '#188038']

# Left panel: PR-AUC and ROC-AUC side by side
ax = axes[0]
x = np.arange(len(short_labels))
w = 0.36
bars_pr = ax.bar(x - w / 2, metrics_df['pr_auc'], width=w, color='#1a73e8', label='PR-AUC')
bars_roc = ax.bar(x + w / 2, metrics_df['roc_auc'], width=w, color='#34a853', label='ROC-AUC')
for b in bars_pr:
    h = b.get_height()
    ax.text(b.get_x() + b.get_width() / 2, h + 0.015, f'{h:.3f}', ha='center', va='bottom', fontsize=8.5)
for b in bars_roc:
    h = b.get_height()
    ax.text(b.get_x() + b.get_width() / 2, h + 0.015, f'{h:.3f}', ha='center', va='bottom', fontsize=8.5)
ax.set_xticks(x)
ax.set_xticklabels(short_labels)
ax.set_ylim(0.0, 1.20)
ax.set_ylabel('Score (higher is better)')
ax.set_title('OOT Ranking Quality (56,962 Rows, 75 Frauds)')
ax.legend(frameon=False, loc='upper center', ncol=2)

# Right panel: Recall @ Top-K alert budgets
ax = axes[1]
budgets = ['Top 0.1%\n(57)', 'Top 0.5%\n(285)', 'Top 1.0%\n(570)', 'Top 2.0%\n(1,139)']
cols_k = ['recall_top_0_1pct', 'recall_top_0_5pct', 'recall_top_1_0pct', 'recall_top_2_0pct']
markers = ['o-', 's--', '^-.', 'D-']
for idx, row in metrics_df.iterrows():
    vals = [row[c] * 100.0 for c in cols_k]
    ax.plot(budgets, vals, markers[idx], color=colors[idx], linewidth=2.1, markersize=6.5, label=row['architecture'])
ax.set_ylim(50, 96)
ax.set_ylabel('Fraud Recall (%)')
ax.set_xlabel('Investigator Queue Budget (alerts out of 56,962 OOT rows)')
ax.set_title('Fraud Capture Across Queue Budgets')
ax.legend(frameon=False, fontsize=8.2, loc='lower right')

plt.tight_layout()
plt.show()
```

```python
# Query real billed tokens from INFORMATION_SCHEMA.JOBS.gen_ai_stats
audit_ids = [job_ledger['cascade_stage2_tabfm'], job_ledger['full_table_tabfm']]
id_in = ', '.join(f"'{jid}'" for jid in audit_ids)

stats_sql = f'''
SELECT
  job_id,
  es.endpoint,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({id_in})
  AND statement_type != 'SCRIPT'
  AND es.endpoint LIKE 'TabFM%'
'''

stats_df = pd.DataFrame()
for _ in range(10):
    time.sleep(2)
    stats_df = client.query(stats_sql).to_dataframe()
    if len(stats_df) >= len(audit_ids):
        break

full_st = stats_df[stats_df['job_id'] == job_ledger['full_table_tabfm']].iloc[0]
casc_st = stats_df[stats_df['job_id'] == job_ledger['cascade_stage2_tabfm']].iloc[0]

full_in, full_out = int(full_st['billed_input_tokens']), int(full_st['billed_output_tokens'])
casc_in, casc_out = int(casc_st['billed_input_tokens']), int(casc_st['billed_output_tokens'])

full_usd = (full_in * INPUT_USD_PER_1M + full_out * OUTPUT_USD_PER_1M) / 1_000_000.0
casc_usd = (casc_in * INPUT_USD_PER_1M + casc_out * OUTPUT_USD_PER_1M) / 1_000_000.0

# Derive exact measured per-row and context tokens from the two live jobs
per_row_in_total = (full_in - casc_in) / float(OOT_ROWS - GREY_ZONE_ROWS)
per_row_out_total = (full_out - casc_out) / float(OOT_ROWS - GREY_ZONE_ROWS)
ctx_in_total = casc_in - GREY_ZONE_ROWS * per_row_in_total

# Project to 10M daily transactions (same context, e=4, Top 2% grey zone = 200k rows)
SCALE_ROWS = 10_000_000
SCALE_GREY = int(SCALE_ROWS * GREY_ZONE_FRAC)

full_10m_in = ctx_in_total + SCALE_ROWS * per_row_in_total
full_10m_out = SCALE_ROWS * per_row_out_total
full_10m_usd = (full_10m_in * INPUT_USD_PER_1M + full_10m_out * OUTPUT_USD_PER_1M) / 1_000_000.0

casc_10m_in = ctx_in_total + SCALE_GREY * per_row_in_total
casc_10m_out = SCALE_GREY * per_row_out_total
casc_10m_usd = (casc_10m_in * INPUT_USD_PER_1M + casc_10m_out * OUTPUT_USD_PER_1M) / 1_000_000.0

econ_df = pd.DataFrame([
    {
        'architecture': 'Stage 1 Only (XGBoost ML.PREDICT)',
        'tabfm_rows_scored': 0,
        'latency_s': s1_pred_lat,
        'billed_input_tokens': 0,
        'billed_output_tokens': 0,
        'measured_oot_usd': 0.0,
        'projected_10m_usd': 0.0,
    },
    {
        'architecture': f'2-Stage Cascade (Top {GREY_ZONE_FRAC*100:.0f}% -> TabFM 1.1, e={TABFM_ENSEMBLES})',
        'tabfm_rows_scored': GREY_ZONE_ROWS,
        'latency_s': round(s1_pred_lat + s2_grey_lat, 2),
        'billed_input_tokens': casc_in,
        'billed_output_tokens': casc_out,
        'measured_oot_usd': round(casc_usd, 6),
        'projected_10m_usd': round(casc_10m_usd, 2),
    },
    {
        'architecture': f'Full-Table TabFM 1.1 (100% OOT, e={TABFM_ENSEMBLES})',
        'tabfm_rows_scored': OOT_ROWS,
        'latency_s': full_tabfm_lat,
        'billed_input_tokens': full_in,
        'billed_output_tokens': full_out,
        'measured_oot_usd': round(full_usd, 6),
        'projected_10m_usd': round(full_10m_usd, 2),
    },
])

in_ratio = full_in / casc_in
out_ratio = full_out / casc_out
tot_tok_ratio = (full_in + full_out) / (casc_in + casc_out)
usd_ratio = full_usd / casc_usd
scale_ratio = full_10m_usd / casc_10m_usd

print(f'Endpoint logged in gen_ai_stats: {full_st["endpoint"]}')
print(
    f'Measured live savings on {OOT_ROWS:,} OOT rows: {in_ratio:.1f}x fewer input tokens, '
    f'{out_ratio:.1f}x fewer output tokens, {tot_tok_ratio:.1f}x fewer total tokens, '
    f'{usd_ratio:.1f}x lower token spend (${full_usd:.4f} -> ${casc_usd:.4f})'
)
print(
    f'Projected at 10M transactions: ${full_10m_usd:.2f} (full-table) vs. '
    f'${casc_10m_usd:.2f} (2-stage cascade) -> {scale_ratio:.1f}x lower token spend'
)
display(econ_df)

# Chart 2: Live Billed Tokens (57k OOT) and Projected 10M-Row Token Cost
fig, axes = plt.subplots(1, 2, figsize=(11.5, 4.2), dpi=120)

cost_labels = ['Stage 1 Only\n(XGBoost)', '2-Stage Cascade\n(Top 2% Gate)', 'Full-Table\nTabFM 1.1']
bar_colors = ['#1a73e8', '#188038', '#ea4335']

# Left: Live billed total tokens on 56,962 OOT rows (millions)
ax = axes[0]
tot_tokens_m = [0.0, (casc_in + casc_out) / 1e6, (full_in + full_out) / 1e6]
bars = ax.bar(cost_labels, tot_tokens_m, color=bar_colors, width=0.52)
for b, val in zip(bars, tot_tokens_m):
    lbl = '0 tokens' if val == 0 else f'{val:.2f}M'
    ax.text(b.get_x() + b.get_width() / 2, val + max(tot_tokens_m) * 0.03, lbl, ha='center', va='bottom', fontsize=9.5, fontweight='bold')
ax.set_ylim(0, max(tot_tokens_m) * 1.22)
ax.set_ylabel('Total Billed Tokens (Millions)')
ax.set_title(f'Live gen_ai_stats Tokens on {OOT_ROWS:,} OOT Rows ({tot_tok_ratio:.1f}x Fewer)')

# Right: Projected USD per 10M rows
ax = axes[1]
usd_10m_vals = [0.0, casc_10m_usd, full_10m_usd]
bars = ax.bar(cost_labels, usd_10m_vals, color=bar_colors, width=0.52)
for b, val in zip(bars, usd_10m_vals):
    lbl = '$0.00' if val == 0 else f'${val:.2f}'
    ax.text(b.get_x() + b.get_width() / 2, val + max(usd_10m_vals) * 0.03, lbl, ha='center', va='bottom', fontsize=9.5, fontweight='bold')
ax.set_ylim(0, max(usd_10m_vals) * 1.22)
ax.set_ylabel('Projected TabFM Token Spend (USD)')
ax.set_title(f'Projected Token Cost at 10M Transactions ({scale_ratio:.1f}x Savings)')

plt.tight_layout()
plt.show()
```

### Decision table across measured architectures

Every metric below comes directly from this notebook's live BigQuery runs on the identical **`56,962`-row chronological OOT holdout** (`75` frauds, `0.1317%` base rate) and `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (`endpoint = 'TabFM-1.1'`).

The key empirical result is that the **two-stage cascade matches or beats both standalone architectures on precision-focused rare-event metrics at a fraction of full-table foundation cost**:
- **`Cascade: Top 2% -> XGB + TabFM Blend`** delivers the highest **`PR-AUC` (`0.7899`)**, highest calibrated `0.50` **`F1` (`0.7903`, with `1.0000` precision across `49` alerts)**, lowest **`Brier` score (`0.000431`, `31.0%` below Stage 1 XGB and `15.3%` below Full-Table `TabFM 1.1`)**, and highest **`Recall @ Top 0.1%` (`0.7200`)**.
- **`Cascade: Top 2% -> TabFM 1.1 Re-Rank`** matches Full-Table `TabFM 1.1`'s `0.50` recall (`0.7067`) while raising `0.50` precision from `0.8030` to **`0.8548`** (`F1` `0.7518` → **`0.7737`**) because Stage 1 filters out false positives outside the grey zone.
- **Live `gen_ai_stats` economics:** Routing only the `Top 2%` grey zone (`1,139` rows) cuts measured tokens on `56,962` rows by **`24.1x` input / `50.0x` output / `24.5x` total** (`6,756,272` → `280,804` input tokens; `227,848` → `4,556` output tokens), cutting live spend **`25.6x`** (`$0.3834` → `$0.0150`) and wall-clock scoring latency **`4.5x`** (`69.86s` → `15.67s`). At `10M` transactions, where fixed context tokens amortize cleanly, token spend drops **`49.7x`** (`$66.01` → `$1.33`).

| Dimension | Stage 1 Only (`XGB` + Bayes) | Full-Table `TabFM 1.1` (`e=4` + Bayes) | Cascade: `Top 2%` → `TabFM 1.1` Re-Rank | Cascade: `Top 2%` → `XGB + TabFM` Blend |
|---|---|---|---|---|
| **OOT scoring path & latency** | `56,962` via `ML.PREDICT` (`2.05s`; `307.07s` train) | `56,962` via `AI.PREDICT` (`69.86s`, zero train) | `56,962` Stage 1 + `1,139` Stage 2 (`15.67s`) | `56,962` Stage 1 + `1,139` Stage 2 (`15.67s`) |
| **`ML.METRICS` (`0.50`, `BOOL`) P / R / F1** | `1.0000` / `0.5333` / `0.6957` (`40` alerts) | `0.8030` / `0.7067` / `0.7518` (`66` alerts) | `0.8548` / `0.7067` / `0.7737` (`62` alerts) | **`1.0000` / `0.6533` / `0.7903`** (`49` alerts) |
| **`PR-AUC` / `ROC-AUC`** | `0.7648` / `0.9799` | `0.7849` / **`0.9907`** | `0.7828` / `0.9804` | **`0.7899`** / `0.9803` |
| **`Recall @ Top 0.1% / 0.5% / 1.0%`** | `0.7200` / `0.7867` / `0.8133` | `0.6667` / **`0.8533` / `0.8667`** | `0.6933` / `0.8133` / `0.8400` | **`0.7200`** / `0.8133` / `0.8400` |
| **`Brier` / Expected frauds (vs. `75`)** | `0.000625` / `28.76` | `0.000509` / `84.73` | `0.000464` / `66.12` | **`0.000431`** / `48.23` |
| **Live `gen_ai_stats` tokens (`56,962` OOT)** | `0` (`$0.0000`, `21.0 MB` scan) | `6,756,272` in / `227,848` out (`$0.3834`) | `280,804` in / `4,556` out (`$0.0150`, `25.6x` cheaper) | `280,804` in / `4,556` out (`$0.0150`, `25.6x` cheaper) |
| **Projected token spend (`10M` rows)** | `$0.00` (BigQuery slots only) | `$66.01` (`1x` baseline) | **`$1.33`** (`49.7x` lower spend) | **`$1.33`** (`49.7x` lower spend) |
| **Best for** | Ultra-low-latency, zero-AI-token scoring on stable schemas where `0.50` recall trade-offs are acceptable | Cold-start baselines, rapidly shifting schemas, and maximum tail recall (`Top 0.5%`–`2%`) on small-to-medium tables | Replacing raw Stage-1 scores in the grey zone for calibrated expected fraud counts and high recall at `25x`–`50x` lower token cost | Production multi-million-row fraud pipelines seeking peak `PR-AUC`, `F1`, `Brier` calibration, and `Top 0.1%` queue precision at `~50x` lower token spend |

---
## Related content

- `workflows/anomaly_fraud_detection` (`workflows/anomaly_fraud_detection/`) — unsupervised `PCA`/`AUTOENCODER` vs. supervised `BOOSTED_TREE_CLASSIFIER` and the Step 4 `auto_class_weights = TRUE` Bayes calibration audit on this same ULB dataset.
- `workflows/probability_calibration` (`workflows/probability_calibration/`) — deep dive on Bayes prior-odds vs. held-out BigQuery ML Platt scaling, SQL ECE reliability curves, and expected-dollar-loss decision boundaries.
- `bigquery-ai/workflows/rare_fraud_detection` (`Rare-Event Fraud Detection (BigQuery AI)`) — zero-training `TabFM 1.1` context-ratio sweep, `LOG1P` skew compression, `n_ensembles` cost curve, and counterfactual SQL reason codes.
- `models/boosted_tree_classifier` (`models/boosted_tree_classifier/`) — full `BOOSTED_TREE_CLASSIFIER` training, evaluation, export (`xgboost_version = '2.1'`), and explainability reference.
- `functions/evaluation` (`functions/evaluation/`) — model-free `ML.METRICS` mechanics and `BOOL` vs. `STRING` label-type conventions.
- `bigquery-ai/functions/ai_predict` (`AI.PREDICT (BigQuery AI)`) — `TabFM 1.1` limits (`80,000` context rows, `128` features), `n_ensembles`, and token billing formula.
