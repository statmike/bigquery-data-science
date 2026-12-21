# Changelog

All notable changes to `bigquery-data-science` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.15.1] - 2026-12-21

*Full BigQuery forecasting completeness pass across both `bigquery-ai/` and `bigquery-ml/` — adding live-verified missing-data (`NULL`) handling, past vs. externally forecasted covariate mechanics, explicit `GAP_FILL` custom SQL data preparation, a unified 7-surface comparison matrix, and live-verified `TimesFM 3.0` expanded limits (`horizon [1, 10000]`, integer `context_window [64, 14336]`, `target_last_n_points [1, 10000]`).*

### Added
- **Live-Verified `NULL`, Covariate & `GAP_FILL` Coverage Across All 4 Core Forecasting Function & Model Notebooks (`.ipynb` + `.sql`):**
  - **`bigquery-ai/functions/ai_forecast/`** (`Section 11`, `Section 12`, `Examples 9–10`): Live stateless verification on `TimesFM 2.5` and `TimesFM 3.0` proving interior `NULL`s/omitted rows match linear interpolation, leading `NULL`s match backward flat-fill, trailing `NULL`s match forward flat-fill (`-65.3` / `-64.3` Day-1 distortion), duplicate timestamps average (`AVG`), `NULL` timestamps drop silently, `output_historical_time_series => TRUE` still echoes raw `NULL`s, and trailing `future_covariate_cols` `NULL`s silently truncate both `horizon` and `forecast_end_timestamp`. Adds a 5-row business-semantics custom SQL prep guide using BigQuery `GAP_FILL` (`'null'` + `COALESCE`, `'locf'`, `'linear'`), proves `past_covariate_cols` origin-shift / horizon-`0` guards and `0.000000` parity with joint `target_cols`, and benchmarks a two-stage externally forecasted weather covariate in `future_covariate_cols` (`-22.1%` mean `80%` interval narrowing, requiring historical forecast-vintage backtesting and out-of-fold residual calibration).
  - **`bigquery-ai/functions/ai_detect_anomalies/`** (`Section 8`, `Example 6`): Live proof that trailing history `NULL`s flat-fill and trigger false anomalies (`7` on `2.5`, `1` on `3.0`), while `NULL` or omitted target rows are silently dropped (shrinking `target_last_n_points => 7` to `4` rows) and an all-`NULL` target series vanishes (`0` rows, `0` errors), paired with a combined missingness, flatline, and `GAP_FILL` audit.
  - **`bigquery-ai/functions/ai_evaluate/`** (`Section 4b`, `Example 4b`): Live proof that trailing history `NULL`s inflate Mean Absolute Error (`12.9x` on `2.5`, `16.5x` on `3.0`), while `NULL` or omitted actuals are silently excluded from metrics (matching hand-dropped actuals to 4 decimals) and an all-`NULL` actuals series vanishes (`0` rows).
  - **`bigquery-ml/models/arima_plus_xreg/`** (`Step 12`, `Example 12`): Live proof on multi-series `arima_xreg_multi` that `NULL` numeric future regressors (`153.3135 → 415.8676`) and omitted future date rows (`431.2500`, every regressor imputed) silently fall back to model-wide `TRAIN` means (`ML.FEATURE_INFO`, not per-series means) with zero warning and unchanged `90%` prediction-interval width (`224.0553`), documents categorical `0.0` reference-level fallback and edge-target trimming, and contrasts `ARIMA_PLUS_XREG` against `TimesFM 3.0`'s native `past_covariate_cols`.
- **Unified 7-Surface Missing-Data & Covariate Matrix (`guides/forecasting.md` & Multi-Skill Playbook 7):**
  - Added a cross-hub comparison table covering `AI.FORECAST`, `AI.DETECT_ANOMALIES`, `AI.EVALUATE`, `ARIMA_PLUS` (`& AI.CAUSAL_EFFECT`), `ARIMA_PLUS_XREG`, `ML.TREND`/`ML.SEASONALITY`/`ML.DETECT_CHANGE_POINTS`, and tabular `LAG`/`LEAD` regression alongside a 5-row `GAP_FILL` custom SQL preparation guide and verified official Google Cloud documentation links.

### Changed
- **Live-Verified `TimesFM 3.0` Expanded Limits & Active Billing Currency:**
  - Updated `TimesFM 3.0` limits verified live against BigQuery (`horizon` `[1, 10000]`, any integer `context_window` in `[64, 14336]` billing exact historical length up to `14,336` when omitted via `gen_ai_stats`, `target_last_n_points` `[1, 10000]`, and `forecast_end_timestamp` on multivariate `AI.FORECAST`) across the forecasting notebooks, `.sql` companions, Lens 3 reference sources (`bigquery-ai/reference/predictive-ai.md`, `bigquery-ml/reference/create-model-model-types.md`), `bigquery-ai/README.md`, and all 4 bundled Agent Skills (`bigquery-ai`, `bigquery-ml`, `bigquery-mlops`, `bigquery-data-science`).
- **Refreshed Covariate Mental Model, Markdown-Only Workflow Callouts & 4-Lens Skill Sync:**
  - Refreshed Section 9 of `ai_forecast.ipynb` with a 3-category driver table and 2-row unified-table `NULL` contract; added markdown-only (`0` code/output diff) callouts to `timesfm_backtesting`, `temporal_and_share_forecasting`, `arima_plus`, `regression_based_forecasting`, and `time_series_intelligence`; synchronized all 4 skills (`140` syntax cards all `< 25 KB`, `120` narratives, and `4` manifests).

## [0.15.0] - 2026-12-16

*Enterprise forecasting expansion and human-first practitioner guides — adding 4 live-executed SQL-native forecasting workflows (reaching 44 workflows, 124 notebooks, and 120 worked narratives), Multi-Skill Playbook 7, modular static forecasting `review-sql` guardrails (`forecasting_review.py`), 6 cross-hub human Practitioner Guides (`guides/`), and permanent notebook-Mermaid and guide-link CI guardrails.*

### Added
- **4 New Live-Executed Forecasting Workflows (`40 → 44` total workflows; `124` notebooks; `120` worked narratives):**
  - **`bigquery-ai/workflows/timesfm_backtesting/`** (18th `bigquery-ai` workflow): Multi-fold rolling-origin backtesting for `AI.FORECAST` (`TimesFM 2.5` & covariate-aware `TimesFM 3.0`) on an 8-store × 420-day daily demand panel (`4` anchored-from-end folds, expanding vs. sliding windows, `gap = 3` reporting-lag embargo) — evaluating all series and origins in one SQL query via composite `id_cols`, quantifying past-covariate leakage, auditing live `gen_ai_stats` token cost, scoring Forecast Value Added (`FVA`) and horizon decay via reusable S&OP views (`6.48%` `WAPE`, `+5.69` `FVA` points over Seasonal Naive), calibrating `80%` prediction intervals via out-of-fold empirical residuals on an untouched holdout fold, and generating a separate `100%`-history production forecast + typed `AI.AGG` brief (`gemini-3.8-flash`).
  - **`bigquery-ml/workflows/arima_backtesting/`** (24th `bigquery-ml` workflow): Paired rolling-origin backtesting for `ARIMA_PLUS` and `ARIMA_PLUS_XREG` on the identical 8-store × 420-day panel (`7.48%` `WAPE`, `+4.69` `FVA` points) — proving the BigQuery ML `trained_horizon = gap + H` embargo rule, composite-ID training speedup (`4.19x` faster, zero leakage), cross-fold `ML.ARIMA_EVALUATE` / `ML.ARIMA_COEFFICIENTS` stability, `ML.EXPLAIN_FORECAST` decomposition, scale-aware out-of-fold interval calibration (`-14.2%` Winkler score), and a separate `100%`-history final model.
  - **`bigquery-ai/workflows/cold_start_forecasting/`** (19th `bigquery-ai` workflow): End-to-end demand-regime classification and new-product launch forecasting on a 24-SKU retail catalog — reusable ~20-line SQL Syntetos-Boylan Classification (`ADI` / `CV²`) + flatline/cold-start routing query, `AI.EMBED` (`embeddinggemma-300m`) + `VECTOR_SEARCH` top-3 mature donor retrieval, and a 4-way launch benchmark over held-out launch days `8–28` cutting `TimesFM 3.0` `WAPE` from `161.50%` raw 7-day history to `6.15%` (`5.08%` with SQL Empirical-Bayes scaling).
  - **`bigquery-ml/workflows/temporal_and_share_forecasting/`** (25th `bigquery-ml` workflow): Three pure-SQL enterprise forecasting patterns with zero external forecasting libraries — deterministic weather/calendar regressors (`HDD`, `CDD`, holiday ramps, Fourier harmonics: `ARIMA_PLUS_XREG` cuts `WAPE` from `7.66%` to `1.66%`), closed-form Temporal Hierarchies for Forecasting (`THieF`: Daily ↔ Weekly ↔ 4-Week structural `WLS` eliminating sum discrepancies down to `3.64e-11` / `7.28e-12` MWh), and Centered Log-Ratio (`CLR`) + SQL softmax closure for 4-channel market shares guaranteeing exact `100.000%` daily sums and strict `(0, 100)` bounds.
