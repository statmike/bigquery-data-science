![tracker](https://us-central1-vertex-ai-mlops-369716.cloudfunctions.net/pixel-tracking?path=statmike%2Fbigquery-data-science%2Fbigquery-ai%2Freference&file=predictive-ai.md)
<!--- header table --->
<table>
<tr>     
  <td style="text-align: center">
    <a href="https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md">
      <img width="32px" src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/github.svg" alt="GitHub logo">
      <br>View on<br>GitHub
    </a>
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <b>Share On: </b> 
    <a href="https://www.linkedin.com/sharing/share-offsite/?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/linkedin.svg" alt="Linkedin Logo" width="20px"></a> 
    <a href="https://reddit.com/submit?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/reddit.png" alt="Reddit Logo" width="20px"></a> 
    <a href="https://bsky.app/intent/compose?text=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/bluesky.svg" alt="BlueSky Logo" width="20px"></a> 
    <a href="https://x.com/intent/post?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/x.svg" alt="X (Twitter) Logo" width="20px"></a> 
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <b>Connect With Author On: </b> 
    <a href="https://www.linkedin.com/in/statmike"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/linkedin.svg" alt="Linkedin Logo" width="20px"></a>
    <a href="https://github.com/statmike"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/github.svg" alt="GitHub Logo" width="20px"></a> 
    <a href="https://www.youtube.com/@statmike-channel"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/youtube.svg" alt="YouTube Logo" width="20px"></a>
    <a href="https://bsky.app/profile/statmike.bsky.social"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/bluesky.svg" alt="BlueSky Logo" width="20px"></a> 
    <a href="https://x.com/statmike"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/x.svg" alt="X (Twitter) Logo" width="20px"></a>
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/reference/predictive-ai.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/download.svg" alt="Download icon" width="20px"></a> <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/reference/predictive-ai.md">Download File</a> <i>(right-click and "Save As")</i>
  </td>
</tr>
</table><br/><br/>

---
# Predictive AI

> Part of the [BigQuery AI Functions Resources](../RESOURCES.md) · [Project README](../README.md)

These functions make predictions from historical or tabular data using BigQuery ML's built-in foundation models. None of them require creating, training, or managing a model object -- the model is built in.

Two model families sit behind this section:

- **TimesFM** -- a time series foundation model, used by `AI.FORECAST`, `AI.DETECT_ANOMALIES`, and `AI.EVALUATE`. These three share a common parameter pattern (`data_col`, `timestamp_col`, `id_cols`) and the same model versions.
- **TabFM** -- a tabular foundation model, used by `AI.PREDICT` and by `AI.EVALUATE`'s second syntax. TabFM does zero-shot regression and classification by in-context learning: you hand it a training table and a prediction table in the same call, and it never persists a model.

> **Cross-links (owned by `../bigquery-ml/`, not duplicated here):** model-free time-series description --- [`ML.TREND`, `ML.SEASONALITY`, `ML.DETECT_CHANGE_POINTS`](../../bigquery-ml/RESOURCES.md) (**GA** `2026-11-24`), built in [`../bigquery-ml/functions/time_series/`](../../bigquery-ml/functions/time_series/). These need no `CREATE MODEL` *and* no foundation model: they decompose a series into trend and seasonal components and locate sustained structural shifts. Reach for them when the question is *what has this series been doing* rather than *what will it do next*. The trainable statistical alternative to `AI.FORECAST` is [`ARIMA_PLUS`/`ARIMA_PLUS_XREG`](../../bigquery-ml/RESOURCES.md).
>
> **Anomaly vs. change point** --- `AI.DETECT_ANOMALIES` flags individual points that deviate from a TimesFM forecast baseline; `ML.DETECT_CHANGE_POINTS` finds windows where the level shifted *and stayed shifted*, with no model and no baseline. A spike that returns to normal the next day is an anomaly and not a change point; a permanent step up in volume is a change point that may never register as an anomaly. Measured on one shared series: 79 row-level anomalies against 2 change windows, zero overlap.

**Key relationships:**
- `AI.FORECAST` generates future time series values from historical data.
- `AI.DETECT_ANOMALIES` compares target data against a forecast baseline from historical data to identify anomalous points.
- `AI.PREDICT` predicts a label column for unlabeled rows, given a labeled training table. Regression or classification, chosen automatically from the label column's type.
- `AI.EVALUATE` is dual-purpose: it computes forecasting metrics for a TimesFM forecast, **or** regression/classification metrics for a TabFM prediction. Which branch runs is determined by the arguments you pass.

| Attribute | AI.FORECAST | AI.DETECT_ANOMALIES | AI.PREDICT | AI.EVALUATE |
|-----------|-------------|---------------------|------------|-------------|
| **Status** | GA (multivariate forecasting and the TimesFM 3.0 model are Preview) | GA (TimesFM 3.0 option Preview) | Preview | GA (TabFM branch Preview; TimesFM 3.0 option Preview) |
| **Model family** | TimesFM | TimesFM | TabFM | TimesFM or TabFM |
| **Purpose** | Forecast future values | Detect anomalies | Predict a label for unlabeled rows | Evaluate a forecast or a prediction |
| **Input data sources** | 1 (history) | 1 (single-table `target_last_n_points` / `target_start_timestamp`) or 2 (history + target) | 2 (training + prediction) | 2 (history + actuals, or training + prediction) |
| **Supported Models** | TimesFM 2.5 (default), TimesFM 3.0 (Preview; required for multivariate) | TimesFM 2.5 (default), TimesFM 3.0 (Preview) | TabFM 1.1 (default), TabFM 1.0 | TimesFM 2.5 (default), TimesFM 3.0 (Preview); TabFM 1.1 (default), TabFM 1.0 |
| **Default Horizon** | 10 | N/A | N/A | 1024 |
| **Min Data Points** | 3 | 3 | Not specified | 3 |
| **Max Data Points** | 15,360 (2.5) / 14,336 (3.0) | 10,000 target pts (2.5 & 3.0) | 80,000 sampled train rows · 128 features (TabFM 1.1) | Same limits per branch |
| **Context Window** | Yes (`2.5`: power-of-two grid up to `15,360`; `3.0`: any integer `[64, 14336]`, omitted uses all available points up to `14,336`) | Yes (same rule) | N/A | Yes (same rule) |

> **Two model versions, one default -- pin it.** All three TimesFM functions -- `AI.FORECAST`, `AI.EVALUATE` and `AI.DETECT_ANOMALIES` -- default to **TimesFM 2.5** and accept `model => 'TimesFM 3.0'` (Preview). Confirmed live via both values and `INFORMATION_SCHEMA.JOBS.gen_ai_stats.endpoint_stats[].endpoint`: an unpinned call still runs `'TimesFM 2.5'` on all three functions. Pin `model` explicitly so a future default move cannot silently shift accuracy or billing. **TimesFM 3.0 token-based pricing is active** (`$0.05` / 1M input tokens, `$0.20` / 1M output tokens, plus BigQuery compute): live `gen_ai_stats` logs billed tokens under `endpoint = 'TimesFM-3.0'` (alongside a `0`-token `'TimesFM 3.0'` row; sum across `endpoint_stats` per `job_id` with `WHERE statement_type != 'SCRIPT'`). When `context_window` is omitted, `TimesFM 2.5` auto-selects the smallest power-of-two grid bucket `>=` historical length (capped at `15,360`), whereas `TimesFM 3.0` passes **all available historical points up to `14,336`** billed at exact length. Passing an explicit integer `context_window` in `[64, 14336]` lowers `TimesFM 3.0` input tokens whenever `historical_points > context_window`.

> **Pinning `model` does not make `AI.EVALUATE` or `AI.DETECT_ANOMALIES` reproducible.** These two return a different answer on a minority of runs even with `model` **and** `context_window` pinned, the query cache off, and a deterministic input. Measured on a synthetic 335-point series forecast 31 points ahead: 2 of 16 `AI.EVALUATE` runs returned a `mean_absolute_error` of `0.5913808905590097` where the other 14 returned `0.8652198481135486` -- a ~32% swing in the headline metric at roughly 1 in 8. The **majority value is the correct one**: MAE computed by hand from `AI.FORECAST` output over the same history and horizon equals `0.8652198481135486` to the last digit. `AI.DETECT_ANOMALIES` behaves the same way. `AI.FORECAST` is the steadier function but not immune: 10 pinned `TimesFM 2.5` runs on one synthetic series, cache off, returned 2 distinct forecast vectors (9 + 1) differing in the third significant figure; 10 `TimesFM 3.0` runs returned 2 (7 + 3) that differ only from the seventh significant figure -- floating-point noise rather than a different answer. Not explained by the context window (every legal value was swept), by horizon truncation, or by version mixing -- it occurs on every version tested. The mechanism is not known and is not guessed at here.
>
> **What to do about it.** Treat any `AI.EVALUATE` or `AI.DETECT_ANOMALIES` metric as a *draw*, not a value. Materialize the result once and read the stored table rather than re-running the function, exactly as with `AI.PREDICT`. When a number has to be defensible, recompute it from `AI.FORECAST` output with ordinary SQL -- that path is deterministic and it is how the correct value above was established. If you must re-run, run several times and take the mode rather than the last answer.
>
> **How this was measured, and why it matters for your own testing.** The BigQuery **query cache** hides this entirely: re-running identical SQL returns the cached first result, so an unstable function looks perfectly stable, and changing only the `SELECT` list creates a *different* cache entry, so two "identical" comparison loops can disagree for reasons that have nothing to do with the model. Putting several variants in one `UNION ALL` is equally misleading -- three TimesFM variants in one query returned three distinct values where isolated jobs showed two of them bit-identical. For any determinism or default-version question: **one variant per job, `--nouse_cache` on every job**, collect a value set over ~10 runs and compare *sets* rather than single draws, and cross-check the answer against a function that is deterministic.

---

## `AI.FORECAST`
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

**Best practices:** Prepare missing values upfront with [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill), `COALESCE`, and edge trimming rather than relying on default interpolation or flat-filling. Set `output_historical_time_series` to TRUE to compare historical values with forecasted values. Minimum 3 data points required. With future covariates, supply one input row per future timestamp with `target_cols` and `past_covariate_cols` set to `NULL` and `future_covariate_cols` populated -- the forecast cannot run past the rows you give it. Launches with fewer than `14` days of observed sales history need a donor warm-start before calling `AI.FORECAST` so `TimesFM` does not extrapolate a single week's seasonal swing into a runaway linear trend. To **backtest a multivariate / covariate-aware `TimesFM 3.0` forecast** (since `AI.EVALUATE` has no covariate arguments), hold out the last `H` dates by masking `IF(date > cutoff, NULL, target)` and `IF(date > cutoff, NULL, past_cov)` while keeping `future_covariate_cols` populated, run `AI.FORECAST`, join forecasts back to the unmasked actuals, and score deterministically via [`ML.METRICS(..., task_type => 'regression')`](../../bigquery-ml/reference/model-free-functions.md#mlmetrics).

**Limitations:** `TimesFM 2.5` max context: `15,360` data points; `TimesFM 3.0` max context: `14,336` data points (`context_window` integer in `[64, 14336]`) and max horizon `10,000` (matching `2.5`). Additional data points beyond the max are ignored. Minimum 3 data points. Covariates require the `target_cols` form (`<= 32` total columns across targets and covariates) -- `data_col` plus a covariate argument is rejected. `AI.EVALUATE` has no multivariate/covariate branch — use `NULL`-masked holdout backtesting with `ML.METRICS` instead.

**Locations:** All supported BigQuery ML locations.

**Provisioned throughput & Pricing:** TimesFM 2.5 bills at BigQuery ML on-demand evaluation/prediction compute rates (`0` tokens in `gen_ai_stats`). **TimesFM 3.0 token-based pricing is active**: each data point counts as one token (`input tokens = S * (L * (N_target + N_past_cov) + (L + H) * N_fut_cov)`, `output tokens = S * H * (N_target + N_past_cov)`) at **`$0.05` / 1M input tokens** and **`$0.20` / 1M output tokens** plus standard BigQuery compute. Live `INFORMATION_SCHEMA.JOBS.gen_ai_stats.endpoint_stats[]` logs active token usage under `endpoint = 'TimesFM-3.0'` (alongside a `0`-token `'TimesFM 3.0'` row; aggregate across `endpoint_stats` per `job_id` with `WHERE statement_type != 'SCRIPT'`). Because omitting `context_window` passes all available historical points up to `14,336` billed at exact length, passing an explicit integer `context_window` (e.g., `192` or `384`) **lowers input tokens whenever `historical_points > context_window`** (verified live: capping a `352`-day multivariate backtest to `context_window => 192` cuts input tokens `1.80x` from `1,436` to `796`, scaling to `12.60x` at `2,500` points and `72.08x` at `14,336` points).

**BigFrames API:** `bigframes.bigquery.ai.forecast(df, data_col=..., timestamp_col=...)` — Wraps `AI.FORECAST` SQL directly. No model object needed. Supports `id_cols`, `horizon`, `confidence_level`, `context_window`, and `model` parameters. Note: `bigframes.ml.forecasting.ARIMAPlus` is a different model (`ARIMA_PLUS`, not TimesFM).

> **Wrapper skew (`bigframes 2.51.0`):** `bigframes.bigquery.ai.forecast()` still defaults `model: str = "TimesFM 2.0"` — a version the SQL reference page no longer lists — while the SQL function defaults to `'TimesFM 2.5'`. Calling `bbq.ai.forecast()` without `model` therefore runs a different model than the equivalent SQL; `model="TimesFM 2.5"` and `model="TimesFM 3.0"` pass through to the univariate form. The wrapper has no `target_cols` or covariate arguments. Always pass `model` explicitly from BigFrames, and use SQL for the multivariate form.

**Repo examples (tested):** [`workflows/time_series_intelligence/`](../workflows/time_series_intelligence/) (univariate/multivariate forecasting, anomaly guardrails, key drivers, and executive synthesis), [`workflows/timesfm_backtesting/`](../workflows/timesfm_backtesting/) (single-query multi-fold rolling-origin backtesting via composite `id_cols => ['series_id', 'fold_id']`, reporting-lag embargoes, lookahead leakage controls, live `TimesFM-3.0` `gen_ai_stats` token metering, Forecast Value Added (FVA) scorecards, and out-of-fold (OOF) prediction-interval calibration), and [`workflows/cold_start_forecasting/`](../workflows/cold_start_forecasting/) (Syntetos-Boylan Classification (`ADI`/`CV²`) pre-flight routing, semantic donor matching via `AI.EMBED` + `VECTOR_SEARCH`, and `56`-day donor warm-start for `< 14`-day launches cutting `TimesFM 3.0` Weighted Absolute Percentage Error (`WAPE`) from `161.50%` raw 7-day to `6.15%`).

---

## `AI.DETECT_ANOMALIES`
- **Description:** Table-valued function that detects anomalies in time series data using BigQuery ML's built-in TimesFM model. Forecasts expected values from historical data, then compares target data against those forecasts to identify anomalous data points.
- **Use cases:** Detecting anomalous spikes or drops in time series (e.g., sales, bike trips), detecting anomalies across multiple time series simultaneously, computing anomaly probability.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-detect-anomalies)
- **Type:** Table-valued function -- GA

