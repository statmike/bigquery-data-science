---
name: bigquery-mlops
description: "Use when operationalizing, deploying, registering, exporting, importing, serving, monitoring, governing, or scheduling BigQuery ML (ML.*), BigQuery AI (AI.*), or external models logging to BigQuery — across 9 production orchestrators (Scheduled Queries, Dataform, BigQuery Pipelines, Cloud Workflows, dbt, Vertex AI KFP, Managed Airflow), Vertex AI Model Registry, EXPORT/IMPORT MODEL (XGBoost, ONNX, TensorFlow), REMOTE endpoints, drift/skew monitoring (ML.VALIDATE_DATA_DRIFT, ML.METRICS), point-in-time feature stores (ML.ENTITY_FEATURES_AT_TIME), and enterprise IAM isolation, FinOps gen_ai_stats telemetry, GenAI daily token quotas, Custom Org Policies, and reservation billing guardrails."
metadata:
  version: "0.15.1"
---

# BigQuery MLOps & Production Operations (`bigquery-mlops`)

BigQuery MLOps operationalizes **three distinct production workloads** using one unified SQL and GCP control plane:

1. **Native BigQuery ML Models (`CREATE MODEL` + `ML.*`)** — scheduled drift checks, conditional retraining, model-registry versioning, artifact export/import, and point-in-time feature serving.
2. **BigQuery AI Foundation Workflows (`AI.*`, `VECTOR_SEARCH`, `ML.PROCESS_DOCUMENT`)** — recurring batch enrichment (`AI.CLASSIFY`, `AI.SCORE`, `AI.TRANSLATE`, `AI.GENERATE_TABLE`), scheduled `AI.FORECAST` / `AI.DETECT_ANOMALIES` runs, incremental `AI.PARSE_DOCUMENT` (`raw-docai`) + `AI.CHUNK_DOCUMENT` + `AI.EMBED` + `ALTER VECTOR INDEX` maintenance, and `ARRAY<FLOAT64>` embedding drift monitoring.
3. **External Models Logging to BigQuery (Vertex AI Endpoints, Cloud Run, GKE, Vendor APIs)** — because `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.METRICS`, and `ML.FEATURES_AT_TIME` operate directly on **BigQuery tables with no `MODEL` object required**, BigQuery serves as a zero-infrastructure monitoring, evaluation, and feature-store plane for models served anywhere that log inference requests and ground-truth labels to BigQuery.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    subgraph WORKLOADS["1. Production Workloads Backing Into BigQuery Tables"]
        direction LR
        W_BQML["<b>Native BQML Models</b><br/>CREATE MODEL + ML.PREDICT / ML.FORECAST"]
        W_BQAI["<b>BigQuery AI Pipelines</b><br/>AI.GENERATE* · AI.CLASSIFY · AI.EMBED · AI.FORECAST"]
        W_EXT["<b>External Models (Vertex / Cloud Run / GKE)</b><br/>Inference Request-Response Logs in BigQuery"]
        W_BQML ~~~ W_BQAI ~~~ W_EXT
    end

    subgraph PILLARS["2. Operational Pillars 1–4 (Feature Store, Registry/Serving &amp; Universal Monitoring)"]
        direction LR
        P_FS["<b>Pillar 1: Point-in-Time Feature Store</b><br/>ML.ENTITY_FEATURES_AT_TIME<br/>ML.FEATURES_AT_TIME · Vertex Feature Store"]
        P_REG["<b>Pillar 2: Registry, Export &amp; Serving</b><br/>model_registry='VERTEX_AI' · EXPORT / IMPORT<br/>REMOTE WITH CONNECTION · TRANSFORM_ONLY"]
        P_MON["<b>Pillars 3 &amp; 4: Drift &amp; Evaluation</b><br/>ML.VALIDATE_DATA_DRIFT · ML.DESCRIBE_DATA<br/>ML.VALIDATE_DATA_SKEW · ML.METRICS"]
        P_FS ~~~ P_REG ~~~ P_MON
    end

    subgraph ORCH["3. Pillar 5 — Production Orchestration Across 9 GCP &amp; SQL Engines"]
        direction LR
        O_SQL["<b>BigQuery-Native SQL (2)</b><br/>sql_scripting (Procedural SQL)<br/>scheduled_queries (DTS Cron + Alert)"]
        O_DAG["<b>Declarative SQL DAGs (3)</b><br/>dataform · bigquery_pipelines<br/>dbt (Custom Model Macro + Tests)"]
        O_CP["<b>Serverless &amp; ML Control Plane (4)</b><br/>cloud_workflows · vertex_kfp<br/>composer_airflow · airflow_with_kfp"]
        O_SQL ~~~ O_DAG ~~~ O_CP
    end

    WORKLOADS --> PILLARS --> ORCH

    style WORKLOADS fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style PILLARS fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style ORCH fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef data fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef config fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    classDef compute fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    class W_BQML,W_BQAI,W_EXT data
    class P_FS,P_REG,P_MON config
    class O_SQL,O_DAG,O_CP compute