- **Multi-Skill Playbook 7 & Modular Forecasting Review Tooling (`src/bigquery_data_science/forecasting_review.py`):**
  - Added **Playbook 7 — Enterprise Forecasting, Rolling-Origin Backtesting & Regime Routing** to `skills/bigquery-data-science/reference/cross-skill-playbooks.md` (`6 → 7` playbooks; Unified 44-Workflow Index) and synchronized all 4 Agent Skills, Lens 3 syntax cards (`140`), Lens 4 narratives (`120`: `69` ML + `51` AI), and architecture/social visuals (`readme_architecture.png`, `social_card.png`).
  - Added pure-stdlib `src/bigquery_data_science/forecasting_review.py` implementing 3 static `review-sql` forecasting guardrails (`TIMESFM_UNPINNED_MODEL`, `AI_EVALUATE_STATUS_EMPTY_STRING`, `AI_EVALUATE_UNSUPPORTED_COVARIATES`), multi-skill forecasting/regime triage routing, and 19 forecasting walkthrough aliases in `catalog.py`.
- **Human-First Practitioner Guides (`guides/`) & README Human Navigation:**
  - Added top-level **`guides/`** (excluded from the PyPI wheel and sdist — `+0` wheel bytes) containing [`guides/README.md`](guides/README.md) and **6 cross-hub practitioner guides** (`forecasting.md`, `fraud-and-risk.md`, `search-rag-and-documents.md`, `customer-growth-and-causal.md`, `tabular-ml-and-foundation-models.md`, `mlops-and-governance.md`) covering all `44` workflows and `9` pipelines in a consistent 4-part layout (`Who this is for`, 3-tier `Pick your pace`, vertical Mermaid learning path, and ordered stages with `Approach` [`BigQuery AI` / `BigQuery ML` / `BigQuery ML + AI`] and notebook-grounded `Models & Functions` tables).
  - Added a `### Human Navigation: Practitioner Guides & Domain Hubs` entry section right above the 7-Stage Navigator in root `README.md`, linked `AGENTS.md`, aligned the local verification snippet, and added cross-links across `bigquery-ml/` and `bigquery-ai/` READMEs.
