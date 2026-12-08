# Claude Code Repository Pointer

Read [`AGENTS.md`](AGENTS.md) and [`CONTRIBUTING.md`](CONTRIBUTING.md) before making any edits in this repository.

- [`AGENTS.md`](AGENTS.md) holds the always-on agent contract: plain-English writing rules, notebook markdown-only vs. live-execution discipline, 4-lens sync commands (`sync-syntax`, `sync-narratives`, `manifest`), mandatory verification gates (`ruff`, `mypy`, `pytest`, `sweep`, `sync_headers.py --check`, `scripts/check_install.sh`), and public-repository hygiene.
- [`CONTRIBUTING.md`](CONTRIBUTING.md) is the canonical human guide, including [`## Writing Style & Plain-English Guide`](CONTRIBUTING.md#writing-style--plain-english-guide) with per-layer density budgets and Before/After examples.
- Domain authoring checklists live in [`skills/PLANS.md`](skills/PLANS.md), [`bigquery-ml/PLANS.md`](bigquery-ml/PLANS.md), and [`bigquery-ai/PLANS.md`](bigquery-ai/PLANS.md).
- Do not bump versions, edit `CHANGELOG.md`, or re-lock `uv.lock` unless explicitly asked to prepare a release.
