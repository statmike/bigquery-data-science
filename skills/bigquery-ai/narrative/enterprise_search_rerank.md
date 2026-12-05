> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/workflows/enterprise_search_rerank/enterprise_search_rerank.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/enterprise_search_rerank/enterprise_search_rerank.ipynb)

# Enterprise Search, Cross-Encoder Reranking & FinOps Governance — BigQuery AI Functions

Vector recall alone surfaces broad semantic matches, not necessarily the sharpest top-5 evidence — and running retrieval, multi-label tagging, and executive synthesis over enterprise text creates real token spend that needs to be measured, bounded, and audited. This workflow builds an end-to-end search, classification, synthesis, and FinOps governance pipeline inside BigQuery SQL over two public datasets (`bigquery-public-data.bbc_news.fulltext` and `bigquery-public-data.stackoverflow.posts_questions`):

1. **Index** a 250-article BBC News sample two ways: a managed `CREATE AI INDEX ... (AUTO COLUMNS)` table alongside an in-BigQuery embedded table (`embeddinggemma-2` on full article `body` and `embeddinggemma-300m` on `title`)
2. **Retrieve and rerank** the same analyst query three ways: 2-argument `AI.SEARCH`, 3-argument `AI.SEARCH(..., rerank => TRUE)`, and two-stage `VECTOR_SEARCH` → `AI.RANK`
3. **Tag** retrieved articles with multi-label `AI.CLASSIFY`, and benchmark `AI.CLASSIFY(..., output_mode => 'multi', optimization_mode => 'MINIMIZE_COST')` over 3,600 Stack Overflow questions backed by `embeddinggemma-300m` embeddings
4. **Synthesize** the top-5 cross-encoder reranked articles into a typed `STRUCT` with `AI.AGG` (`output_schema` with `NOT NULL OPTIONS`), comparing `gemini-4-neon` against `gemini-3.8-flash`
5. **Audit** the embedding, classification, and synthesis jobs from Steps 1, 3, and 4 in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`, measuring prompt, candidate, and reasoning (`thoughts_token_count`) tokens alongside `cost_optimization_stats` (Step 2's `AI.RANK` and `AI.SEARCH(..., rerank => TRUE)` bill through the Discovery Engine Ranking API and leave `gen_ai_stats` as `NULL`)

**What this demonstrates:**
- Zero-ETL indexing trade-offs: managed `CREATE AI INDEX ... (AUTO COLUMNS)` (Preview) versus explicit in-BigQuery `AI.EMBED` with long-context `embeddinggemma-2` (Preview, 8,192-token window, `$0` Agent Platform spend) and `embeddinggemma-300m` (GA, BigQuery slots only, `$0` token spend) — and why an AI index and explicit vector columns live on separate tables
- Stage 2 cross-encoder precision: why 2-argument `AI.SEARCH` searches across every AI-indexed column while inline `AI.SEARCH(..., rerank => TRUE)` (GA) requires naming one `STRING` column, and how two-stage `VECTOR_SEARCH` (top-30) → `AI.RANK` (top-5, GA) reorders broad vector recall
- Cost-optimized multi-label tagging at scale: standard LLM inference on small cohorts (`< 3,000` rows) versus distilled `MINIMIZE_COST` multi-label `AI.CLASSIFY` (GA) over 3,600 rows paired with slot-only `embeddinggemma-300m` embeddings
- Typed aggregation and reasoning-token accounting: enforcing required fields via `output_schema` `NOT NULL OPTIONS(description=...)` in `AI.AGG`, and comparing `thoughts_token_count` between `gemini-4-neon` and `gemini-3.8-flash`
- End-to-end FinOps and IAM governance: querying `INFORMATION_SCHEMA.JOBS.gen_ai_stats` across Steps 1, 3, and 4 (filtering `statement_type != 'SCRIPT'` to avoid double-counting), noting that Discovery Engine reranking jobs in Step 2 leave `gen_ai_stats` as `NULL`, inspecting `cost_optimization_stats`, and applying daily token quotas alongside EUC-only and connection-scoped IAM boundaries

**Functions used:** `functions/ai_search` (`AI.SEARCH`) | `functions/ai_rank` (`AI.RANK`) | `functions/ai_embed` (`AI.EMBED`) | `functions/vector_search` (`VECTOR_SEARCH`) | `functions/ai_classify` (`AI.CLASSIFY`) | `functions/ai_agg` (`AI.AGG`)

**Prerequisites:**
- Enable `bigquery.googleapis.com`, `aiplatform.googleapis.com`, and `discoveryengine.googleapis.com`
- Caller needs `roles/discoveryengine.viewer` (end-user credentials) for `AI.RANK` and `AI.SEARCH(..., rerank => TRUE)`
- No `CREATE MODEL` and no BigQuery connection required

**References:** `README.md` (BigQuery AI README) | `RESOURCES.md` (Full syntax reference) | `setup` (Setup & Governance Guide)

---
## Setup

Set your project and location, authenticate, and ensure the shared `bq_ai_functions` dataset exists. We also keep a `job_ledger` dict to record the embedding, classification, and synthesis `job_id`s from Steps 1, 3, and 4 for the Step 5 FinOps audit (Step 2's `AI.RANK` and `AI.SEARCH(..., rerank => TRUE)` bill through the Discovery Engine Ranking API and leave `gen_ai_stats` as `NULL`).

```python
import os
from pathlib import Path
import google.auth

