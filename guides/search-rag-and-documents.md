[← All Practitioner Guides](README.md) · [Repository Home](../README.md)

# Search, RAG, Document AI & Multimodal — Practitioner Guide

## Who this is for and what you will learn

This guide is built for search engineers, analytics engineers, and applied AI builders turning text, PDFs, and images into searchable knowledge bases, grounded Retrieval-Augmented Generation (`RAG`) pipelines, and structured warehouse tables directly in BigQuery SQL. Most patterns begin in [`bigquery-ai/`](../bigquery-ai/README.md) with embeddings, hybrid vector-plus-lexical search, cross-encoder reranking, Document AI parsing, and multimodal prompts, then transition into [`bigquery-ml/`](../bigquery-ml/README.md) when scale calls for SQL image tensors or zero-token distilled classifiers. After completing this track, you will know how to choose between manual vector indexes and managed AI indexes, size hybrid `top_k` accurately, parse PDFs with page citations, and cut million-row Large Language Model (`LLM`) serving costs through distillation.

## Pick your pace

Choose the path that fits your timeline, from a fast search-and-RAG tour to a complete multimodal and distillation architecture.

| Pace | Best for | Recommended notebook order |
| :--- | :--- | :--- |
| **30-minute live demo** | Architects and product teams demoing hybrid search, cross-encoder reranking, PDF `RAG` with citations, and multimodal claims triage | [`enterprise_search_rerank`](../bigquery-ai/workflows/enterprise_search_rerank/enterprise_search_rerank.ipynb) → [`document_rag`](../bigquery-ai/workflows/document_rag/document_rag.ipynb) → [`claims_adjustment`](../bigquery-ai/workflows/claims_adjustment/claims_adjustment.ipynb) |
| **Core practitioner path** | Engineers building production retrieval indexes, layout-aware PDF pipelines, and structured document extraction in SQL | [`ai_embed`](../bigquery-ai/functions/ai_embed/ai_embed.ipynb) → [`vector_search`](../bigquery-ai/functions/vector_search/vector_search.ipynb) → [`ai_rank`](../bigquery-ai/functions/ai_rank/ai_rank.ipynb) → [`catalog_search`](../bigquery-ai/workflows/catalog_search/catalog_search.ipynb) → [`ai_parse_document`](../bigquery-ai/functions/ai_parse_document/ai_parse_document.ipynb) → [`document_rag`](../bigquery-ai/workflows/document_rag/document_rag.ipynb) → [`document_intelligence`](../bigquery-ai/workflows/document_intelligence/document_intelligence.ipynb) |
| **Full production deep dive** | Platform teams covering vision preprocessing, content moderation gates, Financial Operations (`FinOps`) audits, and zero-token distillation | Work through all four stages below in order, finishing with [`embeddings_classification`](../bigquery-ml/workflows/embeddings_classification/embeddings_classification.ipynb) and [`teacher_student_distillation`](../bigquery-ml/workflows/teacher_student_distillation/teacher_student_distillation.ipynb) |

## Visual learning path

Green blocks live in `bigquery-ai/`, blue blocks live in `bigquery-ml/`, and amber blocks mark cross-hub distillation and Financial Operations (`FinOps`) handoffs.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    S1["Stage 1 — Embeddings, Search & Reranking<br/>AI.EMBED · VECTOR_SEARCH · AI.SEARCH · AI.RANK<br/>semantic · catalog · enterprise_search_rerank"]
    S2["Stage 2 — Document AI & RAG<br/>AI.PARSE_DOCUMENT · AI.CHUNK_DOCUMENT<br/>ML.PROCESS_DOCUMENT · document_rag · rag_pipeline"]

    subgraph S3["Stage 3 — Multimodal Vision & Content Pipelines"]
        direction TB
        S3A["Visual & Claims Pipelines<br/>(claims_adjustment · multimodal_analysis<br/>image_deduplication · ML.* Image Tensors)"]
        S3B["Text Screening & Enrichment<br/>(content_analysis · content_moderation<br/>data_enrichment)"]
        S3A --- S3B
    end

    S4["Stage 4 — Downstream ML & Distillation<br/>embeddings_classification<br/>teacher_student_distillation (Zero-Token Serve)"]

    S1 --> S2 --> S3 --> S4

    style S3 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef ai fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef ml fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef ops fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class S1,S2,S3B ai
    class S3A ml
    class S4 ops
