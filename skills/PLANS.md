# Agent Skills — Operating Manual & 4-Lens Architecture (`skills/PLANS.md`)

Operating manual for the `bigquery-data-science` Agent Skills bundle: the 4-Lens progressive context-loading architecture, the authoring standard, the change checklists, and the verification audit log. Mirrors the `README.md` + `PLANS.md` + `RESOURCES.md` convention used in `bigquery-ml` and `bigquery-ai`.

## Vision & 4-Lens Progressive Architecture

Package this repository's live-verified BigQuery ML (`bigquery-ml`) and BigQuery AI (`bigquery-ai`) content as zero-dependency Agent Skills usable across Claude Code, Gemini CLI, Cursor, Windsurf, OpenAI Codex, and any MCP client.

To prevent context-window bloat while keeping 100% of syntax tables, empirical gotchas, and end-to-end walkthroughs reachable offline, every skill in `skills/` follows a **4-Lens progressive disclosure hierarchy**:

- **Lens 1 (`SKILL.md`, < 500 lines)**: High-signal entry router, decision tree, 5 Canonical Skill Patterns (Router, Tool Wrapper, Generator, Reviewer, Inversion), and cross-cutting gotchas.
- **Lens 2 (`reference/<bucket>.md`)**: Use-case decision guides (or the cross-domain prerequisite matrix `reference/namespace-matrix.md` in `bigquery-data-science`) with comparison tables, verified empirical gotchas, canonical SQL/BigFrames snippets, and links into Lens 3 and Lens 4. Files exceeding 100 lines open with a `Contents:` table of contents in the first 10 lines.
- **Lens 3 (`syntax/<slug>.md` + `syntax/INDEX.md`, each card < 25 KB)**: Deterministic, per-statement syntax and option cards auto-sliced at `## ` (H2) boundaries from `bigquery-ml/reference/*.md` (93 cards) and `bigquery-ai/reference/*.md` (47 cards) via `bigquery-data-science sync-syntax`. Every card carries a clickable GitHub `Source:` blockquote linking back to its exact heading in the domain reference page.
- **Lens 4 (`narrative/<topic>.md`, 120 walkthroughs)**: Complete, ceremony-stripped markdown walkthroughs extracted from all 69 `bigquery-ml` topic notebooks and 51 `bigquery-ai` topic notebooks via `bigquery-data-science convert-notebook`. Every narrative starts with a clickable GitHub provenance banner linking to the source `.ipynb` and companion `.sql` script.

```mermaid
%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 22, 'rankSpacing': 28}}}%%
flowchart TD
    subgraph L1["Lens 1 — Entry Routers & Guardrails (skills/*/SKILL.md · ~8 KB)"]
        direction TB
        L1_Router["<b>bigquery-data-science/SKILL.md</b> (Umbrella Router)<br/>10 Task Comparisons · 7 Multi-Skill Playbooks"]
        L1_ML["<b>bigquery-ml/SKILL.md</b><br/>Trained Models &amp; Preprocessing"]
        L1_AI["<b>bigquery-ai/SKILL.md</b><br/>Foundation Models, Search &amp; AI.RANK"]
        L1_MLOPS["<b>bigquery-mlops/SKILL.md</b><br/>Orchestration, Registry, Drift &amp; IAM/FinOps"]
        L1_Router --> L1_ML
        L1_Router --> L1_AI
        L1_Router --> L1_MLOPS
    end

    subgraph L2["Lens 2 — Decision Matrices & Playbooks (skills/*/reference/*.md · 21 Guides)"]
        direction LR
        L2_DS["<b>bigquery-data-science/reference/</b> (2)<br/>namespace-matrix.md<br/>cross-skill-playbooks.md"]
        L2_MLAI["<b>bigquery-ml/ (6) &amp; bigquery-ai/ (8)</b><br/>14 Use-Case Decision Guides<br/>Options · Empirical Gotchas · Snippets"]
        L2_OPS["<b>bigquery-mlops/reference/</b> (5)<br/>Orchestration · Registry · Drift<br/>Feature Store · IAM &amp; FinOps"]
        L2_DS ~~~ L2_MLAI ~~~ L2_OPS
    end

    subgraph L34["Lens 3 (Syntax Cards < 25 KB) & Lens 4 (Worked Narratives ~20 KB)"]
        direction LR
        L3["<b>Lens 3 — 140 Per-Statement Syntax Cards</b><br/>93 ML Cards · 47 AI Cards (&lt; 25 KB each)<br/>Auto-sliced at H2 boundaries via sync-syntax"]
        L4["<b>Lens 4 — 120 Worked Walkthroughs</b><br/>69 ML Walkthroughs · 51 AI Walkthroughs<br/>Ceremony-stripped from .ipynb via sync-narratives"]
        L3 --> L4
    end

    L1 --> L2 --> L34

    style L1 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style L2 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6
    style L34 fill:#F8FAFF,stroke:#AECBFA,stroke-width:1.5px,color:#174EA6

    classDef data fill:#E8F0FE,stroke:#4285F4,stroke-width:2px,color:#174EA6
    classDef config fill:#FEF7E0,stroke:#F9AB00,stroke-width:2px,color:#7A5A00
    classDef route fill:#FCE8E6,stroke:#EA4335,stroke-width:2px,color:#A50E0E
    classDef compute fill:#E6F4EA,stroke:#34A853,stroke-width:2px,color:#0D652D
    class L1_Router route
    class L1_ML,L2_DS data
    class L1_AI,L3,L4 compute
    class L1_MLOPS,L2_MLAI,L2_OPS config
```

