-- AI.PREDICT — Progressive SQL Examples
-- ======================================
-- Table-valued function that performs regression and classification on
-- structured data using TabFM, Google's pre-trained tabular foundation model.
-- Pass a training input and a prediction input in the same query — there is no
-- CREATE MODEL step, no training job, and no model artifact left behind.
--
-- No connection, no CREATE MODEL, no ObjectRef required.
--
-- Signature: AI.PREDICT(
--              { TABLE TRAINING_TABLE | (TRAINING_QUERY) },
--              { TABLE PREDICTION_TABLE | (PREDICTION_QUERY) }
--              [, label_col => 'LABEL_COL' ]
--              [, model => 'TabFM 1.1' | 'TabFM 1.0' ]
--              [, n_ensembles => INT64 ]
--            )
-- Returns: the prediction input's columns plus
--   predicted_<label>        — regression value, or the predicted class
--   predicted_<label>_probs  — classification only:
--                              ARRAY<STRUCT<label STRING, prob FLOAT64>>
-- Note: the task type follows the label column's type. STRING or BOOL runs
--   classification; INT64, FLOAT64, NUMERIC or BIGNUMERIC runs regression.
--   label_col defaults to 'label'. model defaults to 'TabFM 1.1' (also accepts
--   'TabFM 1.0'). n_ensembles accepts [1, 32] (default 4, TabFM 1.1 only;
--   rejected on 'TabFM 1.0' with: Ensemble is not supported for model TabFM 1.0.).
-- Limits (TabFM 1.1, default since 2026-11-23): up to 80,000 sampled training
--   rows (up from 10,000), at most 128 feature columns (up from 50), and at
--   most 10 classes. Feature and label columns must be STRING, BOOL, INT64,
--   FLOAT64, NUMERIC or BIGNUMERIC. Preview (token billing active 2026-11-17).
--
-- Full reference: ../../RESOURCES.md
-- Official docs: https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-predict
--
-- Companion: AI.EVALUATE's TabFM branch takes the same two inputs and returns
-- accuracy metrics instead of predictions — see ../ai_evaluate/. To score a
-- materialized AI.PREDICT table deterministically with zero extra TabFM calls,
-- use ML.METRICS — see ../../../bigquery-ml/functions/evaluation/.


-- =============================================================================
-- Setup: A deterministic train/test split
-- =============================================================================
-- Every example hashes the whole row with FARM_FINGERPRINT(TO_JSON_STRING(p)),
-- keeping buckets 0-7 for training and 8-9 as holdout. The official examples
-- use RAND() <= 0.8 inside a CTE that is referenced twice; BigQuery does not
-- guarantee a CTE is evaluated once, so a row can land in both splits or in
-- neither. Penguins has no primary key, so the same hash doubles as the row_id
-- used to join predictions back to their actual values.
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
FROM penguins;


-- =============================================================================
-- Example 1: Regression — predict body mass
-- =============================================================================
-- body_mass_g is FLOAT64, so AI.PREDICT runs a regression and returns
-- predicted_body_mass_g. The prediction input drops the label and carries
-- row_id instead: extra columns in the prediction input pass through to the
-- output, which is what makes the join back to the actual values possible.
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
LIMIT 10;


-- =============================================================================
-- Example 2: Binary classification — predict sex and read the probabilities
-- =============================================================================
-- A STRING label switches the task to classification. predicted_sex_probs is
-- ARRAY<STRUCT<label STRING, prob FLOAT64>> — CROSS JOIN UNNEST flattens it to
-- one row per class. sex holds MALE, FEMALE and a literal '.' placeholder plus
-- NULLs, so the label needs cleaning first.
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
LIMIT 10;


-- =============================================================================
-- Example 3: Multi-class — predict species, and the 10-class ceiling
-- =============================================================================
-- A scalar subquery over predicted_species_probs pulls the winning class's
-- probability, keeping one row per prediction. Penguin species is very nearly a
-- pure function of the body measurements, so accuracy lands at or near 1.0 —
-- that is a property of this dataset, not evidence about TabFM's accuracy on
-- yours. Read degenerate metrics as a signal to find a harder test set.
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
JOIN penguins AS h USING (row_id);

