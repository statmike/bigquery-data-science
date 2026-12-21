-- AI.EVALUATE — Progressive SQL Examples
-- ========================================
-- Table-valued function with two branches. Given data_col and timestamp_col it
-- evaluates TimesFM forecast accuracy against actual values. Given label_col it
-- evaluates TabFM tabular predictions against ground truth labels, from the same
-- training and prediction relations AI.PREDICT takes.
--
-- No connection, no CREATE MODEL, no endpoint required on either branch.
--
-- Branch selection: data_col + timestamp_col => TimesFM, label_col => TabFM.
--   The two sets are mutually exclusive. label_col is required on the TabFM
--   branch, unlike AI.PREDICT where it defaults to 'label'. A numeric label_col
--   evaluates regression, a STRING or BOOL label_col evaluates classification.
-- TabFM branch syntax (Preview):
--   AI.EVALUATE(
--     { TABLE TRAINING_TABLE | (TRAINING_QUERY) },
--     { TABLE PREDICTION_TABLE | (PREDICTION_QUERY) },
--     label_col => 'LABEL_COL'
--     [, model => 'TabFM 1.1' | 'TabFM 1.0' ]
--     [, n_ensembles => INT64 ]
--   )
--   model defaults to 'TabFM 1.1'; n_ensembles accepts [1, 32] (default 4,
--   TabFM 1.1 only; rejected on 'TabFM 1.0' with:
--   Ensemble is not supported for model TabFM 1.0.).
--
-- Returns (TimesFM): mean_absolute_error, mean_squared_error, root_mean_squared_error,
--          mean_absolute_percentage_error, symmetric_mean_absolute_percentage_error,
--          mean_absolute_scaled_error, ai_evaluate_status
-- Returns (TabFM, numeric label): mean_absolute_error, mean_squared_error,
--          mean_squared_log_error, median_absolute_error, r2_score, explained_variance
-- Returns (TabFM, STRING label): precision, recall, accuracy, f1_score
--          (precision, recall and f1_score macro-averaged across all classes)
-- Returns (TabFM, BOOL label): the same four names, but NOT averaged -- BOOL is
--          scored as binary, so precision, recall and f1_score describe the
--          positive (TRUE) class alone. accuracy is identical under either type.
--          Measured on one imbalanced problem (12 positives of 62): the BOOL
--          label returned precision 0.5217391304347826 and recall 1.0, while the
--          STRING rendering of the identical values returned 0.7608695652173914
--          and 0.89 -- the two-class means. Four isolated runs of each agreed.
--          ML.METRICS follows the same rule; the side-by-side lives in
--          ../../../bigquery-ml/functions/evaluation/evaluation.sql
-- Note: the TabFM branch returns no ai_evaluate_status column and no RMSE.
--
-- TabFM 1.1 limits (default since 2026-11-23): up to 80,000 sampled training
--   rows (up from 10,000), at most 128 feature columns (up from 50), and at
--   most 10 classes. Interactive latency ~1-3s; token billing active 2026-11-17
--   (inspectable per job in INFORMATION_SCHEMA.JOBS.gen_ai_stats under
--   endpoint = 'TabFM-1.1' or 'TabFM-1.0', scaling linearly with n_ensembles).
--
-- Reproducibility: behavior differs by branch.
--   - TimesFM branch: NOT reproducible run to run, and pinning `model` does not
--     fix it. On a deterministic synthetic series with `model` and
--     `context_window` both pinned and the query cache off, 2 of 16 runs
--     returned mean_absolute_error 0.5913808905590097 where the other 14
--     returned 0.8652198481135486 -- a ~32% swing. The majority value is the
--     correct one: it equals MAE computed by hand from AI.FORECAST output over
--     the same history and horizon. AI.FORECAST is steadier with minor spread
--     (10 pinned runs: 2.5 gave 2 vectors differing in the 3rd significant
--     figure; 3.0 gave 2 differing from the 7th). Not explained by context
--     window (every legal value swept), horizon truncation, or version mixing;
--     mechanism unknown. Materialize the metric once, or when a number must be
--     defensible recompute it from AI.FORECAST output with ordinary SQL.
--   - TabFM 1.1 branch: much tighter run-to-run variance than TabFM 1.0 (slight
--     ensemble jitter remains on repeated uncached runs at default n_ensembles = 4)
--     and supports explicit model => 'TabFM 1.1' pinning. Still materialize
--     AI.PREDICT output once and score it with ML.METRICS rather than calling
--     both AI.PREDICT and AI.EVALUATE, to avoid paying TabFM token billing
--     twice and to get reproducible, sliced (segment_by_cols), or custom-cutoff
--     metrics (or compute roc_auc over predicted_<label>_probs).
--
-- Full reference: ../../RESOURCES.md
-- Official docs: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-evaluate
-- GAP_FILL reference: https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill


