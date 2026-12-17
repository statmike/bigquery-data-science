# `AI.DETECT_ANOMALIES`

> **Source:** [`bigquery-ai/reference/predictive-ai.md#aidetect_anomalies`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/predictive-ai.md#aidetect_anomalies)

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
| `ai_detect_anomalies_status` | STRING | **`NULL` on success** -- not an empty string (verified live 2026-09-02); error string if unsuccessful. Test with `IS NOT NULL`, not `<> ''` -- see the note under [`AI.EVALUATE`](aievaluate.md)'s forecast outputs. |

**Supported models:** TimesFM 2.5 (default), TimesFM 3.0 (Preview).

**Best practices:** Prefer the single-table split (`target_last_n_points => N` or `target_start_timestamp => TIMESTAMP_SUB(...)`) for rolling production monitors to avoid duplicating input scans. Pin `model` explicitly (`'TimesFM 2.5'` or `'TimesFM 3.0'`). **Guardrail — `STDDEV_POP` flatline quarantine (verified live):** A completely flat historical series (e.g., constant `100.0`) does **not** error (`ai_detect_anomalies_status IS NULL`) — on `TimesFM 2.5` its prediction interval silently collapses to `[100.0, 100.0]` (`is_anomaly = FALSE, prob = 0.0`; on `3.0`, `[99.999988, 100.000012]`), so a permanently stuck sensor disappears silently while a newly frozen series trips `prob = 1.0`. Quarantine both permanently flat (`STDDEV_POP(val) = 0`) and recently frozen rolling windows (`STDDEV_POP(val) OVER (PARTITION BY id ORDER BY ts ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) = 0`) in SQL *before* calling `AI.DETECT_ANOMALIES`. **Guardrail — `NULL`s and missing timestamps (empirically verified live on `TimesFM 2.5` & `3.0`):** Trailing history `NULL`s forward flat-fill before the target window and trigger false anomalies (`7` false anomalies on `2.5` at `max_anomaly_prob = 0.9973`; `1` on `3.0` at `0.9645`, vs. `0` on clean, interior-`NULL`, or leading-`NULL` histories). Inside the target window, `NULL` values and omitted rows are **silently dropped** (never flagged — `3` of `7` `NULL` or omitted target rows shrink returned rows from `7` to `4` under both `target_last_n_points => 7` and `target_start_timestamp` with `0` errors), and an all-`NULL` target series vanishes (`0` rows, `0` errors). Pair flatline quarantine with an upfront SQL missingness audit (`COUNTIF(val IS NULL)`) and explicit [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) / `COALESCE` prep.

**Limitations:** **Not reproducible run to run, and pinning `model` does not fix it** -- a minority of runs return a different anomaly set and different baselines even with `model` and `context_window` pinned and the query cache off, the same behavior measured in detail on `AI.EVALUATE`. Materialize the result once rather than re-running the function; see the reproducibility note at the top of this section. Maximum `10,000` target points evaluated per series (`target_last_n_points` in `[1, 10000]` on both `TimesFM 2.5` and `3.0`). Minimum 3 data points required.

**Locations:** All supported BigQuery ML locations.

**Provisioned throughput:** Not specified. Billed at the evaluation, inspection, and prediction rate.

**BigFrames API:** No direct equivalent for TimesFM-based anomaly detection in `bigframes 2.51.0`. Use `%%bigquery` magics or `session.read_gbq_query()` to execute AI.DETECT_ANOMALIES SQL from BigFrames. Note: `bigframes.ml.forecasting.ARIMAPlus.detect_anomalies()` exists but uses ARIMA_PLUS, not TimesFM.

---