- **Permanent Notebook-Mermaid & Guide-Link CI Guardrails:**
  - Extended `src/bigquery_data_science/tooling/markdown_check.py` to reject raw fenced ```` ```mermaid ```` blocks inside `.ipynb` markdown cells (where GitHub and Colab render raw text and stretch viewports) while continuing to validate vertical `flowchart TD` Mermaid in `.md` files, and enforced zero prose exclamation marks across `guides/*.md`.
  - Extended `src/bigquery_data_science/tooling/link_policy.py` and Stage 5 of `bigquery-data-science sweep` (`cli.py`) to validate every relative link and `#anchor` in `guides/*.md` while keeping `README_ALLOWED_PREFIX` backward-compatible (`88` passing tests).

### Fixed
- **GitHub `.ipynb` Preview Rendering:** Replaced or removed all 5 raw fenced ```` ```mermaid ```` blocks inside `.ipynb` markdown cells (`cold_start_forecasting`, `temporal_and_share_forecasting`, `timesfm_backtesting`, `arima_backtesting`, `claims_adjustment`) with native Markdown tables (zero code-cell or output changes) and re-synced Lens 4 narratives.
- **Header Audit Directory Filter (`architectures/headers/sync_headers.py`):** Replaced substring `'/temp' in root` skip logic with exact path-component `SKIP_DIRS` matching so `temporal_and_share_forecasting/` is audited properly (`146` audited files, `0` drift), and added `'guides'` to `EXCLUDE`.

## [0.14.1] - 2026-12-08

*Mid-cycle expansion adding TabFM 1.1 version pinning and ensemble controls, 6 live-executed end-to-end workflows (completing live proof across all 6 Multi-Skill Composition Playbooks and reaching 40 workflows, 120 notebooks, and 116 worked narratives), automated count/index/visual parity checks (`check-counts`), a categorized `bigquery-ml/workflows/README.md` index, and a permanent human-first writing style guide with automated prose guardrails.*

### Added
- **6 New Live-Executed End-to-End Workflows (`34 → 40` total workflows; `6/6` Multi-Skill Playbooks live-verified):**
  - **`bigquery-ai/workflows/rare_fraud_detection/`** (17th `bigquery-ai` workflow): Rare-event fraud scoring (`0.01%–0.025%` out-of-time base rate) with `AI.PREDICT` (`TabFM 1.1`), `AI.EVALUATE`, and `AI.KEY_DRIVERS` — contrasting naive sampling against stratified context windows, inline SQL Bayes prior-odds recalibration (cutting out-of-time Brier score `196x`), `LOG1P` tail conditioning, a live `n_ensembles` (`1, 2, 4, 8`) vs. `gen_ai_stats` token-cost sweep, and counterfactual reason codes.
  - **`bigquery-ml/workflows/two_stage_fraud_cascade/`** (19th `bigquery-ml` workflow): Cross-domain hybrid cascade on chronological out-of-time `ulb_fraud_detection` splits (`56,962` rows, `75` frauds) pairing a fast Stage-1 `BOOSTED_TREE_CLASSIFIER` + Bayes recalibration (`98%` of traffic cleared at `$0.00` AI tokens) with Stage-2 `AI.PREDICT(..., model => 'TabFM 1.1', n_ensembles => 4)` grey-zone re-ranking on the top `2%` (`1,139` rows) — reaching `0.7899` Precision-Recall AUC and `0.000431` Brier score while cutting live `gen_ai_stats` token spend `25.6x` (`49.7x` projected at `10M` rows) and scoring `4.5x` faster.
  - **`bigquery-ml/workflows/probability_calibration/`** (20th `bigquery-ml` workflow): Strict chronological `Train`/`Cal`/`Test` probability calibration workflow comparing raw `auto_class_weights = TRUE` scores (`5.8x` probability inflation) against zero-fit inline SQL Bayes inversion (`Brier -27.0%`) and held-out native BigQuery ML Platt scaling (`LOGISTIC_REG` on calibration-split logits: `Brier -46.5%`, `log_loss -63.8%`, `10`-bin Expected Calibration Error `25.8x` lower), proving Bayes cost-optimal thresholds lose money on raw scores (`$13,153.32` vs. `$7,729.26` no-review) while Platt scaling cuts total loss `-48.1%` (`$4,012.45`).
  - **`bigquery-ml/workflows/teacher_student_distillation/`** (21st `bigquery-ml` workflow, Playbook 2 live proof): Zero-shot `AI.CLASSIFY` (`gemini-3.8-flash`) bootstraps `550` training labels on deduplicated `bbc_news.fulltext` for `$0.2494` (`0.9978` gold accuracy), distilling strictly on teacher labels into Student A (`ML.TF_IDF` + `LOGISTIC_REG`, `l2_reg = 0.001`, `0.9644` accuracy, `2.33s`) and Student B (`embeddinggemma-300m` + `LOGISTIC_REG`, `0.9733` accuracy, `4.22s`) at `0` billed AI serving tokens (`$458.26 → $0.26` per `1M` rows, `1,734x`–`1,769x` cheaper).
  - **`bigquery-ml/workflows/mlops_monitoring_finops/`** (22nd `bigquery-ml` workflow, Playbook 5 live proof): Model-free production monitoring on logged inference tables with `0` `MODEL` objects in `bq_ml` — proving `1` corrupted outlier (`0.06%`) triggers a `4.0x` numeric Jensen-Shannon divergence jump stabilized by fixed-bin `ML.BUCKETIZE`, scoring delayed labels via `ML.METRICS` (`BOOL` vs. `STRING` parity), and auditing typed `AI.AGG` triage spend in `gen_ai_stats` (`gemini-3.8-flash` `$5.34`/1k runs vs. `gemini-4-neon` `$55.93`/1k runs, `10.5x` thinking-token difference).
  - **`bigquery-ml/workflows/unstructured_feature_store/`** (23rd `bigquery-ml` workflow, Playbook 1 live proof): Combines `AI.EMBED` (`embeddinggemma-300m`) vectors and `AI.GENERATE` (`gemini-3.8-flash`) escalation signals with sparse tabular telemetry — proving live that `ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` silently overwrites `85.1%` (`1,002 / 1,177`) of `ARRAY<FLOAT64>` embeddings with `[]` on a unified sparse table, solving it cleanly with two separate feature tables + `LEFT JOIN` (`0` wipes, all `223` cold-start accounts preserved), demonstrating a 4-arm leakage ablation (`0.8318` ROC-AUC / `0.7498` Precision-Recall AUC honest vs. leaky production collapse to `0.4626` F1), and verifying `0.0` `ML.FEATURES_AT_TIME` serving skew.
- **Automated Count, Workflow-Index & Visual Parity Gate (`bigquery-data-science check-counts`):**
  - Added pure-stdlib `src/bigquery_data_science/tooling/count_parity.py` (`bigquery-data-science check-counts [--json]`), wired into Stage 7 of `bigquery-data-science sweep`, `.pre-commit-config.yaml`, CI, and `scripts/check_install.sh`. Dynamically computes filesystem ground truth (zero hardcoded counts), verifies lockstep counts across 17 active doc/metadata/skill/SVG/HTML surfaces, asserts every workflow folder is indexed across all 5 hubs (including both `workflows/README.md` files), and checks exact PNG dimensions (`1280×504` and `1280×640`).
- **Categorized BigQuery ML Workflow Index (`bigquery-ml/workflows/README.md`):**
  - Added `bigquery-ml/workflows/README.md` mirroring `bigquery-ai/workflows/README.md` (grouping all 23 ML workflows into 5 categories with cross-domain callouts, runtime notes, and authoring conventions), linked from `README.md`, `bigquery-ml/README.md`, and `bigquery-ml/PLANS.md`, and enforced by `check-counts`.
- **Permanent Writing Style Guide & Automated Prose Guardrails:**
  - Added `## Writing Style & Plain-English Guide` to `CONTRIBUTING.md`, created always-loaded root `AGENTS.md` and `CLAUDE.md` contracts (excluded from `sync_headers.py` and package builds), and added 3 automated prose guardrails to `src/bigquery_data_science/tooling/markdown_check.py` (blocking internal build-phase/editorial-history leaks, prose exclamation marks in reader-facing docs/workflows, and >85-visible-word rows in `workflows/README.md`).
- **New `review-sql` Guardrails & Triage Routing (`src/bigquery_data_science/catalog.py`):**
  - Added 5 static `review-sql` rules (`TABFM_1_0_ENSEMBLES`, `TABFM_ENSEMBLES_RANGE`, `TABFM_DOUBLE_BILLING`, `AUTO_CLASS_WEIGHTS_CALIBRATION`, `TABFM_UNPINNED_MODEL`), plus task triage routers and walkthrough aliases for all 6 new workflows (`83` passing tests).

### Changed
- **Live-Verified `TabFM 1.1` Version Pinning (`model =>`) & Ensemble Control (`n_ensembles => 1..32`):**
  - Updated and live-executed `bigquery-ai/functions/ai_predict/` (`.ipynb` + `.sql`) and `bigquery-ai/functions/ai_evaluate/` (`.ipynb` + `.sql`) verifying selectable `model => 'TabFM 1.1' | 'TabFM 1.0'` (default `'TabFM 1.1'`), `n_ensembles => 1..32` (default `4`, TabFM 1.1 only, linear `gen_ai_stats` token scaling), and `bigframes 2.51.0` wrapper parity, and registered both TabFM versions in `skills/pinned-models.json`.
- **Live Refinements Across 3 Existing Workflows:**
  - **`bigquery-ml/workflows/anomaly_fraud_detection/`** (`.ipynb` + `.sql`): Added Step 4 live proof of `auto_class_weights = TRUE` `4.3x` probability inflation and inline SQL Bayes recalibration (`Brier -33.4%`, `log_loss -41.4%`, `0.50`-threshold precision `+33.6` points, Top-K unchanged) while keeping Step 3 intact.
  - **`bigquery-ai/workflows/tabular_prediction/`**: Pinned `model => 'TabFM 1.1'`, added live `n_ensembles => 1` vs. `4` latency/`gen_ai_stats` comparison, and replaced indicative cross-notebook metrics with controlled inline `LINEAR_REG` and `BOOSTED_TREE_REGRESSOR` trained on identical `FARM_FINGERPRINT` splits (`239` train / `94` test).
  - **`bigquery-ai/workflows/claims_adjustment/`**: Added Step 6 live multimodal `INFORMATION_SCHEMA.JOBS.gen_ai_stats` audit across Steps 1–5 (`178,569` total tokens; Step 1 quality gate avoids `~23,546` downstream tokens on 4 rejected photos).
- **Release Pipeline RC-Tag Parity, Human-First Editorial Polish & Full 4-Lens Sync:**
  - Updated `.github/workflows/release.yml` so `vX.Y.ZrcN` tags match base version `X.Y.Z` in `pyproject.toml` and stamp the RC version automatically during TestPyPI builds without commit churn.
  - Tightened landing READMEs, both `workflows/README.md` indexes, Lens 2 playbooks/guides, and markdown cells across all 9 new/refined notebooks into crisp plain English (spelling out acronyms on first use and preserving `100%` live-metric parity with zero code-cell diffs), propagated Lens 3 `Repo example` pointers across 11 syntax cards, regenerated all `116` Lens 4 narratives (`67` ML + `49` AI; `120` total notebooks, `90` SQL scripts, `140` syntax cards, `21` guides), and re-rendered `docs/assets/readme_architecture.{svg,html,png}` and `docs/assets/social_card.{html,png}`.

## [0.14.0] - 2026-12-05

*December 2026 release-notes sweep across BigQuery AI, BigQuery ML, BigQuery MLOps, and all 4 Agent Skills — consolidating the unreleased `v0.13.1` optional-dependency security floors into a single `0`-CVE release.*

### Added
- **32nd BigQuery AI Function — Cross-Encoder Reranking (`AI.RANK`, GA `2026-11-17`):**
  - Added and live-executed **`bigquery-ai/functions/ai_rank/`** (`ai_rank.ipynb` + `ai_rank.sql` + Lens 3 `airank.md` + Lens 4 `ai_rank.md`), covering Discovery Engine EUC prerequisites (`discoveryengine.googleapis.com` + `roles/discoveryengine.viewer`, no `connection_id` or `CREATE MODEL`), 1-stage `AI.RANK`, 2-stage `VECTOR_SEARCH` → `AI.RANK`, reserved `rank`/`score` column-name collision & silent `NULL`/`''` exclusion gotchas, uncalibrated score guidance (`top_n` bounding), BigFrames parity, and cleanup.
- **`AI.SEARCH` Inline Reranking (`rerank => TRUE`, GA) & Managed AI Indexes (`CREATE AI INDEX`, Preview):**
  - Updated and live-executed **`bigquery-ai/functions/ai_search/`** (`ai_search.ipynb` + `ai_search.sql`) with GA `rerank => TRUE` + `options.reranker.num_candidates`, Preview `CREATE AI INDEX ... (AUTO COLUMNS)` (`INFORMATION_SCHEMA.AI_INDEXES` / `AI_INDEX_COLUMNS`), 2-arg `AI.SEARCH(TABLE t, 'query')` vs 3-arg `AI.SEARCH(TABLE t, 'col', 'query', rerank => TRUE)`, live mutual-exclusivity verification against `CREATE VECTOR INDEX` and autonomous generated embedding columns, and a 3-way indexing comparison.
- **16th `bigquery-ai` Workflow — Zero-ETL Enterprise Knowledge Retrieval, Reranking & FinOps Governance (`enterprise_search_rerank`):**
  - Built and live-executed **`bigquery-ai/workflows/enterprise_search_rerank/enterprise_search_rerank.ipynb`** (+ Lens 4 `enterprise_search_rerank.md`, `33 → 34` total workflows) on `bigquery-public-data.bbc_news.fulltext`: compares Preview `CREATE AI INDEX (AUTO COLUMNS)` vs in-BigQuery `embeddinggemma-2` (`8,192` ctx) vs GA `embeddinggemma-300m` (`$0`-Vertex), runs 2-arg `AI.SEARCH`, 3-arg `AI.SEARCH(rerank => TRUE)`, and 2-stage `VECTOR_SEARCH` → `AI.RANK`, showcases GA multi-label `AI.CLASSIFY(optimization_mode => 'MINIMIZE_COST')` with `cost_optimization_stats`, generates structured executive briefs via `AI.AGG(NOT NULL OPTIONS)` on `gemini-4-neon`, and audits every stage in `INFORMATION_SCHEMA.JOBS.gen_ai_stats`.
- **5th `bigquery-mlops` Lens 2 Guide — Enterprise Governance, Least-Privilege IAM & FinOps (`governance-iam-and-finops.md`):**
  - Authored **`skills/bigquery-mlops/reference/governance-iam-and-finops.md`** (`20 → 21` Lens 2 guides) and mirrored concise templates into `bigquery-ai/setup/README.md` and `bigquery-ml/setup/README.md`, covering least-privilege connection-scoped IAM isolation (withholding `roles/aiplatform.user` from analysts, `etag`-safe REST `:setIamPolicy`, `x-goog-user-project` SA nuance, `>= 48h` EUC expiry, EUC-only `AI.RANK`/`AI.TRANSLATE` boundary, and live-probed `2026-12-01` proof that Authorized Views do **not** bypass `bigquery.connections.use`), Custom Org Policies on `bigquery.googleapis.com/Model` vs inline `AI.*`, Lakehouse Iceberg RLS/CLS & Dynamic Data Masking (GA `2026-11-18`), Cross-Cloud Connections (GA `2026-11-25`), `INFORMATION_SCHEMA.JOBS.gen_ai_stats` (`statement_type != 'SCRIPT'`, `thoughts_token_count`, `cost_optimization_stats`, `TabFM-1.1` `4x` ensemble), daily GenAI token quotas (`control-genai-costs`), `reservation_override_mode` / `disable_on_demand_billing` (GA `2026-11-23`), principal reservation routing & project caps (GA `2026-11-11`), Storage API `v1beta1` deprecation (`2027-08-31` shutdown), BigQuery Studio Git repos (GA `2026-11-18`), and `GCP-2026-084`.
- **New Static `review-sql` Guardrails & FinOps/IAM Triage Routing (`src/bigquery_data_science/catalog.py`):**
  - Expanded `GEMINI_4_THINKING_BUDGET` to cover `gemini-4-neon`; added `EMBEDDINGGEMMA_2_TASK_TYPE` (`WARNING`), `AI_RANK_PREREQ` (`INFO`), `AI_RANK_CONNECTION_ID` (`ERROR`), `AI_RANK_RESERVED_COLUMN` (`WARNING`), and `AI_INDEX_MUTUAL_EXCLUSIVITY` (`WARNING`); added `AI.RANK` offline lookup aliases/fallbacks and FinOps/IAM/Governance routing in `triage_task` → `bigquery-mlops`.
- **Automated Output-Only Notebook Sanitizer (`bigquery-data-science sanitize-notebooks --check|--fix` & `sweep` Gate):**
  - Extended `src/bigquery_data_science/tooling/run_notebook.py` with contextual, format-preserving redaction strictly inside code-cell `outputs` (`your-gcp-project-id`, `projects/000000000000`, `bqcx-000000000000-`, `service-000000000000@`, `000000000000-compute@developer.gserviceaccount.com`, `<repo>/...`, `<home>/...`, `<redacted-access-token>`, `<redacted-api-key>`, `<redacted-private-key>`, HTML-escaped in `text/html` tables, skipping binary `image/*` payloads and leaving code `source`, markdown cells, and numeric results untouched) and wired read-only enforcement into `bigquery-data-science sweep`, `.pre-commit-config.yaml`, and CI.

### Changed
- **In-BigQuery Embeddings (`embeddinggemma-2` Preview & `embeddinggemma-300m` GA) and 6 GA Promotions:**
  - Updated and live-executed `ai_embed` (added `8,192`-token `embeddinggemma-2` with live `task_type` rejection proof; promoted `embeddinggemma-300m` → GA `2026-11-24`), `ai_similarity` (`embeddinggemma-300m` → GA; documented `embeddinggemma-2` unsupported in `AI.SIMILARITY`), and `ai_if` / `ai_classify` (promoted `optimization_mode` → GA `2026-11-17`, removed stale multi-label restriction, and added live `3,500`-row `AI.IF` and `3,600`-row multi-label `AI.CLASSIFY` `MINIMIZE_COST` showcases with `gen_ai_stats.function_stats[].cost_optimization_stats`).
  - Promoted `ML.TREND`, `ML.SEASONALITY`, `ML.DETECT_CHANGE_POINTS`, and `ML.CORRELATION` from Preview → GA (`2026-11-24`) across `bigquery-ml/` and all 4 Agent Skills.
- **`TabFM 1.1` Live Re-Benchmarking (`2026-11-23` Upgrade & Active `2026-11-17` Token Billing):**
  - Updated and live-executed `ai_predict`, `ai_evaluate`, and `workflows/tabular_prediction` verifying TabFM 1.1 live: `128` feature columns (`129` rejected at analysis), `15,000 × 60` rows in `2.48s` (`80,000` sampled training rows ceiling), `0/64` run-to-run drift (bit-identical), `COUNT(*)` pruning (`0.54s`), and active token billing logged in `gen_ai_stats` under `endpoint = 'TabFM-1.1'` (`4x` ensemble multiplier).
- **Model Currency (`gemini-4-neon` GA `2026-11-19`), `AI.AGG` `NOT NULL OPTIONS`, Single-Table `AI.DETECT_ANOMALIES` & Time-Series Guardrails:**
  - Updated and live-executed `ai_generate` and `ai_count_tokens` (`gemini-4-neon` + `thoughts_token_count` telemetry), `ai_agg` (`NOT NULL OPTIONS(description=...)` + `gemini-4-neon` + `function_stats`), `ai_detect_anomalies` (single-table `target_last_n_points` & `target_start_timestamp` expression + full & rolling 7d `win_cnt = 7` `STDDEV_POP` flatline quarantine proving `[100.0, 100.0]` silent collapse), and `ai_forecast` (TimesFM 3.0 `context_window` truncation vs. auto-sizing live verification, token-cost sizing for billing as early as `2026-12-01` + `gen_ai_stats` check, and `NULL`-masked multivariate holdout backtesting via `ML.METRICS`).
- **Upgraded 3 Flagship Workflows & Synchronized 4-Lens Catalog (`110` Narratives, `140` Syntax Cards, `21` Lens 2 Guides):**
  - Upgraded and live-executed `time_series_intelligence` (single-table `AI.DETECT_ANOMALIES` + `STDDEV_POP` quarantine, covariate `TimesFM 3.0` `ML.METRICS` backtest, `AI.AGG` `NOT NULL OPTIONS` on `gemini-4-neon` + `gen_ai_stats`), `document_rag` (`VECTOR_SEARCH` top-10 → `AI.RANK` top-3 → `AI.GENERATE`), and `catalog_search` (Step 8 `AI.SEARCH(..., rerank => TRUE)` & `VECTOR_SEARCH` → `AI.RANK`).
  - Wired bidirectional `**Functions used:**` ↔ `**Featured in:**` links, updated `skills/pinned-models.json`, regenerated `docs/assets/readme_architecture.{svg,png}` and `docs/assets/social_card.png`, and synchronized all `110` Lens 4 narratives (`62` ML + `48` AI; `114` total `.ipynb`, `90` `.sql` scripts) and `140` Lens 3 syntax cards (`93` ML + `47` AI).

### Security
- **Transitive Optional-Dependency Security Floor Bumps (`[notebooks]`, `[pipelines]`, `[workflows]`, `[all]`, and `uv.lock` — folded in from `v0.13.1`):**
  - Note: Core `bigquery-data-science` (`pip install bigquery-data-science` / `uvx bigquery-data-science`) continues to have **zero third-party runtime dependencies** (`dependencies = []`).
  - Added explicit minimum security floor bounds in `[project.optional-dependencies].notebooks`, `[tool.uv].constraint-dependencies`, and `uv.lock` (plus `kfp>=2.18` in `[pipelines]`) so environments installing optional notebook/pipeline/workflow extras upgrade transitive dependencies past recent upstream advisories (`0` vulnerabilities under `pip-audit` across all locked packages):
    - `brotli>=1.2.1` (pulled in via `weasyprint[woff]` $\to$ `fonttools[woff]`, `PYSEC-2026-4322`)
    - `oauthlib>=4.0.1` (`CVE-2026-49272`)
    - `opentelemetry-api>=1.45.2` (`CVE-2026-126360`)
    - `pyasn1>=0.6.5` (`CVE-2026-119194`–`119197`)
    - `tornado>=6.6.1` (`CVE-2026-115927`, `CVE-2026-116577`, `CVE-2026-116578`, `CVE-2026-126347`)
    - `urllib3>=2.8.0` (`PYSEC-2026-4175`–`4177`, unlocked by `kfp>=2.18`)
    - `virtualenv>=21.14.13` (dev dependency via `pre-commit`, `PYSEC-2026-4402`)

## [0.13.0] - 2026-11-14

### Added
- **9th Production Orchestration Pipeline — BigQuery Pipelines (`bigquery_pipelines`) & Bidirectional `dataform` Comparison:**
  - Added and live-executed **`bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb`** (+ Lens 4 `skills/bigquery-ml/narrative/bigquery_pipelines.md`), operationalizing the `ga4_churn_prediction` pipeline through BigQuery Studio's unified **BigQuery Pipelines** surface (`google.cloud.dataform_v1`, evolved from *Dataform* $\to$ *BigQuery Workflows* $\to$ *BigQuery Pipelines*).
  - Demonstrates a 6-action mixed-runtime DAG combining `definitions/*.sqlx` actions (`type: "operations"` with `hasOutput: true` and `type: "table"`), an inline SQL unit test (`type: "test"`, GA `2026-09-17`) verifying threshold boundary math on synthetic mock inputs before touching live tables, a headless Colab Enterprise `.ipynb` notebook task (`type: "notebook"` executed on a Vertex AI Notebook Runtime Template), `workflow_settings.yaml` with `preserveGovernanceControls: true` (GA `2026-10-20`), metadata enrichment (`description`, `columns`, `labels`), scheduled `ReleaseConfig` + `WorkflowConfig` with concurrency control, and full cleanup.
  - Added a side-by-side comparison table (`Dataform Repository` vs `BigQuery Pipelines`) at the top of both `bigquery_pipelines.ipynb` and `bigquery-ml/pipelines/dataform/dataform.ipynb`, and updated `bigquery-ml`, `bigquery-mlops`, and `bigquery-data-science` skills (`8 → 9` orchestrators).
- **15th `bigquery-ai` Workflow — Multimodal Insurance Claims Adjustment (`claims_adjustment`) & 24-Photo Synthetic Dataset (`bigquery-ai/data/claims/`):**
  - Added and executed **`bigquery-ai/data/claims/generate.ipynb`** using `gemini-3-pro-image-preview` (`16:9`, `1K`) to generate 24 photorealistic insurance claim photos (`bigquery-ai/data/claims/images/claim_001.jpg`–`claim_024.jpg` with shuffled generic filenames so file paths leak zero category hints) and ground-truth `bigquery-ai/data/claims/manifest.json` across 8 clear Auto claims (`collision_panel`, `glass_windshield`, `hail_dents`), 8 clear Roof claims (`wind_missing_shingles`, `hail_impact`, `tree_structural_impact`), 4 clear but unclassifiable photos (`unclassifiable_other` / `auto_other` / `roof_other` routed to Human Specialist Review), and 4 low-quality photos (`severe_motion_blur`, `dark_underexposed`, `extreme_out_of_focus`, `non_asset_document` stopped at Step 1).
  - Added and live-executed **`bigquery-ai/workflows/claims_adjustment/claims_adjustment.ipynb`** (+ Lens 4 `skills/bigquery-ai/narrative/claims_adjustment.md`), composing 5 GA managed and structured-generation functions over a Cloud Storage Object Table (`ObjectRef` passed directly with zero `OBJ.GET_ACCESS_URL` wrapping): Step 1 Image Quality & Inspectability Gate (`AI.SCORE` + `AI.IF`, stopping `4/24` low-quality images before downstream calls) $\to$ Step 2 Primary Asset Classification (`AI.CLASSIFY` with `STRUCT<category, description>` descriptions, routing `2` out-of-scope claims to specialist review) $\to$ Step 3 Conditional Sub-Classification (`AI.CLASSIFY` per domain, routing `2` ambiguous subtype claims to specialist review and achieving `24/24` (`100%`) ground-truth routing accuracy against `manifest.json`) $\to$ Step 4 Type+Subtype Structured Damage Assessment (`AI.GENERATE` with domain-specific `output_schema` + `AI.SCORE` severity rubric) $\to$ Step 5 Portfolio-Level Adjuster Dispatch Rollup (`AI.AGG` with `output_schema` inside `GROUP BY primary_type, damage_subtype`).

### Changed
- **Teaching-Depth Refinement Pass on `bigquery-ml/workflows/causal_effect/causal_effect.ipynb`:**
  - Expanded `causal_effect.ipynb` (`21 → 28` cells, re-executed live with `0` errors) and `skills/bigquery-ml/narrative/causal_effect.md` with an upfront 4-estimator comparison table (`Naive Difference-in-Means` vs `Difference-in-Differences` vs `Synthetic Control` vs `AI.CAUSAL_EFFECT`), an explicit naive pre/post comparison cell showing why ignoring seasonality and external confounders inflates the apparent promotion lift by `+32.7%` (`+$436.36/day` naive vs `+$328.91/day` covariate-adjusted), the mathematical distinction between point-wise (`SE * √N = $139.44`) and cumulative (`Σ SE = $781.91`) uncertainty bands under autocorrelated state-space errors, and a `365.25` season-length decision checklist.
- **Local Pre-Commit `ruff format --check` Parity & Catalog Sync (`108` Narratives, `33` Workflows, `9` Pipelines):**
  - Added `ruff-format` (`uv run --frozen ruff format --check src tests`) to `.pre-commit-config.yaml` so local `git commit` hooks enforce the exact formatting check run by GitHub Actions CI, regenerated `docs/assets/readme_architecture.{svg,png}` and `docs/assets/social_card.png`, and resynchronized all `108` Lens 4 worked narratives (`62` ML + `46` AI; `112` total `.ipynb`, `89` `.sql` scripts) and `139` Lens 3 syntax cards across all 4 Agent Skills.

## [0.12.0] - 2026-11-13

### Added
- **GA Scalar `AI.PARSE_DOCUMENT` (`31/31` Active BigQuery AI Functions, `0` Retired Functions):**
  - Rewrote and live-executed **`bigquery-ai/functions/ai_parse_document/`** (`.ipynb` + `.sql` + Lens 3 `aiparse_document.md` + Lens 4 narrative) for the relaunched GA scalar `AI.PARSE_DOCUMENT` function (`2026-11-02`, `bigqueryml-syntax-ai-parse-document`).
  - Covers all 4 input shapes (`'gs://...'` URI with End-User Credentials or `connection_id`, `OBJ.MAKE_REF`, `FROM OBJ.LIST('gs://.../*.pdf')`, and Object Table `ref`), both output schemas (`layout-v1` default flat reading-order blocks with HTML `<table>` strings and normalized `[min_y, min_x, max_y, max_x]` bounding boxes vs `raw-docai` nested Document AI layout tree), multi-format extraction (`.pdf`, `.html`, `.docx`, `.xlsx`), per-row `$.errors` handling (`INVALID_ARGUMENT` / `NOT_FOUND` vs SQL `NULL`), and 4-way selection criteria (`AI.PARSE_DOCUMENT` vs `AI.CHUNK_DOCUMENT` vs `AI.GENERATE` vs `ML.PROCESS_DOCUMENT`).
- **`AI.CHUNK_DOCUMENT` 4th Input Shape (`parsed_document` JSON — "Parse Once, Chunk Many Times"):**
  - Updated **`bigquery-ai/functions/ai_chunk_document/`** (`.ipynb` + `.sql` + `aichunk_document.md` + narrative), **`bigquery-ai/workflows/document_rag/`** (`.ipynb` + narrative), and `document-processing.md` with Shape D: passing a table or `(SELECT ..., AI.PARSE_DOCUMENT(ref, options => JSON '{"schema": "raw-docai"}') AS parsed_document FROM ...)` subquery directly to `AI.CHUNK_DOCUMENT` to re-chunk materialized `raw-docai` output at multiple `chunk_size` values (`150`, `250`, `500` tokens) without re-calling Document AI, plus the empirical gotcha that passing default `layout-v1` JSON returns per-row `INVALID_ARGUMENT: Unsupported document schema: layout-v1`.
- **GA `gemini-4-hydrogen` (`2026-11-12`) & `gemini-4-carbon` (`2026-11-10`) Support:**
  - Added `"gemini-4-hydrogen"` and `"gemini-4-carbon"` to `skills/pinned-models.json` (`allowed_models` across all 9 Gemini text/multimodal functions while keeping `gemini-3.8-flash` and `gemini-4-argon` as default cost-efficient endpoints), `bigquery-ai/reference/general-purpose-functions.md`, `bigquery-ai/RESOURCES.md`, and live-executed `ai_generate` and `ai_count_tokens` notebooks and `.sql` companions (including `thinking_level` `"LOW"` / `"MEDIUM"` / `"HIGH"` validation and ignored `temperature` / `top_p` / `top_k` sampling parameters on Gemini 4).
- **New `review-sql` Diagnostics & `bigquery-mlops` Operational Updates:**
  - Added `LEGACY_PARSE_DOCUMENT_TVF` (catches legacy `FROM AI.PARSE_DOCUMENT(TABLE ...)` or `endpoint =>` syntax), `PARSE_DOCUMENT_CHUNK_SCHEMA` (catches chaining `AI.PARSE_DOCUMENT` into `AI.CHUNK_DOCUMENT` without `options => JSON '{"schema": "raw-docai"}'`), and expanded `GEMINI_4_THINKING_BUDGET` across `gemini-4-argon`, `gemini-4-carbon`, and `gemini-4-hydrogen` in `src/bigquery_data_science/catalog.py`.
  - Documented BQML custom Organization Policies (`2026-11-06`, Preview), BigQuery Pipelines & Dataform workflow/action concurrency limits (`2026-11-09`, GA), and automatic Dataplex Universal Catalog / Knowledge Catalog table-level lineage (`2026-11-12`, GA) in `skills/bigquery-mlops/`, and updated 8 renamed upstream documentation URLs across `bigquery-ai/` and `bigquery-ml/`.

## [0.11.0] - 2026-11-02

### Added
- **2 New GA BigQuery AI SQL Functions (`AI.CHUNK_DOCUMENT` & `AI.TRANSLATE`):**
  - **`bigquery-ai/functions/ai_chunk_document/`** (`.sql` + live-executed `.ipynb` + Lens 3 `aichunk_document.md` + Lens 4 narrative): Layout-aware table-valued function that chunks unstructured documents in Cloud Storage (`PDF`, `HTML`, `DOCX`, `PPTX`, `XLSX`, `XLSM`) via direct `'gs://...'` URI literals/wildcards (`13` output columns), `TABLE project.dataset.object_table` (`13` output columns), or `(SELECT ..., OBJ.MAKE_REF(uri) AS ref FROM ...)` subqueries (`5 + N` output columns) with configurable `chunk_size` (`[1, 2000]` tokens, default `1000`), 1-indexed PDF page spans (`start_page`, `end_page`), ancestor section headings prepended, and zero `CREATE MODEL` or manual Document AI processor provisioning.
  - **`bigquery-ai/functions/ai_translate/`** (`.sql` + live-executed `.ipynb` + Lens 3 `aitranslate.md` + Lens 4 narrative): Zero-DDL Cloud Translation Advanced scalar function (`model => 'nmt'` default or `'translation-llm'`) running under caller end-user credentials with dynamic per-row `target_language` and `source_language` column expressions and `return_details => TRUE` diagnostic `STRUCT<result STRING, status STRING, details JSON>` output (`status = 'OK'` on success; `$.detected_language_code`).
- **Unblocked & Rebuilt `bigquery-ai/workflows/document_rag/` (`14/14` AI Workflows Live):**
  - Replaced the retired `AI.PARSE_DOCUMENT` step with `AI.CHUNK_DOCUMENT` $\to$ `AI.EMBED` $\to$ `VECTOR_SEARCH` $\to$ `AI.GENERATE`, restoring full end-to-end execution with page-level provenance citations (`0` blocked workflows remain across all `32` repository workflows).
- **GoogleSQL Reusable Column Aliases, VPC Service Controls `ObjectRef` & Open Embedding `CREATE MODEL` Documentation:**
  - Documented GoogleSQL reusable column aliases (`reusable_column_aliases_mode`, 5-tier resolution precedence, and `|> EXTEND` portable pipe alternative) in `bigquery-ai/reference/general-purpose-functions.md` and `bigquery-ai/overview.ipynb`, VPC Service Controls limitations for `ObjectRef` in `bigquery-ai/setup/README.md` and `bigquery-ai/reference/unstructured-data-infrastructure.md`, and `CREATE MODEL` syntax for open-source Vertex AI embedding models (`bigqueryml-syntax-create-remote-model-embedding-maas`).

### Changed
- **6 BigQuery AI Functions Promoted from Preview to GA:**
  - Promoted `AI.COUNT_TOKENS` (text-only `STRING` signature re-verified at GA), `AI.IF`, `AI.SCORE`, `AI.CLASSIFY` (`optimization_mode` distilled mode remains Preview), `AI.EMBED`, and `AI.SIMILARITY` (built-in `model => 'embeddinggemma-300m'` remains Preview) across reference guides, READMEs, `namespace-matrix.md`, and all 4 Agent Skills with 3-way `check-status-labels` parity.
- **Repository-Wide Model-Currency Modernization (`gemini-3.8-flash`, `gemini-4-argon`, `gemini-3.5-flash-lite`, `gemini-embedding-2`):**
  - Standardized all explicit Flash (`gemini-3.8-flash`), Pro/reasoning (`gemini-4-argon`), Flash-Lite (`gemini-3.5-flash-lite`), and Embedding (`gemini-embedding-2`, 3,072 default dimensions; `outputDimensionality: 768` on `CREATE MODEL`, `AI.GENERATE_EMBEDDING`, and `ML.GENERATE_EMBEDDING`) endpoints across 29 live re-executed notebooks (`0` errors), 2 static notebooks (`generate.ipynb` with `google_search_retrieval` retirement note and `data_enrichment.ipynb`), 19 `.sql` companions, reference guides, and all 4 Agent Skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`, `bigquery-mlops`).
  - Added `preferred_defaults` and `legacy_models` enforcement to `skills/pinned-models.json` and `check-pinned-models` (blocking legacy endpoints outside explicit model-comparison contexts), added a static `review-sql` warning when `task_type` or `title` is used with `gemini-embedding-2` on `AI.EMBED` or `AI.SIMILARITY`, and routed BigFrames LLM/embedding sections through `bigframes.bigquery.ai.*` (`bbq.ai.*`) where `bigframes.ml.llm` client-side allowlists lag behind live BigQuery endpoints.
- **Typed `AI.AGG(..., output_schema => ...)` Across 4 Multi-Function Workflows + `bigquery-ai/overview.ipynb`:**
  - Upgraded and re-executed `log_analysis`, `content_analysis`, `content_moderation`, and `document_intelligence` to synthesize structured `STRUCT` rollups inside `GROUP BY` aggregations, and updated `bigquery-ai/overview.ipynb` with runnable `AI.TRANSLATE`, `AI.CHUNK_DOCUMENT`, and reusable column alias examples.
- **Model Endpoint Allow-List, TabFM Pricing Date, `ML.METRICS` Cross-Links & BigFrames `2.51.0` Parity:**
  - Registered `"nmt"` and `"translation-llm"` in `skills/pinned-models.json`; updated TabFM (`AI.PREDICT` / `AI.EVALUATE`) token billing effective date to `2026-11-17` (`$0.50 / 1M` tokens); added bidirectional cross-links between `ML.METRICS` (`bigquery-ml/functions/evaluation/`) and `AI.PREDICT` (`bigquery-ai/functions/ai_predict/`, `workflows/tabular_prediction/`); documented Dataform `preserveGovernanceControls` GA in `bigquery-mlops` and `bigframes` `2.51.0` wrappers (`bbq.ai.predict`, `bbq.ai.evaluate`, `bbq.ai.embed`, `bbq.ai.similarity`).
- **4-Lens Catalog, CLI/MCP & GitHub Actions Node 24 Modernization:**
  - Resynchronized all `139` Lens 3 syntax cards (`93` ML + `46` AI) and `106` Lens 4 worked narratives (`61` ML + `45` AI; `109` total `.ipynb`, `89` `.sql` scripts), expanded `catalog.py` routing/aliases and `review-sql` static diagnostics, and upgraded `.github/workflows/{ci,release}.yml` to native Node 24 actions (`actions/checkout@v7`, `astral-sh/setup-uv@v10.3.3`, `actions/upload-artifact@v7`, `actions/download-artifact@v8`) removing `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24`.

## [0.10.0] - 2026-10-26

### Added
- **4th Bundled Agent Skill (`skills/bigquery-mlops/`) (`P5.1`):**
  - Added `bigquery-mlops` (`SKILL.md`, `skill.manifest.json`, and 4 Lens 2 operational reference guides under `skills/bigquery-mlops/reference/`) covering the complete operational lifecycle for `CREATE MODEL` (`bigquery-ml`), zero-training `AI.*` (`bigquery-ai`), and external models served on Vertex AI, Cloud Run, or GKE that log features and predictions to BigQuery:
    - `orchestration-and-pipelines.md`: 8 GCP orchestration patterns (Scheduled Queries, Dataform SQLX, Cloud Workflows, Cloud Composer / Managed Airflow Gen 3, Vertex AI Pipelines / KFP, Vertex AI Model Registry, Online Serving, and Feature Store) with `useQueryCache: false` and `xgboost_version = '2.1'` guardrails.
    - `model-registry-export-and-serving.md`: `model_registry = 'VERTEX_AI'`, `EXPORT MODEL` to GCS, `IMPORT MODEL` (`ONNX`, `XGBOOST`, `TENSORFLOW`, `TENSORFLOW_LITE`), `REMOTE WITH CONNECTION`, and `TRANSFORM_ONLY` feature-serving models.
    - `monitoring-drift-and-evaluation.md`: Model-agnostic drift and skew monitoring (`ML.VALIDATE_DATA_DRIFT`, `ML.VALIDATE_DATA_SKEW`, `ML.DESCRIBE_DATA`, `ML.TFDV_DESCRIBE`) and table-based evaluation (`ML.METRICS`, `ML.EVALUATE`, `AI.EVALUATE`) across BQML, `AI.*`, and external models logging to BigQuery.
    - `feature-store-and-temporal-joins.md`: Point-in-time feature retrieval (`ML.ENTITY_FEATURES_AT_TIME`, `ML.FEATURES_AT_TIME`), the `ignore_feature_nulls` table-shape rule, 3-arm training-serving skew audits, and Vertex AI Feature Store synchronization.
- **Multi-Skill Composition Playbooks & 7-Stage Problem-First Navigator (`P5.2` & `P5.3`):**
  - Added `skills/bigquery-data-science/reference/cross-skill-playbooks.md` with 6 concrete multi-skill SQL choreography playbooks (`bigquery-ml` + `bigquery-ai` + `bigquery-mlops`) and a unified 7-stage problem-first index across all 32 workflows and 8 pipelines.
  - Added bidirectional *Composing With Sister Skills* sections to `skills/bigquery-ml/SKILL.md` and `skills/bigquery-ai/SKILL.md` and added the 7-stage problem-first navigator table to `README.md`.
- **Multi-Skill Task Triage (`recommended_skills: list[str]`) (`P5.4`):**
  - Extended `TriageResult` in `src/bigquery_data_science/catalog.py` with `recommended_skills: list[str]` (while preserving `recommended_skill: str` for 100% backward compatibility) and added production MLOps routing to `bigquery-mlops`.
  - Updated `src/bigquery_data_science/installer.py` (`SKILL_NAMES`), `mcp_server.py`, `adk.py`, `plugin.json`, and `.claude-plugin/marketplace.json` to bundle and expose all 4 skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`, `bigquery-mlops`).

## [0.9.1] - 2026-10-21

### Added
- **Notebook-Led `.ipynb` $\to$ `.sql` Companion Parity & Self-Audit Gate (`P4.2` & `P4.3`):**
  - Added `src/bigquery_data_science/tooling/sql_companions.py` and the `bigquery-data-science check-sql-companions` CLI subcommand (integrated into `bigquery-data-science sweep` Stage 7) to verify that every function/model notebook has a paired `.sql` companion covering its primary SQL symbols and that all 87 `.sql` files in `bigquery-ml/` and `bigquery-ai/` pass `review-sql` with zero unexpected errors.
  - Added `sanitize_notebook_outputs` and automatic `.env` loading to `src/bigquery_data_science/tooling/run_notebook.py` so `bigquery-data-science run-notebook` automatically detects the local GCP project from `.env`, `GOOGLE_CLOUD_PROJECT`, or ADC while scrubbing runtime project IDs back to `'your-gcp-project-id'` in saved cell outputs.

### Changed
- **Auto-Detected `PROJECT_ID` Across All 107 Notebooks & 104 Narratives (`P4.1`):**
  - Updated all 107 `.ipynb` setup cells to leave `PROJECT_ID = 'your-gcp-project-id'` in git and auto-detect the active project at runtime from `.env`, `GOOGLE_CLOUD_PROJECT`, or `google.auth.default()[1]`.
  - Updated 61 `%%bigquery --project {PROJECT_ID}` magic cells to use two-part `bq_ml.*` and `bq_ai_functions.*` table/model identifiers (and `@@project_id` in `EXPORT MODEL`), scrubbed all 259 rendered cell outputs to `'your-gcp-project-id'`, and regenerated all 104 `skills/*/narrative/*.md` files.
- **Single-Source `skills/pinned-models.json` & Comment-Aware `review_sql` (`P4.3` & `P4.4`):**
  - Removed the duplicate `_DEFAULT_ALLOWED_MODELS` set from `src/bigquery_data_science/catalog.py` so `review_sql` reads directly from `skills/pinned-models.json` (`_skills/pinned-models.json` in wheels).
  - Updated `review_sql` to strip `--` and `/* ... */` SQL comments before scanning and ignore syntax placeholders and Vertex/Document AI resource paths (`projects/...`, `https://...`).