**Syntax (two-table or single-table split):**
```sql
SELECT *
FROM AI.DETECT_ANOMALIES(
  { TABLE HISTORY_TABLE | (HISTORY_QUERY_STATEMENT) },
  [ { TABLE TARGET_TABLE | (TARGET_QUERY_STATEMENT) }, ]
  data_col => 'DATA_COL',
  timestamp_col => 'TIMESTAMP_COL'
  [, target_last_n_points => TARGET_LAST_N_POINTS]
  [, target_start_timestamp => TARGET_START_TIMESTAMP]
  [, model => 'MODEL']
  [, id_cols => ID_COLS]
  [, anomaly_prob_threshold => ANOMALY_PROB_THRESHOLD]
  [, context_window => CONTEXT_WINDOW]
)
```

**Inputs:**

| Parameter | Type | Required | Default | Range | Description |
|-----------|------|----------|---------|-------|-------------|
| `HISTORY_TABLE` / `HISTORY_QUERY_STATEMENT` | Table/Query | Required | -- | -- | Historical data used to generate a forecast baseline (or the combined table when omitting `TARGET_TABLE` and passing `target_last_n_points` or `target_start_timestamp`). |
| `TARGET_TABLE` / `TARGET_QUERY_STATEMENT` | Table/Query | Optional | -- | -- | Data in which to detect anomalies. Schema must match historical data. Omit for single-table mode (mutually exclusive with `target_last_n_points` / `target_start_timestamp`). |
| `data_col` | STRING | Required | -- | -- | Data column name. Must be INT64, NUMERIC, BIGNUMERIC, or FLOAT64. |
| `timestamp_col` | STRING | Required | -- | -- | Timestamp column name. Must be TIMESTAMP, DATE, or DATETIME. |
| `target_last_n_points` | INT64 | Single-table only | -- | `[1, 10000]` (2.5 & 3.0) | Evaluates the most recent `N` points per series as target and uses all prior points as history. Mutually exclusive with `TARGET_TABLE` and `target_start_timestamp`. |
| `target_start_timestamp` | TIMESTAMP / expression | Single-table only | -- | -- | Cutoff timestamp (supports rolling expressions like `TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)`): points `< cutoff` are history, points `>= cutoff` are target. Mutually exclusive with `TARGET_TABLE` and `target_last_n_points`. |
| `model` | STRING | Optional | `'TimesFM 2.5'` | -- | `'TimesFM 2.5'` or `'TimesFM 3.0'` (Preview). |
| `id_cols` | ARRAY\<STRING\> | Optional | -- | -- | ID columns identifying unique time series |
| `anomaly_prob_threshold` | FLOAT64 | Optional | 0.95 | [0, 1) | Threshold for anomaly detection. A target value is anomalous if its anomaly probability exceeds this threshold. |
| `context_window` | INT64 | Optional | Auto-selected | See AI.FORECAST | Context window length for the TimesFM model. Same supported values as AI.FORECAST per model version. |

