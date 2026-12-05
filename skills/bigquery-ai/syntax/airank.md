# `AI.RANK`

> **Source:** [`bigquery-ai/reference/embedding-generation-and-semantic-search.md#airank`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/embedding-generation-and-semantic-search.md#airank)

- **Description:** Table-valued function that reorders the rows of a table or query statement by how well a `STRING` column answers a search query using a cross-encoder semantic ranker. Evaluates the search query and each row's text jointly, returning `rank` (`INT64`), `score` (`FLOAT64`), and all input columns passed through without needing a join.
- **Use cases:** Stage 2 cross-encoder reranking over `VECTOR_SEARCH` candidate pools (RAG, semantic/catalog search), ranking arbitrary filtered tables/CTEs without precomputed embeddings, ranking a long `body` column after searching on a short `title`/`summary`.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-rank)
- **Type:** Table-valued function (TVF) -- **GA** (launched `2026-11-17`)

**Prerequisites (End-User Credentials):**
- Enable the **Discovery Engine API** (`discoveryengine.googleapis.com`) in the project running the query.
- Caller requires **`roles/discoveryengine.viewer`** (`discoveryengine.rankingConfigs.rank`).
- **No `CREATE MODEL` and no `connection_id`** — always runs with end-user credentials (EUC).

**Syntax:**
```sql
AI.RANK(
  { TABLE table_name | (query_statement) },
  column_to_rank,
  query
  [, model => 'semantic-ranker-default@latest']
  [, top_n => top_n]
)
```

**Inputs:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `table_name` / `(query_statement)` | Table or Query | Required | Input rows to rank. **GOTCHA (verified live):** Input cannot contain any column named `rank` or `score` in any letter case (`RANK`, `SCORE`, etc.) — fails with `input column name '...' collides with the reserved output columns 'rank' or 'score'`. Alias conflicting columns before passing them in. |
| `column_to_rank` | STRING literal | Required | Name of the `STRING` column to evaluate against `query`. Rows with `NULL` or `''` in `column_to_rank` are **silently excluded** without error. Text exceeding the model's token limit is truncated. |
| `query` | STRING | Required | Non-empty search query string to rank each row against. |
| `model` | Named arg, STRING | Optional | Ranking model name. Defaults to `'semantic-ranker-default@latest'`. Google recommends omitting `model` so queries automatically inherit model improvements. |
| `top_n` | Named arg, INT64 | Optional | Positive integer bounding the maximum rows returned. Omit to return all non-empty ranked rows. |

**Outputs:**

| Column | Type | Description |
|--------|------|-------------|
| `rank` | INT64 | 1-based position in the ranked result set (output sorted by `rank ASC`). |
| `score` | FLOAT64 | Relevance score in `[0.0, 1.0]` (higher = more relevant). **Not calibrated across queries**; `0.0` is ambiguous (irrelevant OR unranked). Always filter using `top_n` or `rank`, never a static `score > 0.5` cutoff. |
| *Input columns* | *Passthrough* | Every column from `table_name` or `query_statement` is returned unchanged. |

**Best practices:**
- **Use two-stage retrieval at scale:** `AI.RANK` does not use an index and bills for every input row via the Discovery Engine Ranking API (`INFORMATION_SCHEMA.JOBS.gen_ai_stats` reports `NULL` for `AI.RANK` jobs). Retrieve top 50–200 candidates with `VECTOR_SEARCH` or a `WHERE`-filtered query first, then rerank with `AI.RANK(..., top_n => 5)`.
- **Pick the right `column_to_rank`:** Rank short columns (`title`, `summary`) for topic queries; rank longer columns (`body`, `description`) when the answer lies inside paragraph details absent from headlines.

**Limitations:** `STRING` columns only (no `ObjectRef`); EUC only (no `connection_id`); no index acceleration; reserved `rank`/`score` input column names rejected; `NULL`/`''` rows silently omitted; long texts truncated at ranker token limit.

**BigFrames API:** No direct `bigframes.bigquery.ai.rank()` wrapper yet. Use `%%bigquery` magics or `bpd.read_gbq_query()` to run `AI.RANK` SQL from BigFrames.

---
