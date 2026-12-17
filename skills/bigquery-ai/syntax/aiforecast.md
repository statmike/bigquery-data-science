# `AI.FORECAST`

> **Source:** [`bigquery-ai/reference/predictive-ai.md#aiforecast`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md#aiforecast)

- **Description:** Table-valued time series forecasting function. Forecasts a time series using BigQuery ML's built-in TimesFM model without requiring model creation or training.
- **Use cases:** Forecasting future values (e.g., daily bike trips), forecasting multiple independent time series using ID columns (e.g., forecast by user type), generating prediction intervals, comparing historical vs forecasted data.
- [documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast) · [Multivariate single-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-single-time-series-forecasting-tutorial) · [Multivariate multi-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-multi-time-series-forecasting-tutorial) · [BigQuery `GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill)
- **Type:** Table-valued function

**Syntax (univariate -- GA):**
```sql
SELECT *
FROM AI.FORECAST(
  { TABLE TABLE | (QUERY_STATEMENT) },
  data_col => 'DATA_COL',
  timestamp_col => 'TIMESTAMP_COL'
  [, model => 'MODEL']
  [, id_cols => ID_COLS]
  [, { horizon => HORIZON | forecast_end_timestamp => FORECAST_END_TIMESTAMP }]
  [, confidence_level => CONFIDENCE_LEVEL]
  [, output_historical_time_series => OUTPUT_HISTORICAL_TIME_SERIES]
  [, context_window => CONTEXT_WINDOW]
)
```

**Syntax (multivariate -- Preview, TimesFM 3.0 only):**
```sql
SELECT *
FROM AI.FORECAST(
  { TABLE TABLE | (QUERY_STATEMENT) },
  target_cols => [TARGET_COLS],
  timestamp_col => 'TIMESTAMP_COL',
  model => 'TimesFM 3.0'
  [, id_cols => [ID_COLS]]
  [, { horizon => HORIZON | forecast_end_timestamp => FORECAST_END_TIMESTAMP }]
  [, confidence_level => CONFIDENCE_LEVEL]
  [, context_window => CONTEXT_WINDOW]
  [, past_covariate_cols => [PAST_COVARIATE_COLS]]
  [, future_covariate_cols => [FUTURE_COVARIATE_COLS]]
  [, output_historical_time_series => OUTPUT_HISTORICAL_TIME_SERIES]
)
```

`target_cols` replaces `data_col`; the two forms are exclusive. `model => 'TimesFM 3.0'` is mandatory on this form -- omit it, or name another version, and the call fails with the generic `Invalid table-valued function AI.FORECAST`. Both `horizon` and `forecast_end_timestamp` are officially documented on multivariate `AI.FORECAST` (mutually exclusive; valid calculated horizon `[1, 10000]`). Total columns across `target_cols`, `past_covariate_cols`, and `future_covariate_cols` cannot exceed `32`.

**Inputs:**

| Parameter | Type | Required | Default | Range | Description |
|-----------|------|----------|---------|-------|-------------|
| `TABLE` / `QUERY_STATEMENT` | Table/Query | Required | -- | -- | Input data to forecast |
| `data_col` | STRING | Required | -- | -- | Name of the data column. Must be INT64, NUMERIC, BIGNUMERIC, or FLOAT64. |
| `timestamp_col` | STRING | Required | -- | -- | Name of the timestamp column. Must be TIMESTAMP, DATE, or DATETIME. |
| `model` | STRING | Optional | `'TimesFM 2.5'` | -- | `'TimesFM 2.5'` or `'TimesFM 3.0'` (Preview). Required, and must be 3.0, for the multivariate form. |
| `target_cols` | ARRAY\<STRING\> | Multivariate only | -- | -- | One or more data columns to forecast jointly (INT64, NUMERIC, BIGNUMERIC, FLOAT64). Replaces `data_col`. |
| `past_covariate_cols` | ARRAY\<STRING\> | Optional (multivariate) | -- | -- | Numeric columns known only historically (co-forecasted internally by `TimesFM 3.0`, counting toward the `32`-column total limit; `0.000000` max abs diff vs. joint `target_cols` verified live). Must be `NULL` on future rows (or omit future rows when using past-only covariates alone) — non-null values on future rows silently shift the forecast origin forward or error with horizon `0`. |
| `future_covariate_cols` | ARRAY\<STRING\> | Optional (multivariate) | -- | -- | Numeric columns known or externally forecasted for past *and* future (counting toward the `32`-column limit). Supply one row per future timestamp with `target_cols` and `past_covariate_cols` set to `NULL`. Interior horizon `NULL`s are linearly interpolated; trailing `NULL`s or short future rows silently truncate the horizon (with either `horizon` or `forecast_end_timestamp`). Externally forecasted drivers (such as weather) are treated as exact known truth, narrowing `80%` intervals (`-22.1%` mean width measured live). |
| `id_cols` | ARRAY\<STRING\> | Optional | -- | -- | ID columns identifying unique time series. Must be STRING, INT64, ARRAY\<STRING\>, or ARRAY\<INT64\>. |
| `horizon` | INT64 | Optional | 10 | [1, 10000] on both 2.5 and 3.0 | Number of time series data points to forecast. Mutually exclusive with `forecast_end_timestamp`. |
| `forecast_end_timestamp` | TIMESTAMP | Optional | -- | -- | End timestamp for forecasted values (documented on both univariate and multivariate forms). Horizon is calculated from the end timestamp and input frequency. Mutually exclusive with `horizon`. Valid calculated horizon range: `[1, 10000]`. |
| `confidence_level` | FLOAT64 | Optional | 0.95 | [0, 1) | Percentage of future values that fall in the prediction interval |
| `output_historical_time_series` | BOOL | Optional | FALSE | -- | When TRUE, returns input data along with forecasted data |
| `context_window` | INT64 | Optional | Per model, see below | See below | Context window length for the TimesFM model |

**Context Window Supported Values:**

| Model | Supported Context Window Lengths | Default when unspecified |
|-------|----------------------------------|--------------------------|
| TimesFM 2.5 | 64, 128, 256, 512, 1024, 2048, 4096, 8192, 15360 | The smallest power-of-two window covering the input data (up to `15,360`) |
| TimesFM 3.0 | Any integer in `[64, 14336]` | All available historical points up to `14,336` (older points ignored; billed at exact length in `gen_ai_stats`) |

Empirically verified live: `TimesFM 2.5` rejects off-grid values (`96` fails); `TimesFM 3.0` accepts any integer in `[64, 14336]` (on a `100`-day series, `context_window => 90` bills `90` input tokens while omitted, `100`, `128`, and `2048` all bill `100` tokens) and rejects values `< 64` or `> 14,336`.

**Outputs (when `output_historical_time_series = FALSE`):**

| Column | Type | Description |
|--------|------|-------------|
| *id_cols* | (inherited) | Time series identifiers |
| `forecast_timestamp` | TIMESTAMP | Timestamps of the forecasted time series |
| `forecast_value` | FLOAT64 | 50% quantile (median) value of the forecast |
| `confidence_level` | FLOAT64 | The confidence level value |
| `prediction_interval_lower_bound` | FLOAT64 | Lower bound of prediction interval |
| `prediction_interval_upper_bound` | FLOAT64 | Upper bound of prediction interval |
| `ai_forecast_status` | STRING | Empty string (zero-length, not `NULL`) if successful; error string if unsuccessful. This is the *only* one of the three TimesFM status columns that behaves this way -- `ai_evaluate_status` and `ai_detect_anomalies_status` return `NULL` on success. |

**Outputs (when `output_historical_time_series = TRUE`):**

| Column | Type | Description |
|--------|------|-------------|
| *id_cols* | (inherited) | Time series identifiers |
| `time_series_type` | STRING | `'history'` or `'forecast'` |
| `time_series_timestamp` | TIMESTAMP | Timestamps |
| `time_series_data` | FLOAT64 | Historical value or forecast median |
| `confidence_level` | FLOAT64 | The confidence level value |
| `prediction_interval_lower_bound` | FLOAT64 | Lower bound (NULL for historical points) |
| `prediction_interval_upper_bound` | FLOAT64 | Upper bound (NULL for historical points) |
| `ai_forecast_status` | STRING | Status |

**Outputs (multivariate form):** the schema is restructured around the targets.

| Column | Type | Description |
|--------|------|-------------|
| *id_cols* | (inherited) | Time series identifiers |
| *timestamp column* | TIMESTAMP | **Keeps the input column's name** (`date`, not `forecast_timestamp`) |
| *one per target* | STRUCT\<`value` FLOAT64, `prediction_interval_lower_bound` FLOAT64, `prediction_interval_upper_bound` FLOAT64\> | Named after the target column. Bounds are NULL on `history` rows |
| `time_series_type` | STRING | `'forecast'`, or `'history'` when `output_historical_time_series = TRUE` |
| `confidence_level` | FLOAT64 | The confidence level value |
| `ai_forecast_status` | STRING | Empty string on success; error string otherwise |

**Supported models:** TimesFM 2.5 (default), TimesFM 3.0 (Preview). Multivariate forecasting requires TimesFM 3.0.

**Empirically verified `NULL`, gap & covariate behavior (`TimesFM 2.5` & `3.0`):** Treat built-in `NULL` handling as a fail-safe against accidental holes, not as a data-cleaning pipeline. Live BigQuery probes verified identical internal preprocessing on both versions:

| Input pattern | Empirically verified behavior (`TimesFM 2.5` & `3.0`) | Recommended custom SQL prep ([`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill)) |
|---|---|---|
| **Interior `NULL`s / absent dates** | Linearly interpolated (matches manual linear interpolation to 4 decimals: `181.8413` on `2.5`; `181.7360` on `3.0`); `output_historical_time_series => TRUE` still echoes raw `NULL`s. | Use `GAP_FILL(..., 'null')` + `COALESCE(sales, 0)` for zero-demand closures; `'locf'` for piecewise-constant prices; `'linear'` for continuous telemetry. |
| **Leading `NULL`s** *(pre-launch)* | Backward flat-filled (unlike `ARIMA_PLUS`, which trims edge `NULL`s), injecting fake history and consuming `context_window`. | Trim rows before each series' first active date (`WHERE dt >= first_active_date`); warm-start `< 14`-day launches. |
| **Trailing `NULL`s** *(ingestion lag)* | Forward flat-filled into a pre-origin plateau (pulling Day-1 forecast down `-65.3` units on `2.5` and `-64.3` on `3.0`); all-`NULL` series fails with `'The time series data is too short.'`. | Trim trailing `NULL` target rows and align every series to the latest verified cutoff. |
| **Duplicate / `NULL` timestamps** | Duplicate timestamps averaged (`AVG`); `NULL` timestamps dropped (both match clean baseline: `179.8076` on `2.5`, `181.5557` on `3.0`). | Deduplicate and filter `WHERE ts IS NOT NULL` explicitly before forecasting. |
| **Covariate horizon `NULL`s / forecasts** | Trailing `future_covariate_cols` `NULL`s silently truncate horizon (even with `forecast_end_timestamp`: `14d` requested truncated to `4` rows, empty status). Non-null `past_covariate_cols` on future rows shift origin forward or fail with horizon `0`. Forecasted weather in `future_covariate_cols` narrows `80%` intervals by `-22.1%` mean width. | Audit `COUNTIF(col IS NULL)` upfront, mask `past_covariate_cols` to `NULL` after origin, backtest forecasted drivers with as-of-origin vintages, and apply Out-of-Fold (`OOF`) interval calibration. |