**Outputs:**

| Column | Type | Description |
|--------|------|-------------|
| *id_cols* | (inherited) | Time series identifiers |
| `time_series_timestamp` | STRING | Timestamp column |
| `time_series_data` | FLOAT64 | Data column value |
| `is_anomaly` | BOOL | Whether the value is an anomaly |
| `lower_bound` | FLOAT64 | Lower bound of prediction |
| `upper_bound` | FLOAT64 | Upper bound of prediction |
| `anomaly_probability` | FLOAT64 | Probability that the value is an anomaly |
| `ai_detect_anomalies_status` | STRING | **`NULL` on success** -- not an empty string (verified live 2026-09-02); error string if unsuccessful. Test with `IS NOT NULL`, not `<> ''` -- see the note under [`AI.EVALUATE`](#aievaluate)'s forecast outputs. |

**Supported models:** TimesFM 2.5 (default), TimesFM 3.0 (Preview).

**Best practices:** Prefer the single-table split (`target_last_n_points => N` or `target_start_timestamp => TIMESTAMP_SUB(...)`) for rolling production monitors to avoid duplicating input scans. Pin `model` explicitly (`'TimesFM 2.5'` or `'TimesFM 3.0'`). **Guardrail — `STDDEV_POP` flatline quarantine (verified live):** A completely flat historical series (e.g., constant `100.0`) does **not** error (`ai_detect_anomalies_status IS NULL`) — on `TimesFM 2.5` its prediction interval silently collapses to `[100.0, 100.0]` (`is_anomaly = FALSE, prob = 0.0`; on `3.0`, `[99.999988, 100.000012]`), so a permanently stuck sensor disappears silently while a newly frozen series trips `prob = 1.0`. Quarantine both permanently flat (`STDDEV_POP(val) = 0`) and recently frozen rolling windows (`STDDEV_POP(val) OVER (PARTITION BY id ORDER BY ts ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) = 0`) in SQL *before* calling `AI.DETECT_ANOMALIES`. **Guardrail — `NULL`s and missing timestamps (empirically verified live on `TimesFM 2.5` & `3.0`):** Trailing history `NULL`s forward flat-fill before the target window and trigger false anomalies (`7` false anomalies on `2.5` at `max_anomaly_prob = 0.9973`; `1` on `3.0` at `0.9645`, vs. `0` on clean, interior-`NULL`, or leading-`NULL` histories). Inside the target window, `NULL` values and omitted rows are **silently dropped** (never flagged — `3` of `7` `NULL` or omitted target rows shrink returned rows from `7` to `4` under both `target_last_n_points => 7` and `target_start_timestamp` with `0` errors), and an all-`NULL` target series vanishes (`0` rows, `0` errors). Pair flatline quarantine with an upfront SQL missingness audit (`COUNTIF(val IS NULL)`) and explicit [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) / `COALESCE` prep.

**Limitations:** **Not reproducible run to run, and pinning `model` does not fix it** -- a minority of runs return a different anomaly set and different baselines even with `model` and `context_window` pinned and the query cache off, the same behavior measured in detail on `AI.EVALUATE`. Materialize the result once rather than re-running the function; see the reproducibility note at the top of this section. Maximum `10,000` target points evaluated per series (`target_last_n_points` in `[1, 10000]` on both `TimesFM 2.5` and `3.0`). Minimum 3 data points required.

**Locations:** All supported BigQuery ML locations.

**Provisioned throughput:** Not specified. Billed at the evaluation, inspection, and prediction rate.

**BigFrames API:** No direct equivalent for TimesFM-based anomaly detection in `bigframes 2.51.0`. Use `%%bigquery` magics or `session.read_gbq_query()` to execute AI.DETECT_ANOMALIES SQL from BigFrames. Note: `bigframes.ml.forecasting.ARIMAPlus.detect_anomalies()` exists but uses ARIMA_PLUS, not TimesFM.

---

## `AI.PREDICT`
- **Description:** (Preview) Table-valued function that performs zero-shot regression and classification on structured data using TabFM, Google's pre-trained tabular foundation model. You pass a labeled training table and an unlabeled prediction table in a single call; the model learns in context. There is no `CREATE MODEL`, no training job, no connection, no endpoint, and no persisted model object.
- **Use cases:** Predicting a numeric or categorical column without building a model, filling in missing structured attributes, quick baselines before investing in a trained model, prediction inside an analytics pipeline where a model artifact would be overhead.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-predict)
- **Type:** Table-valued function (TVF) -- Preview

