> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.ipynb) · **SQL:** [`bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.sql)

# Anomaly / Fraud Detection — BigQuery ML

The real ground-truth validation the 5 existing `ML.DETECT_ANOMALIES` demos — `models/kmeans` (`models/kmeans/`), `models/pca` (`models/pca/`), `models/autoencoder` (`models/autoencoder/`), `models/arima_plus` (`models/arima_plus/`), `models/arima_plus_xreg` (`models/arima_plus_xreg/`) — all lack: a dataset with **genuine labeled fraud**. Train unsupervised detection on features only (no label), score it, and measure real precision/recall against the truth — then contrast with a supervised classifier trained *with* the label and verify why `auto_class_weights = TRUE` inflates probabilities at `ML.PREDICT` time unless recalibrated back to the population prior.

**Models used:** `PCA`, `AUTOENCODER`, `BOOSTED_TREE_CLASSIFIER`
**Functions used:** `ML.DETECT_ANOMALIES`, `ML.EVALUATE`, `ML.PREDICT`, `ML.ROC_CURVE`

> **GOTCHA — distinct from `functions/model_monitoring` (`functions/model_monitoring/`):** this is **row-level** anomaly detection within one dataset (is *this transaction* unusual?). `ML.VALIDATE_DATA_SKEW`/`ML.VALIDATE_DATA_DRIFT` are **dataset-level** distribution comparisons (has *the whole dataset* shifted?). Different concept, similar-sounding name.

`ML.DETECT_ANOMALIES`'s basic mechanics (the required 3-argument form, `contamination`) are already covered in the 5 notebooks above and not repeated here — **this workflow's real content is the honest precision/recall measurement against real labels.**

**Data:** [`bigquery-public-data.ml_datasets.ulb_fraud_detection`](https://console.cloud.google.com/marketplace/product/bigquery-public-datasets) — the classic ULB/Kaggle credit-card-fraud dataset: 284,807 transactions, 492 real fraud cases (0.17%), features `Time`, `V1`-`V28` (already PCA-anonymized by the original data providers), `Amount`.

**Related fraud workflows:** `workflows/two_stage_fraud_cascade` (`Two-Stage Fraud Cascade`) (Stage-1 `BOOSTED_TREE_CLASSIFIER` filter + Stage-2 `TabFM 1.1` re-ranker on this dataset) | `workflows/probability_calibration` (`Probability Calibration`) (held-out BigQuery ML Platt scaling, SQL reliability curves and Expected Calibration Error (ECE), and expected-dollar-loss thresholds on this dataset) | `bigquery-ai/workflows/rare_fraud_detection` (`Rare-Event Fraud Detection`) (zero-training `TabFM 1.1` with stratified context sampling and inline SQL Bayes prior-odds recalibration).

**References:** `RESOURCES.md` (Full reference) | [ML.DETECT_ANOMALIES docs](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-detect-anomalies) | `setup` (Setup guide)

---
## Setup

Set your project and location, authenticate, and create a shared dataset. No connection needed.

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
## Step 0 — How rare is fraud, really?

Confirm the class imbalance directly from the data before doing anything else.

```python
query = """
SELECT Class, COUNT(*) AS n, ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 4) AS pct
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`
GROUP BY Class
"""
client.query(query).to_dataframe()
```

**492 fraud cases out of 284,807 transactions — 0.17%.** Any evaluation of this problem has to be precision/recall based; accuracy alone is meaningless (predicting "never fraud" gets 99.83% accuracy while catching nothing).

---
## Step 1 — Unsupervised: `PCA` trained on features only (no `Class` label)

The whole point of unsupervised detection: train without ever seeing which transactions are fraud.

> **MAJOR GOTCHA (verified live — a genuinely new finding):** training with `pca_explained_variance_ratio` (a variable component *count*, chosen to hit a variance target) produced wildly different `ML.DETECT_ANOMALIES` results across otherwise-identical retrainings of the exact same `CREATE OR REPLACE MODEL` statement — true-positive counts of 3, 235, and 279 (out of 492 real frauds) across three separate runs — **even though `ML.EVALUATE`'s `total_explained_variance_ratio` stayed bit-for-bit stable (~0.95473) every time.** Near-threshold eigenvalues can flip which exact components get retained between runs, which swings per-row reconstruction error dramatically even though the aggregate variance captured looks identical. This refines `RESOURCES.md` (`RESOURCES.md`)'s "PCA is fully deterministic" claim — true for `ML.EVALUATE`'s own metric, not necessarily true for downstream anomaly scores. **Fix: use a fixed `num_principal_components` instead** — substantially more stable across retrainings (verified: independent runs landed in a TP=114-132 range).

```python
query = """
CREATE OR REPLACE MODEL `{project}.{dataset}.anomaly_fraud_pca`
OPTIONS(
  model_type = 'PCA',
  num_principal_components = 10,
  scale_features = TRUE
) AS
SELECT * EXCEPT(Class)
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`
""".format(project=PROJECT_ID, dataset=DATASET_ID)
client.query(query).result()
print('Model anomaly_fraud_pca created')
```

Score with the **true fraud rate as `contamination`** — an "oracle" choice. In a real scenario you wouldn't know this in advance, but using it here isolates the method's ceiling performance from the separate problem of guessing a good `contamination` value. `Class` is not a training feature, but passes through the scoring query unused — the same passthrough behavior `ML.PREDICT` has.

```python
query = f"""
SELECT is_anomaly, Class, COUNT(*) AS n
FROM ML.DETECT_ANOMALIES(
  MODEL `{PROJECT_ID}.{DATASET_ID}.anomaly_fraud_pca`,
  STRUCT(0.001727 AS contamination),
  (SELECT * FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`)
)
GROUP BY is_anomaly, Class
ORDER BY is_anomaly DESC, Class
"""
client.query(query).to_dataframe()
```

**Verified (`num_principal_components=10`, across independent runs): TP 92-132, precision ~16-24%, recall ~19-27% (this run: TP=92, FP=473, precision 16.3%, recall 18.7%).** Modest but real signal — and far more reproducible than the `pca_explained_variance_ratio` mode above.

---
## Step 2 — Unsupervised: `AUTOENCODER` — does a nonlinear method do better?

Same features, same `contamination`, a fundamentally different (nonlinear) reconstruction method.

```python
query = """
CREATE OR REPLACE MODEL `{project}.{dataset}.anomaly_fraud_autoencoder`
OPTIONS(
  model_type = 'AUTOENCODER',
  hidden_units = [16, 8, 16],
  activation_fn = 'RELU',
  batch_size = 512,
  max_iterations = 10
) AS
SELECT * EXCEPT(Class)
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`
""".format(project=PROJECT_ID, dataset=DATASET_ID)
client.query(query).result()
print('Model anomaly_fraud_autoencoder created')
```

```python
query = f"""
SELECT is_anomaly, Class, COUNT(*) AS n
FROM ML.DETECT_ANOMALIES(
  MODEL `{PROJECT_ID}.{DATASET_ID}.anomaly_fraud_autoencoder`,
  STRUCT(0.001727 AS contamination),
  (SELECT * FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`)
)
GROUP BY is_anomaly, Class
ORDER BY is_anomaly DESC, Class
"""
client.query(query).to_dataframe()
```

**Verified: TP 132-159 across runs — precision ~23-28%, recall ~27-32% (this run: TP=159, FP=416, precision 27.7%, recall 32.3%) — comparable to PCA's stabilized result, not dramatically better.** On this already-decorrelated feature set (`V1`-`V28` are themselves PCA outputs from the original data providers), the nonlinear autoencoder doesn't show an obvious edge over well-configured `PCA`. (`AUTOENCODER` retraining is itself non-deterministic — see `models/autoencoder` (`models/autoencoder/`) — same caveat as `PCA` above.) Both unsupervised methods catch roughly a quarter to a third of real fraud — this is the honest ceiling for *unsupervised* detection on this dataset.

---
## Step 3 — Supervised: `BOOSTED_TREE_CLASSIFIER` trained *with* the `Class` label

What changes when the model is allowed to learn directly from confirmed fraud/not-fraud examples? `auto_class_weights = TRUE` corrects for the same extreme imbalance seen in Step 0.

```python
query = """
CREATE OR REPLACE MODEL `{project}.{dataset}.anomaly_fraud_supervised`
OPTIONS(
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['Class'],
  auto_class_weights = TRUE,
  data_split_method = 'AUTO_SPLIT'
) AS
SELECT *
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`
""".format(project=PROJECT_ID, dataset=DATASET_ID)
client.query(query).result()
print('Model anomaly_fraud_supervised created')
```

```python
query = f"SELECT * FROM ML.EVALUATE(MODEL `{PROJECT_ID}.{DATASET_ID}.anomaly_fraud_supervised`)"
client.query(query).to_dataframe()
```

**Verified (on the automatic held-out eval split): precision ~27%, recall ~87%, `roc_auc` ~0.97.**

**Honest comparison note:** this is evaluated on a held-out split (~15 real fraud cases — `ML.CONFUSION_MATRIX` shows TP=13, FN=2), while Steps 1-2 scored the *full* dataset (unsupervised methods have no train/test split concern since they never see labels at all) — the populations aren't identically sized, so treat this as directional rather than a precise apples-to-apples ratio. The takeaway is still large and clear: **recall roughly triples (29% → 87%)** when the model can train directly on the exact fraud pattern it's trying to catch, at a similar precision. This is the real, quantified answer to "what does having labels buy you" — the entire premise this workflow exists to test.

---
## Step 4 — Why `auto_class_weights = TRUE` inflates probabilities (and how inline SQL Bayes recalibration fixes it)

Step 3 used `auto_class_weights = TRUE` so the rare fraud class (`0.17%`) carried equal training weight against legitimate transactions. That delivers strong ranking quality (`roc_auc`), **but BigQuery ML keeps the reweighted `50/50` prior odds at `ML.PREDICT` time** rather than mapping scores back to the live population fraud rate.

Because the effective balanced prior is $\pi_{\text{weighted}} = 0.50$ (where $\operatorname{logit}(0.50) = 0$), restoring the training population base rate $\pi_{\text{pop}}$ takes one closed-form log-odds shift in SQL with no extra training:

$$\operatorname{logit}(p_{\text{adj}}) = \operatorname{logit}(p_{\text{raw}}) + \ln\left(\frac{\pi_{\text{pop}}}{1 - \pi_{\text{pop}}}\right)$$

To measure this cleanly on a larger deterministic holdout without changing Step 3, we train a `BOOSTED_TREE_CLASSIFIER` (`auto_class_weights = TRUE`, `xgboost_version = '2.1'`, `data_split_method = 'NO_SPLIT'`) on an `80%` `FARM_FINGERPRINT` split (`227,750` rows, `381` frauds). We then compare raw vs. recalibrated probabilities on the held-out `20%` (`57,057` rows, `111` frauds), hashing `TO_JSON_STRING(t)` so exact duplicate rows stay on the same side of the split.

```python
query = """
CREATE OR REPLACE MODEL `{project}.{dataset}.anomaly_fraud_holdout`
OPTIONS(
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['Class'],
  auto_class_weights = TRUE,
  xgboost_version = '2.1',
  data_split_method = 'NO_SPLIT'
) AS
SELECT t.*
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) != 0
""".format(project=PROJECT_ID, dataset=DATASET_ID)
client.query(query).result()
print('Model anomaly_fraud_holdout created')
```

```python
NO_CACHE = bigquery.QueryJobConfig(use_query_cache=False)

query = f"""
WITH train_prior AS (
  SELECT
    COUNT(*) AS train_rows,
    COUNTIF(Class = 1) AS train_frauds,
    AVG(CAST(Class AS FLOAT64)) AS pi_pop
  FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
  WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) != 0
),
scored AS (
  SELECT
    Class,
    LEAST(
      GREATEST((SELECT p.prob FROM UNNEST(predicted_Class_probs) AS p WHERE p.label = 1), 1e-12),
      1.0 - 1e-12
    ) AS p_raw,
    tp.pi_pop
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.anomaly_fraud_holdout`,
    (
      SELECT t.*
      FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
      WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) = 0
    )
  )
  CROSS JOIN train_prior AS tp
),
calibrated AS (
  SELECT
    Class,
    p_raw,
    LEAST(
      GREATEST(
        1.0 / (1.0 + EXP(-(LN(p_raw / (1.0 - p_raw)) + LN(pi_pop / (1.0 - pi_pop))))),
        1e-12
      ),
      1.0 - 1e-12
    ) AS p_adj
  FROM scored
),
stacked AS (
  SELECT 'Raw (auto_class_weights = TRUE)' AS score_type, Class, p_raw AS p FROM calibrated
  UNION ALL
  SELECT 'Bayes-recalibrated (inline SQL)' AS score_type, Class, p_adj AS p FROM calibrated
)
SELECT
  score_type,
  COUNT(*) AS holdout_rows,
  COUNTIF(Class = 1) AS actual_frauds,
  ROUND(AVG(CAST(Class AS FLOAT64)), 6) AS actual_rate,
  ROUND(AVG(p), 6) AS mean_p,
  ROUND(SUM(p), 2) AS expected_frauds,
  ROUND(AVG(POW(Class - p, 2)), 6) AS brier,
  ROUND(-AVG(Class * LN(p) + (1 - Class) * LN(1.0 - p)), 6) AS log_loss,
  COUNTIF(p >= 0.50) AS alerts_at_0_50,
  COUNTIF(p >= 0.50 AND Class = 1) AS tp_at_0_50,
  ROUND(SAFE_DIVIDE(COUNTIF(p >= 0.50 AND Class = 1), COUNTIF(p >= 0.50)), 4) AS precision_at_0_50,
  ROUND(SAFE_DIVIDE(COUNTIF(p >= 0.50 AND Class = 1), COUNTIF(Class = 1)), 4) AS recall_at_0_50,
  ROUND(
    SAFE_DIVIDE(
      2 * COUNTIF(p >= 0.50 AND Class = 1),
      COUNTIF(p >= 0.50) + COUNTIF(Class = 1)
    ),
    4
  ) AS f1_at_0_50
FROM stacked
GROUP BY score_type
ORDER BY score_type DESC
"""
client.query(query, job_config=NO_CACHE).to_dataframe()
```

Next, inspect operating points beyond `0.50` in two ways: `ML.ROC_CURVE` over explicit high-confidence raw thresholds, and fixed Top-K alert budgets (`Top 0.2%`, `Top 0.5%`, `Top 1.0%`). Together they show that Bayes recalibration preserves exact rank order (`tp_raw = tp_adj`) while putting probability thresholds back on a realistic scale.

```python
roc_query = f"""
SELECT
  ROUND(threshold, 2) AS raw_threshold,
  true_positives + false_positives AS alerts,
  true_positives AS tp,
  false_positives AS fp,
  ROUND(SAFE_DIVIDE(true_positives, true_positives + false_positives), 4) AS precision,
  ROUND(recall, 4) AS recall,
  ROUND(
    SAFE_DIVIDE(2 * true_positives, 2 * true_positives + false_positives + false_negatives),
    4
  ) AS f1_score
FROM ML.ROC_CURVE(
  MODEL `{PROJECT_ID}.{DATASET_ID}.anomaly_fraud_holdout`,
  (
    SELECT t.*
    FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
    WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) = 0
  ),
  GENERATE_ARRAY(0.50, 0.991, 0.07)
)
ORDER BY threshold
"""
print('=== ML.ROC_CURVE Operating Points (Raw Score Thresholds) ===')
display(client.query(roc_query, job_config=NO_CACHE).to_dataframe())

topk_query = f"""
WITH train_prior AS (
  SELECT AVG(CAST(Class AS FLOAT64)) AS pi_pop
  FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
  WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) != 0
),
scored AS (
  SELECT
    Time,
    Amount,
    Class,
    LEAST(
      GREATEST((SELECT p.prob FROM UNNEST(predicted_Class_probs) AS p WHERE p.label = 1), 1e-12),
      1.0 - 1e-12
    ) AS p_raw,
    tp.pi_pop
  FROM ML.PREDICT(
    MODEL `{PROJECT_ID}.{DATASET_ID}.anomaly_fraud_holdout`,
    (
      SELECT t.*
      FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
      WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) = 0
    )
  )
  CROSS JOIN train_prior AS tp
),
calibrated AS (
  SELECT
    Time,
    Amount,
    Class,
    p_raw,
    1.0 / (1.0 + EXP(-(LN(p_raw / (1.0 - p_raw)) + LN(pi_pop / (1.0 - pi_pop))))) AS p_adj
  FROM scored
),
ranked AS (
  SELECT
    Class,
    p_raw,
    p_adj,
    ROW_NUMBER() OVER (ORDER BY p_raw DESC, Time, Amount) AS rank_raw,
    ROW_NUMBER() OVER (ORDER BY p_adj DESC, Time, Amount) AS rank_adj,
    COUNT(*) OVER () AS n_total,
    SUM(Class) OVER () AS total_frauds
  FROM calibrated
),
budgets AS (
  SELECT 'Top 0.2%' AS budget, 0.002 AS frac UNION ALL
  SELECT 'Top 0.5%', 0.005 UNION ALL
  SELECT 'Top 1.0%', 0.010
)
SELECT
  b.budget,
  CAST(ROUND(MAX(r.n_total) * b.frac) AS INT64) AS alerts,
  ROUND(MIN(IF(r.rank_raw <= ROUND(r.n_total * b.frac), r.p_raw, NULL)), 4) AS raw_cutoff,
  ROUND(MIN(IF(r.rank_adj <= ROUND(r.n_total * b.frac), r.p_adj, NULL)), 4) AS adj_cutoff,
  COUNTIF(r.rank_raw <= ROUND(r.n_total * b.frac) AND r.Class = 1) AS tp_raw,
  COUNTIF(r.rank_adj <= ROUND(r.n_total * b.frac) AND r.Class = 1) AS tp_adj,
  ROUND(SAFE_DIVIDE(COUNTIF(r.rank_adj <= ROUND(r.n_total * b.frac) AND r.Class = 1), COUNTIF(r.rank_adj <= ROUND(r.n_total * b.frac))), 4) AS precision,
  ROUND(SAFE_DIVIDE(COUNTIF(r.rank_adj <= ROUND(r.n_total * b.frac) AND r.Class = 1), MAX(r.total_frauds)), 4) AS recall,
  ROUND(
    SAFE_DIVIDE(
      2 * COUNTIF(r.rank_adj <= ROUND(r.n_total * b.frac) AND r.Class = 1),
      COUNTIF(r.rank_adj <= ROUND(r.n_total * b.frac)) + MAX(r.total_frauds)
    ),
    4
  ) AS f1_score
FROM ranked AS r
CROSS JOIN budgets AS b
GROUP BY b.budget, b.frac
ORDER BY b.frac
"""
print('=== Fixed Alert-Budget Operating Points (Top-K Rank Invariance) ===')
display(client.query(topk_query, job_config=NO_CACHE).to_dataframe())
```

**Takeaway (verified live on the `57,057`-row holdout, `111` actual frauds, `actual_rate = 0.001945`):**

- **Raw `auto_class_weights = TRUE` inflates expected fraud volume by `4.3x`:** Raw predictions average `mean_p = 0.008436` (`SUM(p_raw) = 481.33` expected frauds vs. `111` actual), producing `brier = 0.001354`, `log_loss = 0.009828`, and `148` alerts at `0.50` (`90` true positives, `precision = 0.6081`, `recall = 0.8108`, `f1 = 0.6950`).
- **Inline SQL Bayes recalibration cuts probability error with zero extra training:** Shifting log-odds by `LN(pi_pop / (1 - pi_pop))` (using only the `80%` training prior) cuts Brier score (mean squared probability error) by **`33.4%`** (`0.001354` → `0.000902`) and **`log_loss` by `41.4%`** (`0.009828` → `0.005762`), raising `0.50` `precision` from `0.6081` to `0.9437` (`67` true positives out of `71` alerts, `f1 = 0.7363`). Notice that `SUM(p_adj) = 45.96` still undershoots `111`: closed-form Bayes fixes the `50/50` prior-odds intercept exactly, while default boosted trees also compress logit slope — when exact expected-count calibration is needed, fit a held-out Platt calibrator (see `workflows/probability_calibration` (`probability_calibration`)).
- **Alert-budget selection (`ML.ROC_CURVE` and Top-K):** Because Bayes recalibration is strictly monotonic, Top-K rankings are **100% invariant** (`tp_raw = tp_adj`: `87` true positives at `Top 0.2%`, `94` at `Top 0.5%`, `95` at `Top 1.0%`). Meanwhile, `ML.ROC_CURVE` lets you dial raw cutoffs directly to an investigator queue — for example, `raw_threshold = 0.99` yields `81` alerts (`76` true positives, `precision = 0.9383`, `recall = 0.6847`, `f1 = 0.7917`).
- **Operational rule:** Keep `auto_class_weights = TRUE` for strong rare-event ranking, and apply inline SQL Bayes recalibration whenever probabilities feed thresholds, expected-dollar-loss rules, Brier or log-loss monitoring, or multi-model blends (see `workflows/two_stage_fraud_cascade` (`two_stage_fraud_cascade`)). Under a fixed alert budget, use `ML.ROC_CURVE` or Top-K ranking directly.

---
## Related content

- `workflows/two_stage_fraud_cascade` (`workflows/two_stage_fraud_cascade/`) — uses this calibrated `BOOSTED_TREE_CLASSIFIER` as a Stage-1 filter clearing `95%`–`98%` of traffic before routing only the grey zone to `TabFM 1.1` (`AI.PREDICT`).
- `workflows/probability_calibration` (`workflows/probability_calibration/`) — extends Step 4 Bayes prior-odds inversion with held-out BigQuery ML Platt scaling (`LOGISTIC_REG`), pure-SQL Expected Calibration Error (ECE) and reliability curves, and cost-sensitive expected-dollar-loss thresholding.
- `bigquery-ai/workflows/rare_fraud_detection` (`Rare-Event Fraud Detection (BigQuery AI)`) — zero-training `TabFM 1.1` fraud scoring with stratified context sampling and the same inline SQL Bayes prior-odds recalibration.
- `functions/model_monitoring` (`functions/model_monitoring/`) — the dataset-level counterpart: `ML.VALIDATE_DATA_SKEW`/`ML.VALIDATE_DATA_DRIFT` ask "has the whole dataset shifted?" rather than "is this one row unusual?"
- `models/pca` (`models/pca/`), `models/autoencoder` (`models/autoencoder/`), `models/kmeans` (`models/kmeans/`) — `ML.DETECT_ANOMALIES` mechanics in depth (the 3-argument requirement, `contamination`, per-row reconstruction loss).
- `models/arima_plus` (`models/arima_plus/`), `models/arima_plus_xreg` (`models/arima_plus_xreg/`) — the time-series form of `ML.DETECT_ANOMALIES`, where the input-data argument is optional.
- `models/boosted_tree_classifier` (`models/boosted_tree_classifier/`) — full `BOOSTED_TREE_CLASSIFIER` mechanics.

---
## Examples — `%%bigquery` Magics

The same operations using IPython magic commands — write SQL directly in cells without Python string wrapping.

```sql
%%bigquery --project {PROJECT_ID}

SELECT *
FROM ML.EVALUATE(MODEL `bq_ml.anomaly_fraud_supervised`)
```
