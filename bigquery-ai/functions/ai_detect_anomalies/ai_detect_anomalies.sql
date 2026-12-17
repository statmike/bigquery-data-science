-- AI.DETECT_ANOMALIES — Progressive SQL Examples
-- ================================================
-- Table-valued function that detects anomalies using TimesFM.
-- Forecasts baseline from history, flags deviations in target data.
--
-- Returns: time_series_timestamp, time_series_data, is_anomaly,
--          lower/upper_bound, anomaly_probability, status
--
-- Model version: the default is TimesFM 2.5; 'TimesFM 3.0' (Preview) is the
--   other accepted value. Pin `model` so a future default move cannot shift
--   your numbers -- but pinning does NOT make this function reproducible. A
--   minority of runs return a different result with `model` and
--   `context_window` both pinned and the query cache off; the same behavior is
--   measured in detail on AI.EVALUATE, where 2 of 16 pinned runs moved the
--   reported error by ~32%. Materialize the anomaly table once and read the
--   stored rows rather than re-running the function.
--
-- Full reference: ../../RESOURCES.md
-- Official docs: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-detect-anomalies
-- GAP_FILL reference: https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill
--
-- Limits: target_last_n_points accepts [1, 10000] on both TimesFM 2.5 and 3.0;
-- context_window uses power-of-two [64..15360] on 2.5 and any integer in
-- [64, 14336] on 3.0 (omitted passes all available points up to 14,336 on 3.0).
--
-- Looking for sustained level shifts rather than individual outlying points?
-- See ../../../bigquery-ml/functions/time_series/ -- ML.DETECT_CHANGE_POINTS finds
-- structural change windows with no model and no forecast baseline. A spike
-- that returns to normal is an anomaly, not a change point; a permanent step
-- up in volume is a change point that may never register as an anomaly.


-- =============================================================================
-- Example 1: Basic anomaly detection
-- =============================================================================
SELECT *
FROM AI.DETECT_ANOMALIES(
  TABLE `PROJECT_ID.DATASET.ai_detect_anomalies_history`,
  TABLE `PROJECT_ID.DATASET.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
ORDER BY time_series_timestamp;


-- =============================================================================
-- Example 2: Stricter threshold (only extreme anomalies)
-- =============================================================================
-- anomaly_prob_threshold default is 0.95.
-- Higher = fewer anomalies (only the most extreme); Lower = more anomalies.
SELECT time_series_timestamp, time_series_data, is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  TABLE `PROJECT_ID.DATASET.ai_detect_anomalies_history`,
  TABLE `PROJECT_ID.DATASET.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  anomaly_prob_threshold => 0.99
)
ORDER BY anomaly_prob DESC;


-- =============================================================================
-- Example 3: Only anomalous points
-- =============================================================================
SELECT time_series_timestamp, time_series_data, anomaly_probability
FROM AI.DETECT_ANOMALIES(
  TABLE `PROJECT_ID.DATASET.ai_detect_anomalies_history`,
  TABLE `PROJECT_ID.DATASET.ai_detect_anomalies_target`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
)
WHERE is_anomaly = TRUE
ORDER BY anomaly_probability DESC;


-- =============================================================================
-- Example 4: Single-table syntax — target_last_n_points & target_start_timestamp
-- =============================================================================
-- Pass a single combined table/query and split history vs target inline:
--   - target_last_n_points => N  ([1, 10000] on both TimesFM 2.5 and 3.0)
--   - target_start_timestamp => TIMESTAMP expression (e.g. rolling 7-day window)
WITH combined AS (
  SELECT * FROM `PROJECT_ID.DATASET.ai_detect_anomalies_history`
  UNION ALL
  SELECT * FROM `PROJECT_ID.DATASET.ai_detect_anomalies_target`
)
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM combined),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  target_last_n_points => 14,
  model => 'TimesFM 2.5'
)
ORDER BY time_series_timestamp;

-- Rolling cutoff expression on TimesFM 3.0 (Preview):
WITH combined AS (
  SELECT * FROM `PROJECT_ID.DATASET.ai_detect_anomalies_history`
  UNION ALL
  SELECT * FROM `PROJECT_ID.DATASET.ai_detect_anomalies_target`
)
SELECT
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM combined),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  target_start_timestamp => TIMESTAMP_SUB(TIMESTAMP '2025-01-01 00:00:00 UTC', INTERVAL 14 DAY),
  model => 'TimesFM 3.0'
)
ORDER BY time_series_timestamp;