**Syntax:**
```sql
AI.PREDICT(
  { TABLE TRAINING_TABLE | (TRAINING_QUERY) },
  { TABLE PREDICTION_TABLE | (PREDICTION_QUERY) }
  [, label_col => 'LABEL_COL' ]
  [, model => 'MODEL' ]
  [, n_ensembles => N_ENSEMBLES ]
)
```

**Inputs:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `TRAINING_TABLE` / `TRAINING_QUERY` | Table/Query | Required | -- | Labeled training data. Must contain the label column; **every other column is treated as a feature**. |
| `PREDICTION_TABLE` / `PREDICTION_QUERY` | Table/Query | Required | -- | Rows to predict. Must contain all training feature columns; extra columns are allowed. |
| `label_col` | Named arg, STRING | Optional | `'label'` | Name of the label column in the training data. A column literally named `label` needs no argument. |
| `model` | Named arg, STRING | Optional | `'TabFM 1.1'` | `'TabFM 1.1'` (default) or `'TabFM 1.0'`. Pin explicitly to guard against future default changes. |
| `n_ensembles` | Named arg, INT64 | Optional | `4` | Ensemble passes in `[1, 32]`; supported on **`TabFM 1.1` only** (`'TabFM 1.0'` errors with `Ensemble is not supported for model TabFM 1.0.`). Scales `gen_ai_stats` input and output tokens linearly (`1x` at `1`, `4x` default, `8x` at `8`). |

