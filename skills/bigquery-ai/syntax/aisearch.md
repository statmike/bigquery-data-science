# `AI.SEARCH`

> **Source:** [`bigquery-ai/reference/embedding-generation-and-semantic-search.md#aisearch`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/embedding-generation-and-semantic-search.md#aisearch)

- **Description:** Table-valued function for semantic search, hybrid search, and semantic reranking on tables that have **autonomous embedding generation** or a managed **AI index** (`CREATE AI INDEX`, Preview). Embeds the search query at runtime and searches the table without manual embedding management.
- **Use cases:** Semantic search, hybrid semantic + keyword search, single-call retrieval + cross-encoder reranking, zero-DDL multi-column text search, recommendation, classification, clustering, outlier detection.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-search) · [AI indexes documentation](https://docs.cloud.google.com/bigquery/docs/ai-index)
- **Type:** Table-valued function (TVF) -- **GA** (`rerank => TRUE` GA `2026-11-17`; `mode` and `CREATE AI INDEX` / 2-arg form are **Preview**)

**Syntax (autonomous embedding table or single-column search):**
```sql
AI.SEARCH(
  { TABLE base_table | base_table_query },
  column_to_search,
  query_value
  [, mode => mode_value]
  [, top_k => top_k_value]
  [, distance_type => distance_type_value]
  [, rerank => rerank_value]
  [, options => options_value]
)
```

**Syntax (table with `CREATE AI INDEX` — Preview, searches across all indexed columns):**
```sql
CREATE AI INDEX index_name
ON dataset.table_name ({ AUTO COLUMNS | col1, col2, ... });

AI.SEARCH(
  { TABLE base_table | base_table_query },
  query_value
  [, mode => mode_value]
  [, top_k => top_k_value]
  [, distance_type => distance_type_value]
  [, options => options_value]
)
```

**Inputs:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `base_table` / `base_table_query` | Table/Query | Required | Table to search. Must have autonomous embedding generation enabled or an AI index (`CREATE AI INDEX`). |
| `column_to_search` | STRING literal | Required (unless table has an AI index and `rerank` is FALSE) | Name of the **source column** (`STRING` or `ObjectRef`, not the generated embedding column). Omit for 2-argument search across all AI-indexed columns; **must be supplied when `rerank => TRUE`** even on an AI-indexed table (verified live `2026-12-01`). |
| `query_value` | STRING literal or ObjectRef | Required | Search query text (or `ObjectRef` when searching a multimodal autonomous-embedding table). Must be a non-empty `STRING` literal or query parameter when `rerank => TRUE` (`ObjectRef` not supported with `rerank => TRUE`). |
| `mode` | Named arg, STRING | Optional (Preview) | `AUTO` (default), `VECTOR`, or `HYBRID`. See below. |
| `top_k` | Named arg, INT64 | Optional | Default: 10. Negative = return all. |
| `distance_type` | Named arg, STRING | Optional | `EUCLIDEAN` (default), `COSINE`, or `DOT_PRODUCT`. Ignored in `HYBRID` mode. |
| `rerank` | Named arg, BOOL | Optional (**GA**) | `FALSE` (default) or `TRUE`. Enables Stage 2 semantic reranking via the Discovery Engine ranking API (`discoveryengine.googleapis.com` + `roles/discoveryengine.viewer`, EUC). Requires `column_to_search` of type `STRING`; silently drops `NULL`/`''` candidates prior to reranking. |
| `options` | Named arg, JSON STRING | Optional | `fraction_lists_to_search`, `use_brute_force`, and **`reranker`** (`{"reranker": {"num_candidates": 50, "model": "semantic-ranker-default@latest"}}`, allowed only when `rerank => TRUE`; default `num_candidates = top_k * 5`, max `10,000,000`). |

**Search modes:**

| Mode | Behavior |
|------|----------|
| `AUTO` | Default. Runs hybrid search **only if** the base table has a vector index configured with `lexical_search_columns`; otherwise silently runs semantic-only search. |
| `VECTOR` | Semantic-only search. `distance` is a true distance in the chosen `distance_type`. |
| `HYBRID` | Combines semantic and lexical matching on `column_to_search` (or all AI-indexed columns). Runs with or without a vector index. `distance` is an RRF score, not a distance. |

> **Gotcha:** `AUTO` does not mean "hybrid". Because a vector index cannot currently be built on an autonomous embedding generation column (see [Hybrid Search](hybrid-search-capability.md)), `AUTO` on an AI.SEARCH base table resolves to semantic-only. Specify `mode => 'HYBRID'` explicitly when you want hybrid behavior.

**Outputs:**

| Column | Type | Description |
|--------|------|-------------|
| `base` | STRUCT | All columns from base_table |
| `distance` | FLOAT64 | In `VECTOR`/`AUTO`-semantic mode, the distance between `query_value` and the base embedding (negative dot-product on 2-arg AI indexes). In `HYBRID` mode, a reciprocal rank fusion score -- not a distance, and not comparable across modes. |
| `rerank_score` | FLOAT64 | Returned **only when `rerank => TRUE`**. Relevance score (`0.0–1.0`, rows sorted descending). **Not calibrated across queries** — bound results with `top_k`, not a static threshold. |

**Managed AI Indexes (`CREATE AI INDEX`, Preview `2026-11-19`):**
- **Eligible columns:** `1–50` top-level, non-repeated `STRING` columns (`AUTO COLUMNS` inspects the schema at creation time; schema additions later require `DROP AI INDEX` + recreate). Standard BigQuery tables only (no views, MVs, external/BigLake/Iceberg tables, or cross-region replica datasets).
- **Scale limits:** Up to `1,000,000` rows on-demand, or `100,000,000` rows with a `BACKGROUND` reservation.
- **Mutual exclusivity (verified live):** A table supports at most one AI index and **cannot** also have a `VECTOR INDEX` or an autonomous generated embedding column (`Cannot create an AI INDEX ... incompatible setup` / `Cannot create a VECTOR INDEX ... already has an AI INDEX`).
- **Observability:** Query `INFORMATION_SCHEMA.AI_INDEXES` (`coverage_percentage`, `unindexed_row_count`, `total_logical_bytes`), `INFORMATION_SCHEMA.AI_INDEX_COLUMNS`, and `INFORMATION_SCHEMA.JOBS` with `STARTS_WITH(job_id, 'gc_')` to track background indexing slot/byte costs. `AI.SEARCH` only searches rows already indexed.

**Supported models:** Uses the base table's autonomous embedding model (including built-in GA `model => 'embeddinggemma-300m'` for zero-Vertex autonomous embeddings) or the managed AI index backend; `rerank => TRUE` defaults to `'semantic-ranker-default@latest'`.

**AI.SEARCH vs VECTOR_SEARCH vs AI.RANK:** Use `AI.SEARCH` for single-query search (and optional `rerank => TRUE`) on autonomous-embedding or AI-indexed tables. Use `VECTOR_SEARCH` for batch queries, custom embeddings, MRL dimension tuning (`<= 2,000`), or explicit multi-column `lexical_search_columns`. Use [`AI.RANK`](airank.md) directly to rerank `VECTOR_SEARCH` output, arbitrary tables/CTEs, or a different column than the one searched.

**Best practices:** State `mode` explicitly rather than relying on `AUTO`. Check `INFORMATION_SCHEMA.AI_INDEXES.coverage_percentage = 100` before expecting full recall on a newly created AI index. Use `top_k` (not static `rerank_score` cutoffs) when `rerank => TRUE`.

**Limitations:** Base table must have autonomous embedding generation or an AI index. Rows with missing embeddings (or unindexed rows) are skipped. When `rerank => TRUE`, `column_to_search` must be named explicitly (`STRING` only; `ObjectRef` unsupported) and the caller needs `roles/discoveryengine.viewer` (EUC).

**Locations:** All locations supporting Gemini Enterprise Agent Platform embedding models, plus US and EU multi-regions.

**Provisioned throughput:** Not specified in documentation.

**BigFrames API:** No direct equivalent. Use `%%bigquery` magics or `session.read_gbq_query()` to execute `AI.SEARCH` SQL from BigFrames.

---