## [0.9.0] - 2026-10-21

### Added
- **CLI, Catalog, MCP Server & Google ADK Rollout (`P3.1`–`P3.5`):**
  - **MCP `resources` & `prompts` Protocol Support (`P3.1`):** Extended `bigquery-data-science mcp` (`src/bigquery_data_science/mcp_server.py`) with `resources/list`, `resources/templates/list`, and `resources/read` (`bqds://skill/{skill}`, `bqds://reference/{skill}/{name}`, `bqds://syntax/{skill}/{slug}`, `bqds://narrative/{skill}/{topic}`), plus `prompts/list` and `prompts/get` (`design_bigquery_pipeline`, `audit_bigquery_sql`, `compare_ml_vs_ai`, `prevent_feature_leakage`).
  - **Static SQL Query Reviewer (`P3.2`):** Added `review_sql` / `review` in `src/bigquery_data_science/catalog.py`, `bigquery-data-science review-sql <sql_or_file>` CLI command, and the 5th MCP tool `review_bigquery_sql` to statically audit BigQuery SQL queries against `namespace-matrix.md`, `pinned-models.json`, and empirical guardrails (retired functions, nonexistent `HYBRID_SEARCH`, unpinned foundation models, `TimesFM` covariate version requirements, unnecessary `OBJ.GET_ACCESS_URL`, `xgboost_version`, Enterprise reservation requirements, `ignore_feature_nulls`, and `ML.METRICS` `BOOL` semantics).
  - **Opt-In `--json` Output Flag (`P3.3`):** Added `--json` across `list`, `lookup`, `search`, `triage`, and `review-sql` while preserving default human-readable text output.
  - **Opt-In MCP Client Config Registration (`P3.4`):** Added `install_mcp_config` in `src/bigquery_data_science/installer.py` and `bigquery-data-science install --mcp` to non-destructively register the `bigquery-data-science mcp` stdio server in project `.mcp.json` or global `~/.claude.json` / `~/.gemini/settings.json`.
  - **Google ADK Toolset Wrapper (`P3.5`):** Added `src/bigquery_data_science/adk.py` exporting `get_bigquery_tools()` and typed Python tool functions (`triage_bigquery_task`, `lookup_bigquery_syntax`, `search_bigquery_gotchas`, `get_bigquery_walkthrough`, `review_bigquery_sql`) ready for `google.adk.Agent(tools=get_bigquery_tools())`.

