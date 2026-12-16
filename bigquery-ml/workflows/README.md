![tracker](https://us-central1-vertex-ai-mlops-369716.cloudfunctions.net/pixel-tracking?path=statmike%2Fbigquery-data-science%2Fbigquery-ml%2Fworkflows&file=README.md)
<!--- header table --->
<table>
<tr>     
  <td style="text-align: center">
    <a href="https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/README.md">
      <img width="32px" src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/github.svg" alt="GitHub logo">
      <br>View on<br>GitHub
    </a>
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <b>Share On: </b> 
    <a href="https://www.linkedin.com/sharing/share-offsite/?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/linkedin.svg" alt="Linkedin Logo" width="20px"></a> 
    <a href="https://reddit.com/submit?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/reddit.png" alt="Reddit Logo" width="20px"></a> 
    <a href="https://bsky.app/intent/compose?text=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/bluesky.svg" alt="BlueSky Logo" width="20px"></a> 
    <a href="https://x.com/intent/post?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ml/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/x.svg" alt="X (Twitter) Logo" width="20px"></a> 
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
    <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ml/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/download.svg" alt="Download icon" width="20px"></a> <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ml/workflows/README.md">Download File</a> <i>(right-click and "Save As")</i>
  </td>
</tr>
</table><br/><br/>

---
# BigQuery ML — Workflows

Workflows are the applied end-to-end content of this project. Each one is a single runnable notebook that composes preprocessing, model training, evaluation, explanation, or cross-domain `AI.*` foundation models into a real business task, builds or loads its own data, and cleans up after itself.

Work through [the individual model notebooks](../models/) and [model-free function notebooks](../functions/) first. A workflow assumes you already know how each model type or `ML.*` function behaves on its own; its job is to show how they compose together, where the real statistical and SQL traps sit, and what the trade-offs look like on live data.

Prefer an ordered reading track that combines both BigQuery ML and BigQuery AI workflows by business problem? Browse the [Practitioner Guides](../../guides/README.md) for step-by-step paths across forecasting, fraud and risk, search and Retrieval-Augmented Generation (RAG), causal lift, tabular modeling, and MLOps.

**Parent:** [BigQuery ML](../) · [Detailed Reference](../RESOURCES.md) · [Interactive Overview](../overview.ipynb) · [Pipelines (Orchestration)](../README.md#pipelines)

---

## The workflows

### Fraud, calibration, distillation, and model validation

| Workflow | Models / Functions Used | What It Shows |
|----------|-------------------------|---------------|
| [Anomaly / Fraud Detection](anomaly_fraud_detection/) | `PCA`, `AUTOENCODER`, `BOOSTED_TREE_CLASSIFIER` · `ML.DETECT_ANOMALIES`, `ML.EVALUATE`, `ML.ROC_CURVE` | Compares unsupervised `ML.DETECT_ANOMALIES` against supervised boosting on labeled credit-card fraud (`492` cases, where labels triple recall), documents `pca_explained_variance_ratio` retrain instability, and fixes `4.3x` `auto_class_weights = TRUE` probability inflation with inline SQL Bayes recalibration (Brier score `-33.4%`, log loss `-41.4%`) |
| [Two-Stage Rare-Event Fraud Cascade](two_stage_fraud_cascade/) | `BOOSTED_TREE_CLASSIFIER` · `ML.PREDICT`, `ML.METRICS`, `AI.PREDICT` (`TabFM 1.1`) | Chronological out-of-time fraud cascade (`56,962` rows, `75` frauds): a fast `BOOSTED_TREE_CLASSIFIER` clears `98%` of routine traffic at `$0.00` AI token cost and routes only the `Top 2%` grey zone to `TabFM 1.1` with SQL Bayes recalibration, reaching `0.7899` Precision-Recall AUC at `25.6x` lower live token spend |
| [Probability Calibration & Cost-Sensitive Thresholding](probability_calibration/) | `BOOSTED_TREE_CLASSIFIER`, `LOGISTIC_REG` · `ML.PREDICT`, `ML.ROC_CURVE`, `ML.WEIGHTS`, `ML.METRICS` | Chronological `Train`/`Cal`/`Test` calibration workflow comparing `5.8x`-inflated `auto_class_weights = TRUE` scores against inline SQL Bayes inversion and held-out `LOGISTIC_REG` Platt scaling (Brier `-46.5%`, Expected Calibration Error `25.8x` lower), showing Platt cuts `$15`-review total loss `-48.1%` where uncalibrated thresholds lose money |
| [Teacher-to-Student Distillation](teacher_student_distillation/) | `LOGISTIC_REG` · `AI.CLASSIFY` (`gemini-3.8-flash`), `AI.EMBED` (`embeddinggemma-300m`), `ML.TF_IDF`, `ML.METRICS` | Zero-shot `AI.CLASSIFY` (`gemini-3.8-flash`) bootstraps `550` labels on deduplicated `bbc_news.fulltext` for `$0.2494` to train deterministic `ML.TF_IDF` (`0.9644` accuracy) and `embeddinggemma-300m` (`0.9733` accuracy) `LOGISTIC_REG` students using `0` billed AI serving tokens, cutting projected `1M`-row spend from `$458.26` to `$0.26` |
| [Cross-Validation](cross_validation/) | `LOGISTIC_REG` · `ML.EVALUATE` | Hand-rolled deterministic 5-fold cross-validation via `FARM_FINGERPRINT`/`MOD` on `ulb_fraud_detection`, measuring real fold-to-fold variance (`roc_auc` `0.968–0.985`) against a single holdout split |
| [Ensembling](ensembling/) | `LOGISTIC_REG`, `BOOSTED_TREE_CLASSIFIER`, `RANDOM_FOREST_CLASSIFIER` · `ML.PREDICT`, `ML.EVALUATE` | Leakage-free 3-way `TRAIN`/`VALIDATE`/`TEST` stacked ensemble vs. free simple-average blending on `census_adult_income`, including the `ROW_NUMBER()` join-fanout fix |

> **Cross-domain zero-training tabular & fraud workflows:** See [`Rare-Event Fraud Detection`](../../bigquery-ai/workflows/rare_fraud_detection/) and [`Zero-Shot Tabular Prediction`](../../bigquery-ai/workflows/tabular_prediction/) in `bigquery-ai` for standalone `TabFM 1.1` scoring, stratified context sweeps, and head-to-head comparisons against inline BigQuery ML models.

### Customer lifecycle, segmentation, and recommendations

| Workflow | Models / Functions Used | What It Shows |
|----------|-------------------------|---------------|
| [Customer Segmentation](customer_segmentation/) | `KMEANS` · `ML.STANDARD_SCALER`, `ML.EVALUATE`, `ML.CENTROIDS`, `ML.PREDICT` | RFM (Recency, Frequency, Monetary) feature engineering from `thelook_ecommerce` order history into 4 interpretable customer segments |
| [Churn / Retention](churn_retention/) | `BOOSTED_TREE_CLASSIFIER` · `ML.EVALUATE`, `ML.CONFUSION_MATRIX`, `ML.GLOBAL_EXPLAIN`, `ML.EXPLAIN_PREDICT` | Real forward-looking order-lapse churn backtest on `thelook_ecommerce`, illustrating how richer features can lift accuracy/F1 while barely moving `roc_auc` when individual-level signal is weak |
| [GA4 Churn Prediction](ga4_churn_prediction/) | `BOOSTED_TREE_CLASSIFIER` · `ML.EVALUATE`, `ML.CONFUSION_MATRIX`, `ML.GLOBAL_EXPLAIN`, `ML.FEATURE_IMPORTANCE`, `ML.EXPLAIN_PREDICT` | Engagement-based churn from first-week Google Analytics 4 behavior (`roc_auc` `0.74–0.77`); this is the reference workflow operationalized across all 9 [Pipelines](../README.md#pipelines) |
| [Survival Analysis](survival_analysis/) | `LOGISTIC_REG` (+ `lifelines.CoxPHFitter`) · `ML.EVALUATE`, `ML.PREDICT`, `ML.WEIGHTS` | Pure SQL Kaplan-Meier curves and discrete-time person-period hazard modeling (`LOGISTIC_REG`) on GA4 time-to-first-purchase, paired with an external `lifelines` Cox Proportional Hazards benchmark |
| [Recommendation](recommendation/) | `MATRIX_FACTORIZATION` · `ML.EVALUATE`, `ML.RECOMMEND` | Batch top-N recommendation generation, comparison against a non-personalized popularity baseline (`0/10` overlap), and empirical cold-start fallback behavior (uses a temporary BigQuery Editions autoscale reservation created and removed inline) |

### Forecasting

| Workflow | Models / Functions Used | What It Shows |
|----------|-------------------------|---------------|
| [Regression-Based Forecasting](regression_based_forecasting/) | `LINEAR_REG`, `BOOSTED_TREE_REGRESSOR` · `ML.EVALUATE`, `ML.PREDICT` | Demand forecasting via calendar, lag, and direct multi-step (`LEAD`) features on Citi Bike ridership, comparing leaked, truncated, recursive, and direct horizons against `ARIMA_PLUS` |
| [Hierarchical Forecasting](hierarchical_forecasting/) | `ARIMA_PLUS` · `ML.FORECAST`, `ML.EVALUATE` | Built-in bottom-up reconciliation (`hierarchical_time_series_cols`) vs. custom top-down forecast-proportion disaggregation across a 4-level `State → County → City → Store` retail hierarchy |
| [ARIMA Rolling-Origin Backtesting](arima_backtesting/) | `ARIMA_PLUS`, `ARIMA_PLUS_XREG` · `ML.FORECAST`, `ML.EXPLAIN_FORECAST`, `ML.METRICS` | Multi-fold rolling-origin backtesting across 8 stores and 4 origins with reporting-lag embargoes, composite-ID training (`4.19x` faster, zero leakage), and overlapping US holiday diagnostics. `ARIMA_PLUS_XREG` reaches `7.48%` Weighted Absolute Percentage Error (`+4.69` Forecast Value Added points), and scale-aware out-of-fold calibration cuts holdout Winkler score `14.2%` |
| [Temporal Reconciliation, Weather Regressors & Market-Share Forecasting](temporal_and_share_forecasting/) | `ARIMA_PLUS`, `ARIMA_PLUS_XREG` · `ML.FORECAST`, `ML.ARIMA_COEFFICIENTS`, `ML.METRICS` | Pure-SQL weather, Fourier, and holiday-ramp regressors cut `ARIMA_PLUS_XREG` Weighted Absolute Percentage Error from `7.66%` to `1.66%`; Temporal Hierarchies for Forecasting (`THieF`) reconciles daily, weekly, and 4-week cadences (`3.64e-11` parity); and Centered Log-Ratio (`CLR`) softmax holds shares at `100.000%` with `0` negative days |

> **Cross-domain zero-shot & cold-start forecasting:** See [`Time Series Intelligence`](../../bigquery-ai/workflows/time_series_intelligence/), [`TimesFM Rolling-Origin Backtesting`](../../bigquery-ai/workflows/timesfm_backtesting/), and [`Cold-Start & Demand-Regime Forecasting`](../../bigquery-ai/workflows/cold_start_forecasting/) in `bigquery-ai` for `TimesFM 2.5` and covariate-aware `TimesFM 3.0` forecasting, single-query multi-fold backtesting on the identical 8-store panel, Syntetos-Boylan demand-regime pre-flight routing, and semantic donor warm-start for `< 14`-day launches.

### Causal inference and uplift

| Workflow | Models / Functions Used | What It Shows |
|----------|-------------------------|---------------|
| [Propensity Score Matching](propensity_score_matching/) | `LOGISTIC_REG` · `ML.EVALUATE`, `ML.PREDICT` | Observational treatment-effect estimation on `bigquery-public-data.samples.natality` using `LOGISTIC_REG` propensity scores, nearest-neighbor matching, and inverse-probability-of-treatment weighting (IPTW) in SQL |
| [Price Elasticity via Double ML](price_elasticity_dml/) | `LINEAR_REG`, `BOOSTED_TREE_REGRESSOR` · `ML.WEIGHTS`, `ML.PREDICT` | Native 5-fold cross-fitted Double Machine Learning across 1,130 Iowa liquor SKUs, removing distribution-breadth confounding (`~-1.4` naive elasticity vs. `~-0.7` DML-corrected) |
| [Uplift Modeling / CATE (T-Learner)](uplift_cate/) | `BOOSTED_TREE_CLASSIFIER` · `ML.PREDICT` | Two-model T-learner estimating per-session Conditional Average Treatment Effects (paid marketing vs. organic search on GA360) with segment heterogeneity and Qini targeting curves |
| [Difference-in-Differences](difference_in_differences/) | `LINEAR_REG` (+ `differences` Callaway-Sant'Anna) | Single-date DiD in native SQL (exposing the `AUTO_STRATEGY` vs. `NORMAL_EQUATION` convergence trap) alongside staggered-adoption TWFE failure modes corrected via Callaway-Sant'Anna |
| [Synthetic Control](synthetic_control/) | `LINEAR_REG` (+ `scipy.optimize` constrained weights) | Multi-donor counterfactual weighting comparing unconstrained `LINEAR_REG` against constrained convex weights (`82.4%` Georgia + `17.6%` Idaho) on the same state policy panel |
| [Causal Effect](causal_effect/) | `AI.CAUSAL_EFFECT` (Preview), `ARIMA_PLUS` · `ML.FORECAST`, `ML.ARIMA_EVALUATE`, `ML.EXPLAIN_FORECAST` | Exact dissection of `AI.CAUSAL_EFFECT` (bit-identical `ARIMA_PLUS` counterfactual, conservative cumulative SE ceiling, `id_cols` multiple-testing adjustment) and a 4-estimator comparison against naive, DiD, and Synthetic Control |

### Feature stores, embeddings, and production monitoring

| Workflow | Models / Functions Used | What It Shows |
|----------|-------------------------|---------------|
| [Feature Store](feature_store/) | `LOGISTIC_REG` · `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, `ML.EVALUATE`, `ML.WEIGHTS`, `ML.PREDICT` | Controlled point-in-time leakage measurement (`0.9387` leaky offline `roc_auc` collapsing to `0.5299` in production vs. `0.5194` honest), offline/online serving parity via `ML.FEATURES_AT_TIME`, and the `ML.EVALUATE` query-cache trap |
| [Unstructured Feature Store & Point-in-Time Embeddings](unstructured_feature_store/) | `BOOSTED_TREE_CLASSIFIER` · `AI.EMBED` (`embeddinggemma-300m`), `AI.GENERATE` (`gemini-3.8-flash`), `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, `ML.DISTANCE`, `ML.METRICS`, `gen_ai_stats` | Combines timestamped `AI.EMBED` vectors and `AI.GENERATE` signals with sparse tabular telemetry without leakage: fixes the `ARRAY<FLOAT64>` silent empty-array wipe (`85.1%` lost on one table) using two feature tables plus `LEFT JOIN`, lifting honest point-in-time `ROC-AUC` from `0.6670` to `0.8318` with `0.0` serving skew |
| [Embeddings As Features For Hierarchical Classification](embeddings_classification/) | `BOOSTED_TREE_CLASSIFIER` · `AI.EMBED`, `ML.EVALUATE`, `ML.PREDICT`, `VECTOR_SEARCH` | Retail product hierarchy classification three ways (pairwise classifier, direct multiclass classifier, zero-training `VECTOR_SEARCH`), showing the two simpler baselines beat the pairwise design on both accuracy and cost |
| [Model-Free Production Monitoring & FinOps](mlops_monitoring_finops/) | `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.BUCKETIZE`, `ML.METRICS`, `AI.AGG` (`gemini-3.8-flash`, `gemini-4-neon`), `gen_ai_stats` | Model-free monitoring on logged predictions with `0` `MODEL` objects: shows `1` outlier row causes a `4.0x` numeric Jensen-Shannon divergence jump stabilized by fixed-bin `ML.BUCKETIZE`, scores delayed labels with `ML.METRICS`, and compares `gemini-3.8-flash` (`$5.34`/1k runs) vs. `gemini-4-neon` (`$55.93`/1k) on typed `AI.AGG` triage |

> **Cross-domain search, multimodal & orchestration hubs:** See [`Enterprise Search, Reranking & FinOps`](../../bigquery-ai/workflows/enterprise_search_rerank/) and [`Insurance Claims Adjustment`](../../bigquery-ai/workflows/claims_adjustment/) in `bigquery-ai` for zero-training retrieval and multimodal `gen_ai_stats` pipelines, or move from logic to scheduled production jobs in [BigQuery ML Pipelines](../README.md#pipelines).

---

## Before you run one

- **One notebook at a time.** Every workflow writes into the same `bq_ml` dataset and shares a local Python environment. Running two concurrently can collide on temporary tables or models.
- **They create real resources and real charges.** Most workflows run under standard on-demand BigQuery pricing (and small Vertex AI token spend where `AI.*` functions appear); `recommendation/` creates and removes a temporary BigQuery Editions autoscale reservation inline. Every notebook ends with a `Cleanup` section that drops the tables and models it created while leaving the shared `bq_ml` dataset in place.
- **Restart & Run All is the intended way to run them.** Committed outputs record a full clean pass; partial cell re-runs can leave tables, query caches, or narration out of sync.

---

## Conventions every workflow follows

- **Self-contained data.** A workflow reads directly from `bigquery-public-data` or builds its own deterministic synthetic tables inline in SQL. Nothing depends on another notebook having run first.
- **Named tables and models.** Objects use a `workflow_{short}_{stage}` prefix so it is clear which workflow created them and at which step.
- **Bidirectional cross-references.** Every workflow overview includes `**Models used:**` and `**Functions used:**` links back to the corresponding deep-dive notebooks, and every linked model or function notebook lists the workflow under `**Featured in:**` — verified automatically by `uv run bigquery-data-science check-crossrefs` and `uv run bigquery-data-science check-counts`.
- **Closing comparison tables.** Workflows that compare multiple approaches end with a summary table closing on a `**Best for**` row.

Adding a workflow? The checklist and authoring conventions live in [PLANS.md](../PLANS.md).