**Past-only vs. forecasted covariates (`TimesFM 3.0`):** Use `past_covariate_cols` when a driver is observed only historically (`TimesFM 3.0` co-forecasts it identically to joint `target_cols`, verified at `0.000000` max abs diff). Use `future_covariate_cols` for deterministic calendars (promos, weekends) or externally forecasted drivers (such as weather from a two-stage forecast), keeping in mind that `TimesFM 3.0` treats future covariates as exact known truth.

**Best practices:** Prepare missing values upfront with [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill), `COALESCE`, and edge trimming rather than relying on default interpolation or flat-filling. Set `output_historical_time_series` to TRUE to compare historical values with forecasted values. Minimum 3 data points required. With future covariates, supply one input row per future timestamp with `target_cols` and `past_covariate_cols` set to `NULL` and `future_covariate_cols` populated -- the forecast cannot run past the rows you give it. Launches with fewer than `14` days of observed sales history need a donor warm-start before calling `AI.FORECAST` so `TimesFM` does not extrapolate a single week's seasonal swing into a runaway linear trend. To **backtest a multivariate / covariate-aware `TimesFM 3.0` forecast** (since `AI.EVALUATE` has no covariate arguments), hold out the last `H` dates by masking `IF(date > cutoff, NULL, target)` and `IF(date > cutoff, NULL, past_cov)` while keeping `future_covariate_cols` populated, run `AI.FORECAST`, join forecasts back to the unmasked actuals, and score deterministically via [`ML.METRICS(..., task_type => 'regression')`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/reference/model-free-functions.md#mlmetrics).