## [0.8.2] - 2026-10-21

### Added
- **Maintainer Verification & Execution Gates (`P2.1`–`P2.5`):**
  - `bigquery-data-science check-status-labels`: Verifies `Preview` vs `GA` status label consistency across `bigquery-ai/README.md`, `bigquery-ml/README.md`, `<domain>/reference/*.md`, and `skills/bigquery-data-science/reference/namespace-matrix.md`.
  - `bigquery-data-science check-crossrefs`: Verifies bidirectional link symmetry between workflow notebooks (`**Functions/Models used:**`) and function/model notebooks (`**Featured in:**`).
  - `bigquery-data-science run-notebook`: Headless Jupyter notebook runner wrapping `jupyter_client` and `nbformat` with automatic working-directory resolution, mTLS certificate configuration, `bigquery-data-science` kernelspec stamping, and optional `--sync-narratives`.
  - `bigquery-data-science check-notebook-claims`: Audits high-precision decimal claims in notebook markdown prose against code cells and rendered cell outputs.
  - `bigquery-data-science check-markdown`: Verifies balanced code fences, GFM table column consistency (including zero unescaped `|` pipes inside inline code in table cells), and vertical-first `flowchart TD` Mermaid diagram layout ($\le 3$ parallel horizontal nodes per rank).
  - Integrated `check-status-labels`, `check-crossrefs`, `check-notebook-claims`, and `check-markdown` into `bigquery-data-science sweep` (Stage 7).