```

## Ordered reading track

### Stage 1 — Embeddings, hybrid search, and cross-encoder reranking

Begin with the retrieval building blocks so you know how embedding dimensionality, vector indexes, hybrid Reciprocal Rank Fusion (`RRF`), and Stage 2 cross-encoder reranking interact. The function notebooks surface real production traps — including `CREATE VECTOR INDEX` dimension caps (`<= 2,000`), hybrid `top_k` candidate-pool math, and End-User Credentials (`EUC`) for `AI.RANK` — while the three composed workflows benchmark them side by side on real catalogs and news archives.

| Notebook | Focus | Decision It Unlocks |
| :--- | :--- | :--- |
| **[`AI.EMBED`](../bigquery-ai/functions/ai_embed/ai_embed.ipynb)** | Vertex AI `gemini-embedding-2` vs. built-in `embeddinggemma-300m` and `embeddinggemma-2` | Pick between BigQuery-slot embeddings (`$0` Vertex AI spend) and unified multimodal vectors truncated for vector indexing. |
| **[`AI.SIMILARITY`](../bigquery-ai/functions/ai_similarity/ai_similarity.ipynb)** | Direct pairwise cosine similarity across text and images | Run quick two-item checks without materializing vectors, while avoiding loop-based search anti-patterns. |
| **[`VECTOR_SEARCH`](../bigquery-ai/functions/vector_search/vector_search.ipynb)** | Pre-computed vector indexes, batch queries, and hybrid `lexical_search_columns` | Choose manual vector indexes when you need batch search, custom vectors, or multi-column lexical fusion. |
| **[`AI.SEARCH`](../bigquery-ai/functions/ai_search/ai_search.ipynb)** | Managed semantic, hybrid (`mode => 'HYBRID'`), and inline reranked search over autonomous embeddings or `CREATE AI INDEX` | Decide when managed indexing eliminates custom embedding refresh pipelines. |
| **[`AI.RANK`](../bigquery-ai/functions/ai_rank/ai_rank.ipynb)** | Standalone Stage 2 cross-encoder semantic reranker | Lift precision over bi-encoder cosine order without renaming away required output columns. |
| **[Semantic Search System](../bigquery-ai/workflows/semantic_search/semantic_search.ipynb)** | Manual, autonomous, and hybrid search built three ways on one dataset | Compare convenience, schema control, and retrieval trade-offs directly. |
| **[Catalog Search](../bigquery-ai/workflows/catalog_search/catalog_search.ipynb)** | Hybrid `RRF` reach math (`top_k >= R / 10`, where `R` is the target semantic rank) and Stage 2 reranking on a populated vector index | Size `top_k` deliberately when user queries blend descriptions with exact Stock-Keeping Unit (`SKU`) codes. |
| **[Enterprise Search, Reranking & FinOps](../bigquery-ai/workflows/enterprise_search_rerank/enterprise_search_rerank.ipynb)** | `CREATE AI INDEX` vs. in-BigQuery embeddings, `AI.SEARCH(..., rerank => TRUE)`, multi-label `AI.CLASSIFY`, typed `AI.AGG`, and `gen_ai_stats` | Compare turnkey enterprise retrieval paths with live token-cost auditing. |

**Reference companion:** Keep the [Embeddings & Search reference guide](../skills/bigquery-ai/reference/embeddings-and-search.md) handy for the full hybrid `top_k` reach table, vector-index size gates, and `BACKGROUND` reservation rules for `ALTER VECTOR INDEX`.

**Watch out for:** Hybrid search is not a standalone SQL function — it runs through `VECTOR_SEARCH` (`lexical_search_columns`) or `AI.SEARCH` (`mode => 'HYBRID'`), and its lexical pool sees only the top `10 * top_k` semantic rows.

**Decision unlocked:** Select the right index architecture, hybrid `top_k` budget, and cross-encoder reranking stage for your corpus.

### Stage 2 — Document AI parsing, layout-aware chunking, and RAG

Enterprise knowledge usually lives inside multi-page PDFs, invoices, and Office files in Cloud Storage rather than tidy text columns. These notebooks walk from zero-setup layout parsing (`AI.PARSE_DOCUMENT`) and page-preserving chunking (`AI.CHUNK_DOCUMENT`) to specialized `ML.PROCESS_DOCUMENT` processors, finishing with grounded `RAG` answers carrying page citations.

| Notebook | Focus | Decision It Unlocks |
| :--- | :--- | :--- |
| **[`AI.PARSE_DOCUMENT`](../bigquery-ai/functions/ai_parse_document/ai_parse_document.ipynb)** | Auto-provisioned layout parser returning `layout-v1` blocks or `raw-docai` trees | Parse PDFs and Office files with zero manual processor setup and inspect tables, headings, and bounding boxes in SQL. |
| **[`AI.CHUNK_DOCUMENT`](../bigquery-ai/functions/ai_chunk_document/ai_chunk_document.ipynb)** | Layout-aware token chunking with 1-indexed PDF `start_page` and `end_page` provenance | Parse once (`raw-docai`) and iterate on `RAG` `chunk_size` without paying for repeat Document AI calls. |
| **[`ML.PROCESS_DOCUMENT`](../bigquery-ai/functions/ml_process_document/ml_process_document.ipynb)** | Object Table extraction through specialized Document AI Invoice, Receipt, Form, and Optical Character Recognition (`OCR`) processors | Pick dedicated processors when fixed form extraction matters more than ad-hoc prompts. |
| **[Document Intelligence](../bigquery-ai/workflows/document_intelligence/document_intelligence.ipynb)** | Classify mixed files, extract key fields, score quality, and compile typed portfolio audits | Automate multi-format document triage and reporting directly in SQL. |
| **[RAG Pipeline](../bigquery-ai/workflows/rag_pipeline/rag_pipeline.ipynb)** | End-to-end text `RAG`: generate knowledge base, embed, retrieve, and answer | Verify core retrieval-and-grounding mechanics before adding PDF layout complexity. |
| **[Document RAG](../bigquery-ai/workflows/document_rag/document_rag.ipynb)** | Full PDF `RAG` chaining `AI.PARSE_DOCUMENT`, `AI.CHUNK_DOCUMENT`, `AI.EMBED`, `VECTOR_SEARCH`, `AI.RANK`, and `AI.GENERATE` | Ship page-cited `RAG` answers over multi-page PDFs with Stage 2 reranking. |

**Reference companion:** See the [Document Processing & Unstructured Data reference guide](../skills/bigquery-ai/reference/document-processing.md) for `ObjectRef` call shapes, `layout-v1` vs. `raw-docai` schemas, and per-row error filtering.

**Watch out for:** Passing `layout-v1` output into `AI.CHUNK_DOCUMENT` returns a schema error; always request `raw-docai` when parsing once and experimenting with multiple chunk sizes.

**Decision unlocked:** Choose between auto-provisioned layout parsing and specialized Document AI processors, and wire page-grounded `RAG` cleanly.

### Stage 3 — Multimodal vision, claims, and content pipelines

BigQuery AI accepts Cloud Storage images and mixed media directly through `ObjectRef` without generating temporary signed URLs. Ordering cheap filters (`AI.IF`, `AI.SCORE`) ahead of expensive extraction protects your token budget, while BigQuery ML's image tensor functions serve custom vision pipelines that require pixel arrays.

- **[Insurance Claims Adjustment](../bigquery-ai/workflows/claims_adjustment/claims_adjustment.ipynb)** — Five-stage multimodal claims funnel over photos: gates image quality early with `AI.SCORE` and `AI.IF` (saving `~23,546` tokens on rejected photos), classifies perils, routes edge cases to human review, extracts typed damage schemas, and audits `gen_ai_stats`.
- **[Multimodal Analysis](../bigquery-ai/workflows/multimodal_analysis/multimodal_analysis.ipynb)** — Embeds document images, retrieves visual near matches with `AI.SIMILARITY`, and generates descriptions over `ObjectRef`.
- **[Image Deduplication](../bigquery-ai/workflows/image_deduplication/image_deduplication.ipynb)** — Groups near-duplicate images via `AI.EMBED` and `VECTOR_SEARCH` so duplicate assets do not leak across train and test splits.
- **[BigQuery ML Image Preprocessing](../bigquery-ml/functions/image/image.ipynb)** — Runs `ML.DECODE_IMAGE`, `ML.RESIZE_IMAGE`, `ML.CONVERT_COLOR_SPACE`, and `ML.CONVERT_IMAGE_TYPE` to produce numeric tensors in SQL with inline autoscale reservation setup and teardown.
- **[Content Analysis Pipeline](../bigquery-ai/workflows/content_analysis/content_analysis.ipynb)** — Walks the canonical generate, classify, score, and typed `AI.AGG` summarization chain.
- **[Content Moderation](../bigquery-ai/workflows/content_moderation/content_moderation.ipynb)** — Places a low-cost `AI.IF` screening gate ahead of per-row categorization and moderation queue triage.
- **[Data Enrichment](../bigquery-ai/workflows/data_enrichment/data_enrichment.ipynb)** — Pairs Google Search-grounded `AI.GENERATE` lookups with zero-shot `AI.PREDICT` gap filling to clean messy records.

**Watch out for:** Multimodal `AI.*` functions accept `ObjectRef` directly without `OBJ.GET_ACCESS_URL`, whereas BigQuery ML's `ML.DECODE_IMAGE` family requires a BigQuery Editions reservation regardless of input source.

**Decision unlocked:** Design cost-gated multimodal and content pipelines, and know when SQL image tensors replace generative vision prompts.

### Stage 4 — Distilling unstructured AI into fast downstream ML

Running an `LLM` on every row works well for prototyping and moderate batch sizes, yet recurring classification over millions of rows adds up quickly. These `bigquery-ml/` workflows turn embeddings and small zero-shot teacher samples into deterministic BigQuery ML classifiers that serve at zero AI token cost.

- **[Embeddings As Features For Hierarchical Classification](../bigquery-ml/workflows/embeddings_classification/embeddings_classification.ipynb)** — Compares a pairwise classifier, a direct multiclass `BOOSTED_TREE_CLASSIFIER`, and zero-training `VECTOR_SEARCH` on a retail product hierarchy, showing both simpler baselines beat the pairwise design on accuracy and cost.
- **[Teacher-to-Student Distillation](../bigquery-ml/workflows/teacher_student_distillation/teacher_student_distillation.ipynb)** — Bootstraps `550` training labels with `AI.CLASSIFY` for `$0.25` to train deterministic Term Frequency-Inverse Document Frequency (`TF-IDF`, via `ML.TF_IDF`, `0.9644` accuracy) and `embeddinggemma-300m` (`0.9733` accuracy) `LOGISTIC_REG` students, cutting projected million-row serving spend from `$458.26` to `$0.26`.
- **Cross-skill blueprints:** Consult [Playbook 2 (Teacher-to-Student Distillation)](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-2--zero-shot-foundation-teacher--trained-student-distillation) and [Playbook 4 (Hybrid Retrieval + Reranking)](../skills/bigquery-data-science/reference/cross-skill-playbooks.md#playbook-4--hybrid-retrieval-vector_search--aisearch--create-ai-index--cross-encoder-or-learned-re-ranking) for end-to-end SQL choreography.

**Watch out for:** Default `l2_reg = 1.0` over-penalizes sparse `ML.TF_IDF` weights in `LOGISTIC_REG` students; lower regularization (such as `l2_reg = 0.001`) so the distilled classifier converges cleanly.

**Decision unlocked:** Graduate high-volume text and catalog classification from per-row `LLM` billing to deterministic BigQuery ML slot serving.

## Where to go next

- **[Fraud, Risk & Rare-Event Modeling](fraud-and-risk.md)** — See how timestamped `AI.EMBED` vectors join onto tabular telemetry in a Point-in-Time (`PIT`) unstructured feature store without leakage.
- **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** — Enforce Machine Learning Operations (`MLOps`) governance with connection-scoped Identity and Access Management (`IAM`), daily generative AI token quotas, and `gen_ai_stats` chargeback audits.
- **Domain hubs:** Browse individual function and model notebooks in [`bigquery-ai/`](../bigquery-ai/README.md) and [`bigquery-ml/`](../bigquery-ml/README.md).
