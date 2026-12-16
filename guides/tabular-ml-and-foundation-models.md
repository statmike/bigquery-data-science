[← All Practitioner Guides](README.md) · [Repository Home](../README.md)

# Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI) — Practitioner Guide

## Who this is for and what you will learn

This guide is written for data scientists, analytics engineers, and machine learning practitioners building structured regression and classification models directly on BigQuery tables. Today you face a clear architectural choice in SQL: train a persisted model artifact in [`bigquery-ml/`](../bigquery-ml/README.md) with baked-in preprocessing, tuning, and explainability, or call zero-shot `AI.PREDICT` with the Tabular Foundation Model (`TabFM 1.1`) in [`bigquery-ai/`](../bigquery-ai/README.md) with no `CREATE MODEL` step at all. Following this sequence gives you a practical blueprint from raw data profiling through algorithm selection, rigorous validation, distillation, probability calibration, and production explainability.

## Pick your pace

Use the table below to choose an executive comparison, a practical modeling workflow, or the complete model-family bake-off.

| Pace | Best for | Recommended notebook order |
| :--- | :--- | :--- |
| **30-minute live demo** | Architects and teams comparing trained BigQuery ML against zero-shot `TabFM 1.1` | [`exploration`](../bigquery-ml/functions/exploration/exploration.ipynb) → [`boosted_tree_classifier`](../bigquery-ml/models/boosted_tree_classifier/boosted_tree_classifier.ipynb) → [`tabular_prediction`](../bigquery-ai/workflows/tabular_prediction/tabular_prediction.ipynb) → [`probability_calibration`](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb) |
| **Core practitioner path** | Data scientists shipping accurate, calibrated, explainable tabular models in SQL | [`exploration`](../bigquery-ml/functions/exploration/exploration.ipynb) → [`logistic_regression`](../bigquery-ml/models/logistic_regression/logistic_regression.ipynb) → [`boosted_tree_classifier`](../bigquery-ml/models/boosted_tree_classifier/boosted_tree_classifier.ipynb) → [`tabular_prediction`](../bigquery-ai/workflows/tabular_prediction/tabular_prediction.ipynb) → [`cross_validation`](../bigquery-ml/workflows/cross_validation/cross_validation.ipynb) → [`probability_calibration`](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb) → [`evaluation`](../bigquery-ml/functions/evaluation/evaluation.ipynb) |
| **Full production deep dive** | Teams standardizing preprocessing, multi-family benchmarks, ensembles, and distillation | Complete Stages 1 through 5 below in order, then add Machine Learning Operations (`MLOps`) and Financial Operations (`FinOps`) guardrails via [Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md) |

## Visual learning path

Blue blocks live in `bigquery-ml/`, green marks zero-shot tabular foundation models in `bigquery-ai/`, red highlights post-baseline validation and calibration, and amber closes the scoring and explainability loop.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    S1["Stage 1 — Profiling &amp; Feature Engineering<br/>exploration · scalers · encoding · bucketizing<br/>feature_engineering · text · transform_only"]
    DEC{"Choose Modeling Engine<br/>Persisted SQL training vs. zero-shot AI"}

    S2["Stage 2 — Trained CREATE MODEL<br/>Linear/Logistic · Boosted Trees · Random Forest<br/>DNN · Wide &amp; Deep · AutoML Tables"]
    S3["Stage 3 — Zero-Shot TabFM 1.1<br/>ai_predict · ai_evaluate<br/>tabular_prediction head-to-head benchmark"]

    S4["Stage 4 — Validate, Combine &amp; Calibrate<br/>cross_validation · ensembling<br/>teacher_student_distillation · probability_calibration"]
    S5["Stage 5 — Score, Explain &amp; Tune<br/>ML.METRICS · ML.PREDICT<br/>Explainability &amp; Hyperparameter Tuning"]

    S1 --> DEC
    DEC -->|"High scale / deterministic"| S2
    DEC -->|"Fast baseline / &lt;= 80k rows"| S3
    S2 --> S4
    S3 --> S4
    S4 --> S5

    classDef ml fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef ai fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef gate fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef ops fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class S1,S2 ml
    class S3 ai
    class DEC,S4 gate
    class S5 ops