### Changed
- **Vertical-First Mermaid Diagram Refactor (`README.md` & `bigquery-ml/README.md`):**
  - Refactored `README.md` architecture diagram from `flowchart LR` to vertical `flowchart TD` and updated `pyproject.toml` `hatch-fancy-pypi-readme` pattern.
  - Refactored `bigquery-ml/README.md` lifecycle diagram to stack `SCORE` (`Evaluate & Score`) and `EXPLAIN` (`Explainability, Weights & Training Metadata`) vertically (`<= 3` nodes wide per rank) for maximum font legibility on GitHub.
- **Status Label & Table Alignment (`namespace-matrix.md`, `managed-functions.md`, `preprocessing-functions.md`):**
  - Synchronized `AI.AGG`, `AI.IF`, `AI.SCORE`, `AI.CLASSIFY`, `AI.EMBED`, `AI.SIMILARITY`, `AI.SEARCH`, and `ML.DECODE_IMAGE` family status labels in `skills/bigquery-data-science/reference/namespace-matrix.md`.
  - Replaced unescaped `||vector||_p` pipe syntax inside the `ML.NORMALIZER` GFM table row in `skills/bigquery-ml/reference/preprocessing-functions.md` with `ML.LP_NORM(vector, p)`.

## [0.8.1] - 2026-10-21