Feature and label columns must be `STRING`, `BOOL`, `INT64`, `FLOAT64`, `NUMERIC`, or `BIGNUMERIC`. `DATE`, `TIMESTAMP`, `BYTES`, `JSON`, `GEOGRAPHY`, `ARRAY`, and `STRUCT` are rejected -- `EXTRACT` date parts into integers first.

**Task selection is implicit and type-driven.** There is no `task_type` argument:

| Label column type | Task | Added output columns |
|---|---|---|
| `INT64`, `FLOAT64`, `NUMERIC`, `BIGNUMERIC` | Regression | `predicted_<label>` (same type as the label) |
| `BOOL`, `STRING` | Classification | `predicted_<label>`, plus `predicted_<label>_probs` as `ARRAY<STRUCT<label STRING, prob FLOAT64>>` |

> **Cast your label.** A categorical encoded as INT64 (0/1, or a 1–5 rating) is silently treated as *regression* and you get fractional predictions with no probabilities. Cast it to `STRING` or `BOOL` to get classification. This consequence follows from the documented rule but is not itself documented.

The `label` subfield of `predicted_<label>_probs` is typed `STRING` even when the label column is `BOOL`. Array element ordering is not documented.

**Outputs:** The prediction input's columns plus the predicted column(s) above.

> **Doc bug.** The reference page states that AI.PREDICT "returns the columns from the training table or query result". Both of Google's own worked examples contradict this -- the returned rows are the *prediction* rows. Trust the behavior, not the sentence.

**Supported models:** **TabFM 1.1** (default, Preview) and **TabFM 1.0**, selectable via `model => 'TabFM 1.1'` or `'TabFM 1.0'` (logged in `gen_ai_stats` as `endpoint = 'TabFM-1.1'` / `'TabFM-1.0'`). `n_ensembles` (`[1, 32]`, default `4`) is supported on TabFM 1.1 only.

