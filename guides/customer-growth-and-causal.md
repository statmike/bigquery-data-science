[← All Practitioner Guides](README.md) · [Repository Home](../README.md)

# Customer Analytics, Churn, Pricing & Causal Lift — Practitioner Guide

## Who this is for and what you will learn

This guide is built for growth data scientists, marketing analysts, lifecycle product managers, and pricing economists working on customer data stored in BigQuery. Answering real growth questions — who your best customers are, who is about to disengage, why a business metric shifted, and whether a campaign or price change actually caused incremental lift — spans both [`bigquery-ml/`](../bigquery-ml/README.md) for trainable segmentation, retention, and causal estimators and [`bigquery-ai/`](../bigquery-ai/README.md) for zero-training driver diagnostics and unstructured support-ticket analysis. By following this track in order, you will move cleanly from descriptive customer cohorts to predictive retention scoring and honest causal impact measurement in SQL.

## Pick your pace

Choose a reading sequence based on how much time you have and whether you need a stakeholder walkthrough or a complete causal measurement toolkit.

| Pace | Best for | Recommended notebook order |
| :--- | :--- | :--- |
| **30-minute live demo** | Growth leaders, stakeholder reviews, or a customer Proof of Concept (`PoC`) tour | [`customer_segmentation`](../bigquery-ml/workflows/customer_segmentation/customer_segmentation.ipynb) → [`ga4_churn_prediction`](../bigquery-ml/workflows/ga4_churn_prediction/ga4_churn_prediction.ipynb) → [`metric_diagnostics`](../bigquery-ai/workflows/metric_diagnostics/metric_diagnostics.ipynb) → [`causal_effect`](../bigquery-ml/workflows/causal_effect/causal_effect.ipynb) |
| **Core practitioner path** | Analysts and data scientists shipping retention, targeting, and pricing models in SQL | [`customer_segmentation`](../bigquery-ml/workflows/customer_segmentation/customer_segmentation.ipynb) → [`ga4_churn_prediction`](../bigquery-ml/workflows/ga4_churn_prediction/ga4_churn_prediction.ipynb) → [`survival_analysis`](../bigquery-ml/workflows/survival_analysis/survival_analysis.ipynb) → [`ai_key_drivers`](../bigquery-ai/functions/ai_key_drivers/ai_key_drivers.ipynb) → [`uplift_cate`](../bigquery-ml/workflows/uplift_cate/uplift_cate.ipynb) → [`price_elasticity_dml`](../bigquery-ml/workflows/price_elasticity_dml/price_elasticity_dml.ipynb) |
| **Full production deep dive** | Lifecycle and experimentation teams building an end-to-end growth stack | Complete Stages 1 through 4 below in order, then add Machine Learning Operations (`MLOps`) drift checks, Financial Operations (`FinOps`) guardrails, and scheduled retraining via [Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md) |

## Visual learning path

Blue blocks live in `bigquery-ml/`, green blocks combine `bigquery-ai/` diagnostics, red blocks map the causal inference ladder, and amber marks the production scheduling handoff.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    S1["Stage 1 — Segmentation &amp; Recommendations<br/>customer_segmentation · kmeans · pca<br/>recommendation · matrix_factorization"]
    S2["Stage 2 — Retention &amp; Survival<br/>churn_retention · ga4_churn_prediction<br/>survival_analysis (Kaplan-Meier &amp; Hazard)"]
    S3["Stage 3 — Diagnostics &amp; Customer Signals<br/>metric_diagnostics · ai_key_drivers<br/>contribution_analysis · log_analysis"]

    subgraph S4["Stage 4 — The Causal Inference Ladder"]
        direction TB
        C1["4a. No Control Group<br/>causal_effect (AI.CAUSAL_EFFECT)"]
        C2["4b. Observational &amp; Panel Data<br/>propensity_score_matching · difference_in_differences<br/>synthetic_control"]
        C3["4c. Targeting &amp; Pricing Lift<br/>uplift_cate (CATE T-Learner)<br/>price_elasticity_dml (Double ML)"]
    end

    OPS["Production Handoff<br/>Point-in-Time Features, Drift Gates &amp; Pipelines<br/>(mlops-and-governance.md)"]

    S1 --> S2 --> S3
    S3 --> C1
    S3 --> C2
    S3 --> C3
    C1 --> OPS
    C2 --> OPS
    C3 --> OPS

    style S4 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef ml fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef ai fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef causal fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef ops fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class S1,S2 ml
    class S3 ai
    class C1,C2,C3 causal
    class OPS ops