-- =============================================================================
-- Example 1: Basic evaluation
-- =============================================================================
SELECT *
FROM AI.EVALUATE(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date'
);


-- =============================================================================
-- Example 2: Limited horizon
-- =============================================================================
SELECT *
FROM AI.EVALUATE(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14
);


-- =============================================================================
-- Example 3: Comparing model versions
-- =============================================================================
-- The default is TimesFM 2.5; 'TimesFM 3.0' (Preview) is the other accepted value.
-- TimesFM 2.5
SELECT 'TimesFM 2.5' AS model,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse
FROM AI.EVALUATE(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales', timestamp_col => 'date',
  horizon => 30, model => 'TimesFM 2.5'
);

-- TimesFM 3.0 (Preview): same arguments; horizon [1, 10000], integer context_window [64, 14336]
SELECT 'TimesFM 3.0' AS model,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse
FROM AI.EVALUATE(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales', timestamp_col => 'date',
  horizon => 30, model => 'TimesFM 3.0'
);


-- =============================================================================
-- Example 4: Setting the context window
-- =============================================================================
-- context_window controls how many historical points the model reads.
-- TimesFM 2.5: 64, 128, 256, 512, 1024, 2048, 4096, 8192, 15360 (default: smallest covering window)
-- TimesFM 3.0: any integer in [64, 14336] (omitted passes all available points up to 14,336)
SELECT 64 AS context_window,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse
FROM AI.EVALUATE(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales', timestamp_col => 'date',
  horizon => 30, context_window => 64
)
UNION ALL
SELECT 512 AS context_window,
  ROUND(mean_absolute_error, 2) AS mae,
  ROUND(root_mean_squared_error, 2) AS rmse
FROM AI.EVALUATE(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date < '2024-11-01'),
  (SELECT * FROM `PROJECT_ID.DATASET.ai_evaluate_full` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales', timestamp_col => 'date',
  horizon => 30, context_window => 512
);


-- =============================================================================
-- Example 4b: Handling NULLs in history and actuals before AI.EVALUATE
-- =============================================================================
-- Empirically verified live across TimesFM 2.5 and 3.0:
--   - Trailing NULLs in history forward flat-fill the baseline and inflate MAE
--     by 11x-22x while leaving ai_evaluate_status NULL.
--   - NULL or omitted rows in actuals are silently excluded from MAE/RMSE/MAPE
--     (not interpolated), and an all-NULL actuals series vanishes (0 rows).
-- Trim trailing history NULLs and fill zero-demand closures with GAP_FILL +
-- COALESCE(..., 0.0) before evaluating.
WITH raw_series AS (
  SELECT
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE
      WHEN d BETWEEN 57 AND 59 THEN NULL  -- delayed history tail
      WHEN d = 62 THEN NULL               -- closed store day in actuals
      ELSE 100.0 + 1.0 * d + 15.0 * SIN(d * 2.0 * ACOS(-1) / 7.0)
    END AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
),
hist_raw AS (
  SELECT ts, val FROM raw_series WHERE ts < TIMESTAMP '2025-03-02'
),
hist_trimmed AS (
  SELECT ts, val
  FROM hist_raw
  WHERE ts <= (SELECT MAX(IF(val IS NOT NULL, ts, NULL)) FROM hist_raw)
),
actuals_prepared AS (
  SELECT
    ts,
    COALESCE(val, 0.0) AS val
  FROM GAP_FILL(
    (SELECT ts, val FROM raw_series WHERE ts >= TIMESTAMP '2025-03-02'),
    ts_column => 'ts',
    bucket_width => INTERVAL 1 DAY,
    value_columns => [('val', 'null')]
  )
)
SELECT
  ROUND(mean_absolute_error, 4) AS mae,
  ROUND(root_mean_squared_error, 4) AS rmse,
  ROUND(mean_absolute_percentage_error, 4) AS mape,
  ai_evaluate_status