PROJECT_ID = 'your-gcp-project-id'  # <-- Replace with your project ID (or leave to auto-detect)
if PROJECT_ID == 'your-gcp-project-id':
    for _p in [Path.cwd(), *Path.cwd().parents]:
        if (_p / '.env').is_file():
            for _k, _v in (l.split('=', 1) for l in (_p / '.env').read_text().splitlines() if '=' in l and not l.strip().startswith('#')):
                os.environ.setdefault(_k.strip(), _v.strip().strip('\'"'))
            break
    PROJECT_ID = os.environ.get('GOOGLE_CLOUD_PROJECT') or google.auth.default()[1] or 'your-gcp-project-id'
LOCATION = 'US'  # BigQuery dataset location
DATASET_ID = 'bq_ai_functions'  # Shared dataset across all notebooks
```

### Environment

> **Already set up the project environment?** The cell below is a no-op — packages are already in your kernel. See the `setup` (Setup Reference) for details.
>
> **Running standalone** (Colab, Colab Enterprise, Vertex AI Workbench)? The cell below installs required packages into your current kernel.

```python
import time
from google.cloud import bigquery
import pandas as pd

client = bigquery.Client(project=PROJECT_ID)
pd.set_option('display.max_colwidth', None)

# Create shared dataset (idempotent)
dataset = bigquery.Dataset(bigquery.DatasetReference(PROJECT_ID, DATASET_ID))
dataset.location = LOCATION
client.create_dataset(dataset, exists_ok=True)
print(f'Dataset {PROJECT_ID}.{DATASET_ID} ready')

# Track job IDs across Steps 1-4 for Step 5 live FinOps audit
job_ledger = {}
NO_CACHE = bigquery.QueryJobConfig(use_query_cache=False)
```

---
## Step 1 — Zero-ETL Indexing Comparison: `CREATE AI INDEX` vs In-BigQuery `embeddinggemma-2` & `embeddinggemma-300m`

First we prepare a 250-article enterprise news corpus from `bigquery-public-data.bbc_news.fulltext` across two complementary tables (kept separate because **`CREATE AI INDEX` and `CREATE VECTOR INDEX` / autonomous embeddings are mutually exclusive on the same table**). Ordering by `FARM_FINGERPRINT(title)` samples deterministically across the full corpus rather than taking only the first letter of the alphabet (`ORDER BY title` would bias the sample to punctuation and A-initial headlines):

1. **`workflow_esr_bbc_index`**: Standard table indexed with Preview **`CREATE AI INDEX ... (AUTO COLUMNS)`** — no embedding DDL and no connection, automatically covering `title`, `category`, and `body`.
2. **`workflow_esr_bbc_embedded`**: Precomputed in-BigQuery vectors comparing long-context **`embeddinggemma-2`** (Preview, `8,192` ctx, `768` dims, billed by BQ compute + model input tokens, `$0` Agent Platform spend) on full article `body` against **`embeddinggemma-300m`** (GA, `2,048` ctx, `768` dims, BQ slots only, `$0` token spend) on `title`.

```python
# Ensure idempotent re-runs: CREATE OR REPLACE TABLE rejects an existing AI index
client.delete_table(f'{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index', not_found_ok=True)

