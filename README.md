# bigquery-data-science

**Production Agent Skills, zero-dependency CLI, stdio MCP server & Google ADK tools for BigQuery ML, BigQuery AI, and BigQuery MLOps — distilled directly from 120 live-executed topic notebooks and 90 SQL scripts in Google Cloud.**

[![PyPI](https://img.shields.io/pypi/v/bigquery-data-science?style=for-the-badge&logo=pypi&logoColor=white)](https://pypi.org/project/bigquery-data-science/)
[![skills.sh](https://img.shields.io/badge/skills.sh-4%20Agent%20Skills-000000?style=for-the-badge&logo=vercel&logoColor=white)](https://skills.sh/statmike/bigquery-data-science)
[![BigQuery ML Hub](https://img.shields.io/badge/BigQuery%20ML-69%20Notebooks%20%26%2058%20SQL-4285F4?style=for-the-badge&logo=google-cloud&logoColor=white)](bigquery-ml/README.md)
[![BigQuery AI Hub](https://img.shields.io/badge/BigQuery%20AI-51%20Notebooks%20%26%2032%20SQL-0F9D58?style=for-the-badge&logo=google-cloud&logoColor=white)](bigquery-ai/README.md)
[![BigQuery MLOps Skill](https://img.shields.io/badge/BigQuery%20MLOps-9%20Pipelines%20%C2%B7%20IAM%20%26%20FinOps-F9AB00?style=for-the-badge&logo=google-cloud&logoColor=white)](skills/bigquery-mlops/SKILL.md)
[![Multi-Skill Playbooks](https://img.shields.io/badge/Multi--Skill-7%20Playbooks%20%C2%B7%207--Stage%20Map-8E24AA?style=for-the-badge)](skills/bigquery-data-science/reference/cross-skill-playbooks.md)
[![Namespace Matrix](https://img.shields.io/badge/ML.*%20vs%20AI.*-Namespace%20Matrix-EA4335?style=for-the-badge)](skills/bigquery-data-science/reference/namespace-matrix.md)
[![License](https://img.shields.io/badge/License-Apache%202.0-4E5D6C?style=for-the-badge)](LICENSE)

`120 live-verified topic notebooks` · `90 SQL scripts` · `4 Composable Agent Skills` · `21 Reference & Playbook Guides` · `140 <25 KB syntax cards` · `zero-dependency CLI, MCP & ADK`

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 380, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%
flowchart TD
    subgraph GT["1. Ground-Truth Notebooks, SQL & Reference Hubs (GitHub)"]
        direction LR
        BQML["<b>bigquery-ml/</b> (69 Notebooks · 58 SQL)<br/>23 CREATE MODEL · 12 ML.* Families<br/>25 Applied Workflows · 9 MLOps Pipelines"]
        BQAI["<b>bigquery-ai/</b> (51 Notebooks · 32 SQL)<br/>32 AI.* & Cloud AI SQL Functions<br/>19 Multi-Function Workflows"]
        REFS["<b>13 Deep Reference Guides</b><br/>bigquery-ml/reference/ (5 Guides)<br/>bigquery-ai/reference/ (8 Guides)"]
        BQML ~~~ BQAI ~~~ REFS
    end

    subgraph SKILLS["2. 4 Composable Agent Skills (skills/ · .agents/skills/ · .claude/skills/)"]
        direction TB
        ROUTER["<b>bigquery-data-science</b> (Umbrella Router)<br/>ML.* vs AI.* Matrix · 10 Head-to-Head Comparisons<br/>7 Multi-Skill Playbooks · 7-Stage Lifecycle Navigator"]
        S_ML["<b>bigquery-ml</b> (Trained Models)<br/>23 CREATE MODEL · 49 ML.* Functions<br/>Preprocessing · Causal · Explain"]
        S_AI["<b>bigquery-ai</b> (Foundation Models)<br/>32 AI.* & Cloud AI · TimesFM · TabFM 1.1<br/>Embeddings · Search · AI.RANK"]
        S_OPS["<b>bigquery-mlops</b> (Production Ops)<br/>9 Orchestrators · Vertex AI Registry<br/>Drift · Feature Store · IAM & FinOps"]
        ROUTER --> S_ML
        ROUTER --> S_AI
        ROUTER --> S_OPS
    end

    subgraph LENS["3. 4-Lens Progressive Disclosure & Zero-Dependency Delivery"]
        direction LR
        L12["<b>Lens 1 & Lens 2 — Route & Compare</b><br/>4 SKILL.md Routers (~8 KB)<br/>21 Decision & Governance Guides (~25 KB)"]
        L34["<b>Lens 3 & Lens 4 — Write & Build</b><br/>140 Surgical Syntax Cards (< 25 KB)<br/>120 Worked Walkthroughs (~20 KB)"]
        DELIV["<b>Zero-Dependency CLI, MCP & ADK</b><br/>uvx bigquery-data-science install · mcp<br/>triage · lookup · search · review-sql"]
        L12 --> L34 --> DELIV
    end

    GT --> SKILLS --> LENS

    style GT fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style SKILLS fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style LENS fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef data fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef config fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    classDef route fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef compute fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    class BQML,BQAI,S_ML,DELIV data
    class REFS,S_OPS,L12 config
    class ROUTER route
    class S_AI,L34 compute
```

---

## What you just found

This repository pairs **three tightly connected layers** that stay synchronized through automated tooling (`bigquery-data-science sweep`):

1. **Ground-Truth Notebooks, SQL & Reference Hubs ([`bigquery-ml/`](bigquery-ml/README.md) & [`bigquery-ai/`](bigquery-ai/README.md)):** Every model type (`23`), `ML.*` function (`12` families), `AI.*` / Cloud AI function (`32`), composed workflow (`44`), and MLOps orchestration pipeline (`9`) is validated end-to-end in a live-executed Jupyter notebook (`.ipynb` with committed outputs and one-click Colab / Vertex AI Workbench / BigQuery Studio headers) paired with a pure SQL companion script (`90` `.sql` files) and `13` deep domain reference guides.
2. **4 Composable Agent Skills ([`skills/`](skills/PLANS.md)):** An umbrella router and multi-skill composer ([`bigquery-data-science`](skills/bigquery-data-science/SKILL.md)) routes across three specialist skills — trained models & causal inference ([`bigquery-ml`](skills/bigquery-ml/SKILL.md)), zero-training foundation models, search & reranking ([`bigquery-ai`](skills/bigquery-ai/SKILL.md)), and production orchestration, model registry, hybrid serving, drift monitoring, feature stores & enterprise IAM/FinOps governance ([`bigquery-mlops`](skills/bigquery-mlops/SKILL.md)) — and explicitly recommends multi-skill combinations via [`cross-skill-playbooks.md`](skills/bigquery-data-science/reference/cross-skill-playbooks.md).
3. **4-Lens Progressive Disclosure, CLI, Stdio MCP & Google ADK ([`src/bigquery_data_science/`](src/bigquery_data_science/__init__.py)):** Instead of dumping 25+ MB of raw notebooks or 200+ KB monolithic reference files into an AI coding agent's context window, `bigquery-data-science` compiles the repository into **4 progressive lenses** (`SKILL.md` $\to$ `21` reference guides $\to$ `140` `<25 KB` syntax cards $\to$ `120` clean narratives) and exposes them through a zero-dependency CLI (`uvx bigquery-data-science`), stdio MCP server (`bigquery-data-science mcp`), and Google ADK toolset (`get_bigquery_tools()`).

---

## Three ways to start

### Journey 1 — Equip your AI coding agent (`uvx`, `uv`, `pip`, `pipx`, `npx skills`, or MCP)

The core `bigquery-data-science` package has **zero third-party runtime dependencies** (`< 2.0 MB` wheel) and installs the 4 skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`, `bigquery-mlops`) into `.agents/skills/` and `.claude/skills/`:

```bash
# Option A — Zero-install ephemeral CLI via uvx (recommended for instant setup):
uvx bigquery-data-science install                     # installs into ./.agents/skills & ./.claude/skills
uvx bigquery-data-science install --mcp               # also registers stdio MCP server in ./.mcp.json
uvx bigquery-data-science install --global            # installs into ~/.agents/skills & ~/.claude/skills
uvx bigquery-data-science install --target agents     # only .agents/skills (Antigravity, Cursor, Codex, Windsurf)
uvx bigquery-data-science install --target claude     # only .claude/skills (Claude Code)

# Option B — Persistent CLI install via uv tool, pipx, or pip:
uv tool install bigquery-data-science && bigquery-data-science install
pipx install bigquery-data-science && bigquery-data-science install
pip install bigquery-data-science && bigquery-data-science install

# Option C — Add to an existing Python project (uv or pip):
uv add bigquery-data-science && uv run bigquery-data-science install
pip install bigquery-data-science && python3 -m bigquery_data_science.cli install

# Option D — skills.sh CLI (installs all 4 skills or an individual skill from GitHub):
npx skills add statmike/bigquery-data-science
npx skills add statmike/bigquery-data-science --skill bigquery-ml
npx skills add statmike/bigquery-data-science --skill bigquery-mlops

# Option E — Claude Code plugin marketplace & stdio MCP server:
# In Claude Code: /plugin marketplace add statmike/bigquery-data-science
#                 /plugin install bigquery-data-science
claude mcp add bigquery-data-science -- uvx bigquery-data-science mcp
# Or with a local pip/uv install:
claude mcp add bigquery-data-science -- python3 -m bigquery_data_science.cli mcp
```

### Journey 2 — Triage tasks & look up exact BigQuery syntax from the terminal

Run any catalog command directly with `uvx bigquery-data-science ...` (zero install) or `bigquery-data-science ...` (after `uv tool install` or `pip install`):

```bash
# 1. List bundled skills and lens counts:
uvx bigquery-data-science list

# 2. Triage any BigQuery ML, BigQuery AI, or BigQuery MLOps task (10 comparisons + 7 multi-skill playbooks):
uvx bigquery-data-science triage "forecast daily retail sales with holiday promotions"
uvx bigquery-data-science triage "schedule retraining pipeline with drift gate and Vertex AI Model Registry"

# 3. Fetch the surgical syntax card (< 25 KB) for any model or function:
uvx bigquery-data-science lookup ARIMA_PLUS
uvx bigquery-data-science lookup AI.FORECAST
uvx bigquery-data-science lookup ML.ENTITY_FEATURES_AT_TIME

# 4. Search across all 140 syntax cards, 21 reference guides, and 120 narratives:
uvx bigquery-data-science search "point-in-time feature leakage"

# 5. Statically audit a BigQuery SQL query or .sql file for prerequisites & gotchas:
uvx bigquery-data-science review-sql "SELECT AI.GENERATE('Summarize', endpoint => 'gemini-3.8-flash')"

# 6. Add --json to any catalog command (list, lookup, search, triage, review-sql) for automation:
uvx bigquery-data-science lookup AI.RANK --json
```

### Journey 3 — Run the 120 ground-truth topic notebooks & SQL scripts (`uv` or `pip`)

Every notebook in [`bigquery-ml/`](bigquery-ml/README.md) and [`bigquery-ai/`](bigquery-ai/README.md) includes committed outputs for immediate reading on GitHub and one-click launch links for **Colab**, **Colab Enterprise**, **Vertex AI Workbench**, and **BigQuery Studio**.

To run notebooks locally, choose the dependency extra that matches the folders you want to execute:

| Extra | Scope | With `uv` (from a repository clone) | With `uv pip` or standard `pip` |
| :--- | :--- | :--- | :--- |
| **`(none)`** | Skills, CLI (`install`, `triage`, `lookup`, `search`), and stdio MCP server (`0` third-party dependencies) | `uv sync --no-dev` | `pip install bigquery-data-science` |
| **`[notebooks]`** | Core runtime for all 124 notebooks (`google-cloud-bigquery`, `bigframes`, `bigquery-magics`, `matplotlib`, `ipykernel`, `weasyprint`) | `uv sync --extra notebooks` | `pip install "bigquery-data-science[notebooks]"` |
| **`[workflows]`** | Adds causal inference, survival analysis, and ONNX/XGBoost import/export (`scikit-learn`, `scipy`, `xgboost`, `lifelines`, `differences`, `onnxruntime`) | `uv sync --extra workflows` | `pip install "bigquery-data-science[workflows]"` |
| **`[pipelines]`** | Adds GCP orchestration SDKs for `bigquery-ml/pipelines/*` (`kfp`, `google-cloud-aiplatform`, `dataform`, `workflows`, `orchestration-airflow`) | `uv sync --extra pipelines` | `pip install "bigquery-data-science[pipelines]"` |
| **`[all]`** | Complete notebook, workflow, and pipeline suite | `uv sync --extra all` | `pip install "bigquery-data-science[all]"` |

```bash
git clone https://github.com/statmike/bigquery-data-science.git
cd bigquery-data-science

# With uv (recommended — uses the locked uv.lock environment):
uv sync --extra all
uv run bigquery-data-science kernel --user

# Or with standard Python venv + pip:
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[all]"
bigquery-data-science kernel --user
```

---

## Front Door 1 — Agent Skills & 4-Lens Progressive Disclosure ([`skills/`](skills/PLANS.md))

### The 4 Bundled Skills

| Skill | Canonical Role | What It Covers | Entry Point |
| :--- | :--- | :--- | :--- |
| **[`bigquery-data-science`](skills/bigquery-data-science/SKILL.md)** | **Umbrella Router & Multi-Skill Composer** (`Workflow` + `Reviewer`) | Routes across `bigquery-ml`, `bigquery-ai`, and `bigquery-mlops` (and recommends multi-skill combinations when a task spans modeling + GenAI + MLOps); 10 empirical head-to-head task comparisons; complete `ML.*` vs `AI.*` prerequisite matrix ([`namespace-matrix.md`](skills/bigquery-data-science/reference/namespace-matrix.md)); and 7 multi-skill composition playbooks ([`cross-skill-playbooks.md`](skills/bigquery-data-science/reference/cross-skill-playbooks.md)). | [`skills/bigquery-data-science/SKILL.md`](skills/bigquery-data-science/SKILL.md) |
| **[`bigquery-ml`](skills/bigquery-ml/SKILL.md)** | **Trained Models, Preprocessing & Pipelines** (`Workflow` + `Generator` + `Tool Wrapper` + `Reviewer`) | 23 `CREATE MODEL` types (`LINEAR_REG`, `BOOSTED_TREE_*`, `ARIMA_PLUS`, `ARIMA_PLUS_XREG`, `KMEANS`, `PCA`, `MATRIX_FACTORIZATION`, `DNN_*`, `AUTOML_*`, `CONTRIBUTION_ANALYSIS`, imported `ONNX`/`TENSORFLOW`/`XGBOOST`), 20+ model-free `ML.*` preprocessing/drift/feature-time functions, 25 workflows, and 9 production orchestration patterns. | [`skills/bigquery-ml/SKILL.md`](skills/bigquery-ml/SKILL.md) |
| **[`bigquery-ai`](skills/bigquery-ai/SKILL.md)** | **Foundation Models, Embeddings, Search, Reranking & Document AI** (`Workflow` + `Generator` + `Tool Wrapper` + `Reviewer`) | 32 SQL functions across `AI.GENERATE*`, `AI.IF`/`SCORE`/`CLASSIFY`/`AGG`/`TRANSLATE`, `AI.EMBED` + `VECTOR_SEARCH` + `AI.SEARCH` + `CREATE AI INDEX` + `AI.RANK`, `AI.FORECAST` + `AI.DETECT_ANOMALIES` (TimesFM), `AI.PREDICT` + `AI.EVALUATE` (TabFM 1.1), `AI.KEY_DRIVERS`, `AI.CHUNK_DOCUMENT` + `AI.PARSE_DOCUMENT` + `ML.PROCESS_DOCUMENT`, and Cloud AI `ML.TRANSLATE`/`UNDERSTAND_TEXT`/`ANNOTATE_IMAGE`/`TRANSCRIBE`, plus 19 multi-function workflows. | [`skills/bigquery-ai/SKILL.md`](skills/bigquery-ai/SKILL.md) |
| **[`bigquery-mlops`](skills/bigquery-mlops/SKILL.md)** | **Production MLOps, Registry, Serving, Monitoring, Feature Store & IAM/FinOps Governance** (`Workflow` + `Generator` + `Tool Wrapper` + `Reviewer`) | Operationalizes both `ML.*` (`bigquery-ml`), `AI.*` (`bigquery-ai`), and external models logging to BigQuery across 9 orchestration engines, Vertex AI Model Registry & online endpoints (`model_registry='VERTEX_AI'`), `EXPORT MODEL` (`xgboost_version='2.1'`) / `IMPORT MODEL` (`ONNX`/`XGBOOST`/`TENSORFLOW`), drift & skew monitoring (`ML.VALIDATE_DATA_DRIFT`, `ML.VALIDATE_DATA_SKEW`, `ML.METRICS`), point-in-time Feature Store (`ML.ENTITY_FEATURES_AT_TIME`), and enterprise IAM isolation, `gen_ai_stats` FinOps, daily GenAI token quotas, Custom Org Policies & reservation guardrails ([`governance-iam-and-finops.md`](skills/bigquery-mlops/reference/governance-iam-and-finops.md)). | [`skills/bigquery-mlops/SKILL.md`](skills/bigquery-mlops/SKILL.md) |

### How the 4 Progressive Lenses Prevent Context Bloat

| Lens | Skill Path | Typical Size | When the Agent Loads It |
| :--- | :--- | :--- | :--- |
| **Lens 1 — Router & Guardrails** | `skills/*/SKILL.md` | `~6–9 KB` | **Always first.** Task routing tree, critical SQL generation rules, cross-cutting empirical gotchas, and pre-delivery verification checklist. |
| **Lens 2 — Decision & Gotcha Guide** | `skills/*/reference/*.md` | `~15–45 KB` | **When comparing options within a family** (e.g., choosing among forecasting models, orchestration engines, IAM/FinOps governance controls, or `AI.IF` vs `AI.CLASSIFY` vs `AI.GENERATE_TABLE`). |
| **Lens 3 — Surgical Syntax Card** | `skills/*/syntax/*.md` ([`ML Index`](skills/bigquery-ml/syntax/INDEX.md) · [`AI Index`](skills/bigquery-ai/syntax/INDEX.md)) | `4–15 KB` (`< 25 KB` enforced) | **When writing SQL for a specific model or function.** Sliced automatically by H2 (`## `) from `reference/*.md` so agents never load a 218 KB monolith. |
| **Lens 4 — Worked Textbook Narrative** | `skills/*/narrative/*.md` (`120` files) | `~15–30 KB` | **Only when building a full end-to-end pipeline** (including GCP IAM, Cloud Resource Connections, reservations, and multi-step SQL / BigFrames choreography). Never loads raw `.ipynb` JSON. |

---

## Front Door 2 — Ground-Truth Notebooks, SQL & Reference Hubs ([`bigquery-ml/`](bigquery-ml/README.md) & [`bigquery-ai/`](bigquery-ai/README.md))

### Decoding BigQuery's `ML.*` vs `AI.*` SQL Namespaces

BigQuery exposes machine learning and generative AI across two SQL prefixes (`ML.*` and `AI.*`) that reflect **when** a function was introduced and **whether** it requires a `CREATE MODEL` DDL object. Full matrix: **[`skills/bigquery-data-science/reference/namespace-matrix.md`](skills/bigquery-data-science/reference/namespace-matrix.md)**.

| Pattern | SQL Prefix | Requires `CREATE MODEL`? | Requires Cloud Resource Connection? | Representative Examples | Primary Hub |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Customer-Trained Models & Lifecycle** | `CREATE MODEL` + `ML.*` | **Yes** (trained on your table) | Only for `MATRIX_FACTORIZATION` / `AUTOML_*` / `REMOTE` | `LINEAR_REG`, `BOOSTED_TREE_*`, `ARIMA_PLUS`, `KMEANS`, `PCA`, `ML.PREDICT`, `ML.EVALUATE`, `ML.EXPLAIN_PREDICT`, `ML.FORECAST`, `ML.GET_INSIGHTS` | **[`bigquery-ml/`](bigquery-ml/README.md)** |
| **2. Model-Free Feature Engineering, Drift & Point-in-Time Joins** | `ML.*` | **No** (operates directly on tables/queries) | No | `ML.STANDARD_SCALER`, `ML.QUANTILE_BUCKETIZE`, `ML.ONE_HOT_ENCODER`, `ML.VALIDATE_DATA_DRIFT`, `ML.TF_IDF`, `ML.NGRAMS`, `ML.ENTITY_FEATURES_AT_TIME` | **[`bigquery-ml/`](bigquery-ml/README.md)** |
| **3. Zero-Training Foundation Model Functions (Gemini, TimesFM, TabFM, EmbeddingGemma, Reranker, Document AI, Translation)** | `AI.*` (plus `VECTOR_SEARCH`) | **No** (`endpoint => '...'` inline or managed) | For multimodal `ObjectRef` or custom connections | `AI.GENERATE`, `AI.GENERATE_TABLE`, `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`, `AI.TRANSLATE`, `AI.EMBED`, `AI.SEARCH`, `AI.RANK`, `AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.PREDICT`, `AI.EVALUATE`, `AI.KEY_DRIVERS`, `AI.CHUNK_DOCUMENT`, `AI.PARSE_DOCUMENT` | **[`bigquery-ai/`](bigquery-ai/README.md)** |
| **4. Remote Cloud AI APIs & First-Gen Vertex Wrappers** | `CREATE MODEL ... REMOTE` + `ML.*` | **Yes** (thin metadata pointer to Vertex / Cloud AI API) | **Yes** (`CLOUD_RESOURCE` connection + IAM) | `ML.PROCESS_DOCUMENT`, `ML.TRANSLATE`, `ML.UNDERSTAND_TEXT`, `ML.ANNOTATE_IMAGE`, `ML.TRANSCRIBE`, `ML.GENERATE_TEXT`, `ML.GENERATE_EMBEDDING` | **[`bigquery-ai/`](bigquery-ai/README.md)** |
| **5. Production MLOps, Model Registry, Export/Import, Monitoring & IAM/FinOps Governance** | `CREATE MODEL ... OPTIONS(model_registry='VERTEX_AI')`, `EXPORT MODEL`, `ML.*`, `INFORMATION_SCHEMA.JOBS.gen_ai_stats` | Varies (`CREATE MODEL` for Registry/Import; **No** for `ML.VALIDATE_DATA_DRIFT` / `ML.METRICS`) | Only for `REMOTE` / Vertex endpoints (connection-scoped `connectionUser` lockdown) | `OPTIONS(model_registry='VERTEX_AI')`, `EXPORT MODEL` (`xgboost_version='2.1'`), `MODEL_TYPE='ONNX'\|'XGBOOST'\|'TENSORFLOW'`, `ML.VALIDATE_DATA_DRIFT`, `ML.METRICS`, `ML.ENTITY_FEATURES_AT_TIME`, `gen_ai_stats`, `disable_on_demand_billing`, 9 orchestrators | **[`bigquery-ml/`](bigquery-ml/README.md)** · **[`skills/bigquery-mlops/`](skills/bigquery-mlops/SKILL.md)** |

### Human Navigation: Practitioner Guides & Domain Hubs

Human readers can navigate this repository in two ways. Follow an ordered **Practitioner Guide** ([`guides/`](guides/README.md)) to walk a problem track across both hubs, or jump straight into a **Domain Hub** ([`bigquery-ml/`](bigquery-ml/README.md) · [`bigquery-ml/workflows/`](bigquery-ml/workflows/README.md) or [`bigquery-ai/`](bigquery-ai/README.md) · [`bigquery-ai/workflows/`](bigquery-ai/workflows/README.md)) to browse by model type, SQL function, or workflow.

| Practitioner Guide | Who It Is For | What You Will Follow |
| :--- | :--- | :--- |
| **[Time-Series & Demand Forecasting](guides/forecasting.md)** | Demand planners, supply-chain analysts, and forecasting engineers | Zero-shot `TimesFM` and trainable `ARIMA_PLUS`, paired rolling-origin backtesting, cold-start donor matching, spatial and temporal reconciliation, market-share closure, and scheduled retraining. |
| **[Fraud, Risk & Rare-Event Modeling](guides/fraud-and-risk.md)** | Fraud analysts, risk modelers, and trust-and-safety teams | Imbalanced profiling, unsupervised vs. supervised detection, `TabFM 1.1` with Bayes prior-odds recalibration, two-stage fraud cascades, Platt calibration, dollar-cost thresholds, and drift monitoring. |
| **[Search, RAG, Document AI & Multimodal](guides/search-rag-and-documents.md)** | Search engineers, knowledge teams, and document-automation builders | Embeddings and hybrid retrieval (`VECTOR_SEARCH`, `AI.SEARCH`, `AI.RANK`), PDF chunking and parsing for Retrieval-Augmented Generation (RAG), multimodal claims and vision workflows, and distillation. |
| **[Customer Analytics, Churn, Pricing & Causal Lift](guides/customer-growth-and-causal.md)** | Growth analysts, lifecycle marketers, and marketing-science teams | Segmentation, recommendations, churn and survival modeling, metric-shift diagnostics (`AI.KEY_DRIVERS`), and the causal ladder from `AI.CAUSAL_EFFECT` to Double Machine Learning, uplift, and synthetic control. |
| **[Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI)](guides/tabular-ml-and-foundation-models.md)** | Data scientists and analytics engineers building classification or regression models | Profiling and model-free preprocessing, core `CREATE MODEL` families, zero-shot `TabFM 1.1` vs. trained models, cross-validation, ensembling, distillation, calibration, and explainability. |
| **[Production MLOps, Feature Stores, Monitoring & FinOps](guides/mlops-and-governance.md)** | Machine learning engineers, platform teams, and FinOps or governance owners | Point-in-time feature stores, model export/import and serving portability, drift detection and `gen_ai_stats` cost governance, and production orchestration paths ordered from SQL scripting to Managed Airflow. |

Browse the full reading-track index and pace options in [`guides/README.md`](guides/README.md).

### 7-Stage Problem-First Data Science Navigator (All 44 Workflows & 9 Pipelines)

Whether you are reading the repository as a human practitioner or routing an AI coding agent, every workflow and pipeline maps to one of **7 problem-first stages** (full playbook & SQL choreography: **[`skills/bigquery-data-science/reference/cross-skill-playbooks.md`](skills/bigquery-data-science/reference/cross-skill-playbooks.md)**):

| Lifecycle Stage | Skills Composed | Ground-Truth Workflows & Pipelines Across Both Hubs |
| :--- | :--- | :--- |
| **1. Data Preparation, Enrichment & Point-in-Time Feature Engineering** | `bigquery-ml` + `bigquery-ai` + `bigquery-mlops` | [`data_enrichment`](bigquery-ai/workflows/data_enrichment/) · [`feature_store` (workflow)](bigquery-ml/workflows/feature_store/) · [`unstructured_feature_store`](bigquery-ml/workflows/unstructured_feature_store/) · [`feature_store` (function)](bigquery-ml/functions/feature_store/) · [`exploration`](bigquery-ml/functions/exploration/) · [`scalers`](bigquery-ml/functions/scalers/) · [`feature_engineering`](bigquery-ml/functions/feature_engineering/) · [`encoding`](bigquery-ml/functions/encoding/) · [`bucketizing`](bigquery-ml/functions/bucketizing/) |
| **2. Unstructured Media, Document AI & Multimodal Extraction** | `bigquery-ai` + `bigquery-ml` | [`document_intelligence`](bigquery-ai/workflows/document_intelligence/) · [`claims_adjustment`](bigquery-ai/workflows/claims_adjustment/) · [`multimodal_analysis`](bigquery-ai/workflows/multimodal_analysis/) · [`image_deduplication`](bigquery-ai/workflows/image_deduplication/) · [`content_analysis`](bigquery-ai/workflows/content_analysis/) · [`content_moderation`](bigquery-ai/workflows/content_moderation/) · [`image`](bigquery-ml/functions/image/) |
| **3. Embeddings, Semantic & Hybrid Search, Reranking + RAG** | `bigquery-ai` + `bigquery-ml` + `bigquery-mlops` | [`enterprise_search_rerank`](bigquery-ai/workflows/enterprise_search_rerank/) · [`semantic_search`](bigquery-ai/workflows/semantic_search/) · [`catalog_search`](bigquery-ai/workflows/catalog_search/) · [`rag_pipeline`](bigquery-ai/workflows/rag_pipeline/) · [`document_rag`](bigquery-ai/workflows/document_rag/) · [`embeddings_classification`](bigquery-ml/workflows/embeddings_classification/) |
| **4. Predictive Modeling (Classification, Regression, Survival & Recommendations)** | `bigquery-ml` + `bigquery-ai` | [`tabular_prediction`](bigquery-ai/workflows/tabular_prediction/) · [`rare_fraud_detection`](bigquery-ai/workflows/rare_fraud_detection/) · [`two_stage_fraud_cascade`](bigquery-ml/workflows/two_stage_fraud_cascade/) · [`probability_calibration`](bigquery-ml/workflows/probability_calibration/) · [`anomaly_fraud_detection`](bigquery-ml/workflows/anomaly_fraud_detection/) · [`teacher_student_distillation`](bigquery-ml/workflows/teacher_student_distillation/) · [`churn_retention`](bigquery-ml/workflows/churn_retention/) · [`ga4_churn_prediction`](bigquery-ml/workflows/ga4_churn_prediction/) · [`survival_analysis`](bigquery-ml/workflows/survival_analysis/) · [`customer_segmentation`](bigquery-ml/workflows/customer_segmentation/) · [`recommendation`](bigquery-ml/workflows/recommendation/) · [`cross_validation`](bigquery-ml/workflows/cross_validation/) · [`ensembling`](bigquery-ml/workflows/ensembling/) |
| **5. Time-Series Intelligence & Forecasting** | `bigquery-ml` + `bigquery-ai` + `bigquery-mlops` | [`time_series_intelligence`](bigquery-ai/workflows/time_series_intelligence/) · [`timesfm_backtesting`](bigquery-ai/workflows/timesfm_backtesting/) · [`cold_start_forecasting`](bigquery-ai/workflows/cold_start_forecasting/) · [`arima_backtesting`](bigquery-ml/workflows/arima_backtesting/) · [`temporal_and_share_forecasting`](bigquery-ml/workflows/temporal_and_share_forecasting/) · [`regression_based_forecasting`](bigquery-ml/workflows/regression_based_forecasting/) · [`hierarchical_forecasting`](bigquery-ml/workflows/hierarchical_forecasting/) · [`time_series`](bigquery-ml/functions/time_series/) · [`log_analysis`](bigquery-ai/workflows/log_analysis/) |
| **6. Causal Inference, Uplift & Key-Driver Attribution** | `bigquery-ml` + `bigquery-ai` | [`metric_diagnostics`](bigquery-ai/workflows/metric_diagnostics/) · [`propensity_score_matching`](bigquery-ml/workflows/propensity_score_matching/) · [`price_elasticity_dml`](bigquery-ml/workflows/price_elasticity_dml/) · [`uplift_cate`](bigquery-ml/workflows/uplift_cate/) · [`difference_in_differences`](bigquery-ml/workflows/difference_in_differences/) · [`synthetic_control`](bigquery-ml/workflows/synthetic_control/) · [`causal_effect`](bigquery-ml/workflows/causal_effect/) |
| **7. Production MLOps, Registry, Serving, Monitoring & IAM/FinOps Governance** | `bigquery-mlops` + `bigquery-ml` + `bigquery-ai` | [`mlops_monitoring_finops`](bigquery-ml/workflows/mlops_monitoring_finops/) · [`governance-iam-and-finops.md`](skills/bigquery-mlops/reference/governance-iam-and-finops.md) · [`model_monitoring`](bigquery-ml/functions/model_monitoring/) · [`evaluation`](bigquery-ml/functions/evaluation/) · [`export`](bigquery-ml/models/export/) · [`imported`](bigquery-ml/models/imported/) · [`remote`](bigquery-ml/models/remote/) · [`transform_only`](bigquery-ml/models/transform_only/) · [`sql_scripting`](bigquery-ml/pipelines/sql_scripting/) · [`scheduled_queries`](bigquery-ml/pipelines/scheduled_queries/) · [`dataform`](bigquery-ml/pipelines/dataform/) · [`bigquery_pipelines`](bigquery-ml/pipelines/bigquery_pipelines/) · [`cloud_workflows`](bigquery-ml/pipelines/cloud_workflows/) · [`dbt`](bigquery-ml/pipelines/dbt/) · [`vertex_kfp`](bigquery-ml/pipelines/vertex_kfp/) · [`composer_airflow`](bigquery-ml/pipelines/composer_airflow/) · [`airflow_with_kfp`](bigquery-ml/pipelines/airflow_with_kfp/) |

### Navigate the Notebook & Reference Hubs

Instead of scrolling through 120 individual rows here, jump directly into the domain hubs and category indexes below:

| Domain Hub | Sub-Folder / Resource | Count | What You Will Find Inside | Direct Entry Points |
| :--- | :--- | :--- | :--- | :--- |
| **[BigQuery ML (`bigquery-ml/`)](bigquery-ml/README.md)**<br/>*Trained `CREATE MODEL` + model-free `ML.*` + MLOps* | **Start Here & Reference Index** | `1` overview + `5` guides | Interactive tour of all BigQuery ML capabilities, environment setup, and the complete [`RESOURCES.md`](bigquery-ml/RESOURCES.md) reference map. | [`bigquery-ml/README.md`](bigquery-ml/README.md) · [`overview.ipynb`](bigquery-ml/overview.ipynb) · [`RESOURCES.md`](bigquery-ml/RESOURCES.md) · [`setup/`](bigquery-ml/setup/README.md) |
| | **[`bigquery-ml/models/`](bigquery-ml/models/)** | `23` folders (`23` `.ipynb`, `23` `.sql`) | Every `CREATE MODEL` type: `linear_reg`, `logistic_reg`, `boosted_tree_*`, `random_forest_*`, `dnn_*`, `wide_and_deep_*`, `automl_*`, `arima_plus`, `arima_plus_xreg`, `kmeans`, `pca`, `autoencoder`, `matrix_factorization`, `contribution_analysis`, `transform_only`, `export`, `remote`, and imported `onnx`/`tensorflow`/`xgboost`. | [`bigquery-ml/README.md` (Model Catalog)](bigquery-ml/README.md) · [`reference/create-model-model-types.md`](bigquery-ml/reference/create-model-model-types.md) · [`reference/comparison-tables.md`](bigquery-ml/reference/comparison-tables.md) |
| | **[`bigquery-ml/functions/`](bigquery-ml/functions/)** | `12` folders (`12` `.ipynb`, `12` `.sql`) | `ML.EVALUATE`, `ML.PREDICT`, `ML.EXPLAIN_PREDICT`, `ML.GLOBAL_EXPLAIN`, `ML.FEATURE_INFO`, `ML.TRANSFORM`, numerical/categorical/text preprocessing, `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, `ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`, and hyperparameter tuning. | [`bigquery-ml/README.md` (Function Catalog)](bigquery-ml/README.md) · [`reference/model-lifecycle-functions.md`](bigquery-ml/reference/model-lifecycle-functions.md) · [`reference/model-free-functions.md`](bigquery-ml/reference/model-free-functions.md) · [`reference/model-management-monitoring.md`](bigquery-ml/reference/model-management-monitoring.md) |
| | **[`bigquery-ml/workflows/`](bigquery-ml/workflows/)** | `25` folders (`25` `.ipynb`, `15` `.sql`) | End-to-end applied ML workflows: customer LTV, churn & survival analysis, demand forecasting, rolling-origin ARIMA backtesting, temporal reconciliation & market-share forecasting, fraud detection, two-stage `ML + AI` fraud cascade, probability calibration & cost-sensitive thresholding, teacher-to-student distillation, unstructured point-in-time feature store, propensity scoring, price elasticity, A/B uplift & causal inference, recommendation systems, anomaly detection, and model-free monitoring & GenAI FinOps. | [`bigquery-ml/workflows/README.md`](bigquery-ml/workflows/README.md) · [`bigquery-ml/README.md` (Workflows)](bigquery-ml/README.md) · [`skills/bigquery-ml/reference/workflows-and-pipelines.md`](skills/bigquery-ml/reference/workflows-and-pipelines.md) |
| | **[`bigquery-ml/pipelines/`](bigquery-ml/pipelines/)** | `9` folders (`9` `.ipynb`, `8` `.sql`) | Production MLOps orchestration across 9 GCP & SQL engines: `sql_scripting`, `scheduled_queries`, `dataform`, `bigquery_pipelines`, `cloud_workflows`, `dbt`, `vertex_kfp`, `composer_airflow`, and `airflow_with_kfp`. | [`bigquery-ml/README.md` (Pipelines)](bigquery-ml/README.md) · [`skills/bigquery-mlops/SKILL.md`](skills/bigquery-mlops/SKILL.md) · [`skills/bigquery-mlops/reference/orchestration-and-pipelines.md`](skills/bigquery-mlops/reference/orchestration-and-pipelines.md) |
| **[BigQuery AI (`bigquery-ai/`)](bigquery-ai/README.md)**<br/>*Zero-training `AI.*` foundation models + Cloud AI `ML.*`* | **Start Here & Reference Index** | `3` setup/overview/data + `8` guides | Interactive tour of BigQuery AI functions, synthetic multimodal/PDF & claim photo dataset generators ([`data/documents/generate.ipynb`](bigquery-ai/data/documents/generate.ipynb), [`data/claims/generate.ipynb`](bigquery-ai/data/claims/generate.ipynb)), and [`RESOURCES.md`](bigquery-ai/RESOURCES.md). | [`bigquery-ai/README.md`](bigquery-ai/README.md) · [`overview.ipynb`](bigquery-ai/overview.ipynb) · [`RESOURCES.md`](bigquery-ai/RESOURCES.md) · [`setup/`](bigquery-ai/setup/README.md) |
| | **[`bigquery-ai/functions/`](bigquery-ai/functions/)** | `32` folders (`32` `.ipynb`, `32` `.sql`) | General-purpose generation (`AI.GENERATE*`, `AI.COUNT_TOKENS`), managed task functions (`AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.AGG`, `AI.TRANSLATE`), embeddings, AI indexes & reranking (`AI.EMBED`, `AI.SIMILARITY`, `VECTOR_SEARCH`, `AI.SEARCH`, `AI.RANK`), Predictive AI (`AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.PREDICT`, `AI.EVALUATE`), `AI.KEY_DRIVERS`, Document AI (`AI.CHUNK_DOCUMENT`, `AI.PARSE_DOCUMENT`, `ML.PROCESS_DOCUMENT`), and Cloud AI (`ML.TRANSLATE`, `ML.UNDERSTAND_TEXT`, `ML.ANNOTATE_IMAGE`, `ML.TRANSCRIBE`). | [`bigquery-ai/README.md` (Function Catalog)](bigquery-ai/README.md) · [`reference/general-purpose-functions.md`](bigquery-ai/reference/general-purpose-functions.md) · [`reference/managed-functions.md`](bigquery-ai/reference/managed-functions.md) · [`reference/embedding-generation-and-semantic-search.md`](bigquery-ai/reference/embedding-generation-and-semantic-search.md) · [`reference/predictive-ai.md`](bigquery-ai/reference/predictive-ai.md) · [`reference/document-processing.md`](bigquery-ai/reference/document-processing.md) |
| | **[`bigquery-ai/workflows/`](bigquery-ai/workflows/)** | `19` folders (`19` `.ipynb`) | Composed multi-function pipelines: enterprise search + cross-encoder reranking + FinOps (`gen_ai_stats`), semantic search, RAG, hybrid catalog search, content analysis & moderation, data enrichment, zero-shot TabFM 1.1 vs trained tabular prediction, rare-event fraud detection with Bayes prior-odds recalibration, time-series intelligence, TimesFM rolling-origin backtesting & cold-start demand-regime forecasting, metric diagnostics, log analysis, document intelligence, insurance claims adjustment, PDF RAG, multimodal analysis, and image deduplication. | [`bigquery-ai/workflows/README.md`](bigquery-ai/workflows/README.md) · [`bigquery-ai/README.md` (Workflows)](bigquery-ai/README.md) · [`reference/unstructured-data-infrastructure.md`](bigquery-ai/reference/unstructured-data-infrastructure.md) · [`reference/cloud-ai-service-models.md`](bigquery-ai/reference/cloud-ai-service-models.md) · [`reference/augmented-analytics.md`](bigquery-ai/reference/augmented-analytics.md) |
| **[Agent Skills (`skills/`)](skills/PLANS.md)**<br/>*4 Composable Skills · 4 Progressive Lenses* | **Umbrella Router + 3 Specialist Skills** | `4` `SKILL.md` + `21` guides + `140` syntax cards + `120` narratives | Multi-skill task routing (`bigquery-data-science`), trained models & preprocessing (`bigquery-ml`), zero-training foundation models, search & reranking (`bigquery-ai`), and production orchestration, registry, export/import, drift, feature store & IAM/FinOps governance (`bigquery-mlops`). | [`skills/bigquery-data-science/SKILL.md`](skills/bigquery-data-science/SKILL.md) · [`cross-skill-playbooks.md`](skills/bigquery-data-science/reference/cross-skill-playbooks.md) · [`namespace-matrix.md`](skills/bigquery-data-science/reference/namespace-matrix.md) · [`skills/bigquery-mlops/SKILL.md`](skills/bigquery-mlops/SKILL.md) |

---

## Contributing, Pre-Commit & CI/CD

Contributions are welcome — see [`CONTRIBUTING.md`](CONTRIBUTING.md), [`AGENTS.md`](AGENTS.md), [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md), and [`SECURITY.md`](SECURITY.md).

- **GitHub Actions CI & Release Workflows:** [`.github/workflows/ci.yml`](.github/workflows/ci.yml) runs `ruff`, `mypy`, `pytest`, `bigquery-data-science sweep`, `sync_headers.py --check`, and `./scripts/check_install.sh` across Python 3.11, 3.12, and 3.13 on every push and pull request. [`.github/workflows/release.yml`](.github/workflows/release.yml) publishes release candidates (`v*rc*`) to TestPyPI and production tags (`v*`) to PyPI via OIDC Trusted Publishing.
- **Local Pre-Commit Hooks ([`.pre-commit-config.yaml`](.pre-commit-config.yaml)):** Install with `uv run pre-commit install` to run `ruff`, `mypy`, `bigquery-data-science sweep`, and `sync_headers.py --check` automatically before each commit.

Run the complete local verification and cold-install gate before submitting a pull request:

```bash
uv run ruff format --check src tests && \
  uv run ruff check src tests && \
  uv run mypy src && \
  uv run pytest -q && \
  uv run bigquery-data-science sweep && \
  python3 architectures/headers/sync_headers.py --check && \
  ./scripts/check_install.sh
```

## Versioning & Release Cadence

`bigquery-data-science` adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html) (`Major.Minor.Patch`):

- **Major (`X.0.0`) — Skills architecture, names & structural contract shifts:** Changes in skills hierarchy/naming (`skills/`), packaging overhauls, or breaking changes to CLI subcommands, MCP tool schemas, or library exports.
- **Minor (`X.Y.0`) — Multi-area monthly sweeps & capability rollouts:** Scheduled monthly sweeps across BigQuery release notes — introducing new foundation models, options, notebooks, SQL workflows, and synchronized 4-lens skill updates.
- **Patch (`X.Y.Z`) — Targeted single-area updates & fixes:** Isolated bug fixes, typo corrections, single-notebook adjustments, or targeted hotfixes.

See [`CONTRIBUTING.md`](CONTRIBUTING.md#releasing) for the full release process and TestPyPI/PyPI tag flow.

## License

Apache-2.0 — see [`LICENSE`](LICENSE).

This is not an officially supported Google product. It is built on Google products and is neither
endorsed nor supported by Google.