FROM AI.EVALUATE(
  (SELECT * FROM hist_trimmed),
  (SELECT * FROM actuals_prepared),
  data_col => 'val',
  timestamp_col => 'ts',
  horizon => 7,
  model => 'TimesFM 3.0'
);


-- =============================================================================
-- Example 5: TabFM regression evaluation
-- =============================================================================
-- The TabFM branch: label_col replaces data_col and timestamp_col, and the two
-- positional relations become training data and prediction data — the same pair
-- AI.PREDICT takes. body_mass_g is FLOAT64, so regression is evaluated.
-- The prediction relation must carry the ground truth label column.
-- FARM_FINGERPRINT gives a deterministic split (239 training rows, 94 held out);
-- the RAND() split shown in the docs is not reproducible across runs.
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
);


-- =============================================================================
-- Example 6: TabFM classification evaluation
-- =============================================================================
-- Same relations, same call — only label_col changes. sex is a STRING, so
-- classification is evaluated: precision, recall, accuracy, f1_score.
-- precision, recall and f1_score are macro-averaged across classes; there is no
-- log_loss and no roc_auc, unlike ML.EVALUATE on a trained classification model.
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
);


-- =============================================================================
-- Example 7: TabFM — pinning model ('TabFM 1.0' vs 'TabFM 1.1') and n_ensembles
-- =============================================================================
-- model defaults to 'TabFM 1.1' and also accepts 'TabFM 1.0'.
-- n_ensembles accepts [1, 32] (default 4, TabFM 1.1 only) and scales billed
-- tokens linearly (1x / 4x / 8x) in INFORMATION_SCHEMA.JOBS.gen_ai_stats.
-- Setting n_ensembles on 'TabFM 1.0' fails at analysis time with:
--   Ensemble is not supported for model TabFM 1.0.

-- (a) Pinned TabFM 1.0 (1x tokens, legacy latency and 50-feature / 10k-row limits)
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
  label_col => 'body_mass_g',
  model => 'TabFM 1.0'
);

-- (b) Pinned TabFM 1.1 with n_ensembles => 1 (1x tokens — lowest token cost),
--     default n_ensembles => 4 (4x tokens), or n_ensembles => 8 (8x tokens)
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
  label_col => 'body_mass_g',
  model => 'TabFM 1.1',
  n_ensembles => 1  -- compare with 4 (default) or 8
);

-- (c) Unsupported combination: n_ensembles on TabFM 1.0 fails at analysis time
--     with: Ensemble is not supported for model TabFM 1.0.
--     Commented out so static SQL review (review-sql) stays clean.
-- WITH penguins AS (
--   SELECT
--     species, island, culmen_length_mm, culmen_depth_mm, flipper_length_mm, sex, body_mass_g,
--     IF(ABS(MOD(FARM_FINGERPRINT(FORMAT('%t', t)), 10)) < 7, 'TRAIN', 'TEST') AS split
--   FROM `bigquery-public-data.ml_datasets.penguins` AS t
--   WHERE body_mass_g IS NOT NULL AND sex IN ('MALE', 'FEMALE')
-- )
-- SELECT *
-- FROM AI.EVALUATE(
--   (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TRAIN'),
--   (SELECT * EXCEPT(split) FROM penguins WHERE split = 'TEST'),
--   label_col => 'body_mass_g',
--   model => 'TabFM 1.0',
--   n_ensembles => 4
-- );

-- (d) Inspect billed TabFM tokens and endpoint ('TabFM-1.0' vs 'TabFM-1.1')
--     for recent jobs via INFORMATION_SCHEMA.JOBS.gen_ai_stats
SELECT
  job_id,
  es.endpoint,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS billed_input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS billed_output_tokens
FROM `region-us`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 1 HOUR)
  AND statement_type != 'SCRIPT'
  AND es.endpoint LIKE 'TabFM%'
ORDER BY creation_time DESC
LIMIT 10;
