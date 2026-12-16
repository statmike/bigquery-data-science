[← Repository Home](../README.md)

# Practitioner Guides

Real data science projects on BigQuery rarely fit inside a single SQL namespace. A forecasting system might start with zero-training foundation models in `bigquery-ai/`, move to custom regressors and reconciliation in `bigquery-ml/`, and finish with scheduled drift checks in a production pipeline. These guides connect verified notebooks across both hubs into ordered, plain-English reading tracks built for busy practitioners.

## Two ways to browse this repository

Choose the entry point that matches how you want to explore:

- **By problem track (the six guides below):** Start here when you are solving an end-to-end business problem such as demand forecasting, fraud detection, or Retrieval-Augmented Generation (`RAG`). Each guide opens with a pace picker, maps the journey visually, and steps linearly from quick baselines to production patterns across both hubs.
- **By BigQuery domain (direct catalogs):** Jump straight into a domain hub when you already know the exact model type, SQL function, or orchestrator you want to look up:
  - **[BigQuery ML (`bigquery-ml/`)](../bigquery-ml/README.md)** and **[BigQuery ML Workflows](../bigquery-ml/workflows/README.md)** — trained `CREATE MODEL` families, model-free `ML.*` utilities, applied machine learning workflows, and scheduled pipelines.
  - **[BigQuery AI (`bigquery-ai/`)](../bigquery-ai/README.md)** and **[BigQuery AI Workflows](../bigquery-ai/workflows/README.md)** — zero-training `AI.*` foundation models, embeddings, hybrid search, reranking, document processing, and multimodal workflows.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 26}}}%%
flowchart TD
    START["How are you using this repo?"]
    START -->|"Solving a business problem"| TRACK["Practitioner Guides<br/>(6 cross-hub ordered tracks below)"]
    START -->|"Looking up a specific model or SQL function"| HUB["Domain Hubs<br/>(bigquery-ml/ or bigquery-ai/)"]
    START -->|"Equipping an AI coding agent"| AGENT["Agent Skills<br/>(skills/ progressive lenses)"]

    classDef route fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef ml fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef ai fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    classDef ops fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    class START route
    class TRACK ai
    class HUB ml
    class AGENT ops
```

## Choose your practitioner guide

Every guide follows the same four-part layout: who it is for, a three-tier pace picker, a vertical learning map, and an ordered reading track where every notebook is tagged by **Approach** (`BigQuery AI`, `BigQuery ML`, or `BigQuery ML + AI`) alongside the exact models and SQL functions it uses.

| Practitioner Guide | Approach | Who It Is For | What You Will Cover |
| :--- | :--- | :--- | :--- |
| **[Time-Series & Demand Forecasting](forecasting.md)** | **BigQuery ML + AI** | Demand planners, supply-chain analysts, and data scientists | Zero-shot `TimesFM` baselines, trainable `ARIMA_PLUS` and `ARIMA_PLUS_XREG`, paired rolling-origin backtesting, cold-start launches, spatial and temporal reconciliation, market shares, and scheduled pipelines. |
| **[Fraud, Risk & Rare-Event Modeling](fraud-and-risk.md)** | **BigQuery ML + AI** | Risk analysts, fraud modelers, and trust-and-safety teams | Imbalance-safe metrics, unsupervised vs. supervised detection, `TabFM 1.1` rare-event scoring, two-stage hybrid cascades, probability calibration for dollar-cost thresholds, point-in-time unstructured features, and drift monitoring. |
| **[Search, RAG, Document AI & Multimodal](search-rag-and-documents.md)** | **BigQuery ML + AI** | Search engineers, analytics engineers, and applied AI builders | Embeddings, hybrid semantic-plus-lexical search, cross-encoder reranking, layout-aware PDF parsing and chunking, Retrieval-Augmented Generation (`RAG`), multimodal image pipelines, and teacher-to-student distillation. |
| **[Customer Analytics, Churn, Pricing & Causal Lift](customer-growth-and-causal.md)** | **BigQuery ML + AI** | Growth analysts, marketing scientists, and product teams | Customer segmentation, recommendations, churn and survival analysis, segment driver diagnostics, and the full causal inference ladder from interrupted time series to uplift and price elasticity. |
| **[Tabular Predictive Modeling (Trained ML vs. Zero-Shot AI)](tabular-ml-and-foundation-models.md)** | **BigQuery ML + AI** | Data scientists and SQL analysts building structured models | Dataset profiling, preprocessing and reusable transforms, trained `CREATE MODEL` families vs. zero-shot `TabFM 1.1`, cross-validation, ensembling, distillation, calibration, and explainability. |
| **[Production MLOps, Feature Stores, Monitoring & FinOps](mlops-and-governance.md)** | **BigQuery ML + AI** | Machine Learning Operations (`MLOps`) and data platform engineers | Point-in-Time (`PIT`) feature stores, model registry and export/import portability, drift and delayed-label monitoring, Identity and Access Management (`IAM`) and Financial Operations (`FinOps`) controls, and SQL-to-cloud orchestrators. |

## How to read a guide

- **Pick your pace up front:** Every guide includes a `30-minute live demo` path for fast evaluations, a `Core practitioner path` for day-to-day modeling trade-offs, and a `Full production deep dive` for teams shipping to production.
- **Read first, run when ready:** Every linked notebook stores committed outputs and charts so you can inspect live results on GitHub before running queries in Google Cloud.
- **Follow the decisions, not just the syntax:** Each stage explains why a notebook comes next and which architectural choice it settles; open the linked notebook or reference guide when you want copy-pasteable SQL.

**Using an AI coding agent?** Point your agent to the packaged Agent Skills under [`skills/`](../skills/bigquery-data-science/SKILL.md) rather than loading these human reading guides.