## Authoring Standard

A skill is a directory under `skills/<name>/` (symlinked into `.agents/skills/<name>` and `.claude/skills/<name>`):

1. **`SKILL.md` (Lens 1)** — YAML frontmatter (`name` <= 64 chars lowercase/digits/hyphens; `description` <= 1024 chars; `metadata.version: "<version>"`) + decision tree + Tool Wrapper & Generator patterns + Reviewer checklist + cross-cutting gotchas + pointers to `reference/*.md` and `syntax/INDEX.md`. Strictly < 500 lines.
2. **`reference/<bucket>.md` (Lens 2)** — One file per use-case bucket, organized by what the practitioner is trying to accomplish. Each carries a single H1 heading, a `Contents:` TOC in the first 10 lines when > 100 lines, an options table, selection guidance, verified empirical gotchas, a canonical snippet, and relative links into `../syntax/<slug>.md` and `../narrative/<topic>.md`.
3. **`syntax/<slug>.md` + `syntax/INDEX.md` (Lens 3)** — Auto-generated from `<domain>/reference/*.md` via `uv run bigquery-data-science sync-syntax`. Never hand-edit `syntax/*.md`; edit the source `<domain>/reference/*.md` page and re-run `sync-syntax`. Every card is verified `< 25,000` bytes.
4. **`narrative/<topic>.md` (Lens 4)** — Auto-generated from `<domain>/{models,functions,workflows,pipelines}/**/*.ipynb` via `uv run bigquery-data-science sync-narratives` (or `convert-notebook`). Strips the HTML tracker header, `def install(*packages):` helper, Colab auth shim, and trailing `## Cleanup` section while prepending a clickable GitHub provenance banner to the source `.ipynb` and `.sql`.
5. **`skill.manifest.json`** — Generated via `uv run bigquery-data-science manifest --all --version <version>` (or stamped alongside all lockstep files via `uv run bigquery-data-science bump-version <version>`).

### Readability, Visual & Compatibility Standards

All skill markdown, domain reference guides, notebooks, and maintainer Python code adhere to four repository-wide standards:

