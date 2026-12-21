![tracker](https://us-central1-vertex-ai-mlops-369716.cloudfunctions.net/pixel-tracking?path=statmike%2Fbigquery-data-science%2Fbigquery-ai&file=README.md)
<!--- header table --->
<table>
<tr>     
  <td style="text-align: center">
    <a href="https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/README.md">
      <img width="32px" src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/github.svg" alt="GitHub logo">
      <br>View on<br>GitHub
    </a>
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <b>Share On: </b> 
    <a href="https://www.linkedin.com/sharing/share-offsite/?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/linkedin.svg" alt="Linkedin Logo" width="20px"></a> 
    <a href="https://reddit.com/submit?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/reddit.png" alt="Reddit Logo" width="20px"></a> 
    <a href="https://bsky.app/intent/compose?text=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/bluesky.svg" alt="BlueSky Logo" width="20px"></a> 
    <a href="https://x.com/intent/post?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/x.svg" alt="X (Twitter) Logo" width="20px"></a> 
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
    <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/download.svg" alt="Download icon" width="20px"></a> <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/README.md">Download File</a> <i>(right-click and "Save As")</i>
  </td>
</tr>
</table><br/><br/>

---
# BigQuery AI Functions

Use generative AI, embeddings, semantic and hybrid search, forecasting, anomaly detection, and tabular prediction directly in BigQuery SQL — no ML infrastructure to manage.

This project provides a progressive learning system: start with a quick overview of all available functions, drill into individual functions with hands-on examples (SQL, `%%bigquery` magics, and BigFrames), then compose functions together in end-to-end workflows.

## Start Here

| Resource | Description |
|----------|-------------|
| [Interactive Overview](overview.ipynb) | Runnable notebook tour — one example per category |
| [Setup Reference](setup/) | Connections, models, endpoints, quotas, and permissions |
| [Detailed Function Reference](RESOURCES.md) | Index to the deep reference — complete syntax, inputs, outputs, and limitations for every function, one page per category under [`reference/`](reference/) |
| [Agent Skill](../skills/bigquery-ai/SKILL.md) | Packaged, use-case-organized reference for AI coding agents — see below |

Looking for an ordered human reading path across both BigQuery AI and BigQuery ML? Start with the [Practitioner Guides](../guides/README.md) for curated tracks covering forecasting, fraud and risk, search and Retrieval-Augmented Generation (RAG), customer growth and causal lift, tabular modeling, and production MLOps.

### Using this project with an AI coding agent

This project's Agent Skill content lives centrally in [`skills/`](../skills/) at the repo root (alongside every other skill built from this repo), not inside this folder — see the [`bigquery-ai` skill](../skills/bigquery-ai/SKILL.md), a use-case-organized (generation, classification/scoring, embeddings/search, predictive AI, driver analysis, document processing, workflows), gotcha-rich distillation of `RESOURCES.md` built for coding agents, not just human readers.

- **Claude Code** — picked up automatically from `.claude/skills/bigquery-ai` (a repo-root symlink into `skills/`) anywhere in this repo; no setup needed. It activates automatically when your request matches — generating/classifying/scoring content, embeddings and semantic or hybrid search, zero-training forecasting and tabular prediction, document processing — or invoke it explicitly.
- **Google Antigravity, Codex, and other `.agents/skills/`-compatible tools** — discovered from the repo-root `.agents/skills/bigquery-ai/` symlink, using the same `SKILL.md` files.
- **Standalone / other repos** — the whole `skills/bigquery-ai/` folder is self-contained and can be copied into any other project.

Not sure whether BigQuery AI Functions, [BigQuery ML](../bigquery-ml/), or production MLOps ([`bigquery-mlops`](../skills/bigquery-mlops/SKILL.md)) fits your task — or need to compose `AI.*` and `ML.*` together? The [`bigquery-data-science`](../skills/bigquery-data-science/SKILL.md) skill and its [Cross-Skill Composition Playbooks](../skills/bigquery-data-science/reference/cross-skill-playbooks.md) route and compose across all four skills.

---

## Workflows

Workflows compose multiple AI functions together for end-to-end scenarios. See [workflows/](workflows/) for the full list.

| Workflow | Functions Used | Description |
|----------|---------------|-------------|
| [Enterprise Search, Reranking & FinOps](workflows/enterprise_search_rerank/) | CREATE AI INDEX, AI.EMBED (`embeddinggemma-2`/`300m`), AI.SEARCH (`rerank => TRUE`), VECTOR_SEARCH, AI.RANK, AI.CLASSIFY (`MINIMIZE_COST`), AI.AGG (`gemini-4-neon`) | Zero-ETL enterprise knowledge retrieval over `bbc_news.fulltext`: compares `CREATE AI INDEX` vs in-BigQuery embeddings, Stage 2 cross-encoder reranking (`AI.SEARCH(rerank => TRUE)` vs `VECTOR_SEARCH` → `AI.RANK`), GA multi-label `AI.CLASSIFY(MINIMIZE_COST)`, typed `AI.AGG(NOT NULL OPTIONS)`, and a live `INFORMATION_SCHEMA.JOBS.gen_ai_stats` FinOps audit |
| [Data Enrichment](workflows/data_enrichment/) | AI.GENERATE (Google Search grounding + output_schema), AI.PREDICT | Fix misspellings and correct errors using grounded web lookups, then fill a missing structured attribute with TabFM |
| [Content Analysis Pipeline](workflows/content_analysis/) | AI.GENERATE_TABLE, AI.CLASSIFY, AI.SCORE, AI.GENERATE, AI.AGG | Generate sample data, classify it, score it, and synthesize structured briefs with typed `AI.AGG` (`output_schema`) |
| [Semantic Search System](workflows/semantic_search/) | AI.EMBED, VECTOR_SEARCH, AI.SEARCH | Build and query a semantic search index, three ways: manual, simplified, and hybrid |
| [Catalog Search](workflows/catalog_search/) | AI.EMBED, VECTOR_SEARCH, AI.SEARCH, AI.RANK | Hybrid retrieval + Stage 2 cross-encoder reranking (`AI.SEARCH(..., rerank => TRUE)` and `VECTOR_SEARCH` → `AI.RANK`) over a real 7,275-row product catalog with a populated vector index |
| [RAG Pipeline](workflows/rag_pipeline/) | AI.GENERATE_TABLE, AI.EMBED, VECTOR_SEARCH, AI.GENERATE | Generate a knowledge base, embed, search, answer questions |
| [Document RAG](workflows/document_rag/) | AI.CHUNK_DOCUMENT, AI.PARSE_DOCUMENT, AI.EMBED, VECTOR_SEARCH, AI.RANK, AI.GENERATE | Chunk real PDF documents in Cloud Storage with zero DDL (`AI.CHUNK_DOCUMENT`, plus parse-once chunk-size tuning via `AI.PARSE_DOCUMENT`), embed chunks (`AI.EMBED`), retrieve + rerank (`VECTOR_SEARCH` top-10 → `AI.RANK` top-3), and answer questions with grounded context (`AI.GENERATE`) |
| [Time Series Intelligence](workflows/time_series_intelligence/) | AI.FORECAST, AI.DETECT_ANOMALIES, AI.EVALUATE, AI.KEY_DRIVERS, AI.AGG | Forecast (`TimesFM 2.5` & covariate-aware `TimesFM 3.0` backtested via `ML.METRICS`), detect anomalies (two-table + single-table + `STDDEV_POP` flatline quarantine), explain changes by segment (`AI.KEY_DRIVERS`), and compile a typed executive brief (`AI.AGG` `NOT NULL OPTIONS` on `gemini-4-neon` + `gen_ai_stats` audit) |
| [TimesFM Rolling-Origin Backtesting](workflows/timesfm_backtesting/) | AI.FORECAST, AI.EVALUATE, AI.AGG | Single-query multi-fold rolling-origin backtesting for `TimesFM 2.5` and covariate-aware `TimesFM 3.0` via composite `id_cols`. Audits reporting-lag embargoes, lookahead leakage, live `TimesFM-3.0` token metering, Forecast Value Added (FVA), and out-of-fold (OOF) interval calibration, reaching `6.48%` Weighted Absolute Percentage Error (`+5.69` FVA points over seasonal naive) |
| [Cold-Start & Demand-Regime Forecasting](workflows/cold_start_forecasting/) | AI.EMBED (`embeddinggemma-300m`), VECTOR_SEARCH, AI.FORECAST (`TimesFM 3.0`) | Classifies Stock-Keeping Units via Syntetos-Boylan Average Demand Interval and Squared Coefficient of Variation, quarantines flatlines, and matches `< 14`-day launches to mature donors via `AI.EMBED` and `VECTOR_SEARCH`. Donor warm-start cuts `TimesFM 3.0` Weighted Absolute Percentage Error from `161.50%` raw 7-day to `6.15%` (`5.08%` via SQL Empirical-Bayes) |
| [Zero-Shot Tabular Prediction](workflows/tabular_prediction/) | AI.PREDICT, AI.EVALUATE, AI.KEY_DRIVERS, AI.GENERATE | Zero-shot regression and classification with TabFM 1.1 (`~1–2s`, `model` + `n_ensembles`, `80k` rows / `128` features), scored and explained — no model training |
| [Rare-Event Fraud Detection](workflows/rare_fraud_detection/) | AI.PREDICT, AI.EVALUATE, AI.KEY_DRIVERS | Zero-training rare-event fraud scoring (`0.01%–0.025%` out-of-time rate) with `TabFM 1.1`: stratified context sampling, inline SQL Bayes prior-odds recalibration, `LOG1P` tail scaling, live `n_ensembles` token-cost sweep (`gen_ai_stats`), counterfactual reason codes, and two-stage cascade guidance |
| [Metric Diagnostics](workflows/metric_diagnostics/) | AI.KEY_DRIVERS, AI.PREDICT, AI.CAUSAL_EFFECT, AI.GENERATE | Explain why a metric moved between two periods, project it forward, then narrate the drivers in plain language — and stop short of calling any of it causal. A placebo test with `AI.CAUSAL_EFFECT` at six dates where nothing happened returns a significant result at one of them, which is why the diagnostic steps stay descriptive |
| [Document Intelligence](workflows/document_intelligence/) | AI.CLASSIFY, AI.GENERATE, AI.SCORE, AI.AGG | Classify mixed documents, extract key fields, score quality, and aggregate typed summaries with `AI.AGG` (`output_schema`) |
| [Insurance Claims Adjustment](workflows/claims_adjustment/) | AI.IF, AI.SCORE, AI.CLASSIFY, AI.GENERATE, AI.AGG | Gate claimant photo quality with `AI.SCORE` and `AI.IF`, classify Auto and Roof claims, route edge cases to human review, extract typed damage schemas (`AI.GENERATE`), compile adjuster dispatch queues (`AI.AGG`), and audit multimodal token spend via `gen_ai_stats` |
| [Content Moderation](workflows/content_moderation/) | AI.GENERATE_TABLE, AI.IF, AI.CLASSIFY, AI.SCORE, AI.GENERATE, AI.AGG | Flag, categorize, score, and summarize user-generated content with typed `AI.AGG` (`output_schema`) |
| [Multimodal Analysis](workflows/multimodal_analysis/) | AI.EMBED, AI.SIMILARITY, AI.GENERATE | Embed document images, find similar documents, generate visual descriptions |
| [Log Analysis](workflows/log_analysis/) | AI.GENERATE_TABLE, AI.CLASSIFY, AI.SCORE, AI.AGG, AI.EMBED, VECTOR_SEARCH | Classify tickets, score priority, synthesize patterns and typed escalation digests with `AI.AGG` (`output_schema`), then retrieve by error code with hybrid search — and measure how far up the ranking a lexical hit can actually lift a row |
| [Image Deduplication](workflows/image_deduplication/) | AI.EMBED, VECTOR_SEARCH | Group near-duplicate images using embedding similarity for train/test split integrity |

---

## Function Map

Every function has two example files:
- **notebook** (`.ipynb`) — SQL, `%%bigquery` magics, and BigFrames examples in one runnable file
- **sql** (`.sql`) — standalone queries runnable directly in the BigQuery console

### Multimodal Input — Documents, Images, Audio, Video

Functions marked in the **Multimodal** column below can process files from Cloud Storage alongside text. They all take the same thing — an **`ObjectRef`** — and there are two ways to get one:

- **Inline** — `OBJ.MAKE_REF('gs://bucket/file.pdf', 'project.region.connection')`. No table needed.
- **Object tables** — External tables over Cloud Storage objects whose `ref` column already *is* an `ObjectRef`. Best for processing many files at scale, and the only input for `ML.PROCESS_DOCUMENT`.

The **Multimodal** column says where the reference goes in the call, not how you built it:

| Multimodal Label | How It Works |
|------------------|--------------|
| STRUCT prompt | Replace the STRING prompt with `STRUCT(text AS prompt, [refs] AS object_refs)` |
| Tuple | Pass `('scoring text', ref)` as a single tuple argument |
| Direct | Pass the reference as an ordinary argument: `AI.CLASSIFY(ref, categories)`, or `AI.AGG(STRUCT(ref), instruction)` in a one-field STRUCT |
| Content param | Pass the reference as the content argument of an embedding or similarity function |
| Object table | The function reads object table rows directly |
| — | Text/numeric only — no unstructured data input |

> **You do not need `OBJ.GET_ACCESS_URL`.** Every function labelled with one of the first five rows above accepts the `ObjectRef` itself; wrapping it in a signed `ObjectRefRuntime` is still accepted but no longer required by any of them. Reach for `OBJ.GET_ACCESS_URL` when something *other* than the AI call needs a fetchable URL — writing a transformation output back to Cloud Storage, delegated access, an explicit TTL — or for `OBJ.GET_READ_URL` to display an object in query results.

See the [Unstructured Data Infrastructure](reference/unstructured-data-infrastructure.md) section in the Detailed Function Reference for the `OBJ.*` functions, object table syntax, and schema details.

### Generation — Send prompts to GenAI models, get text or structured output

| Function | Examples | Type | Status | Requires Model | Multimodal | What It Does |
|----------|----------|------|--------|----------------|------------|--------------|
| `AI.GENERATE` | [notebook](functions/ai_generate/ai_generate.ipynb) · [sql](functions/ai_generate/ai_generate.sql) | Scalar | GA | No | STRUCT prompt | Generate text or structured output from any Gemini model. Default: `gemini-3.5-flash-lite`. |
| `AI.GENERATE_TEXT` | [notebook](functions/ai_generate_text/ai_generate_text.ipynb) · [sql](functions/ai_generate_text/ai_generate_text.sql) | TVF | GA | Yes | STRUCT prompt | Generate text using Gemini, Claude, Llama, Mistral, or open models via a remote model. |
| `AI.GENERATE_TABLE` | [notebook](functions/ai_generate_table/ai_generate_table.ipynb) · [sql](functions/ai_generate_table/ai_generate_table.sql) | TVF | GA | Yes | STRUCT prompt | Generate structured output columns from a user-defined schema. Gemini only. |
| `AI.GENERATE_BOOL` | [notebook](functions/ai_generate_bool/ai_generate_bool.ipynb) · [sql](functions/ai_generate_bool/ai_generate_bool.sql) | Scalar | Preview | No | STRUCT prompt | Return a BOOL per row from a Gemini prompt. |
| `AI.GENERATE_DOUBLE` | [notebook](functions/ai_generate_double/ai_generate_double.ipynb) · [sql](functions/ai_generate_double/ai_generate_double.sql) | Scalar | Preview | No | STRUCT prompt | Return a FLOAT64 per row from a Gemini prompt. |
| `AI.GENERATE_INT` | [notebook](functions/ai_generate_int/ai_generate_int.ipynb) · [sql](functions/ai_generate_int/ai_generate_int.sql) | Scalar | Preview | No | STRUCT prompt | Return an INT64 per row from a Gemini prompt. |
| `ML.GENERATE_TEXT` | [notebook](functions/ml_generate_text/ml_generate_text.ipynb) · [sql](functions/ml_generate_text/ml_generate_text.sql) | TVF | GA | Yes | STRUCT prompt | Legacy predecessor to AI.GENERATE_TEXT. Use AI.GENERATE_TEXT for new work. |
| `AI.COUNT_TOKENS` | [notebook](functions/ai_count_tokens/ai_count_tokens.ipynb) · [sql](functions/ai_count_tokens/ai_count_tokens.sql) | Scalar | GA | No | — | Utility: estimate a prompt's input token count for free (no Vertex AI charge) to size/cost prompts before generating. |

### Managed — Simplified interfaces with automatic prompt optimization

| Function | Examples | Type | Status | Returns | Multimodal | What It Does |
|----------|----------|------|--------|---------|------------|--------------|
| `AI.IF` | [notebook](functions/ai_if/ai_if.ipynb) · [sql](functions/ai_if/ai_if.sql) | Scalar | GA | BOOL | STRUCT prompt | Evaluate a natural language condition. Supports GA optimized distillation mode (`optimization_mode => 'MINIMIZE_COST'`). |
| `AI.SCORE` | [notebook](functions/ai_score/ai_score.ipynb) · [sql](functions/ai_score/ai_score.sql) | Scalar | GA | FLOAT64 | Tuple | Rate inputs on a scale you describe. Auto-generates a scoring rubric. |
| `AI.CLASSIFY` | [notebook](functions/ai_classify/ai_classify.ipynb) · [sql](functions/ai_classify/ai_classify.sql) | Scalar | GA | STRING or ARRAY | Direct | Classify inputs into categories you provide. Supports multi-label and GA optimized distillation mode (`MINIMIZE_COST`, single & multi-label). |
| `AI.AGG` | [notebook](functions/ai_agg/ai_agg.ipynb) · [sql](functions/ai_agg/ai_agg.sql) | Aggregate | GA | STRING or STRUCT | Direct | Aggregate data with natural language instructions. Auto-batches beyond context window; supports structured output via output_schema. |
| `AI.TRANSLATE` | [notebook](functions/ai_translate/ai_translate.ipynb) · [sql](functions/ai_translate/ai_translate.sql) | Scalar | GA | STRING or STRUCT | — | Translate text per row into a target language (literal or per-row column) via Cloud Translation `nmt` or `translation-llm`; `return_details => TRUE` returns `status = 'OK'` and `$.detected_language_code`. |

### Embeddings & Search — Create vectors, compute similarity, search semantically

| Function | Examples | Type | Status | Requires Model | Multimodal | What It Does |
|----------|----------|------|--------|----------------|------------|--------------|
| `AI.EMBED` | [notebook](functions/ai_embed/ai_embed.ipynb) · [sql](functions/ai_embed/ai_embed.sql) | Scalar | GA (`embeddinggemma-2` Preview) | No | Content param | Create text or multimodal embeddings via Vertex AI endpoints (GA), built-in `embeddinggemma-300m` (GA, BQ slots only), or long-context `embeddinggemma-2` (Preview, 8,192 ctx). |
| `AI.GENERATE_EMBEDDING` | [notebook](functions/ai_generate_embedding/ai_generate_embedding.ipynb) · [sql](functions/ai_generate_embedding/ai_generate_embedding.sql) | TVF | GA | Yes | Content param | Create embeddings from text, images, or video via a remote model. |
| `ML.GENERATE_EMBEDDING` | [notebook](functions/ml_generate_embedding/ml_generate_embedding.ipynb) · [sql](functions/ml_generate_embedding/ml_generate_embedding.sql) | TVF | GA | Yes | Content param | Legacy predecessor to AI.GENERATE_EMBEDDING. Use AI.GENERATE_EMBEDDING for new work. |
| `AI.SIMILARITY` | [notebook](functions/ai_similarity/ai_similarity.ipynb) · [sql](functions/ai_similarity/ai_similarity.sql) | Scalar | GA | No | Content param | Cosine similarity between two inputs via Vertex AI endpoints (GA) or built-in `model => 'embeddinggemma-300m'` (GA). |
| `VECTOR_SEARCH` | [notebook](functions/vector_search/vector_search.ipynb) · [sql](functions/vector_search/vector_search.sql) | TVF | GA (single-search/hybrid syntax Preview) | No | — | Top-K nearest neighbor search on pre-computed embeddings. Supports vector indexes and hybrid (semantic + keyword) search. |
| `AI.SEARCH` | [notebook](functions/ai_search/ai_search.ipynb) · [sql](functions/ai_search/ai_search.sql) | TVF | GA (`mode`, `CREATE AI INDEX` Preview) | No | — | Semantic, hybrid, and reranked (`rerank => TRUE`, GA) search on autonomous-embedding or AI-indexed (`CREATE AI INDEX`) tables. |
| `AI.RANK` | [notebook](functions/ai_rank/ai_rank.ipynb) · [sql](functions/ai_rank/ai_rank.sql) | TVF | GA | No | — | Cross-encoder semantic reranker TVF (Discovery Engine EUC) that scores query + text jointly and returns `rank`, `score`, and passthrough columns. |

**Hybrid search is a capability, not a function.** There is no `HYBRID_SEARCH` in BigQuery SQL. Combine semantic and keyword matching either through `VECTOR_SEARCH`'s `lexical_search_columns` argument (single-query syntax only) or through `AI.SEARCH`'s `mode => 'HYBRID'`. Neither requires a vector index. In hybrid mode the returned `distance` is a reciprocal-rank-fusion score rather than a distance.

Reach for it when a query carries **both** descriptive words and an exact token — but know what it buys, because `top_k` gates it twice. First the pool: BigQuery hands the lexical leg only the top `10 * top_k` rows by semantic rank, and a row deeper than that gets no lexical rank at all, however perfectly it matches. Inside the pool the lexical leg ranks the *entire* candidate pool — BM25 matches take lexical ranks `1..m` and the remaining pooled rows fall back to their semantic order behind them — so no pooled row forfeits a term. Then the score: `distance = 1 - ( 1/(60 + rank_vector) + 1/(61 + rank_lexical) )`, where 60 is the canonical RRF constant and the lexical leg behaves as though its ranks start at 2 — the same arithmetic as writing its base as 61 — and a lexical match is worth promotion to lexical rank 1, or `1/62` ≈ `0.016` of score, which has to beat the row holding the last slot. Effective reach is the smaller of the two, `min(score gate, 10 * top_k)`: at `top_k` of 10 a matched row can come from semantic rank 23, at 30 from 110, at 50 from 468 — and from `top_k` of 51 up the pool is what binds, so 640 at 64, 1,000 at 100, 3,000 at 300. Hybrid re-ranks and widens recall in proportion to `top_k`, never unboundedly: to retrieve a row at semantic rank `R` by exact token, size `top_k` to *at least* `R/10` — that is a floor, not a recipe. Below a few hundred ranks deep the score gate is the one that binds, and it asks for more: a row at semantic rank 100 needs `top_k` = 29, not 10. Read the real number off the reach table. If an opaque identifier is *all* the user typed, use `WHERE sku = @sku` instead — a predicate cannot be outranked by a fusion score, and it has no pool. See [Hybrid Search](reference/embedding-generation-and-semantic-search.md#hybrid-search-capability) for the measured formula, the full reach table, and the vector-index DDL rules.

**Embedding task types:** The `task_type` parameter tells task-typed text embedding models (`gemini-embedding-001`, `text-embedding-005`, `text-multilingual-embedding-002`) how the text will be used, which changes the resulting vector. Note that **`gemini-embedding-2` uses unified task-agnostic training and rejects `task_type` and `title`** (`400 Bad Request: task_type/title is not supported for gemini-embedding-2 model`) — omit both when calling `endpoint => 'gemini-embedding-2'` — and built-in **`embeddinggemma-2` (Preview)** likewise rejects `task_type` (omit it when calling `model => 'embeddinggemma-2'`).

**Asymmetric** — embed documents and queries with different task types (`gemini-embedding-001` / `text-embedding-005` / `text-multilingual-embedding-002`):

| Use Case | Embed Documents With | Embed Queries With |
|----------|---------------------|-------------------|
| Search | `RETRIEVAL_DOCUMENT` | `RETRIEVAL_QUERY` |
| Question Answering | `RETRIEVAL_DOCUMENT` | `QUESTION_ANSWERING` |
| Fact Checking | `RETRIEVAL_DOCUMENT` | `FACT_VERIFICATION` |
| Code Retrieval | `RETRIEVAL_DOCUMENT` | `CODE_RETRIEVAL_QUERY` |

**Symmetric** — use the same task type on both sides:

| Use Case | Task Type |
|----------|-----------|
| Comparing text similarity | `SEMANTIC_SIMILARITY` |
| Grouping by category | `CLASSIFICATION` |
| Organizing into clusters | `CLUSTERING` |

When using a task-typed model and unsure, default to `RETRIEVAL_DOCUMENT` / `RETRIEVAL_QUERY`. See the [`AI.EMBED` notebook](functions/ai_embed/ai_embed.ipynb) for details.

### Document Processing — Extract structured data and chunk documents

| Function | Examples | Type | Status | Requires Model | Multimodal | What It Does |
|----------|----------|------|--------|----------------|------------|--------------|
| `AI.CHUNK_DOCUMENT` | [notebook](functions/ai_chunk_document/ai_chunk_document.ipynb) · [sql](functions/ai_chunk_document/ai_chunk_document.sql) | TVF | GA | No | URI / `ObjectRef` subquery / Object table / `parsed_document` | Split PDF, HTML, DOCX, PPTX, and XLSX/XLSM documents in Cloud Storage (or pre-parsed `raw-docai` JSON from `AI.PARSE_DOCUMENT`) into layout-aware chunks with ancestor headings and 1-indexed PDF page spans (`start_page`, `end_page`). Zero `CREATE MODEL` or manual processor DDL. |
| `AI.PARSE_DOCUMENT` | [notebook](functions/ai_parse_document/ai_parse_document.ipynb) · [sql](functions/ai_parse_document/ai_parse_document.sql) | Scalar | GA | No | URI / `ObjectRef` | Parse PDF, HTML, DOCX, PPTX, or XLSX into structured layout JSON (`layout-v1` reading-order blocks with HTML tables & bounding boxes, or `raw-docai` layout tree to chain into `AI.CHUNK_DOCUMENT`) using an auto-provisioned Document AI Layout Parser. |
| `ML.PROCESS_DOCUMENT` | [notebook](functions/ml_process_document/ml_process_document.ipynb) · [sql](functions/ml_process_document/ml_process_document.sql) | TVF | GA | Yes | Object table | Extract structured data from documents in Cloud Storage using specialized Document AI processors (Invoice, Expense, Form, OCR). |

`ML.PROCESS_DOCUMENT` is also a member of the family below — everything there about connections, IAM, per-row failures and the model object applies to it.

### Cloud AI Service Models — Pre-trained Cloud AI services through a remote model

These five call a **pre-trained Google Cloud AI service** rather than a Gemini endpoint. Each needs a `CREATE MODEL … REMOTE` handle that trains nothing, returns per-row `*_result` (JSON) and `*_status` columns, and rejects `ML.EVALUATE`. They are the stable option: the answer comes from a fixed, versioned API, so nothing about it moves when a Gemini default does. Setup, the per-service API and IAM matrix, and the member-by-member gotchas are in [Cloud AI Service Models](reference/cloud-ai-service-models.md).

| Function | Examples | Type | Status | Requires Model | Multimodal | What It Does |
|----------|----------|------|--------|----------------|------------|--------------|
| `ML.TRANSLATE` | [notebook](functions/ml_translate/ml_translate.ipynb) · [sql](functions/ml_translate/ml_translate.sql) | TVF | GA | Yes | — | Translate a `text_content` column, or detect its language, through the Cloud Translation V3 API. One target language per call. |
| `ML.UNDERSTAND_TEXT` | [notebook](functions/ml_understand_text/ml_understand_text.ipynb) · [sql](functions/ml_understand_text/ml_understand_text.sql) | TVF | GA | Yes | — | Sentiment, entities, entity sentiment, syntax or classification over a `text_content` column via Cloud Natural Language. Closed vocabularies, and language support that differs per analysis. |
| `ML.ANNOTATE_IMAGE` | [notebook](functions/ml_annotate_image/ml_annotate_image.ipynb) · [sql](functions/ml_annotate_image/ml_annotate_image.sql) | TVF | GA | Yes | Object table | Annotate images with the Cloud Vision API — labels, objects with boxes, text, landmarks with coordinates, logos, faces, colors. Many features in one call. |
| `ML.TRANSCRIBE` | [notebook](functions/ml_transcribe/ml_transcribe.ipynb) · [sql](functions/ml_transcribe/ml_transcribe.sql) | TVF | GA | Yes | Object table | Transcribe audio with Speech-to-Text V2, returning finished text in a `transcripts` column. Billed by seconds of audio; takes a **named** `recognition_config` argument, not a `STRUCT`. |
| `ML.PROCESS_DOCUMENT` | [notebook](functions/ml_process_document/ml_process_document.ipynb) · [sql](functions/ml_process_document/ml_process_document.sql) | TVF | GA | Yes | Object table | *Also listed under Document Processing above.* Extract structured data from documents using Document AI processors. |

### Predictive AI — Forecasting, anomaly detection, regression, classification, and evaluation

Two built-in foundation models sit behind these functions: **TimesFM** for time series and **TabFM** for tabular data. Neither requires `CREATE MODEL`, a connection, or an endpoint.

| Function | Examples | Type | Status | Model | What It Does |
|----------|----------|------|--------|-------|--------------|
| `AI.FORECAST` | [notebook](functions/ai_forecast/ai_forecast.ipynb) · [sql](functions/ai_forecast/ai_forecast.sql) | TVF | GA (multivariate + TimesFM 3.0 Preview) | TimesFM | Forecast future values. No model training required. TimesFM 3.0 adds multivariate forecasting with `target_cols` and past/future covariates. |
| `AI.DETECT_ANOMALIES` | [notebook](functions/ai_detect_anomalies/ai_detect_anomalies.ipynb) · [sql](functions/ai_detect_anomalies/ai_detect_anomalies.sql) | TVF | GA | TimesFM | Detect anomalous data points by comparing against a forecast baseline. |
| `AI.PREDICT` | [notebook](functions/ai_predict/ai_predict.ipynb) · [sql](functions/ai_predict/ai_predict.sql) | TVF | Preview | TabFM | Zero-shot regression and classification on structured data. Pass a training table and a prediction table in one call — no training step. |
| `AI.EVALUATE` | [notebook](functions/ai_evaluate/ai_evaluate.ipynb) · [sql](functions/ai_evaluate/ai_evaluate.sql) | TVF | GA (TabFM branch Preview) | Both | Evaluate a TimesFM forecast (MAE, MSE, RMSE, MAPE, sMAPE, MASE) **or** a TabFM prediction (regression or classification metrics). |

> **Two model versions, one default — pin it.** All three TimesFM functions — `AI.FORECAST`, `AI.EVALUATE` and `AI.DETECT_ANOMALIES` — default to **TimesFM 2.5** and accept `model => 'TimesFM 3.0'` (Preview). The default has moved before with no release note announcing it, so unpinned queries silently change — pin `model` explicitly. **TimesFM 3.0 token-based pricing is active** (`$0.05/1M` input tokens, `$0.20/1M` output tokens), logged live in `gen_ai_stats` under `endpoint = 'TimesFM-3.0'`. Omitting `context_window` auto-selects the smallest covering power-of-two bucket `>=` history length on `TimesFM 2.5` (up to `15,360`) and uses all available historical points up to `14,336` on `TimesFM 3.0` (accepting any integer in `[64, 14336]`, billed at exact length), so pass an explicit `context_window` when capping a longer history (`historical_points > context_window`).
>
> **Pinning is not the same as reproducibility.** `AI.EVALUATE` and `AI.DETECT_ANOMALIES` still return a different answer on a minority of runs with `model` *and* `context_window` pinned and the query cache off — 2 of 16 runs in the measured case, a ~32% swing in the reported error metric. `AI.FORECAST` is steadier but not immune (1 of 10 pinned TimesFM 2.5 runs differed in the third significant figure). Materialize these results once and read the stored table rather than re-running the function. Details in [Predictive AI](reference/predictive-ai.md).

### Augmented Analytics — Find what drives metric changes

| Function | Examples | Type | Status | Multimodal | What It Does |
|----------|----------|------|--------|------------|--------------|
| `AI.KEY_DRIVERS` | [notebook](functions/ai_key_drivers/ai_key_drivers.ipynb) · [sql](functions/ai_key_drivers/ai_key_drivers.sql) | TVF | GA | — | Key driver / contribution analysis — find the segments that drive a metric change between an interest and reference set. No model or connection. |
| `AI.CAUSAL_EFFECT` | **covered in the sibling project** → [notebook](../bigquery-ml/workflows/causal_effect/causal_effect.ipynb) · [sql](../bigquery-ml/workflows/causal_effect/causal_effect.sql) · [reference](../bigquery-ml/reference/model-free-functions.md#aicausal_effect) | TVF | Preview | — | Intervention / causal-impact analysis — fit a counterfactual on one series' own pre-intervention history and measure the gap afterward. No model or connection. |

> **Why `AI.CAUSAL_EFFECT` lives in [`bigquery-ml`](../bigquery-ml/)**, and is listed here anyway so this catalog stays complete: the split between these two projects is *"does the reader manage a model artifact,"* not *"does the name start with `AI.`"* — and this function's real subject is causal inference, which `bigquery-ml/workflows/` already covers in five other places ([DiD](../bigquery-ml/workflows/difference_in_differences/), [synthetic control](../bigquery-ml/workflows/synthetic_control/), [propensity score matching](../bigquery-ml/workflows/propensity_score_matching/), [uplift/CATE](../bigquery-ml/workflows/uplift_cate/), [double ML](../bigquery-ml/workflows/price_elasticity_dml/)). It is also the one `AI.*` function whose engine is measurably *not* a foundation model: its counterfactual reproduces bit-for-bit as a plain `ARIMA_PLUS` forecast, its p-value reproduces exactly as a closed form on that model's own standard errors, and it rejects the `model` argument the TimesFM functions accept. Placing it beside the estimators it should be compared against is worth one outbound link.

---

## How Functions Relate

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 22, 'rankSpacing': 26}}}%%
flowchart TD
    subgraph GEN["1. General-Purpose Generation (Gemini)"]
        direction LR
        G1["<b>AI.GENERATE</b> (Scalar · No Model)<br/>Free-text or structured output_schema<br/>Multimodal ObjectRef · Search Grounding"]
        G2["<b>Typed Scalar Shorthands</b> (No Model)<br/>AI.GENERATE_BOOL<br/>AI.GENERATE_DOUBLE · AI.GENERATE_INT"]
        G3["<b>Table-Valued &amp; Token Utilities</b><br/>AI.GENERATE_TABLE (TVF structured output)<br/>AI.GENERATE_TEXT · AI.COUNT_TOKENS"]
        G1 ~~~ G2 ~~~ G3
    end

    subgraph MGD["2. Managed Task Functions (Gemini &amp; Cloud Translation · No CREATE MODEL)"]
        direction LR
        M1["<b>AI.IF &amp; AI.SCORE</b> (Row-Level)<br/>AI.IF — Boolean filter (SELECT/WHERE/JOIN)<br/>AI.SCORE — Auto-rubric FLOAT64 rating"]
        M2["<b>AI.CLASSIFY &amp; AI.TRANSLATE</b><br/>Single/multi-label category assignment<br/>Per-row Cloud Translation (nmt / llm)"]
        M3["<b>AI.AGG</b> (Aggregate Summarization)<br/>Group-level synthesis &amp; output_schema<br/>across rows with GROUP BY"]
        M1 ~~~ M2 ~~~ M3
    end

    subgraph EMB["3. Embeddings, Semantic / Hybrid Search & Reranking"]
        direction LR
        E1["<b>Embedding Generation</b><br/>AI.EMBED (gemini-embedding-2 · embeddinggemma)<br/>AI.GENERATE_EMBEDDING (TVF)"]
        E2["<b>Vector, AI Index &amp; Autonomous Search</b><br/>AI.SIMILARITY · VECTOR_SEARCH (+ Index)<br/>AI.SEARCH (Autonomous or CREATE AI INDEX)"]
        E3["<b>Hybrid &amp; Stage 2 Cross-Encoder Reranking</b><br/>Hybrid RRF + AI.RANK (GA)<br/>AI.SEARCH(..., rerank =&gt; TRUE)"]
        E1 ~~~ E2 ~~~ E3
    end

    subgraph PRED["4. Predictive AI &amp; Augmented Analytics (No CREATE MODEL)"]
        direction LR
        P1["<b>TimesFM (Time Series)</b><br/>AI.FORECAST · AI.DETECT_ANOMALIES<br/>AI.EVALUATE ('TimesFM 2.5' / '3.0')"]
        P2["<b>TabFM (Zero-Shot Tabular)</b><br/>AI.PREDICT · AI.EVALUATE<br/>Inline train + test tables in one query"]
        P3["<b>Driver &amp; Counterfactual Analysis</b><br/>AI.KEY_DRIVERS (Segment driver ranking)<br/>AI.CAUSAL_EFFECT (in bigquery-ml)"]
        P1 ~~~ P2 ~~~ P3
    end

    subgraph DOC["5. Document Processing &amp; Pre-Trained Cloud AI Service Models"]
        direction LR
        D1["<b>Document Parsing, Chunking &amp; Extraction</b><br/>AI.PARSE_DOCUMENT (Scalar) · AI.CHUNK_DOCUMENT (TVF)<br/>ML.PROCESS_DOCUMENT (Object table + REMOTE)"]
        D2["<b>Text &amp; Speech Cloud AI (REMOTE)</b><br/>ML.TRANSLATE (Translation V3)<br/>ML.UNDERSTAND_TEXT · ML.TRANSCRIBE"]
        D3["<b>Vision Cloud AI (REMOTE)</b><br/>ML.ANNOTATE_IMAGE (Vision API)<br/>Object tables + Cloud Resource Connection"]
        D1 ~~~ D2 ~~~ D3
    end

    GEN --> MGD --> EMB --> PRED --> DOC

    style GEN fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style MGD fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style EMB fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style PRED fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style DOC fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef data fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef config fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    classDef route fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef compute fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    class G1,G2,G3,D1,D2,D3 data
    class M1,M2,M3 compute
    class E1,E2,E3 config
    class P1,P2,P3 route
