# `AI.SIMILARITY`

> **Source:** [`bigquery-ai/reference/embedding-generation-and-semantic-search.md#aisimilarity`](https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/reference/embedding-generation-and-semantic-search.md#aisimilarity)

- **Description:** Scalar function that computes the cosine similarity between two inputs (text or multimodal objects). Creates embeddings for both inputs at runtime and returns their cosine similarity (`FLOAT64`), where values closer to `1` indicate higher semantic similarity.
- **Use cases:** Semantic search without precomputed embeddings, recommendation, classification, prototyping similarity queries.
- [documentation](https://docs.cloud.google.com/bigquery/docs/reference/standard-sql/bigqueryml-syntax-ai-similarity)
- **Type:** Scalar function (returns FLOAT64) -- GA

**Syntax (text with endpoint):**
```sql
AI.SIMILARITY(
  content1 => 'CONTENT1',
  content2 => 'CONTENT2',
  endpoint => 'ENDPOINT'
  [, model_params => MODEL_PARAMS]
  [, connection_id => 'CONNECTION_ID']
)
```

**Syntax (text with built-in model — GA):**
```sql
AI.SIMILARITY(
  content1 => 'CONTENT1',
  content2 => 'CONTENT2',
  model => 'embeddinggemma-300m'
)
```

**Syntax (multimodal):**
```sql
AI.SIMILARITY(
  content1 => 'CONTENT1',
  content2 => 'CONTENT2',
  connection_id => 'CONNECTION_ID',
  endpoint => 'ENDPOINT'
  [, model_params => MODEL_PARAMS]
)
```

**Inputs:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `content1` | STRING, ObjectRef, or ObjectRefRuntime | Required | First value to compare. An `ObjectRef` is enough — no signing step. For `gemini-embedding-2`: can be a STRING, an `ObjectRef`, or a STRUCT (text, images, audio, video, PDFs). |
| `content2` | STRING, ObjectRef, or ObjectRefRuntime | Required | Second value to compare. Same types as `content1`. |
| `endpoint` | STRING | Required (unless `model` specified) | Embedding model endpoint (e.g., `gemini-embedding-2`, `gemini-embedding-001`, `text-embedding-005`, `multimodalembedding@001`). |
| `model` | STRING | Optional (**GA**) | Built-in text embedding model. Only supported value: **`embeddinggemma-300m`** (**GA** `2026-11-24`; `embeddinggemma-2` is rejected by `AI.SIMILARITY`: `Model embeddinggemma-2 is not supported for AI.SIMILARITY.`). When specified, cannot use `endpoint`, `model_params`, or `connection_id`. No Vertex AI charges. |
| `model_params` | JSON literal | Optional | For `gemini-embedding-2`, `gemini-embedding-001`, and `text-embedding-005`: camelCase `JSON '{"outputDimensionality": 768}'`. For `multimodalembedding@001`: `JSON '{"dimension": 512}'`. |
| `connection_id` | STRING | Optional for text; Required for multimodal | Connection in format `PROJECT_ID.LOCATION.CONNECTION_ID`. |

**Outputs:** Returns FLOAT64 (cosine similarity). NULL on error.

**AI.SIMILARITY vs VECTOR_SEARCH:**

| Feature | AI.SIMILARITY | VECTOR_SEARCH |
|---------|---------------|---------------|
| Function type | Scalar | TVF |
| Primary purpose | Cosine similarity between two specific inputs | Top-K nearest neighbors from a base table |
| Embedding | Generates embeddings at runtime (2 per call) | Uses pre-computed embeddings |
| Indexing | No vector indexes | Designed to use vector indexes for ANN search |
| Use case | Small comparisons, prototyping | Large-scale semantic search, RAG |

**Supported models:** Same Vertex AI models as `AI.EMBED`, plus built-in **`embeddinggemma-300m`** (**GA** `2026-11-24`). Note: `embeddinggemma-2` is currently supported in `AI.EMBED` only (rejected by `AI.SIMILARITY`). Vertex AI endpoints: `gemini-embedding-2` (multimodal, GA), `gemini-embedding-001`, `text-embedding-005`, `text-multilingual-embedding-002`, `multimodalembedding@001`.

**Best practices:**
- Use for small comparisons and prototyping. Use VECTOR_SEARCH for large-scale searches.
- Supports **cross-modal** comparisons: `content1` can be text while `content2` is an image (or vice versa) when using `multimodalembedding@001` or `gemini-embedding-2` (measured 2026-10-09 on `gemini-embedding-2`: image/image 0.79, text/image 0.28 on the same pet-store product photo). Text and image embeddings share the same vector space, so text descriptions can be matched against document images.
- `multimodalembedding@001` supports images only (JPEG, PNG, BMP, GIF) — **not PDFs** (status: *"Unsupported content type application/pdf for AI.EMBED MULTIMODAL_EMBEDDING endpoint"*). Use `gemini-embedding-2` for PDF support, or render PDFs to images first.

**Limitations:** Incurs charges for two embedding generations per call. For multimodal, `connection_id` is required and the connection's service account needs `roles/aiplatform.user` and `roles/storage.objectViewer`.

**Locations:** All regions supporting Gemini models, plus US and EU multi-regions.

**Provisioned throughput:** Not specified in documentation.

**BigFrames API:** `bigframes.bigquery.ai.similarity(content1, content2, *, endpoint=..., model=..., connection_id=..., model_params=...)` (available in `bigframes 2.51.0+`) — Scalar wrapper returning a Series of `FLOAT64` cosine similarity scores directly.

---