# 1a. Build standard table + managed CREATE AI INDEX (AUTO COLUMNS)
client.query(f'''
CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index` AS
SELECT title, category, body
FROM `bigquery-public-data.bbc_news.fulltext`
WHERE title IS NOT NULL AND body IS NOT NULL
ORDER BY FARM_FINGERPRINT(title)
LIMIT 250
''').result()

client.query(f'''
CREATE AI INDEX esr_bbc_ai_index
ON `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index` (AUTO COLUMNS)
''').result()
print('AI index esr_bbc_ai_index created — building in background while we embed table 2...')

# 1b. Build parallel table using in-BigQuery embeddinggemma-2 (body) and embeddinggemma-300m (title)
embed_job = client.query(
    f'''
    CREATE OR REPLACE TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_embedded` AS
    SELECT
      title,
      category,
      body,
      LENGTH(body) AS body_chars,
      AI.EMBED(body, model => 'embeddinggemma-2').result AS body_gemma2_emb,
      AI.EMBED(title, model => 'embeddinggemma-300m').result AS title_gemma300m_emb
    FROM `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index`
    ''',
    job_config=NO_CACHE,
)
embed_job.result()
job_ledger['step1_in_bq_embeddings'] = embed_job.job_id

# Verify dimensions on workflow_esr_bbc_embedded
display(client.query(f'''
SELECT
  COUNT(*) AS articles,
  MAX(body_chars) AS max_body_chars,
  ANY_VALUE(ARRAY_LENGTH(body_gemma2_emb)) AS gemma2_dims,
  ANY_VALUE(ARRAY_LENGTH(title_gemma300m_emb)) AS gemma300m_dims
FROM `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_embedded`
''').to_dataframe())

# Poll INFORMATION_SCHEMA.AI_INDEXES until 100% coverage
for attempt in range(40):
    idx_df = client.query(f'''
        SELECT table_name, index_name, coverage_percentage, unindexed_row_count, total_logical_bytes
        FROM `{PROJECT_ID}.{DATASET_ID}.INFORMATION_SCHEMA.AI_INDEXES`
        WHERE table_name = 'workflow_esr_bbc_index'
    ''').to_dataframe()
    cov = int(idx_df['coverage_percentage'].iloc[0]) if len(idx_df) and pd.notna(idx_df['coverage_percentage'].iloc[0]) else 0
    if cov == 100:
        print(f'AI index reached 100% coverage (poll {attempt + 1})')
        break
    time.sleep(5)

display(idx_df)
display(client.query(f'''
SELECT table_name, index_name, index_column_name
FROM `{PROJECT_ID}.{DATASET_ID}.INFORMATION_SCHEMA.AI_INDEX_COLUMNS`
WHERE table_name = 'workflow_esr_bbc_index'
''').to_dataframe())
```

---
## Step 2 — Two-Stage Retrieval & Cross-Encoder Reranking (`AI.SEARCH` vs `VECTOR_SEARCH` → `AI.RANK`)

Run the same analyst query across three retrieval patterns:
- **Pattern A (2-arg AI Index):** `AI.SEARCH(TABLE workflow_esr_bbc_index, query)` searches across all AI-indexed columns (`title`, `category`, `body`) in one call.
- **Pattern B (3-arg AI Index + GA `rerank => TRUE`):** Naming a single `STRING` column (`'body'`) enables inline Discovery Engine cross-encoder reranking (`rerank_score` descending). *(2-arg `AI.SEARCH` rejects `rerank => TRUE` because cross-encoding must pair `query` against one target column.)*
- **Pattern C (`VECTOR_SEARCH` → GA `AI.RANK`):** Stage 1 retrieves top-30 candidates via `VECTOR_SEARCH` over the long-context `embeddinggemma-2` vectors (`$0` Agent Platform embedding spend), and Stage 2 cross-encodes `'body'` with `AI.RANK(..., top_n => 5)`. Comparing `vector_rank` against `rerank_position` shows how much the cross-encoder reorders the initial vector list.

```python
SEARCH_QUERY = 'central bank interest rate decisions and inflation outlook'

