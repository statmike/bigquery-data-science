-- Anomaly / Fraud Detection — BigQuery ML Workflow
-- =============================================================
-- The real ground-truth validation the 5 existing ML.DETECT_ANOMALIES demos
-- (models/kmeans/, models/pca/, models/autoencoder/, models/arima_plus/,
-- models/arima_plus_xreg/) all lack: a dataset with genuine labeled fraud.
-- Trains unsupervised detection (PCA, then AUTOENCODER) on features only (no
-- Class label), scores with ML.DETECT_ANOMALIES, and evaluates real
-- precision/recall against the Class label -- then contrasts with a
-- supervised BOOSTED_TREE_CLASSIFIER trained WITH the label.
--
-- GOTCHA this is row-level anomaly detection within one dataset -- distinct
-- from functions/model_monitoring/'s ML.VALIDATE_DATA_SKEW/DRIFT, which compare
-- whole datasets/time windows to each other (dataset-level distribution
-- shift). Different concept, similar-sounding name.
--
-- Data: bigquery-public-data.ml_datasets.ulb_fraud_detection (the classic
--       ULB/Kaggle credit-card-fraud dataset -- 284,807 rows, 492 real
--       fraud cases (0.17%), Time/V1-V28 (already PCA-anonymized by the
--       original data providers)/Amount/Class).
--
-- Full reference: ../../RESOURCES.md
-- Related workflows:
--   ../two_stage_fraud_cascade/
--   ../../../bigquery-ai/workflows/rare_fraud_detection/
-- Official docs:
--   ML.DETECT_ANOMALIES: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-detect-anomalies