```

## Decision Tree (Lens 1 → Lens 2)

1. **Are you scheduling or orchestrating a multi-step ML or AI workflow** (drift check → conditional `CREATE OR REPLACE MODEL` retrain → `ML.EVALUATE` gate → batch `ML.PREDICT` / `AI.*` scoring, or incremental `AI.EMBED` refresh)?
   - Choose among the **9 production orchestrators** (`sql_scripting`, `scheduled_queries`, `dataform`, `bigquery_pipelines`, `cloud_workflows`, `dbt`, `vertex_kfp`, `composer_airflow`, `airflow_with_kfp`) → see [`reference/orchestration-and-pipelines.md`](reference/orchestration-and-pipelines.md).
2. **Are you registering a model in Vertex AI Model Registry, exporting a BQML model to GCS, importing an external ONNX/XGBoost/TensorFlow/TFLite model into BigQuery, or calling a custom Vertex AI Endpoint via `REMOTE WITH CONNECTION`?**
   - See [`reference/model-registry-export-and-serving.md`](reference/model-registry-export-and-serving.md).
3. **Are you monitoring feature/embedding/prediction drift (`ML.VALIDATE_DATA_DRIFT`, `ML.VALIDATE_DATA_SKEW`), profiling Syntetos-Boylan demand regimes (Average Demand Interval `ADI` and Squared Coefficient of Variation `CV²`) with volume-pooled Weighted Absolute Percentage Error (`WAPE`) and Mean Absolute Scaled Error (`MASE`), running rolling-origin forecast backtest scorecards (`v_fva_waterfall`, `v_horizon_decay`, `v_bias_exceptions`) and out-of-fold interval calibration, or computing accuracy metrics (`ML.METRICS`, `ML.EVALUATE`, `AI.EVALUATE`) on saved prediction tables — including predictions logged from external Vertex AI or microservice endpoints?**
   - See [`reference/monitoring-drift-and-evaluation.md`](reference/monitoring-drift-and-evaluation.md).
4. **Are you assembling leak-free point-in-time training sets (`ML.ENTITY_FEATURES_AT_TIME`), serving low-latency online/batch feature vectors (`ML.FEATURES_AT_TIME` or Vertex AI Feature Store), or auditing a pipeline for training/serving skew?**
   - See [`reference/feature-store-and-temporal-joins.md`](reference/feature-store-and-temporal-joins.md).
5. **Are you locking down least-privilege connection-scoped IAM (withholding `roles/aiplatform.user` from analysts, checking Authorized View / EUC-only boundaries), enforcing Custom Org Policies on `bigquery.googleapis.com/Model` or Iceberg RLS/CLS, auditing `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (tokens, `thoughts_token_count`, `cost_optimization_stats`), or setting daily GenAI token quotas and `disable_on_demand_billing` / reservation guardrails?**
   - See [`reference/governance-iam-and-finops.md`](reference/governance-iam-and-finops.md).

## Composing With Sister Skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`)