# Pattern A: 2-arg AI.SEARCH across all AI-indexed columns
df_2arg = client.query(f'''
SELECT base.title, base.category, ROUND(distance, 4) AS distance
FROM AI.SEARCH(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index`,
  '{SEARCH_QUERY}',
  top_k => 5
)
ORDER BY distance
''').to_dataframe()
print('=== Pattern A: 2-arg AI.SEARCH (all AI-indexed columns) ===')
display(df_2arg)

# Pattern B: 3-arg AI.SEARCH + GA rerank => TRUE
df_rerank = client.query(f'''
SELECT base.title, base.category, ROUND(distance, 4) AS distance, ROUND(rerank_score, 4) AS rerank_score
FROM AI.SEARCH(
  TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index`,
  'body',
  '{SEARCH_QUERY}',
  top_k => 5,
  rerank => TRUE,
  options => '{{"reranker": {{"num_candidates": 25}}}}'
)
''').to_dataframe()
print('=== Pattern B: 3-arg AI.SEARCH(rerank => TRUE) ===')
display(df_rerank)

# Pattern C: Two-stage VECTOR_SEARCH (top-30 over embeddinggemma-2) -> AI.RANK (top-5)
df_two_stage = client.query(f'''
SELECT
  rank AS rerank_position,
  vector_rank,
  ROUND(score, 4) AS rerank_score,
  category,
  title
FROM AI.RANK(
  (
    SELECT
      ROW_NUMBER() OVER (ORDER BY distance ASC) AS vector_rank,
      base.title AS title,
      base.category AS category,
      base.body AS body
    FROM VECTOR_SEARCH(
      TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_embedded`,
      'body_gemma2_emb',
      query_value => (AI.EMBED('{SEARCH_QUERY}', model => 'embeddinggemma-2')).result,
      top_k => 30,
      distance_type => 'COSINE'
    )
  ),
  'body',
  '{SEARCH_QUERY}',
  top_n => 5
)
ORDER BY rerank_position
''').to_dataframe()
print('=== Pattern C: VECTOR_SEARCH (embeddinggemma-2, top-30) -> AI.RANK (top-5) ===')
display(df_two_stage)
```

---
## Step 3 — Optimized-Mode Multi-Label Tagging (`AI.CLASSIFY`)

`AI.CLASSIFY` optimized mode (`optimization_mode => 'MINIMIZE_COST'`, GA) supports both single-label and multi-label classification (`output_mode => 'multi'`) on cohorts of roughly 3,000 or more rows. BigQuery trains a local distilled classifier over the supplied embeddings and enforces an automatic per-category Macro F1 quality gate before serving distilled predictions.

Below we run both paths:
1. Multi-label tagging on the retrieved top-10 BBC cohort, which uses standard LLM inference because 10 rows is below the distillation threshold.
2. Multi-label `MINIMIZE_COST` tagging across 3,600 technical questions from `bigquery-public-data.stackoverflow.posts_questions` paired with slot-only `embeddinggemma-300m` embeddings, recording `cost_optimization_stats` for the Step 5 audit.

```python
# 3a. Multi-label topic tagging on the top 10 reranked BBC articles
bbc_tags_job = client.query(
    f'''
    WITH top10 AS (
      SELECT title, category, body
      FROM AI.RANK(
        TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_index`,
        'body',
        '{SEARCH_QUERY}',
        top_n => 10
      )
    )
    SELECT
      title,
      category AS orig_category,
      AI.CLASSIFY(
        title,
        ['macroeconomics', 'monetary_policy', 'equities', 'politics', 'technology'],
        output_mode => 'multi'
      ) AS multi_tags
    FROM top10
    ''',
    job_config=NO_CACHE,
)
display(bbc_tags_job.to_dataframe())
job_ledger['step3a_bbc_classify'] = bbc_tags_job.job_id

