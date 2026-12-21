# Enterprise Governance, Least-Privilege IAM & FinOps Controls Across `ML.*` and `AI.*`

Contents: [1. Auth modes & least-privilege IAM isolation](#1-auth-modes--least-privilege-iam-isolation) · [2. Connection-scoped IAM lockdown & Authorized View boundary](#2-connection-scoped-iam-lockdown--authorized-view-boundary) · [3. Custom Organization Policies (`bigquery.googleapis.com/Model`) & Lakehouse governance](#3-custom-organization-policies-bigquerygoogleapiscommodel--lakehouse-governance) · [4. FinOps observability (`INFORMATION_SCHEMA.JOBS.gen_ai_stats` & Editions attribution)](#4-finops-observability-information_schemajobsgen_ai_stats--editions-attribution) · [5. Hard spend caps, daily GenAI token quotas & reservation guardrails](#5-hard-spend-caps-daily-genai-token-quotas--reservation-guardrails) · [6. Platform lifecycle & deprecation checklist](#6-platform-lifecycle--deprecation-checklist) · [7. Canonical SQL & REST templates](#7-canonical-sql--rest-templates) · [8. Go deeper (Lens 3 & Lens 4)](#8-go-deeper-lens-3--lens-4)

Enterprise BigQuery ML (`CREATE MODEL` + `ML.*`) and BigQuery AI (`AI.*`, `VECTOR_SEARCH`, `CREATE AI INDEX`) share one IAM, quota, reservation, and `INFORMATION_SCHEMA` governance plane. This guide is the canonical reference across all four skills for locking down credentials, auditing token & slot consumption, and enforcing hard budget and capacity ceilings.

---

## 1. Auth modes & least-privilege IAM isolation

Every BigQuery ML and BigQuery AI capability executes under one of **three credential models**. Choosing the wrong mode causes either over-privileged analysts or unexpected `403 Access Denied` failures in production jobs.

| Credential Mode | How It Works | Supported Functions / Models | Hard Operational Boundaries |
| --- | --- | --- | --- |
| **1. Built-in BigQuery Compute (No external API call)** | Runs strictly inside BigQuery slots; caller needs `roles/bigquery.jobUser` + dataset IAM (`dataViewer` / `dataEditor`). | Native `CREATE MODEL` (`LINEAR_REG`, `BOOSTED_TREE_*`, `ARIMA_PLUS`, etc.), `ML.*` preprocessing/eval/drift, `AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.PREDICT`, `AI.EVALUATE`, `AI.KEY_DRIVERS`, `AI.CAUSAL_EFFECT`, `AI.COUNT_TOKENS`, `AI.EMBED(model => 'embeddinggemma-300m' \| 'embeddinggemma-2')`, `AI.SIMILARITY(model => 'embeddinggemma-300m')`, `VECTOR_SEARCH`, `CREATE AI INDEX`. | No `roles/aiplatform.user` and no BigQuery connection needed. `MATRIX_FACTORIZATION`, `ML.DECODE_IMAGE`–`ML.CONVERT_IMAGE_TYPE`, and `ALTER VECTOR/SEARCH INDEX` require an `ENTERPRISE` Edition reservation (`QUERY` or `BACKGROUND`). |
| **2. End-User Credentials (EUC)** | BigQuery forwards the caller's OAuth identity to Vertex AI / Agent Platform, Cloud Translation, Document AI, or Discovery Engine. | Default mode on `AI.GENERATE*`, `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`, `AI.EMBED(endpoint => ...)`, `AI.PARSE_DOCUMENT`, `AI.CHUNK_DOCUMENT`. **EUC-ONLY (no `connection_id` supported):** `AI.TRANSLATE` (`roles/cloudtranslate.user`), **`AI.RANK`** (`roles/discoveryengine.viewer`), **`AI.SEARCH(..., rerank => TRUE)`** (`roles/discoveryengine.viewer`). | **48-hour job limit:** EUC queries running **>= 48 hours** fail on credential expiry — use a `CLOUD_RESOURCE` connection for long batch jobs. Inside **VPC Service Controls (VPC-SC)**, EUC + direct `OBJ.MAKE_REF('gs://...')` avoids signed-URL rejections. |
| **3. Delegated `CLOUD_RESOURCE` Connection (`connection_id`)** | The caller invokes BigQuery using `roles/bigquery.connectionUser` on one specific connection; BigQuery delegates downstream Vertex AI / GCS / Cloud AI calls to the connection's Google-managed service account (`bqcx-000000000000-xxxx@gcp-sa-bigquery-condel.iam.gserviceaccount.com`). | Optional on `AI.GENERATE*`, `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`, `AI.EMBED`, `AI.PARSE_DOCUMENT`, `AI.CHUNK_DOCUMENT`. **Mandatory** for `CREATE MODEL ... REMOTE WITH CONNECTION`, `AI.GENERATE_TEXT`, `AI.GENERATE_TABLE`, `AI.GENERATE_EMBEDDING`, Cloud AI `REMOTE_SERVICE_TYPE` models, Object Tables, and `>= 48h` batch jobs. | **Do not grant `roles/aiplatform.user` to human analysts** when enforcing connection isolation (see Section 2). Always grant `roles/serviceusage.serviceUsageConsumer` to the connection SA for Cloud AI `REMOTE_SERVICE_TYPE` models. |

---

## 2. Connection-scoped IAM lockdown & Authorized View boundary

To let analysts call Gemini or Vertex AI models **only** through approved BigQuery connections—without giving them direct `aiplatform.googleapis.com` API access outside BigQuery:

1. **Keep `aiplatform.googleapis.com` enabled on the project** (BigQuery requires the API to be enabled), **withhold `roles/aiplatform.user` from human analysts**, and grant `roles/aiplatform.user` (and `roles/storage.objectViewer` if reading GCS `ObjectRef`s) **only to the connection's service account** (`bqcx-...`).
2. **Grant `roles/bigquery.connectionUser` at the connection resource level, never project-wide.** Because the `bq` CLI does not expose connection-level IAM binding commands, use the BigQuery Connection REST API (`:getIamPolicy` → merge binding preserving `etag` → `:setIamPolicy`) or Terraform `google_bigquery_connection_iam_member` (see Section 7A).
3. **`x-goog-user-project` nuance on impersonated service accounts:** When automating REST calls with an impersonated SA or ADC user quota project, passing `x-goog-user-project: PROJECT_ID` requires `serviceusage.services.use` on that quota project — if an automation SA lacks `serviceusage.services.use`, omit the quota header or grant `roles/serviceusage.serviceUsageConsumer`.
4. **Verified Empirical Boundary — Authorized Views do NOT bypass `bigquery.connections.use` (probed live `2026-12-01`):**
   - An Authorized View delegates underlying **table/dataset read access** (`bigquery.tables.getData`), **not** BigQuery connection usage.
   - Tested live with an isolated service account holding `roles/bigquery.jobUser` + `roles/bigquery.dataViewer` on the view dataset (and zero `connectionUser` / `aiplatform.user` roles): a plain Authorized View succeeded, while an Authorized View wrapping `AI.GENERATE(..., connection_id => ...)` failed immediately with **`403 Access Denied: Connection ...: User does not have bigquery.connections.use permission for connection ...`**.
   - **Production pattern:** Either grant callers connection-scoped `roles/bigquery.connectionUser` on the specific approved connection, or materialize AI outputs on a schedule (`scheduled_queries` / `dataform` / `bigquery_pipelines`) into a governed table behind an Authorized View.

---

## 3. Custom Organization Policies (`bigquery.googleapis.com/Model`) & Lakehouse governance

| Governance Control | Status | Scope & What It Governs | What It Does NOT Govern |
| --- | --- | --- | --- |
| **Custom Organization Policies on `bigquery.googleapis.com/Model`** | Preview (`2026-11-06`) | Enforces CEL constraints at **`CREATE MODEL` and `ALTER MODEL`** time (e.g., require CMEK `kms_key_name`, require `model_registry = 'VERTEX_AI'`, allowlist `model_type` or remote `endpoint` values). | **Does NOT intercept zero-DDL inline calls** (`AI.GENERATE`, `AI.IF`, `AI.CLASSIFY`, `AI.FORECAST`, `AI.PREDICT`) because no `Model` resource is created. Govern inline `AI.*` via connection IAM + GenAI token quotas. |
| **Lakehouse Iceberg RLS/CLS & Dynamic Data Masking** | **GA** (`2026-11-18`) | Applies BigQuery row-level access policies and column-level security with dynamic data masking to Apache Iceberg tables in the Lakehouse runtime catalog. In credential-vending mode, storage credentials are vended **only** to principals with unmasked access to every protected column and unfiltered row access. | Audit active row-level policies via **`INFORMATION_SCHEMA.ROW_ACCESS_POLICIES`** (**GA** `2026-11-18`). |
| **Dataform `preserveGovernanceControls: true`** | **GA** (`2026-10-20`) | Prevents full `CREATE OR REPLACE TABLE` refreshes in Dataform / BigQuery Pipelines from stripping column policy tags, data policies, and row-access policies. | Must be explicitly enabled in `workflow_settings.yaml` or per-table `config`. |
| **Cross-Cloud Connections** | **GA** (`2026-11-25`) | Query AWS, Azure, and Salesforce Data 360 from all BigQuery regions with broader feature parity than legacy BigQuery Omni connections. | Still subject to standard connection-scoped `roles/bigquery.connectionUser` IAM. |

---

## 4. FinOps observability (`INFORMATION_SCHEMA.JOBS.gen_ai_stats` & Editions attribution)

`region-<REGION>.INFORMATION_SCHEMA.JOBS` exposes a **`gen_ai_stats`** `STRUCT` recording per-job foundation-model telemetry. Always filter **`WHERE statement_type != 'SCRIPT'`** so parent multi-statement script jobs do not double-count child statement stats.

| Telemetry Field | What It Reports | Empirical Behavior Verified Live (`2026-12-01`) |
| --- | --- | --- |
| **`gen_ai_stats.endpoint_stats[]`** | Per-endpoint `endpoint`, `traffic_type` (`ON_DEMAND` / PT), `prompt_tokens_details[]`, `cache_tokens_details[]`, `candidates_tokens_details[]`, and **`thoughts_token_count`**. | **Gemini 4 (`gemini-4-neon`, `hydrogen`, `carbon`, `argon`):** Logs exact prompt, candidate, and **`thoughts_token_count`** (which bill at output token rates—even a compact `AI.AGG` summary on `gemini-4-neon` emitted `361` thoughts tokens).<br>**`TabFM-1.1` (`AI.PREDICT` / `AI.EVALUATE`):** Logs exact billed `prompt_tokens_details` and `candidates_tokens_details` (`4x` per-pass = `n_ensembles = 4` empirically).<br>**`embeddinggemma-2`:** Logs `prompt_tokens_details` (input token billing + BQ compute; `$0` Agent Platform).<br>**`embeddinggemma-300m`:** Logs empty token arrays `[]` (BQ slots only; `$0` token billing).<br>**`TimesFM 2.5` / `TimesFM 3.0`:** `TimesFM 2.5` logs `0` tokens (`[]`, billed on BQML compute rates); `TimesFM 3.0` actively logs billed `prompt_tokens_details` and `candidates_tokens_details` under `endpoint = 'TimesFM-3.0'` (alongside a `0`-token `'TimesFM 3.0'` row — sum per `job_id`).<br>**`AI.RANK`:** `gen_ai_stats` is `NULL` (billed via Discovery Engine Ranking API). |
| **`gen_ai_stats.function_stats[]`** | Per-function `function_name`, `prompt`, `num_processed_rows`, `error_stats`, and **`cost_optimization_stats`** (`num_cost_optimized_rows`, `message` with predicted Macro F1). | Populated on managed functions (`AI.IF`, `AI.CLASSIFY`, `AI.AGG`, etc.). On `>= 3,000`-row GA `MINIMIZE_COST` runs, `cost_optimization_stats` reports exact locally-scored row counts and Macro F1 vs LLM baseline. |
| **Background AI Index Jobs (`STARTS_WITH(job_id, 'gc_')`)** | `total_slot_ms`, `total_bytes_processed`, `total_bytes_billed` for `CREATE AI INDEX` background jobs. | Filter `INFORMATION_SCHEMA.JOBS` by `referenced_tables` + `STARTS_WITH(job_id, 'gc_')` alongside `INFORMATION_SCHEMA.AI_INDEXES`. |
| **Editions Compute Cost Attribution** | Breaks down slot consumption across Editions reservations for chargeback (`2026-11-09` Preview). | Combine with `INFORMATION_SCHEMA.JOBS.reservation_id` and `labels` to attribute ML training, `AI.*` compute, and `BACKGROUND` index refresh spend by team. |

---

## 5. Hard spend caps, daily GenAI token quotas & reservation guardrails

Combine **four independent levers** so no runaway SQL query or unpinned model can cause an unexpected bill:

1. **BigQuery Daily GenAI Token Quotas (`control-genai-costs`)**: Configure project-level and per-user daily caps in Cloud Quotas (`bigquery.googleapis.com`):
   - `GenAiInputTokensPerDay` (default `200B`) & **`GenAiInputTokensPerUserPerDay`** (default `150B`)
   - `GenAiOutputTokensPerDay` (default `20B`) & **`GenAiOutputTokensPerUserPerDay`** (default `15B`)
   - **Critical nuances:** Output token quotas **include Gemini `thoughts_token_count`** (reasoning tokens); these quotas **exclude `AI.EMBED`**.
2. **Pre-Flight Sizing & Cost Levers in SQL**:
   - Run free **`AI.COUNT_TOKENS(..., endpoint => '...')`** before large `AI.GENERATE*` batches (input tokens only; does not predict `thoughts_token_count`).
   - Cap **`context_window`** explicitly on **`TimesFM 3.0`** when your historical table holds more points than the lookback you need (`historical_points > context_window`). `TimesFM 3.0` uses active token-based pricing (`$0.05/1M` input tokens, `$0.20/1M` output tokens, logged in `gen_ai_stats` under `endpoint = 'TimesFM-3.0'`), accepts any integer `context_window` in **`[64, 14336]`**, and bills **exact historical length up to `14,336`** when omitted. Capping long histories delivers substantial savings (verified live: capping a `352`-day multivariate series to `context_window => 192` lowers input tokens `1.80x` from `1,436` to `796`, scaling to `12.60x` at `2,500` points and `72.08x` at `14,336` points; on series `<= target_window`, omitting `context_window` already tight-fits).
   - Materialize **`AI.PREDICT`** (TabFM 1.1, active token billing `2026-11-17`) once and score with model-free **`ML.METRICS`** instead of paying `AI.EVALUATE` for a duplicate `4x`-ensemble pass. At high row volume on rare events, front `AI.PREDICT` with a Stage-1 `BOOSTED_TREE_CLASSIFIER` filter ([`two_stage_fraud_cascade.md`](../../bigquery-ml/narrative/two_stage_fraud_cascade.md): audited live in `gen_ai_stats` on `56,962` OOT rows, clearing `98%` cut `TabFM-1.1` `e=4` spend `25.6x` from `6.98M` tokens / `$0.3834` to `0.29M` tokens / `$0.0150`, and `49.7x` projected at `10M` rows from `$66.01` to `$1.33`).
   - Gate multimodal pipelines upfront with lightweight `AI.SCORE` / `AI.IF` checks before expensive structured extraction ([`claims_adjustment.md`](../../bigquery-ai/narrative/claims_adjustment.md) Step 6: audited across 8 job IDs in `gen_ai_stats` at `171,586` prompt / `6,111` candidates / `872` thoughts = `178,569` total tokens; stopping 4 defective photos at Step 1 avoided `~23,546` downstream tokens at a cost of `5,591` retake-guidance tokens).
   - Right-size `AI.AGG` model tiers and audit reasoning `thoughts_token_count` ([`mlops_monitoring_finops.md`](../../bigquery-ml/narrative/mlops_monitoring_finops.md): on `17` structured drift/metrics evidence rows, `gemini-3.8-flash` logged `2,584` total tokens including `806` thoughts — `71.0%` of output — at `$5.34`/1k runs in `10.09s`, matching `gemini-4-neon`'s `HIGH` severity and retraining call at `10.5x` lower AI spend than `gemini-4-neon`'s `4,992` tokens / `2,780` thoughts — `81.5%` of output — / `$55.93`/1k runs in `32.27s`, while pure SQL monitoring scanned `4.12 MB`/run or `$0.0234`/1k runs).
   - Distill zero-shot `AI.CLASSIFY` into zero-token BigQuery ML students for `1M+`-row text workloads ([`teacher_student_distillation.md`](../../bigquery-ml/narrative/teacher_student_distillation.md): `550` teacher labels for `$0.2494` trained `ML.TF_IDF` and `embeddinggemma-300m` `LOGISTIC_REG` students that both logged `0` billed AI tokens in `gen_ai_stats`, cutting projected `1M`-row spend from `$458.26` to `$0.26`, `1,734x`–`1,769x` cheaper).
   - Use **GA `optimization_mode => 'MINIMIZE_COST'`** on `AI.IF` and `AI.CLASSIFY` (single & multi-label, `>= 3,000` rows) paired with `$0`-Vertex GA `embeddinggemma-300m` embeddings.
   - Always apply `LIMIT` / sampling inside a **materialized table or CTE** before calling scalar `AI.*` functions.
3. **Reservation & On-Demand Billing Guardrails (GA `2026-11-11` & `2026-11-23`)**:
   - **`reservation_override_mode`** & **`disable_on_demand_billing`** (GA `2026-11-23`): Set via `ALTER PROJECT SET OPTIONS` or `ALTER ORGANIZATION SET OPTIONS` per region to prevent ad-hoc ML/AI queries from bypassing assigned reservations onto on-demand bytes-scanned billing.
   - **Principal-based reservation routing & Project caps** (GA `2026-11-11`): Route batch ML/AI service accounts to dedicated reservations and cap maximum slots and concurrency per project (`scheduling policies`) so a heavy `CREATE MODEL` or `AI.EMBED` job cannot starve BI dashboards.

---

## 6. Platform lifecycle & deprecation checklist

- **BigQuery Storage API `v1beta1` Deprecation (`2026-11-25`, shutdown `2027-08-31`)**: Access to `v1beta1` is already restricted to projects with active usage between March–August 2026; after `2027-08-31` calls fail with `NOT_FOUND`. Upgrade custom gRPC clients (`google.cloud.bigquery.storage.v1`), Spark/Beam/Trino connectors, and ODBC/JDBC drivers to Storage API **`v1`**.
- **Security Bulletin `GCP-2026-084` (`2026-11-19`)**: Path traversal vulnerability in workspace directory handling and Git integration across Dataform, BigQuery Studio, and Colab Enterprise — follow guidance in Google Cloud Security Bulletins when operating shared Git-backed workspaces.
- **BigQuery Studio Git Repositories (GA `2026-11-18`)**: Use folder-based Git repository integration in BigQuery Studio for version-controlled SQL scripts and `.ipynb` notebooks alongside Dataform/BigQuery Pipelines.

---

## 7. Canonical SQL & REST templates

### A. Connection-Scoped `roles/bigquery.connectionUser` via REST (`etag`-Safe)

```bash
# 1. Fetch current connection IAM policy (captures etag to avoid race overwrites)
ACCESS_TOKEN="$(gcloud auth print-access-token)"
CONN_URL="https://bigqueryconnection.googleapis.com/v1/projects/your-gcp-project-id/locations/us/connections/approved-ai-conn"

curl -s -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  "${CONN_URL}:getIamPolicy" > /tmp/conn_policy.json

# 2. Merge analyst group into roles/bigquery.connectionUser (keeping etag intact)
python3 - <<'PY'
import json
p = json.load(open('/tmp/conn_policy.json'))
p.setdefault('bindings', []).append({
    'role': 'roles/bigquery.connectionUser',
    'members': ['group:ml-analysts@example.com'],
})
json.dump({'policy': p}, open('/tmp/conn_policy_req.json', 'w'))
PY

# 3. Apply policy ONLY to this connection (do NOT grant roles/aiplatform.user to humans)
curl -s -X POST -H "Authorization: Bearer ${ACCESS_TOKEN}" \
  -H "Content-Type: application/json" \
  -d @/tmp/conn_policy_req.json \
  "${CONN_URL}:setIamPolicy"
```

### B. FinOps Audit Query Over `INFORMATION_SCHEMA.JOBS.gen_ai_stats`

```sql
-- Daily GenAI & Foundation Model token + reasoning-token chargeback by user & endpoint
-- Always filter statement_type != 'SCRIPT' to prevent double-counting script children!
SELECT
  DATE(creation_time) AS run_date,
  user_email,
  REGEXP_EXTRACT(es.endpoint, r'[^/]+$') AS model_endpoint,
  es.traffic_type,
  COUNT(DISTINCT job_id) AS jobs,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d)) AS input_tokens,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d)) AS output_tokens,
  SUM(COALESCE(es.thoughts_token_count, 0)) AS thoughts_tokens
FROM `region-us`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
  AND statement_type != 'SCRIPT'
  AND state = 'DONE'
GROUP BY 1, 2, 3, 4
ORDER BY run_date DESC, thoughts_tokens DESC, input_tokens DESC;
```

### C. Enforce Reservation-Only Billing (`disable_on_demand_billing`, GA `2026-11-23`)

```sql
-- Require regional queries to run on assigned reservations (blocks ad-hoc on-demand overrides)
ALTER PROJECT `your-gcp-project-id`
SET OPTIONS (
  `region-us.reservation_override_mode` = 'DISALLOWED',
  `region-us.disable_on_demand_billing` = TRUE
);
```

---

## 8. Go deeper (Lens 3 & Lens 4)

- **Lens 4 — Worked Walkthroughs (`../../bigquery-ai/narrative/` & `../../bigquery-ml/narrative/`)**:
  - [`enterprise_search_rerank.md`](../../bigquery-ai/narrative/enterprise_search_rerank.md) (`bigquery-ai/workflows/enterprise_search_rerank/`) — End-to-end live `gen_ai_stats` audit across `gemini-4-neon`, `gemini-3.8-flash`, `embeddinggemma-2`, `embeddinggemma-300m`, and GA `AI.CLASSIFY` `cost_optimization_stats`
  - [`claims_adjustment.md`](../../bigquery-ai/narrative/claims_adjustment.md) (`bigquery-ai/workflows/claims_adjustment/`) — Step 6 live multimodal `gen_ai_stats` token audit (`178,569` total tokens across `gemini-3.1-flash-lite` and `gemini-3.8-flash`) quantifying Step 1 quality-gate savings
  - [`two_stage_fraud_cascade.md`](../../bigquery-ml/narrative/two_stage_fraud_cascade.md) (`bigquery-ml/workflows/two_stage_fraud_cascade/`) — Live `TabFM-1.1` `gen_ai_stats` comparison showing `25.6x` live (`49.7x` projected at `10M` rows) token-spend reduction via Stage-1 `BOOSTED_TREE_CLASSIFIER` filtering
  - [`mlops_monitoring_finops.md`](../../bigquery-ml/narrative/mlops_monitoring_finops.md) (`bigquery-ml/workflows/mlops_monitoring_finops/`) — Live `gen_ai_stats` comparison of `gemini-3.8-flash` (`$5.34`/1k runs, `806` thoughts) vs. `gemini-4-neon` (`$55.93`/1k runs, `2,780` thoughts, `10.5x` spend) on typed `AI.AGG` drift triage vs. `$0.0234`/1k pure SQL monitoring scan
  - [`teacher_student_distillation.md`](../../bigquery-ml/narrative/teacher_student_distillation.md) (`bigquery-ml/workflows/teacher_student_distillation/`) — Live `gen_ai_stats` proof of `0` billed AI tokens on both `ML.TF_IDF` and `EMBEDDINGGEMMA-300M` distilled `LOGISTIC_REG` students (`$458.26 -> $0.26` per `1M` rows, `1,734x`–`1,769x` cheaper)
  - [`ai_generate.md`](../../bigquery-ai/narrative/ai_generate.md) & [`ai_agg.md`](../../bigquery-ai/narrative/ai_agg.md) — Live `thoughts_token_count` and `function_stats` audits on `gemini-4-neon`
  - [`ai_predict.md`](../../bigquery-ai/narrative/ai_predict.md) — Live `TabFM-1.1` token telemetry (`4x` ensemble verification)
  - [`ai_forecast.md`](../../bigquery-ai/narrative/ai_forecast.md) — `TimesFM 3.0` `context_window` truncation & token-cost sizing
- **Sister Guides**:
  - [`monitoring-drift-and-evaluation.md`](monitoring-drift-and-evaluation.md) — Drift monitoring, `STDDEV_POP` flatline quarantine, and `ML.METRICS` evaluation
  - [`model-registry-export-and-serving.md`](model-registry-export-and-serving.md) — Custom Org Policies on `bigquery.googleapis.com/Model` & serving boundaries
  - [`../../bigquery-data-science/reference/namespace-matrix.md`](../../bigquery-data-science/reference/namespace-matrix.md) — Per-symbol connection, IAM, and reservation prerequisites
