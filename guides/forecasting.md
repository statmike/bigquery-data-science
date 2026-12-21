[← All Practitioner Guides](README.md) · [Repository Home](../README.md)

# Time-Series & Demand Forecasting — Practitioner Guide

## Who this is for and what you will learn

This guide is written for demand planners, supply-chain analysts, data scientists, and analytics engineers building operational forecasts in BigQuery. Production forecasting naturally spans both hubs: [`bigquery-ai/`](../bigquery-ai/README.md) delivers zero-training `TimesFM` baselines and semantic cold-start matching, while [`bigquery-ml/`](../bigquery-ml/README.md) provides trainable statistical models, custom regressors, hierarchy reconciliation, and scheduled pipelines. After working through this track, you will be able to route mixed product catalogs by demand regime, prove Forecast Value Added (`FVA`) across multi-fold rolling-origin backtests, calibrate prediction intervals, and schedule reconciled Sales and Operations Planning (`S&OP`) refreshes.

## Pick your pace

Choose a pace based on your audience and how close your team is to production deployment.

| Pace | Best for | Recommended notebook order |
| :--- | :--- | :--- |
| **30-minute live demo** | Customer Proof of Concept (`PoC`) or executive tour showcasing zero-training forecasting, anomaly triage, backtesting, and new-product launches | [`ai_forecast`](../bigquery-ai/functions/ai_forecast/ai_forecast.ipynb) → [`time_series_intelligence`](../bigquery-ai/workflows/time_series_intelligence/time_series_intelligence.ipynb) → [`timesfm_backtesting`](../bigquery-ai/workflows/timesfm_backtesting/timesfm_backtesting.ipynb) → [`cold_start_forecasting`](../bigquery-ai/workflows/cold_start_forecasting/cold_start_forecasting.ipynb) |
| **Core practitioner path** | Analysts benchmarking zero-shot foundation models against trainable `ARIMA_PLUS` across multi-fold holdouts and store hierarchies | [`ai_forecast`](../bigquery-ai/functions/ai_forecast/ai_forecast.ipynb) → [`arima_plus`](../bigquery-ml/models/arima_plus/arima_plus.ipynb) → [`arima_plus_xreg`](../bigquery-ml/models/arima_plus_xreg/arima_plus_xreg.ipynb) → [`timesfm_backtesting`](../bigquery-ai/workflows/timesfm_backtesting/timesfm_backtesting.ipynb) → [`arima_backtesting`](../bigquery-ml/workflows/arima_backtesting/arima_backtesting.ipynb) → [`hierarchical_forecasting`](../bigquery-ml/workflows/hierarchical_forecasting/hierarchical_forecasting.ipynb) |
| **Full production deep dive** | Teams shipping multi-regime, reconciled, calibrated forecasts on an automated schedule | Work through all five stages below in order, ending with [`bigquery_pipelines`](../bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb) and [Playbook 7](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-7--enterprise-forecasting-rolling-origin-backtesting--regime-routing) |

## Visual learning path

Green blocks live in `bigquery-ai/`, blue blocks live in `bigquery-ml/`, and amber blocks connect cross-hub governance and production scheduling.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    S1["Stage 1 — Zero-Shot Baselines<br/>AI.FORECAST · AI.DETECT_ANOMALIES<br/>time_series_intelligence"]
    S2["Stage 2 — Trainable Forecasters<br/>ML.TREND / SEASONALITY · ARIMA_PLUS<br/>ARIMA_PLUS_XREG · Regression Lags"]

    subgraph S3["Stage 3 — Paired Rolling-Origin Backtesting"]
        direction TB
        S3A["timesfm_backtesting<br/>(Single-Query id_cols · TimesFM 2.5 / 3.0)"]
        S3B["arima_backtesting<br/>(Reporting-Lag Embargo · EXPLAIN)"]
        S3A --- S3B
    end

    subgraph S4["Stage 4 — Enterprise Constraints"]
        direction TB
        S4A["cold_start_forecasting<br/>(Demand Regimes · AI.EMBED Donors)"]
        S4B["hierarchical_forecasting<br/>(Spatial Bottom-Up vs. Top-Down)"]
        S4C["temporal_and_share_forecasting<br/>(Weather · Temporal Reconciliation · Shares)"]
    end

    S5["Stage 5 — Production Scheduling<br/>scheduled_queries · dataform<br/>bigquery_pipelines · Playbook 7"]

    S1 --> S2 --> S3
    S3 --> S4A
    S3 --> S4B
    S3 --> S4C
    S4A --> S5
    S4B --> S5
    S4C --> S5

    style S3 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style S4 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef ai fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef ml fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef ops fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class S1,S3A,S4A ai
    class S2,S3B,S4B,S4C ml
    class S5 ops