### Added
- **Lockstep Version Stamper (`bigquery-data-science bump-version`):**
  - Added `src/bigquery_data_science/tooling/bump_version.py` and the `bigquery-data-science bump-version [<version>] [--check]` CLI command to stamp or verify Semantic Version parity across `pyproject.toml`, `src/bigquery_data_science/__init__.py`, `CITATION.cff`, `plugin.json`, `.claude-plugin/marketplace.json`, `skills/*/SKILL.md`, `skills/*/skill.manifest.json`, and `tests/test_packaging.py` in a single step.
  - Integrated `check_version_lockstep` into `bigquery-data-science sweep`.
- **Authoring, Readability & Visual Standards (`CONTRIBUTING.md` & `skills/PLANS.md`):**
  - Codified the 100% additive/backward-compatible contract, simple Python/SQL and plain-English guidelines, vertical-first `flowchart TD` Mermaid diagram layout rules ($\le 3$ columns wide), and clean Markdown/table compilation standards.

### Changed
- **GitHub Actions Runner & Node 24 Modernization (`.github/workflows/ci.yml` & `release.yml`):**
  - Pinned `runs-on: ubuntu-24.04` and enabled `FORCE_JAVASCRIPT_ACTIONS_TO_NODE24: "true"` across CI and Release workflows.