```

## Ordered reading track

### Stage 1 — Segmentation and recommendations

Before predicting future churn or measuring campaign lift, you need a clean view of who your customers are and which products each cohort naturally buys. These notebooks pair Recency, Frequency, Monetary (`RFM`) feature engineering with unsupervised clustering, dimensionality reduction, and collaborative filtering.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Customer Segmentation workflow](../bigquery-ml/workflows/customer_segmentation/customer_segmentation.ipynb)** | **BigQuery ML** | `KMEANS`, `ML.STANDARD_SCALER`, `ML.EVALUATE`, `ML.CENTROIDS`, `ML.PREDICT` | Engineers `RFM` features from raw order history, scales them, and groups buyers into four interpretable business tiers. |
| **[`KMEANS` model deep dive](../bigquery-ml/models/kmeans/kmeans.ipynb)** | **BigQuery ML** | `KMEANS`, `ML.CENTROIDS`, `ML.DETECT_ANOMALIES`, `ML.STANDARD_SCALER`, `ML.EVALUATE` | Walks through centroid inspection and documents run-to-run initialization variance so you do not mistake seed drift for feature lift. |
| **[`PCA` model deep dive](../bigquery-ml/models/pca/pca.ipynb)** | **BigQuery ML** | `PCA`, `ML.PRINCIPAL_COMPONENTS`, `ML.PRINCIPAL_COMPONENT_INFO`, `ML.GENERATE_EMBEDDING`, `ML.DETECT_ANOMALIES` | Covers deterministic Principal Component Analysis (`PCA`) for compressing wide behavioral tables into compact customer vectors. |
| **[Recommendation workflow](../bigquery-ml/workflows/recommendation/recommendation.ipynb)** | **BigQuery ML** | `MATRIX_FACTORIZATION`, `ML.RECOMMEND`, `ML.EVALUATE` | Generates batch top-N recommendations, proves personalization against a popularity baseline, and inspects cold-start fallback for new users. |
| **[`MATRIX_FACTORIZATION` model deep dive](../bigquery-ml/models/matrix_factorization/matrix_factorization.ipynb)** | **BigQuery ML** | `MATRIX_FACTORIZATION`, `ML.RECOMMEND`, `ML.GENERATE_EMBEDDING`, `ML.WEIGHTS`, `VECTOR_SEARCH` | Details explicit and implicit feedback options and demonstrates provisioning and tearing down the temporary BigQuery Editions autoscale reservation. |

**Decision unlocked:** Choose `KMEANS` on `RFM` features when marketing teams need clear behavioral tiers, `PCA` when compressing wide attributes deterministically, and `MATRIX_FACTORIZATION` when item-level personalization must beat popularity.

### Stage 2 — Retention, churn, and time-to-event survival

Once customer cohorts are established, the next priority is spotting who is about to disengage and *when* a key lifecycle milestone is likely to happen. This stage contrasts sparse order-lapse churn against richer first-week Google Analytics 4 (`GA4`) behavioral features, then introduces survival analysis for censored timelines where customers have not yet converted or churned.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Churn / Retention workflow](../bigquery-ml/workflows/churn_retention/churn_retention.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.EVALUATE`, `ML.CONFUSION_MATRIX`, `ML.GLOBAL_EXPLAIN`, `ML.FEATURE_IMPORTANCE`, `ML.EXPLAIN_PREDICT` | Defines churn from order-history gaps and demonstrates why richer features can lift fixed-threshold accuracy while barely moving Receiver Operating Characteristic Area Under the Curve (`ROC-AUC`) when order signal is thin. |
| **[GA4 Churn Prediction workflow](../bigquery-ml/workflows/ga4_churn_prediction/ga4_churn_prediction.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.EVALUATE`, `ML.CONFUSION_MATRIX`, `ML.GLOBAL_EXPLAIN`, `ML.FEATURE_IMPORTANCE`, `ML.EXPLAIN_PREDICT` | Predicts 30-day disengagement from first-week `GA4` event behavior (`0.74–0.77` `ROC-AUC`) and serves as the reference workflow operationalized across production pipelines. |
| **[Survival Analysis workflow](../bigquery-ml/workflows/survival_analysis/survival_analysis.ipynb)** | **BigQuery ML** | `LOGISTIC_REG`, `ML.EVALUATE`, `ML.PREDICT`, `ML.WEIGHTS` | Answers *when* an event happens via SQL Kaplan-Meier curves and a discrete-time person-period hazard model on `GA4` time-to-first-purchase, paired with an external Cox Proportional Hazards benchmark. |

**Decision unlocked:** Use engagement events over order gaps whenever early behavioral telemetry exists, and step up to survival modeling whenever customer timelines are right-censored.

### Stage 3 — Metric diagnostics, key drivers, and support signals

Growth teams spend as much time explaining sudden metric swings as training predictive models. These notebooks span [`bigquery-ai/`](../bigquery-ai/README.md) and [`bigquery-ml/`](../bigquery-ml/README.md) to isolate which customer segments drove a period-over-period shift, summarize unstructured support tickets, and draw a clear boundary between descriptive attribution and causal proof.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Metric Diagnostics workflow](../bigquery-ai/workflows/metric_diagnostics/metric_diagnostics.ipynb)** | **BigQuery AI** | `AI.KEY_DRIVERS`, `AI.PREDICT`, `AI.CAUSAL_EFFECT`, `AI.GENERATE` | Explains why a metric moved between periods, projects forward, narrates drivers, and runs a placebo test proving why descriptive attribution stops short of causal claims. |
| **[`AI.KEY_DRIVERS` deep dive](../bigquery-ai/functions/ai_key_drivers/ai_key_drivers.ipynb)** | **BigQuery AI** | `AI.KEY_DRIVERS` | Demonstrates zero-training key-driver analysis in SQL for multi-dimensional comparisons with no `CREATE MODEL` step. |
| **[`CONTRIBUTION_ANALYSIS` model deep dive](../bigquery-ml/models/contribution_analysis/contribution_analysis.ipynb)** | **BigQuery ML** | `CONTRIBUTION_ANALYSIS`, `ML.GET_INSIGHTS`, `ML.EVALUATE` | Covers trainable contribution analysis across summable, ratio, and category metrics when you need persisted artifacts or wider dimension slices. |
| **[Log Analysis workflow](../bigquery-ai/workflows/log_analysis/log_analysis.ipynb)** | **BigQuery AI** | `AI.GENERATE_TABLE`, `AI.CLASSIFY`, `AI.SCORE`, `AI.AGG`, `AI.EMBED`, `VECTOR_SEARCH` | Classifies support tickets, scores escalation urgency, summarizes themes, and retrieves recurring customer issues by exact error code via hybrid search. |

**Decision unlocked:** Pick `AI.KEY_DRIVERS` for fast zero-training segment attribution, `CONTRIBUTION_ANALYSIS` when you need a persisted model or wider dimension cuts, and treat every driver readout as descriptive until validated causally.

### Stage 4 — The causal inference ladder

Predictive scores tell you who is likely to buy or churn, not whether a discount, campaign, or product change actually caused incremental lift. Climb this ladder according to the counterfactual your data supports — starting with a single time series when no control group exists, stepping into matched and multi-region panel designs when untreated groups are available, and finishing with segment-level uplift and pricing elasticity to guide Customer Lifetime Value (`LTV`) budgets.

| Data Design & Notebook | Approach | Models & Functions | Decision Unlocked & Caveat |
| :--- | :--- | :--- | :--- |
| **One treated series, no control group** — **[Causal Effect](../bigquery-ml/workflows/causal_effect/causal_effect.ipynb)** | **BigQuery ML + AI** | `AI.CAUSAL_EFFECT`, `ARIMA_PLUS`, `ML.FORECAST`, `ML.ARIMA_EVALUATE`, `ML.EXPLAIN_FORECAST` | Measures post-intervention gap against an `ARIMA_PLUS` counterfactual and compares side-by-side against naive pre/post and donor estimators. |
| **Observational users, no randomization** — **[Propensity Score Matching](../bigquery-ml/workflows/propensity_score_matching/propensity_score_matching.ipynb)** | **BigQuery ML** | `LOGISTIC_REG`, `ML.EVALUATE`, `ML.PREDICT` | Balances observed confounders via Propensity Score Matching (`PSM`) and Inverse Probability of Treatment Weighting (`IPTW`) in pure SQL. |
| **Treated vs. control, before & after** — **[Difference-in-Differences](../bigquery-ml/workflows/difference_in_differences/difference_in_differences.ipynb)** | **BigQuery ML** | `LINEAR_REG`, `ML.WEIGHTS` | Uses `optimize_strategy = 'NORMAL_EQUATION'` for clean single-date Difference-in-Differences (`DiD`), and fixes staggered Two-Way Fixed Effects (`TWFE`) bias via Callaway-Sant'Anna. |
| **One treated region, untreated donors** — **[Synthetic Control](../bigquery-ml/workflows/synthetic_control/synthetic_control.ipynb)** | **BigQuery ML** | `LINEAR_REG`, `ML.WEIGHTS` | Builds a weighted blend of untreated regions for geo marketing-lift tests, explaining where constrained convex optimization beats unconstrained SQL regression. |
| **Need to know *who* responds to an offer** — **[Uplift Modeling / CATE](../bigquery-ml/workflows/uplift_cate/uplift_cate.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.PREDICT` | Trains a two-model T-learner estimating per-session Conditional Average Treatment Effects (`CATE`) and ranks persuadable cohorts via Qini curves. |
| **Confounded price-volume history** — **[Price Elasticity via Double ML](../bigquery-ml/workflows/price_elasticity_dml/price_elasticity_dml.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_REGRESSOR`, `LINEAR_REG`, `ML.PREDICT`, `ML.WEIGHTS` | Runs 5-fold cross-fitted Double Machine Learning (`DML`) across Stock-Keeping Units (`SKUs`) to remove distribution-breadth confounding that inflates naive elasticity roughly twofold. |

**Decision unlocked:** Match the estimator strictly to your control-group structure, verify pre-period trends or covariate balance before trusting any lift number, and move from average effects to `CATE` or `DML` when budgets depend on heterogeneous customer response.

## Where to go next

- **[Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI)](tabular-ml-and-foundation-models.md)** — Compare trained SQL classifiers against zero-shot `TabFM 1.1`, cross-validation, ensembling, and probability calibration.
- **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** — Layer Machine Learning Operations (`MLOps`) point-in-time feature pipelines, automated drift detection, Financial Operations (`FinOps`) token controls, and scheduled retraining around churn or uplift models.
- **[Time-Series & Demand Forecasting](forecasting.md)** — Move from intervention lift to multi-fold demand forecasting and cold-start product launches.
- **Domain hubs & cross-skill playbooks:** Browse [`bigquery-ml/workflows/`](../bigquery-ml/workflows/README.md) and [`bigquery-ai/workflows/`](../bigquery-ai/workflows/README.md), or read [Playbook 3 in the Cross-Skill Playbooks](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-3--quantitative-model--causal-attribution--generative-executive-brief) for pairing quantitative attribution with generative executive briefs.
