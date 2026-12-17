-- AI.FORECAST — Progressive SQL Examples
-- ========================================
-- Table-valued function for time series forecasting using TimesFM.
-- No model creation or training required.
--
-- Returns: forecast_timestamp, forecast_value, confidence_level,
--          prediction_interval_lower/upper_bound, ai_forecast_status
--
-- Full reference: ../../RESOURCES.md
-- Official docs: https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast
-- Multivariate tutorials:
--   https://cloud.google.com/bigquery/docs/timesfm-multivariate-single-time-series-forecasting-tutorial
--   https://cloud.google.com/bigquery/docs/timesfm-multivariate-multi-time-series-forecasting-tutorial
-- GAP_FILL reference: https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill
--
-- Univariate forecasting is GA. Multivariate forecasting (target_cols,
-- past/future covariates) and the TimesFM 3.0 model are Preview -- Examples 6-10.
-- Both TimesFM 2.5 and 3.0 accept horizon in [1, 10000]. context_window uses a
-- power-of-two grid [64..15360] on 2.5 and any integer in [64, 14336] on 3.0
-- (omitted passes all available points up to 14,336 on 3.0).
--
-- Need custom holiday effects, hierarchical reconciliation, explainable
-- components (ML.EXPLAIN_FORECAST), or forecast bounds? See
-- ../../../bigquery-ml/models/arima_plus/ (the trainable ARIMA_PLUS model).
-- External regressors are no longer the dividing line: ARIMA_PLUS_XREG
-- and TimesFM 3.0's covariates both take them. AI.FORECAST is the faster,
-- zero-setup alternative; ARIMA_PLUS is the answer once you need that level
-- of control and explanation.
--
-- Want to describe the history rather than predict the future? See
-- ../../../bigquery-ml/functions/time_series/ -- ML.TREND, ML.SEASONALITY and
-- ML.DETECT_CHANGE_POINTS are model-free TVFs for trend, seasonal components
-- and sustained structural change points.


-- =============================================================================
-- Setup: Create sample time series
-- =============================================================================
CREATE OR REPLACE TABLE `PROJECT_ID.DATASET.ai_forecast_sales` AS
WITH dates AS (
  SELECT date FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2024-12-31')) AS date
)
SELECT date,
  GREATEST(0, 1000 + EXTRACT(DAYOFYEAR FROM date) * 2
    + CASE EXTRACT(DAYOFWEEK FROM date)
        WHEN 1 THEN -200 WHEN 7 THEN 300 WHEN 6 THEN 200 ELSE 0
      END
    + CAST(200 * (RAND() - 0.5) AS INT64)
  ) AS daily_sales
FROM dates;


-- =============================================================================
-- Example 1: Basic forecast (default 10 time steps)
-- =============================================================================
SELECT *
FROM AI.FORECAST(
  TABLE `PROJECT_ID.DATASET.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date'
);


-- =============================================================================
-- Example 2: Custom horizon
-- =============================================================================
SELECT *
FROM AI.FORECAST(
  TABLE `PROJECT_ID.DATASET.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 30
);