```

**Key distinctions:**
- **Scalar functions** (AI.GENERATE, AI.IF, AI.EMBED, etc.) operate on individual values — use them in SELECT, WHERE, JOIN.
- **Aggregate functions** (AI.AGG) operate across groups of rows — use with GROUP BY, like SUM or COUNT.
- **Table-valued functions** (AI.GENERATE_TEXT, VECTOR_SEARCH, AI.FORECAST, AI.PREDICT, etc.) operate on tables — use them in FROM.
- **"No model needed"** functions specify an endpoint directly or use a built-in model. **"Requires model"** functions need a `CREATE MODEL` statement first. See [Setup Reference](setup/) for details.
- **Multimodal functions** process documents, images, audio, or video from Cloud Storage. Input methods vary by function — see the [Multimodal Input](#multimodal-input--documents-images-audio-video) section above.

---

## Project Structure

```
bigquery-ai/
├── README.md               ◄ You are here
├── RESOURCES.md             ◄ Index to the detailed function reference
├── reference/               ◄ The detailed function reference, one page per category
├── overview.ipynb           ◄ Interactive overview notebook
├── setup/                   ◄ Connections, models, quotas reference
├── data/                    ◄ Synthetic dataset generators & ground-truth manifests
│   ├── documents/           ◄ 100 PDFs (50 invoices + 50 receipts) + manifest.json
│   └── claims/              ◄ 24 JPEG insurance claim photos + manifest.json
├── functions/               ◄ Per-function deep dives (SQL + notebook)
│   ├── ai_generate/
│   ├── ai_generate_text/
│   ├── ai_generate_table/
│   ├── ai_count_tokens/
│   ├── ai_if/
│   ├── ai_score/
│   ├── ai_classify/
│   ├── ai_agg/
│   ├── ai_translate/
│   ├── ai_embed/
│   ├── ai_generate_embedding/
│   ├── vector_search/
│   ├── ai_search/
│   ├── ai_rank/
│   ├── ai_forecast/
│   ├── ai_detect_anomalies/
│   ├── ai_predict/
│   ├── ai_evaluate/
│   ├── ai_key_drivers/
│   ├── ai_chunk_document/
│   ├── ml_process_document/
│   ├── ai_parse_document/
│   ├── ml_translate/
│   ├── ml_understand_text/
│   ├── ml_annotate_image/
│   ├── ml_transcribe/
│   └── ... (+ legacy/variant functions)
└── workflows/               ◄ End-to-end composed workflows (19 workflows)
    ├── enterprise_search_rerank/
    ├── data_enrichment/
    ├── document_rag/
    ├── content_analysis/
    ├── semantic_search/
    ├── catalog_search/
    ├── rag_pipeline/
    ├── metric_diagnostics/
    ├── tabular_prediction/
    ├── rare_fraud_detection/
    ├── time_series_intelligence/
    ├── timesfm_backtesting/
    ├── cold_start_forecasting/
    ├── document_intelligence/
    ├── claims_adjustment/
    ├── content_moderation/
    ├── multimodal_analysis/
    ├── log_analysis/
    └── image_deduplication/
```