-- Classification is capped at 10 distinct label values. The cap is checked when
-- the query runs, not when it is analyzed, so this passes validation and then
-- fails a few seconds in with:
--   The total different label values cannot exceed 10 for classification task.
--   Error in ai.__predict_train expression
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
  label_col => 'flipper_mm');


-- =============================================================================
-- Example 4: label_col defaults to a column named label
-- =============================================================================
-- When the training input already has a column literally named label, omit the
-- argument — the two positional table arguments are all AI.PREDICT needs. The
-- output column follows the label name, so it returns as predicted_label.
-- AI.EVALUATE is stricter: its TabFM branch requires label_col even when the
-- column is named label.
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
LIMIT 10;


-- =============================================================================
-- Example 5: The limits — 128 feature columns (TabFM 1.1), and six allowed types
-- =============================================================================
-- Both limits are enforced while the query is analyzed, so they fail instantly
-- and cost nothing — no model inference runs.
--
-- (a) TabFM 1.1 (2026-11-23) raised the feature limit from 50 to 128 columns.
--     128 features run in ~1s; 129 features fail immediately with:
--       The number of features 129 exceeds the maximum allowed number of
--       features 128.
--     (Verified live 2026-12-01; penguins with 45 extra cols = 51 features now
--      succeeds on TabFM 1.1, whereas padding past 128 triggers the cap.)
WITH wide_129 AS (
  SELECT
    CAST(n AS FLOAT64) AS label,
    -- 129 feature columns (1 over the TabFM 1.1 cap of 128)
    n * 1 AS f_001, n * 2 AS f_002, n * 3 AS f_003
    -- ... (generate 129 columns to trigger the 128-feature analysis error)
  FROM UNNEST(GENERATE_ARRAY(1, 200)) AS n
)
SELECT *
FROM AI.PREDICT(
  (SELECT * FROM wide_129),
  (SELECT * EXCEPT(label) FROM wide_129 LIMIT 5),
  label_col => 'label');

-- (b) Feature and label columns must be STRING, BOOL, INT64, FLOAT64, NUMERIC
--     or BIGNUMERIC. DATE, TIMESTAMP, BYTES, JSON, GEOGRAPHY, ARRAY and STRUCT
--     are rejected (verified 2026-09-01). A DATE feature fails with:
--       Incompatible table schemas for AI.PREDICT: Column(s) with unsupported
--       types: observed_on.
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
  label_col => 'body_mass_g');

-- (c) The workaround: EXTRACT the date into INT64 parts. This is a modeling
--     decision as much as a workaround — year, month and day-of-week are
--     periodic features, while a day offset from a fixed origin is a trend
--     feature. Watch the 128-column budget as you add them.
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
LIMIT 5;


-- =============================================================================
-- Example 6: Sizing, TabFM 1.1 latency, and active token billing
-- =============================================================================
-- Size & Latency (TabFM 1.1, default since 2026-11-23):
--   - Up to 80,000 sampled training rows (up from 10,000 on TabFM 1.0) and
--     128 feature columns (up from 50).
--   - Up to 50x faster: ~1-2s interactive latency on small/medium splits (vs
--     30-95s on TabFM 1.0); verified live 2026-12-01 scoring 15,000 train rows
--     x 60 features in 1.67s, and can score millions of rows in a single job.
--
-- Active Token-Based Pricing (effective 2026-11-17):
--   TabFM bills tokens for model inference plus standard BigQuery compute
--   (slots or bytes processed):
--     input tokens  = (train_rows * columns + predict_rows * (columns - 1)) * n_ensembles
--     output tokens = predict_rows * n_ensembles
--   at $0.05 / 1M input tokens and $0.20 / 1M output tokens. Exact billed
--   tokens appear per job in region-us.INFORMATION_SCHEMA.JOBS.gen_ai_stats
--   under endpoint = 'TabFM-1.1' (or 'TabFM-1.0' when pinned), scaling
--   linearly with n_ensembles (default 4 on TabFM 1.1, 1 on TabFM 1.0).
--
-- AI.EVALUATE does not reuse an AI.PREDICT result: its TabFM branch takes the
-- same two inputs and runs the same inference again, so running both over one
-- split pays TabFM token billing twice. Materialize AI.PREDICT once and score
-- deterministically with ML.METRICS (../../../bigquery-ml/functions/evaluation/).
WITH penguins AS (
  SELECT MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
  FROM `bigquery-public-data.ml_datasets.penguins` AS p
  WHERE body_mass_g IS NOT NULL
),
sizing AS (
  SELECT
    COUNTIF(split_bucket < 8) AS train_rows,
    COUNTIF(split_bucket >= 8) AS predict_rows,
    7 AS columns_referenced  -- 6 feature columns + the label column
  FROM penguins
)
SELECT
  train_rows,
  predict_rows,
  columns_referenced,
  train_rows * columns_referenced + predict_rows * (columns_referenced - 1) AS input_tokens_per_pass,
  predict_rows AS output_tokens_per_pass