**Best practices:** Pin `model => 'TabFM 1.1'` explicitly to guard against future default changes, and tune `n_ensembles` (`[1, 32]`, default `4`) to trade linear token cost against accuracy (`n_ensembles => 1` cuts token spend 4x for fast exploration). Keep the feature set within the `128`-column hard limit (expanded from `50` in TabFM 1.1), and split train/predict deterministically (e.g., `FARM_FINGERPRINT`). To evaluate TabFM without paying for a second token-billed inference pass, materialize `AI.PREDICT` output once to a table and score the persisted predictions with model-free [`ML.METRICS`](../../bigquery-ml/reference/model-free-functions.md#mlmetrics) (overall, per slice via `segment_by_cols`, or at custom probability thresholds). Use `AI.PREDICT` as a zero-DDL baseline: if a trained `CREATE MODEL` beats it materially, the training cost is justified; if not, you have saved a model lifecycle.

**Limitations (re-verified on TabFM 1.1, `2026-12-01`):**
- **Small run-to-run ensemble drift can still occur on TabFM 1.1:** Whereas TabFM 1.0 drifted ~1% across uncached calls, TabFM 1.1 is much tighter (`0/64` rows moved on `2026-12-01`; re-measured `2026-12-06` at default `n_ensembles = 4`, `59/64` rows differed by mean `2.4 g`, max `10.0 g` on `4,121 g` average — ~0.06%). Pin `model => 'TabFM 1.1'` and **materialize results once before scoring with [`ML.METRICS`](../../bigquery-ml/reference/model-free-functions.md#mlmetrics)** to avoid both ensemble jitter and paying TabFM token billing twice via `AI.EVALUATE`.
- **`128` feature columns** maximum (expanded from `50` in TabFM 1.1 on `2026-11-23`; verified live `2026-12-01`: `128` features run in `1.06s`, `129` fails at query analysis time with *The number of features 129 exceeds the maximum allowed number of features 128.*).
- **`10` classification categories** maximum (documented; checked at runtime).
- **`80,000` sampled training rows** maximum (expanded from the old `10,000`-row OOM ceiling in TabFM 1.1 on `2026-11-23`; verified live `2026-12-01` running `15,000` training rows × `60` features in **`1.67s`**). Can score millions of prediction rows in a single BigQuery job.
- **Interactive ~1–2s latency (up to 50× faster than TabFM 1.0):** Measured live `2026-12-01`: `0.97s`–`1.43s` on penguins (down from `30–95s` on TabFM 1.0), and `1.67s` on `15,000 × 60` `AI.EVALUATE`.
- Concurrency, timeouts, and internal NULL imputation remain undocumented; `AI.PREDICT` does not appear in the standard BigQuery quotas table.

**Locations:** Available in all supported BigQuery ML locations (non-remote models), plus the US and EU multi-regions.

**Pricing (active since `2026-11-17`):** TabFM token-based billing is **active** (effective `2026-11-17`) alongside standard BigQuery compute (slots or bytes processed) for non-inference parts of the query:

```
Input tokens  = (train_rows * columns + predict_rows * (columns - 1)) * n_ensembles
Output tokens = predict_rows * n_ensembles
```

at **`$0.05` / 1M input tokens** and **`$0.20` / 1M output tokens**. Exact billed tokens are directly observable per job in `region-us.INFORMATION_SCHEMA.JOBS.gen_ai_stats.endpoint_stats[]` under **`endpoint = 'TabFM-1.1'`** or **`'TabFM-1.0'`**. On TabFM 1.1, `n_ensembles` defaults to **`4`** and is configurable in **`[1, 32]`**, scaling both input and output tokens linearly (`1x` at `n_ensembles => 1`, `4x` default, `8x` at `8` — e.g., on 250 train × 7 cols + 30 predict × 6 cols = `1,930` single-pass input tokens, default `n_ensembles => 4` logs `7,720` prompt tokens and `120` candidate tokens).

> **A `COUNT(*)` over `AI.PREDICT` still prunes inference.** Re-verified live on TabFM 1.1 (`2026-12-01`): `SELECT COUNT(*) FROM AI.PREDICT(...)` returned in **`0.54s`** without invoking inference (the planner prunes model execution when no `predicted_*` column is referenced). Always project a `predicted_*` column when smoke-testing limits or verifying execution.

**Provisioned throughput:** Not specified.

**BigFrames API:** `bigframes.bigquery.ai.predict(training_df, prediction_df, *, label_col='label')` (in `bigframes 2.51.0`, returning a BigFrames `DataFrame` with `predicted_<label>` and classification probability columns). The wrapper only exposes `label_col` — neither `model` nor `n_ensembles` is exposed yet; use `%%bigquery` or `session.read_gbq_query()` when setting them.

**Repo examples (tested):** [`workflows/tabular_prediction/`](../workflows/tabular_prediction/) (zero-shot `TabFM 1.1` vs. trained `LINEAR_REG` and `BOOSTED_TREE_REGRESSOR` on identical `FARM_FINGERPRINT` splits), [`workflows/rare_fraud_detection/`](../workflows/rare_fraud_detection/) (stratified context sampling, inline SQL Bayes prior-odds recalibration, and live `n_ensembles` vs. `gen_ai_stats` cost sweep), and [`bigquery-ml/workflows/two_stage_fraud_cascade/`](../../bigquery-ml/workflows/two_stage_fraud_cascade/) (Stage-1 `BOOSTED_TREE_CLASSIFIER` clearing `98%` of out-of-time traffic before routing the `Top 2%` grey zone to `AI.PREDICT` `TabFM 1.1`, cutting live token spend `25.6x` while reaching `PR-AUC = 0.7899`).

---

## `AI.EVALUATE`
- **Description:** Dual-purpose table-valued function. Given history and actuals it evaluates a **TimesFM forecast** (MAE, MSE, RMSE, MAPE, sMAPE, MASE). Given training and prediction inputs plus a `label_col` it evaluates a **TabFM prediction** (regression or classification metrics). Which branch runs is selected entirely by which arguments you pass.
- **Use cases:** Evaluating forecast accuracy, benchmarking model configurations, comparing forecast quality across multiple time series, scoring AI.PREDICT output against a held-out set.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-evaluate)
- **Type:** Table-valued function -- GA (the TabFM branch is Preview)

**Branch selection:**

| You pass | Branch | Model |
|---|---|---|
| `data_col` + `timestamp_col` | Forecast evaluation | TimesFM |
| `label_col` | Prediction evaluation | TabFM |

**Syntax (TimesFM -- forecast evaluation):**
```sql
SELECT *
FROM AI.EVALUATE(
  { TABLE HISTORY_TABLE | (HISTORY_QUERY_STATEMENT) },
  { TABLE ACTUAL_TABLE | (ACTUAL_QUERY_STATEMENT) },
  data_col => 'DATA_COL',
  timestamp_col => 'TIMESTAMP_COL'
  [, model => 'MODEL']
  [, id_cols => ID_COLS]
  [, horizon => HORIZON]
  [, context_window => CONTEXT_WINDOW]
)
```

**Syntax (TabFM -- prediction evaluation, Preview):**
```sql
SELECT *
FROM AI.EVALUATE(
  { TABLE TRAINING_TABLE | (TRAINING_QUERY) },
  { TABLE PREDICTION_TABLE | (PREDICTION_QUERY) },
  label_col => 'LABEL_COL'
  [, model => 'MODEL']
  [, n_ensembles => N_ENSEMBLES]
)
```

**Inputs -- TimesFM:**

| Parameter | Type | Required | Default | Range | Description |
|-----------|------|----------|---------|-------|-------------|
| `HISTORY_TABLE` / `HISTORY_QUERY_STATEMENT` | Table/Query | Required | -- | -- | Historical time series data used to generate a forecast |
| `ACTUAL_TABLE` / `ACTUAL_QUERY_STATEMENT` | Table/Query | Required | -- | -- | Actual time series data to evaluate the forecast against |
| `data_col` | STRING | Required | -- | -- | Data column name. Must be INT64, NUMERIC, BIGNUMERIC, or FLOAT64. |
| `timestamp_col` | STRING | Required | -- | -- | Timestamp column name. Must be TIMESTAMP, DATE, or DATETIME. |
| `model` | STRING | Optional | `'TimesFM 2.5'` | -- | `'TimesFM 2.5'` or `'TimesFM 3.0'` (Preview). |
| `id_cols` | ARRAY\<STRING\> | Optional | -- | -- | ID columns identifying unique time series |
| `horizon` | INT64 | Optional | 1024 | [1, 10000] on both 2.5 and 3.0 | Number of forecasted time points to evaluate |
| `context_window` | INT64 | Optional | Auto-selected | See AI.FORECAST | Context window length for the TimesFM model. Same supported values as AI.FORECAST per model version. |

**Inputs -- TabFM:**

| Parameter | Type | Required | Default | Description |
|-----------|------|----------|---------|-------------|
| `TRAINING_TABLE` / `TRAINING_QUERY` | Table/Query | Required | -- | Labeled training data. Every column other than the label is a feature. |
| `PREDICTION_TABLE` / `PREDICTION_QUERY` | Table/Query | Required | -- | Labeled evaluation data. Must contain all training feature columns. |
| `label_col` | STRING | **Required** | none | Label column name. **Unlike AI.PREDICT, this has no default** -- AI.PREDICT falls back to `'label'`, AI.EVALUATE does not. A `STRING`/`BOOL` label evaluates classification; a numeric label evaluates regression. |
| `model` | STRING | Optional | `'TabFM 1.1'` | `'TabFM 1.1'` (default) or `'TabFM 1.0'`. Pin explicitly to guard against future default changes. |
| `n_ensembles` | INT64 | Optional | `4` | Ensemble passes in `[1, 32]`; supported on **`TabFM 1.1` only** (`'TabFM 1.0'` errors with `Ensemble is not supported for model TabFM 1.0.`). Scales `gen_ai_stats` input and output tokens linearly. |

The TabFM branch accepts no `horizon`, `id_cols`, `context_window`, `data_col`, or `timestamp_col`.

**Outputs -- TimesFM:**

| Column | Type | Description |
|--------|------|-------------|
| *id_cols* | (inherited) | Time series identifiers |
| `mean_absolute_error` | FLOAT64 | MAE for the time series |
| `mean_squared_error` | FLOAT64 | MSE for the time series |
| `root_mean_squared_error` | FLOAT64 | RMSE for the time series |
| `mean_absolute_percentage_error` | FLOAT64 | MAPE for the time series |
| `symmetric_mean_absolute_percentage_error` | FLOAT64 | sMAPE for the time series |
| `mean_absolute_scaled_error` | FLOAT64 | MASE for the time series |
| `ai_evaluate_status` | STRING | **`NULL` on success** -- not an empty string; error string if unsuccessful. A common value is `The time series data is too short.` |

> **Test this column with `IS NOT NULL`, not `<> ''`.** The three TimesFM status columns are *not* consistent with each other, verified live 2026-09-02: `ai_evaluate_status` and `ai_detect_anomalies_status` come back **`NULL`** on success (`IS NULL` is `true`, `LENGTH` is `NULL`), while `ai_forecast_status` comes back as a genuine **zero-length empty string** (`IS NULL` is `false`, `LENGTH` is `0`). So on AI.EVALUATE and AI.DETECT_ANOMALIES, `WHERE ai_evaluate_status = ''` matches nothing at all, and `WHERE ai_evaluate_status <> ''` silently drops **every successful row** -- three-valued logic makes the `NULL` comparison unknown, not true. Select failures with `IS NOT NULL` and successes with `IS NULL`. Only AI.FORECAST's column behaves the way the empty-string wording suggests.

**Outputs -- TabFM regression** (6 columns; no `ai_evaluate_status`, no id passthrough):

| Column | Type | Description |
|--------|------|-------------|
| `mean_absolute_error` | FLOAT64 | MAE for the data |
| `mean_squared_error` | FLOAT64 | MSE for the data |
| `mean_squared_log_error` | FLOAT64 | Mean squared logarithmic error |
| `median_absolute_error` | FLOAT64 | Median absolute error |
| `r2_score` | FLOAT64 | Coefficient of determination |
| `explained_variance` | FLOAT64 | Explained variance |

**Outputs -- TabFM classification** (4 columns):

| Column | Type | Description |
|--------|------|-------------|
| `precision` | FLOAT64 | Precision -- macro-averaged across classes for a `STRING` label, the positive (`TRUE`) class alone for a `BOOL` label |
| `recall` | FLOAT64 | Recall -- same rule as `precision` |
| `accuracy` | FLOAT64 | Accuracy of the prediction; identical under either label type |
| `f1_score` | FLOAT64 | F1 -- same rule as `precision`. When macro-averaged it is the mean of the per-class F1s, not the F1 of the macro precision and recall |

> **GOTCHA -- the label column's TYPE decides which convention you get, and it is not announced anywhere in the output.** A `BOOL` `label_col` is scored as **binary**: `precision`, `recall` and `f1_score` describe the positive (`TRUE`) class only. The `STRING` rendering of the identical values is scored as **multiclass and macro-averaged**, even with exactly two classes. `accuracy` is the same either way. Measured on one imbalanced problem (12 positives of 62 rows, TabFM confusion matrix TP 12 / FP 11 / FN 0 / TN 39): the `BOOL` label returned precision `0.5217391304347826` and recall `1.0`, the `STRING` label returned `0.7608695652173914` and `0.89` -- the two-class means. Four isolated runs of each agreed. On balanced data the two nearly coincide, which is how this hides until the classes are lopsided. **This is a BigQuery-wide convention, not an `AI.EVALUATE` behavior** -- `ML.METRICS` follows the identical rule, measured side by side in [`bigquery-ml/functions/evaluation/`](../../bigquery-ml/functions/evaluation/).

> Note what is **missing** relative to `ML.EVALUATE` on a trained classification model: TabFM's `AI.EVALUATE` returns no `log_loss`, no `roc_auc`, and no confusion matrix — and it runs a fresh TabFM inference pass rather than scoring your persisted predictions. Materialize `AI.PREDICT` output once (keeping `predicted_<label>_probs`) and pass that table to model-free [`ML.METRICS`](../../bigquery-ml/reference/model-free-functions.md#mlmetrics) to compute deterministic `precision`, `recall`, `accuracy`, and `f1_score` (or the 6 regression metrics, plus sliced `segment_by_cols` evaluations or custom-cutoff `BOOL` evaluations) at zero additional TabFM token cost; `log_loss`, `roc_auc`, and confusion matrices require a trained BQML model (`ML.EVALUATE` / `ML.CONFUSION_MATRIX` / `ML.ROC_CURVE`) or custom SQL aggregations over `predicted_<label>_probs`.

**Supported models:** TimesFM 2.5 (default), TimesFM 3.0 (Preview) on the forecast branch -- univariate only; there is no `target_cols` argument. TabFM 1.1 (default) and TabFM 1.0 on the prediction branch via `model => 'TabFM 1.1'` or `'TabFM 1.0'` (`n_ensembles` in `[1, 32]`, default `4`, supported on TabFM 1.1 only).

**Best practices:** For forecasting, split data into historical (for forecasting) and actual (for comparison) portions using date-based filtering, and use `id_cols` to evaluate across multiple time series. **Guardrail — `NULL`s in history and actuals (empirically verified live on `TimesFM 2.5` & `3.0`):** Trailing history `NULL`s forward flat-fill a plateau before the cutoff and inflate Mean Absolute Error (`MAE`) `12.9x` on `2.5` (`1.1043` to `14.2055`) and `16.5x` on `3.0` (`0.5327` to `8.7962`) with `ai_evaluate_status IS NULL`. Inside `actuals`, `NULL` values and omitted rows are **silently excluded** before scoring (matching hand-dropped actuals to 4 decimals: `7.0528` `MAE` on `2.5`, `6.8269` on `3.0`, never interpolated), and an all-`NULL` actuals series vanishes (`0` rows). Trim trailing history `NULL`s and apply `COALESCE(..., 0)` for zero-demand closure days before evaluating. For prediction, pass `AI.EVALUATE` the same training/holdout split, `model`, and `n_ensembles` you passed `AI.PREDICT` — or materialize `AI.PREDICT` once and score with `ML.METRICS` to avoid paying TabFM token billing twice.

**Limitations:** **Reproducibility differs by branch.** On the **TimesFM branch**, results are not reproducible run to run, and pinning `model` does not fix it -- a minority of runs (~1 in 8, measured at 2 of 16 with `model` and `context_window` both pinned and the query cache off) return a materially different metric, a ~32% swing in `mean_absolute_error` in the measured case. The majority value is the correct one, verified by recomputing MAE from `AI.FORECAST` output; see the reproducibility note at the top of this section for the full measurement and workaround. Minimum 3 data points required on the forecast branch. Default horizon is 1,024 (unlike `AI.FORECAST`, which defaults to 10; valid range `[1, 10000]` on both `2.5` and `3.0`). TimesFM silently ignores data points beyond the max context (`15,360` for `2.5`, `14,336` for `3.0`). On the **TabFM branch**, small run-to-run ensemble drift can still occur on TabFM 1.1 (~0.06%, e.g. mean `2.4 g` on `4,121 g` at default `n_ensembles = 4`), so pin `model => 'TabFM 1.1'` and materialize `AI.PREDICT` output once before scoring with [`ML.METRICS`](../../bigquery-ml/reference/model-free-functions.md#mlmetrics) to avoid both drift and paying active TabFM token billing twice (or when computing sliced metrics or custom thresholds). `AI.PREDICT`'s TabFM 1.1 caps -- **128 feature columns**, **80,000 sampled training rows**, **10 classification categories**, and `n_ensembles` in `[1, 32]` on TabFM 1.1 only -- apply to the same model, though the `AI.EVALUATE` page has no Limitations section and does not restate them.

**Locations:** All supported BigQuery ML locations.

**Provisioned throughput & Pricing:** Not specified. TimesFM 2.5 bills at the BigQuery ML evaluation/prediction compute rate, while TimesFM 3.0 token-based pricing is active (`$0.05` / 1M input, `$0.20` / 1M output, logged in `gen_ai_stats` under `endpoint = 'TimesFM-3.0'`). The TabFM branch incurs active TabFM token billing (`$0.05` / 1M input, `$0.20` / 1M output, scaling linearly with `n_ensembles` in `[1, 32]`, default `4`, on TabFM 1.1; logged in `gen_ai_stats` as `endpoint = 'TabFM-1.1'` / `'TabFM-1.0'`).

**BigFrames API:** `bigframes.bigquery.ai.evaluate(...)` (in `bigframes 2.51.0` for TimesFM and TabFM evaluation; `bigframes.ml.forecasting.ARIMAPlus.evaluate()` evaluates `ARIMA_PLUS`, not TimesFM). In TabFM mode (`label_col` set), the wrapper only forwards `label_col` — it does not forward `model` or expose `n_ensembles`, so use `%%bigquery` or `session.read_gbq_query()` when setting them.

**Repo examples (tested):** [`workflows/time_series_intelligence/`](../workflows/time_series_intelligence/) (TimesFM forecast evaluation), [`workflows/timesfm_backtesting/`](../workflows/timesfm_backtesting/) (contrasting single-origin `AI.EVALUATE` with `ai_evaluate_status IS NULL` on success against multi-fold `AI.FORECAST` rolling-origin backtesting for prediction intervals and covariates), [`workflows/tabular_prediction/`](../workflows/tabular_prediction/), [`workflows/rare_fraud_detection/`](../workflows/rare_fraud_detection/) (comparing `AI.EVALUATE` against materialized `AI.PREDICT` scored with `ML.METRICS`), and [`bigquery-ml/workflows/two_stage_fraud_cascade/`](../../bigquery-ml/workflows/two_stage_fraud_cascade/) (materializing `AI.PREDICT` once and scoring with `ML.METRICS` to avoid paying TabFM token billing twice).
