[← All Practitioner Guides](README.md) · [Repository Home](../README.md)

# Production MLOps, Feature Stores, Monitoring & FinOps — Practitioner Guide

## Who this is for and what you will learn

This guide is written for Machine Learning Operations (`MLOps`) engineers, data platform architects, and analytics engineers taking BigQuery ML and BigQuery AI prototypes into unattended production. Operating models reliably requires solving four seams that isolated model notebooks skip: leak-free Point-in-Time (`PIT`) feature retrieval, model portability across BigQuery and Vertex AI, distribution drift alongside Identity and Access Management (`IAM`) and Generative AI Financial Operations (`FinOps`) controls, and choosing an orchestrator matched to your team. Every stage pairs runnable notebooks in [`bigquery-ml/`](../bigquery-ml/README.md) with verified architecture guides in [`skills/bigquery-mlops/`](../skills/bigquery-mlops/SKILL.md) so you can graduate cleanly from one SQL script to enterprise-governed pipelines.

## Pick your pace

Choose a reading sequence matched to your current operational priority — from a quick governance tour to a side-by-side pipeline evaluation.

| Pace | Best for | Recommended notebook order |
| :--- | :--- | :--- |
| **30-minute live demo** | Platform leads reviewing leakage prevention, drift monitoring, FinOps, and native scheduling | [`feature_store` workflow](../bigquery-ml/workflows/feature_store/feature_store.ipynb) → [`mlops_monitoring_finops`](../bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb) → [`bigquery_pipelines`](../bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb) |
| **Core practitioner path** | Engineers operationalizing a BigQuery ML or BigQuery AI workload cleanly | [`feature_store` functions](../bigquery-ml/functions/feature_store/feature_store.ipynb) → [`unstructured_feature_store`](../bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb) → [`export`](../bigquery-ml/models/export/export.ipynb) → [`model_monitoring`](../bigquery-ml/functions/model_monitoring/model_monitoring.ipynb) → [`mlops_monitoring_finops`](../bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb) → [`sql_scripting`](../bigquery-ml/pipelines/sql_scripting/sql_scripting.ipynb) → [`dataform`](../bigquery-ml/pipelines/dataform/dataform.ipynb) |
| **Full production deep dive** | Enterprise platform teams comparing hybrid serving, IAM lockdown, and every orchestration tier | Complete Stages 1 through 4 below in order, comparing every orchestrator on the identical reference churn workflow |

## Visual learning path

Blue covers point-in-time feature stores, green covers model portability and hybrid serving, red covers drift and FinOps governance, and amber arranges orchestrators from SQL-native scripts to enterprise Airflow and Kubeflow.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    S1["Stage 1 — Point-in-Time Feature Stores<br/>ML.ENTITY_FEATURES_AT_TIME · ML.FEATURES_AT_TIME<br/>Leakage audits &amp; two-table embedding joins"]
    S2["Stage 2 — Portability &amp; Hybrid Serving<br/>TRANSFORM_ONLY · EXPORT MODEL<br/>Imported (ONNX / XGBoost / TensorFlow) · REMOTE Endpoints"]
    S3["Stage 3 — Drift, Metrics, IAM &amp; FinOps<br/>ML.VALIDATE_DATA_DRIFT · ML.METRICS<br/>AI.AGG triage · gen_ai_stats &amp; IAM caps"]

    subgraph S4["Stage 4 — Production Orchestration (Lightest to Heaviest)"]
        direction TB
        O1["SQL-Native<br/>sql_scripting · scheduled_queries"]
        O2["Analytics &amp; Serverless DAGs<br/>dataform · bigquery_pipelines<br/>dbt · cloud_workflows"]
        O3["Enterprise ML &amp; Airflow<br/>vertex_kfp · composer_airflow<br/>airflow_with_kfp"]
    end

    S1 --> S2 --> S3
    S3 --> O1
    S3 --> O2
    S3 --> O3

    style S4 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef store fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef serve fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef gov fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef orch fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class S1 store
    class S2 serve
    class S3 gov
    class O1,O2,O3 orch