```

## Ordered reading track

### Stage 1 — Data profiling and feature engineering

Strong tabular models start by catching hidden placeholder strings, extreme outliers, and silent category drops before training begins. These model-free `ML.*` notebooks show how each preprocessing function behaves standalone and inside a `TRANSFORM(...)` clause, plus how `TRANSFORM_ONLY` freezes preprocessing statistics for reuse. Completing this stage prevents training-serving skew and exposes default traps such as `frequency_threshold = 5` on encoders and text functions.

- **[Exploration (`ML.DESCRIBE_DATA` & `ML.CORRELATION`)](../bigquery-ml/functions/exploration/exploration.ipynb)** — Profiles distributions (catching placeholder strings like `' ?'` that null counts miss) and slices segmented rank correlations across cohorts.
- **[Scalers](../bigquery-ml/functions/scalers/scalers.ipynb)** — Compares `ML.STANDARD_SCALER`, `ML.MIN_MAX_SCALER`, `ML.MAX_ABS_SCALER`, `ML.ROBUST_SCALER`, and `ML.NORMALIZER`, demonstrating why `ML.ROBUST_SCALER` stays stable under injected outliers.
- **[Encoding](../bigquery-ml/functions/encoding/encoding.ipynb)** — Covers `ML.ONE_HOT_ENCODER`, `ML.LABEL_ENCODER`, and `ML.MULTI_HOT_ENCODER`, showing how low-frequency categories fall into the unknown bucket by default.
- **[Bucketizing](../bigquery-ml/functions/bucketizing/bucketizing.ipynb)** — Discretizes continuous and string inputs with `ML.BUCKETIZE`, `ML.QUANTILE_BUCKETIZE`, and `ML.HASH_BUCKETIZE` and clarifies outer-bin behavior on `exclude_boundaries`.
- **[Feature Engineering](../bigquery-ml/functions/feature_engineering/feature_engineering.ipynb)** — Demonstrates `ML.IMPUTER`, `ML.FEATURE_CROSS`, and `ML.POLYNOMIAL_EXPAND`, documenting which `TRANSFORM` functions prevent `EXPORT MODEL` later.
- **[Text Features](../bigquery-ml/functions/text/text.ipynb)** — Turns tokenized text into tabular columns via `ML.NGRAMS`, `ML.TF_IDF`, and `ML.BAG_OF_WORDS` with zero external language-model spend.
- **[`TRANSFORM_ONLY` model deep dive](../bigquery-ml/models/transform_only/transform_only.ipynb)** — Saves chained imputation, scaling, and encoding as a standalone artifact applied via `ML.TRANSFORM`, proving why downstream models mispredict silently if serving inputs skip `ML.TRANSFORM`.

**Decision unlocked:** Bake preprocessing inside `CREATE MODEL ... TRANSFORM(...)` when a single model owns the transform, or isolate it in `TRANSFORM_ONLY` when multiple downstream models must share identical frozen statistics.

### Stage 2 — Core trained `CREATE MODEL` families

Once your features are verified, choose a model family matched to data volume, interpretability requirements, and training latency. Each classifier pair and regressor pair below runs on a shared dataset so you can compare speed, accuracy, and tuning rules apples-to-apples, backed by the [Comparison Tables](../bigquery-ml/reference/comparison-tables.md).

| Model family | Classification notebook | Regression notebook | When to choose it |
| :--- | :--- | :--- | :--- |
| **Linear & Logistic** | [`logistic_regression`](../bigquery-ml/models/logistic_regression/logistic_regression.ipynb) | [`linear_regression`](../bigquery-ml/models/linear_regression/linear_regression.ipynb) | Fast, interpretable baseline with `ML.WEIGHTS` and significance tests (`ML.ADVANCED_WEIGHTS`). |
| **Boosted Trees (XGBoost)** | [`boosted_tree_classifier`](../bigquery-ml/models/boosted_tree_classifier/boosted_tree_classifier.ipynb) | [`boosted_tree_regressor`](../bigquery-ml/models/boosted_tree_regressor/boosted_tree_regressor.ipynb) | Default structured-data workhorse; captures non-linear interactions and exposes `ML.FEATURE_IMPORTANCE`. |
| **Random Forest** | [`random_forest_classifier`](../bigquery-ml/models/random_forest_classifier/random_forest_classifier.ipynb) | [`random_forest_regressor`](../bigquery-ml/models/random_forest_regressor/random_forest_regressor.ipynb) | Single-pass bagged tree ensemble; pin `xgboost_version = '2.1'` because older defaults lower accuracy. |
| **Deep Neural Network (`DNN`)** | [`dnn_classifier`](../bigquery-ml/models/dnn_classifier/dnn_classifier.ipynb) | [`dnn_regressor`](../bigquery-ml/models/dnn_regressor/dnn_regressor.ipynb) | Dense numerical or embedding-rich tables; includes an honest debugging walkthrough from failure to convergence. |
| **Wide & Deep** | [`wide_and_deep_classifier`](../bigquery-ml/models/wide_and_deep_classifier/wide_and_deep_classifier.ipynb) | [`wide_and_deep_regressor`](../bigquery-ml/models/wide_and_deep_regressor/wide_and_deep_regressor.ipynb) | Combines linear memorization of sparse feature crosses with deep generalization on dense signals. |
| **AutoML Tables** | [`automl_classifier`](../bigquery-ml/models/automl_classifier/automl_classifier.ipynb) | [`automl_regressor`](../bigquery-ml/models/automl_regressor/automl_regressor.ipynb) | Managed Vertex AI architecture search when you have 1,000+ rows and multi-hour compute budget. |

**Decision unlocked:** Start with linear or logistic regression to establish an interpretable floor, move to boosted trees as your default tabular contender, and reserve neural networks or AutoML for cases where trees plateau.

### Stage 3 — Zero-shot `TabFM 1.1` vs. trained models

Before investing hours in feature crosses or tree tuning, test whether Google's built-in Tabular Foundation Model (`TabFM 1.1`) already clears your accuracy bar in one SQL query. This stage teaches how `AI.PREDICT` learns in-context from a training table, how `n_ensembles` trades accuracy against token billing, and where `TabFM 1.1`'s ceiling hands work back to `CREATE MODEL`.

| Decision criterion | Zero-shot `AI.PREDICT` (`TabFM 1.1`) | Trained `CREATE MODEL` (`bigquery-ml/`) |
| :--- | :--- | :--- |
| **Training scale & schema** | Samples up to `80,000` training rows, `128` features, and `10` classes inline | Trains across millions of rows, wide feature sets, and high-cardinality multiclass targets |
| **Serving cost & speed** | Fast prototype with no `CREATE MODEL` setup; incurs per-token billing scaling linearly with `n_ensembles` | One-time training compute; deterministic `ML.PREDICT` batch scoring at zero AI token cost |
| **Artifacts & portability** | Ephemeral inline inference; materialize outputs once and score via `ML.METRICS` | Persisted model object supporting `EXPORT MODEL`, Vertex AI Model Registry, and `ML.EXPLAIN_PREDICT` |

- **[`AI.PREDICT` deep dive](../bigquery-ai/functions/ai_predict/ai_predict.ipynb)** — Runs zero-shot regression and classification with pinned `model => 'TabFM 1.1'` and shows how `n_ensembles` affects accuracy and token spend.
- **[`AI.EVALUATE` deep dive](../bigquery-ai/functions/ai_evaluate/ai_evaluate.ipynb)** — Covers the tabular evaluation branch and explains why materializing `AI.PREDICT` once and scoring via `ML.METRICS` avoids paying twice for token inference.
- **[Zero-Shot Tabular Prediction workflow](../bigquery-ai/workflows/tabular_prediction/tabular_prediction.ipynb)** — Benchmarks `TabFM 1.1` head-to-head against `LINEAR_REG` and `BOOSTED_TREE_REGRESSOR` on identical `FARM_FINGERPRINT` splits (`241.5 g` Mean Absolute Error (`MAE`) vs. `243.2 g` and `264.4 g`), then narrates key drivers.
- **[Predictive AI reference guide](../skills/bigquery-ai/reference/predictive-ai.md)** — Summarizes `TabFM 1.1` limits, token metering, and verified quirks.

**Decision unlocked:** Start with pinned `TabFM 1.1` for an instant zero-training benchmark whenever your dataset fits within `80,000` rows and `128` features, then move to `CREATE MODEL` when you need deterministic batch scoring at scale, model export, or row-level Shapley explanations.

### Stage 4 — Validation, ensembling, distillation, and calibration

A single holdout split and raw class probabilities are rarely safe enough for production decisions. These four workflows cover the engineering guardrails that turn a decent baseline into a reliable system: honest fold-to-fold variance estimates, leakage-free stacking, distilling Large Language Model (`LLM`) labels into zero-token classifiers, and calibrating probabilities for dollar-cost thresholds. Completing this stage prevents overfit selection, runaway token bills, and money-losing decision cutoffs.

- **[Cross-Validation workflow](../bigquery-ml/workflows/cross_validation/cross_validation.ipynb)** — Hand-rolls deterministic 5-fold cross-validation via `FARM_FINGERPRINT` because `CREATE MODEL` supports single holdout splits only, revealing true fold-to-fold Receiver Operating Characteristic Area Under the Curve (`ROC-AUC`) spread.
- **[Ensembling workflow](../bigquery-ml/workflows/ensembling/ensembling.ipynb)** — Stacks `LOGISTIC_REG`, `BOOSTED_TREE_CLASSIFIER`, and `RANDOM_FOREST_CLASSIFIER` across a leakage-free three-way `TRAIN`/`VALIDATE`/`TEST` split and tests whether stacking actually beats free simple averaging.
- **[Teacher-to-Student Distillation workflow](../bigquery-ml/workflows/teacher_student_distillation/teacher_student_distillation.ipynb)** — Bootstraps training labels on a small slice with zero-shot `AI.CLASSIFY`, then trains deterministic `ML.TF_IDF` and `embeddinggemma-300m` `LOGISTIC_REG` students that score millions of rows at zero AI serving-token cost.
- **[Probability Calibration & Cost-Sensitive Thresholding](../bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb)** — Corrects class-weight probability inflation on an Out-of-Time (`OOT`) split via inline SQL Bayes inversion and held-out `LOGISTIC_REG` Platt scaling, slashing Expected Calibration Error (`ECE`) and dollar review loss.

**Decision unlocked:** Verify stability across five deterministic folds, calibrate whenever `auto_class_weights = TRUE` or downsampling distorts probabilities, and distill teacher labels whenever scoring scales into the millions.

### Stage 5 — Model-free evaluation, serving, explainability, and hyperparameter tuning

The final stage closes the loop on scoring, auditing, and refining tabular models before operational handoff. Use model-free `ML.METRICS` to score trained BigQuery ML models alongside materialized `TabFM 1.1` or external predictions, verify local and global explanations before stakeholder review, and apply hyperparameter tuning only after feature engineering and split design are locked.

- **[Model-Free Evaluation (`ML.METRICS`)](../bigquery-ml/functions/evaluation/evaluation.ipynb)** — Scores any materialized table of actuals and predictions with no `MODEL` argument, exposing the verified `BOOL` (positive-class binary) vs. `STRING` (macro-averaged) precision and recall contract.
- **[Prediction & Serving (`ML.PREDICT`)](../bigquery-ml/reference/model-lifecycle-functions.md#mlpredict)** — Reference contract for pass-through columns, automatic `TRANSFORM` replay, and binary cutoffs, demonstrated live in [`logistic_regression`](../bigquery-ml/models/logistic_regression/logistic_regression.ipynb).
- **[Explainability (`ML.EXPLAIN_PREDICT`, `ML.GLOBAL_EXPLAIN`, `ML.FEATURE_IMPORTANCE`)](../bigquery-ml/reference/model-lifecycle-functions.md#explainability-functions-mlexplain_predict-mlglobal_explain-mlfeature_importance)** — Covers row-level Shapley attributions, training-time `enable_global_explain = TRUE` rules, and tree split importance, walked end-to-end in [`boosted_tree_classifier`](../bigquery-ml/models/boosted_tree_classifier/boosted_tree_classifier.ipynb).
- **[Hyperparameter Tuning & Trial Inspection](../bigquery-ml/setup/README.md#hyperparameter-tuning)** — Explains `NUM_TRIALS`, `HPARAM_TUNING_OBJECTIVES`, search ranges, and [inspecting trial winners via `ML.TRIAL_INFO`](../bigquery-ml/reference/model-lifecycle-functions.md#mltrial_info).

**Decision unlocked:** Standardize model comparison on materialized `ML.METRICS` tables, set `enable_global_explain = TRUE` at training time when audits require global attributions, and tune hyperparameters only after locking a leak-free evaluation split.

## Where to go next

- **[Fraud, Risk & Rare-Event Modeling](fraud-and-risk.md)** — Handle severe class imbalance with Precision-Recall AUC (`PR-AUC`), prior-odds recalibration, and two-stage cascades routing grey-zone rows to `TabFM 1.1`.
- **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** — Layer Machine Learning Operations (`MLOps`) point-in-time feature stores, model export/import, drift monitoring, Financial Operations (`FinOps`) token budgets, and automated retraining pipelines.
- **[Customer Analytics, Churn, Pricing & Causal Lift](customer-growth-and-causal.md)** — Apply tabular classifiers and regressors to retention, survival analysis, uplift targeting, and price elasticity.
- **Domain hubs & skill references:** Browse [`bigquery-ml/`](../bigquery-ml/README.md), [`bigquery-ai/`](../bigquery-ai/README.md), [Classification Models](../skills/bigquery-ml/reference/classification.md), and [Regression Models](../skills/bigquery-ml/reference/regression.md).