```

## Ordered reading track

### Stage 1 — Zero-shot baselines and anomaly detection

Start in `bigquery-ai/` to generate working forecasts and anomaly flags in minutes without creating or maintaining a model object. These notebooks teach you how to pin `TimesFM 2.5` or covariate-aware `TimesFM 3.0`, quarantine constant flatline series before anomaly scoring, and synthesize forecast changes into a structured executive readout.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[`AI.FORECAST` deep dive](../bigquery-ai/functions/ai_forecast/ai_forecast.ipynb)** | **BigQuery AI** | `AI.FORECAST` (`TimesFM 2.5` / `3.0`), `ML.METRICS` | Covers univariate `TimesFM 2.5`, multivariate `TimesFM 3.0` with past and future covariates, `context_window` sizing, and why pinning `model =>` prevents silent version shifts. |
| **[`AI.DETECT_ANOMALIES` deep dive](../bigquery-ai/functions/ai_detect_anomalies/ai_detect_anomalies.ipynb)** | **BigQuery AI** | `AI.DETECT_ANOMALIES` | Demonstrates two-table and single-table anomaly scoring alongside the `STDDEV_POP` flatline quarantine that stops stuck sensors from raising false alarms. |
| **[Time Series Intelligence workflow](../bigquery-ai/workflows/time_series_intelligence/time_series_intelligence.ipynb)** | **BigQuery AI** | `AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.EVALUATE`, `AI.KEY_DRIVERS`, `AI.AGG` | Chains forecasting, anomaly detection, segment attribution, and typed executive synthesis into one SQL workflow with live `gen_ai_stats` token auditing. |

**Related reference:** [Predictive AI reference guide](../skills/bigquery-ai/reference/predictive-ai.md) — covers `TimesFM` version limits, status-column filtering (`IS NULL` vs. empty string), and result materialization.

**Watch out for:** Always pin `model => 'TimesFM 2.5'` or `'TimesFM 3.0'` explicitly, filter status columns with `IS NULL` (not `= ''`), and materialize `AI.FORECAST` outputs before running downstream evaluations. Audit missing timestamps upfront and prepare gaps explicitly with `GAP_FILL` and `COALESCE` rather than letting trailing history `NULL`s flat-fill before the forecast origin or letting `NULL` targets silently drop from `AI.DETECT_ANOMALIES` and `AI.EVALUATE`.

**Decision unlocked:** Know whether a zero-training foundation model meets your accuracy and latency bar before investing in custom model training.

### Stage 2 — Trainable statistical and tabular forecasters

Step into `bigquery-ml/` when your team needs persisted model artifacts, explicit holiday calendars, inspectable regressor coefficients, or a global tabular model trained across many related series. Begin with model-free decomposition to spot permanent level shifts and data outages before training, then compare per-series `ARIMA_PLUS` models against lag-engineered regression models.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Model-free time-series diagnostics](../bigquery-ml/functions/time_series/time_series.ipynb)** | **BigQuery ML** | `ML.TREND`, `ML.SEASONALITY`, `ML.DETECT_CHANGE_POINTS`, `ARIMA_PLUS` | Runs model-free decomposition before training and proves why data outages can mimic structural breaks when missing dates are not audited first. |
| **[`ARIMA_PLUS` model deep dive](../bigquery-ml/models/arima_plus/arima_plus.ipynb)** | **BigQuery ML** | `ARIMA_PLUS`, `ML.FORECAST`, `ML.EXPLAIN_FORECAST`, `ML.ARIMA_EVALUATE`, `ML.ARIMA_COEFFICIENTS`, `ML.HOLIDAY_INFO` | Covers single-series and multi-series univariate forecasting (`time_series_id_col`), built-in holiday effects, decomposition, and missing-day interpolation. |
| **[`ARIMA_PLUS_XREG` model deep dive](../bigquery-ml/models/arima_plus_xreg/arima_plus_xreg.ipynb)** | **BigQuery ML** | `ARIMA_PLUS_XREG`, `ML.FORECAST`, `ML.EXPLAIN_FORECAST`, `ML.ARIMA_EVALUATE`, `ML.ARIMA_COEFFICIENTS` | Adds known-future external regressors on the identical evaluation window and documents option differences from plain `ARIMA_PLUS`. |
| **[Regression-Based Forecasting workflow](../bigquery-ml/workflows/regression_based_forecasting/regression_based_forecasting.ipynb)** | **BigQuery ML** | `LINEAR_REG`, `BOOSTED_TREE_REGRESSOR`, `ML.EVALUATE`, `ML.PREDICT` | Builds calendar, lag, and direct multi-step (`LEAD`) features, benchmarking leaked, recursive, and direct horizons against `ARIMA_PLUS`. |

**Watch out for:** Model-free change-point detection gap-fills missing dates first, so an ingestion outage can look like a real structural break unless you audit missing timestamps upfront.

**Decision unlocked:** Decide whether per-series statistical explainability (`ARIMA_PLUS` / `ARIMA_PLUS_XREG`) or cross-series tabular feature engineering (`BOOSTED_TREE_REGRESSOR`) earns its training step.

### Stage 3 — Paired rolling-origin backtesting and interval calibration

A single holdout window hides seasonal shifts, reporting-lag embargoes, lookahead leakage, and under-covered prediction intervals. These twin workflows evaluate `TimesFM` and `ARIMA_PLUS` on the identical multi-store retail demand panel across four rolling origins using volume-pooled Weighted Absolute Percentage Error (`WAPE`), Mean Absolute Scaled Error (`MASE`), Forecast Value Added (`FVA`) against Seasonal Naive, and Out-of-Fold (`OOF`) interval calibration.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[TimesFM Rolling-Origin Backtesting](../bigquery-ai/workflows/timesfm_backtesting/timesfm_backtesting.ipynb)** | **BigQuery ML + AI** | `AI.FORECAST` (`TimesFM 2.5` / `3.0`), `AI.EVALUATE`, `AI.AGG`, `ML.METRICS` | Scores all series and origins in one SQL query via composite `id_cols`, quantifies past-covariate leakage, audits live `TimesFM 3.0` tokens, and reaches `6.48%` `WAPE` (`+5.69` `FVA` points) with calibrated `80%` intervals. |
| **[ARIMA Rolling-Origin Backtesting](../bigquery-ml/workflows/arima_backtesting/arima_backtesting.ipynb)** | **BigQuery ML** | `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, `ML.FORECAST`, `ML.EXPLAIN_FORECAST`, `ML.ARIMA_EVALUATE`, `ML.ARIMA_COEFFICIENTS`, `ML.METRICS` | Runs the identical panel and `S&OP` diagnostic views (`7.48%` `WAPE`, `+4.69` `FVA` points), demonstrating `trained_horizon = gap + H` (where `H` is the forecast horizon), composite-ID training (`4.19x` faster), and `OOF` calibration (`-14.2%` Winkler score). |

