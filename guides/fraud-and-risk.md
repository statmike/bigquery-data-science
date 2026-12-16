[← All Practitioner Guides](README.md) · [Repository Home](../README.md)

# Fraud, Risk & Rare-Event Modeling — Practitioner Guide

## Who this is for and what you will learn

This guide is built for fraud modelers, risk analysts, and trust-and-safety engineers dealing with severe class imbalance where fraud or abuse accounts for well under one percent of traffic. Rare-event pipelines span both hubs: [`bigquery-ml/`](../bigquery-ml/README.md) gives you fast trained classifiers, Point-in-Time (`PIT`) feature joins, probability calibration, and drift monitoring, while [`bigquery-ai/`](../bigquery-ai/README.md) contributes zero-training `TabFM 1.1` re-ranking, text embeddings, and automated incident summaries. By the end of this track, you will know how to score rare events with honest Out-of-Time (`OOT`) metrics, pair a fast tree filter with a foundation model in a budget-safe cascade, calibrate risk probabilities for dollar-cost review decisions, and monitor live scoring logs without leakage.

## Pick your pace

Choose the reading order that fits your schedule, from a focused cascade walkthrough to an end-to-end production risk stack.

| Pace | Best for | Recommended notebook order |
| :--- | :--- | :--- |
| **30-minute live demo** | Risk leads and solution architects evaluating supervised fraud baselines, hybrid cascades, and dollar-cost calibration | [`anomaly_fraud_detection`](../bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.ipynb) → [`two_stage_fraud_cascade`](../bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb) → [`probability_calibration`](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb) |
| **Core practitioner path** | Data scientists comparing unsupervised detectors, boosted trees, `TabFM 1.1`, and Platt calibration on `OOT` splits | [`exploration`](../bigquery-ml/functions/exploration/exploration.ipynb) → [`evaluation`](../bigquery-ml/functions/evaluation/evaluation.ipynb) → [`anomaly_fraud_detection`](../bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.ipynb) → [`rare_fraud_detection`](../bigquery-ai/workflows/rare_fraud_detection/rare_fraud_detection.ipynb) → [`two_stage_fraud_cascade`](../bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb) → [`probability_calibration`](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb) |
| **Full production deep dive** | Engineering teams shipping point-in-time multimodal risk features and model-free production monitoring | Work through all four stages below in order, including [`unstructured_feature_store`](../bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb) and [`mlops_monitoring_finops`](../bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb) |

## Visual learning path

Blue blocks live in `bigquery-ml/`, green blocks live in `bigquery-ai/`, and amber blocks highlight cross-hub cascades and production monitoring.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    S1["Stage 1 — Profiling & Baselines<br/>ML.DESCRIBE_DATA · ML.METRICS<br/>anomaly_fraud_detection"]

    subgraph S2["Stage 2 — Zero-Shot & Hybrid Cascades"]
        direction TB
        S2A["rare_fraud_detection<br/>(TabFM 1.1 + Bayes Prior-Odds)"]
        S2B["two_stage_fraud_cascade<br/>(Boosted Tree 98% Filter → TabFM 2%)"]
        S2A --> S2B
    end

    S3["Stage 3 — Calibration & Thresholds<br/>probability_calibration (Platt Scaling)<br/>cross_validation (Fold Variance)"]

    subgraph S4["Stage 4 — Point-in-Time Features & Monitoring"]
        direction TB
        S4A["unstructured_feature_store<br/>(Two-Table PIT Embeddings)"]
        S4B["mlops_monitoring_finops<br/>(Drift · Delayed ML.METRICS · AI.AGG)"]
        S4A --- S4B
    end

    S1 --> S2 --> S3 --> S4

    style S2 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style S4 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef ml fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef ai fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef ops fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class S1,S3,S4A ml
    class S2A ai
    class S2B,S4B ops
