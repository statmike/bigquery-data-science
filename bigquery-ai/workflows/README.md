![tracker](https://us-central1-vertex-ai-mlops-369716.cloudfunctions.net/pixel-tracking?path=statmike%2Fbigquery-data-science%2Fbigquery-ai%2Fworkflows&file=README.md)
<!--- header table --->
<table>
<tr>     
  <td style="text-align: center">
    <a href="https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/README.md">
      <img width="32px" src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/github.svg" alt="GitHub logo">
      <br>View on<br>GitHub
    </a>
  </td>
</tr>
<tr>
  <td style="text-align: right">
    <b>Share On: </b> 
    <a href="https://www.linkedin.com/sharing/share-offsite/?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/linkedin.svg" alt="Linkedin Logo" width="20px"></a> 
    <a href="https://reddit.com/submit?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/reddit.png" alt="Reddit Logo" width="20px"></a> 
    <a href="https://bsky.app/intent/compose?text=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/bluesky.svg" alt="BlueSky Logo" width="20px"></a> 
    <a href="https://x.com/intent/post?url=https://github.com/statmike/bigquery-data-science/blob/main/bigquery-ai/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/x.svg" alt="X (Twitter) Logo" width="20px"></a> 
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
    <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/workflows/README.md"><img src="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/architectures/headers/icons/download.svg" alt="Download icon" width="20px"></a> <a href="https://raw.githubusercontent.com/statmike/bigquery-data-science/main/bigquery-ai/workflows/README.md">Download File</a> <i>(right-click and "Save As")</i>
  </td>
</tr>
</table><br/><br/>

---
# BigQuery AI Functions — Workflows

Workflows are the graduation content of this project. Each one is a single runnable notebook that composes several AI functions into an end-to-end scenario, generates or loads its own data, and cleans up after itself.

Work through [the individual function notebooks](../functions/) first. A workflow assumes you already know what each function does on its own; its job is to show how they fit together and where the seams are.

Prefer an ordered reading track that combines both BigQuery AI and BigQuery ML workflows by business problem? Browse the [Practitioner Guides](../../guides/README.md) for step-by-step paths across forecasting, fraud and risk, search and Retrieval-Augmented Generation (RAG), causal lift, tabular modeling, and MLOps.

**Parent:** [BigQuery AI Functions](../) · [Detailed Function Reference](../RESOURCES.md) · [Interactive Overview](../overview.ipynb)

---

## The workflows

### Search and retrieval

| Workflow | Functions Used | What It Shows |
|----------|---------------|---------------|
| [Enterprise Search, Reranking & FinOps](enterprise_search_rerank/) | CREATE AI INDEX, AI.EMBED (`embeddinggemma-2`/`300m`), AI.SEARCH (`rerank => TRUE`), VECTOR_SEARCH, AI.RANK, AI.CLASSIFY (`MINIMIZE_COST`), AI.AGG (`gemini-4-neon`) | Zero-ETL enterprise knowledge retrieval over `bbc_news.fulltext`: compares `CREATE AI INDEX (AUTO COLUMNS)` vs in-BigQuery embeddings, Stage 2 cross-encoder reranking (`AI.SEARCH(rerank => TRUE)` vs `VECTOR_SEARCH` → `AI.RANK`), GA multi-label `AI.CLASSIFY(MINIMIZE_COST)`, typed `AI.AGG(NOT NULL OPTIONS)`, and a live `gen_ai_stats` FinOps audit |
| [Semantic Search System](semantic_search/) | AI.EMBED, VECTOR_SEARCH, AI.SEARCH | The same search index built three ways — manual, simplified, and hybrid — so you can see what each layer of convenience costs you |
| [Catalog Search](catalog_search/) | AI.EMBED, VECTOR_SEARCH, AI.SEARCH, AI.RANK | Hybrid retrieval + Stage 2 cross-encoder reranking (`AI.SEARCH(..., rerank => TRUE)` and `VECTOR_SEARCH` → `AI.RANK`) over a real 7,275-row product catalog with a populated vector index |
| [RAG Pipeline](rag_pipeline/) | AI.GENERATE_TABLE, AI.EMBED, VECTOR_SEARCH, AI.GENERATE | Generate a knowledge base, embed it, retrieve against it, and answer questions with the retrieved context |
| [Document RAG](document_rag/) | AI.CHUNK_DOCUMENT, AI.PARSE_DOCUMENT, AI.EMBED, VECTOR_SEARCH, AI.RANK, AI.GENERATE | The same pipeline over real single- and multi-page PDFs — layout-aware chunking with page citations, parse-once `chunk_size` tuning (`raw-docai`), Stage 2 `AI.RANK` cross-encoder reranking, and grounded answers |
| [Image Deduplication](image_deduplication/) | AI.EMBED, VECTOR_SEARCH | Grouping near-duplicate images by embedding similarity to keep train/test splits honest |

### Prediction and diagnosis

| Workflow | Functions Used | What It Shows |
|----------|---------------|---------------|
| [Time Series Intelligence](time_series_intelligence/) | AI.FORECAST, AI.DETECT_ANOMALIES, AI.EVALUATE, AI.KEY_DRIVERS, AI.AGG | Forecast (`TimesFM 2.5` & covariate-aware `TimesFM 3.0` backtested with `ML.METRICS`), flag anomalies (two-table + single-table + `STDDEV_POP` flatline quarantine), explain shifts by segment, and compile a typed executive brief (`AI.AGG` `NOT NULL OPTIONS` on `gemini-4-neon` + `gen_ai_stats` audit) |
| [TimesFM Rolling-Origin Backtesting](timesfm_backtesting/) | AI.FORECAST, AI.EVALUATE, AI.AGG | Single-query multi-fold rolling-origin backtesting for `TimesFM 2.5` and `TimesFM 3.0` via composite `id_cols`. Audits reporting-lag embargoes, lookahead leakage, live `TimesFM-3.0` token metering, Forecast Value Added (FVA), and out-of-fold interval calibration, reaching `6.48%` Weighted Absolute Percentage Error (`+5.69` FVA points over seasonal naive) |
| [Cold-Start & Demand-Regime Forecasting](cold_start_forecasting/) | AI.EMBED (`embeddinggemma-300m`), VECTOR_SEARCH, AI.FORECAST (`TimesFM 3.0`) | Classifies Stock-Keeping Units with Syntetos-Boylan Average Demand Interval and Squared Coefficient of Variation, quarantines flatlines, and warm-starts `< 14`-day launches via semantic donor matching. Cuts `TimesFM 3.0` Weighted Absolute Percentage Error from `161.50%` raw 7-day to `6.15%` (`5.08%` via SQL Empirical-Bayes) |
| [Zero-Shot Tabular Prediction](tabular_prediction/) | AI.PREDICT, AI.EVALUATE, AI.KEY_DRIVERS, AI.GENERATE | Zero-shot regression and classification with pinned `TabFM 1.1` (`80k` rows, `128` features, `n_ensembles => 1` vs. `4` latency and token cost), benchmarked head-to-head against `LINEAR_REG` and `BOOSTED_TREE_REGRESSOR` on identical `FARM_FINGERPRINT` splits (`MAE 241.5 g` vs. `243.2 g` and `264.4 g`), explained, and summarized |
| [Rare-Event Fraud Detection](rare_fraud_detection/) | AI.PREDICT, AI.EVALUATE, AI.KEY_DRIVERS | Zero-training fraud detection under extreme class imbalance (`0.01%–0.025%` out-of-time rate) with `TabFM 1.1`: pairs stratified context sampling with inline SQL Bayes prior-odds recalibration, `LOG1P` tail scaling, a live `n_ensembles` token-cost sweep in `gen_ai_stats`, counterfactual reason codes, and two-stage cascade guidance |
| [Metric Diagnostics](metric_diagnostics/) | AI.KEY_DRIVERS, AI.PREDICT, AI.GENERATE | Why a metric moved between two periods, where it projects next, and a plain-language narration of both |

> **Cross-domain cascades & classical forecasting:** See [`Two-Stage Rare-Event Fraud Cascade`](../../bigquery-ml/workflows/two_stage_fraud_cascade/) in `bigquery-ml` for pairing a fast `BOOSTED_TREE_CLASSIFIER` Stage-1 filter with `AI.PREDICT` (`TabFM 1.1`) grey-zone re-ranking (`0.7899` Precision-Recall AUC at `25.6x` lower live token spend), [`ARIMA Rolling-Origin Backtesting`](../../bigquery-ml/workflows/arima_backtesting/) for the trainable `ARIMA_PLUS` / `ARIMA_PLUS_XREG` rolling-origin counterpart on the identical 8-store retail demand panel, and [`Temporal Reconciliation, Weather Regressors & Market-Share Forecasting`](../../bigquery-ml/workflows/temporal_and_share_forecasting/) for pure-SQL weather/holiday regressors, Temporal Hierarchies for Forecasting (`THieF`), and Centered Log-Ratio (`CLR`) market-share closure.

### Classification, scoring, and summarization

| Workflow | Functions Used | What It Shows |
|----------|---------------|---------------|
| [Content Analysis Pipeline](content_analysis/) | AI.GENERATE_TABLE, AI.CLASSIFY, AI.SCORE, AI.GENERATE, AI.AGG (text + output_schema) | The canonical generate → classify → score → summarize chain, in prose and typed scorecards |
| [Content Moderation](content_moderation/) | AI.GENERATE_TABLE, AI.IF, AI.CLASSIFY, AI.SCORE, AI.GENERATE, AI.AGG (text + output_schema) | Flagging as a cheap first pass before the expensive per-row calls and structured queue triage |
| [Log Analysis](log_analysis/) | AI.GENERATE_TABLE, AI.CLASSIFY, AI.SCORE, AI.AGG (text + output_schema), AI.EMBED, VECTOR_SEARCH | Triaging support tickets into prose and typed escalation structs, plus hybrid retrieval by error code — and the clearest measurement of how far up the ranking a lexical hit can lift a row, and why `top_k` decides whether you ever see it |
| [Document Intelligence](document_intelligence/) | AI.CLASSIFY, AI.GENERATE, AI.SCORE, AI.AGG (text + output_schema) | Classify mixed documents, extract fields, score quality, and summarize into executive prose and typed portfolio audits |
| [Insurance Claims Adjustment](claims_adjustment/) | AI.IF, AI.SCORE, AI.CLASSIFY, AI.GENERATE (output_schema), AI.AGG (output_schema) | Five-stage multimodal claims funnel over claimant photos: gate image quality with `AI.SCORE` and `AI.IF`, classify Auto and Roof perils, route edge cases to human review, extract typed damage schemas, compile adjuster dispatch queues, and audit spend in `gen_ai_stats` (`178,569` tokens; early quality gate saves `~23,546` tokens on 4 rejected photos) |

> **Cross-domain distillation & monitoring:** See [`Teacher-to-Student Distillation`](../../bigquery-ml/workflows/teacher_student_distillation/) in `bigquery-ml` for distilling `AI.CLASSIFY` teacher labels into zero-token `LOGISTIC_REG` students (`$458.26 -> $0.26` per `1M` rows), and [`Model-Free Production Monitoring & FinOps`](../../bigquery-ml/workflows/mlops_monitoring_finops/) for pairing `ML.VALIDATE_DATA_DRIFT` and `ML.METRICS` with typed `AI.AGG` incident triage and `gen_ai_stats` cost audits.

### Enrichment and multimodal

| Workflow | Functions Used | What It Shows |
|----------|---------------|---------------|
| [Data Enrichment](data_enrichment/) | AI.GENERATE (Google Search grounding + output_schema), AI.PREDICT | Two ways to fill a gap: retrieve the answer from the web, or infer it from the rows you already have |
| [Multimodal Analysis](multimodal_analysis/) | AI.EMBED, AI.SIMILARITY, AI.GENERATE | Embedding document images, finding near matches, and describing them |

> **Cross-domain unstructured feature store:** See [`Unstructured Feature Store & Point-in-Time Embeddings`](../../bigquery-ml/workflows/unstructured_feature_store/) in `bigquery-ml` for joining timestamped `AI.EMBED` vectors and `AI.GENERATE` signals with tabular telemetry via two-table `ML.ENTITY_FEATURES_AT_TIME` and `LEFT JOIN` into a `BOOSTED_TREE_CLASSIFIER` (`ROC-AUC 0.8318`, `PR-AUC 0.7498`, avoiding silent `ARRAY<FLOAT64>` empty-array wipes).

---

## Before you run one

- **One notebook at a time.** Every workflow writes into the same `bq_ai_functions` dataset and they share a virtual environment. Running two concurrently will collide on both.
- **They create real resources and real charges.** Each notebook ends with a cleanup section that drops what it made. Shared resources — the dataset, connections, remote models — are deliberately left in place for the next notebook.
- **Restart & Run All is the intended way to run them.** Committed outputs are a record of a full clean pass; partial re-runs of individual cells can leave a notebook in a state its narration does not describe.

---

## Conventions every workflow follows

- **Self-contained data.** A workflow either generates its own sample data with `AI.GENERATE_TABLE`/inline SQL, stages bundled sample files from [`data/documents/`](../data/documents/) or [`data/claims/`](../data/claims/), or reads from `bigquery-public-data`. Nothing depends on another notebook having run first.
- **Named tables.** Tables use a `workflow_{short}_{stage}` prefix so it is obvious what created them and at what point in the pipeline.
- **A `**Functions used:**` line** in the overview cell, linking each function back to its deep-dive notebook. Every function named there must also name this workflow in its own `**Featured in:**` line — the cross-references are required to be bidirectional, and the round-trip check is a step on the "New workflow" checklist in [PLANS.md](../PLANS.md) rather than something to remember by hand.
- **A closing comparison table** where the workflow demonstrates more than one approach, always ending with a `**Best for**` row.

Adding a workflow? The checklist lives in [PLANS.md](../PLANS.md) under "New workflow".
