# Repository Instructions for AI Coding Agents

Read [`CONTRIBUTING.md`](CONTRIBUTING.md) first; it is the single source of truth for authoring rules, writing style, verification gates, and release procedures. Domain-specific checklists live in [`skills/PLANS.md`](skills/PLANS.md), [`bigquery-ml/PLANS.md`](bigquery-ml/PLANS.md), and [`bigquery-ai/PLANS.md`](bigquery-ai/PLANS.md).

## Repository Layout

- `bigquery-ml/` — Live-executed BigQuery ML notebooks, SQL companions, domain references, workflows, and MLOps pipelines.
- `bigquery-ai/` — Live-executed BigQuery AI function notebooks, SQL companions, domain references, and multi-function workflows.
- `guides/` — Human-focused practitioner reading tracks across both hubs (excluded from the PyPI wheel and `sync_headers.py`, checked by `check-links` and `check-markdown`, zero hardcoded global counts).
- `skills/` — Bundled 4-Lens Agent Skills (`SKILL.md`, `reference/`, `<25 KB` `syntax/` cards, `narrative/` walkthroughs, and `skill.manifest.json`).
- `src/bigquery_data_science/` — Zero-dependency Python CLI, offline catalog, stdio MCP server, and maintainer verification tooling.
- `tests/` — Offline unit, packaging, catalog, MCP, and tooling regression test suite (`pytest`).
- `architectures/headers/` — Header audit/sync script (`sync_headers.py`) and badge assets.

## 1. Writing Voice & Per-Layer Density Rules

Follow [`CONTRIBUTING.md#writing-style--plain-english-guide`](CONTRIBUTING.md#writing-style--plain-english-guide) on every prose edit:

- **Human-first plain English:** Open every page, section, and workflow with what problem it solves, when to use it, and the main takeaway before diving into SQL options or metrics. Prefer two short sentences over one clause-stacked sentence.
- **Per-layer density budgets:**
  - **Landing READMEs & `workflows/README.md`:** Target `30–60` words and at most `3` parentheticals per workflow row (`check-markdown` enforces an `85`-visible-word ceiling on `workflows/README.md` data rows). Include `1–2` headline proof numbers only.
  - **Lens 2 skill guides (`skills/*/reference/*.md`):** Write `2–3` crisp sentences per pattern covering when to choose it, the key SQL gotcha, and the headline proof.
  - **Notebooks (`.ipynb` and Lens 4 `skills/*/narrative/*.md`):** Explain *why* a step exists before the code cell and interpret *what the live output means* right after, without re-reciting whole tables.
- **Acronyms & plain naming:** Spell out *out-of-time* (`OOT`), *point-in-time* (`PIT`), *Expected Calibration Error* (`ECE`), *Jensen-Shannon divergence* (`JSD`), and *Precision-Recall AUC* (`PR-AUC`) on first use; write *per-transaction* instead of `per-tx`; replace `Arm A`/`Arm B` in READMEs and guides with plain descriptions.
- **Calm, evidence-first tone:** Zero marketing hype, zero exclamation marks (`` `!` ``) in reader-facing prose, and zero internal build-phase labels (`Wave A`–`Wave D`) or draft/retraction history (`earlier draft`, `earlier version of this notebook`, `revised after retesting`) outside `PLANS.md` and `CHANGELOG.md`.
- **Diagrams & Markdown:** Use vertical `flowchart TD` Mermaid diagrams (at most `3` parallel nodes per rank, quoting node labels with parentheses) in `.md` files only — never place ` ```mermaid ` blocks inside `.ipynb` markdown cells, where GitHub and Colab render them as raw text (use native Markdown tables/lists in notebooks; enforced by `check-markdown`). Keep GFM tables and links 100% valid.

## 2. Notebook Discipline

- **Markdown-only edits:** When tightening notebook prose without changing SQL or Python, keep cell `0` (header table) and every code cell's `source`, `execution_count`, and `outputs` byte-identical. Do not add, remove, or reorder cells unnecessarily, and preserve `**Models used:**`, `**Functions used:**`, `**References:**`, and closing `**Best for**` rows.
- **Any code-cell change requires live BigQuery execution:** Never hand-edit outputs or commit unexecuted code edits. Run the notebook end-to-end against BigQuery, verify outputs and claims, and confirm the `## Cleanup` section drops every table and model created during the run:

```bash
uv run bigquery-data-science run-notebook <path/to/notebook.ipynb>
uv run bigquery-data-science check-notebook-claims <path/to/notebook.ipynb>
uv run bigquery-data-science sanitize-notebooks --check
```

Use `sanitize-notebooks --fix` if any runtime project ID, project number, local path, or token appears inside code-cell outputs (it never alters code or markdown cells).

## 3. 4-Lens Skill Synchronization

Keep `skills/` synchronized whenever reference docs, notebooks, or skill files change:

```bash
uv run bigquery-data-science sync-syntax       # Rebuild Lens 3 (<25 KB) syntax cards
uv run bigquery-data-science sync-narratives   # Regenerate Lens 4 notebook walkthroughs
uv run bigquery-data-science manifest          # Refresh skills/*/skill.manifest.json
```

All changes to CLI flags, MCP tool schemas, Python public exports (`bigquery_data_science.__all__`), and skill directory layout must remain 100% additive and backward-compatible.

## 4. Mandatory Verification Gates

Run the full verification suite from the repository root before committing or opening a pull request:

```bash
uv run ruff format --check src tests && \
  uv run ruff check src tests && \
  uv run mypy src && \
  uv run pytest -q && \
  uv run bigquery-data-science sweep && \
  python3 architectures/headers/sync_headers.py --check && \
  ./scripts/check_install.sh
```

`bigquery-data-science sweep` runs `validate --all`, manifest & version lockstep checks, `check-syntax-sync`, `check-narratives`, `check-reference`, `check-links`, `check-pinned-models`, `sync_headers.py --check`, `check-status-labels`, `check-crossrefs`, `check-notebook-claims`, `sanitize-notebooks --check`, `check-markdown` (fences, GFM tables, Mermaid, and prose style guardrails), `check-sql-companions`, and `check-counts` (counts, workflow indexes, and PNG dimensions).

## 5. Public-Repository & Release Hygiene

- **ADC only:** Authenticate via Application Default Credentials (`gcloud auth application-default login` or attached cloud service accounts). Never load or commit service account JSON keys.
- **Zero private leaks:** Never commit hardcoded personal/internal GCP project IDs (use `GOOGLE_CLOUD_PROJECT`, a gitignored `.env`, or `your-gcp-project-id`), customer or brand names, internal hostnames, or credentials.
- **Public PyPI lockfile:** Keep `uv.lock` resolved exclusively against `https://pypi.org/simple` (`UV_NO_CONFIG=1 uv lock`).
- **Release hold discipline:** Do not run `bump-version`, edit `CHANGELOG.md`, re-lock `uv.lock`, create tags, or publish releases unless explicitly instructed to cut a release. Verify version lockstep stays clean with `uv run bigquery-data-science bump-version --check`.