```

## Ordered reading track

### Stage 1 — Point-in-time feature stores and leakage audits

Most silent production regressions start during training-set assembly, when a latest-row join leaks future activity into historical labels. These notebooks show how BigQuery's native temporal functions enforce Point-in-Time (`PIT`) correctness across sparse event streams, dense snapshots, Entity-Attribute-Value (`EAV`) tables, and unstructured embedding histories with no separate feature store to provision. Completing this stage gives you deterministic offline/online serving parity and a controlled audit proving whether an existing pipeline suffers from future leakage.

- **[Feature Store functions deep dive](../bigquery-ml/functions/feature_store/feature_store.ipynb)** — Teaches `ML.ENTITY_FEATURES_AT_TIME` and `ML.FEATURES_AT_TIME`, proving `ignore_feature_nulls` is determined by table shape rather than trial-and-error tuning, and documenting the cold-start inner-join drop and `QUALIFY` alias-shadowing traps.
- **[Feature Store workflow](../bigquery-ml/workflows/feature_store/feature_store.ipynb)** — Measures temporal leakage live: a leaky latest-row join posts `0.9387` offline Receiver Operating Characteristic Area Under the Curve (`ROC-AUC`) that collapses to `0.5299` on real serving features, while documenting the post-retrain `ML.EVALUATE` query-cache trap.
- **[Unstructured Feature Store & Point-in-Time Embeddings](../bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb)** — Keeps sparse tabular telemetry and `AI.EMBED` `ARRAY<FLOAT64>` histories in two separate feature tables joined with `LEFT JOIN`, preventing silent empty-array wipes and lifting honest Out-of-Time (`OOT`) `ROC-AUC` from `0.6670` to `0.8318` with zero serving skew.
- **[Feature Store & Temporal Joins reference](../skills/bigquery-mlops/reference/feature-store-and-temporal-joins.md)** — Decision rules for temporal SQL joins and syncing BigQuery tables to Vertex AI Feature Store when sub-10ms online lookups are needed.

**Decision unlocked:** Set `ignore_feature_nulls => TRUE` only on sparse event tables, split `ARRAY<FLOAT64>` embeddings into a dedicated history table joined with `LEFT JOIN`, and run the three-way leakage audit before trusting offline accuracy.

### Stage 2 — Model portability, registry, and hybrid serving

Production teams rarely train and serve every model inside a single runtime. This stage covers packaging reusable preprocessing pipelines, exporting BigQuery ML models to Cloud Storage, importing external Open Neural Network Exchange (`ONNX`), XGBoost, TensorFlow, or TensorFlow Lite (`TFLite`) models for zero-endpoint SQL scoring, and invoking live Vertex AI endpoints from BigQuery.

Completing this stage clarifies when a model belongs inside BigQuery's inference engine versus behind a dedicated GPU or custom container endpoint, and documents the verified compatibility rules that prevent silent serialization failures.

- **[`TRANSFORM_ONLY` model deep dive](../bigquery-ml/models/transform_only/transform_only.ipynb)** — Freezes `ML.IMPUTER`, scaler, and encoder statistics into a reusable `TRANSFORM_ONLY` artifact applied via `ML.TRANSFORM`, showing why downstream models silently mispredict if serving inputs skip `ML.TRANSFORM`.
- **[Export Model deep dive](../bigquery-ml/models/export/export.ipynb)** — Writes TensorFlow SavedModels and XGBoost Boosters to Cloud Storage via `EXPORT MODEL` (pinning `xgboost_version = '2.1'` so modern `model.ubj` loads cleanly), verifies local execution outside BigQuery, and covers Vertex AI Model Registry sync.
- **[Imported Models deep dive](../bigquery-ml/models/imported/imported.ipynb)** — Brings external `TENSORFLOW`, `TENSORFLOW_LITE`, `ONNX`, and `XGBOOST` artifacts into BigQuery for native `ML.PREDICT` with no connection or hourly endpoint bill, capturing exact ONNX opset/intermediate-representation pins and `.ubj`/`.json` extension rules.
- **[Remote Models deep dive](../bigquery-ml/models/remote/remote.ipynb)** — Walks the full round trip from `EXPORT MODEL` to a live Vertex AI Endpoint called from SQL via `REMOTE WITH CONNECTION`, documenting Identity and Access Management (`IAM`) propagation retries and clean endpoint teardown.
- **[Model Registry, Export & Serving reference](../skills/bigquery-mlops/reference/model-registry-export-and-serving.md)** — Summarizes the train-vs-serve matrix, artifact size limits, and the verified export-and-upload workaround for Vertex AI endpoint deployment.

**Decision unlocked:** Import artifacts under size limits directly into BigQuery to avoid hourly endpoint spend, pin `xgboost_version = '2.1'` before exporting boosted trees, and reserve `REMOTE WITH CONNECTION` for GPU or custom-container endpoints.

### Stage 3 — Drift monitoring, model-free evaluation, IAM, and Generative AI FinOps

Whether a model is trained in BigQuery ML, powered by BigQuery AI foundation models, or served externally and logged back to BigQuery, you can govern it from one SQL observability and cost-control plane. Before automating jobs, align your Identity and Access Management (`IAM`) model with the function class you run so analysts never receive overly broad Vertex AI permissions.

| Credential mode | How permissions work | Best fit & key guardrail |
| :--- | :--- | :--- |
| **Built-in BigQuery Compute** | Caller needs BigQuery job and dataset roles only; runs inside BigQuery slots | Native `CREATE MODEL`, `ML.*` monitoring/metrics, `AI.FORECAST`, `AI.PREDICT`, and `embeddinggemma-300m`; no connection needed |
| **End-User Credentials (`EUC`)** | Forwards the caller's OAuth identity to downstream AI services | Interactive `AI.*` queries and `EUC`-only functions (`AI.RANK`, `AI.TRANSLATE`); jobs lasting 48+ hours hit token expiry |
| **Delegated `CLOUD_RESOURCE` Connection** | Caller gets connection-scoped `roles/bigquery.connectionUser`; only the connection service account holds Vertex AI roles | Production batch jobs, `REMOTE` endpoints, and isolating analysts from direct Vertex AI API access; Authorized Views do not bypass connection permissions |

- **[Model Monitoring deep dive](../bigquery-ml/functions/model_monitoring/model_monitoring.ipynb)** — Exercises `ML.VALIDATE_DATA_SKEW`, `ML.VALIDATE_DATA_DRIFT`, and TensorFlow Data Validation (`TFDV`) functions, showing why unordered `LIMIT` grabs trigger false alarms and why a single extreme value can distort numeric Jensen-Shannon Divergence (`JSD`).
- **[Model-Free Evaluation (`ML.METRICS`)](../bigquery-ml/functions/evaluation/evaluation.ipynb)** — Scores saved prediction tables with zero `MODEL` object required (surviving `DROP MODEL` and covering external or `AI.PREDICT` logs), noting `BOOL` vs. `STRING` metric semantics.
- **[Model-Free Production Monitoring & FinOps](../bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb)** — Monitors logged predictions with zero `MODEL` objects: stabilizes outlier-induced numeric `JSD` jumps with fixed-bin `ML.BUCKETIZE`, scores delayed labels via `ML.METRICS`, and audits typed `AI.AGG` triage spend in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.
- **[Monitoring, Drift & Evaluation reference](../skills/bigquery-mlops/reference/monitoring-drift-and-evaluation.md)** — Unified observability blueprint covering native BigQuery ML, BigQuery AI, and external Vertex AI or Cloud Run models.
- **[Governance, IAM & FinOps reference](../skills/bigquery-mlops/reference/governance-iam-and-finops.md)** — Covers connection-scoped `IAM` lockdown, daily Generative AI token quotas, Custom Organization Policies, `gen_ai_stats` chargeback queries, and reservation billing guardrails.

**Decision unlocked:** Pair `ML.VALIDATE_DATA_DRIFT` with `ML.DESCRIBE_DATA` or fixed-bin `ML.BUCKETIZE` so single outliers cannot trigger false alarms, and audit `gen_ai_stats` with `statement_type != 'SCRIPT'` to track reasoning and foundation-model token spend accurately.

### Stage 4 — Production orchestration from SQL-native to managed Airflow and Kubeflow

Every pipeline notebook below operationalizes the identical Google Analytics 4 (`GA4`) behavioral churn workflow ([GA4 Churn Prediction](../bigquery-ml/workflows/ga4_churn_prediction/ga4_churn_prediction.ipynb)) so you can compare operational overhead, quality gating, query-cache bypass syntax (`useQueryCache`), and teardown cost head-to-head. Start with the lightest tier that meets your team's Git governance and Directed Acyclic Graph (`DAG`) needs rather than defaulting straight to heavy cluster orchestration.

| Tier | Orchestrator notebook | Key mechanism & best fit |
| :--- | :--- | :--- |
| **SQL-Native** | **[SQL Scripting](../bigquery-ml/pipelines/sql_scripting/sql_scripting.ipynb)** | Procedural SQL (`DECLARE`/`IF`) checking drift, conditionally retraining, and alerting via `SELECT ERROR()` with zero external tools. |
| **SQL-Native** | **[Scheduled Queries](../bigquery-ml/pipelines/scheduled_queries/scheduled_queries.ipynb)** | Runs the unmodified SQL script on a schedule via BigQuery Data Transfer Service with native email failure notifications. |
| **Analytics DAG** | **[Dataform](../bigquery-ml/pipelines/dataform/dataform.ipynb)** | Git-versioned Dataform SQLX dependency graph (`hasOutput: true`) where failing `ML.EVALUATE` assertions block downstream scoring tables. |
| **Analytics DAG** | **[BigQuery Pipelines](../bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb)** | BigQuery Studio native pipelines adding zero-cost SQL unit tests, mixed SQL + Colab Enterprise notebook tasks, governance preservation, and automatic lineage. |
| **Analytics DAG** | **[dbt](../bigquery-ml/pipelines/dbt/dbt.ipynb)** | Defines a reusable `bqml_model` materialization macro and runs `dbt build` so failing upstream tests automatically skip downstream scoring models. |
| **Serverless Cloud** | **[Cloud Workflows](../bigquery-ml/pipelines/cloud_workflows/cloud_workflows.ipynb)** | Declarative YAML orchestration across separate BigQuery jobs with explicit `useQueryCache: false` and near-zero serverless cost. |
| **ML-Native** | **[Vertex AI Pipelines (KFP)](../bigquery-ml/pipelines/vertex_kfp/vertex_kfp.ipynb)** | Kubeflow Pipelines (`KFP`) v2 using prebuilt BigQuery ML components, `dsl.If` quality gates, and automatic Vertex ML Metadata lineage. |
| **Enterprise Airflow** | **[Managed Airflow (Cloud Composer)](../bigquery-ml/pipelines/composer_airflow/composer_airflow.ipynb)** | Managed Airflow Gen 3 pairing `BigQueryInsertJobOperator`, `BranchPythonOperator`, and Airflow cross-communication (`XCom`) for enterprise platforms. |
| **Meta-Orchestration** | **[Airflow + Vertex AI Pipelines (KFP)](../bigquery-ml/pipelines/airflow_with_kfp/airflow_with_kfp.ipynb)** | Triggers the Vertex AI `KFP` pipeline from Managed Airflow via `RunPipelineJobOperator` so platform teams schedule while ML teams own pipeline internals. |

**Decision unlocked:** Disable the BigQuery query cache on every post-retrain evaluation check (passing the string `'false'` in Vertex AI `KFP` components), and step up from SQL-native schedules to Dataform, BigQuery Pipelines, or Airflow only when multi-step lineage or cross-service gates require it.

For cross-engine query-cache bypass rules, BigQuery AI incremental document and embedding refreshes, and paid-infrastructure teardown checklists, read the **[Orchestration & Pipelines reference](../skills/bigquery-mlops/reference/orchestration-and-pipelines.md)**.

## Where to go next

- **[Time-Series & Demand Forecasting](forecasting.md)** — Schedule rolling-origin forecast backtesting, interval calibration, and regime-routing pipelines.
- **[Fraud, Risk & Rare-Event Modeling](fraud-and-risk.md)** — Combine unstructured point-in-time feature stores with calibrated two-stage fraud cascades and drift monitoring.
- **[Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI)](tabular-ml-and-foundation-models.md)** — Revisit preprocessing, model selection, distillation, and calibration before deploying to production.
- **Domain hubs & skill references:** Browse [BigQuery ML Pipelines](../bigquery-ml/README.md#pipelines), [`bigquery-ml/`](../bigquery-ml/README.md), [`bigquery-ai/`](../bigquery-ai/README.md), and the [`bigquery-mlops` Agent Skill](../skills/bigquery-mlops/SKILL.md).