-- =============================================================================
-- Example 3: Include historical data
-- =============================================================================
SELECT *
FROM AI.FORECAST(
  (SELECT * FROM `PROJECT_ID.DATASET.ai_forecast_sales` WHERE date >= '2024-11-01'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14,
  output_historical_time_series => TRUE
)
ORDER BY time_series_timestamp;


-- =============================================================================
-- Example 4: Confidence level
-- =============================================================================
SELECT *
FROM AI.FORECAST(
  TABLE `PROJECT_ID.DATASET.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14,
  confidence_level => 0.99
);


-- =============================================================================
-- Example 5: Pin the model version
-- =============================================================================
-- The default is TimesFM 2.5; 'TimesFM 3.0' (Preview) is the other accepted
-- value. Pin it whenever the numbers have to be reproducible -- an unpinned
-- call follows the default when it moves.
SELECT *
FROM AI.FORECAST(
  TABLE `PROJECT_ID.DATASET.ai_forecast_sales`,
  data_col => 'daily_sales',
  timestamp_col => 'date',
  horizon => 14,
  model => 'TimesFM 2.5'
);


-- =============================================================================
-- Example 5b: Cap history with context_window (TimesFM 3.0 truncation check)
-- =============================================================================
-- TimesFM 2.5 uses a power-of-two context_window grid up to 15,360.
-- TimesFM 3.0 accepts any integer in [64, 14336] and passes all available
-- historical points up to 14,336 when omitted (metering exact length in
-- INFORMATION_SCHEMA.JOBS.gen_ai_stats under endpoint = 'TimesFM-3.0').
-- Passing context_window => 64 on a 100-day slice truncates history and bills
-- 64 input tokens, whereas context_window => 100, 128, or 2048 matches omitted
-- and bills all 100 points.
SELECT forecast_timestamp, forecast_value
FROM AI.FORECAST(
  (SELECT date, daily_sales FROM `PROJECT_ID.DATASET.ai_forecast_sales`
   WHERE date > '2024-09-22'),
  data_col => 'daily_sales',
  timestamp_col => 'date',
  model => 'TimesFM 3.0',
  horizon => 5,
  context_window => 64
)
ORDER BY forecast_timestamp;


-- =============================================================================
-- Example 6: TimesFM 3.0 (Preview) -- multivariate forecasting with target_cols
-- =============================================================================
-- Two related daily series plus two covariates. History: 2024. Future: 14 days
-- with the targets NULL and the future covariates populated (used in Example 7).
CREATE OR REPLACE TABLE `PROJECT_ID.DATASET.ai_forecast_sales_mv` AS
WITH days AS (
  SELECT date,
    EXTRACT(DAYOFWEEK FROM date) AS dow,
    DATE_DIFF(date, DATE '2024-01-01', DAY) AS t
  FROM UNNEST(GENERATE_DATE_ARRAY('2024-01-01', '2025-01-14')) AS date
)
SELECT
  date,
  IF(date <= '2024-12-31', GREATEST(0,
    1000 + t * 2
    + CASE dow WHEN 1 THEN -200 WHEN 7 THEN 300 WHEN 6 THEN 200 ELSE 0 END
    + IF(MOD(t + 20, 30) < 3, 400, 0)            -- promotion lift
    + CAST(200 * (RAND() - 0.5) AS INT64)), NULL) AS daily_sales,
  IF(date <= '2024-12-31', GREATEST(0,
    5000 + t * 5
    + CASE dow WHEN 1 THEN -800 WHEN 7 THEN 1200 WHEN 6 THEN 800 ELSE 0 END
    + CAST(600 * (RAND() - 0.5) AS INT64)), NULL) AS web_visits,
  IF(MOD(t + 20, 30) < 3, 1, 0) AS promo_flag,   -- known in advance
  IF(dow IN (1, 7), 1, 0) AS is_weekend          -- known in advance
FROM days;

-- target_cols replaces data_col and requires model => 'TimesFM 3.0'.
-- Output: the timestamp column keeps its input name; each target is a
-- STRUCT<value, prediction_interval_lower_bound, prediction_interval_upper_bound>.
SELECT
  date,
  daily_sales.value AS sales_forecast,
  daily_sales.prediction_interval_lower_bound AS sales_lower,
  daily_sales.prediction_interval_upper_bound AS sales_upper,
  web_visits.value AS visits_forecast,
  time_series_type,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT date, daily_sales, web_visits
   FROM `PROJECT_ID.DATASET.ai_forecast_sales_mv`
   WHERE date <= '2024-12-31'),
  target_cols => ['daily_sales', 'web_visits'],
  timestamp_col => 'date',
  model => 'TimesFM 3.0',
  horizon => 7
)
ORDER BY date;


-- =============================================================================
-- Example 7: Past and future covariates (TimesFM 3.0, Preview)
-- =============================================================================
-- past_covariate_cols: known only historically (NULL on the future rows).
-- future_covariate_cols: known for past and future -- supply them on every
-- future row you want forecast. horizon is capped by the future rows present.
SELECT
  date,
  daily_sales.value AS sales_forecast,
  daily_sales.prediction_interval_lower_bound AS lower,
  daily_sales.prediction_interval_upper_bound AS upper
FROM AI.FORECAST(
  TABLE `PROJECT_ID.DATASET.ai_forecast_sales_mv`,
  target_cols => ['daily_sales'],
  timestamp_col => 'date',
  model => 'TimesFM 3.0',
  horizon => 14,
  past_covariate_cols => ['web_visits'],
  future_covariate_cols => ['promo_flag', 'is_weekend']
)
ORDER BY date;


-- =============================================================================
-- Example 8: Multivariate holdout backtesting via ML.METRICS (TimesFM 3.0)
-- =============================================================================
-- AI.EVALUATE has no multivariate/covariate arguments. To backtest a covariate-
-- aware TimesFM 3.0 forecast, hold out the last H days by masking the target to
-- NULL while keeping future_covariate_cols populated, then score deterministically
-- against the true actuals with ML.METRICS(task_type => 'regression').
--
-- TimesFM 3.0 token billing & context_window sizing tip:
--   TimesFM 3.0 uses active token-based pricing ($0.05/1M input, $0.20/1M
--   output, logged in INFORMATION_SCHEMA.JOBS.gen_ai_stats under
--   endpoint = 'TimesFM-3.0'). Omitting context_window passes and bills all
--   available historical points up to 14,336. Pin an explicit context_window
--   (any integer in [64, 14336]) whenever capping a longer history (here 352
--   historical days capped to 192 cuts input tokens ~45%, 1,436 -> 796; on a
--   2,500-point table capping to 192 cuts spend ~12.6x; on a 14,336-point
--   hourly series it cuts spend ~72x). On short series (N <= target window),
--   omitting context_window already bills exact length N.
WITH masked_input AS (
  SELECT
    date,
    IF(date > '2024-12-17', NULL, daily_sales) AS daily_sales,
    IF(date > '2024-12-17', NULL, web_visits) AS web_visits,
    promo_flag,
    is_weekend
  FROM `PROJECT_ID.DATASET.ai_forecast_sales_mv`
  WHERE date <= '2024-12-31'
),
backtest_preds AS (
  SELECT
    DATE(f.date) AS date,
    CAST(a.daily_sales AS FLOAT64) AS actual_sales,
    f.daily_sales.value AS predicted_sales
  FROM AI.FORECAST(
    (SELECT * FROM masked_input),
    target_cols => ['daily_sales'],
    timestamp_col => 'date',
    model => 'TimesFM 3.0',
    horizon => 14,
    context_window => 192,
    past_covariate_cols => ['web_visits'],
    future_covariate_cols => ['promo_flag', 'is_weekend']
  ) AS f
  JOIN `PROJECT_ID.DATASET.ai_forecast_sales_mv` AS a
    ON DATE(f.date) = a.date
  WHERE a.daily_sales IS NOT NULL
)
SELECT *
FROM ML.METRICS(
  (SELECT actual_sales, predicted_sales FROM backtest_preds),
  task_type => 'regression',
  actual_col => 'actual_sales',
  predicted_col => 'predicted_sales'
);


-- =============================================================================
-- Example 9: Custom multi-series SQL preparation with GAP_FILL + edge trimming
-- =============================================================================
-- Empirically verified live: AI.FORECAST linearly interpolates interior NULLs,
-- backward flat-fills leading NULLs, and forward flat-fills trailing NULLs.
-- Treat those defaults as a fail-safe, not a cleaning pipeline. Trim pre-launch
-- leading NULLs and delayed-ingestion trailing NULLs per series, then apply
-- column-specific GAP_FILL rules:
--   - sales:  'null' + COALESCE(sales, 0.0) for zero-demand closure days
--   - price:  'locf' (last observation carried forward)
--   - temp_f: 'linear' (linear interpolation for continuous telemetry)
WITH raw_store_data AS (
  SELECT
    'store_a' AS store_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE WHEN d < 5 OR d = 59 THEN NULL ELSE 200.0 + d * 1.5 END AS sales,
    IF(d < 30, 19.99, 21.99) AS price,
    IF(d = 36, NULL, 60.0 + 8.0 * SIN(d * 0.2)) AS temp_f
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
  WHERE d != 35  -- omitted closed day
  UNION ALL
  SELECT
    'store_b' AS store_id,
    TIMESTAMP_ADD(TIMESTAMP '2025-01-01', INTERVAL d DAY) AS ts,
    CASE WHEN d IN (35, 58, 59) THEN NULL ELSE 350.0 + d * 1.2 END AS sales,
    IF(d < 25, 24.99, 26.99) AS price,
    IF(d = 40, NULL, 55.0 + 6.0 * COS(d * 0.2)) AS temp_f
  FROM UNNEST(GENERATE_ARRAY(0, 59)) AS d
),
bounds AS (
  SELECT
    store_id,
    MIN(IF(sales IS NOT NULL, ts, NULL)) AS first_active_ts,
    MAX(IF(sales IS NOT NULL, ts, NULL)) AS last_reported_ts
  FROM raw_store_data
  GROUP BY store_id
),
trimmed AS (
  SELECT r.store_id, r.ts, r.sales, r.price, r.temp_f
  FROM raw_store_data AS r
  JOIN bounds AS b USING (store_id)
  WHERE r.ts BETWEEN b.first_active_ts AND b.last_reported_ts
),
prepared AS (
  SELECT
    store_id,
    ts,
    COALESCE(sales, 0.0) AS sales,
    price,
    temp_f
  FROM GAP_FILL(
    (SELECT store_id, ts, sales, price, temp_f FROM trimmed),
    ts_column => 'ts',
    bucket_width => INTERVAL 1 DAY,
    partitioning_columns => ['store_id'],
    value_columns => [
      ('sales', 'null'),
      ('price', 'locf'),
      ('temp_f', 'linear')
    ]
  )
)
SELECT
  store_id,
  ts,
  ROUND(sales.value, 2) AS sales_forecast,
  ROUND(sales.prediction_interval_lower_bound, 2) AS lower_bound,
  ROUND(sales.prediction_interval_upper_bound, 2) AS upper_bound,
  ai_forecast_status
FROM AI.FORECAST(
  (SELECT store_id, ts, sales, price, temp_f FROM prepared),
  target_cols => ['sales'],
  timestamp_col => 'ts',
  id_cols => ['store_id'],
  past_covariate_cols => ['price', 'temp_f'],
  horizon => 7,
  model => 'TimesFM 3.0'
)
ORDER BY store_id, ts;


-- =============================================================================
-- Example 10: Two-stage externally forecasted weather covariate (TimesFM 3.0)
-- =============================================================================
-- Stage 1 forecasts the external driver (temp_f) over the horizon (or reads
-- your weather provider's forecast table). Stage 2 supplies historical actuals
-- plus the forecasted temp_f in future_covariate_cols.
-- Empirically verified live: past_covariate_cols is bit-identical to joint
-- target_cols, whereas passing forecasted weather through future_covariate_cols
-- narrows 80% prediction intervals ~20-25% because TimesFM 3.0 treats supplied
-- future covariates as exact truth. Backtest with as-of-origin forecast vintages
-- and apply out-of-fold (OOF) residual calibration in production.
WITH raw AS (
  SELECT
    d,
    DATE_ADD(DATE '2024-07-01', INTERVAL d DAY) AS dt,
    65.0
      + 10.0 * SIN(d * 2.0 * ACOS(-1) / 365.0)
      + 8.0 * ((MOD(ABS(FARM_FINGERPRINT(CAST(d AS STRING))), 1000) / 500.0) - 1.0) AS temp_f,
    10.0 * ((MOD(ABS(FARM_FINGERPRINT(CONCAT('n_', CAST(d AS STRING)))), 1000) / 500.0) - 1.0) AS eps
  FROM UNNEST(GENERATE_ARRAY(0, 179)) AS d
),
hist AS (
  SELECT
    dt,
    100.0 + 0.3 * d + 1.3 * temp_f + 12.0 * SIN(d * 2.0 * ACOS(-1) / 7.0) + eps AS sales,
    temp_f
  FROM raw
),
weather_stage1 AS (
  SELECT
    DATE(forecast_timestamp) AS dt,
    forecast_value AS temp_f
  FROM AI.FORECAST(
    (SELECT dt, temp_f FROM hist),
    data_col => 'temp_f',
    timestamp_col => 'dt',
    horizon => 7,
    model => 'TimesFM 3.0'
  )
),
combined_stage2 AS (
  SELECT dt, sales, temp_f FROM hist
  UNION ALL
  SELECT dt, CAST(NULL AS FLOAT64) AS sales, temp_f FROM weather_stage1
)
SELECT
  DATE(dt) AS dt,
  ROUND(sales.value, 2) AS sales_forecast,
  ROUND(sales.prediction_interval_lower_bound, 2) AS lower_80,
  ROUND(sales.prediction_interval_upper_bound, 2) AS upper_80,
  ROUND(sales.prediction_interval_upper_bound - sales.prediction_interval_lower_bound, 2) AS width_80
FROM AI.FORECAST(
  (SELECT * FROM combined_stage2),
  target_cols => ['sales'],
  timestamp_col => 'dt',
  future_covariate_cols => ['temp_f'],
  horizon => 7,
  confidence_level => 0.80,
  model => 'TimesFM 3.0'
)
ORDER BY dt;