FROM sizing;


-- =============================================================================
-- Example 7: Pinning model ('TabFM 1.0' vs 'TabFM 1.1') and tuning n_ensembles
-- =============================================================================
-- model defaults to 'TabFM 1.1' and also accepts 'TabFM 1.0'.
-- n_ensembles accepts [1, 32] (default 4, TabFM 1.1 only) and scales billed
-- tokens linearly (1x / 4x / 8x). Setting n_ensembles on 'TabFM 1.0' fails at
-- analysis time with: Ensemble is not supported for model TabFM 1.0.

-- (a) Pinned TabFM 1.0 (1x tokens, legacy speed and 50-feature / 10k-row limits)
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
    (SELECT * EXCEPT(row_id, split_bucket, body_mass_g), row_id FROM penguins WHERE split_bucket >= 8),
    label_col => 'body_mass_g',
    model => 'TabFM 1.0')
)
SELECT
  ROUND(AVG(ABS(pr.predicted_body_mass_g - h.body_mass_g)), 2) AS mae_g,
  ROUND(SQRT(AVG(POW(pr.predicted_body_mass_g - h.body_mass_g, 2))), 2) AS rmse_g
FROM predictions AS pr
JOIN penguins AS h USING (row_id);

-- (b) Pinned TabFM 1.1 with n_ensembles => 1 (1x tokens — lowest token cost),
--     default n_ensembles => 4 (4x tokens), or n_ensembles => 8 (8x tokens)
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
    (SELECT * EXCEPT(row_id, split_bucket, body_mass_g), row_id FROM penguins WHERE split_bucket >= 8),
    label_col => 'body_mass_g',
    model => 'TabFM 1.1',
    n_ensembles => 1)  -- compare with 4 (default) or 8
)
SELECT
  ROUND(AVG(ABS(pr.predicted_body_mass_g - h.body_mass_g)), 2) AS mae_g,
  ROUND(SQRT(AVG(POW(pr.predicted_body_mass_g - h.body_mass_g, 2))), 2) AS rmse_g
FROM predictions AS pr
JOIN penguins AS h USING (row_id);

-- (c) Unsupported combination: n_ensembles on TabFM 1.0 fails immediately at
--     query analysis time with:
--       Ensemble is not supported for model TabFM 1.0.
--     Commented out so static SQL review (review-sql) stays clean.
-- WITH penguins AS (
--   SELECT
--     p.*,
--     MOD(ABS(FARM_FINGERPRINT(TO_JSON_STRING(p))), 10) AS split_bucket
--   FROM `bigquery-public-data.ml_datasets.penguins` AS p
--   WHERE body_mass_g IS NOT NULL
-- )
-- SELECT predicted_body_mass_g
-- FROM AI.PREDICT(
--   (SELECT * EXCEPT(split_bucket) FROM penguins WHERE split_bucket < 8),
--   (SELECT * EXCEPT(split_bucket, body_mass_g) FROM penguins WHERE split_bucket >= 8),
--   label_col => 'body_mass_g',
--   model => 'TabFM 1.0',
--   n_ensembles => 4);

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
