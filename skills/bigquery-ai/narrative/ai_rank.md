> **Source (`statmike/bigquery-data-science`):** **Notebook:** [`bigquery-ai/functions/ai_rank/ai_rank.ipynb`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_rank/ai_rank.ipynb) · **SQL:** [`bigquery-ai/functions/ai_rank/ai_rank.sql`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/functions/ai_rank/ai_rank.sql)

# AI.RANK — BigQuery AI Functions

`AI.RANK` is a table-valued function that reorders the rows of a table or query by how well a `STRING` column answers a search query. Unlike vector search or keyword search—which score the query and each document independently—`AI.RANK` runs a **cross-encoder semantic ranker** that evaluates the query and each row's text *jointly*, returning a `rank` (`INT64`, 1-based), a relevance `score` (`FLOAT64`, `0.0–1.0`), and all input columns passed through unchanged.

**Status:** **GA** (launched `2026-11-17`).

**Prerequisites (End-User Credentials):**
- Enable the **Discovery Engine API** (`discoveryengine.googleapis.com`) in the project running the query.
- Grant the caller **`roles/discoveryengine.viewer`** (which includes `discoveryengine.rankingConfigs.rank`).
- **No `CREATE MODEL` and no `connection_id`** — `AI.RANK` always uses end-user credentials (EUC) and calls the Agent Search / Discovery Engine ranking API directly.

**When to use it:**
- **Stage 2 precision reranking** on top of `VECTOR_SEARCH` or a filtered table/CTE (retrieve top 50–200 candidates cheaply, then cross-encode to find the exact top 5–10)
- Ranking an arbitrary table or query statement (even when no embeddings or AI index exist)
- Ranking a different column than the one searched (for example, searching an embedding on `summary` and reranking on `body`)

**Alternatives:**
- `functions/ai_search` (`AI.SEARCH(..., rerank => TRUE)`) — Single-call retrieval + reranking when your table already has autonomous embedding generation or an AI index
- `functions/vector_search` (`VECTOR_SEARCH`) — Indexed ANN retrieval (and hybrid RRF) over pre-computed embeddings at millions-of-rows scale
- `functions/ai_score` (`AI.SCORE`) — LLM-based rubric scoring on a custom criteria prompt (slower and pricier per row, but supports arbitrary numeric rubrics beyond search relevance)

**Featured in:** `workflows/document_rag` (Document RAG Pipeline) | `workflows/catalog_search` (Catalog Search) | `workflows/enterprise_search_rerank` (Enterprise Search & Rerank)

