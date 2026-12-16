# Universal Table-Native Model Monitoring, Drift Detection & Model-Free Evaluation

Contents: [1. One observability plane for three model populations](#1-one-observability-plane-for-three-model-populations) · [2. Choosing a monitoring or profiling function](#2-choosing-a-monitoring-or-profiling-function) · [3. Choosing an evaluation function (`ML.METRICS` vs `ML.EVALUATE` vs `AI.EVALUATE`)](#3-choosing-an-evaluation-function-mlmetrics-vs-mlevaluate-vs-aievaluate) · [4. Monitoring external Vertex AI / Cloud Run / GKE models logging to BigQuery](#4-monitoring-external-vertex-ai--cloud-run--gke-models-logging-to-bigquery) · [5. Verified empirical gotchas](#5-verified-empirical-gotchas) · [6. Canonical snippets](#6-canonical-snippets) · [7. Go deeper (Lens 3 & Lens 4)](#7-go-deeper-lens-3--lens-4)

Because BigQuery's drift monitoring (`ML.VALIDATE_DATA_DRIFT`), dataset profiling (`ML.DESCRIBE_DATA`), and model-free evaluation (`ML.METRICS`) operate directly on **BigQuery tables with no `MODEL` DDL handle required**, they monitor and score **any model whose inputs and predictions land in BigQuery** — whether that model lives in BigQuery ML, calls a Gemini/TimesFM/TabFM foundation endpoint, or runs outside BigQuery on a Vertex AI Endpoint, Cloud Run service, GKE cluster, or third-party API.

---

## 1. One observability plane for three model populations

| Model Population | Where Inference Runs | How Inputs & Predictions Reach BigQuery | Drift & Skew Check | Accuracy / Quality Check |
| --- | --- | --- | --- | --- |
| **1. Native BQML Models** (`LOGISTIC_REG`, `BOOSTED_TREE_*`, `ARIMA_PLUS`, etc.) | Inside BigQuery (`ML.PREDICT`, `ML.FORECAST`) | Materialized serving tables in BigQuery | `ML.VALIDATE_DATA_SKEW(MODEL ..., TABLE ...)` or 3-arg `ML.VALIDATE_DATA_DRIFT(TABLE base, TABLE serve, ...)` | `ML.EVALUATE(MODEL ..., TABLE ...)` or model-free `ML.METRICS(TABLE ...)` |
| **2. BigQuery AI Foundation Models** (`AI.CLASSIFY`, `AI.SCORE`, `AI.PREDICT`, `AI.FORECAST`, `AI.EMBED`) | Managed Vertex AI foundation endpoints called from SQL | Materialized `AI.*` output tables and `ARRAY<FLOAT64>` embedding columns | 3-arg `ML.VALIDATE_DATA_DRIFT` on input features, output categories, and `ARRAY<FLOAT64>` embedding norm/element distributions | `ML.METRICS` on saved `AI.CLASSIFY` / `AI.PREDICT` / `AI.SCORE` outputs; `AI.EVALUATE` for TimesFM / TabFM |
| **3. External Models (Vertex AI Endpoints, Cloud Run, GKE, Vendor APIs)** | Outside BigQuery | Vertex AI Request-Response Logging to BigQuery, Pub/Sub → BigQuery streaming, or application log export | 3-arg `ML.VALIDATE_DATA_DRIFT(TABLE baseline_logs, TABLE recent_logs, ...)` + `ML.DESCRIBE_DATA` | `ML.METRICS` joining the request-response log table against delayed ground-truth labels on `prediction_id` / `entity_id` |

---

## 2. Choosing a monitoring or profiling function

| Function | Status | Inputs | Requires `MODEL`? | When to Use It |
| --- | --- | --- | --- | --- |
| **`ML.VALIDATE_DATA_DRIFT`** | GA | `TABLE baseline`, `TABLE comparison`, `STRUCT(...)` options *(optional 4th `MODEL` arg only adds a Vertex AI UI link)* | **No** (use the 3-arg form) | **Primary production drift gate.** Compares two arbitrary tables or subqueries (e.g., training baseline vs last 24h serving logs, or last week vs this week) across numeric, categorical, and `ARRAY<FLOAT64>` embedding columns. |
| **`ML.VALIDATE_DATA_SKEW`** | GA | `MODEL model_name`, `TABLE serving_data`, `STRUCT(...)` options | **Yes** (trained BQML model) | Compares new serving data against the training statistics stored inside a BQML model object when the original training table is no longer available. |
| **`ML.TFDV_DESCRIBE` / `ML.TFDV_VALIDATE`** | GA | `TABLE data` (or two proto JSON strings) | **No** | Emits raw TensorFlow Data Validation (`DatasetFeatureStatisticsList` / `Anomalies`) protocol-buffer JSON strings for teams integrating with external TFDV / TFX tools. |
| **`ML.DESCRIBE_DATA`** | GA | `TABLE data` (or subquery), optional `STRUCT(top_k, num_quantiles)` | **No** | **Single-table profiler.** Returns 1 row per column with `num_rows`, `num_nulls`, `min`, `max`, `mean`, `stddev` (not `stdev`), `median`, `quantiles`, `unique`, `top_values`, and array-length stats. Always pair with numeric drift checks. |

---

## 3. Choosing an evaluation function (`ML.METRICS` vs `ML.EVALUATE` vs `AI.EVALUATE`)

| Function | Status | Requires `MODEL`? | Deterministic on Saved Predictions? | Best Fit When... |
| --- | --- | --- | --- | --- |
| **`ML.METRICS`** | Preview | **No** (operates on a `TABLE` with actual and predicted columns) | **Yes** — matches `ML.EVALUATE` to 13+ significant digits and survives `DROP MODEL` | Scoring saved predictions from **external Vertex AI / Cloud Run models**, materialized **`AI.PREDICT` / `AI.CLASSIFY`** outputs, ensembles, or BQML models that have been replaced/deleted. |
| **`ML.EVALUATE`** | GA | **Yes** (or `(MODEL ..., TABLE ...)` with labels) | **Yes** | Standard evaluation of a live BQML `CREATE MODEL` artifact (`LOGISTIC_REG`, `BOOSTED_TREE_*`, `ARIMA_PLUS`, etc.). |
| **`AI.EVALUATE`** | GA (TimesFM) / Preview (TabFM) | **No** | **TimesFM: Yes** (when `model` pinned). **TabFM 1.1:** Pinnable via `model => 'TabFM 1.1'` with configurable `n_ensembles` (`1..32`, default `4`), though small run-to-run ensemble drift (~0.06%) can still occur and each call incurs active token billing (`$0.05/1M` in, `$0.20/1M` out). | Backtesting zero-shot `AI.FORECAST` (`TimesFM 2.5` / `3.0` univariate) or running a quick zero-shot TabFM accuracy check (up to `80,000` sampled training rows, `128` features, `10` classes). To avoid paying twice for TabFM or to backtest multivariate `TimesFM 3.0` (`target_cols` + covariates), materialize predictions once and score with **`ML.METRICS(task_type => 'regression', actual_col => ..., predicted_col => ...)`**. |

### Forecasting rolling-origin evaluation views & interval calibration

For multi-fold time-series governance across either trainable `ARIMA_PLUS` / `ARIMA_PLUS_XREG` ([`arima_backtesting.md`](../../bigquery-ml/narrative/arima_backtesting.md)) or zero-training `AI.FORECAST` ([`timesfm_backtesting.md`](../../bigquery-ai/narrative/timesfm_backtesting.md)), publish three pure-SQL scorecard views over the materialized backtest predictions: `v_fva_waterfall` (pooled Weighted Absolute Percentage Error (WAPE), Mean Absolute Scaled Error (MASE), Forecast Value Added (FVA) over seasonal naive, and Winkler interval score), `v_horizon_decay` (accuracy by forecast lead step), and `v_bias_exceptions` (Brown's Tracking Signal flagging persistent store-level bias where `|TS| > 4.0`). When native `80%` prediction intervals under-cover or drift across multi-scale series, fit scale-aware out-of-fold (OOF) residual quantiles (`SE-Normalized` or `Relative-Scale` on `ARIMA_PLUS_XREG`, cutting holdout Winkler score `14.2%` vs. raw additive residuals that degrade `+15.4%` across a `13.6x` store scale spread; or holiday-clean inner folds on `TimesFM 3.0`, cutting holdout Winkler score `4.4%`) strictly on earlier folds before evaluating on an untouched holdout fold.

Before running forecast scorecards or alerting on intermittent catalogs, run a Syntetos-Boylan Classification (`SBC` — Average Demand Interval `ADI` and Squared Coefficient of Variation `CV²`) pre-flight check to quarantine flatlines and `< 14`-day launches ([`cold_start_forecasting.md`](../../bigquery-ai/narrative/cold_start_forecasting.md)). On intermittent and lumpy series, wrapping Mean Absolute Percentage Error (`MAPE`) in `SAFE_DIVIDE` silently hides `56%–73%` of calendar days (`47.4%–53.4%` of unit error), whereas volume-pooled `WAPE` and `MASE` remain finite and honest across every demand regime.

---

## 4. Monitoring external Vertex AI / Cloud Run / GKE models logging to BigQuery

When a model is served outside BigQuery (for example, on a Vertex AI Online Prediction Endpoint with BigQuery Request-Response Logging enabled, or a Cloud Run microservice streaming JSON payloads to BigQuery):

1. **Unpack the Logged Payload into a Typed View or Table**:
   - Extract the request features, `prediction_timestamp`, `entity_id` (or `request_id`), and predicted output (`predicted_label`, `predicted_score`, or `predicted_value`) from the raw JSON/STRUCT log table.
2. **Run Feature & Prediction Distribution Drift (`ML.VALIDATE_DATA_DRIFT`)**:
   - Compare the external model's training baseline table against the unpacked serving log window using the 3-argument `ML.VALIDATE_DATA_DRIFT` call.
3. **Score Delayed Ground-Truth Accuracy (`ML.METRICS`)**:
   - Once ground-truth outcomes arrive in BigQuery (e.g., actual conversion, fraud chargeback, or 30-day churn), join the external model's logged predictions to the actual outcomes into a materialized table and call `ML.METRICS`.
4. **Synthesize Drift & Accuracy Alerts (`AI.AGG`)**:
   - Optionally feed the drifted column rows and `ML.METRICS` summary into `AI.AGG(..., output_schema => ...)` to generate a structured human-readable root-cause brief for on-call engineers. See [`mlops_monitoring_finops.md`](../../bigquery-ml/narrative/mlops_monitoring_finops.md) for the complete end-to-end live walkthrough executed with `0` `MODEL` objects (`accuracy` `0.8326 -> 0.7408`, `brier` `0.1141 -> 0.1704`, `17` structured evidence rows triaged via typed `AI.AGG`).

---

## 5. Verified empirical gotchas

- **Numeric `ML.VALIDATE_DATA_DRIFT` is a 10-bucket per-table histogram JSD, so a single extreme value can multiply reported drift by 4.5x**:
  - Verified live in [`model_monitoring.md`](../../bigquery-ml/narrative/model_monitoring.md): categorical columns (`L_INFTY`, `JENSEN_SHANNON_DIVERGENCE`) compare exact category proportions, but numeric columns build two independent **10-bucket equal-width histograms** over each input table's own `[min, max]`, align them by overlap width, and compute base-2 JSD.
  - Because `education_num` started at `1` in the baseline table and `2` in a 1,116-row comparison slice, the bucket edges were offset and reported JSD `0.181256` (`is_anomaly = TRUE`). Appending **one row** with `education_num = 1` re-aligned the grid and dropped JSD to `0.036175` (`is_anomaly = FALSE`).
  - Confirmed in the reverse direction in [`mlops_monitoring_finops.md`](../../bigquery-ml/narrative/mlops_monitoring_finops.md): injecting `1` corrupted outlier (`hours_per_week = 300`, `0.06%` of requests) jumped numeric JSD `4.0x` from `0.0447` (`FALSE`) to `0.1774` (`TRUE`), while fixed-bin `ML.BUCKETIZE` held `hours_bucket` steady at `0.0525 -> 0.0527` (`+0.0002`) and `ML.DESCRIBE_DATA` exposed `max = '240'` / `'300'`.
  - **Production Fix**: Always inspect `ML.DESCRIBE_DATA`'s `min` and `max` alongside numeric JSD, or discretize numeric features with fixed domain cut-points via `ML.BUCKETIZE` and monitor the resulting bin string as a categorical column.
- **Unordered `LIMIT` sampling manufactures false skew/drift alarms**:
  - Running `SELECT * FROM table LIMIT 5000` (with no `ORDER BY`) grabs physically co-located storage blocks rather than a random sample, triggering false-positive skew alerts (`JSD ~ 0.65`) even when sampling from the model's own training table. Always filter by time window or sample with `WHERE RAND() < p`.
- **`categorical_metric_type` changes which columns trigger alerts**:
  - At the same numeric threshold, `L_INFTY` (max absolute proportion gap) and `JENSEN_SHANNON_DIVERGENCE` flag different categorical columns; pick `L_INFTY` when you want a direct "no category share shifted by more than X percentage points" contract.
- **`ML.METRICS` (and `AI.EVALUATE`) silently change classification math based on `BOOL` vs `STRING` column types**:
  - Verified live in [`evaluation.md`](../../bigquery-ml/narrative/evaluation.md): passing binary actual/predicted columns typed as `BOOL` computes **positive-class binary** precision/recall/F1 (`precision = 0.5238` on 62 test rows), whereas casting those exact same 62 rows to `STRING` (`'true'` / `'false'`) computes **2-class macro-averaged** precision/recall/F1 (`precision = 0.7497`). Always cast to `BOOL` when you want positive-class binary metrics.
- **`ML.METRICS` on an inline `(QUERY)` can fail with internal error `80038528` — always materialize to a `TABLE` first**:
  - Verified live in [`evaluation.md`](../../bigquery-ml/narrative/evaluation.md): passing a `(SELECT ...)` subquery directly to `ML.METRICS` intermittently raises BigQuery internal error `80038528`, whereas materializing the predictions to a table (`CREATE TEMP TABLE` or dataset table) and calling `ML.METRICS(TABLE ...)` succeeds reliably every time. For **regression** (including multivariate `TimesFM 3.0` `AI.FORECAST` holdout backtesting where `AI.EVALUATE` has no `target_cols` parameter), pass `task_type => 'regression'`, `actual_col => '...'`, `predicted_col => '...'`, and cast both columns to `FLOAT64`.
- **Prior-odds recalibration & Platt scaling before `Brier`, `log_loss`, or threshold monitoring on reweighted or downsampled classifiers**: Both stratified `AI.PREDICT` (`TabFM 1.1`, [`rare_fraud_detection.md`](../../bigquery-ai/narrative/rare_fraud_detection.md)) and trained BigQuery ML classifiers with **`auto_class_weights = TRUE`** ([`anomaly_fraud_detection.md`](../../bigquery-ml/narrative/anomaly_fraud_detection.md) Step 4) preserve the reweighted training prior at inference time (`50/50` for `auto_class_weights = TRUE`). Measured live on `ulb_fraud_detection` (`57,057` holdout rows, `111` frauds, `pi_pop = 0.001673`), raw `BOOSTED_TREE_CLASSIFIER` `mean_p` inflated `4.3x` (`0.008436`, `481.33` expected frauds vs. `111` actual); inline SQL Bayes inversion (`logit(p_adj) = logit(p_raw) - logit(pi_ctx) + logit(pi_pop)`, simplifying to `+ LN(pi_pop / (1 - pi_pop))` when `pi_ctx = 0.50`) cut Brier `33.4%` (`0.001354 -> 0.000902`) and log loss `41.4%` (`0.009828 -> 0.005762`) while leaving Top-K rankings identical. When tree log-odds slopes are also distorted, fit a held-out 1-feature `LOGISTIC_REG` Platt calibrator on a separate `Cal` split ([`probability_calibration.md`](../../bigquery-ml/narrative/probability_calibration.md): cut `Brier` `-46.5%` to `0.000469`, `log_loss` `-63.8%` to `0.003186`, `10`-bin `ECE` `25.8x` to `0.000247`, and Bayes expected dollar loss `-48.1%` global / `-46.2%` per-tx to `$4,012.45` / `$4,159.98`, whereas raw scores lost `$13,153.32` / `$7,924.03` — worse than `$7,729.26` no-review). Always recalibrate before computing Brier/log-loss monitors, fixed probability thresholds, expected-loss rules, or prediction-distribution drift alerts.
- **Pre-flight flatline / stuck-sensor quarantine (`STDDEV_POP`) before `AI.DETECT_ANOMALIES`**:
  - Verified live in [`ai_detect_anomalies.md`](../../bigquery-ai/narrative/ai_detect_anomalies.md) and [`time_series_intelligence.md`](../../bigquery-ai/narrative/time_series_intelligence.md): a constant series (`STDDEV_POP(y) = 0`) causes `AI.DETECT_ANOMALIES` to collapse its prediction interval to `[100.0, 100.0]` (`upper == lower`) with zero warning so any tiny delta fires `is_anomaly = TRUE`. Always run a pre-flight `STDDEV_POP` check over both the **full baseline** and a **rolling 7-point window** — pairing the rolling window with `COUNT(*) OVER (... ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS win_cnt` and gating on `win_cnt = 7 AND rolling_7d_std = 0` so row 0 (`1` row, whose `STDDEV_POP` is always `0.0`) does not falsely quarantine healthy series.
- **Agent & FinOps Observability Surfaces (GA `2026-11-11` & `2026-11-19`)**:
  - For **token, reasoning (`thoughts_token_count`), and managed-function distillation (`cost_optimization_stats`) telemetry**, query `region-<REGION>.INFORMATION_SCHEMA.JOBS.gen_ai_stats` (filtering `statement_type != 'SCRIPT'`) — see [`governance-iam-and-finops.md`](governance-iam-and-finops.md#4-finops-observability-information_schemajobsgen_ai_stats--editions-attribution).
  - For **agentic workloads**, BigQuery ships **Data Engineering Agent observability** (GA `2026-11-19`) and the **LangChain / LangGraph BigQuery callback handler** (GA `2026-11-11`) for streaming tool-call, prompt, and latency traces directly into BigQuery tables for downstream `ML.VALIDATE_DATA_DRIFT` and `ML.METRICS` evaluation.

---

## 6. Canonical snippets

### A. Universal Drift Check on External Model Logs or BQML Serving Tables (No `MODEL` Required)

```sql
-- 1. Compare baseline vs recent serving logs (random sample or time window, never bare LIMIT)
SELECT
  input_feature_name,
  metric,
  value AS drift_score,
  threshold,
  is_anomaly
FROM ML.VALIDATE_DATA_DRIFT(
  (SELECT age, education_num, hours_per_week, workclass FROM `bq_ml.baseline_features`),
  (
    SELECT age, education_num, hours_per_week, workclass
    FROM `bq_ml.external_vertex_request_logs`
    WHERE log_timestamp >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
  ),
  STRUCT(
    0.10 AS categorical_default_threshold,
    0.10 AS numerical_default_threshold,
    'L_INFTY' AS categorical_metric_type
  )
)
ORDER BY is_anomaly DESC, drift_score DESC;
```

### B. Model-Free Evaluation (`ML.METRICS`) on Materialized Predictions (`BOOL` Positive-Class Contract)

```sql
-- 1. Materialize joined actuals + predictions (from BQML, AI.PREDICT, or an external Vertex AI log)
CREATE OR REPLACE TABLE `bq_ml.scored_predictions_eval` AS
SELECT
  CAST(actual_churned AS BOOL) AS actual_label,
  CAST(predicted_churned AS BOOL) AS predicted_label,
  CAST(predicted_probability AS FLOAT64) AS predicted_score
FROM `bq_ml.external_model_predictions_with_labels`;

-- 2. Score with ML.METRICS using the TABLE input form (avoids subquery error 80038528)
SELECT *
FROM ML.METRICS(
  TABLE `bq_ml.scored_predictions_eval`,
  STRUCT(
    'actual_label' AS actual_label_col,
    'predicted_label' AS predicted_label_col,
    'predicted_score' AS predicted_score_col
  )
);
```

---

## 7. Go deeper (Lens 3 & Lens 4)

- **Lens 4 — Worked Walkthroughs (`../../bigquery-ml/narrative/` & `../../bigquery-ai/narrative/`)**:
  - [`model_monitoring.md`](../../bigquery-ml/narrative/model_monitoring.md) (`bigquery-ml/functions/model_monitoring/`) — `ML.VALIDATE_DATA_SKEW`, `ML.VALIDATE_DATA_DRIFT`, `ML.TFDV_DESCRIBE`, `ML.TFDV_VALIDATE`, and the 10-bucket numeric JSD proof
  - [`mlops_monitoring_finops.md`](../../bigquery-ml/narrative/mlops_monitoring_finops.md) (`bigquery-ml/workflows/mlops_monitoring_finops/`) — End-to-end model-free monitoring (`0` `MODEL` objects): `1`-outlier `4.0x` JSD trap fixed by `ML.BUCKETIZE`, delayed-label `ML.METRICS` (`BOOL` vs. `STRING` parity), typed `AI.AGG` triage, and `gen_ai_stats` FinOps audit
  - [`probability_calibration.md`](../../bigquery-ml/narrative/probability_calibration.md) (`bigquery-ml/workflows/probability_calibration/`) — 3-way chronological split comparing Raw XGB, inline SQL Bayes prior-odds, and held-out `LOGISTIC_REG` Platt scaling via SQL ECE and cost-sensitive expected-dollar-loss thresholds
  - [`arima_backtesting.md`](../../bigquery-ml/narrative/arima_backtesting.md) (`bigquery-ml/workflows/arima_backtesting/`) — Multi-fold rolling-origin backtesting for `ARIMA_PLUS` and `ARIMA_PLUS_XREG` with `v_fva_waterfall`, `v_horizon_decay`, `v_bias_exceptions`, model-free `ML.METRICS`, and scale-aware OOF interval calibration
  - [`timesfm_backtesting.md`](../../bigquery-ai/narrative/timesfm_backtesting.md) (`bigquery-ai/workflows/timesfm_backtesting/`) — Single-query multi-fold rolling-origin backtesting for `TimesFM 2.5` and `TimesFM 3.0` with `v_fva_waterfall`, live `TimesFM-3.0` `gen_ai_stats` metering, holiday-clean OOF interval calibration, and typed `AI.AGG` readiness briefs
  - [`cold_start_forecasting.md`](../../bigquery-ai/narrative/cold_start_forecasting.md) (`bigquery-ai/workflows/cold_start_forecasting/`) — Syntetos-Boylan (`ADI`/`CV²`) demand-regime pre-flight router, live `SAFE_DIVIDE` `MAPE` failure proof vs. pooled `WAPE`/`MASE`, and donor warm-start cold-start forecasting
  - [`evaluation.md`](../../bigquery-ml/narrative/evaluation.md) (`bigquery-ml/functions/evaluation/`) — Model-free `ML.METRICS` vs `ML.EVALUATE`, the `BOOL` vs `STRING` precision proof, and the `TABLE` workaround for error `80038528`
  - [`exploration.md`](../../bigquery-ml/narrative/exploration.md) (`bigquery-ml/functions/exploration/`) — `ML.DESCRIBE_DATA` and `ML.CORRELATION` dataset profiling
  - [`ai_evaluate.md`](../../bigquery-ai/narrative/ai_evaluate.md) (`bigquery-ai/functions/ai_evaluate/`) — `AI.EVALUATE` on TimesFM and TabFM
- **Lens 3 — Syntax Cards (`../../bigquery-ml/syntax/` & `../../bigquery-ai/syntax/`)**:
  - [`mlvalidate_data_drift.md`](../../bigquery-ml/syntax/mlvalidate_data_drift.md) · [`mlvalidate_data_skew.md`](../../bigquery-ml/syntax/mlvalidate_data_skew.md) · [`mltfdv_describe.md`](../../bigquery-ml/syntax/mltfdv_describe.md) · [`mltfdv_validate.md`](../../bigquery-ml/syntax/mltfdv_validate.md) · [`mlmetrics.md`](../../bigquery-ml/syntax/mlmetrics.md) · [`mlevaluate.md`](../../bigquery-ml/syntax/mlevaluate.md) · [`mldescribe_data.md`](../../bigquery-ml/syntax/mldescribe_data.md) · [`aievaluate.md`](../../bigquery-ai/syntax/aievaluate.md)