# 3b. GA Optimized-Mode multi-label classification on 3,600 KB questions ($0 Vertex embedding spend)
opt_cls_job = client.query(
    '''
    WITH docs AS (
      SELECT title, AI.EMBED(title, model => 'embeddinggemma-300m').result AS emb
      FROM (
        (SELECT title FROM `bigquery-public-data.stackoverflow.posts_questions`
         WHERE tags LIKE '%sql%' AND title IS NOT NULL AND creation_date >= TIMESTAMP '2022-01-01' LIMIT 1200)
        UNION ALL
        (SELECT title FROM `bigquery-public-data.stackoverflow.posts_questions`
         WHERE tags LIKE '%android%' AND title IS NOT NULL AND creation_date >= TIMESTAMP '2022-01-01' LIMIT 1200)
        UNION ALL
        (SELECT title FROM `bigquery-public-data.stackoverflow.posts_questions`
         WHERE tags LIKE '%css%' AND title IS NOT NULL AND creation_date >= TIMESTAMP '2022-01-01' LIMIT 1200)
      )
    )
    SELECT
      COUNT(*) AS total_rows,
      COUNTIF('sql' IN UNNEST(cats)) AS sql_cnt,
      COUNTIF('android' IN UNNEST(cats)) AS android_cnt,
      COUNTIF('css' IN UNNEST(cats)) AS css_cnt
    FROM (
      SELECT AI.CLASSIFY(
        title,
        [('sql', 'SQL databases, queries, SELECT, JOIN, PostgreSQL, MySQL, BigQuery'),
         ('android', 'Android mobile app development, Kotlin, Android Studio, Jetpack, APK'),
         ('css', 'CSS styling, HTML layout, flexbox, grid, Bootstrap, Tailwind, TailwindCSS')],
        output_mode => 'multi',
        embeddings => emb,
        optimization_mode => 'MINIMIZE_COST'
      ) AS cats
      FROM docs
    )
    ''',
    job_config=NO_CACHE,
)
print('=== GA Optimized-Mode Multi-Label AI.CLASSIFY (3,600 KB rows) ===')
display(opt_cls_job.to_dataframe())
job_ledger['step3b_optimized_classify'] = opt_cls_job.job_id
```

---
## Step 4 — Grounded Executive Synthesis (`gemini-4-neon` vs `gemini-3.8-flash` with `AI.AGG` `NOT NULL OPTIONS`)

Roll up the top-5 cross-encoder reranked BBC articles into a typed executive brief using `AI.AGG` with `output_schema` and `NOT NULL OPTIONS(description="...")`. Running the identical prompt against both `gemini-4-neon` and `gemini-3.8-flash` lets Step 5 compare their prompt, candidate, and internal reasoning (`thoughts_token_count`) token footprints side by side.

```python
def make_agg_sql(endpoint_name):
    return f"""
    WITH top5 AS (
      SELECT
        CONCAT('[', title, '] ', LEFT(body, 600)) AS excerpt
      FROM AI.RANK(
        (
          SELECT base.title AS title, base.body AS body
          FROM VECTOR_SEARCH(
            TABLE `{PROJECT_ID}.{DATASET_ID}.workflow_esr_bbc_embedded`,
            'body_gemma2_emb',
            query_value => (AI.EMBED('{SEARCH_QUERY}', model => 'embeddinggemma-2')).result,
            top_k => 30,
            distance_type => 'COSINE'
          )
        ),
        'body',
        '{SEARCH_QUERY}',
        top_n => 5
      )
    )
    SELECT
      '{endpoint_name}' AS endpoint,
      AI.AGG(
        excerpt,
        'Synthesize the key monetary policy and economic themes across these 5 articles.',
        endpoint => '{endpoint_name}',
        output_schema => '''
          headline_brief STRING NOT NULL OPTIONS(description="One-sentence executive headline"),
          key_risks ARRAY<STRING> OPTIONS(description="Up to 3 concise macro risks"),
          policy_outlook STRING NOT NULL OPTIONS(description="Concise 1-2 sentence policy outlook")
        '''
      ).*
    FROM top5
    """