**Watch out for:** Keep the shipped `100%`-history production forecast as a separate final pass rather than serving a backtest fold, and never place past-only signals in `future_covariate_cols`. Always mask `past_covariate_cols` to `NULL` on future rows (otherwise `TimesFM 3.0` silently shifts the forecast origin forward), audit `ARIMA_PLUS_XREG` future regressors for `NULL` or omitted dates, and backtest externally forecasted covariates such as weather using historical forecast vintages with `OOF` interval calibration.

**Decision unlocked:** Produce an apples-to-apples backtest scorecard proving which model family genuinely beats Seasonal Naive and delivers honest prediction intervals.

### Stage 4 — Enterprise constraints: cold starts, hierarchies, and market shares

Real product catalogs mix intermittent items, brand-new launches with days of history, geographic rollups, multi-cadence planning calendars, and market shares that must sum to `100%`. Each workflow below addresses one of those constraints in pure SQL without moving data out of BigQuery.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Cold-Start & Demand-Regime Forecasting](../bigquery-ai/workflows/cold_start_forecasting/cold_start_forecasting.ipynb)** | **BigQuery ML + AI** | `AI.EMBED` (`embeddinggemma-300m`), `VECTOR_SEARCH`, `AI.FORECAST` (`TimesFM 3.0`), `ML.METRICS` | Routes Stock-Keeping Units (`SKUs`) via Syntetos-Boylan Classification (`SBC` — Average Demand Interval (`ADI`) and Squared Coefficient of Variation (`CV²`)), quarantines flatlines, and matches `< 14`-day launches to mature donors, cutting `TimesFM 3.0` `WAPE` from `161.50%` to `6.15%` (`5.08%` with Empirical-Bayes scaling). |
| **[Hierarchical Forecasting](../bigquery-ml/workflows/hierarchical_forecasting/hierarchical_forecasting.ipynb)** | **BigQuery ML** | `ARIMA_PLUS` (`hierarchical_time_series_cols`), `ML.FORECAST`, `ML.EVALUATE` | Compares built-in bottom-up reconciliation against custom top-down forecast proportions across a four-level geographic retail hierarchy. |
| **[Temporal Reconciliation, Weather Regressors & Market-Share Forecasting](../bigquery-ml/workflows/temporal_and_share_forecasting/temporal_and_share_forecasting.ipynb)** | **BigQuery ML** | `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, `ML.FORECAST`, `ML.ARIMA_COEFFICIENTS`, `ML.ARIMA_EVALUATE`, `ML.METRICS` | Engineers holiday ramps, Fourier harmonics, and degree days (`7.66%` to `1.66%` `WAPE`), reconciles daily/weekly/4-week plans via Temporal Hierarchies for Forecasting (`THieF`) structural Weighted Least Squares (`WLS`), and applies Centered Log-Ratio (`CLR`) softmax closure so channel shares stay nonnegative and sum to `100.000%`. |

**Watch out for:** Do not feed `< 14`-day product launches directly into univariate forecasting or score intermittent items with Mean Absolute Percentage Error (`MAPE`), which silently discards zero-sale days.

**Decision unlocked:** Handle new launches, sparse items, coherent spatial/temporal rollups, and simplex-constrained shares inside one SQL warehouse.

### Stage 5 — Production scheduling and cross-skill blueprint

Once backtest accuracy, regime routing, and reconciliation are verified, wrap the SQL into an unattended refresh schedule with built-in data-quality gates. Pick the lightest orchestrator your team already runs, and review Playbook 7 for the architectural boundary between SQL-native models and external deep-learning fleets.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Scheduled Queries pipeline](../bigquery-ml/pipelines/scheduled_queries/scheduled_queries.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.VALIDATE_DATA_DRIFT`, `ML.EVALUATE` | Schedules a multi-statement SQL script through BigQuery Data Transfer with minimal operational overhead. |
| **[Dataform pipeline](../bigquery-ml/pipelines/dataform/dataform.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.EVALUATE`, `ML.PREDICT` | Adds version-controlled SQL dependency graphs and assertion gates that halt downstream tables whenever validation fails. |
| **[BigQuery Pipelines](../bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.EVALUATE`, `ML.PREDICT` | Uses BigQuery Studio's native pipeline workflow for zero-cost SQL unit tests, mixed SQL and notebook steps, and scheduled release configurations. |

**Related blueprint:** [Cross-Skill Playbook 7: Forecasting & Regime Routing](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-7--enterprise-forecasting-rolling-origin-backtesting--regime-routing) — unifies the complete forecasting stack across skills and clarifies when to graduate beyond SQL-native models.

**Decision unlocked:** Choose the right scheduling tier and governance checks to keep recurring forecasts reliable in production.

## Missing data, covariates & custom SQL prep across every surface

Every BigQuery forecasting surface handles missing timestamps, leading or trailing `NULL`s, and external covariates differently. Treat built-in `NULL` handling on every surface as a **fail-safe against accidental holes, not as a data-cleaning pipeline**. Because SQL functions cannot tell whether a missing day reflects a store closure, an out-of-stock shelf, a pre-launch period, or a broken telemetry feed, audit missingness upfront and prepare your series explicitly before forecasting.

The comparison below summarizes behaviors **empirically verified live against BigQuery** across the forecasting stack (`TimesFM 3.0` supports `horizon` up to `10,000`, any integer `context_window` in `[64, 14336]` billing exact length when omitted, and `target_last_n_points` up to `10,000`):

| BigQuery Forecasting Surface | Interior `NULL` / Gap in History | Leading / Trailing `NULL`s in History | Missing / `NULL` Target, Actual, or Future Covariate | Covariates Supported |
| :--- | :--- | :--- | :--- | :--- |
| **`AI.FORECAST`** (`TimesFM 2.5` / `3.0`) | Linearly interpolated *(duplicate timestamps averaged `AVG`; `NULL` timestamps dropped)* | **Backward / forward flat-filled** *(trailing `NULL`s inject a pre-origin plateau, pulling Day-1 forecasts down `-65.3` units on `2.5` and `-64.3` on `3.0`; `output_historical_time_series => TRUE` still echoes raw `NULL`s)* | Interior horizon `future_covariate_cols` `NULL`s linearly interpolated; **trailing `future_covariate_cols` `NULL`s or short future rows silently shorten the horizon** *(with either `horizon` or `forecast_end_timestamp`; all-`NULL` fails that series)* | `TimesFM 3.0` only (`<= 32` cols total): **native `past_covariate_cols`** (co-forecasted internally, bit-identical to joint `target_cols`; mask to `NULL` on future rows) + **`future_covariate_cols`** (known or externally forecasted; native `80%` intervals narrow `-22.1%` mean width for forecasted weather, requiring Out-of-Fold (`OOF`) calibration) |
| **`AI.DETECT_ANOMALIES`** (`TimesFM 2.5` / `3.0`) | Linearly interpolated | **Backward / forward flat-filled** *(trailing `NULL`s distort baseline and trigger false anomalies: `7` on `2.5`, `1` on `3.0`)* | Target `NULL` or omitted row **silently dropped** *(never flagged; shrinks `target_last_n_points => 7` to `4` rows when `3` are missing)*; **all-`NULL` target series vanishes (`0` rows, `0` errors)** | Univariate only (`data_col`) |
| **`AI.EVALUATE`** (TimesFM branch) | Linearly interpolated | **Flat-filled** *(trailing `NULL`s inflate Mean Absolute Error (`MAE`) `12.9x` on `2.5` and `16.5x` on `3.0` with `ai_evaluate_status IS NULL`)* | Actuals `NULL` or omitted row **silently excluded from metrics** *(matches hand-dropped actuals to 4 decimals; never interpolated)*; **all-`NULL` actuals series vanishes (`0` rows)** | Univariate only (`data_col`; score covariates via `NULL`-masked `AI.FORECAST` + `ML.METRICS`) |
| **`ARIMA_PLUS`** (`& AI.CAUSAL_EFFECT`) | Linearly interpolated *(even across multi-month outages; `ML.DETECT_ANOMALIES` outputs interpolated values)* | **Trimmed** *(forecast begins right after the last non-null timestamp)* | Not applicable *(univariate)* | Univariate only *(built-in & custom holidays, bottom-up spatial hierarchies via `HIERARCHICAL_TIME_SERIES_COLS`)* |
| **`ARIMA_PLUS_XREG`** | Partial-`NULL` training covariates warn & train; `ML.DETECT_ANOMALIES` returns **`NULL`** inside history gaps | **Trimmed** *(identically to `ARIMA_PLUS`)* | **Numeric `NULL` silently imputes the model-wide training mean (`ML.FEATURE_INFO`, not per-series); categorical `NULL` or unseen level takes `0.0` reference weight; omitted future row is still emitted with every regressor imputed** *(zero warning, unchanged prediction-interval width)* | **Known or externally forecasted future regressors only** *(no `past_covariate_cols`; every training regressor required in `ML.FORECAST`; no `HIERARCHICAL_TIME_SERIES_COLS`)* |
| **`ML.TREND` / `ML.SEASONALITY` / `ML.DETECT_CHANGE_POINTS`** | Gap-fills each series to its own calendar span *(outage edges manufacture false change points)* | Trims to each series' observed span | Returns `FLOAT64` gap-filled series; `metrics` struct reflects gap-filled points | Univariate descriptive decomposition only |
| **Tabular `LAG` / `LEAD` Regression** (`BOOSTED_TREE_REGRESSOR` / `LINEAR_REG`) | **`LAG`/`LEAD` shift silently by row position**, not calendar time *(build a `GAP_FILL` calendar spine first)* | Controlled explicitly by SQL | Depends on model (`BOOSTED_TREE_*` routes missing; `LINEAR_REG` mean-imputes) | **Any** lagged past-only signals + known or forecasted future drivers via explicit SQL |

### Prepare missing values explicitly by business meaning (`GAP_FILL`)

Use BigQuery's [`GAP_FILL`](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) table-valued function together with `COALESCE` and date filters so every column follows its true domain rule before any forecasting model sees it:

| Business reason value is missing | Risk of leaving `NULL` for default handling | Recommended custom SQL preparation |
| :--- | :--- | :--- |
| **Store closure or zero-demand day** | `AI.FORECAST` and `ARIMA_PLUS` linearly interpolate fake demand; `AI.EVALUATE` silently excludes the day from `MAE` | Build a complete calendar spine (or `GAP_FILL(..., 'null')`) and apply `COALESCE(sales, 0)` |
| **Stockout (out-of-stock censorship)** | Zero-filling understates true unconstrained demand; blind interpolation misses day-of-week shape | Apply a deliberate business rule (such as imputing from unconstrained periods or adding a stockout indicator) |
| **Pre-launch leading `NULL`s** *(new Stock-Keeping Unit (`SKU`) or store)* | `AI.FORECAST` backward flat-fills fake history and consumes `context_window` | Trim rows before the first active date (`WHERE dt >= first_active_date`); warm-start `< 14`-day launches (`cold_start_forecasting`) |
| **Delayed ingestion / trailing `NULL`s** | `AI.FORECAST`, `AI.DETECT_ANOMALIES`, and `AI.EVALUATE` forward flat-fill a plateau before the origin (distorting forecasts, firing false anomalies, and inflating `MAE`) | Trim trailing `NULL` target rows and align every series to the latest verified reporting cutoff |
| **Dead sensor / missing target or future regressor** | `AI.DETECT_ANOMALIES` silently drops `NULL` targets (dead series vanish with `0` rows); `AI.FORECAST` truncates trailing `future_covariate_cols`; `ARIMA_PLUS_XREG` silently imputes model-wide training means or `0.0` reference categories | Audit missingness per series upfront (`COUNTIF(val IS NULL)`), alert on dead feeds, and fill each column by its own rule in `GAP_FILL` (`'linear'` for telemetry, `'locf'` for price, `COALESCE(promo, 0)` for flags) |

**Official documentation references:**
- [`AI.FORECAST` syntax reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-forecast) — documents `PAST_COVARIATE_COLS`, `FUTURE_COVARIATE_COLS`, the `32`-column combined limit, `TimesFM 3.0` `horizon [1, 10000]`, integer `context_window [64, 14336]` (all points up to `14,336` when omitted), and `forecast_end_timestamp`.
- [Multivariate TimesFM single-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-single-time-series-forecasting-tutorial) and [multi-series tutorial](https://cloud.google.com/bigquery/docs/timesfm-multivariate-multi-time-series-forecasting-tutorial) — document the row-level `NULL` contract for `target_cols`, `past_covariate_cols`, and `future_covariate_cols`.
- [BigQuery `GAP_FILL` function reference](https://cloud.google.com/bigquery/docs/reference/standard-sql/time-series-functions#gap_fill) — documents column-specific gap filling (`'linear'`, `'locf'`, or `'null'`) before modeling.

## Where to go next

- **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** — Layer Machine Learning Operations (`MLOps`) drift monitoring, delayed-label scoring, Financial Operations (`FinOps`) token budgets, and enterprise orchestrators around your forecasting jobs.
- **[Customer Analytics, Churn, Pricing & Causal Lift](customer-growth-and-causal.md)** — Go beyond predicting demand to estimating causal intervention effects (`AI.CAUSAL_EFFECT`) and de-confounded price elasticity.
- **Domain hubs:** Explore individual model and function notebooks in [`bigquery-ai/`](../bigquery-ai/README.md) and [`bigquery-ml/`](../bigquery-ml/README.md).