| When Your MLOps Task Needs... | Combine `bigquery-mlops` With... | Why & Where to Look |
| --- | --- | --- |
| Choosing which `CREATE MODEL` estimator to train or tune inside a retraining pipeline | **[`bigquery-ml`](../bigquery-ml/SKILL.md)** | `bigquery-mlops` owns the orchestration, drift gate, registry, governance, and serving topology; `bigquery-ml` owns the 23 model types (`classification.md`, `regression.md`, `unsupervised-and-specialized.md`). |
| Orchestrating, monitoring, or auditing spend on `AI.GENERATE*`, `AI.CLASSIFY`, `AI.EMBED`, `VECTOR_SEARCH`, `AI.SEARCH`, `AI.RANK`, `AI.FORECAST`, or `AI.PREDICT` | **[`bigquery-ai`](../bigquery-ai/SKILL.md)** | `bigquery-ai` owns foundation-model prompt/schema design, RRF hybrid search + reranking, and pinned endpoints (`skills/pinned-models.json`); `bigquery-mlops` schedules them, locks down connection IAM, audits `gen_ai_stats` spend, monitors drift, and scores saved predictions via `ML.METRICS`. |
| Multi-stage hybrid architectures (e.g., `AI.EMBED` featurization → `ML.ENTITY_FEATURES_AT_TIME` → `BOOSTED_TREE_*` → `AI.AGG` drift alert summary) | **[`bigquery-data-science`](../bigquery-data-science/SKILL.md)** | Read [`../bigquery-data-science/reference/cross-skill-playbooks.md`](../bigquery-data-science/reference/cross-skill-playbooks.md) for 7 end-to-end multi-skill playbooks and the unified 44-workflow + 9-pipeline index. |

## Tool Wrapper & Generator Rules (SQL + Python Control Plane)

- **Always Bypass the Query Cache After Retraining or Table Replacement**: Any orchestrator or notebook running `ML.EVALUATE`, `ML.METRICS`, or `ML.VALIDATE_DATA_DRIFT` after `CREATE OR REPLACE MODEL` (or `CREATE OR REPLACE TABLE`) must disable the BigQuery query cache. Use `useQueryCache: false` in `google-cloud-bigquery` / Cloud Workflows / Airflow `BigQueryInsertJobOperator`, and use the **string `'false'`** in `google_cloud_pipeline_components` Vertex KFP ops (whose JSON cleaner silently strips boolean `False`).
- **Pin `xgboost_version = '2.1'` for Exportable Tree Models**: Whenever a `BOOSTED_TREE_*` or `RANDOM_FOREST_*` model may be exported via `EXPORT MODEL` or registered to Vertex AI, set `xgboost_version = '2.1'` at training time so BigQuery emits modern `model.ubj` instead of legacy `0.9` `model.bst`.
- **Use 3-Argument Model-Free `ML.VALIDATE_DATA_DRIFT` for Universal Monitoring**: The 3-argument signature `ML.VALIDATE_DATA_DRIFT(TABLE baseline, TABLE comparison, STRUCT(...))` requires no `MODEL` object, no Cloud Resource Connection, and no Vertex AI Model Registry registration — making it work identically on BQML features, `AI.*` outputs/embeddings, and external Vertex AI / Cloud Run inference logs.
- **Enforce Real Infrastructure Teardown**: Every script or notebook that provisions billable control-plane resources (Vertex AI Endpoints, Vertex AI Feature Store online serving nodes, Managed Airflow environments + their orphaned GCS buckets, or temporary `ENTERPRISE` autoscale reservations) must include explicit teardown commands.

## Reviewer Verification Checklist & Rubric

Before returning any MLOps SQL, DAG, workflow YAML, or Python pipeline code, verify against this checklist:

