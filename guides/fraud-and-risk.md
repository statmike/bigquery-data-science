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

- **[Dataset exploration](../bigquery-ml/functions/exploration/exploration.ipynb)** — Uses `ML.DESCRIBE_DATA` and `ML.CORRELATION` to surface placeholder strings that hide behind zero null counts and reveal segment-level correlation shifts before feature engineering.
- **[Model-free evaluation (`ML.METRICS`)](../bigquery-ml/functions/evaluation/evaluation.ipynb)** — Evaluates any table of actual and predicted labels without needing a saved model object, and documents how `BOOL` vs. `STRING` label types silently switch precision and recall between binary and macro-averaged scoring.
- **[Anomaly / Fraud Detection workflow](../bigquery-ml/workflows/anomaly_fraud_detection/anomaly_fraud_detection.ipynb)** — Benchmarks unsupervised Principal Component Analysis (`PCA`) and `AUTOENCODER` (`ML.DETECT_ANOMALIES`) against supervised `BOOSTED_TREE_CLASSIFIER` on labeled credit-card fraud, proving labels roughly triple recall and fixing `4.3x` `auto_class_weights = TRUE` probability inflation via inline SQL Bayes recalibration (`-33.4%` Brier score, `-41.4%` log loss).
- **[`PCA` model deep dive](../bigquery-ml/models/pca/pca.ipynb)** — Optional companion covering deterministic dimensionality reduction and reconstruction-based `ML.DETECT_ANOMALIES` scoring.
- **[`AUTOENCODER` model deep dive](../bigquery-ml/models/autoencoder/autoencoder.ipynb)** — Optional companion explaining nonlinear dimensionality reduction, activation choices (`TANH` vs. dead `RELU` units), and reconstruction thresholds.
- **[`BOOSTED_TREE_CLASSIFIER` model deep dive](../bigquery-ml/models/boosted_tree_classifier/boosted_tree_classifier.ipynb)** — Optional companion detailing XGBoost hyperparameters, split-based feature importance, and tree evaluation in BigQuery ML.

**Watch out for:** Never report precision or recall from `ML.METRICS` or `AI.EVALUATE` without confirming your binary label column is `BOOL`; a `STRING` label silently macro-averages the rare positive class with the dominant negative class.

**Decision unlocked:** Determine when unlabeled anomaly detection is justified versus when even a modest labeled set makes supervised boosting far stronger.

### Stage 2 — Zero-shot rare-event scoring and two-stage hybrid cascades

Zero-training tabular foundation models like `TabFM 1.1` (`AI.PREDICT`) can spot complex fraud patterns quickly, yet scoring millions of routine rows with an AI model burns tokens unnecessarily, and uniform random sampling starves the context window of rare fraud examples. This stage shows how to build stratified contexts and apply SQL prior-odds adjustment, then combines a fast trained filter with `TabFM 1.1` so AI spend targets only the ambiguous review zone.

- **[`AI.PREDICT` deep dive](../bigquery-ai/functions/ai_predict/ai_predict.ipynb)** — Covers `TabFM 1.1` SQL syntax, label-type inference (`BOOL` vs. `STRING` vs. numeric), and ensemble latency behavior on structured tables.
- **[Rare-Event Fraud Detection](../bigquery-ai/workflows/rare_fraud_detection/rare_fraud_detection.ipynb)** — Demonstrates standalone `TabFM 1.1` under `0.01%–0.025%` `OOT` fraud rates: stratified context sampling, inline SQL Bayes prior-odds recalibration, `LOG1P` tail scaling for skewed amounts, a live `n_ensembles` token-cost sweep in `gen_ai_stats`, and counterfactual reason codes.
- **[Two-Stage Rare-Event Fraud Cascade](../bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb)** — Pairs a chronological Stage-1 `BOOSTED_TREE_CLASSIFIER` that clears `98%` of routine transactions at `$0.00` AI token cost with a Stage-2 `TabFM 1.1` re-ranker on the uncertain `Top 2%` grey zone, reaching `0.7899` Precision-Recall AUC (`PR-AUC`) at `25.6x` lower live token spend and `4.5x` faster execution.
- **[Predictive AI reference guide](../skills/bigquery-ai/reference/predictive-ai.md)** — Summarizes `TabFM 1.1` scale limits (`80,000` sampled training rows, `128` features), `n_ensembles` token scaling, and why you should materialize `AI.PREDICT` outputs once before threshold sweeps.

**Watch out for:** Stratified sampling boosts positive prevalence inside the `TabFM 1.1` context window, which preserves ranking order (`PR-AUC`) but inflates raw probabilities until you apply Bayes prior-odds recalibration in SQL.

**Decision unlocked:** Deploy foundation-model ranking lift at warehouse scale while keeping per-transaction AI token spend under tight control.

### Stage 3 — Probability calibration and cost-sensitive thresholds

Strong ranking scores (`PR-AUC` or Receiver Operating Characteristic AUC (`ROC-AUC`)) order risky transactions correctly, but operational queues require real probabilities to weigh a `$15` manual review cost against expected fraud loss. Inflated probabilities from class reweighting trigger excessive false alerts and turn positive lift into net dollar loss. This stage calibrates raw scores into reliable risk estimates and checks variance when positive counts are tiny.