- **Pre-Commit Hook & Version Fallback Hygiene:**
  - Updated `.pre-commit-config.yaml` to use generic internal-domain regex detection.
  - Replaced hardcoded `"0.7.0"` fallback strings in `src/bigquery_data_science/installer.py` and `src/bigquery_data_science/tooling/manifest.py` with `bigquery_data_science.__version__`.

## [0.8.0] - 2026-10-20

### Added
- **`AI.AGG` Structured Output & Error Tolerance Support:**
  - Added coverage for GA `output_schema` parameter emitting typed `STRUCT` records directly from aggregation via SQL DDL schema strings.
  - Added coverage for GA `max_error_ratio` parameter for fault-tolerant aggregation.
  - Added Section 11 (`output_schema`) and Section 12 (`max_error_ratio`) to `bigquery-ai/functions/ai_agg/ai_agg.ipynb` and matching Examples 9 & 10 to `bigquery-ai/functions/ai_agg/ai_agg.sql`.
- **`gemini-4-argon` Foundation Model Support:**
  - Added `gemini-4-argon` to `skills/pinned-models.json`, `bigquery-ai/RESOURCES.md`, and `bigquery-ai/reference/general-purpose-functions.md`. Verified live via BigQuery.
- **GoogleSQL Reusable Column Aliases GA:**
  - Documented GoogleSQL GA support for referencing `SELECT` aliases inside expressions and `WHERE` clauses.

### Changed
- **`AI.AGG` Status Transition:**
  - Graduated `AI.AGG` from Preview to GA in `bigquery-ai/README.md`, `bigquery-ai/reference/managed-functions.md`, and `skills/bigquery-ai/reference/managed-functions.md`.
- **Skill Progressive Lenses Re-synchronized:**
  - Lens 3 (`skills/bigquery-ai/syntax/aiagg.md`): Regenerated surgical syntax card with `output_schema` and `max_error_ratio` signatures.
  - Lens 4 (`skills/bigquery-ai/narrative/ai_agg.md`): Regenerated textbook narrative from the executed `ai_agg.ipynb`.
  - Refreshed manifests across all 3 agent skills (`bigquery-data-science`, `bigquery-ml`, `bigquery-ai`).

## [0.7.0] - 2026-10-19

### Added
- **Standalone Repository & 1:1 Domain Normalization (`bigquery-ml/` and `bigquery-ai/`):**
  - Extracted and normalized all 61 BigQuery ML notebooks (`bigquery-ml/`) and 43 BigQuery AI notebooks (`bigquery-ai/`) with companion `.sql` scripts, exhaustive `reference/*.md` documentation, and unified `bigquery-data-science` Jupyter kernel metadata.
- **Hybrid 3-Skill Hierarchy & 4-Lens Progressive Disclosure (`skills/`):**
  - `skills/bigquery-data-science/`: Umbrella task router, 10 head-to-head empirical comparisons, cross-namespace composition guide, reviewer rubric, and `reference/namespace-matrix.md` prerequisite matrix.
  - `skills/bigquery-ml/` and `skills/bigquery-ai/`: 4-Lens architecture — Lens 1 (`SKILL.md` routing & cross-cutting gotchas), Lens 2 (`reference/*.md` use-case decision guides), Lens 3 (`syntax/*.md` surgical H2-sliced per-model/per-function syntax cards + `syntax/INDEX.md`), and Lens 4 (`narrative/*.md` 104 boilerplate-stripped textbook walkthroughs with GitHub provenance banners).
- **Zero-Dependency Python Package, CLI & Stdio MCP Server (`src/bigquery_data_science/`):**
  - Skill & kernel installer (`bigquery-data-science install`, `list`, `path`, `kernel`) and federated `statmike.agent_skills` entry point.
  - Instant offline catalog engine (`bigquery-data-science lookup`, `search`, `triage`).
  - Zero-dependency JSON-RPC stdio MCP server (`bigquery-data-science mcp`) exposing `triage_bigquery_task`, `lookup_bigquery_syntax`, `search_bigquery_gotchas`, and `get_bigquery_walkthrough`.
  - Maintainer verification suite (`sweep`, `validate`, `check-links`, `check-reference`, `check-syntax-sync`, `check-pinned-models`, `check-narratives`, `sync-syntax`, `convert-notebook`, `manifest`).
- **Unified Packaging & Layered `uv` Extras (`pyproject.toml` & `uv.lock`):**
  - Zero-dependency `< 1.5 MB` PyPI wheel bundling `skills/`, with optional extras `[notebooks]`, `[pipelines]`, `[workflows]`, and `[all]`.