- [ ] **No Leaky `GROUP BY` Feature Joins or Unified `ARRAY<FLOAT64>` Wipes**: Training set assembly over time-varying features uses `ML.ENTITY_FEATURES_AT_TIME` (never `GROUP BY entity_id` latest-row joins), sets `ignore_feature_nulls` to match table shape (`TRUE` for sparse/EAV updates, `FALSE` for dense snapshots), keeps `ARRAY<FLOAT64>` embedding histories in a separate feature table joined via `LEFT JOIN` (avoiding the silent `[]` overwrite), and re-joins the label on `(entity_id, feature_timestamp)`.
- [ ] **No Unordered `LIMIT` Sampling in Drift/Skew Checks**: Baseline and serving comparison slices passed to `ML.VALIDATE_DATA_DRIFT` or `ML.VALIDATE_DATA_SKEW` use deterministic time windows or `WHERE RAND() < p` (never `SELECT * FROM ... LIMIT N` without `ORDER BY`, which manufactures false skew alarms on storage-clustered tables).
- [ ] **Numeric Drift Range Check Included**: When alerting on numeric `JENSEN_SHANNON_DIVERGENCE` in `ML.VALIDATE_DATA_DRIFT`, pair it with `ML.DESCRIBE_DATA` (`min`/`max`) or `ML.BUCKETIZE` with fixed split points so a single outlier shifting the 10-bucket histogram grid does not trigger a false retrain.
- [ ] **`ML.METRICS` Label & Prediction Type Parity**: Callers of `ML.METRICS` (and `AI.EVALUATE`) cast binary labels/predictions deliberately (`BOOL` scores positive-class binary precision/recall; `STRING` scores 2-class macro-averaged precision/recall) and materialize inputs to a `TABLE` rather than an inline `(QUERY)` to avoid internal error `80038528`.
- [ ] **Safe Vertex AI Endpoint Deployment Path**: Do not rely on `model_registry = 'VERTEX_AI'` + direct one-click endpoint deploy for `LOGISTIC_REG` (which bakes in a broken Sampled-Shapley `explanationSpec`); use `EXPORT MODEL` → `aiplatform.Model.upload()` → `endpoint.deploy()` when serving online via Vertex AI Endpoints.
- [ ] **Connection-Scoped IAM & FinOps Telemetry Discipline**: Never grant `roles/aiplatform.user` to human analysts when enforcing connection isolation, remember that Authorized Views do **not** bypass `bigquery.connections.use` (probed live `2026-12-01`), and always filter `WHERE statement_type != 'SCRIPT'` when summing `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (including `thoughts_token_count`).

## Cross-Cutting Empirical Gotchas

- **Authorized Views do NOT delegate `bigquery.connections.use` (`403 Access Denied`)**: Probed live `2026-12-01` — an Authorized View wrapping `AI.GENERATE(..., connection_id => ...)` still requires the caller to hold connection-scoped `roles/bigquery.connectionUser` (or pre-materialize results into a table behind the view). See [`reference/governance-iam-and-finops.md`](reference/governance-iam-and-finops.md).
- **`gen_ai_stats` double-counts scripts & bills Gemini 4 reasoning tokens (`thoughts_token_count`)**: Always filter `statement_type != 'SCRIPT'` in `INFORMATION_SCHEMA.JOBS`, and audit `es.thoughts_token_count` alongside `candidates_tokens_details` (which counts against daily output token quotas).

- **Query-cache staleness hides retraining regressions**: A byte-identical `ML.EVALUATE` query executed before and after `CREATE OR REPLACE MODEL` returns the *pre-retrain* cached metrics unless `use_query_cache=False` (or `'false'` in KFP `google_cloud_pipeline_components`) is passed.
- **Single-row min/max shift distorts numeric `ML.VALIDATE_DATA_DRIFT` by `4.0x`–`4.5x`**: Numeric drift computes base-2 Jensen-Shannon divergence (JSD) over two independent 10-bucket equal-width histograms spanned by each input's own `[min, max]`. Adding one row with `education_num = 1` shifted JSD `0.181256 -> 0.036175` (`model_monitoring.md`), and injecting `1` corrupted outlier (`hours_per_week = 300`, `0.06%` of requests) jumped JSD `4.0x` from `0.0447` to `0.1774` while fixed-bin `ML.BUCKETIZE` held steady at `0.0525 -> 0.0527` (`mlops_monitoring_finops.md`).
- **`ML.METRICS` outlives `DROP MODEL` and scores external models, but column type changes the math**: Verified live that after `DROP MODEL`, `ML.EVALUATE` fails with `Not found: Model` while `ML.METRICS` matches `ML.EVALUATE` to 13+ significant digits. However, the identical 62 predictions score precision `0.5238` as `BOOL` and `0.7497` as `STRING`.
- **ONNX and XGBoost import/export version gates**: `ONNX` import requires ONNX Runtime 1.12.0 compatibility (`target_opset=13`, `ir_version=8`, and `zipmap=False` for scikit-learn classifiers). `XGBOOST` import accepts `.json` / `.ubj` and rejects `.bst` regardless of `xgboost` library version; `EXPORT MODEL` strips `feature_names` (`f0`, `f1`, ...).
- **`ML.FEATURE_CROSS` and `ML.POLYNOMIAL_EXPAND` block `EXPORT MODEL`**: Models using either function inside `TRANSFORM(...)` train and predict in BigQuery but fail `EXPORT MODEL` and Vertex AI Registry sync with `400 Model TRANSFORM contains unsupported function for exporting`.
- **Managed Airflow (Cloud Composer Gen 3) leaves an orphaned GCS bucket on delete**: Deleting the Airflow environment via API/CLI does not delete its Cloud Storage bucket; always delete the bucket explicitly during teardown.
- **`ARRAY<FLOAT64>` + `ignore_feature_nulls => TRUE` silently wipes earlier embeddings to `[]` on a unified sparse feature table**: BigQuery `ARRAY` columns cannot store `NULL` (missing entries are `[]`), so `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` treats `[]` as non-NULL and overwrites earlier embeddings on subsequent non-text rows (`1,002 / 1,177` = `85.1%` wiped in `unstructured_feature_store.md`). Separate tabular and embedding histories into two feature tables and `LEFT JOIN` both onto labels (`0` wipes, all cold-start entities retained).

## 4-Lens Index

- **Lens 2 — Operational Decision Guides (`reference/`)**:
  - [`reference/orchestration-and-pipelines.md`](reference/orchestration-and-pipelines.md) — Choosing and wiring the 9 production orchestrators across both `ML.*` and `AI.*`, cache-bypass rules, Managed Airflow Gen 3 sizing, and teardown patterns
  - [`reference/model-registry-export-and-serving.md`](reference/model-registry-export-and-serving.md) — Vertex AI Model Registry (`model_registry='VERTEX_AI'`), `EXPORT MODEL`, `IMPORT MODEL` (`ONNX`, `XGBOOST`, `TENSORFLOW`, `TENSORFLOW_LITE`), `REMOTE WITH CONNECTION`, and `TRANSFORM_ONLY`
  - [`reference/monitoring-drift-and-evaluation.md`](reference/monitoring-drift-and-evaluation.md) — Universal table-native drift/skew monitoring (`ML.VALIDATE_DATA_DRIFT`, `ML.VALIDATE_DATA_SKEW`, `ML.DESCRIBE_DATA`) and model-free evaluation (`ML.METRICS`, `ML.EVALUATE`, `AI.EVALUATE`) for BQML, `AI.*`, and external models logging to BigQuery
  - [`reference/feature-store-and-temporal-joins.md`](reference/feature-store-and-temporal-joins.md) — Point-in-time feature store (`ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`), table-shape rules (`ignore_feature_nulls`), the 3-arm skew audit, and Vertex AI Feature Store sync
  - [`reference/governance-iam-and-finops.md`](reference/governance-iam-and-finops.md) — Least-privilege connection IAM isolation, Authorized View & EUC boundaries, Custom Org Policies (`bigquery.googleapis.com/Model`), Iceberg RLS/CLS GA, `INFORMATION_SCHEMA.JOBS.gen_ai_stats`, daily GenAI token quotas, `disable_on_demand_billing` / reservation guardrails, and Storage API `v1beta1` deprecation
- **Lens 3 — Per-Statement Syntax Cards (`../bigquery-ml/syntax/` & `../bigquery-ai/syntax/`)**:
  - [`../bigquery-ml/syntax/INDEX.md`](../bigquery-ml/syntax/INDEX.md) — [`export-model.md`](../bigquery-ml/syntax/export-model.md), [`imported-models-tensorflow-tensorflow_lite-onnx-xgboost.md`](../bigquery-ml/syntax/imported-models-tensorflow-tensorflow_lite-onnx-xgboost.md), [`remote-remote-model-over-a-vertex-ai-endpoint-the-mechanism.md`](../bigquery-ml/syntax/remote-remote-model-over-a-vertex-ai-endpoint-the-mechanism.md), [`transform_only.md`](../bigquery-ml/syntax/transform_only.md), [`mlvalidate_data_drift.md`](../bigquery-ml/syntax/mlvalidate_data_drift.md), [`mlvalidate_data_skew.md`](../bigquery-ml/syntax/mlvalidate_data_skew.md), [`mlmetrics.md`](../bigquery-ml/syntax/mlmetrics.md), [`mlentity_features_at_time.md`](../bigquery-ml/syntax/mlentity_features_at_time.md), [`mlfeatures_at_time.md`](../bigquery-ml/syntax/mlfeatures_at_time.md)
  - [`../bigquery-ai/syntax/INDEX.md`](../bigquery-ai/syntax/INDEX.md) — [`aievaluate.md`](../bigquery-ai/syntax/aievaluate.md), [`aiembed.md`](../bigquery-ai/syntax/aiembed.md), [`vector_search.md`](../bigquery-ai/syntax/vector_search.md), [`aichunk_document.md`](../bigquery-ai/syntax/aichunk_document.md), [`aitranslate.md`](../bigquery-ai/syntax/aitranslate.md)
- **Lens 4 — Worked Walkthroughs (`../bigquery-ml/narrative/` & `../bigquery-ai/narrative/`)**:
  - Pipelines: [`sql_scripting.md`](../bigquery-ml/narrative/sql_scripting.md), [`scheduled_queries.md`](../bigquery-ml/narrative/scheduled_queries.md), [`dataform.md`](../bigquery-ml/narrative/dataform.md), [`bigquery_pipelines.md`](../bigquery-ml/narrative/bigquery_pipelines.md), [`cloud_workflows.md`](../bigquery-ml/narrative/cloud_workflows.md), [`dbt.md`](../bigquery-ml/narrative/dbt.md), [`vertex_kfp.md`](../bigquery-ml/narrative/vertex_kfp.md), [`composer_airflow.md`](../bigquery-ml/narrative/composer_airflow.md), [`airflow_with_kfp.md`](../bigquery-ml/narrative/airflow_with_kfp.md)
  - Registry, Serving, Monitoring, Calibration & Feature Store: [`export.md`](../bigquery-ml/narrative/export.md), [`imported.md`](../bigquery-ml/narrative/imported.md), [`remote.md`](../bigquery-ml/narrative/remote.md), [`transform_only.md`](../bigquery-ml/narrative/transform_only.md), [`model_monitoring.md`](../bigquery-ml/narrative/model_monitoring.md), [`mlops_monitoring_finops.md`](../bigquery-ml/narrative/mlops_monitoring_finops.md), [`probability_calibration.md`](../bigquery-ml/narrative/probability_calibration.md), [`arima_backtesting.md`](../bigquery-ml/narrative/arima_backtesting.md), [`temporal_and_share_forecasting.md`](../bigquery-ml/narrative/temporal_and_share_forecasting.md), [`timesfm_backtesting.md`](../bigquery-ai/narrative/timesfm_backtesting.md), [`cold_start_forecasting.md`](../bigquery-ai/narrative/cold_start_forecasting.md), [`evaluation.md`](../bigquery-ml/narrative/evaluation.md), [`feature_store.md`](../bigquery-ml/narrative/feature_store.md), [`feature_store_workflow.md`](../bigquery-ml/narrative/feature_store_workflow.md), [`unstructured_feature_store.md`](../bigquery-ml/narrative/unstructured_feature_store.md)