neon_job = client.query(make_agg_sql('gemini-4-neon'), job_config=NO_CACHE)
flash_job = client.query(make_agg_sql('gemini-3.8-flash'), job_config=NO_CACHE)
job_ledger['step4a_agg_gemini4_neon'] = neon_job.job_id
job_ledger['step4b_agg_gemini38_flash'] = flash_job.job_id

display(pd.concat([neon_job.to_dataframe(), flash_job.to_dataframe()], ignore_index=True))
```

---
## Step 5 — Live FinOps & Token Governance Audit (`INFORMATION_SCHEMA.JOBS.gen_ai_stats`)

Every generative and built-in model call writes per-job telemetry to `region-<LOCATION>.INFORMATION_SCHEMA.JOBS.gen_ai_stats`. Always filter with `WHERE statement_type != 'SCRIPT'` so multi-statement scripts are not double-counted.

Below we inspect the embedding, classification, and synthesis jobs recorded from Steps 1, 3, and 4 (Step 2's `AI.RANK` and `AI.SEARCH(..., rerank => TRUE)` bill through the Discovery Engine Ranking API and leave `gen_ai_stats` as `NULL`) to show:
1. **Endpoint token breakdown:** `embeddinggemma-300m` logs `NULL` billed tokens (BigQuery slots only), `embeddinggemma-2` logs input tokens only (zero Agent Platform spend), and `gemini-4-neon` logs `thoughts_token_count` (billed at output token rates) alongside `input_tokens` and `output_tokens`.
2. **Function and cost-optimization telemetry:** `num_processed_rows`, `num_cost_optimized_rows`, and predicted Macro F1 from Step 3b's `MINIMIZE_COST` run.

**Production Governance Checklist (see `setup` (Setup & Governance Guide)):**
- **Daily GenAI Token Quotas:** Cap blast radius per user and project via `GenAiInputTokensPerUserPerDay` (default `150B`) and `GenAiOutputTokensPerUserPerDay` (default `15B`, which includes `thoughts_token_count` and excludes `AI.EMBED`).
- **Least-Privilege Connection Isolation:** For connection-backed Gemini calls, grant analysts connection-scoped `roles/bigquery.connectionUser` via REST `:getIamPolicy`/`:setIamPolicy` (`etag`) while withholding `roles/aiplatform.user` from human identities (keeping `aiplatform.googleapis.com` enabled on the project). Authorized views do not bypass `bigquery.connections.use` — callers querying a view that runs `AI.GENERATE(..., connection_id => ...)` still need connection-scoped `roles/bigquery.connectionUser`.
- **EUC-Only Boundary:** `AI.RANK` and `AI.SEARCH(..., rerank => TRUE)` always run under end-user credentials (`roles/discoveryengine.viewer`), never a BigQuery connection.

```python
time.sleep(3)

job_case = '\n'.join(f"    WHEN '{jid}' THEN '{step}'" for step, jid in job_ledger.items())
job_in = ', '.join(f"'{jid}'" for jid in job_ledger.values())

# 1. Endpoint-level token audit across Steps 1-4
endpoint_audit_df = client.query(f'''
SELECT
  CASE job_id
{job_case}
  END AS pipeline_stage,
  REGEXP_EXTRACT(es.endpoint, r'[^/]+$') AS endpoint,
  es.traffic_type,
  (SELECT SUM(d.token_count) FROM UNNEST(es.prompt_tokens_details) AS d) AS input_tokens,
  (SELECT SUM(d.token_count) FROM UNNEST(es.candidates_tokens_details) AS d) AS output_tokens,
  es.thoughts_token_count
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.endpoint_stats) AS es
WHERE job_id IN ({job_in})
  AND statement_type != 'SCRIPT'
  AND es.endpoint NOT IN ('FN_UNISERVE_EMBED_ID')
ORDER BY pipeline_stage, endpoint
''').to_dataframe()
print('=== Endpoint Token Telemetry (INFORMATION_SCHEMA.JOBS.gen_ai_stats) ===')
display(endpoint_audit_df)