-- =============================================================================
-- Step 1: Unsupervised PCA -- train on features only, no Class label
-- =============================================================================
-- MAJOR GOTCHA (verified live, new finding -- refines RESOURCES.md's "PCA is
-- fully deterministic" claim): training with pca_explained_variance_ratio
-- (a variable component COUNT, chosen to hit a variance target) produced
-- wildly different ML.DETECT_ANOMALIES results across otherwise-identical
-- retrainings -- TP counts of 3, 235, and 279 (out of 492 real frauds)
-- across three separate `CREATE OR REPLACE MODEL` runs of the EXACT same
-- statement -- even though ML.EVALUATE's total_explained_variance_ratio was
-- bit-for-bit stable (~0.95473) every time. Near-threshold eigenvalues can
-- flip which exact components get retained between runs, which swings
-- per-row reconstruction error dramatically even though the aggregate
-- variance captured looks identical. FIX: use a FIXED num_principal_components
-- instead -- substantially more stable (though not perfectly bit-for-bit)
-- across retrainings, verified with two independent runs both landing in
-- the TP=114-124 range.
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.anomaly_fraud_pca`
OPTIONS(
  model_type = 'PCA',
  num_principal_components = 10,
  scale_features = TRUE
) AS
SELECT * EXCEPT(Class)
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`;

-- Score with the TRUE fraud rate as contamination (an "oracle" choice --
-- in a real scenario you wouldn't know this in advance, but it isolates
-- the method's ceiling performance from the guesswork of picking contamination).
SELECT is_anomaly, Class, COUNT(*) AS n
FROM ML.DETECT_ANOMALIES(
  MODEL `PROJECT_ID.DATASET.anomaly_fraud_pca`,
  STRUCT(0.001727 AS contamination),
  (SELECT * FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`)
)
GROUP BY is_anomaly, Class
ORDER BY is_anomaly DESC, Class;
-- Verified (num_principal_components=10, across independent runs):
-- TP~114-132, precision ~20-24%, recall ~23-27%. Modest but real signal --
-- and far more reproducible than the pca_explained_variance_ratio mode above.


-- =============================================================================
-- Step 2: Unsupervised AUTOENCODER -- same features, a nonlinear method
-- =============================================================================
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.anomaly_fraud_autoencoder`
OPTIONS(
  model_type = 'AUTOENCODER',
  hidden_units = [16, 8, 16],
  activation_fn = 'RELU',
  batch_size = 512,
  max_iterations = 10
) AS
SELECT * EXCEPT(Class)
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`;

SELECT is_anomaly, Class, COUNT(*) AS n
FROM ML.DETECT_ANOMALIES(
  MODEL `PROJECT_ID.DATASET.anomaly_fraud_autoencoder`,
  STRUCT(0.001727 AS contamination),
  (SELECT * FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`)
)
GROUP BY is_anomaly, Class
ORDER BY is_anomaly DESC, Class;
-- Verified: TP~132-145 across runs -- precision ~23-26%, recall ~27-29%.
-- Comparable to PCA's stabilized (num_principal_components) result, not
-- dramatically better -- on this already-decorrelated feature set (V1-V28
-- are themselves PCA outputs from the original data providers), the
-- nonlinear autoencoder doesn't have an obvious edge over well-configured
-- PCA. AUTOENCODER retraining is itself non-deterministic (see
-- models/autoencoder/), same caveat as PCA above.


-- =============================================================================
-- Step 3: Supervised BOOSTED_TREE_CLASSIFIER -- trained WITH the Class label
-- =============================================================================
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.anomaly_fraud_supervised`
OPTIONS(
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['Class'],
  auto_class_weights = TRUE,
  data_split_method = 'AUTO_SPLIT'
) AS
SELECT *
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection`;

SELECT * FROM ML.EVALUATE(MODEL `PROJECT_ID.DATASET.anomaly_fraud_supervised`);
-- Verified (on the automatic held-out eval split): precision 0.271,
-- recall 0.867, roc_auc 0.966. HONEST COMPARISON NOTE: this is evaluated
-- on a held-out split (~15 real fraud cases), while Steps 1-2 scored the
-- FULL dataset (unsupervised methods have no train/test split concern
-- since they never see labels) -- the populations aren't identically
-- sized, but the takeaway is directionally clear and large: recall triples
-- (29% -> 87%) when you have labels to train directly on the exact fraud
-- pattern you're trying to catch.


-- =============================================================================
-- Step 4: Why auto_class_weights = TRUE inflates probabilities (and inline SQL
--         Bayes recalibration + ML.ROC_CURVE / Top-K alert budgets)
-- =============================================================================
-- Under auto_class_weights = TRUE, BigQuery ML reweights training classes to an
-- effective 50/50 prior (logit(0.50) = 0) and preserves those prior odds at
-- ML.PREDICT time. Ranking order is preserved, but raw probabilities are inflated.
-- Restore the training population prior pi_pop in SQL:
--   logit(p_adj) = logit(p_raw) + LN(pi_pop / (1 - pi_pop))
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.anomaly_fraud_holdout`
OPTIONS(
  model_type = 'BOOSTED_TREE_CLASSIFIER',
  input_label_cols = ['Class'],
  auto_class_weights = TRUE,
  xgboost_version = '2.1',
  data_split_method = 'NO_SPLIT'
) AS
SELECT t.*
FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) != 0;

-- Compare raw p_raw vs inline SQL Bayes-recalibrated p_adj on the 20% holdout.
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
    MODEL `PROJECT_ID.DATASET.anomaly_fraud_holdout`,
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
ORDER BY score_type DESC;
-- Verified live on the 57,057-row 20% holdout (111 actual frauds, rate 0.001945):
--   Raw (auto_class_weights = TRUE): mean_p 0.008436, expected_frauds 481.33 (4.3x
--     over-prediction), brier 0.001354, log_loss 0.009828, 0.50 precision 0.6081 /
--     recall 0.8108 / f1 0.6950 (148 alerts, 90 TP).
--   Bayes-recalibrated (inline SQL): mean_p 0.000806, expected_frauds 45.96,
--     brier 0.000902 (-33.4%), log_loss 0.005762 (-41.4%), 0.50 precision 0.9437 /
--     recall 0.6036 / f1 0.7363 (71 alerts, 67 TP).

-- Sweep raw thresholds with ML.ROC_CURVE on the same 20% holdout.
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
  MODEL `PROJECT_ID.DATASET.anomaly_fraud_holdout`,
  (
    SELECT t.*
    FROM `bigquery-public-data.ml_datasets.ulb_fraud_detection` AS t
    WHERE MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(t))), 5) = 0
  ),
  GENERATE_ARRAY(0.50, 0.991, 0.07)
)
ORDER BY threshold;

-- Fixed Top-K alert budgets: rank order is invariant under Bayes shift.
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
    MODEL `PROJECT_ID.DATASET.anomaly_fraud_holdout`,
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
ORDER BY b.frac;
-- Verified live: Top-K rank order is 100% invariant (tp_raw = tp_adj at every
-- budget: Top 0.2% = 114 alerts / 87 TP / precision 0.7632 / recall 0.7838,
-- Top 0.5% = 285 alerts / 94 TP / recall 0.8468, Top 1.0% = 571 alerts / 95 TP /
-- recall 0.8559); ML.ROC_CURVE at raw_threshold 0.99 yields 81 alerts, 76 TP,
-- precision 0.9383, recall 0.6847, f1 0.7917.


-- =============================================================================
-- Cleanup
-- =============================================================================
-- DROP MODEL IF EXISTS `PROJECT_ID.DATASET.anomaly_fraud_pca`;
-- DROP MODEL IF EXISTS `PROJECT_ID.DATASET.anomaly_fraud_autoencoder`;
-- DROP MODEL IF EXISTS `PROJECT_ID.DATASET.anomaly_fraud_supervised`;
-- DROP MODEL IF EXISTS `PROJECT_ID.DATASET.anomaly_fraud_holdout`;