**Limitations:** `TimesFM 2.5` max context: `15,360` data points; `TimesFM 3.0` max context: `14,336` data points (`context_window` integer in `[64, 14336]`) and max horizon `10,000` (matching `2.5`). Additional data points beyond the max are ignored. Minimum 3 data points. Covariates require the `target_cols` form (`<= 32` total columns across targets and covariates) -- `data_col` plus a covariate argument is rejected. `AI.EVALUATE` has no multivariate/covariate branch — use `NULL`-masked holdout backtesting with `ML.METRICS` instead.

**Locations:** All supported BigQuery ML locations.

**Provisioned throughput & Pricing:** TimesFM 2.5 bills at BigQuery ML on-demand evaluation/prediction compute rates (`0` tokens in `gen_ai_stats`). **TimesFM 3.0 token-based pricing is active**: each data point counts as one token (`input tokens = S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)`, `output tokens = S * H * (N_target + N_past_cov)`) at **`$0.05` / 1M input tokens** and **`$0.20` / 1M output tokens** plus standard BigQuery compute. Live `INFORMATION_SCHEMA.JOBS.gen_ai_stats.endpoint_stats[]` logs active token usage under `endpoint = 'TimesFM-3.0'` (alongside a `0`-token `'TimesFM 3.0'` row; aggregate across `endpoint_stats` per `job_id` with `WHERE statement_type != 'SCRIPT'`). Because omitting `context_window` passes all available historical points up to `14,336` billed at exact length, passing an explicit integer `context_window` (e.g., `192` or `384`) **lowers input tokens whenever `historical_points > context_window`** (verified live: capping a `352`-day multivariate backtest to `context_window => 192` cuts input tokens `1.80x` from `1,436` to `796`, scaling to `12.60x` at `2,500` points and `72.08x` at `14,336` points).