# 2. Function & Cost-Optimization audit across managed AI calls
fn_audit_df = client.query(f'''
SELECT
  CASE job_id
{job_case}
  END AS pipeline_stage,
  fs.function_name,
  fs.num_processed_rows,
  fs.cost_optimization_stats.num_cost_optimized_rows,
  fs.cost_optimization_stats.message AS optimization_message
FROM `region-{LOCATION.lower()}`.INFORMATION_SCHEMA.JOBS,
  UNNEST(gen_ai_stats.function_stats) AS fs
WHERE job_id IN ({job_in})
  AND statement_type != 'SCRIPT'
ORDER BY pipeline_stage, fs.function_name
''').to_dataframe()
print('=== Function & Cost Optimization Telemetry ===')
display(fn_audit_df)
```

---
## Choosing an indexing and reranking architecture

The three retrieval patterns in Steps 1 and 2 trade setup simplicity against column control, context length, and billing predictability:

| Dimension | `CREATE AI INDEX` + 2-arg `AI.SEARCH` | `CREATE AI INDEX` + 3-arg `AI.SEARCH(..., rerank => TRUE)` | In-BigQuery `AI.EMBED` (`embeddinggemma-2`/`300m`) + `VECTOR_SEARCH` → `AI.RANK` |
|---|---|---|---|
| **Launch stage** | Preview (`CREATE AI INDEX` and 2-arg form) | `CREATE AI INDEX` Preview; `rerank => TRUE` GA | `embeddinggemma-300m`, `VECTOR_SEARCH`, `AI.RANK` GA (`embeddinggemma-2` Preview) |
| **Table and index setup** | One `CREATE AI INDEX ... (AUTO COLUMNS)` statement; no embedding column or connection | Same AI index as 2-arg; no embedding column or connection | Materialized `ARRAY<FLOAT64>` column(s); supports `CREATE VECTOR INDEX` (when >= 5,000 rows and ~10 MB) and `lexical_search_columns` |
| **Columns searched** | All AI-indexed `STRING` columns (`title`, `category`, `body`) in one call | One named `STRING` column (`'body'`) required by `rerank => TRUE` | Separate embedding columns per field (`embeddinggemma-2` 8,192-token `body`, `embeddinggemma-300m` `title`), and `AI.RANK` can score any `STRING` column |
| **Stage 2 cross-encoder** | None — single-stage vector distance only | Inline Discovery Engine reranker (`rerank_score` descending, `options => '{"reranker": {"num_candidates": N}}'`) | Explicit two-stage `VECTOR_SEARCH` (top-K) → `AI.RANK(..., top_n => N)` with visibility into `vector_rank` vs `rerank_position` |
| **IAM and billing** | Managed AI index background slots (`STARTS_WITH(job_id, 'gc_')` in `INFORMATION_SCHEMA.JOBS`) | Same AI index + EUC `roles/discoveryengine.viewer` for Discovery Engine Ranking API | `$0` Agent Platform embedding spend (`embeddinggemma-300m` BQ slots only; `embeddinggemma-2` BQ compute + input tokens in `gen_ai_stats`) + EUC `roles/discoveryengine.viewer` for `AI.RANK` |
| **Table constraints** | Mutually exclusive with `CREATE VECTOR INDEX` and autonomous embeddings; standard tables only | Same AI index exclusivity; `NULL`/`''` target rows dropped before reranking | Works on any table or CTE; `AI.RANK` rejects input columns literally named `rank` or `score` |
| **Best for** | Fast multi-column semantic discovery over standard tables with minimal DDL | Single-call top-K precision on one text column without managing embedding columns | Long-context (`8,192`-token) or multi-field corpora needing full control over embeddings, vector/hybrid indexes, and two-stage reranking |