**References:** `RESOURCES.md` (Full syntax reference) | [Official documentation](https://cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-rank) | `setup` (Setup guide)

---
## Setup

Set your project and location, and authenticate.

> `AI.RANK` needs no BigQuery connection and no `CREATE MODEL` statement — it calls the Discovery Engine Ranking API (`discoveryengine.googleapis.com`) using your end-user credentials (`roles/discoveryengine.viewer`). See the `setup` (Setup Reference) for details.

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
from google.cloud import bigquery
import pandas as pd

client = bigquery.Client(project=PROJECT_ID)
pd.set_option('display.max_colwidth', None)

# Register %%bigquery cell magic (auto-loaded in Colab, needed elsewhere)
%load_ext bigquery_magics
```

---
## Examples — SQL

Progressive examples using the public `bigquery-public-data.bbc_news.fulltext` table (`2,225` BBC news articles with `title`, `category`, `body`, and precomputed `body_embedded` vectors).

```sql
AI.RANK(
  { TABLE table_name | (query_statement) },
  column_to_rank,
  query
  [, model => 'semantic-ranker-default@latest']
  [, top_n => N]
)
```

### 1. Basic 1-stage semantic ranking

Rank all `2,225` headlines in `bbc_news.fulltext` against a natural-language query and return the top 5 matches. Results are ordered by `rank ASC` (`score DESC`), and all input columns pass through automatically — no join back to the base table is required.

```python
query = '''
SELECT
  rank,
  ROUND(score, 4) AS score,
  category,
  title
FROM AI.RANK(
  TABLE `bigquery-public-data.bbc_news.fulltext`,
  'title',
  'downward trends in the housing market',
  top_n => 5
)
'''
client.query(query).to_dataframe()
```

### 2. Choosing `column_to_rank` (short `title` vs long `body`) and pre-filtering for cost

Because `AI.RANK` does not use an index and scores **every row** it receives, passing a filtered query statement (`WHERE category = 'business'`) is the simplest cost-control lever.

Equally important is **which column you rank**:
- Short columns (`title`, `summary`) work best when the query describes the overall subject—long paragraphs dilute the headline topic.
- Long columns (`body`, `description`) are required when the query asks about details that headlines omit—for instance, *"executives who resigned after an accounting scandal"*. Compare ranking `'title'` vs `'body'` on the exact same business cohort below.

```python
query_title = '''
SELECT 'title' AS ranked_col, rank, ROUND(score, 4) AS score, title
FROM AI.RANK(
  (SELECT title, body FROM `bigquery-public-data.bbc_news.fulltext` WHERE category = 'business'),
  'title',
  'executives who resigned after an accounting scandal',
  top_n => 5
)
'''

query_body = '''
SELECT 'body' AS ranked_col, rank, ROUND(score, 4) AS score, title
FROM AI.RANK(
  (SELECT title, body FROM `bigquery-public-data.bbc_news.fulltext` WHERE category = 'business'),
  'body',
  'executives who resigned after an accounting scandal',
  top_n => 5
)
'''

pd.concat(
    [client.query(query_title).to_dataframe(), client.query(query_body).to_dataframe()],
    ignore_index=True,
)
```

### 3. Two-stage retrieval: `VECTOR_SEARCH` (top-50) → `AI.RANK` (top-5)

This is the flagship production architecture for `AI.RANK`:
1. **Stage 1 (`VECTOR_SEARCH`)** retrieves the top `50` semantically related candidates using precomputed `body_embedded` vectors (scales to millions of rows via `CREATE VECTOR INDEX`).
2. **Stage 2 (`AI.RANK`)** cross-encodes only those `50` rows against the user's specific question (`'downward trends in the housing market'`) and returns the top `5`.

Notice how `vector_rank` (Stage 1 bi-encoder order) shifts dramatically after cross-encoder reranking (`rerank_position`) — articles deep in the 50-row candidate pool jump into the top 5 when their body text directly answers the question.

```python
query = '''
SELECT
  rank AS rerank_position,
  vector_rank,
  ROUND(score, 4) AS rerank_score,
  title
FROM AI.RANK(
  (
    SELECT
      ROW_NUMBER() OVER (ORDER BY distance ASC) AS vector_rank,
      base.title AS title,
      base.body AS body
    FROM VECTOR_SEARCH(
      TABLE `bigquery-public-data.bbc_news.fulltext`,
      'body_embedded',
      (
        SELECT body_embedded
        FROM `bigquery-public-data.bbc_news.fulltext`
        WHERE title = 'Bank opts to leave rates on hold'
      ),
      top_k => 50
    )
  ),
  'body',
  'downward trends in the housing market',
  top_n => 5
)
'''
client.query(query).to_dataframe()
```

### 4. Explicit `model` parameter and uncalibrated `score` guidance

You can pass `model => 'semantic-ranker-default@latest'`, though Google recommends omitting `model` so queries automatically pick up ranker improvements.

> **Important guidance on `score`:**
> - `score` (`0.0–1.0`) is **not calibrated across queries** — a threshold like `score > 0.5` may pass 20 rows on one query and drop every relevant result on another.
> - A `score` of **`0.0` is ambiguous**: it can mean either an irrelevant document *or* an unranked entry.
> - Always bound result sets with **`top_n`** or **`WHERE rank <= N`**, never a hardcoded `score` cutoff.

```python
query = '''
SELECT
  rank,
  ROUND(score, 4) AS score,
  title
FROM AI.RANK(
  (SELECT title, body FROM `bigquery-public-data.bbc_news.fulltext` WHERE category = 'tech'),
  'title',
  'open source browser security competition',
  model => 'semantic-ranker-default@latest',
  top_n => 5
)
'''
client.query(query).to_dataframe()
```

### 5. Empirical gotchas: reserved `rank`/`score` columns, silent `NULL`/`''` exclusion, and telemetry

Three production gotchas verified live against BigQuery:
1. **Reserved input column names (`rank`, `score` — case-insensitive):** Because `AI.RANK` emits `rank` and `score` alongside all passthrough columns, any input column named `rank` or `score` (even `RANK` or `SCORE`) fails at query analysis time. Alias those columns (for example, `orig_rank`) before passing the subquery into `AI.RANK`.
2. **Silent `NULL` and empty-string (`''`) exclusion:** Rows where `column_to_rank` is `NULL` or `''` are silently dropped prior to ranking without raising an error, so the output row count can be smaller than the input row count.
3. **Token truncation & `gen_ai_stats`:** Text longer than the ranker's token limit is truncated. Because `AI.RANK` bills through the Discovery Engine Ranking API rather than Gemini endpoints, `INFORMATION_SCHEMA.JOBS.gen_ai_stats` reports `NULL` for `AI.RANK` jobs.

```python
from google.api_core.exceptions import BadRequest

# Gotcha 1: Input column named 'rank' or 'SCORE' collides with reserved outputs
for bad_col in ('rank', 'SCORE'):
    try:
        client.query(f'''
            SELECT * FROM AI.RANK(
              (SELECT 1 AS {bad_col}, 'UK house prices fell' AS txt),
              'txt',
              'housing market'
            )
        ''').result()
    except BadRequest as e:
        print(f"Input column '{bad_col}' -> {e.message}")

# Gotcha 2: Alias reserved columns + observe silent exclusion of NULL and '' rows
safe_query = '''
SELECT
  rank,
  ROUND(score, 4) AS score,
  doc_id,
  orig_rank,
  headline
FROM AI.RANK(
  (
    SELECT doc_id, orig_rank, headline
    FROM UNNEST([
      STRUCT(1 AS doc_id, 10 AS orig_rank, 'UK house prices fell in November' AS headline),
      STRUCT(2, 20, NULL),
      STRUCT(3, 30, ''),
      STRUCT(4, 40, 'Central bank holds interest rates steady')
    ])
  ),
  'headline',
  'housing market downturn'
)
'''
df_gotcha = client.query(safe_query).to_dataframe()
print(f"\n4 input rows (including 1 NULL and 1 '') -> {len(df_gotcha)} ranked rows returned:")
df_gotcha
```

### 6. Choosing the right retrieval & ranking function

| Dimension | `AI.RANK` | `AI.SEARCH(..., rerank => TRUE)` | `AI.SCORE` | `VECTOR_SEARCH` |
|---|---|---|---|---|
| **Function type** | TVF (GA) | TVF (GA) | Scalar (GA) | TVF (GA; single/hybrid Preview) |
| **Mechanism** | Cross-encoder semantic ranker (query + doc scored jointly) | Stage 1 vector/hybrid retrieval + Stage 2 cross-encoder rerank | Gemini LLM rubric scoring (`FLOAT64`) | Bi-encoder ANN vector search (+ optional BM25 RRF) |
| **Index / embedding required?** | No (ranks any table or query) | Yes (autonomous embedding or AI index + 3-arg column) | No | Yes (precomputed `ARRAY<FLOAT64>` + optional vector index) |
| **Credentials & API** | EUC only (`discoveryengine.googleapis.com`, `roles/discoveryengine.viewer`) | Base search + EUC Discovery Engine API for reranking | EUC or `connection_id` (Gemini API) | BigQuery compute only |
| **Outputs** | `rank`, `score` (`0.0–1.0`), passthrough columns | `base` STRUCT, `distance`, `rerank_score` | Custom `FLOAT64` score | `base` STRUCT, `distance` (or RRF score) |
| **Best for** | **Stage 2 reranking on top of `VECTOR_SEARCH`, arbitrary filtered tables, or ranking a different column than searched** | **Single-call semantic/hybrid search + rerank on managed autonomous-embedding or AI-indexed tables** | **Custom LLM rubrics beyond search relevance (e.g., tone, policy risk, lead quality)** | **Fast, scalable Stage 1 candidate generation over millions of precomputed vectors** |

---
## Examples — `%%bigquery` Magics

Run `AI.RANK` directly in a SQL cell with `%%bigquery` — no Python string wrapping required.

### Filtered semantic ranking with `%%bigquery`

```sql
%%bigquery --project {PROJECT_ID}

SELECT
  rank,
  ROUND(score, 4) AS score,
  title
FROM AI.RANK(
  (
    SELECT title, body
    FROM `bigquery-public-data.bbc_news.fulltext`
    WHERE category = 'sport'
  ),
  'body',
  'coach resigns after disappointing tournament exit',
  top_n => 5
)
```

---
## Examples — BigFrames

`AI.RANK` has no direct `bigframes.bigquery.ai` wrapper yet. Use `bpd.read_gbq_query()` to execute `AI.RANK` SQL and work with the ranked output as a BigFrames DataFrame.

```python
import bigframes.pandas as bpd

bpd.options.bigquery.project = PROJECT_ID
bpd.options.bigquery.location = LOCATION
```

### Running `AI.RANK` via `read_gbq_query`

```python
query = """
SELECT
  rank,
  ROUND(score, 4) AS score,
  category,
  title
FROM AI.RANK(
  TABLE `bigquery-public-data.bbc_news.fulltext`,
  'title',
  'central bank interest rate decision',
  top_n => 5
)
"""
df_bf = bpd.read_gbq_query(query)
df_bf.to_pandas()
```