**BigFrames API:** `bigframes.bigquery.ai.forecast(df, data_col=..., timestamp_col=...)` — Wraps `AI.FORECAST` SQL directly. No model object needed. Supports `id_cols`, `horizon`, `confidence_level`, `context_window`, and `model` parameters. Note: `bigframes.ml.forecasting.ARIMAPlus` is a different model (`ARIMA_PLUS`, not TimesFM).

> **Wrapper skew (`bigframes 2.51.0`):** `bigframes.bigquery.ai.forecast()` still defaults `model: str = "TimesFM 2.0"` — a version the SQL reference page no longer lists — while the SQL function defaults to `'TimesFM 2.5'`. Calling `bbq.ai.forecast()` without `model` therefore runs a different model than the equivalent SQL; `model="TimesFM 2.5"` and `model="TimesFM 3.0"` pass through to the univariate form. The wrapper has no `target_cols` or covariate arguments. Always pass `model` explicitly from BigFrames, and use SQL for the multivariate form.

**Repo examples (tested):** [`workflows/time_series_intelligence/`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/time_series_intelligence) (univariate/multivariate forecasting, anomaly guardrails, key drivers, and executive synthesis), [`workflows/timesfm_backtesting/`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/timesfm_backtesting) (single-query multi-fold rolling-origin backtesting via composite `id_cols => ['series_id', 'fold_id']`, reporting-lag embargoes, lookahead leakage controls, live `TimesFM-3.0` `gen_ai_stats` token metering, Forecast Value Added (FVA) scorecards, and out-of-fold (OOF) prediction-interval calibration), and [`workflows/cold_start_forecasting/`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/cold_start_forecasting) (Syntetos-Boylan Classification (`ADI`/`CV²`) pre-flight routing, semantic donor matching via `AI.EMBED` + `VECTOR_SEARCH`, and `56`-day donor warm-start for `< 14`-day launches cutting `TimesFM 3.0` Weighted Absolute Percentage Error (`WAPE`) from `161.50%` raw 7-day to `6.15%`).

---
