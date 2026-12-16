# Contributing to `bigquery-data-science`

Thank you for your interest in contributing to `bigquery-data-science`. This repository unifies **120 live-executed BigQuery ML and BigQuery AI topic notebooks and SQL scripts**, **4-Lens Agent Skills** (`skills/`), and the **zero-dependency `bigquery-data-science` Python CLI and stdio MCP server** (`src/bigquery_data_science/`).

Issues and pull requests for bug fixes, documentation improvements, release-note updates, and workflow enhancements are welcome.

## Before You Open a Pull Request

- **Small fixes (typos, broken links, option updates):** Open a pull request directly with a clear description of the fix.
- **New notebooks, workflows, or skill restructuring:** Open an [issue](https://github.com/statmike/bigquery-data-science/issues) first to discuss scope and placement.
- Review [`skills/PLANS.md`](skills/PLANS.md), [`bigquery-ml/PLANS.md`](bigquery-ml/PLANS.md), and [`bigquery-ai/PLANS.md`](bigquery-ai/PLANS.md) for the authoring conventions and monthly BigQuery release-notes audit procedure.

## The Verification Gate

Run the full verification suite from the repository root before submitting a pull request (this is the exact gate that `.github/workflows/ci.yml` runs across Python 3.11, 3.12, and 3.13):

```bash
uv run ruff format --check src tests && \
  uv run ruff check src tests && \
  uv run mypy src && \
  uv run pytest -q && \
  uv run bigquery-data-science sweep && \
  python3 architectures/headers/sync_headers.py --check && \
  ./scripts/check_install.sh
```

- **Formatted, Linted & Typed:** `ruff format --check src tests`, `ruff check src tests`, and `mypy src` (strict mode) must exit with zero errors.
- **Tested:** `uv run pytest -q` runs the offline unit test suite covering version parity, README link rewriting, `uv.lock` public index hygiene, the skill installer, catalog `lookup`/`search`/`triage`, the stdio MCP server, and all maintainer tooling checks.
- **Skills & Reference Sweep:** `uv run bigquery-data-science sweep` validates all 4 skills (`validate --all`), markdown links and `#anchors` (`check-links`, including `guides/*.md`), `RESOURCES.md` coverage (`check-reference`), H2-sliced syntax cards (`check-syntax-sync`), model version pins (`check-pinned-models`), extracted notebook narratives (`check-narratives`), status labels (`check-status-labels`), bidirectional cross-references (`check-crossrefs`), numeric prose claims (`check-notebook-claims`), code-cell output hygiene (`sanitize-notebooks --check`), Markdown/Mermaid compilation and prose style guardrails (`check-markdown`), `.ipynb` $\to$ `.sql` companion parity & static SQL review (`check-sql-companions`), and count, workflow-index, and visual parity (`check-counts`).
- **Headers:** `python3 architectures/headers/sync_headers.py --check` verifies all 124 notebooks and 22 domain markdown files carry current `statmike/bigquery-data-science` headers (`guides/` is excluded to keep practitioner guides clean GitHub-native Markdown).
- **Cold-Install Smoke Gate:** `./scripts/check_install.sh` builds the wheel and sdist via `uv build`, verifies the wheel is `< 2.0 MB` with zero `.ipynb` files, installs it into an isolated virtualenv, and exercises the CLI and stdio MCP server.
- **Optional Local Pre-Commit Hooks:** Run `uv run pre-commit install` once after cloning to run `ruff format --check`, `ruff check`, `mypy`, and `bigquery-data-science sweep` automatically on `git commit` (configured in [`.pre-commit-config.yaml`](.pre-commit-config.yaml)).

## Public-Repository & Credential Hygiene

Every contribution must follow these security and privacy rules:

- **Application Default Credentials (ADC) only:** Never load or commit service account JSON key files (`*-key.json`, `*.json.key`, `service-account*.json`). Notebooks and scripts authenticate exclusively via Application Default Credentials (`gcloud auth application-default login` locally or attached service accounts in Google Cloud runtimes).
- **Zero proprietary or customer data:** Never include customer names, internal hostnames, credentials, or hardcoded live personal/internal GCP project IDs in tracked code or configs. Run `uv run bigquery-data-science sanitize-notebooks --fix` after interactive notebook runs to redact project IDs/numbers, service-account numbers, local workstation paths (`<repo>/...`, `<home>/...`), and tokens strictly inside code-cell `outputs` without touching code cells, markdown cells, or binary images.
- **Self-contained, reproducible workflows:** Notebooks rely on public datasets (`bigquery-public-data.*`), synthetic data generated in-notebook, or resources created by the workflow's own setup steps.

## Authoring, Readability & Visual Standards

To keep `bigquery-data-science` easy for humans to read and deterministic for agents to consume, all contributions follow four authoring rules:

1. **100% Additive & Backward-Compatible Changes:**
   - Do not remove or incompatibly alter existing CLI subcommands, positional arguments, flags, MCP tool names/schemas, Python exports (`bigquery_data_science.__all__`), or skill paths (`skills/<name>/{SKILL.md,reference,syntax,narrative}`).
   - Add new CLI capabilities via opt-in flags, and add new BigQuery features to existing notebooks/SQL scripts as additional numbered steps or examples rather than deleting foundational examples.
2. **Simple Code & Simple English:**
   - **Python & SQL:** Prefer flat control flow, descriptive identifiers, named module-level constants instead of magic literals, full type annotations (`mypy --strict`), and small single-purpose functions. SQL scripts should use clear CTE stages and brief inline comments explaining *why* options are set.
   - **Prose:** Open every section with a plain-English summary (*what it does, when to use it, and what it requires*) before diving into syntax tables or edge cases. Prefer short sentences and comparison tables over dense paragraphs (see [Writing Style & Plain-English Guide](#writing-style--plain-english-guide)).
3. **Vertical-First Mermaid Diagrams (`flowchart TD`, `.md` files only):**
   - Wide horizontal diagrams (`flowchart LR` or rows with 4+ nodes side-by-side) force GitHub and Markdown viewers to shrink the entire SVG to fit the page width, making node text tiny and hard to read.
   - Always orient the primary flow **vertically (`flowchart TD`)**, keep horizontal width to **at most 3 nodes per rank** (stacking larger sets into vertical `subgraph` blocks), wrap node labels at ~35–45 characters using `<br/>`, and quote labels containing parentheses or brackets (`id["Label (Detail)"]`).
   - Keep ` ```mermaid ` blocks strictly in `.md` files (`README.md`, `PLANS.md`, `skills/*/reference/*.md`) — never inside `.ipynb` markdown cells, where GitHub and Colab notebook viewers render Mermaid source as raw text (enforced mechanically by `check-markdown`). Use native Markdown tables or numbered stage lists inside notebooks instead.
4. **Clean Markdown, Mermaid & Table Compilation:**
   - Every Markdown file and notebook Markdown cell must render cleanly on GitHub: balanced code fences, valid GFM table delimiter rows with matching column counts across every row, no unescaped `|` characters inside table cells, and 100% resolved relative links and `#anchors`.

## Writing Style & Plain-English Guide

Write for a busy human practitioner first. Clear, structured prose helps human readers scan quickly and gives AI agents cleaner context at the same time.

### Core Rules

1. **Open with the problem and takeaway:**
   - Start every page, section, and workflow with *what problem it solves*, *when to use it*, and *the core takeaway* in plain English before showing SQL syntax, options, or benchmark metrics.
   - Prefer two short, direct sentences over one clause-stacked sentence with four parentheticals.
2. **Match detail density to the reading layer:**
   - **Landing READMEs & `workflows/README.md`:** Target **30–60 words** and **at most 3 parentheticals** per workflow table row (`check-markdown` enforces a hard ceiling of **85 visible words** per data row in `bigquery-ml/workflows/README.md` and `bigquery-ai/workflows/README.md`). Name the problem, the SQL pattern, and **1–2 headline proof numbers**; keep intermediate splits and full decimal tables inside the notebook.
   - **Practitioner guides (`guides/*.md`):** Human-facing cross-hub reading tracks excluded from `sync_headers.py` and the PyPI wheel. They are checked automatically by `check-links` (via `sweep`) and `check-markdown` (fences, GFM tables, vertical Mermaid, zero editorial history, and zero prose exclamation marks), and must not hardcode volatile global repository counts.
   - **Lens 2 skill guides (`skills/*/reference/*.md`):** Write **2–3 crisp sentences** per pattern covering when to choose it, the critical SQL gotcha, and the headline proof. Avoid run-on sentences packed with 15+ floats.
   - **Notebook markdown cells (`.ipynb` and Lens 4 `skills/*/narrative/*.md`):** Use conversational, textbook-clear narration that explains *why* a step exists before each code cell and interprets *what the output means* right after, without re-reciting whole tables already displayed above. Every cited high-precision number must match an executed cell output (`check-notebook-claims`).
3. **Define acronyms on first use and use plain-English names:**
   - Spell out technical terms before abbreviating in human-facing prose: *out-of-time* before `OOT`, *point-in-time* before `PIT`, *Expected Calibration Error* before `ECE`, *Jensen-Shannon divergence* before `JSD`, and *Precision-Recall AUC* before `PR-AUC`. Write *per-transaction* instead of `per-tx`.
   - Replace internal experiment shorthand such as `Arm A` / `Arm B` in READMEs and skill guides with plain descriptions (for example, *leaky latest-row join* vs. *honest point-in-time join*).
4. **Keep a calm, evidence-first voice:**
   - Let measured numbers speak for themselves: zero hype, zero customer or brand names, and zero exclamation marks (`` `!` ``) in reader-facing prose (enforced mechanically by `check-markdown`).
   - Write every notebook, README, and skill guide in present tense as a self-contained artifact. Keep internal build-phase labels (`Wave A`–`Wave D`) and draft or retraction history (`earlier draft`, `earlier version of this notebook`, `revised after retesting`) strictly inside `PLANS.md` and `CHANGELOG.md` (enforced by `check-markdown`).

### Before / After Examples

**1. Landing-page workflow table row**

- **Before** (dense acronyms, stacked parentheticals, every intermediate metric):
  > Chronological 80/20 OOT hybrid cascade (56,962 rows, 75 frauds, 0.13% prevalence): Stage-1 `BOOSTED_TREE_CLASSIFIER` (`auto_class_weights = TRUE`, 4.3x inflation) + inline SQL Bayes recalibration (Brier -33.4%, log loss -41.4%) clears 98% of traffic at $0.00 AI tokens and routes only the Top 2% grey zone (1,139 rows, 85.3% capture, 64/75 frauds) to `TabFM 1.1` (`n_ensembles => 1`), reaching `PR-AUC = 0.7899` and `Brier = 0.000431` at 25.6x lower live spend (49.7x at 10M rows, per-tx cost).
- **After** (scannable plain English, 1–2 headline proof numbers):
  > Two-stage out-of-time fraud filter pairing a fast `BOOSTED_TREE_CLASSIFIER` with `TabFM 1.1`. Inline SQL Bayes recalibration clears 98% of transactions at zero AI token cost and routes only the top 2% uncertain rows to `TabFM 1.1`, reaching `0.7899` Precision-Recall AUC at `25.6x` lower token spend.

**2. Skill Playbook / guide summary**

- **Before** (single run-on metric wall with bare acronyms and arm labels):
  > Live proof in `unstructured_feature_store.ipynb` shows `ARRAY<FLOAT64>` + `ignore_feature_nulls => TRUE` wipes 1,002/1,177 (85.1%) sparse embeddings while two-table PIT `LEFT JOIN` keeps 0 wipes and 223 cold-start rows, lifting OOT ROC-AUC to 0.8318, PR-AUC to 0.7498, and F1 to 0.6207 vs. leaky Arm A (0.4626 F1) with 0.0 `ML.FEATURES_AT_TIME` parity.
- **After** (two clear sentences with the critical SQL gotcha and headline proof):
  > Store dense tabular features and sparse text embeddings in separate tables joined with `LEFT JOIN` so point-in-time retrieval never overwrites `ARRAY<FLOAT64>` vectors with empty arrays under `ignore_feature_nulls => TRUE`. On held-out evaluation, the honest point-in-time join reaches `0.8318` ROC-AUC and `0.6207` F1 compared to `0.4626` F1 for a leaky latest-row join.

## Releasing

Releases are published to TestPyPI and PyPI via GitHub Actions OIDC Trusted Publishing ([`.github/workflows/release.yml`](.github/workflows/release.yml)) whenever a `v*` tag is pushed.

### Semantic Versioning (`X.Y.Z`)

- **Major (`X.0.0`) — Skills architecture, names & structural contract shifts:**
  - Changes in skills layout, naming, or hierarchy (`skills/`), packaging changes, or removing/incompatibly changing CLI subcommands, MCP tool schemas, or Python library public exports.
- **Minor (`X.Y.0`) — Multi-area monthly sweeps & capability rollouts:**
  - Multi-area updates spanning monthly upstream sweeps: adding new notebooks, workflows, foundation models, options, and synchronized 4-lens skill updates.
- **Patch (`X.Y.Z`) — Targeted single-area updates & fixes:**
  - Targeted single-area updates, isolated bug fixes, typo fixes, or individual notebook adjustments.

### 1. Version Bump & Changelog Lockstep

Stamp the new version across all lockstep locations (`pyproject.toml`, `src/bigquery_data_science/__init__.py`, `CITATION.cff`, `plugin.json`, `.claude-plugin/marketplace.json`, `skills/*/SKILL.md`, `skills/*/skill.manifest.json`, and `tests/test_packaging.py`) with a single command:

```bash
uv run bigquery-data-science bump-version X.Y.Z
```

Then add the `## [X.Y.Z] - YYYY-MM-DD` section to `CHANGELOG.md`, re-lock with `UV_NO_CONFIG=1 uv lock`, and run the full verification gate above (or `uv run bigquery-data-science bump-version --check`).

### 2. Pre-Release Verification on TestPyPI (`vX.Y.Zrc1`)

1. Push an annotated release-candidate tag on `main`:
   ```bash
   git tag -a vX.Y.Zrc1 -m "Release candidate vX.Y.Zrc1"
   git push origin vX.Y.Zrc1
   ```
2. `.github/workflows/release.yml` verifies `vX.Y.Zrc1` matches `pyproject.toml` base version `X.Y.Z`, dynamically stamps `X.Y.Zrc1` in the build runner, and publishes to TestPyPI (`testpypi` environment).
3. Verify the TestPyPI package in an isolated environment:
   ```bash
   UV_NO_CONFIG=1 uvx \
     --index-url https://test.pypi.org/simple/ \
     --extra-index-url https://pypi.org/simple/ \
     --from bigquery-data-science==X.Y.Zrc1 \
     bigquery-data-science list
   ```

### 3. Production Release on PyPI (`vX.Y.Z`)

1. Push the annotated production tag on `main`:
   ```bash
   git tag -a vX.Y.Z -m "Release vX.Y.Z"
   git push origin vX.Y.Z
   ```
2. Approve the `pypi` GitHub Environment deployment in GitHub Actions (`statmike` reviewer gate) to publish to PyPI and automatically create the GitHub Release with `dist/*` attached.

### 4. Patch / Hotfix Releases & CI Refusals

- For patch releases (`X.Y.Z+1`), branch from `main` (or from `vX.Y.Z`), apply the fix, bump all lockstep version locations, and tag `vX.Y.Z+1`.
- CI and `release.yml` automatically refuse any build where lockstep version locations disagree, where `README.md` has broken or un-rewritten relative links, where the wheel exceeds `2.0 MB` or contains `.ipynb` files, or where the git tag does not match `pyproject.toml`.

## Contributor License Agreement

Contributions to this project must be accompanied by a [Contributor License Agreement](https://cla.developers.google.com/about) (CLA). You (or your employer) retain the copyright to your contribution; this simply gives permission to use and redistribute your contributions as part of the project.

If you have not already done so, please complete your CLA at <https://cla.developers.google.com/> before submitting a pull request.

## Community guidelines

This project follows [Google's Open Source Community Guidelines](https://opensource.google/conduct/) and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md).

## License

By contributing to `bigquery-data-science`, you agree that your contributions will be licensed under the [Apache License 2.0](LICENSE).

This is not an officially supported Google product. It is built on Google products and is neither endorsed nor supported by Google.
