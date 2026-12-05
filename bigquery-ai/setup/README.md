![tracker](https://us-central1-vertex-ai-mlops-369716.cloudfunctions.net/pixel-tracking?path=statmike%2Fbigquery-data-science%2Fbigquery-ai%2Fsetup&file=README.md)
<!--- header table --->
<table>
<tr>     
  <td style="text-align: center">
    <a href="https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/setup/README.md">
      <img width="32px" src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/github.svg" alt="GitHub logo">
      <br>View on<br>GitHub
    </a>
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <b>Share On: </b> 
    <a href="https://www.linkedin.com/sharing/share-offsite/?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/setup/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/linkedin.svg" alt="Linkedin Logo" width="20px"></a> 
    <a href="https://reddit.com/submit?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/setup/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/reddit.png" alt="Reddit Logo" width="20px"></a> 
    <a href="https://bsky.app/intent/compose?text=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/setup/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/bluesky.svg" alt="BlueSky Logo" width="20px"></a> 
    <a href="https://x.com/intent/post?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/setup/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/x.svg" alt="X (Twitter) Logo" width="20px"></a> 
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
    <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/setup/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/download.svg" alt="Download icon" width="20px"></a> <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/setup/README.md">Download File</a> <i>(right-click and "Save As")</i>
  </td>
</tr>
</table><br/><br/>

---
# Setup Reference

This page explains the infrastructure needed for BigQuery AI functions: the Python environment for running notebooks, plus BigQuery concepts like connections, remote models, endpoints, quotas, and permissions.

Individual function notebooks include inline setup cells — this page provides the deeper "why" behind each concept.

---

## Table of Contents

- [Python Environment](#python-environment)
  - [System Dependencies](#system-dependencies)
- [Which Functions Need What](#which-functions-need-what)
- [Connections](#connections)
- [Remote Models (CREATE MODEL)](#remote-models-create-model)
- [Endpoints](#endpoints)
- [Quotas and Provisioned Throughput](#quotas-and-provisioned-throughput)
- [Permissions (IAM)](#permissions-iam)
- [Object Tables](#object-tables)
- [Document AI Processors](#document-ai-processors)
- [Autonomous Embedding Generation](#autonomous-embedding-generation)
- [Managing an Index](#managing-an-index)

---

## Python Environment

Each notebook installs its own dependencies inline, so you can run any notebook standalone in Colab, Colab Enterprise, or Vertex AI Workbench with no prior setup.

If you're working locally (VSCode, JupyterLab) or want a pre-configured environment, use `uv` to set up once:

### Local setup with `uv`

```bash
# From the repository root (bigquery-data-science/)
uv sync --group dev
```

This creates a `.venv` with all packages needed across every notebook. To use it as a Jupyter kernel:

```bash
uv run python -m ipykernel install --user --name bigquery-data-science --display-name "BigQuery Data Science"
```

Then select the **BigQuery Data Science** kernel in your notebook editor.

### How notebooks handle dependencies

Every notebook includes an install cell near the top:

```python
import subprocess, sys, shutil

def install(*packages):
    """Install packages using uv (fast) with pip fallback."""
    uv = shutil.which('uv')
    if uv:
        subprocess.check_call([uv, 'pip', 'install', '-q', '--python', sys.executable, *packages])
    else:
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', '--upgrade', *packages])

install('google-cloud-bigquery', 'bigframes', 'pydantic', 'db-dtypes')
```

- Uses `uv` when available (faster installs), falls back to `pip`
- Targets `sys.executable` so packages go into the active kernel's environment
- If you set up the local environment above, this cell is a fast no-op

### System dependencies

Some notebooks render PDFs to images for multimodal embedding. This requires `poppler-utils` (provides `pdftoppm`), which is a system package — not a Python package.

Notebooks that need it install it inline. If you prefer to install manually:

```bash
# Debian/Ubuntu (including Colab, Vertex AI Workbench)
sudo apt-get install -y poppler-utils

# macOS
brew install poppler
```

| Package | What it's for | Used by |
|---------|---------------|---------|
| `poppler-utils` | `pdftoppm` — renders PDF pages to PNG for multimodal embedding | AI.EMBED, AI.SIMILARITY, AI.GENERATE_EMBEDDING, Multimodal Analysis workflow |

### Packages used across notebooks

| Package | What it's for |
|---------|---------------|
| `google-cloud-bigquery` | BigQuery Python client — run queries, manage datasets |
| `db-dtypes` | BigQuery-specific pandas dtypes (DATE, GEOGRAPHY, etc.) |
| `bigquery-magics` | `%%bigquery` cell magic for running SQL directly in notebook cells |
| `tqdm` | Progress bars for long-running BigQuery queries |
| `bigframes` | BigFrames — pandas-like API backed by BigQuery |
| `pydantic` | Schema helpers — define `output_schema` as Python classes |
| `matplotlib` | Visualization for forecasting notebooks |
| `google-cloud-storage` | Cloud Storage client — upload documents for object tables |
| `google-cloud-documentai` | Document AI client — create and manage custom/specialized processors for `ML.PROCESS_DOCUMENT` (`AI.CHUNK_DOCUMENT` and `AI.PARSE_DOCUMENT` auto-provision `bq-created-layout-parser` via `documentai.googleapis.com` without client setup; `AI.TRANSLATE` calls `translate.googleapis.com` directly) |

---

## Which Functions Need What

Not all AI functions require the same setup. Here's a quick reference:

| Function | Connection | Remote Model | Endpoint | Notes |
|----------|:----------:|:------------:|:--------:|-------|
| `AI.GENERATE` | Optional | No | Optional (default: gemini-3.5-flash-lite) | Uses end-user credentials by default |
| `AI.GENERATE_BOOL` | Optional | No | Optional (default: gemini-3.5-flash-lite) | |
| `AI.GENERATE_DOUBLE` | Optional | No | Optional (default: gemini-3.5-flash-lite) | |
| `AI.GENERATE_INT` | Optional | No | Optional (default: gemini-3.5-flash-lite) | |
| `AI.COUNT_TOKENS` | No | No | Optional (default: gemini-3.5-flash-lite) | Free local input-token estimation (`STRING` only) |
| `AI.IF` | Optional | No | Optional (auto-selected) | |
| `AI.SCORE` | Optional | No | Optional (auto-selected) | |
| `AI.CLASSIFY` | Optional | No | Optional (auto-selected) | |
| `AI.AGG` | Optional | No | Optional (auto-selected) | Aggregate across `GROUP BY` groups |
| `AI.TRANSLATE` | No (EUC only) | No | No (`model => 'nmt'` \| `'translation-llm'`) | Needs `translate.googleapis.com` + `roles/cloudtranslate.user` on caller |
| `AI.CHUNK_DOCUMENT` | Optional | No | No | Needs `documentai.googleapis.com`; auto-provisions `bq-created-layout-parser` |
| `AI.PARSE_DOCUMENT` | Optional | No | No | Needs `documentai.googleapis.com`; auto-provisions `bq-created-layout-parser` |
| `AI.EMBED` | Text: Optional, Multimodal: Required | No | Required (unless `model => 'embeddinggemma-300m'` GA or `'embeddinggemma-2'` Preview) | Must include model version (`embeddinggemma-2` rejects `task_type`) |
| `AI.SIMILARITY` | Text: Optional, Multimodal: Required | No | Required (unless `model => 'embeddinggemma-300m'` GA) | `embeddinggemma-2` is not supported in `AI.SIMILARITY` |
| `AI.FORECAST` | No | No | No | Uses built-in TimesFM (`2.5` GA, `3.0` Preview — token billing as early as `2026-12-01`) |
| `AI.DETECT_ANOMALIES` | No | No | No | Uses built-in TimesFM (two-table or single-table `target_last_n_points`) |
| `AI.PREDICT` | No | No | No | Uses built-in TabFM 1.1 (`80k` rows, `128` features; token billing active `2026-11-17`) |
| `AI.EVALUATE` | No | No | No | Uses built-in TimesFM or TabFM 1.1 |
| `AI.KEY_DRIVERS` | No | No | No | Model-free contribution analysis |
| `AI.GENERATE_TEXT` | Yes (via model) | **Yes** | Set at CREATE MODEL | Gemini, Claude, Llama, Mistral, Open |
| `AI.GENERATE_TABLE` | Yes (via model) | **Yes** | Set at CREATE MODEL | Gemini only |
| `AI.GENERATE_EMBEDDING` | Yes (via model) | **Yes** | Set at CREATE MODEL | Includes Vertex AI MaaS embedding endpoints |
| `ML.GENERATE_TEXT` | Yes (via model) | **Yes** | Set at CREATE MODEL | Legacy — use AI.GENERATE_TEXT |
| `ML.GENERATE_EMBEDDING` | Yes (via model) | **Yes** | Set at CREATE MODEL | Legacy — use AI.GENERATE_EMBEDDING |
| `VECTOR_SEARCH` | No | No | No | Operates on pre-computed embeddings |
| `AI.SEARCH` | Configured on table (none for `CREATE AI INDEX`) | No | Configured on table | Autonomous embeddings or Preview `CREATE AI INDEX`; `rerank => TRUE` (GA) uses EUC `roles/discoveryengine.viewer` |
| `AI.RANK` | No (EUC only) | No | No (`semantic-ranker-default@latest`) | Cross-encoder reranker (GA); needs `discoveryengine.googleapis.com` + `roles/discoveryengine.viewer` |
| `ML.PROCESS_DOCUMENT` | Yes (via model + object table) | **Yes** | N/A | Also needs object table + Document AI processor |
| `ML.TRANSLATE` | Yes (via model) | **Yes** | N/A | `REMOTE_SERVICE_TYPE = 'CLOUD_AI_TRANSLATE_V3'`; input column must be named `text_content` |
| `ML.UNDERSTAND_TEXT` | Yes (via model) | **Yes** | N/A | `REMOTE_SERVICE_TYPE = 'CLOUD_AI_NATURAL_LANGUAGE_V1'`; input column must be named `text_content` |
| `ML.ANNOTATE_IMAGE` | Yes (via model + object table) | **Yes** | N/A | `REMOTE_SERVICE_TYPE = 'CLOUD_AI_VISION_V1'`; also needs an object table of images |
| `ML.TRANSCRIBE` | Yes (via model + object table) | **Yes** | N/A | `REMOTE_SERVICE_TYPE = 'CLOUD_AI_SPEECH_TO_TEXT_V2'`; also needs an object table of audio |

**Summary:** Zero-DDL `AI.*` functions (`AI.GENERATE*`, `AI.COUNT_TOKENS`, `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`, `AI.TRANSLATE`, `AI.CHUNK_DOCUMENT`, `AI.PARSE_DOCUMENT`, `AI.EMBED`, `AI.SIMILARITY`) and foundation/model-free analytics functions (`AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.PREDICT`, `AI.EVALUATE`, `AI.KEY_DRIVERS`) require no `CREATE MODEL` step. The table-valued remote-model functions (`AI.GENERATE_TEXT`, `AI.GENERATE_TABLE`, `AI.GENERATE_EMBEDDING`) require creating a connection and a remote model first. `ML.PROCESS_DOCUMENT` additionally requires an object table pointing to documents in Cloud Storage and a pre-created Document AI processor (whereas `AI.CHUNK_DOCUMENT` and `AI.PARSE_DOCUMENT` auto-provision `bq-created-layout-parser` for layout chunking and structured layout parsing).

The five **Cloud AI service models** — `ML.TRANSLATE`, `ML.UNDERSTAND_TEXT`, `ML.ANNOTATE_IMAGE`, `ML.TRANSCRIBE` and `ML.PROCESS_DOCUMENT` — share a setup story of their own: a remote model that trains nothing, one service API to enable, and a service-specific role that is not the same for any two of them. That story is collected in [Cloud AI Service Models](../reference/cloud-ai-service-models.md), and each function's notebook performs its own grants and offers a matching teardown.

---

## Connections

### What is a connection?

A [BigQuery connection](https://cloud.google.com/bigquery/docs/create-cloud-resource-connection) is a resource that lets BigQuery access external services like Vertex AI. When you create a connection, BigQuery provisions a service account that acts on your behalf.

### When do you need one?

- **Required** for functions that use a remote model (AI.GENERATE_TEXT, AI.GENERATE_TABLE, AI.GENERATE_EMBEDDING, ML.PROCESS_DOCUMENT, ML.* functions) — the connection is specified in the `CREATE MODEL` statement.
- **Required** for object tables used with ML.PROCESS_DOCUMENT — the connection is specified in the `CREATE EXTERNAL TABLE` statement.
- **Required** for multimodal operations with AI.EMBED and AI.SIMILARITY (image/video content).
- **Optional** for scalar AI functions (`AI.GENERATE`, `AI.IF`, `AI.PARSE_DOCUMENT`, etc.) and `AI.CHUNK_DOCUMENT` — if not specified, end-user credentials are used (`AI.TRANSLATE` runs strictly under end-user credentials and rejects `connection_id`). Use a connection when:
  - The query job may run longer than 48 hours
  - You want to use a service account instead of user credentials
  - You need consistent permissions across users

### How to create one

```sql
-- Create a Cloud Resource connection
CREATE CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (type = 'CLOUD_RESOURCE');
```

Or with the `bq` CLI:
```bash
bq mk --connection \
  --location=LOCATION \
  --connection_type=CLOUD_RESOURCE \
  PROJECT_ID.LOCATION.CONNECTION_NAME
```

After creating the connection, you need to:

1. **Find the service account** — look up the connection details to get the auto-generated service account email:
   ```bash
   bq show --connection PROJECT_ID.LOCATION.CONNECTION_NAME
   ```

2. **Grant the Vertex AI User role** to the service account:
   ```bash
   gcloud projects add-iam-policy-binding PROJECT_ID \
     --member="serviceAccount:SERVICE_ACCOUNT_EMAIL" \
     --role="roles/aiplatform.user"
   ```

### Connection format in SQL

Connections are referenced as `PROJECT_ID.LOCATION.CONNECTION_NAME`:

```sql
-- In CREATE MODEL
CREATE MODEL `project.dataset.my_model`
  REMOTE WITH CONNECTION `project.us.my_connection`
  OPTIONS (endpoint = 'gemini-3.8-flash');

-- In scalar functions (optional)
SELECT AI.GENERATE(
  'Summarize this text',
  connection_id => 'project.us.my_connection'
);
```

---

## Remote Models (CREATE MODEL)

### What is a remote model?

A [remote model](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-create-remote-model) is a BigQuery ML model object that points to an external AI model hosted on Vertex AI. It stores the connection and endpoint configuration so you don't repeat them in every query.

A second kind points at a **pre-trained Cloud AI service** instead of a Vertex AI endpoint — `REMOTE_SERVICE_TYPE` in place of `endpoint`. Those models carry no endpoint, train nothing, and serve the five functions collected in [Cloud AI Service Models](../reference/cloud-ai-service-models.md).

### When do you need one?

Only for the table-valued functions:
- `AI.GENERATE_TEXT` / `ML.GENERATE_TEXT`
- `AI.GENERATE_TABLE`
- `AI.GENERATE_EMBEDDING` / `ML.GENERATE_EMBEDDING`
- `ML.PROCESS_DOCUMENT`, `ML.TRANSLATE`, `ML.UNDERSTAND_TEXT`, `ML.ANNOTATE_IMAGE`, `ML.TRANSCRIBE` — the Cloud AI service models, with `REMOTE_SERVICE_TYPE` rather than an endpoint

You do **not** need a remote model for:
- `AI.GENERATE`, `AI.GENERATE_BOOL`/`DOUBLE`/`INT`, `AI.COUNT_TOKENS` (specify `endpoint` directly or use default)
- `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG` (auto-select Gemini model)
- `AI.TRANSLATE` (managed Cloud Translation scalar; `model => 'nmt'` or `'translation-llm'`)
- `AI.CHUNK_DOCUMENT`, `AI.PARSE_DOCUMENT` (auto-provision Document AI `bq-created-layout-parser`)
- `AI.EMBED`, `AI.SIMILARITY` (specify `endpoint` or built-in `model` directly)
- `AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.PREDICT`, `AI.EVALUATE`, `AI.KEY_DRIVERS` (built-in TimesFM, TabFM, or model-free)
- `VECTOR_SEARCH`, `AI.SEARCH` (operate on existing data)

### How to create one

**For Gemini models:**
```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.gemini_model`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (endpoint = 'gemini-3.8-flash'); -- or 'gemini-4-argon' for frontier reasoning
```

**For text and multimodal embedding models (`gemini-embedding-2` handles text, image, audio, video, and PDF in a unified space):**
```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.embedding_model`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (endpoint = 'gemini-embedding-2'); -- or 'gemini-embedding-001', 'text-embedding-005', 'multimodalembedding@001'
```

**For text-only task-typed embedding models (`gemini-embedding-001`):**
```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.text_embedding_model`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (endpoint = 'gemini-embedding-001');
```

**For Claude models:**
```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.claude_model`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (endpoint = 'claude-sonnet-4-20250514');
```

**For Document AI processors (ML.PROCESS_DOCUMENT):**
```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.invoice_parser`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (
    REMOTE_SERVICE_TYPE = 'CLOUD_AI_DOCUMENT_V1',
    DOCUMENT_PROCESSOR = 'projects/PROJECT_NUMBER/locations/us/processors/PROCESSOR_ID'
  );
```

**For the other Cloud AI services** — one model per service, and nothing to configure beyond the type:
```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.translate_model`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (REMOTE_SERVICE_TYPE = 'CLOUD_AI_TRANSLATE_V3');
```
Swap the type for `CLOUD_AI_NATURAL_LANGUAGE_V1` (`ML.UNDERSTAND_TEXT`), `CLOUD_AI_VISION_V1` (`ML.ANNOTATE_IMAGE`) or `CLOUD_AI_SPEECH_TO_TEXT_V2` (`ML.TRANSCRIBE`). These statements do not contact the service, so one succeeding is not evidence that the connection can call anything.

### Model and data co-location

The remote model and the data it processes must be in the same region or multi-region. For example, a model created in `us` can only process tables in `us`.

---

## Endpoints

### What is an endpoint?

An endpoint identifies which AI model to use. For Gemini models, you can specify just the model name (e.g., `gemini-3.8-flash` or `gemini-4-argon`) and BigQuery auto-resolves the full endpoint URL on the Gemini Enterprise Agent Platform (formerly Vertex AI). The default when you omit the endpoint is `gemini-3.5-flash-lite` — see [Choosing a Gemini Model Endpoint](../RESOURCES.md#choosing-a-gemini-model-endpoint).

### Where endpoints are specified

| Context | Where | Example |
|---------|-------|---------|
| Scalar functions (AI.GENERATE, etc.) | `endpoint` parameter | `endpoint => 'gemini-3.8-flash'` |
| Remote models | `endpoint` option in CREATE MODEL | `endpoint = 'gemini-3.8-flash'` |
| Embedding scalars (AI.EMBED, AI.SIMILARITY) | `endpoint` parameter | `endpoint => 'gemini-embedding-2'` |

### Model version pinning

- For embedding models, you **must** include the model version: `gemini-embedding-2` (or `gemini-embedding-001`), not `gemini-embedding`.
- For Gemini models in scalar functions, you can use short names: `gemini-3.8-flash` or `gemini-4-argon`.
- When no endpoint is specified, `AI.GENERATE` (and its typed variants and `AI.COUNT_TOKENS`) defaults to `gemini-3.5-flash-lite`; managed functions (`AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`) auto-select a model optimized for cost-to-quality tradeoff.

### Global endpoints

You can specify a full global endpoint URL for cross-region processing, but this means you cannot control or know which region processes your data. Avoid global endpoints if you have data residency requirements.

---

## Quotas and Provisioned Throughput

### Dynamic Shared Quota (DSQ)

By default, AI function calls use dynamic shared quota — a pool shared across all BigQuery users in the region. This is sufficient for development and moderate workloads.

### Provisioned Throughput

For production workloads that need guaranteed capacity, you can purchase [Provisioned Throughput](https://docs.cloud.google.com/vertex-ai/generative-ai/docs/provisioned-throughput/overview). This gives you dedicated quota that isn't shared.

### The `request_type` parameter

Functions that support Provisioned Throughput accept a `request_type` parameter:

| Value | Behavior |
|-------|----------|
| `'UNSPECIFIED'` (default) | Uses Provisioned Throughput if purchased; overflows to DSQ |
| `'DEDICATED'` | Uses only Provisioned Throughput; errors if unavailable |
| `'SHARED'` | Uses only DSQ, even if Provisioned Throughput is purchased |

**Functions that support `request_type`:** AI.GENERATE, AI.GENERATE_BOOL, AI.GENERATE_DOUBLE, AI.GENERATE_INT, AI.GENERATE_TEXT, AI.GENERATE_TABLE, AI.GENERATE_EMBEDDING, ML.GENERATE_TEXT, ML.GENERATE_EMBEDDING.

**Functions that do NOT support `request_type`:** `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG` (DSQ only), `AI.TRANSLATE` (Cloud Translation quota), `AI.CHUNK_DOCUMENT` and `AI.PARSE_DOCUMENT` (Document AI quota), `AI.COUNT_TOKENS` (local estimation), `AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.PREDICT`, `AI.EVALUATE`, `AI.KEY_DRIVERS`, `VECTOR_SEARCH`, `AI.SEARCH`.

### Purchasing Provisioned Throughput

Purchase through the Google Cloud console for a specific Gemini model and region. Important: for the US multi-region, select `us-central1` when purchasing. For the EU multi-region, select `europe-west4`.

### Handling quota errors

When API call volume exceeds quota, some rows may return `RESOURCE_EXHAUSTED` errors in the `status` column. To iterate until all rows succeed, use:
- [BigQuery multi-statement SQL scripts](https://docs.cloud.google.com/bigquery/docs/multi-statement-queries)
- [Dataform workflow pipelines](https://docs.cloud.google.com/dataform/docs/quickstart-create-workflow)

### Enterprise FinOps: Daily GenAI Token Quotas, `gen_ai_stats` Audits & Reservation Guardrails

- **Daily GenAI token quotas:** Enforce project-wide and per-user daily caps in Cloud Quotas (`bigquery.googleapis.com`): `GenAiInputTokensPerDay`, `GenAiInputTokensPerUserPerDay`, `GenAiOutputTokensPerDay`, and `GenAiOutputTokensPerUserPerDay` (note: output quotas include Gemini 4 `thoughts_token_count`; these quotas exclude `AI.EMBED`).
- **Per-job token & cost-optimization audit (`INFORMATION_SCHEMA.JOBS.gen_ai_stats`):** Always filter `WHERE statement_type != 'SCRIPT'` so multi-statement parent jobs do not double-count child statements:

```sql
SELECT
  DATE(creation_time) AS run_date,
  user_email,
  REGEXP_EXTRACT(es.endpoint, r'[^/]+$') AS model_endpoint,
  COUNT(DISTINCT job_id) AS jobs,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.prompt_tokens_details) AS d)) AS input_tokens,
  SUM((SELECT COALESCE(SUM(d.token_count), 0) FROM UNNEST(es.candidates_tokens_details) AS d)) AS output_tokens,
  SUM(COALESCE(es.thoughts_token_count, 0)) AS thoughts_tokens
FROM `region-us`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE creation_time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 7 DAY)
  AND statement_type != 'SCRIPT'
  AND state = 'DONE'
GROUP BY 1, 2, 3
ORDER BY run_date DESC, thoughts_tokens DESC, input_tokens DESC;
```

- **Reservation-only billing guardrails (GA `2026-11-23`):** Set `region-us.reservation_override_mode = 'DISALLOWED'` and `region-us.disable_on_demand_billing = TRUE` via `ALTER PROJECT SET OPTIONS` to prevent ad-hoc AI/ML queries from spilling onto on-demand billing. See the full [Enterprise Governance, Least-Privilege IAM & FinOps Guide](https://github.com/statmike/bigquery-data-science/blob/main/skills/bigquery-mlops/reference/governance-iam-and-finops.md).

---

## Permissions (IAM)

### For end-user credential flows (no connection)

The user running the query needs:
- `roles/bigquery.user` or `roles/bigquery.jobUser` — to run queries
- Access to Vertex AI is implicit through the user's own credentials for Gemini and Vertex AI embedding calls
- **`AI.TRANSLATE` (EUC only):** Enable `translate.googleapis.com` and grant `roles/cloudtranslate.user` on the caller identity (`connection_id` is not accepted)
- **`AI.RANK` & `AI.SEARCH(..., rerank => TRUE)` (EUC only):** Enable `discoveryengine.googleapis.com` and grant `roles/discoveryengine.viewer` on the caller identity (`connection_id` is not accepted on `AI.RANK`)
- **`AI.CHUNK_DOCUMENT` & `AI.PARSE_DOCUMENT` (EUC default):** Enable `documentai.googleapis.com`, grant `roles/storage.objectViewer` on the bucket, and grant `roles/documentai.editor` on the **first** invocation in a region so BigQuery can auto-provision `bq-created-layout-parser` (`roles/documentai.viewer` suffices on subsequent runs once `bq-created-layout-parser` exists)

### For connection-based flows (Least-Privilege Connection IAM Lockdown)

The connection's service account needs:
- `roles/aiplatform.user` — to call Vertex AI endpoints
- For `AI.CHUNK_DOCUMENT(..., connection_id => ...)` and `AI.PARSE_DOCUMENT(..., connection_id => ...)`: `roles/storage.objectViewer` plus `roles/documentai.editor` on first run in a region (`roles/documentai.viewer` thereafter)

The user running the query needs:
- `roles/bigquery.user` or `roles/bigquery.jobUser` — to run queries
- `roles/bigquery.connectionUser` — granted **at the specific connection resource level** (not project-wide), while **withholding `roles/aiplatform.user` from human analysts** so they can only call approved models through BigQuery connections (never directly against `aiplatform.googleapis.com`)

> **Important verified boundaries:**
> 1. **Resource-scoped `connectionUser` via REST (`etag`-safe):** Because `bq` CLI lacks connection-level IAM commands, call the BigQuery Connection REST API (`:getIamPolicy` → merge binding keeping `etag` → `:setIamPolicy`) or Terraform `google_bigquery_connection_iam_member`.
> 2. **Authorized Views do NOT bypass `bigquery.connections.use` (probed live `2026-12-01`):** An Authorized View wrapping `AI.GENERATE(..., connection_id => ...)` fails with `403 Access Denied: User does not have bigquery.connections.use permission` unless the caller also holds `roles/bigquery.connectionUser` on that connection (or outputs are materialized into a governed table behind the view). See the full [Enterprise Governance, Least-Privilege IAM & FinOps Guide](https://github.com/statmike/bigquery-data-science/blob/main/skills/bigquery-mlops/reference/governance-iam-and-finops.md).

### For the Cloud AI service models

`ML.TRANSLATE`, `ML.UNDERSTAND_TEXT`, `ML.ANNOTATE_IMAGE`, `ML.TRANSCRIBE` and `ML.PROCESS_DOCUMENT` call a Cloud AI service rather than a Vertex AI endpoint, so their roles are different — and different from each other. Two are shared by all five:

- `roles/serviceusage.serviceUsageConsumer` — lets the service account consume an API in this project. **Without it every call fails**, even though `CREATE MODEL` succeeds. The easiest one to miss.
- `roles/bigquery.connectionUser` — lets the service account use the connection it belongs to.

Then, per function:

| Function | Service API to enable | Service-specific role | Object table |
|---|---|---|---|
| `ML.TRANSLATE` | `translate.googleapis.com` | `roles/cloudtranslate.user` | — |
| `ML.UNDERSTAND_TEXT` | `language.googleapis.com` | *none exists* | — |
| `ML.ANNOTATE_IMAGE` | `vision.googleapis.com` | *none exists* | `roles/storage.objectViewer` |
| `ML.TRANSCRIBE` | `speech.googleapis.com` | `roles/speech.client` | `roles/storage.objectViewer` |
| `ML.PROCESS_DOCUMENT` | `documentai.googleapis.com` | `roles/documentai.apiUser` (runtime) and `roles/documentai.viewer` (processor metadata at `CREATE MODEL`) | `roles/storage.objectViewer` |

Cloud Vision and Cloud Natural Language have no predefined IAM role of their own — `serviceusage.services.use` is the permission that gates them — so for those two the shared pair is the whole list. `roles/aiplatform.user` is **not** needed by any of these functions; each notebook grants it only for the `AI.*` comparison examples it runs alongside them.

Each of these notebooks creates the connection, grants what it needs, and offers a matching teardown that revokes the bindings and deletes the connection. See [Cloud AI Service Models](../reference/cloud-ai-service-models.md) for the full matrix and the failure messages each missing role produces.

### For AI.SEARCH

The user needs:
- `roles/bigquery.connectionUser` on the connection specified in the table's autonomous embedding generation configuration

### Additional roles for specific features

| Feature | Required Role |
|---------|---------------|
| Create connections | `roles/bigquery.connectionAdmin` |
| Create models | `roles/bigquery.dataEditor` on the dataset |
| Create vector indexes | `roles/bigquery.dataEditor` on the dataset |
| **Alter** vector or search indexes | An Enterprise-edition reservation with a `BACKGROUND` job-type assignment — see [Managing an index](#managing-an-index) |
| Use `BLOCK_NONE` safety setting | Restricted access — requires allowlisting |

---

## Object Tables

### What is an object table?

An [object table](https://cloud.google.com/bigquery/docs/object-table-introduction) is an external table that references unstructured data (PDFs, images, audio, video, etc.) stored in Cloud Storage. Object tables provide metadata columns like `uri`, `content_type`, and `size` — enabling BigQuery to reference external files without loading their contents into a table.

### When do you need one?

- **Required** for `ML.PROCESS_DOCUMENT`, `ML.ANNOTATE_IMAGE` and `ML.TRANSCRIBE` — these functions read their documents, images and audio through an object table
- Useful for any workflow that processes unstructured files from Cloud Storage within BigQuery (`AI.CHUNK_DOCUMENT` and `AI.PARSE_DOCUMENT` can read an object table, an `OBJ.LIST` / `OBJ.MAKE_REF` `ObjectRef`, or a `'gs://...'` URI directly)

### How to create one

```sql
CREATE OR REPLACE EXTERNAL TABLE `PROJECT_ID.DATASET.my_object_table`
  WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (
    object_metadata = 'SIMPLE',
    uris = ['gs://BUCKET/path/to/files/*']
  );
```

- The connection's service account needs `roles/storage.objectViewer` to read from the specified GCS path.
- `object_metadata = 'SIMPLE'` includes `uri`, `generation`, `content_type`, `size`, `md5_hash`, and `updated` columns.
- The `uris` option supports wildcards (`*`) to match multiple files.

### Verifying an object table

```sql
SELECT uri, content_type, size
FROM `PROJECT_ID.DATASET.my_object_table`
LIMIT 5;
```

---

## Document AI Processors

### What is a Document AI processor?

A [Document AI processor](https://cloud.google.com/document-ai/docs/overview) is a cloud resource that applies a specific document understanding model — invoice parsing, OCR, form extraction, layout analysis, etc. — to documents you send it.

### When do you need one?

- **Required** for `ML.PROCESS_DOCUMENT` — you create a processor and a remote model that points to it, and the function uses that model to process documents.
- **Auto-provisioned (zero manual setup)** for [`AI.CHUNK_DOCUMENT`](../reference/document-processing.md#aichunk_document) and [`AI.PARSE_DOCUMENT`](../reference/document-processing.md#aiparse_document) — on their first invocation in a region, BigQuery automatically creates and reuses a Layout Parser processor named `bq-created-layout-parser` (which incurs zero idle hosting fee).

### How to create one

**Via the Google Cloud Console:** Navigate to Document AI > Processors > Create Processor, select a processor type (e.g., Invoice Parser), and choose a location.

**Via the Python client:**
```python
from google.cloud import documentai_v1 as documentai

client = documentai.DocumentProcessorServiceClient()
parent = client.common_location_path('PROJECT_ID', 'us')

processor = client.create_processor(
    parent=parent,
    processor=documentai.Processor(
        display_name='my_invoice_parser',
        type_='INVOICE_PROCESSOR',
    ),
)
print(processor.name)  # Use this in CREATE MODEL
```

### Processor types

| Category | Processor | Type ID |
|----------|-----------|---------|
| Digitize Text | Enterprise Document OCR | `OCR_PROCESSOR` |
| Extract (General) | Form Parser | `FORM_PARSER_PROCESSOR` |
| Extract (General) | Layout Parser | `LAYOUT_PARSER_PROCESSOR` |
| Extract (Pretrained) | Invoice Parser | `INVOICE_PROCESSOR` |
| Extract (Pretrained) | Expense Parser | `EXPENSE_PROCESSOR` |
| Extract (Pretrained) | Bank Statement Parser | `BANK_STATEMENT_PROCESSOR` |
| Extract (Pretrained) | W2 Parser | `FORM_W2_PROCESSOR` |
| Summarize | Summarizer | `SUMMARY_PROCESSOR` |

See the [RESOURCES.md](../RESOURCES.md) entry for `ML.PROCESS_DOCUMENT` for the full list.

### Linking a processor to BigQuery

After creating a processor, create a BigQuery remote model that references it:

```sql
CREATE OR REPLACE MODEL `PROJECT_ID.DATASET.my_parser_model`
  REMOTE WITH CONNECTION `PROJECT_ID.LOCATION.CONNECTION_NAME`
  OPTIONS (
    REMOTE_SERVICE_TYPE = 'CLOUD_AI_DOCUMENT_V1',
    DOCUMENT_PROCESSOR = 'projects/PROJECT_NUMBER/locations/us/processors/PROCESSOR_ID'
  );
```

The `DOCUMENT_PROCESSOR` value is the full resource name returned when you create the processor (e.g., `projects/123456/locations/us/processors/abc123`).

---

## Autonomous Embedding Generation

### What is it?

Autonomous embedding generation automatically creates and maintains embeddings for a text column in a BigQuery table. When you add or update rows, BigQuery asynchronously generates embeddings using the configured model and connection. This is required for `AI.SEARCH` and optional for `VECTOR_SEARCH` (when using STRING columns).

### How to set it up

1. **Create a table with a generated embedding column:**

```sql
CREATE OR REPLACE TABLE `PROJECT_ID.DATASET.my_table` (
  id INT64,
  text_content STRING,
  -- Generated column that auto-embeds text_content (768 dims for CREATE VECTOR INDEX <= 2,000 limit)
  text_embedding ARRAY<FLOAT64>
    GENERATED ALWAYS AS (
      AI.EMBED(
        content => text_content,
        endpoint => 'gemini-embedding-2',
        model_params => JSON '{"outputDimensionality": 768}'
      ).result
    ) STORED
    OPTIONS (asynchronous = TRUE)
);
```

2. **Create a vector index** (recommended for performance):

```sql
CREATE VECTOR INDEX my_index
  ON `PROJECT_ID.DATASET.my_table`(text_embedding)
  OPTIONS (
    index_type = 'IVF',
    distance_type = 'COSINE'
  );
```

> **Size and dimension gates apply.** `CREATE VECTOR INDEX` is rejected outright below **5,000 rows** or when vectors exceed **2,000 dimensions** (`gemini-embedding-2` and `gemini-embedding-001` default to `3,072` dimensions, so pass camelCase `model_params => JSON '{"outputDimensionality": 768}'` on `AI.EMBED` or `STRUCT(768 AS output_dimensionality)` on `AI.GENERATE_EMBEDDING` whenever indexing). Once created, population does not begin until the base table exceeds roughly **10 MB**; below that the index sits at `coverage_percentage` 0 and queries silently fall back to brute force. See [Managing an index](#managing-an-index).

3. **Use AI.SEARCH** to query:

```sql
SELECT *
FROM AI.SEARCH(
  TABLE `PROJECT_ID.DATASET.my_table`,
  'text_content',
  'What is the return policy?',
  top_k => 5,
  distance_type => 'COSINE'
);
```

### Key details

- The `asynchronous = TRUE` option means embeddings are generated in the background after data is inserted.
- Rows without completed embeddings are skipped during search.
- The connection used for embedding generation must have the Vertex AI User role.
- When using `AI.SEARCH`, the search query text is embedded at runtime using the same model and connection configured on the table.

---

## Managing an Index

Creating an index and managing one need different things from your project. **Creating** a vector index, letting it populate, and querying through it all work on plain on-demand billing. **Altering** one does not.

### Reading index state — no reservation needed

| What you want | Where to read it |
|---|---|
| Coverage, staleness, why an index is disabled | `INFORMATION_SCHEMA.VECTOR_INDEXES` / `INFORMATION_SCHEMA.SEARCH_INDEXES` |
| Which columns an index covers | `INFORMATION_SCHEMA.VECTOR_INDEX_COLUMNS` / `INFORMATION_SCHEMA.SEARCH_INDEX_COLUMNS` |
| Vector distribution drift | `VECTOR_INDEX.STATISTICS(TABLE my_table)` |

`VECTOR_INDEX.STATISTICS` takes **exactly one argument**, and it must be a relation — `TABLE my_table`, not the index name and not a string. It returns a single column, `tfdv_drift`, and returns **zero rows** (not an error, 0 bytes scanned) on a table with no index, so it is safe to call unconditionally.

Coverage and drift are **different alarms**. A large batch of new rows whose vectors resemble what is already indexed will collapse `coverage_percentage` while barely moving `tfdv_drift` — that is a coverage problem, resolved by the automatic refresh, not a reason to rebuild. `last_model_build_time` is a third signal again, distinct from `last_refresh_time`.

One field to know about: `last_index_alteration_info` is a `RECORD` and stays `null` until an `ALTER` succeeds. `bq query --format=csv` refuses to print it — use `--format=prettyjson`.

### Altering an index — requires a BACKGROUND reservation

`ALTER VECTOR INDEX ... REBUILD`, `ALTER SEARCH INDEX ... SET OPTIONS (...)` and `ALTER SEARCH INDEX ... ADD COLUMN` all fail on a project with no reservation:

```
Cannot alter vector index on table my_table because there is no BACKGROUND reservation.
```

Index *maintenance* runs as background work, and background work needs slots assigned to it. The check fires **before** validation, so these statements cannot even be dry-run — `--dry_run` returns the same error rather than `Query successfully validated`, even when the named index does not exist.

To enable them you need an **Enterprise-edition reservation with a `BACKGROUND` job-type assignment**. An autoscale reservation with baseline 0 is the cheap shape: it bills only while the alteration is actually running.

```bash
bq mk --location=US --reservation --edition=ENTERPRISE \
  --slots=0 --autoscale_max_slots=50 my-background-res

bq mk --location=US --reservation_assignment \
  --reservation_id=PROJECT_ID:US.my-background-res \
  --job_type=BACKGROUND --assignee_type=PROJECT --assignee_id=PROJECT_ID
```

Reservation IDs accept lowercase alphanumerics and dashes only — **no underscores**.

### Size gates, by index type

| Index type | Gate |
|---|---|
| AI Index (`CREATE AI INDEX`, Preview) | No minimum row gate; up to **1M rows** on-demand (`100M` with `BACKGROUND` reservation) across up to 50 `STRING` columns. Mutually exclusive with `CREATE VECTOR INDEX` and autonomous generated embedding columns; inspect via `INFORMATION_SCHEMA.AI_INDEXES` / `AI_INDEX_COLUMNS`. |
| Vector | `CREATE` rejected below **5,000 rows** or `> 2,000` dims; population waits for roughly **10 MB** |
| Search | `CREATE` succeeds at any size, but the index stays `TEMPORARILY DISABLED` until the base table passes **10 GiB** (`10737418240` bytes) |

A search index on a small table is not an error you will see at `CREATE` time — it shows up later as `index_status` `TEMPORARILY DISABLED` with `coverage_percentage` 0 and a `disable_reason` naming the threshold. Because nothing at demonstration scale clears 10 GiB, this project uses `lexical_search_columns` on a vector index for keyword matching rather than a search index.
