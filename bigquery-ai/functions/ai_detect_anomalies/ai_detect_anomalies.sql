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
--   - target_last_n_points => N  ([1, 10000] on TimesFM 2.5; [1, 2048] on 3.0)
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