1. **100% Additive & Backward-Compatible**: Existing CLI commands, positional arguments, flags, MCP tool names/schemas, Python exports, and skill paths are never incompatibly altered in `0.x` minor or patch releases. New modes use opt-in flags, and new BigQuery features are appended as new numbered examples.
2. **Simple Code & Simple English**: Python modules use flat control flow, named constants instead of magic literals, and strict `mypy` typing. Prose opens with a plain-English summary (*what it does, when to use it, and what it requires*) and uses scannable tables over dense paragraphs — see the full density budgets, acronym rules, and Before/After examples in [`CONTRIBUTING.md`](../CONTRIBUTING.md#writing-style--plain-english-guide) (*Writing Style & Plain-English Guide*).
3. **Vertical-First Mermaid Diagrams (`flowchart TD`)**: Always open with `%%{init: {'flowchart': {'wrappingWidth': 360, 'nodeSpacing': 24, 'rankSpacing': 28}}}%%` so Mermaid does not wrap node text at its `200px` (`~20`-character) default. Orient the top-level flow vertically (`flowchart TD`), cap horizontal width at $\le 3$ nodes per rank (`direction LR` inside horizontal stage subgraphs with `A ~~~ B ~~~ C` invisible rank links to lock left-to-right order), keep lines $\le 45$ chars with `<br/>`, and quote labels containing special characters (`id["Label (Detail)"]`).
4. **Clean Markdown & Table Compilation**: Every `.md` file and `.ipynb` markdown cell must compile cleanly with balanced code fences, consistent GFM table column counts across every row, no unescaped `|` characters in cells, and 100% verified relative links and `#anchors`.

## Change Types and Checklists

### Semantic Versioning Strategy & Sweep Cadence

This repository, the Python package, and all four agent skills follow a coordinated SemVer structure (`Major.Minor.Patch`):

- **Major (`X.0.0`) — Skills architecture, names & structural contract shifts:**
  - Changes in skills layout, naming, or hierarchy (`skills/`), packaging changes, or removing/incompatibly changing CLI subcommands, MCP tool schemas, or Python library public exports.
- **Minor (`X.Y.0`) — Multi-area monthly sweeps & capability rollouts:**
  - Multi-area updates spanning monthly upstream sweeps: adding new notebooks, workflows, foundation models, options, and synchronized 4-lens skill updates.
- **Patch (`X.Y.Z`) — Targeted single-area updates & fixes:**
  - Targeted single-area updates, isolated bug fixes, typo fixes, or individual notebook adjustments.

When bumping versions across the repository:
1. Run `uv run bigquery-data-science bump-version X.Y.Z` to stamp `pyproject.toml`, `src/bigquery_data_science/__init__.py`, `CITATION.cff`, `plugin.json`, `.claude-plugin/marketplace.json`, `skills/*/SKILL.md`, `skills/*/skill.manifest.json`, and `tests/test_packaging.py` in lockstep.
2. Add the `## [X.Y.Z] - YYYY-MM-DD` release section to `CHANGELOG.md`.
3. Verify parity with `uv run bigquery-data-science bump-version --check` and re-lock dependencies with `UV_NO_CONFIG=1 uv lock`.

#### Adding or updating a model, function, or workflow
- [ ] Follow the [Writing Style & Plain-English Guide](../CONTRIBUTING.md#writing-style--plain-english-guide) (plain-English openings, per-layer density budgets, spelled-out acronyms, and zero exclamation marks in prose).
- [ ] Update the ground-truth notebook/SQL and `<domain>/reference/*.md` in `bigquery-ml/` or `bigquery-ai/`.
- [ ] Update the corresponding Lens 2 decision guide in `skills/<domain>/reference/<bucket>.md` (and `skills/bigquery-data-science/reference/namespace-matrix.md` if adding a new symbol).
- [ ] Run `uv run bigquery-data-science sync-syntax` to regenerate Lens 3 syntax cards and `syntax/INDEX.md`.
- [ ] Run `uv run bigquery-data-science sync-narratives` to regenerate Lens 4 narrative markdown files.
- [ ] Run `uv run bigquery-data-science sanitize-notebooks --check` to verify zero hardcoded GCP project IDs or local credentials in committed notebooks.
- [ ] Run `uv run bigquery-data-science manifest --all --version <version>` to refresh `skill.manifest.json`.
- [ ] Run `uv run bigquery-data-science check-counts` to verify dynamic count, workflow-index, and visual asset parity.
- [ ] Run `uv run bigquery-data-science sweep` and confirm all verification stages exit `0`.

#### Adopting or retiring a pinned model version (Monthly Model-Currency & API Behavior Check)
- [ ] On every monthly audit, probe live BigQuery endpoints and upstream Vertex AI / BigQuery reference pages to verify the four `preferred_defaults` tiers in `skills/pinned-models.json`:
  - `flash`: `"gemini-3.8-flash"` (default explicit Flash endpoint)
  - `pro`: `"gemini-4-argon"` (default frontier/reasoning endpoint)
  - `flash_lite`: `"gemini-3.5-flash-lite"` (unpinned service default, verified via `full_response.modelVersion`)
  - `embedding`: `"gemini-embedding-2"` (unified text + image + PDF multimodal embedding default, 3,072 default dims; `outputDimensionality: 768` on `CREATE MODEL`, `AI.GENERATE_EMBEDDING`, and `ML.GENERATE_EMBEDDING`; `task_type` and `title` rejected on `AI.EMBED` / `AI.SIMILARITY`)
  - `TimesFM`: `"TimesFM 2.5"` (default) and `"TimesFM 3.0"` (Preview multivariate/covariate forecasting)
- [ ] Update `skills/pinned-models.json` (`*`, `bigquery-ml`, `bigquery-ai`, `preferred_defaults`, and `legacy_models`); move superseded GA/Preview endpoints (`gemini-2.5-flash`, `gemini-2.5-pro`, `gemini-2.5-flash-lite`, `gemini-3.5-flash`, `gemini-3.1-pro-preview`, `text-embedding-005`, `text-embedding-004`, `gemini-embedding-001`, `text-multilingual-embedding-002`) into `legacy_models`, and remove any retired (`404`) endpoints (`gemini-2.0-flash`, `gemini-3.1-flash-lite-preview`).
- [ ] Audit `bigframes` client-side endpoint allowlists (`_GEMINI_ENDPOINTS`, `_TEXT_EMBEDDING_ENDPOINTS`) against `bigframes.bigquery.ai.*` (`bbq.ai.*`) SQL wrappers so notebooks route through `bbq.ai.*` or `session.read_gbq_query()` whenever `bigframes.ml.llm.*` lags behind BigQuery's live SQL endpoints.
- [ ] Run `uv run bigquery-data-science check-pinned-models bigquery-ml` and `uv run bigquery-data-science check-pinned-models bigquery-ai` to confirm zero `legacy_models` appear outside explicit model-comparison/contrast contexts.

#### Maintainer tooling change (`src/bigquery_data_science/`)
- [ ] Update the module under `src/bigquery_data_science/`.
- [ ] Prove every new check fails on a broken fixture in `tests/` before trusting a green pass.
- [ ] Run the full verification gate:
  ```bash
  uv run ruff check src tests
  uv run mypy src
  uv run pytest -q
  uv run bigquery-data-science sweep
  python3 architectures/headers/sync_headers.py --check
  ./scripts/check_install.sh
  ```

## Audit Log

- **2026-07-29** — Phase 1 kickoff: built notebook-to-narrative extraction (`convert_notebook.py`), skill validator (`validate.py`), and manifest generator (`manifest.py`).
- **2026-09-04** — Added `check-reference` (1:1 `RESOURCES.md` <-> `reference/*.md` coverage and heading-depth enforcement), `check-narratives` (regenerate-and-diff against `source_project` notebooks), and GitHub-verified `#anchor` resolution in `check-links` via `markdown_anchors.py`.
- **2026-09-11** — Added point-in-time feature retrieval (`ML.FEATURES_AT_TIME`, `ML.ENTITY_FEATURES_AT_TIME`), `narrative_sources` collision disambiguation (`feature_store.md` vs `feature_store_workflow.md`), SQL image preprocessing (`ML.DECODE_IMAGE`, `ML.RESIZE_IMAGE`, `ML.CONVERT_COLOR_SPACE`, `ML.CONVERT_IMAGE_TYPE`), and the 5 pre-trained Cloud AI service models (`ML.PROCESS_DOCUMENT`, `ML.TRANSLATE`, `ML.UNDERSTAND_TEXT`, `ML.ANNOTATE_IMAGE`, `ML.TRANSCRIBE`).
- **2026-10-09** — Added `check-pinned-models` (`skills/pinned-models.json`), lazy `nbformat` imports so CLI and MCP commands run with zero third-party dependencies, and the single-command `sweep` gate.
- **2026-10-19** — Consolidated standalone `statmike/bigquery-data-science` v0.7.0 release: unified 1:1 naming (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`), added `skills/bigquery-data-science/reference/namespace-matrix.md`, added Lens 3 H2-sliced syntax cards (`sync-syntax`, 93 cards in `bigquery-ml/syntax/` and 44 cards in `bigquery-ai/syntax/`, all < 25 KB), expanded Lens 4 to all 104 topic notebooks (`61` in `bigquery-ml/narrative/` + `43` in `bigquery-ai/narrative/`) with clickable GitHub `.ipynb`/`.sql` provenance banners, and shipped the zero-dependency CLI (`list`, `path`, `install`, `kernel`, `lookup`, `search`, `triage`, `sweep`) and stdio MCP server (`triage_bigquery_task`, `lookup_bigquery_syntax`, `search_bigquery_gotchas`, `get_bigquery_walkthrough`).
- **2026-11-02 (`v0.11.0`)** — November 2026 release-notes sweep and repository-wide model-currency modernization across all 4 skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`, `bigquery-mlops`): promoted `AI.COUNT_TOKENS`, `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.EMBED`, and `AI.SIMILARITY` from Preview to GA; added `AI.CHUNK_DOCUMENT` (`aichunk_document.md` + `ai_chunk_document.md`) and `AI.TRANSLATE` (`aitranslate.md` + `ai_translate.md`) across Lens 1–4 (`137 → 139` syntax cards [`93` ML + `46` AI], `104 → 106` worked narratives [`61` ML + `45` AI]); revived `document_rag` (`14/14` AI workflows live) and upgraded `log_analysis`, `content_analysis`, `content_moderation`, and `document_intelligence` with typed `AI.AGG` `output_schema`; added `preferred_defaults` (`flash`: `gemini-3.8-flash`, `pro`: `gemini-4-argon`, `flash_lite`: `gemini-3.5-flash-lite`, `embedding`: `gemini-embedding-2`) and `legacy_models` enforcement to `skills/pinned-models.json` and `pinned_models.py` (with `review_sql` warning on `gemini-embedding-2` + `task_type`/`title`), re-executing 29 notebooks (`0` errors) and updating 19 `.sql` companions + 2 static notebooks; registered `"nmt"` and `"translation-llm"` in `skills/pinned-models.json`; and recorded `ML.METRICS` `(QUERY)` `80038528` resolution, VPC-SC `ObjectRef` limitation, Dataform `preserveGovernanceControls` GA, TabFM `2026-11-17` billing date, GoogleSQL reusable column aliases, and `bigframes` `2.51.0` wrapper parity (`bbq.ai.predict`, `bbq.ai.evaluate`, `bbq.ai.embed`, `bbq.ai.similarity`).
- **2026-11-13 (`v0.12.0`)** — Mid-November 2026 release-notes sweep across all 4 skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`, `bigquery-mlops`): updated `AI.PARSE_DOCUMENT` from retired TVF to GA scalar function (`2026-11-02`, `-> JSON` with `layout-v1` reading-order blocks and `raw-docai` layout tree chaining `parsed_document` into `AI.CHUNK_DOCUMENT` — all `31/31` functions in `bigquery-ai/functions/` are now active and live); added `gemini-4-hydrogen` (`2026-11-12` GA) and `gemini-4-carbon` (`2026-11-10` GA) to `skills/pinned-models.json`, `catalog.py`, and `bigquery-ai` Lens 1–4 (`ai_generate`, `ai_count_tokens`); updated `review_sql` in `catalog.py` to replace `RETIRED_FUNCTION` with `LEGACY_PARSE_DOCUMENT_TVF` (`ERROR` only on legacy `FROM AI.PARSE_DOCUMENT(TABLE ..., endpoint => ...)` TVF syntax), add `PARSE_DOCUMENT_CHUNK_SCHEMA` (`WARNING` when chaining `AI.PARSE_DOCUMENT` into `AI.CHUNK_DOCUMENT` without `'raw-docai'`), and add `GEMINI_4_THINKING_BUDGET` (`WARNING` when `thinking_budget` or `thinking_level` `'MINIMAL'`/`'XHIGH'` is paired with `gemini-4-argon`, `gemini-4-carbon`, or `gemini-4-hydrogen`); documented Custom Organization Policies for BQML models (`2026-11-06` Preview), Dataform/Pipelines max concurrent tasks/actions (`2026-11-09` GA), and automatic table-level lineage in Knowledge Catalog / Dataplex (`2026-11-12` GA) in `bigquery-mlops`; and verified `bigframes` `2.53.0` + 8 renamed external Google Cloud documentation URLs (`0` HTTP 404s).
- **2026-11-14 (`v0.13.0`)** — Added 9th orchestration pipeline (`bigquery_pipelines` in `bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb` + `skills/bigquery-ml/narrative/bigquery_pipelines.md`, `8 → 9` pipelines) with bidirectional `dataform` vs `bigquery_pipelines` side-by-side comparison across `bigquery-ml` and `bigquery-mlops`; deepened `workflows/causal_effect/causal_effect.ipynb` (`skills/bigquery-ml/narrative/causal_effect.md`) with a 4-estimator comparison (`naive diff-in-means` vs `DiD` vs `synthetic_control` vs `AI.CAUSAL_EFFECT`), point-wise vs cumulative SE scaling math, and `365.25` season-length decision rules; added 15th `bigquery-ai` workflow (`claims_adjustment` in `bigquery-ai/workflows/claims_adjustment/claims_adjustment.ipynb` + `skills/bigquery-ai/narrative/claims_adjustment.md` + 24-photo `bigquery-ai/data/claims/` synthetic dataset, `14 → 15` AI workflows, `32 → 33` total workflows, `106 → 108` Lens 4 narratives [`62` ML + `46` AI], `109 → 112` total `.ipynb`); and added `ruff format --check src tests` to `.pre-commit-config.yaml`.
- **2026-12-05 (`v0.14.0`)** — December 2026 release-notes sweep across all 4 skills (folding in the `v0.13.1` transitive optional-dependency security floors with `0` CVEs across `uv.lock`): added 32nd BigQuery AI function **`AI.RANK`** (GA `2026-11-17`, `bigquery-ai/functions/ai_rank/` + `airank.md` + `ai_rank.md`), added GA `AI.SEARCH(..., rerank => TRUE)` and Preview `CREATE AI INDEX ... (AUTO COLUMNS)` to `ai_search`, added Preview `embeddinggemma-2` (`8,192`-token context, `task_type` rejection) to `ai_embed` and promoted `embeddinggemma-300m`, `AI.IF`/`AI.CLASSIFY` `optimization_mode` (including multi-label `MINIMIZE_COST` + `cost_optimization_stats`), `ML.TREND`, `ML.SEASONALITY`, `ML.DETECT_CHANGE_POINTS`, and `ML.CORRELATION` to **GA**; re-benchmarked **TabFM 1.1** (`2026-11-23`: `80k` rows, `128` features, `~1-2s`, bit-identical, active `2026-11-17` token billing with `4x` ensemble in `gen_ai_stats`); added GA **`gemini-4-neon`** (`2026-11-19`), `AI.AGG` `NOT NULL OPTIONS(description=...)`, single-table `AI.DETECT_ANOMALIES` (`target_last_n_points` / `target_start_timestamp`) + full/rolling `STDDEV_POP` (`win_cnt = 7`) flatline quarantine, and `TimesFM 3.0` `context_window` auto-sizing vs truncation cost sizing (token pricing as early as `2026-12-01`) + `ML.METRICS` multivariate backtesting; upgraded 3 flagship workflows (`time_series_intelligence`, `document_rag`, `catalog_search`) and built the NEW 16th AI workflow **`enterprise_search_rerank`** (`33 → 34` total workflows, `139 → 140` syntax cards [`93` ML + `47` AI], `108 → 110` Lens 4 narratives [`62` ML + `48` AI], `112 → 114` total `.ipynb`, `89 → 90` `.sql` scripts); authored the NEW 5th `bigquery-mlops` Lens 2 guide **`skills/bigquery-mlops/reference/governance-iam-and-finops.md`** (`20 → 21` Lens 2 guides) documenting live-probed Authorized View `bigquery.connections.use` denial, connection-scoped IAM lockdown, `gen_ai_stats`, daily GenAI token quotas, Custom Org Policies, Iceberg RLS/CLS GA, and `disable_on_demand_billing` / reservation guardrails; and added `gemini-4-neon`, `EMBEDDINGGEMMA_2_TASK_TYPE`, `AI_RANK_PREREQ`/`CONNECTION_ID`/`RESERVED_COLUMN`, `AI_INDEX_MUTUAL_EXCLUSIVITY`, and FinOps/IAM triage routing to `catalog.py` (`63` passing tests).
- **2026-12-08 (`v0.14.1`)** — Mid-cycle enhancement release across all 4 skills (`34 → 40` total workflows [`23` ML + `17` AI], `110 → 116` Lens 4 narratives [`67` ML + `49` AI], `114 → 120` total `.ipynb`, `6/6` Multi-Skill Composition Playbooks live-verified): verified live `TabFM 1.1` `model => 'TabFM 1.1' | 'TabFM 1.0'` and `n_ensembles => 1..32` controls (`ai_predict`, `ai_evaluate`, `skills/pinned-models.json`); built and live-executed 6 new workflows (`rare_fraud_detection`, `two_stage_fraud_cascade`, `probability_calibration`, `teacher_student_distillation`, `mlops_monitoring_finops`, `unstructured_feature_store` proving the `ARRAY<FLOAT64>` + `ignore_feature_nulls => TRUE` silent `[]` wipe and two-table `LEFT JOIN` fix) and refined 3 existing workflows (`anomaly_fraud_detection` Step 4 Bayes recalibration, `tabular_prediction` controlled inline BQML head-to-head + `n_ensembles`, `claims_adjustment` Step 6 `gen_ai_stats` audit); added `bigquery-ml/workflows/README.md`, automated count/index/visual parity checks (`bigquery-data-science check-counts` in Stage 7 of `sweep` and `scripts/check_install.sh`), 5 static `review-sql` rules + triage routers/aliases in `catalog.py`, RC-tag parity in `.github/workflows/release.yml`, and the permanent 3-layer Writing Style Guide (`CONTRIBUTING.md#writing-style--plain-english-guide`, root `AGENTS.md`/`CLAUDE.md`, and 3 automated prose guardrails in `markdown_check.py`) with human-first plain-English tightening across READMEs, skills, and 9 notebooks (`83` passing tests).
- **2026-12-16 (pre-release `feat/v0.15.0-forecasting-enhancements`, held at `0.14.1`)** — Added two paired rolling-origin forecasting backtesting workflows (`bigquery-ai/workflows/timesfm_backtesting/` and `bigquery-ml/workflows/arima_backtesting/` on an identical 8-store retail demand panel; `40 → 42` total workflows [`24` ML + `18` AI], `116 → 118` Lens 4 narratives [`68` ML + `50` AI], `120 → 122` total `.ipynb`) plus `src/bigquery_data_science/forecasting_review.py` (`TIMESFM_UNPINNED_MODEL`, `AI_EVALUATE_STATUS_EMPTY_STRING`, `AI_EVALUATE_UNSUPPORTED_COVARIATES`, backtesting triage routing, and 8 walkthrough aliases). Synchronized bidirectional notebook links across 8 notebooks, Lens 1–3 guidance across all 4 skills (single-query composite `id_cols => ['series_id', 'fold_id']` for `TimesFM 2.5`/`3.0`, live `TimesFM-3.0` `gen_ai_stats` metering, composite `['series_id', 'fold_key']` `~4.2x` speedup and overlapping US holiday diagnostics for `ARIMA_PLUS`/`ARIMA_PLUS_XREG`, and pure-SQL FVA/horizon-decay/bias views + scale-aware OOF interval calibration in `bigquery-mlops`), hub READMEs, package metadata, and visual assets.
- **2026-12-16 (pre-release `feat/v0.15.0-forecasting-enhancements`, held at `0.14.1` — Forecasting Expansion)** — Added two more live-executed forecasting workflows (`bigquery-ai/workflows/cold_start_forecasting/` and `bigquery-ml/workflows/temporal_and_share_forecasting/`; `42 → 44` total workflows [`25` ML + `19` AI], `118 → 120` Lens 4 narratives [`69` ML + `51` AI], `122 → 124` total `.ipynb`), added **Playbook 7 — Enterprise Forecasting, Rolling-Origin Backtesting & Regime Routing** (`6 → 7` Multi-Skill Playbooks in `cross-skill-playbooks.md`), and expanded `forecasting_review.py` + `catalog.py` with 11 additional walkthrough aliases (`19` total) and dedicated cold-start/SBC and temporal/share triage routers. Synchronized bidirectional links across 10 notebooks, Lens 1–3 reference pages and skill guides across all 4 skills, hub READMEs, package metadata, and PNG architecture/social visuals.