```

## Ordered reading track

### Stage 1 — Profiling, imbalance metrics, and baseline detectors

Before fitting a risk model, inspect raw tables for hidden placeholder codes and verify that your evaluation SQL scores positive-class detection rather than majority-class accuracy. These notebooks establish model-free evaluation habits and pit unsupervised anomaly detectors against supervised trees, exposing how `auto_class_weights = TRUE` inflates predicted fraud probabilities.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Dataset exploration](../bigquery-ml/functions/exploration/exploration.ipynb)** | **BigQuery ML** | `ML.DESCRIBE_DATA`, `ML.CORRELATION` | Surfaces placeholder strings hiding behind zero null counts and reveals segment-level correlation shifts before feature engineering. |
| **[Model-free evaluation (`ML.METRICS`)](../bigquery-ml/functions/evaluation/evaluation.ipynb)** | **BigQuery ML + AI** | `ML.METRICS`, `ML.EVALUATE`, `AI.EVALUATE`, `LINEAR_REG`, `LOGISTIC_REG` | Evaluates any table of actual and predicted labels without needing a saved model object, and documents `BOOL` vs. `STRING` label scoring semantics. |
| **[Anomaly / Fraud Detection workflow](../bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.ipynb)** | **BigQuery ML** | `PCA`, `AUTOENCODER`, `BOOSTED_TREE_CLASSIFIER`, `ML.DETECT_ANOMALIES`, `ML.EVALUATE`, `ML.PREDICT`, `ML.ROC_CURVE` | Proves labels roughly triple recall over unsupervised detectors and fixes `4.3x` `auto_class_weights = TRUE` inflation via SQL Bayes recalibration (`-33.4%` Brier, `-41.4%` log loss). |
| **[`PCA` model deep dive](../bigquery-ml/models/pca/pca.ipynb)** | **BigQuery ML** | `PCA`, `ML.DETECT_ANOMALIES`, `ML.PRINCIPAL_COMPONENTS`, `ML.GENERATE_EMBEDDING` | Optional companion covering deterministic dimensionality reduction and reconstruction-based anomaly scoring. |
| **[`AUTOENCODER` model deep dive](../bigquery-ml/models/autoencoder/autoencoder.ipynb)** | **BigQuery ML** | `AUTOENCODER`, `ML.DETECT_ANOMALIES`, `ML.RECONSTRUCTION_LOSS`, `ML.GENERATE_EMBEDDING` | Optional companion explaining nonlinear dimensionality reduction, activation choices (`TANH` vs. dead `RELU`), and reconstruction thresholds. |
| **[`BOOSTED_TREE_CLASSIFIER` model deep dive](../bigquery-ml/models/boosted_tree_classifier/boosted_tree_classifier.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `ML.EVALUATE`, `ML.EXPLAIN_PREDICT`, `ML.GLOBAL_EXPLAIN`, `ML.FEATURE_IMPORTANCE`, `ML.ROC_CURVE` | Optional companion detailing XGBoost hyperparameters, split-based feature importance, and tree evaluation in BigQuery ML. |

**Watch out for:** Never report precision or recall from `ML.METRICS` or `AI.EVALUATE` without confirming your binary label column is `BOOL`; a `STRING` label silently macro-averages the rare positive class with the dominant negative class.

**Decision unlocked:** Determine when unlabeled anomaly detection is justified versus when even a modest labeled set makes supervised boosting far stronger.

### Stage 2 — Zero-shot rare-event scoring and two-stage hybrid cascades

Zero-training tabular foundation models like `TabFM 1.1` (`AI.PREDICT`) can spot complex fraud patterns quickly, yet scoring millions of routine rows with an AI model burns tokens unnecessarily, and uniform random sampling starves the context window of rare fraud examples. This stage shows how to build stratified contexts and apply SQL prior-odds adjustment, then combines a fast trained filter with `TabFM 1.1` so AI spend targets only the ambiguous review zone.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[`AI.PREDICT` deep dive](../bigquery-ai/functions/ai_predict/ai_predict.ipynb)** | **BigQuery AI** | `AI.PREDICT` (`TabFM 1.1`), `AI.EVALUATE` | Covers `TabFM 1.1` SQL syntax, label-type inference (`BOOL` vs. `STRING` vs. numeric), and ensemble latency behavior on structured tables. |
| **[Rare-Event Fraud Detection](../bigquery-ai/workflows/rare_fraud_detection/rare_fraud_detection.ipynb)** | **BigQuery ML + AI** | `AI.PREDICT` (`TabFM 1.1`), `AI.EVALUATE`, `AI.KEY_DRIVERS`, `ML.DESCRIBE_DATA`, `ML.METRICS` | Demonstrates standalone `TabFM 1.1` under `0.01%–0.025%` `OOT` fraud rates: stratified context, SQL Bayes recalibration, `LOG1P` tail scaling, live `n_ensembles` `gen_ai_stats` sweep, and counterfactual reason codes. |
| **[Two-Stage Rare-Event Fraud Cascade](../bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb)** | **BigQuery ML + AI** | `BOOSTED_TREE_CLASSIFIER`, `ML.PREDICT`, `ML.METRICS`, `AI.PREDICT` (`TabFM 1.1`) | Pairs a chronological Stage-1 tree filter clearing `98%` of routine rows at `$0.00` AI tokens with a Stage-2 `TabFM 1.1` grey-zone re-ranker (`0.7899` Precision-Recall AUC (`PR-AUC`), `25.6x` lower tokens, `4.5x` faster). |

**Related reference:** [Predictive AI reference guide](../skills/bigquery-ai/reference/predictive-ai.md) — summarizes `TabFM 1.1` scale limits (`80,000` sampled training rows, `128` features), `n_ensembles` token scaling, and why you should materialize `AI.PREDICT` outputs once before threshold sweeps.

**Watch out for:** Stratified sampling boosts positive prevalence inside the `TabFM 1.1` context window, which preserves ranking order (`PR-AUC`) but inflates raw probabilities until you apply Bayes prior-odds recalibration in SQL.

**Decision unlocked:** Deploy foundation-model ranking lift at warehouse scale while keeping per-transaction AI token spend under tight control.

### Stage 3 — Probability calibration and cost-sensitive thresholds

Strong ranking scores (`PR-AUC` or Receiver Operating Characteristic AUC (`ROC-AUC`)) order risky transactions correctly, but operational queues require real probabilities to weigh a `$15` manual review cost against expected fraud loss. Inflated probabilities from class reweighting trigger excessive false alerts and turn positive lift into net dollar loss. This stage calibrates raw scores into reliable risk estimates and checks variance when positive counts are tiny.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Probability Calibration & Cost-Sensitive Thresholding](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb)** | **BigQuery ML** | `BOOSTED_TREE_CLASSIFIER`, `LOGISTIC_REG`, `ML.PREDICT`, `ML.ROC_CURVE`, `ML.WEIGHTS`, `ML.METRICS` | Uses a strict chronological `Train` / `Cal` / `Test` split to compare `5.8x`-inflated scores, SQL Bayes inversion, and held-out Platt scaling, cutting Brier `-46.5%`, Expected Calibration Error (`ECE`) `25.8x`, and review loss `-48.1%`. |
| **[Cross-Validation workflow](../bigquery-ml/workflows/cross_validation/cross_validation.ipynb)** | **BigQuery ML** | `LOGISTIC_REG`, `ML.EVALUATE` | Implements deterministic five-fold hash cross-validation in pure SQL on credit-card fraud so you measure true fold-to-fold variance when positive counts are small. |

**Watch out for:** Never fit Platt scaling on the same training rows used to fit the base tree classifier; held-out chronological calibration splits prevent overconfident risk scores.

**Decision unlocked:** Convert raw classifier scores into calibrated probabilities that drive profitable operational review thresholds.

### Stage 4 — Point-in-time unstructured features and production monitoring

High-value risk clues often live inside dispute notes, merchant descriptions, or support tickets, yet careless joins leak future updates or silently overwrite earlier embedding arrays. Once in production, chargeback labels arrive weeks late, so teams need outlier-safe input drift checks immediately, delayed-label accuracy tracking afterward, and Financial Operations (`FinOps`) audits over AI triage spend.

| Notebook | Approach | Models & Functions | Why It Matters |
| :--- | :--- | :--- | :--- |
| **[Feature Store functions deep dive](../bigquery-ml/functions/feature_store/feature_store.ipynb)** | **BigQuery ML** | `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME` | Walks through sparse, dense, and entity-attribute-value tables, clarifying when `ignore_feature_nulls => TRUE` repairs sparse histories versus fabricating stale values. |
| **[Feature Store workflow](../bigquery-ml/workflows/feature_store/feature_store.ipynb)** | **BigQuery ML** | `LOGISTIC_REG`, `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, `ML.EVALUATE`, `ML.PREDICT` | Establishes the tabular `PIT` leakage baseline: a leaky latest-row join collapses from `0.9387` offline to `0.5299` in production while `PIT` joins keep scoring aligned. |
| **[Unstructured Feature Store & Point-in-Time Embeddings](../bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb)** | **BigQuery ML + AI** | `BOOSTED_TREE_CLASSIFIER`, `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, `AI.EMBED`, `AI.GENERATE`, `ML.DISTANCE`, `ML.METRICS` | Splits tabular telemetry and `ARRAY<FLOAT64>` embeddings into two feature tables with `LEFT JOIN`, eliminating `85.1%` silent empty-array wipes and lifting honest `PIT` `ROC-AUC` from `0.6670` to `0.8318`. |
| **[Model Monitoring deep dive](../bigquery-ml/functions/model_monitoring/model_monitoring.ipynb)** | **BigQuery ML** | `ML.VALIDATE_DATA_DRIFT`, `ML.VALIDATE_DATA_SKEW`, `ML.TFDV_DESCRIBE`, `ML.TFDV_VALIDATE` | Explains drift and skew mechanics, why naive `LIMIT` grabs trigger false alarms, and how numeric histograms react to extreme outliers. |
| **[Model-Free Production Monitoring & FinOps](../bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb)** | **BigQuery ML + AI** | `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.BUCKETIZE`, `ML.METRICS`, `AI.AGG` | Monitors logged predictions with zero `MODEL` objects: stabilizes a `4.0x` outlier-driven Jensen-Shannon divergence (`JSD`) jump with `ML.BUCKETIZE`, scores delayed labels, and audits `AI.AGG` triage spend in `gen_ai_stats` (`$5.34` vs. `$55.93` per 1,000 runs). |

**Related references:** [Feature Store & Temporal Joins](../skills/bigquery-mlops/reference/feature-store-and-temporal-joins.md) · [Monitoring, Drift & Evaluation](../skills/bigquery-mlops/reference/monitoring-drift-and-evaluation.md) · [Playbook 1 (Unstructured PIT Feature Store)](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-1--unstructured-featurization--point-in-time-join--supervised-model) · [Playbook 2 (Cascade & Distillation)](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-2--zero-shot-foundation-teacher--trained-student-distillation).

**Watch out for:** Storing `ARRAY<FLOAT64>` embeddings inside a single sparse feature table with `ignore_feature_nulls => TRUE` silently overwrites prior vectors with empty arrays; keep embeddings in a separate table joined with `LEFT JOIN`, and disable query caching when running before/after `ML.EVALUATE` checks.

**Decision unlocked:** Combine unstructured text signals safely with tabular features and catch production drift before delayed fraud labels arrive.

## Where to go next

- **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** — Operationalize your fraud cascade with Machine Learning Operations (`MLOps`) drift-gated retraining, model exports, and `FinOps` token quotas.
- **[Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI)](tabular-ml-and-foundation-models.md)** — Compare additional `CREATE MODEL` classifier families, reusable preprocessing transforms, ensembling, and teacher-to-student distillation.
- **Domain hubs:** Browse individual model and function notebooks in [`bigquery-ml/`](../bigquery-ml/README.md) and [`bigquery-ai/`](../bigquery-ai/README.md).