-- =============================================================================
-- Example 5: Production guardrail — STDDEV_POP flatline quarantine
-- =============================================================================
-- Verified live: a completely flat series (constant 100.0) does NOT error
-- (ai_detect_anomalies_status IS NULL); on TimesFM 2.5 its prediction interval
-- silently collapses to [100.0, 100.0] (is_anomaly = FALSE, prob = 0.0), so a
-- stuck sensor vanishes silently. Quarantine BOTH permanently flat baselines
-- AND recently frozen 7-day windows before calling AI.DETECT_ANOMALIES.
WITH raw_sensors AS (
  SELECT 'healthy' AS sensor_id, TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY) AS ts,
         IF(d = 55, 220.0, 100.0 + 10.0 * SIN(d * 0.9)) AS val
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  UNION ALL
  SELECT 'permanently_flat', TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY), 100.0
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  UNION ALL
  SELECT 'recently_frozen', TIMESTAMP_ADD(TIMESTAMP '2026-01-01', INTERVAL d DAY),
         IF(d >= 53, 100.0, 100.0 + 10.0 * SIN(d * 0.9))
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
),
screened AS (
  SELECT
    *,
    STDDEV_POP(val) OVER (PARTITION BY sensor_id) AS full_std,
    COUNT(*) OVER (
      PARTITION BY sensor_id ORDER BY ts ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS win_cnt,
    STDDEV_POP(val) OVER (
      PARTITION BY sensor_id ORDER BY ts ROWS BETWEEN 6 PRECEDING AND CURRENT ROW
    ) AS rolling_7d_std
  FROM raw_sensors
),
quarantined AS (
  SELECT sensor_id,
         MAX(IF(full_std = 0, 1, 0)) AS is_full_flatline,
         MAX(IF(win_cnt = 7 AND rolling_7d_std = 0, 1, 0)) AS has_frozen_window
  FROM screened
  GROUP BY sensor_id
)
SELECT *
FROM AI.DETECT_ANOMALIES(
  (SELECT sensor_id, ts, val FROM raw_sensors
   WHERE sensor_id IN (SELECT sensor_id FROM quarantined WHERE is_full_flatline = 0 AND has_frozen_window = 0)),
  data_col => 'val',
  timestamp_col => 'ts',
  id_cols => ['sensor_id'],
  target_last_n_points => 7,
  model => 'TimesFM 2.5'
)
ORDER BY sensor_id, time_series_timestamp;


-- =============================================================================
-- Example 6: Production guardrail — NULL/missingness audit + GAP_FILL prep
-- =============================================================================
-- Empirically verified live across TimesFM 2.5 and 3.0:
--   - Trailing history NULLs forward flat-fill the baseline and trigger false
--     anomalies on normal target days.
--   - NULL or omitted target rows are silently dropped (shrinking
--     target_last_n_points output below N), and an all-NULL target series
--     vanishes completely (0 rows returned, 0 error status rows).
-- Pair STDDEV_POP flatline quarantine with a pre-flight missingness check and
-- explicit GAP_FILL + COALESCE preparation before calling AI.DETECT_ANOMALIES.
WITH raw_feeds AS (
  SELECT
    'store_healthy_gap' AS feed_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE WHEN d = 64 THEN 240.0 WHEN d = 30 THEN NULL ELSE 100.0 + d + 12.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) END AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
  WHERE d != 62  -- omitted closed day in target window
  UNION ALL
  SELECT
    'sensor_dead_target' AS feed_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    IF(d >= 60, NULL, 100.0 + d + 12.0 * SIN(d * 2.0 * ACOS(-1) / 7.0)) AS val
  FROM UNNEST(GENERATE_ARRAY(0, 66)) AS d
),
audit AS (
  SELECT
    feed_id,
    7 - COUNTIF(ts >= TIMESTAMP '2025-03-02' AND val IS NOT NULL) AS missing_target_days,
    STDDEV_POP(val) AS full_std
  FROM raw_feeds
  GROUP BY feed_id
),
prepared AS (
  SELECT
    feed_id,
    ts,
    COALESCE(val, 0.0) AS val
  FROM GAP_FILL(
    (SELECT feed_id, ts, val FROM raw_feeds
     WHERE feed_id IN (SELECT feed_id FROM audit WHERE missing_target_days < 7 AND full_std > 0)),
    ts_column => 'ts',
    bucket_width => INTERVAL 1 DAY,
    partitioning_columns => ['feed_id'],
    value_columns => [('val', 'null')]
  )
)
SELECT
  feed_id,
  time_series_timestamp,
  time_series_data,
  is_anomaly,
  ROUND(anomaly_probability, 4) AS anomaly_prob,
  ai_detect_anomalies_status
FROM AI.DETECT_ANOMALIES(
  (SELECT * FROM prepared),
  data_col => 'val',
  timestamp_col => 'ts',
  id_cols => ['feed_id'],
  target_last_n_points => 7,
  model => 'TimesFM 3.0'
)
ORDER BY feed_id, time_series_timestamp;