- **[Probability Calibration & Cost-Sensitive Thresholding](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb)** — Uses a strict chronological `Train` / `Cal` / `Test` split to compare `5.8x`-inflated `auto_class_weights = TRUE` scores, zero-fit SQL Bayes inversion, and held-out `LOGISTIC_REG` Platt scaling, cutting Brier score `-46.5%`, Expected Calibration Error (`ECE`) `25.8x`, and total review loss `-48.1%` where raw scores lose money.
- **[Cross-Validation workflow](../bigquery-ml/workflows/cross_validation/cross_validation.ipynb)** — Implements deterministic five-fold hash cross-validation in pure SQL on credit-card fraud so you can measure true fold-to-fold variance whenever a single holdout split holds very few positive cases.

**Watch out for:** Never fit Platt scaling on the same training rows used to fit the base tree classifier; held-out chronological calibration splits prevent overconfident risk scores.

**Decision unlocked:** Convert raw classifier scores into calibrated probabilities that drive profitable operational review thresholds.

### Stage 4 — Point-in-time unstructured features and production monitoring

High-value risk clues often live inside dispute notes, merchant descriptions, or support tickets, yet careless joins leak future updates or silently overwrite earlier embedding arrays. Once in production, chargeback labels arrive weeks late, so teams need outlier-safe input drift checks immediately, delayed-label accuracy tracking afterward, and Financial Operations (`FinOps`) audits over AI triage spend.

- **[Feature Store functions deep dive](../bigquery-ml/functions/feature_store/feature_store.ipynb)** — Walks through `ML.ENTITY_FEATURES_AT_TIME` and `ML.FEATURES_AT_TIME` across sparse, dense, and entity-attribute-value tables, clarifying when `ignore_feature_nulls => TRUE` repairs sparse histories versus fabricating stale values.
- **[Feature Store workflow](../bigquery-ml/workflows/feature_store/feature_store.ipynb)** — Establishes the tabular `PIT` leakage baseline by showing a leaky latest-row join collapse from `0.9387` offline to `0.5299` in production, while `ML.ENTITY_FEATURES_AT_TIME` and `ML.FEATURES_AT_TIME` keep offline and online scoring aligned.
- **[Unstructured Feature Store & Point-in-Time Embeddings](../bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb)** — Joins timestamped `AI.EMBED` vectors and `AI.GENERATE` text signals with sparse tabular telemetry across two separate feature tables via `ML.ENTITY_FEATURES_AT_TIME` and `LEFT JOIN`, eliminating `85.1%` silent `ARRAY<FLOAT64>` empty-array wipes and lifting honest `PIT` `ROC-AUC` from `0.6670` to `0.8318` with zero serving skew.
- **[Model Monitoring deep dive](../bigquery-ml/functions/model_monitoring/model_monitoring.ipynb)** — Explains `ML.VALIDATE_DATA_DRIFT` and `ML.VALIDATE_DATA_SKEW` mechanics, including why naive `LIMIT` sampling triggers false alarms and how numeric histogram binning reacts to extreme outliers.
- **[Model-Free Production Monitoring & FinOps](../bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb)** — Monitors logged predictions with zero `MODEL` objects: stabilizes a `4.0x` outlier-driven Jensen-Shannon divergence (`JSD`) jump in `ML.VALIDATE_DATA_DRIFT` using fixed-bin `ML.BUCKETIZE`, tracks delayed-label accuracy with `ML.METRICS`, and audits typed `AI.AGG` incident triage in `gen_ai_stats` (`$5.34` per 1,000 runs on `gemini-3.8-flash` vs. `$55.93` on `gemini-4-neon`).
- **[Feature Store & Temporal Joins reference](../skills/bigquery-mlops/reference/feature-store-and-temporal-joins.md)** — Quick decision guide for dense vs. sparse temporal tables and cold-start `LEFT JOIN` handling.
- **[Monitoring, Drift & Evaluation reference](../skills/bigquery-mlops/reference/monitoring-drift-and-evaluation.md)** — Summarizes drift metrics, delayed-label scoring patterns, and query-cache safeguards for scheduled monitoring jobs.
- **[Cross-Skill Playbook 1 (Unstructured PIT Feature Store)](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-1--unstructured-featurization--point-in-time-join--supervised-model)** — Captures the full two-table temporal join architecture and serving parity checklist.
- **[Cross-Skill Playbook 2 (Cascade & Distillation)](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-2--zero-shot-foundation-teacher--trained-student-distillation)** — Summarizes the two-stage fraud cascade and calibration handoff across skills.

**Watch out for:** Storing `ARRAY<FLOAT64>` embeddings inside a single sparse feature table with `ignore_feature_nulls => TRUE` silently overwrites prior vectors with empty arrays; keep embeddings in a separate table joined with `LEFT JOIN`, and disable query caching when running before/after `ML.EVALUATE` checks.

**Decision unlocked:** Combine unstructured text signals safely with tabular features and catch production drift before delayed fraud labels arrive.

## Where to go next

- **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** — Operationalize your fraud cascade with Machine Learning Operations (`MLOps`) drift-gated retraining, model exports, and `FinOps` token quotas.
- **[Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI)](tabular-ml-and-foundation-models.md)** — Compare additional `CREATE MODEL` classifier families, reusable preprocessing transforms, ensembling, and teacher-to-student distillation.
- **Domain hubs:** Browse individual model and function notebooks in [`bigquery-ml/`](../bigquery-ml/README.md) and [`bigquery-ai/`](../bigquery-ai/README.md).
