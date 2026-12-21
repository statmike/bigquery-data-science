# Predictive AI in BigQuery AI Functions

Contents: [Options](#options) · [Choosing among them](#choosing-among-them) · [Gotchas verified in this repo](#gotchas-verified-in-this-repo) · [Canonical snippets](#canonical-snippets) · [Go deeper](#go-deeper)

Zero-training prediction from two pre-trained foundation models: **TimesFM** for time series (`AI.FORECAST`, `AI.DETECT_ANOMALIES`, and the forecast branch of `AI.EVALUATE`) and **TabFM** for tabular rows (`AI.PREDICT`, and the tabular branch of `AI.EVALUATE`). Neither requires `CREATE MODEL`, a connection, an endpoint, or any persisted model object. TimesFM comes in 2.5 (default) and 3.0 (Preview, adding multivariate forecasting with covariates); TabFM comes in 1.1 (default) and 1.0, both selectable via `model =>`.


## Options

| Function | What it does | Use this when |
|----------|---------------|----------------|
| `AI.FORECAST` | Zero-training time series forecasting on TimesFM. Returns forecasted values, confidence intervals, and optionally the historical series alongside the forecast. With `model => 'TimesFM 3.0'` (Preview): several targets at once via `target_cols`, plus `past_covariate_cols` / `future_covariate_cols`. | You want a quick forecast of future values with no `CREATE MODEL` step, no connection, no training — including one that uses related series or a known future calendar. |
| `AI.DETECT_ANOMALIES` | Builds a TimesFM forecast baseline from historical data and compares target points against it to flag anomalies with probability scores — supports both **two-table** (`history`, `target`) and **single-table** (`target_last_n_points` / `target_start_timestamp`) syntax (GA). | You want to flag outliers/anomalies in a series (or across many series via `id_cols`) against expected behavior. Always quarantine constant/flatline series first (`STDDEV_POP`). |
| `AI.PREDICT` | Zero-shot regression **or** classification on tabular rows using **TabFM 1.1** (default: up to `80,000` sampled training rows, `128` features, `10` classes, `~1-2s` latency, `n_ensembles` in `[1, 32]`) or **TabFM 1.0** via `model =>`. Learns in-context at query time; nothing is fitted or stored. | You want a prediction on structured rows immediately, with no training step — a baseline, a one-off, or a gap-fill on a column. |
| `AI.EVALUATE` | **Two distinct branches.** Forecast branch: generates a TimesFM forecast from history and scores it against actuals (MAE, MSE, RMSE, MAPE, sMAPE, MASE). Tabular branch: scores an `AI.PREDICT`-shaped call by passing `label_col` (plus optional `model` and `n_ensembles`). | You want to score a forecast, benchmark context-window or ensemble configurations, or measure TabFM accuracy on held-out rows. |

## Choosing among them

- **"I want a quick forecast with no model training"** → `AI.FORECAST`. Real limits vs. BigQuery ML's `ARIMA_PLUS`: no custom holiday effects, no hierarchical reconciliation, no `ML.EXPLAIN_FORECAST`-style decomposition, and no direct control over forecast bounds beyond `confidence_level`. External regressors are **no longer** on that list — `TimesFM 3.0`'s `past_covariate_cols` / `future_covariate_cols` cover them (Preview; `horizon` up to `10,000`, integer `context_window` in `[64, 14336]`, `<= 32` total columns), so the `ARIMA_PLUS_XREG` vs. `AI.FORECAST` call is now about explainability, holidays, and GA status rather than whether covariates or long horizons are possible. It's a fixed-architecture foundation model, not a trainable per-series statistical model.
- **"I want to flag outliers/anomalies in a series"** → `AI.DETECT_ANOMALIES`. Supports both the classic **two-table** form (`history_table`, `target_table`) and the **single-table** shorthand (`target_last_n_points => N` or `target_start_timestamp => TIMESTAMP '...'` / expression; note `target_last_n_points` and `target_start_timestamp` are mutually exclusive). Always run a pre-flight `STDDEV_POP` flatline quarantine (both full baseline and rolling 7-point window with `win_cnt = 7`) before scoring — a constant series collapses its prediction interval to `[100.0, 100.0]` with zero error so any delta fires `is_anomaly = TRUE`.
- **"I want to know where the series *changed*, not which points are odd"** → neither of the above. `ML.DETECT_CHANGE_POINTS` (sibling `bigquery-ml` skill, **GA** `2026-11-24`) finds windows where the level shifted *and stayed shifted*, with no model and no forecast baseline; `ML.TREND`/`ML.SEASONALITY` (**GA** `2026-11-24`) decompose the series the same way. A spike that returns to normal the next day is an anomaly and not a change point; a permanent step up in volume is a change point that may never register as an anomaly. Measured on one shared series: 79 row-level `AI.DETECT_ANOMALIES` hits against 2 change windows, **zero overlap** — orthogonal detectors, not two sensitivities of one. Caveat before recommending it: all three of those TVFs gap-fill each series to its own span first, so on a series with a data outage the interpolation manufactures the structural break they then report. Profile the gaps first.
- **"I want to predict a column on structured rows"** → `AI.PREDICT`. Task type is inferred from the label column's **type**, not from a parameter (see gotchas — this is the single easiest thing to get wrong).
- **"I want to score how good a prediction was"** → `AI.EVALUATE`, but pick the right branch. Passing forecast-shaped and tabular-shaped arguments together fails.
- **When to reach for `../../bigquery-ml/` instead:** you need training-time control, scheduled retraining, interpretable coefficients, or a model artifact you can version and serve. `ARIMA_PLUS` is BQML's trainable alternative to `AI.FORECAST`; `LINEAR_REG`/`LOGISTIC_REG`/`BOOSTED_TREE_*` are the trainable alternatives to `AI.PREDICT`.

## Gotchas verified in this repo

### TimesFM (forecasting)

- **Two model versions, one default — pin it (live `TimesFM-3.0` token metering verified in `gen_ai_stats`).** All three TimesFM functions default to `TimesFM 2.5` and accept `model => 'TimesFM 3.0'` (Preview). Pin `model` explicitly so a silent default shift never alters accuracy or billing; multivariate `AI.FORECAST` requires `model => 'TimesFM 3.0'` or fails with a generic `Invalid table-valued function AI.FORECAST` error. Active **TimesFM 3.0** token metering (`$0.05/1M` input, `$0.20/1M` output + BigQuery compute) logs billed tokens in `INFORMATION_SCHEMA.JOBS.gen_ai_stats.endpoint_stats[]` under `endpoint = 'TimesFM-3.0'` (alongside a `0`-token `'TimesFM 3.0'` row; sum across `endpoint_stats` per `job_id` with `WHERE statement_type != 'SCRIPT'`). Because omitting `context_window` passes all available historical points up to `14,336` billed at exact length, passing an explicit integer `context_window` in `[64, 14336]` lowers input tokens whenever `context_window < historical_points` (verified live: `1.80x` fewer input tokens capping a `352`-day multivariate series to `192`, scaling to `12.60x` at `2,500` points and `72.08x` at `14,336` points).
- **Empirically verified `NULL` handling & custom SQL `GAP_FILL` prep across all three TimesFM functions (`AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.EVALUATE`).** Treat built-in `NULL` handling as a fail-safe, not a data-cleaning pipeline. On both `TimesFM 2.5` and `3.0`, interior history `NULL`s are linearly interpolated (`AVG` on duplicate timestamps; `NULL` timestamps dropped), while **leading and trailing history `NULL`s are backward/forward flat-filled** (contrasting with `ARIMA_PLUS`, which trims edge `NULL`s; `output_historical_time_series => TRUE` still echoes raw `NULL`s). Trailing history `NULL`s pulled Day-1 forecasts down `-65.3` units (`2.5`) / `-64.3` (`3.0`), flagged `7` false anomalies on `2.5` (`max_anomaly_prob = 0.9973`) and `1` on `3.0` (`0.9645`), and inflated `AI.EVALUATE` Mean Absolute Error (`MAE`) `12.9x` on `2.5` (`1.1043 -> 14.2055`) and `16.5x` on `3.0` (`0.5327 -> 8.7962`) with `ai_evaluate_status IS NULL`. Inside `AI.DETECT_ANOMALIES` targets and `AI.EVALUATE` actuals, `NULL`s and omitted rows are **silently dropped** (shrinking `target_last_n_points => 7` to `4` rows when `3` are missing), and an all-`NULL` target or actuals series vanishes (`0` rows, `0` errors). Audit `COUNTIF(val IS NULL)` upfront, trim leading/trailing `NULL`s, and prepare each column by business meaning with [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) (`'null'` + `COALESCE(sales, 0)` for store closures, `'locf'` for prices, `'linear'` for telemetry).
- **Three-way covariate mental model & externally forecasted weather covariates (`TimesFM 3.0`).** Choose the argument by when a driver is known (`<= 32` total columns across `target_cols`, `past_covariate_cols`, and `future_covariate_cols`): place **past-only** drivers in `past_covariate_cols` (co-forecasted internally by `TimesFM 3.0`, verified at `0.000000` max abs diff vs. joint `target_cols`; **mask `past_covariate_cols` to `NULL` on future rows** or non-null rows silently shift the forecast origin forward / error with horizon `0`); place **known-future** calendars in `future_covariate_cols`; and pass **externally forecasted** drivers (such as weather from a two-stage forecast) in `future_covariate_cols`. Because `TimesFM 3.0` treats `future_covariate_cols` as exact known truth, forecasted weather narrowed native `80%` prediction intervals by `-22.1%` mean width live (`23.09 -> 18.26` Day 1; `24.21 -> 18.65` Day 7) — backtest with historical as-of-origin forecast vintages and apply Out-of-Fold (`OOF`) interval calibration.
- **`AI.EVALUATE` does not score prediction intervals or covariates — use single-query composite `id_cols` on `AI.FORECAST` for multi-fold rolling-origin backtesting.** Because `AI.EVALUATE` scores a single univariate holdout split without intervals or `target_cols`, fan out all `(series_id, fold_id)` origins in one `AI.FORECAST` query by passing `id_cols => ['series_id', 'fold_id']` (masking holdout targets to `NULL` for `TimesFM 3.0` while keeping known `future_covariate_cols` populated). Verified live across `8` stores × `4` folds × `14` days (`448` rows) in [`narrative/timesfm_backtesting.md`](../narrative/timesfm_backtesting.md), honest `TimesFM 3.0` reaches `6.48%` Weighted Absolute Percentage Error (WAPE) and `+5.69` Forecast Value Added (FVA) points over seasonal naive (`12.17%`), while out-of-fold (OOF) calibration on holiday-clean inner folds trims holdout Winkler score `4.4%` (`177.35 -> 169.52`).
- **Syntetos-Boylan Classification (`SBC`) pre-flight routing & mandatory donor warm-start for `< 14`-day launches (`cold_start_forecasting.md`).** Classify every series in SQL with Average Demand Interval (`ADI`) and Squared Coefficient of Variation (`CV²`) while quarantining `STDDEV_POP = 0` flatlines and `< 14`-day launches before calling `AI.FORECAST`. Passing raw 7-day launch history directly into `AI.FORECAST(..., model => 'TimesFM 3.0')` mistakes a single week's seasonal swing for a linear trend (`161.50%` `WAPE`, `-312.45` minimum forecast), whereas matching top-3 mature donors via `AI.EMBED(..., model => 'embeddinggemma-300m')` and `VECTOR_SEARCH` cuts `TimesFM 3.0` `WAPE` to `6.15%` (with `80%` prediction intervals) and SQL Empirical-Bayes scaling reaches `5.08%` `WAPE` at zero AI forecast tokens.
- **Silent flatline interval collapse on `AI.DETECT_ANOMALIES` (verified live `2026-12-01`):** On a constant/stuck sensor series (`STDDEV_POP = 0`), `AI.DETECT_ANOMALIES` collapses its prediction bounds to `[100.0, 100.0]` (`upper == lower`) with zero error so any non-zero shift trips `is_anomaly = TRUE`. Quarantine stuck series upfront using both full-history `STDDEV_POP` and rolling 7-point `STDDEV_POP` paired with `win_cnt = 7` (`COUNT(*) OVER (... ROWS BETWEEN 6 PRECEDING AND CURRENT ROW)`) so row 0 (`1` row) is not falsely flagged.
- **Pinning is not the same as reproducibility, and for two of the three functions it does not deliver it.** `AI.EVALUATE` and `AI.DETECT_ANOMALIES` return a different answer on a minority of runs even with `model` **and** `context_window` both pinned and the query cache off. Measured on a deterministic synthetic series: 2 of 16 `AI.EVALUATE` runs returned `mean_absolute_error` `0.5913808905590097` where the other 14 returned `0.8652198481135486` — a ~32% swing, roughly 1 in 8. The **majority value is the correct one**: it equals MAE computed by hand from `AI.FORECAST` output over the same history and horizon. `AI.FORECAST` is steadier but not bit-stable: 10 pinned `TimesFM 2.5` runs gave 2 distinct vectors (9 + 1) differing in the third significant figure, 10 `TimesFM 3.0` runs gave 2 (7 + 3) differing only from the seventh. Not explained by the context window (every legal value swept), horizon truncation, or version mixing — it occurs on every version tested. **The mechanism is unknown; do not offer one.** Advise materializing the metric once and reading the stored table rather than re-running the function, and recomputing from `AI.FORECAST` output with ordinary SQL when a number has to be defensible.
- **When testing any of this yourself, the query cache will lie to you.** Re-running identical SQL returns the cached first result, so an unstable function looks perfectly stable; changing only the `SELECT` list creates a different cache entry, so two "identical" loops can disagree for reasons unrelated to the model. Several variants in one `UNION ALL` mislead the same way — three TimesFM variants in one query returned three distinct values where isolated jobs showed two of them bit-identical. Run **one variant per job with `--nouse_cache`**, compare *value sets* over ~10 runs rather than single draws, and cross-check against a function that is deterministic.
- **BigFrames lags the SQL surface on `AI.FORECAST`.** `bigframes.bigquery.ai.forecast()` (verified in `bigframes 2.51.0`) still hardcodes `model="TimesFM 2.0"` — a version the SQL reference page no longer lists. The unpinned wrapper call still executes (measured 2026-10-09) but runs a different model than SQL's default, and the wrapper has no `target_cols` or covariate arguments. Pass `model` explicitly; use SQL for the multivariate form.
- **Limits differ by version.** `horizon` range is `[1, 10000]` on **both** `TimesFM 2.5` and `TimesFM 3.0` (univariate and multivariate `AI.FORECAST`, and `AI.EVALUATE`); max context is `15,360` points on `2.5` and `14,336` points on `3.0`, with older points silently ignored rather than erroring. `context_window` on `2.5` must be one of `64/128/256/512/1024/2048/4096/8192/15360` (off-grid values rejected); on `3.0` it accepts **any integer in `[64, 14336]`** (rejecting `< 64` or `> 14,336`; verified live: `context_window => 90` bills `90` input tokens on a `100`-day series). When omitted, `2.5` auto-selects the smallest covering power-of-two bucket while `3.0` passes **all available historical points up to `14,336`** billed at exact length. Every invalid-option rejection surfaces the same generic `Invalid table-valued function` error.
- `AI.FORECAST` and `AI.EVALUATE` have wildly different default horizons — `10` vs. `1024` — despite sharing the same `horizon` parameter (`[1, 10000]` on both `2.5` and `3.0`). `AI.DETECT_ANOMALIES` evaluates up to `10,000` target points per series (`target_last_n_points` in `[1, 10000]` on both `2.5` and `3.0`). All three require a **minimum of 3 data points**.
- **Multivariate output is restructured** (`TimesFM 3.0`, `target_cols`, `<= 32` combined target + covariate columns): the timestamp column keeps its *input* name instead of becoming `forecast_timestamp`, each target becomes a `STRUCT<value, prediction_interval_lower_bound, prediction_interval_upper_bound>` under its own name, and `time_series_type` is always present. With `future_covariate_cols`, supply one input row per future timestamp — `target_cols` and `past_covariate_cols` set to `NULL`, `future_covariate_cols` populated — because **trailing `future_covariate_cols` `NULL`s or short future tables silently truncate the horizon** (with either `horizon` or `forecast_end_timestamp`, both officially documented on multivariate `AI.FORECAST`). A past covariate alone needs no future rows. `data_col` plus a covariate argument is rejected. `AI.EVALUATE` has no `target_cols` — score a multivariate forecast via `NULL`-masked holdout backtesting + `ML.METRICS`.
- `AI.FORECAST`'s output schema changes shape entirely based on `output_historical_time_series`: `FALSE` gives `forecast_timestamp`/`forecast_value`/bounds; `TRUE` gives a unioned `time_series_type` ('history'/'forecast') + `time_series_data` column instead, with bounds NULL for historical rows.
- Each TimesFM function emits a per-row status column (`ai_forecast_status`, `ai_detect_anomalies_status`, `ai_evaluate_status`) holding the error string on failure — check it per-row, since partial failures (one bad series among many `id_cols`) surface there rather than failing the query. **The three columns are not consistent about what "success" looks like** (verified live 2026-09-02): `ai_evaluate_status` and `ai_detect_anomalies_status` return **`NULL`** on success, while `ai_forecast_status` returns a genuine **zero-length empty string**. So `WHERE ai_evaluate_status = ''` matches nothing, and `WHERE ai_evaluate_status <> ''` silently drops **every successful row** — the `NULL` comparison is unknown, not true. **Filter with `IS NOT NULL` / `IS NULL`**, which is correct for all three.
- `horizon` and `forecast_end_timestamp` are mutually exclusive on `AI.FORECAST`.

### TabFM (`AI.PREDICT` — TabFM 1.1 upgraded `2026-11-23`)

- **Task type comes from the label column's type, not a parameter.** A categorical label encoded as `INT64` silently trains a *regression* and returns a continuous number instead of a class. Cast coded categoricals to `STRING` before passing them.
- **Pin `model => 'TabFM 1.1'` and tune `n_ensembles` (`[1, 32]`, default `4`, TabFM 1.1 only); still materialize once before scoring.** Both `AI.PREDICT` and tabular `AI.EVALUATE` accept `model => 'TabFM 1.1'` or `'TabFM 1.0'` (default `'TabFM 1.1'`, logged in `gen_ai_stats` as `endpoint = 'TabFM-1.1'` / `'TabFM-1.0'`) and `n_ensembles => INT64` in `[1, 32]` (`'TabFM 1.0'` fails with `Ensemble is not supported for model TabFM 1.0.`). TabFM 1.1 is ~15–50x faster (`~1–2s` vs `30–95s` on TabFM 1.0) and tighter than TabFM 1.0, though small run-to-run ensemble drift can still occur (~0.06%, e.g. mean `2.4 g` on `4,121 g` at default `n_ensembles = 4`, vs `0/64` rows on `2026-12-01`). Pin `model => 'TabFM 1.1'` and **materialize `AI.PREDICT` outputs once** before scoring with `ML.METRICS(TABLE ...)` (see `bigquery-mlops` `monitoring-drift-and-evaluation.md`) to avoid both drift and paying active TabFM token billing twice (or when slicing / adjusting thresholds).
- **Raised scale limits on TabFM 1.1 (verified live `2026-12-01`):** Up to **`80,000` sampled training rows** (e.g., `15,000` training rows × `60` features ran in `2.48s` on-demand, eliminating TabFM 1.0's `~8,000`-row `resourcesExceeded` cliff), **`128` feature columns** (`128` succeeds in `2.23s`; `129` fails at analysis time with `The number of features 129 exceeds the maximum allowed number of features 128.`), and **`10` classes** for classification. `SELECT COUNT(*) FROM AI.PREDICT(...)` still prunes inference (`~0.5s`).
- **Only six column types are accepted** (`STRING`, `BOOL`, `INT64`, `FLOAT64`, `NUMERIC`, `BIGNUMERIC`). `DATE`, `TIMESTAMP`, `BYTES`, `JSON`, `GEOGRAPHY`, `ARRAY`, and `STRUCT` are all rejected — extract date parts to `INT64` (e.g. `EXTRACT(MONTH FROM d)`) before passing them.
- `label_col` defaults to a column literally named `label`; pass it explicitly otherwise.
- **The documentation has a bug here:** the reference page says passthrough columns come from the *training* table. Observed behavior returns the *prediction* rows. Trust the behavior.
- **Active token billing (`2026-11-17`) scales linearly with `n_ensembles`:** TabFM token billing (`$0.05 / 1M` input, `$0.20 / 1M` output) is **active** and logged in `INFORMATION_SCHEMA.JOBS.gen_ai_stats` under `endpoint = 'TabFM-1.1'` / `'TabFM-1.0'`. On TabFM 1.1, `n_ensembles` defaults to **`4`** and scales both input and output tokens linearly across `[1, 32]` (`1x` at `1`, `4x` default, `8x` at `8` — e.g., `278` train × `7` cols + `64` predict × `6` feature cols = `2,330` single-pass input tokens → `9,320` input / `256` output tokens at default `4`), giving a direct cost-vs-accuracy lever. Training-relation size drives cost on *every* call, since there is no reusable fitted model.
- **BigFrames (`bigframes 2.51.0`) lags SQL on TabFM `model` and `n_ensembles`:** `bigframes.bigquery.ai.predict()` only exposes `label_col`, and `bigframes.bigquery.ai.evaluate()` only forwards `label_col` in TabFM mode (neither forwards `model` nor exposes `n_ensembles` for TabFM). Use `%%bigquery` or `session.read_gbq_query()` when setting `model` or `n_ensembles`.
- **Rare-Event Sampling & Bayes Prior-Odds Recalibration (see [`narrative/rare_fraud_detection.md`](../narrative/rare_fraud_detection.md) and the hybrid 2-stage cascade in [`../../bigquery-ml/narrative/two_stage_fraud_cascade.md`](../../bigquery-ml/narrative/two_stage_fraud_cascade.md)):** Under extreme class imbalance (`< 1%` positives), naive uniform sampling starves TabFM's `<= 80,000`-row context of positive examples, whereas stratified contexts (`50/50` or keep-all-positives + fill-normals) shift raw probabilities toward the sampled context prior `pi_ctx`. Ranking metrics (PR-AUC, KS, Top-K capture) are invariant, but fixed thresholds, expected-loss decisions, Brier score, and multi-model blending require inline SQL Bayes prior-odds recalibration (`logit(p_adj) = logit(p_raw) - logit(pi_ctx) + logit(pi_pop)`). At multi-million-row scale, clearing `98%` of routine traffic with a Stage-1 `BOOSTED_TREE_CLASSIFIER` and routing only the `Top 2%` grey zone to `TabFM 1.1` (`n_ensembles => 4`) reached `PR-AUC 0.7899` at `25.6x` lower live token spend (`49.7x` projected at `10M` rows):
  ```sql
  WITH clamped AS (SELECT GREATEST(LEAST(p_raw, 1.0 - 1e-9), 1e-9) AS p)
  SELECT 1.0 / (1.0 + EXP(-(LN(p / (1.0 - p)) - LN(pi_ctx / (1.0 - pi_ctx)) + LN(pi_pop / (1.0 - pi_pop))))) AS p_adj
  FROM clamped;
  ```

### `AI.EVALUATE` across both branches

- **The two branches are mutually exclusive** — mixing forecast-shaped and tabular-shaped arguments in one call errors. Choose by which model family you are scoring.
- The tabular branch takes `AI.PREDICT`'s two relations plus `label_col` (and optional `model` and `n_ensembles`); match all of them if comparing `AI.EVALUATE` against `AI.PREDICT`, or materialize `AI.PREDICT` once and score with `ML.METRICS`.
- **Only the TimesFM branch returns `ai_evaluate_status`.** The tabular branch's output has no status column — don't write a per-row status check against it.
- The tabular branch returns **no `log_loss`, no `roc_auc`, and no confusion matrix** for classification. If you need those, use BigQuery ML's `ML.EVALUATE` on a trained classifier instead.
- **The label column's TYPE silently decides what `precision`/`recall`/`f1_score` mean, and nothing in the output says which convention you got.** A `BOOL` `label_col` is scored **binary** — the positive (`TRUE`) class alone. The `STRING` rendering of the identical values is scored **multiclass and macro-averaged**, even at two classes. `accuracy` is the same either way. Measured on one imbalanced problem (12 positives of 62 rows; TabFM confusion matrix TP 12 / FP 11 / FN 0 / TN 39): `BOOL` returned precision `0.5217` and recall `1.0`, `STRING` returned `0.7609` and `0.89` — the two-class means. Four isolated runs of each agreed. **This is a BigQuery-wide convention rather than an `AI.EVALUATE` behavior** — BigQuery ML's `ML.METRICS` follows the identical rule, measured side by side (see the sibling `bigquery-ml` skill's `narrative/evaluation.md`). On balanced data the two nearly coincide, which is how it hides until the classes are lopsided; fix the type deliberately and say which convention a published number uses.

## Canonical snippets

```sql
-- TimesFM: forecast a daily series
SELECT *
FROM AI.FORECAST(
  (SELECT date, daily_bike_trips FROM `project.dataset.bike_trips_daily`),
  data_col => 'daily_bike_trips',
  timestamp_col => 'date',
  model => 'TimesFM 2.5',   -- pin it; the default has moved before
  horizon => 14,
  confidence_level => 0.90
);

-- TimesFM 3.0 (Preview): one target, a past covariate, two future covariates.
-- The input holds 14 future rows with daily_sales NULL and the future covariates filled.
SELECT date, daily_sales.value, daily_sales.prediction_interval_lower_bound, daily_sales.prediction_interval_upper_bound
FROM AI.FORECAST(
  TABLE `project.dataset.sales_with_covariates`,
  target_cols => ['daily_sales'], timestamp_col => 'date', model => 'TimesFM 3.0', horizon => 14,
  past_covariate_cols => ['web_visits'], future_covariate_cols => ['promo_flag', 'is_weekend']
);

-- Single-query multi-fold rolling-origin backtesting via composite id_cols => ['series_id', 'fold_id'].
-- Mask holdout targets and past-only covariates to NULL after each fold origin while keeping future covariates populated.
SELECT
  series_id,
  fold_id,
  date AS forecast_date,
  daily_demand.value AS forecast_value,
  daily_demand.prediction_interval_lower_bound AS lower_80,
  daily_demand.prediction_interval_upper_bound AS upper_80,
  ai_forecast_status
FROM AI.FORECAST(
  (
    SELECT
      p.series_id,
      f.fold_id,
      p.date,
      IF(p.date > f.origin_date, NULL, p.daily_demand) AS daily_demand,
      IF(p.date > f.origin_date, NULL, p.store_traffic) AS store_traffic,
      p.promo_flag,
      p.is_weekend
    FROM `project.dataset.demand_panel` AS p
    JOIN `project.dataset.backtest_folds` AS f
      ON p.date <= f.horizon_end_date
  ),
  target_cols => ['daily_demand'],
  timestamp_col => 'date',
  id_cols => ['series_id', 'fold_id'],
  model => 'TimesFM 3.0',
  horizon => 14,
  confidence_level => 0.80,
  past_covariate_cols => ['store_traffic'],
  future_covariate_cols => ['promo_flag', 'is_weekend']
)
WHERE time_series_type = 'forecast';
-- TimesFM 3.0 two-stage externally forecasted weather covariate (backtest with forecast vintages + OOF calibration)
WITH weather_fc AS (
  SELECT DATE(forecast_timestamp) AS date, forecast_value AS temp_f
  FROM AI.FORECAST(
    (SELECT date, temp_f FROM `project.dataset.store_history`),
    data_col => 'temp_f', timestamp_col => 'date', model => 'TimesFM 3.0', horizon => 7
  )
),
combined AS (
  SELECT date, sales, foot_traffic, temp_f FROM `project.dataset.store_history`
  UNION ALL
  SELECT date, CAST(NULL AS FLOAT64), CAST(NULL AS FLOAT64), temp_f FROM weather_fc
)
SELECT date, sales.value AS forecast_sales,
       sales.prediction_interval_lower_bound AS lo_80, sales.prediction_interval_upper_bound AS hi_80
FROM AI.FORECAST(
  (SELECT * FROM combined),
  target_cols => ['sales'], timestamp_col => 'date', model => 'TimesFM 3.0', horizon => 7,
  confidence_level => 0.80, past_covariate_cols => ['foot_traffic'], future_covariate_cols => ['temp_f']
);
```

```sql
-- TabFM: zero-shot prediction, no CREATE MODEL anywhere
SELECT *
FROM AI.PREDICT(
  (SELECT species, island, culmen_length_mm, body_mass_g
   FROM `bigquery-public-data.ml_datasets.penguins` WHERE body_mass_g IS NOT NULL),
  (SELECT species, island, culmen_length_mm
   FROM `bigquery-public-data.ml_datasets.penguins` WHERE body_mass_g IS NULL),
  label_col => 'body_mass_g',
  model => 'TabFM 1.1',      -- pin explicitly; 'TabFM 1.0' also supported
  n_ensembles => 4            -- [1, 32], default 4 (TabFM 1.1 only; scales tokens linearly)
);
```

## Go deeper

Full extracted notebook walkthroughs live in this skill's `narrative/` folder:

- [`narrative/ai_forecast.md`](../narrative/ai_forecast.md) (source: `functions/ai_forecast/`) — cross-linked bidirectionally with bigquery-ml's arima_plus, the trainable alternative, for a direct side-by-side comparison
- [`narrative/ai_detect_anomalies.md`](../narrative/ai_detect_anomalies.md) (source: `functions/ai_detect_anomalies/`)
- [`narrative/ai_predict.md`](../narrative/ai_predict.md) (source: `functions/ai_predict/`)
- [`narrative/ai_evaluate.md`](../narrative/ai_evaluate.md) (source: `functions/ai_evaluate/`) — covers both branches
- [`narrative/time_series_intelligence.md`](../narrative/time_series_intelligence.md) — the TimesFM functions composed end-to-end
- [`narrative/timesfm_backtesting.md`](../narrative/timesfm_backtesting.md) (source: `workflows/timesfm_backtesting/`) — single-query multi-fold rolling-origin backtesting (`id_cols => ['series_id', 'fold_id']`) for `TimesFM 2.5` and covariate-aware `TimesFM 3.0`, embargoed reporting lags, lookahead leakage controls, live `TimesFM-3.0` `gen_ai_stats` token metering, Forecast Value Added (FVA) scorecards, and out-of-fold (OOF) prediction-interval calibration
- [`narrative/cold_start_forecasting.md`](../narrative/cold_start_forecasting.md) (source: `workflows/cold_start_forecasting/`) — Syntetos-Boylan (`ADI`/`CV²`) demand-regime pre-flight router, `MAPE` vs. `WAPE`/`MASE` failure proof on intermittent/lumpy SKUs, semantic donor matching (`AI.EMBED` + `VECTOR_SEARCH`), Day-7 Empirical-Bayes scaling (`5.08%` WAPE), and donor warm-started `TimesFM 3.0` (`6.15%` WAPE vs. `161.50%` raw 7-day)
- [`narrative/tabular_prediction.md`](../narrative/tabular_prediction.md) — pinned `TabFM 1.1` (`n_ensembles => 1` vs `4` latency and `gen_ai_stats` audit) with a controlled inline head-to-head against BigQuery ML `LINEAR_REG` and `BOOSTED_TREE_REGRESSOR` on identical `FARM_FINGERPRINT` splits (`239` train / `94` test)
- [`narrative/rare_fraud_detection.md`](../narrative/rare_fraud_detection.md) — rare-event fraud scoring with stratified TabFM 1.1 context, Bayes prior-odds recalibration, `LOG1P` conditioning, and live `n_ensembles` cost sweep
- [`../../bigquery-ml/narrative/two_stage_fraud_cascade.md`](../../bigquery-ml/narrative/two_stage_fraud_cascade.md) — cross-skill 2-stage cascade pairing a `BOOSTED_TREE_CLASSIFIER` Stage-1 filter with `AI.PREDICT` (`TabFM 1.1`) grey-zone re-ranking (`PR-AUC 0.7899`, `25.6x` live / `49.7x` projected token savings)

The `bigquery-ml` skill's `narrative/arima_plus.md` and [`../../bigquery-ml/narrative/arima_backtesting.md`](../../bigquery-ml/narrative/arima_backtesting.md) cover the trainable `ARIMA_PLUS` / `ARIMA_PLUS_XREG` counterpart on the identical 8-store rolling-origin panel.

Full syntax/options tables: see the source repo at `bigquery-ai/reference/predictive-ai.md`, indexed from `bigquery-ai/RESOURCES.md`.

**Lens 3 per-statement syntax cards (`syntax/`):** [`syntax/INDEX.md`](../syntax/INDEX.md) — [`syntax/aiforecast.md`](../syntax/aiforecast.md), [`syntax/aidetect_anomalies.md`](../syntax/aidetect_anomalies.md), [`syntax/aipredict.md`](../syntax/aipredict.md), [`syntax/aievaluate.md`](../syntax/aievaluate.md)
