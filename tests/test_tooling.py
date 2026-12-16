"""Offline unit and failure-case tests for maintainer verification tooling."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from bigquery_data_science.cli import _count_syntax_cards, main
from bigquery_data_science.tooling.bump_version import (
    bump_version,
    check_version_lockstep,
    validate_semver,
)
from bigquery_data_science.tooling.convert_notebook import convert_notebook
from bigquery_data_science.tooling.count_parity import (
    EXPECTED_PNG_DIMENSIONS,
    check_count_parity,
    compute_repo_counts,
    read_png_dimensions,
)
from bigquery_data_science.tooling.crossrefs import check_crossrefs
from bigquery_data_science.tooling.link_policy import (
    README_ALLOWED_PREFIX,
    README_ALLOWED_PREFIXES,
    check_project,
)
from bigquery_data_science.tooling.manifest import (
    build_manifest,
    check_all_manifests,
    source_projects,
    write_manifest,
)
from bigquery_data_science.tooling.markdown_anchors import (
    anchors_of,
    headings,
    slugify,
)
from bigquery_data_science.tooling.markdown_check import (
    MAX_WORKFLOW_INDEX_ROW_WORDS,
    check_markdown_file,
    check_markdown_files,
    check_markdown_text,
)
from bigquery_data_science.tooling.narrative_drift import (
    check_all_narratives,
    check_skill_narratives,
    sync_all_narratives,
)
from bigquery_data_science.tooling.notebook_claims import check_notebook_claims
from bigquery_data_science.tooling.pinned_models import (
    check_pinned_models,
    find_allow_file,
    is_placeholder,
    load_allow_list,
    load_deprecated_models,
    load_legacy_models,
    load_preferred_defaults,
)
from bigquery_data_science.tooling.reference_structure import check_reference
from bigquery_data_science.tooling.run_notebook import (
    _build_execution_env,
    execute_notebook,
    sanitize_notebook_outputs,
    sanitize_notebooks,
    scrub_output,
)
from bigquery_data_science.tooling.sql_companions import (
    check_sql_companions,
    extract_sql_symbols,
)
from bigquery_data_science.tooling.status_labels import (
    check_status_labels,
    normalize_status,
    parse_namespace_matrix_statuses,
)
from bigquery_data_science.tooling.sync_syntax import (
    MAX_SYNTAX_CARD_BYTES,
    check_syntax_sync,
)
from bigquery_data_science.tooling.validate import validate_all, validate_skill

REPO_ROOT = Path(__file__).resolve().parents[1]
SKILLS_ROOT = REPO_ROOT / "skills"


def test_markdown_anchors_slugify_and_fenced_headings(tmp_path: Path) -> None:
    assert slugify("ML.EVALUATE") == "mlevaluate"
    assert slugify("1. `model_type` Catalog") == "1-model_type-catalog"
    sample = tmp_path / "sample.md"
    sample.write_text(
        "# Title\n\n```sql\n# Not a heading\n```\n\n## Section\n\n## Section\n",
        encoding="utf-8",
    )
    assert headings(sample.read_text(encoding="utf-8")) == [
        (1, "Title"),
        (2, "Section"),
        (2, "Section"),
    ]
    assert anchors_of(sample) == {"title", "section", "section-1"}


def test_validate_all_passes_on_repository_skills() -> None:
    results = validate_all(SKILLS_ROOT)
    assert set(results) == {
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    }
    for name, res in results.items():
        assert res.ok, f"Skill {name} failed validation: {res.errors}"
        assert not res.warnings, f"Skill {name} emitted warnings: {res.warnings}"


def test_validate_skill_rejects_missing_frontmatter_and_broken_link(
    tmp_path: Path,
) -> None:
    bad_skill = tmp_path / "broken-skill"
    bad_skill.mkdir()
    (bad_skill / "SKILL.md").write_text(
        "# No Frontmatter\n\nBroken [link](missing.md).\n",
        encoding="utf-8",
    )
    res = validate_skill(bad_skill)
    assert not res.ok
    assert any("frontmatter" in err for err in res.errors)
    assert any("broken link" in err for err in res.errors)


def test_validate_skill_anchor_link_and_frontmatter_and_budget_rules(
    tmp_path: Path,
) -> None:
    skill_dir = tmp_path / "Invalid_Claude_Skill"
    (skill_dir / "reference").mkdir(parents=True)
    long_name = "Invalid_Claude_" + ("a" * 60)
    body_lines = "\n".join(f"Line {i}" for i in range(510))
    (skill_dir / "SKILL.md").write_text(
        f"---\nname: {long_name}\ndescription: >-\n  Multiline description text.\n---\n"
        f"# Title\n\nBroken [anchored link](missing-doc.md#section-1).\n{body_lines}\n",
        encoding="utf-8",
    )
    ref_lines = "\n".join(f"Ref line {i}" for i in range(110))
    (skill_dir / "reference" / "guide.md").write_text(
        f"# Guide Without TOC\n\n{ref_lines}\n",
        encoding="utf-8",
    )
    res = validate_skill(skill_dir)
    assert not res.ok
    assert any("exceeds 64 chars" in err for err in res.errors)
    assert any("lowercase letters/digits/hyphens" in err for err in res.errors)
    assert any("claude" in err for err in res.errors)
    assert any("missing-doc.md#section-1" in err for err in res.errors)
    assert len(res.warnings) == 2


def test_validate_skill_rejects_oversized_syntax_card(tmp_path: Path) -> None:
    skill_dir = tmp_path / "oversized-skill"
    (skill_dir / "syntax").mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(
        "---\nname: oversized-skill\ndescription: Valid description.\n---\n# Title\n",
        encoding="utf-8",
    )
    (skill_dir / "syntax" / "huge.md").write_text(
        "# Huge\n\n" + ("x" * (MAX_SYNTAX_CARD_BYTES + 500)),
        encoding="utf-8",
    )
    res = validate_skill(skill_dir)
    assert not res.ok
    assert any("exceeds" in err for err in res.errors)


def test_check_syntax_sync_passes_and_detects_drift_and_orphans(
    tmp_path: Path,
) -> None:
    from bigquery_data_science.tooling.sync_syntax import (
        build_syntax_cards_for_domain,
        sync_skill_syntax,
    )

    assert (SKILLS_ROOT / "bigquery-ai" / "syntax" / "aichunk_document.md").is_file()
    assert (SKILLS_ROOT / "bigquery-ai" / "syntax" / "aitranslate.md").is_file()
    assert check_syntax_sync(SKILLS_ROOT, REPO_ROOT) == []

    tmp_skills = tmp_path / "skills"
    shutil.copytree(SKILLS_ROOT, tmp_skills)
    sync_skill_syntax(tmp_skills / "bigquery-ml", REPO_ROOT)
    target = tmp_skills / "bigquery-ai" / "syntax" / "aigenerate.md"
    target.write_text("# Drifted\n\nModified content.\n", encoding="utf-8")
    orphan = tmp_skills / "bigquery-ai" / "syntax" / "orphan-card.md"
    orphan.write_text("# Orphan\n", encoding="utf-8")
    errors = check_syntax_sync(tmp_skills, REPO_ROOT)
    assert any("aigenerate.md" in err for err in errors)
    assert any("orphan-card.md" in err for err in errors)

    # Resyncing removes the orphan card and restores aigenerate.md
    sync_skill_syntax(tmp_skills / "bigquery-ai", REPO_ROOT)
    assert not orphan.exists()
    assert check_syntax_sync(tmp_skills, REPO_ROOT) == []

    # Oversized H2 section raises ValueError during card slicing
    fake_repo = tmp_path / "fake_repo"
    (fake_repo / "bigquery-ai" / "reference").mkdir(parents=True)
    (fake_repo / "bigquery-ai" / "reference" / "big.md").write_text(
        "# Big Ref\n\n## Huge Section\n\n" + ("y" * (MAX_SYNTAX_CARD_BYTES + 500)),
        encoding="utf-8",
    )
    try:
        build_syntax_cards_for_domain(fake_repo, "bigquery-ai")
        raise AssertionError("Expected ValueError on >= 25 KB H2 section")
    except ValueError as exc:
        assert "byte limit" in str(exc)


def test_convert_notebook_and_narrative_drift_detection(tmp_path: Path) -> None:
    results = check_all_narratives(SKILLS_ROOT, REPO_ROOT)
    if not all(r.ok for r in results.values()):
        staged_skills = tmp_path / "staged_skills_sync"
        shutil.copytree(SKILLS_ROOT, staged_skills)
        sync_all_narratives(staged_skills, REPO_ROOT)
        results = check_all_narratives(staged_skills, REPO_ROOT)
    assert results["bigquery-ml"].checked == 69
    assert results["bigquery-ai"].checked == 51
    assert results["bigquery-ml"].ok
    assert results["bigquery-ai"].ok
    assert not (SKILLS_ROOT / "bigquery-ai" / "narrative" / "overview.md").exists()

    converted = convert_notebook(
        REPO_ROOT / "bigquery-ml" / "models" / "arima_plus" / "arima_plus.ipynb",
        REPO_ROOT / "bigquery-ml",
    )
    assert converted.startswith("> **Source (`statmike/bigquery-data-science`):**")
    assert "<!--- header table --->" not in converted

    # Negative drift test + missing and ambiguous source notebook tests
    tmp_skill = tmp_path / "bigquery-ml"
    shutil.copytree(SKILLS_ROOT / "bigquery-ml", tmp_skill)
    nar_file = tmp_skill / "narrative" / "arima_plus.md"
    nar_file.write_text(
        nar_file.read_text(encoding="utf-8") + "\nDrifted line.\n",
        encoding="utf-8",
    )
    (tmp_skill / "narrative" / "nonexistent_topic_xyz.md").write_text(
        "# Missing Source\n",
        encoding="utf-8",
    )
    # Remove narrative_sources mapping so feature_store.md becomes ambiguous
    mf_path = tmp_skill / "skill.manifest.json"
    mf_data = json.loads(mf_path.read_text(encoding="utf-8"))
    mf_data["narrative_sources"] = {}
    mf_path.write_text(json.dumps(mf_data), encoding="utf-8")

    drift = check_skill_narratives(tmp_skill, REPO_ROOT)
    assert drift is not None and not drift.ok
    assert "arima_plus.md" in drift.stale
    assert any("nonexistent_topic_xyz.md" in msg for msg in drift.missing_source)
    assert any("ambiguous" in msg for msg in drift.missing_source)


def test_link_policy_passes_on_domains_and_rejects_broken_anchor_or_escape(
    tmp_path: Path,
) -> None:
    ml_res = check_project(
        REPO_ROOT / "bigquery-ml",
        [REPO_ROOT / "bigquery-ai"],
        REPO_ROOT,
    )
    ai_res = check_project(
        REPO_ROOT / "bigquery-ai",
        [REPO_ROOT / "bigquery-ml"],
        REPO_ROOT,
    )
    assert ml_res.ok, [v.format(REPO_ROOT / "bigquery-ml") for v in ml_res.violations]
    assert ai_res.ok, [v.format(REPO_ROOT / "bigquery-ai") for v in ai_res.violations]

    # Negative test: broken anchor + escaping link
    proj = tmp_path / "subproj"
    proj.mkdir()
    (tmp_path / "outside.md").write_text("# Outside\n", encoding="utf-8")
    (proj / "page.md").write_text(
        "# Real Heading\n\nSee [bad anchor](#missing-anchor) and [escape](../outside.md).\n",
        encoding="utf-8",
    )
    bad_res = check_project(proj, [], tmp_path)
    assert not bad_res.ok
    kinds = {v.kind for v in bad_res.violations}
    assert "anchor" in kinds and "link" in kinds


def test_link_policy_supports_guides_and_rejects_broken_targets_or_anchors(
    tmp_path: Path,
) -> None:
    assert README_ALLOWED_PREFIX == "skills"
    assert README_ALLOWED_PREFIXES == ("skills", "guides")

    repo = tmp_path / "repo"
    (tmp_path / "outside.md").write_text("# Outside\n", encoding="utf-8")
    (repo / "bigquery-ml" / "workflows").mkdir(parents=True)
    (repo / "bigquery-ai" / "workflows").mkdir(parents=True)
    (repo / "skills" / "bigquery-ml").mkdir(parents=True)
    (repo / "guides").mkdir(parents=True)

    (repo / "README.md").write_text("# Repository Home\n\n## Overview\n", encoding="utf-8")
    (repo / "pyproject.toml").write_text('[project]\nname = "demo"\n', encoding="utf-8")
    (repo / "skills" / "bigquery-ml" / "SKILL.md").write_text("# BigQuery ML\n", encoding="utf-8")
    (repo / "bigquery-ai" / "workflows" / "demo.md").write_text(
        "# Demo Workflow\n\n## Results\n",
        encoding="utf-8",
    )
    (repo / "guides" / "README.md").write_text(
        "# Practitioner Guides\n\n[Home](../README.md)\n",
        encoding="utf-8",
    )
    (repo / "bigquery-ml" / "README.md").write_text(
        "# BigQuery ML\n\n"
        "See [Practitioner Guides](../guides/README.md) and "
        "[Skill](../skills/bigquery-ml/SKILL.md).\n",
        encoding="utf-8",
    )
    (repo / "bigquery-ml" / "workflows" / "README.md").write_text(
        "# BigQuery ML Workflows\n\nSee [Practitioner Guides](../../guides/README.md).\n",
        encoding="utf-8",
    )

    ml_result = check_project(repo / "bigquery-ml", [repo / "bigquery-ai"], repo)
    assert ml_result.ok, [
        violation.format(repo / "bigquery-ml") for violation in ml_result.violations
    ]

    forecasting_guide = repo / "guides" / "forecasting.md"
    valid_guide_text = (
        "[All Guides](README.md) · [Repository Home](../README.md#overview)\n\n"
        "- [BigQuery ML](../bigquery-ml/README.md)\n"
        "- [Demo Workflow](../bigquery-ai/workflows/demo.md#results)\n"
        "- [ML Skill](../skills/bigquery-ml/SKILL.md)\n"
    )
    forecasting_guide.write_text(valid_guide_text, encoding="utf-8")

    guide_siblings = [repo / "bigquery-ml", repo / "bigquery-ai", repo / "skills"]
    guides_result = check_project(repo / "guides", guide_siblings, repo)
    assert guides_result.ok, [
        violation.format(repo / "guides") for violation in guides_result.violations
    ]
    assert guides_result.scanned == 2

    forecasting_guide.write_text(
        valid_guide_text
        + "- [Broken Target](../bigquery-ai/workflows/missing.md)\n"
        + "- [Broken Anchor](../README.md#missing-section)\n"
        + "- [Outside Escape](../../outside.md)\n"
        + "- [Disallowed Internal](../pyproject.toml)\n",
        encoding="utf-8",
    )
    bad_guides_result = check_project(repo / "guides", guide_siblings, repo)
    assert not bad_guides_result.ok
    reasons = {violation.reason for violation in bad_guides_result.violations}
    assert "link target does not exist" in reasons
    assert "no heading matches this anchor" in reasons
    assert "points outside the repository" in reasons
    assert "points elsewhere in the repository" in reasons


def test_reference_structure_passes_and_rejects_orphan_page(
    tmp_path: Path,
) -> None:
    assert check_reference(REPO_ROOT / "bigquery-ml").ok
    assert check_reference(REPO_ROOT / "bigquery-ai").ok

    proj = tmp_path / "proj"
    (proj / "reference").mkdir(parents=True)
    (proj / "RESOURCES.md").write_text("# Resources\n", encoding="utf-8")
    (proj / "reference" / "orphan-page.md").write_text("# Orphan Page\n", encoding="utf-8")
    bad_ref = check_reference(proj)
    assert not bad_ref.ok
    assert any("orphan-page.md" in err for err in bad_ref.errors)


def test_pinned_models_passes_and_rejects_unpinned_model(
    tmp_path: Path,
) -> None:
    assert is_placeholder("PROJECT_ID")
    assert is_placeholder("https://us-central1-aiplatform.googleapis.com/v1/x")
    assert not is_placeholder("gemini-3.8-flash")

    allow_file = find_allow_file(REPO_ROOT / ".agents" / "skills")
    assert allow_file is not None
    allowed_ml = load_allow_list(allow_file, REPO_ROOT / "bigquery-ml", REPO_ROOT)
    assert check_pinned_models(REPO_ROOT / "bigquery-ml", allowed_ml).ok
    allowed = load_allow_list(allow_file, REPO_ROOT / "bigquery-ai", REPO_ROOT)
    assert check_pinned_models(REPO_ROOT / "bigquery-ai", allowed, legacy_models={}).ok

    bad_proj = tmp_path / "bigquery-ai"
    bad_proj.mkdir()
    (bad_proj / "good.sql").write_text(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-3.8-flash');\n"
        "CREATE MODEL m OPTIONS(endpoint = 'https://us-central1-aiplatform.googleapis.com/v1/x');\n",
        encoding="utf-8",
    )
    (bad_proj / "query.sql").write_text(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-1.5-pro-999');\n",
        encoding="utf-8",
    )
    bad_pin = check_pinned_models(bad_proj, allowed)
    assert not bad_pin.ok
    assert len(bad_pin.unlisted) == 1
    assert bad_pin.unlisted[0].value == "gemini-1.5-pro-999"


def test_manifest_generation_and_verification(tmp_path: Path) -> None:
    if check_all_manifests(SKILLS_ROOT) == []:
        manifest_root = SKILLS_ROOT
    else:
        manifest_root = tmp_path / "staged_manifests"
        shutil.copytree(SKILLS_ROOT, manifest_root)
        for sd in sorted(manifest_root.iterdir()):
            if sd.is_dir() and (sd / "SKILL.md").is_file():
                write_manifest(sd)
    assert check_all_manifests(manifest_root) == []
    assert source_projects(manifest_root) == ["bigquery-ai", "bigquery-ml"]

    tmp_skill = tmp_path / "bigquery-ml"
    shutil.copytree(manifest_root / "bigquery-ml", tmp_skill)
    manifest_path, version = write_manifest(tmp_skill, version="0.7.0")
    assert version == "0.7.0"
    committed = json.loads(
        (manifest_root / "bigquery-ml" / "skill.manifest.json").read_text(encoding="utf-8")
    )
    generated = build_manifest(tmp_skill, version="0.7.0")
    assert generated["syntax_files"] == committed["syntax_files"]
    assert generated["narrative_files"] == committed["narrative_files"]


def test_bump_version_and_lockstep_parity_check(tmp_path: Path) -> None:
    assert check_version_lockstep(REPO_ROOT) == []
    assert validate_semver("0.8.1") == "0.8.1"
    assert validate_semver("0.8.1rc1") == "0.8.1rc1"

    try:
        validate_semver("not-a-semver")
        raise AssertionError("Expected ValueError on invalid SemVer string")
    except ValueError as exc:
        assert "Invalid semantic version" in str(exc)

    # Copy lockstep files into an isolated tmp_path repo fixture
    for rel_file in (
        "pyproject.toml",
        "CITATION.cff",
        "plugin.json",
        ".claude-plugin/marketplace.json",
        "src/bigquery_data_science/__init__.py",
        "tests/test_packaging.py",
    ):
        dest = tmp_path / rel_file
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO_ROOT / rel_file, dest)

    for skill_name in (
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    ):
        skill_dest = tmp_path / "skills" / skill_name
        skill_dest.mkdir(parents=True, exist_ok=True)
        for fname in ("SKILL.md", "skill.manifest.json"):
            shutil.copy2(
                REPO_ROOT / "skills" / skill_name / fname,
                skill_dest / fname,
            )

    assert check_version_lockstep(tmp_path) == []

    updated = bump_version(tmp_path, "1.2.3", release_date="2026-10-21")
    assert len(updated) == 14
    assert check_version_lockstep(tmp_path, expected_version="1.2.3") == []
    assert 'date-released: "2026-10-21"' in (tmp_path / "CITATION.cff").read_text(encoding="utf-8")

    # Introduce drift in plugin.json and verify CLI --check fails
    (tmp_path / "plugin.json").write_text(
        json.dumps({"name": "bigquery-data-science", "version": "0.0.1"}),
        encoding="utf-8",
    )
    drift_errors = check_version_lockstep(tmp_path)
    assert any("plugin.json" in err for err in drift_errors)
    assert main(["bump-version", "--check", "--repo-root", str(tmp_path)]) == 1

    # Re-stamp via CLI and verify --check passes
    assert main(["bump-version", "1.2.4", "--repo-root", str(tmp_path)]) == 0
    assert main(["bump-version", "--check", "--repo-root", str(tmp_path)]) == 0


def test_status_labels_passes_on_repo_and_detects_drift(tmp_path: Path) -> None:
    assert normalize_status("GA (GA announced 2025-05-12; Preview since 2024-09)") == "GA"
    assert normalize_status("GA (`mode` Preview)") == "GA / Preview"
    assert normalize_status("Preview (⚠️ offline)") == "Retired"
    assert check_status_labels(REPO_ROOT, SKILLS_ROOT) == []
    assert main(["check-status-labels", "--repo-root", str(REPO_ROOT)]) == 0
    matrix_statuses = parse_namespace_matrix_statuses(
        SKILLS_ROOT / "bigquery-data-science" / "reference" / "namespace-matrix.md"
    )
    for ga_sym in (
        "AI.CHUNK_DOCUMENT",
        "AI.PARSE_DOCUMENT",
        "AI.TRANSLATE",
        "AI.COUNT_TOKENS",
        "AI.IF",
        "AI.SCORE",
        "AI.CLASSIFY",
        "AI.EMBED",
        "AI.SIMILARITY",
    ):
        assert matrix_statuses.get(ga_sym) in ("GA", "GA / Preview"), (
            f"Expected GA status in namespace-matrix for {ga_sym}, "
            f"got {matrix_statuses.get(ga_sym)!r}"
        )

    # Negative fixture with Preview vs GA mismatch
    matrix_dir = tmp_path / "skills" / "bigquery-data-science" / "reference"
    matrix_dir.mkdir(parents=True)
    (matrix_dir / "namespace-matrix.md").write_text(
        "| Symbol | Skill | Category | Connection | Reservation | Status | Walkthrough |\n"
        "| --- | --- | --- | --- | --- | --- | --- |\n"
        "| `AI.AGG` | `bigquery-ai` | Managed | None | OK | Preview | `ai_agg.md` |\n",
        encoding="utf-8",
    )
    ai_dir = tmp_path / "bigquery-ai"
    ai_dir.mkdir(parents=True)
    (ai_dir / "README.md").write_text(
        "| Function | Examples | Type | Status | What It Does |\n"
        "| --- | --- | --- | --- | --- |\n"
        "| `AI.AGG` | [nb](a) | Aggregate | GA | Aggregate |\n",
        encoding="utf-8",
    )
    errs = check_status_labels(tmp_path)
    assert any("AI.AGG" in err for err in errs)
    assert (
        main(
            [
                "check-status-labels",
                str(tmp_path / "skills"),
                "--repo-root",
                str(tmp_path),
            ]
        )
        == 1
    )


def test_crossrefs_passes_on_repo_and_detects_missing_backlink(tmp_path: Path) -> None:
    assert check_crossrefs(REPO_ROOT) == []
    assert main(["check-crossrefs", "--repo-root", str(REPO_ROOT)]) == 0

    wf_dir = tmp_path / "bigquery-ai" / "workflows" / "demo_wf"
    fn_dir = tmp_path / "bigquery-ai" / "functions" / "ai_generate"
    wf_dir.mkdir(parents=True)
    fn_dir.mkdir(parents=True)
    (wf_dir / "demo_wf.ipynb").write_text(
        json.dumps(
            {
                "cells": [
                    {
                        "cell_type": "markdown",
                        "source": [
                            "**Functions used:** "
                            "[`AI.GENERATE`](../../functions/ai_generate/ai_generate.ipynb)\n"
                        ],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (fn_dir / "ai_generate.ipynb").write_text(
        json.dumps(
            {
                "cells": [
                    {
                        "cell_type": "markdown",
                        "source": ["# `AI.GENERATE`\n"],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    errs = check_crossrefs(tmp_path)
    assert any("missing back-link" in err for err in errs)
    assert main(["check-crossrefs", "--repo-root", str(tmp_path)]) == 1


def test_notebook_claims_passes_on_repo_and_detects_unbacked_float(
    tmp_path: Path,
) -> None:
    assert check_notebook_claims(REPO_ROOT, REPO_ROOT) == []
    assert main(["check-notebook-claims", str(REPO_ROOT), "--repo-root", str(REPO_ROOT)]) == 0

    bad_nb = tmp_path / "unbacked.ipynb"
    bad_nb.write_text(
        json.dumps(
            {
                "cells": [
                    {
                        "cell_type": "markdown",
                        "source": ["Measured accuracy was 0.9182736 on the test set.\n"],
                    },
                    {
                        "cell_type": "code",
                        "source": ["print(0.5000000)\n"],
                        "outputs": [{"output_type": "stream", "text": ["0.5000000\n"]}],
                    },
                ]
            }
        ),
        encoding="utf-8",
    )
    errs = check_notebook_claims(bad_nb, tmp_path)
    assert any("0.9182736" in err for err in errs)
    assert main(["check-notebook-claims", str(bad_nb), "--repo-root", str(tmp_path)]) == 1


def test_markdown_check_passes_on_repo_and_rejects_bad_table_fence_and_mermaid(
    tmp_path: Path,
) -> None:
    assert check_markdown_files(REPO_ROOT) == []
    assert main(["check-markdown", "--repo-root", str(REPO_ROOT)]) == 0

    bad_md = (
        "# Sample\n\n"
        "| Col A | Col B |\n"
        "| --- | --- |\n"
        "| `a | b` | extra | third |\n\n"
        "```mermaid\n"
        "flowchart LR\n"
        "    A[Unquoted (Label)] --> B1\n"
        "    A --> B2\n"
        "    A --> B3\n"
        "    A --> B4\n"
        "    subgraph S1\n"
        "```\n\n"
        "```python\n"
        "x = 1\n"
    )
    issues = check_markdown_text(bad_md, "bad.md")
    assert any("unescaped '|'" in iss for iss in issues)
    assert any("GFM table row has 3 columns, expected 2" in iss for iss in issues)
    assert any("flowchart LR" in iss for iss in issues)
    assert any("unquoted parentheses" in iss for iss in issues)
    assert any("exceeding max horizontal width" in iss for iss in issues)
    assert any("unbalanced 'subgraph ... end'" in iss for iss in issues)
    assert any("unclosed code fence" in iss for iss in issues)

    (tmp_path / "bad.md").write_text(bad_md, encoding="utf-8")
    assert main(["check-markdown", "--repo-root", str(tmp_path)]) == 1


def test_run_notebook_executes_headlessly_and_catches_errors(
    tmp_path: Path,
) -> None:
    import nbformat

    nb_mod = nbformat
    nb = nb_mod.v4.new_notebook()
    nb.cells = [
        nb_mod.v4.new_markdown_cell("# Test Notebook"),
        nb_mod.v4.new_code_cell("import os\nprint('cwd:', os.getcwd())\n2 + 2"),
    ]
    nb_path = tmp_path / "sample.ipynb"
    nb_mod.write(nb, nb_path)

    res = execute_notebook(nb_path, kernel_name="python3", timeout_seconds=60)
    assert res.ok and res.executed_cells == 1
    assert main(["run-notebook", str(nb_path), "--kernel", "python3"]) == 0

    executed = nb_mod.read(nb_path, as_version=4)
    assert executed.metadata["kernelspec"]["name"] == "bigquery-data-science"
    assert executed.cells[1].outputs

    # Error notebook test
    err_nb = nb_mod.v4.new_notebook()
    err_nb.cells = [nb_mod.v4.new_code_cell("raise RuntimeError('boom')")]
    err_path = tmp_path / "failing.ipynb"
    nb_mod.write(err_nb, err_path)
    assert main(["run-notebook", str(err_path), "--kernel", "python3"]) == 1


def test_run_notebook_loads_dotenv_and_sanitizes_project_id_outputs(
    tmp_path: Path,
) -> None:
    import nbformat

    nb_mod = nbformat
    (tmp_path / ".env").write_text(
        "GOOGLE_CLOUD_PROJECT=my-secret-test-proj-999\n",
        encoding="utf-8",
    )
    nb = nb_mod.v4.new_notebook()
    nb.cells = [
        nb_mod.v4.new_code_cell(
            "import os\n"
            "proj = os.environ.get('GOOGLE_CLOUD_PROJECT', 'unset')\n"
            "print(f'Active project: {proj}.bq_ml')\n"
            "f'table: {proj}.bq_ml.sample'"
        )
    ]
    nb_path = tmp_path / "dotenv_sanitize.ipynb"
    nb_mod.write(nb, nb_path)

    res = execute_notebook(nb_path, kernel_name="python3", timeout_seconds=60)
    assert res.ok
    assert res.sanitized_outputs >= 1

    saved_text = nb_path.read_text(encoding="utf-8")
    assert "my-secret-test-proj-999" not in saved_text
    assert "your-gcp-project-id.bq_ml" in saved_text

    # Direct unit test of sanitize_notebook_outputs on error + display_data
    err_nb = nb_mod.v4.new_notebook()
    cell = nb_mod.v4.new_code_cell("pass")
    cell.outputs = [
        nb_mod.v4.new_output(
            "display_data",
            data={"text/html": "<div>proj-123-abc.bq_ml</div>"},
        ),
        nb_mod.v4.new_output(
            "error",
            ename="NotFound",
            evalue="Project proj-123-abc not found",
            traceback=["File 'x.py': proj-123-abc failed"],
        ),
    ]
    err_nb.cells = [cell]
    count = sanitize_notebook_outputs(err_nb, ["proj-123-abc"])
    assert count == 2
    dumped = nb_mod.writes(err_nb)
    assert "proj-123-abc" not in dumped
    assert "your-gcp-project-id" in dumped


def test_sql_companions_and_single_source_pinned_models(
    tmp_path: Path,
) -> None:
    from bigquery_data_science import catalog

    # P4.4: Single-source pinned-models.json (no duplicate _DEFAULT_ALLOWED_MODELS)
    assert not hasattr(catalog, "_DEFAULT_ALLOWED_MODELS")

    # P4.3: SQL comment stripping and placeholder filtering in review_sql
    commented_sql = (
        "-- Note: there is no standalone HYBRID_SEARCH TVF\n"
        "/* Also ignore AI.PARSE_DOCUMENT inside block comments */\n"
        "SELECT * FROM AI.FORECAST(\n"
        "  TABLE `bq_ai_functions.sales`,\n"
        "  data_col => 'sales',\n"
        "  timestamp_col => 'dt',\n"
        "  model => 'TimesFM 2.5'\n"
        ")\n"
    )
    rev = catalog.review_sql(commented_sql, skills_dir=SKILLS_ROOT)
    assert rev.ok
    assert "HYBRID_SEARCH" not in rev.detected_symbols

    # P4.2 & P4.3: Repo-wide check-sql-companions passes across all 87 .sql files
    assert check_sql_companions(REPO_ROOT, SKILLS_ROOT) == []
    assert (
        main(
            [
                "check-sql-companions",
                str(SKILLS_ROOT),
                "--repo-root",
                str(REPO_ROOT),
            ]
        )
        == 0
    )

    # Synthetic failure cases: missing .sql companion, missing primary symbol, retired SQL
    fn_dir = tmp_path / "bigquery-ai" / "functions" / "ai_forecast"
    fn_dir.mkdir(parents=True)
    nb_payload = {
        "cells": [
            {
                "cell_type": "code",
                "source": [
                    "SELECT * FROM AI.FORECAST(TABLE `t`, data_col => 'y', "
                    "timestamp_col => 'ts', model => 'TimesFM 2.5')"
                ],
                "outputs": [],
            }
        ]
    }
    nb_file = fn_dir / "ai_forecast.ipynb"
    nb_file.write_text(json.dumps(nb_payload), encoding="utf-8")

    # 1. Missing .sql companion
    errs_missing = check_sql_companions(tmp_path, SKILLS_ROOT)
    assert any("missing paired SQL companion" in e for e in errs_missing)

    # 2. Present .sql companion but missing primary symbol AI.FORECAST and using legacy TVF syntax
    sql_file = fn_dir / "ai_forecast.sql"
    sql_file.write_text(
        "SELECT * FROM AI.PARSE_DOCUMENT(TABLE `docs`);\n",
        encoding="utf-8",
    )
    errs_bad_sql = check_sql_companions(tmp_path, SKILLS_ROOT)
    assert any("LEGACY_PARSE_DOCUMENT_TVF" in e for e in errs_bad_sql)
    assert any("missing primary symbol 'AI.FORECAST'" in e for e in errs_bad_sql)
    assert (
        main(
            [
                "check-sql-companions",
                str(SKILLS_ROOT),
                "--repo-root",
                str(tmp_path),
            ]
        )
        == 1
    )
    assert "AI.FORECAST" in extract_sql_symbols("SELECT * FROM AI.FORECAST(TABLE `t`)")


def test_build_execution_env_sets_quota_project_from_dotenv_and_preserves_override(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.delenv("GOOGLE_CLOUD_QUOTA_PROJECT", raising=False)

    nb_dir = tmp_path / "sub"
    nb_dir.mkdir()
    (tmp_path / ".env").write_text(
        "GOOGLE_CLOUD_PROJECT=my-test-proj-001\n",
        encoding="utf-8",
    )

    env = _build_execution_env(nb_dir)
    assert env["GOOGLE_CLOUD_PROJECT"] == "my-test-proj-001"
    assert env["GOOGLE_CLOUD_QUOTA_PROJECT"] == "my-test-proj-001"

    # Empty or placeholder GOOGLE_CLOUD_QUOTA_PROJECT in os.environ falls back to project_id
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", "")
    assert _build_execution_env(nb_dir)["GOOGLE_CLOUD_QUOTA_PROJECT"] == "my-test-proj-001"
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", "   ")
    assert _build_execution_env(nb_dir)["GOOGLE_CLOUD_QUOTA_PROJECT"] == "my-test-proj-001"
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", "your-gcp-project-id")
    assert _build_execution_env(nb_dir)["GOOGLE_CLOUD_QUOTA_PROJECT"] == "my-test-proj-001"

    # Explicit environment GOOGLE_CLOUD_QUOTA_PROJECT wins over fallback
    monkeypatch.setenv("GOOGLE_CLOUD_QUOTA_PROJECT", "custom-quota-proj-002")
    env_override = _build_execution_env(nb_dir)
    assert env_override["GOOGLE_CLOUD_QUOTA_PROJECT"] == "custom-quota-proj-002"

    # Explicit .env GOOGLE_CLOUD_QUOTA_PROJECT wins when os.environ is unset
    monkeypatch.delenv("GOOGLE_CLOUD_QUOTA_PROJECT", raising=False)
    (tmp_path / ".env").write_text(
        "GOOGLE_CLOUD_PROJECT=my-test-proj-001\nGOOGLE_CLOUD_QUOTA_PROJECT=dotenv-quota-proj-003\n",
        encoding="utf-8",
    )
    env_dotenv_quota = _build_execution_env(nb_dir)
    assert env_dotenv_quota["GOOGLE_CLOUD_QUOTA_PROJECT"] == "dotenv-quota-proj-003"


def test_scrub_output_and_sanitize_notebook_outputs_project_numbers() -> None:
    import nbformat

    raw = (
        "URI1: projects/123456789012/locations/us-central1/endpoints/gemini-2.5-flash\n"
        "URI2: projects/98765432109/locations/us/processors/proc1\n"
        "URI3: projects/1234567890123/datasets/ds1\n"
        "SA1: bqcx-123456789012-abcd@gcp-sa-bigquery-condel.iam.gserviceaccount.com\n"
        "SA2: service-123456789012@gcp-sa-aiplatform.iam.gserviceaccount.com\n"
        "Keep10: projects/1234567890/x Keep14: projects/12345678901234/x\n"
        "Epoch: 1730500000123 Float: 0.123456789012 Proj: my-demo-proj-777"
    )
    scrubbed = scrub_output(raw, ["my-demo-proj-777"])
    assert scrubbed != raw
    assert "projects/000000000000/locations/us-central1" in scrubbed
    assert "projects/000000000000/locations/us/processors/proc1" in scrubbed
    assert "projects/000000000000/datasets/ds1" in scrubbed
    assert "bqcx-000000000000-abcd@gcp-sa-bigquery-condel.iam.gserviceaccount.com" in scrubbed
    assert "service-000000000000@gcp-sa-aiplatform.iam.gserviceaccount.com" in scrubbed
    assert "projects/1234567890/x" in scrubbed
    assert "projects/12345678901234/x" in scrubbed
    assert "1730500000123" in scrubbed
    assert "0.123456789012" in scrubbed
    assert "your-gcp-project-id" in scrubbed
    assert "123456789012" not in scrubbed.replace("0.123456789012", "").replace(
        "12345678901234", ""
    )

    # Idempotency check on already-scrubbed text and ANSI color sequences
    rescrubbed = scrub_output(scrubbed, ["my-demo-proj-777"])
    assert rescrubbed == scrubbed

    ansi_raw = (
        "\x1b[31mbqcx-123456789012-abcd@gcp-sa-bigquery-condel.iam.gserviceaccount.com\x1b[0m "
        "\x1b[33mservice-123456789012@gcp-sa-aiplatform.iam.gserviceaccount.com\x1b[0m "
        "\x1b[36mprojects/123456789012\x1b[0m "
        "https://bigquery.googleapis.com/bigquery/v2/projects/123456789012?prettyPrint=false"
    )
    ansi_scrubbed = scrub_output(ansi_raw, [])
    assert "123456789012" not in ansi_scrubbed
    assert "bqcx-000000000000-abcd@" in ansi_scrubbed
    assert "service-000000000000@" in ansi_scrubbed
    assert "projects/000000000000\x1b[0m" in ansi_scrubbed
    assert "projects/000000000000?prettyPrint=false" in ansi_scrubbed

    # Notebook sanitization works even when targets=[] and scrubs dict keys + output metadata
    nb = nbformat.v4.new_notebook()
    code_cell = nbformat.v4.new_code_cell("pass")
    code_cell.outputs = [
        nbformat.v4.new_output(
            "execute_result",
            data={
                "application/json": {
                    "modelVersion": (
                        "projects/123456789012/locations/us/publishers/google/models/m1"
                    ),
                    "projects/123456789012/locations/us": "key_test",
                    "agents": [
                        "bqcx-123456789012-xy12@gcp-sa-bigquery-condel.iam.gserviceaccount.com",
                        "service-987654321098@gcp-sa-aiplatform.iam.gserviceaccount.com",
                    ],
                }
            },
            metadata={"source_uri": "projects/123456789012/datasets/ds1"},
            execution_count=1,
        ),
        nbformat.v4.new_output(
            "display_data",
            data={"text/plain": ["Endpoint projects/123456789012/locations/us/e1"]},
        ),
    ]
    nb.cells = [code_cell]
    sanitized_count = sanitize_notebook_outputs(nb, [])
    assert sanitized_count == 2
    serialized = nbformat.writes(nb)
    assert "123456789012" not in serialized
    assert "987654321098" not in serialized
    assert "projects/000000000000/locations/us" in serialized
    assert "projects/000000000000/datasets/ds1" in serialized
    assert "bqcx-000000000000-xy12@" in serialized
    assert "service-000000000000@" in serialized


def test_execute_notebook_captures_update_display_data_messages(
    tmp_path: Path,
) -> None:
    import nbformat

    from bigquery_data_science.tooling.run_notebook import execute_notebook

    nb_path = tmp_path / "display_update.ipynb"
    nb = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_code_cell(
                "from IPython.display import display, update_display\n"
                'display({"text/plain": "step 1: projects/123456789012/locations/us"}, '
                'raw=True, display_id="job-1")\n'
                'update_display({"text/plain": "step 2: projects/123456789012/locations/us"}, '
                'raw=True, display_id="job-1")\n'
                'update_display({"text/plain": "orphan update"}, '
                'raw=True, display_id="job-2")\n'
            )
        ]
    )
    nbformat.write(nb, nb_path)
    res = execute_notebook(nb_path, kernel_name="python3", timeout_seconds=60)
    assert res.ok is True
    executed = nbformat.read(nb_path, as_version=4)
    outputs = executed.cells[0].outputs
    assert len(outputs) == 2
    assert outputs[0]["data"]["text/plain"] == "step 2: projects/000000000000/locations/us"
    assert outputs[1]["data"]["text/plain"] == "orphan update"


def test_pinned_models_allows_translation_models_and_flags_retired_preview(
    tmp_path: Path,
) -> None:
    allow_file = find_allow_file(SKILLS_ROOT)
    assert allow_file is not None
    allowed_ai = load_allow_list(allow_file, "bigquery-ai")
    assert {
        "nmt",
        "translation-llm",
        "gemini-3.1-flash-lite",
        "gemini-embedding-2",
    } <= allowed_ai
    assert "gemini-embedding-2-preview" not in allowed_ai
    raw_config = json.loads(allow_file.read_text(encoding="utf-8"))
    assert (
        raw_config.get("deprecated", {}).get("gemini-3.1-flash-lite-preview")
        == "gemini-3.1-flash-lite"
    )

    skill_dir = tmp_path / "bigquery-ai"
    skill_dir.mkdir()
    good_md = skill_dir / "SKILL.md"
    good_md.write_text(
        "```sql\n"
        "SELECT AI.TRANSLATE('hello', 'es', model => 'nmt'),\n"
        "       AI.TRANSLATE('hello', 'fr', model => 'translation-llm');\n"
        "```\n",
        encoding="utf-8",
    )
    assert check_pinned_models(skill_dir, allowed_ai).ok

    bad_md = skill_dir / "retired.md"
    bad_md.write_text(
        "```sql\nCREATE MODEL `p.d.m` OPTIONS (ENDPOINT = 'gemini-3.1-flash-lite-preview');\n```\n",
        encoding="utf-8",
    )
    res = check_pinned_models(skill_dir, allowed_ai)
    assert not res.ok
    assert any(pin.value == "gemini-3.1-flash-lite-preview" for pin in res.unlisted)


def test_pinned_models_accepts_tabfm_versions_and_rejects_unlisted(
    tmp_path: Path,
) -> None:
    allow_file = find_allow_file(SKILLS_ROOT)
    assert allow_file is not None
    allowed_ai = load_allow_list(allow_file, "bigquery-ai")
    allowed_skills = load_allow_list(allow_file, "skills")
    assert {"TabFM 1.0", "TabFM 1.1"} <= allowed_ai
    assert {"TabFM 1.0", "TabFM 1.1"} <= allowed_skills
    assert "TabFM 9.9" not in allowed_ai

    raw_config = json.loads(allow_file.read_text(encoding="utf-8"))
    allowed_by_function = raw_config.get("allowed_models", {})
    assert allowed_by_function.get("AI.PREDICT") == ["TabFM 1.1", "TabFM 1.0"]
    assert allowed_by_function.get("AI.EVALUATE") == [
        "TimesFM 2.5",
        "TimesFM 3.0",
        "TabFM 1.1",
        "TabFM 1.0",
    ]

    project_dir = tmp_path / "bigquery-ai"
    project_dir.mkdir()
    (project_dir / "valid_tabfm.sql").write_text(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.0');\n"
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 4);\n",
        encoding="utf-8",
    )
    valid_result = check_pinned_models(project_dir, allowed_ai)
    assert valid_result.ok, f"Unexpected unlisted TabFM pins: {valid_result.unlisted}"

    (project_dir / "invalid_tabfm.sql").write_text(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 9.9');\n"
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 2.0');\n",
        encoding="utf-8",
    )
    invalid_result = check_pinned_models(project_dir, allowed_ai)
    assert not invalid_result.ok
    unlisted_values = {pin.value for pin in invalid_result.unlisted}
    assert unlisted_values == {"TabFM 9.9", "TabFM 2.0"}


def test_pinned_models_preferred_defaults_legacy_models_and_comments(
    tmp_path: Path,
) -> None:
    import nbformat

    allow_file = find_allow_file(SKILLS_ROOT)
    assert allow_file is not None
    defaults = load_preferred_defaults(allow_file)
    assert defaults == {
        "flash": "gemini-3.8-flash",
        "pro": "gemini-4-argon",
        "flash_lite": "gemini-3.5-flash-lite",
        "embedding": "gemini-embedding-2",
    }
    deprecated = load_deprecated_models(allow_file)
    assert deprecated.get("gemini-3.1-flash-lite-preview") == "gemini-3.1-flash-lite"
    legacy = load_legacy_models(allow_file)
    assert set(legacy) >= {
        "gemini-2.5-flash",
        "gemini-2.5-pro",
        "gemini-2.5-flash-lite",
        "text-embedding-005",
        "multimodalembedding@001",
    }

    allowed = load_allow_list(allow_file, "bigquery-ai")
    skills_allowed = load_allow_list(allow_file, "skills")
    assert {"gemini-3.8-flash", "gemini-4-argon", "gemini-embedding-2"} <= skills_allowed

    proj = tmp_path / "bigquery-ai"
    proj.mkdir()

    # Comments (-- and #) and markdown prose outside fenced blocks are ignored
    (proj / "clean_with_comments.sql").write_text(
        "-- Historical default: endpoint => 'gemini-2.5-flash'\n"
        "SELECT AI.GENERATE('#1 -- summarize', endpoint => 'gemini-3.8-flash') "
        "-- old: endpoint => 'gemini-2.5-pro'\n",
        encoding="utf-8",
    )
    (proj / "guide.md").write_text(
        "Prose mentioning `endpoint => 'gemini-2.5-flash'` is allowed.\n\n"
        "```sql\n"
        "-- Comment inside fence: endpoint => 'gemini-2.5-flash'\n"
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-argon');\n"
        "```\n",
        encoding="utf-8",
    )
    # Allowlisted stem ('ai_embed') may use text-embedding-005 and multimodalembedding@001
    nb_allowed = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_code_cell(
                "# Old model: endpoint = 'gemini-2.5-flash'\n"
                "q1 = \"SELECT AI.EMBED('a', endpoint => 'gemini-embedding-2')\"\n"
                "q2 = \"SELECT AI.EMBED('a', endpoint => 'text-embedding-005')\"\n"
                "q3 = \"SELECT AI.EMBED('a', endpoint => 'multimodalembedding@001')\"\n"
            )
        ]
    )
    nbformat.write(nb_allowed, proj / "ai_embed.ipynb")
    (proj / "ai_embed.sql").write_text(
        "SELECT AI.EMBED('a', endpoint => 'text-embedding-005');\n"
        "SELECT AI.EMBED('a', endpoint => 'multimodalembedding@001');\n",
        encoding="utf-8",
    )
    clean_res = check_pinned_models(proj, allowed, deprecated=deprecated, legacy_models=legacy)
    assert clean_res.ok, f"Unexpected unlisted pins: {clean_res.unlisted}"

    # Legacy 2.5 models are rejected in .sql, .ipynb, and .md fences;
    # text-embedding-005 and multimodalembedding@001 are rejected in non-allowlisted stems
    (proj / "bad_flash.sql").write_text(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-2.5-flash');\n"
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-2.5-pro');\n"
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-2.5-flash-lite');\n",
        encoding="utf-8",
    )
    nb_disallowed = nbformat.v4.new_notebook(
        cells=[
            nbformat.v4.new_code_cell(
                "q1 = \"SELECT AI.EMBED('a', endpoint => 'text-embedding-005')\"\n"
                "q2 = \"SELECT AI.EMBED('a', endpoint => 'multimodalembedding@001')\"\n"
            )
        ]
    )
    nbformat.write(nb_disallowed, proj / "vector_search.ipynb")
    (proj / "vector_search.sql").write_text(
        "SELECT AI.EMBED('a', endpoint => 'text-embedding-005');\n",
        encoding="utf-8",
    )
    bad_res = check_pinned_models(proj, allowed, deprecated=deprecated, legacy_models=legacy)
    assert not bad_res.ok
    flagged_values = [p.value for p in bad_res.unlisted]
    assert "gemini-2.5-flash" in flagged_values
    assert "gemini-2.5-pro" in flagged_values
    assert "gemini-2.5-flash-lite" in flagged_values
    assert flagged_values.count("text-embedding-005") == 2
    assert "multimodalembedding@001" in flagged_values


def test_count_syntax_cards_dynamic_helper(tmp_path: Path) -> None:
    assert _count_syntax_cards(tmp_path) == 0
    ml_syn = tmp_path / "bigquery-ml" / "syntax"
    ai_syn = tmp_path / "bigquery-ai" / "syntax"
    ml_syn.mkdir(parents=True)
    ai_syn.mkdir(parents=True)
    (ml_syn / "mlpredict.md").write_text("# ML.PREDICT\n", encoding="utf-8")
    (ai_syn / "aitranslate.md").write_text("# AI.TRANSLATE\n", encoding="utf-8")
    (ai_syn / "aichunk_document.md").write_text("# AI.CHUNK_DOCUMENT\n", encoding="utf-8")
    (ai_syn / "INDEX.md").write_text("# Index\n", encoding="utf-8")
    (ai_syn / "notes.txt").write_text("ignored\n", encoding="utf-8")
    assert _count_syntax_cards(tmp_path) == 3
    assert _count_syntax_cards(SKILLS_ROOT) == 140


def test_check_markdown_file_single_file_and_relative_label(tmp_path: Path) -> None:
    good_md = tmp_path / "good.md"
    good_md.write_text("| A | B |\n|---|---|\n| 1 | 2 |\n", encoding="utf-8")
    assert check_markdown_file(good_md, tmp_path) == []
    assert check_markdown_file(good_md) == []

    bad_md = tmp_path / "bad.md"
    bad_md.write_text("| A | B |\n|---|---|\n| 1 | 2 | 3 |\n", encoding="utf-8")
    issues = check_markdown_file(bad_md, tmp_path)
    assert len(issues) == 1
    assert issues[0].startswith("bad.md:3:")


def test_scrub_output_contextual_placeholders_and_html_escaping(tmp_path: Path) -> None:
    fake_repo = tmp_path / "custom-checkout"
    fake_repo.mkdir()
    fake_token = "ya29." + ("a0AbCdEfGh" * 4)
    fake_api_key = "AIza" + ("B1c2D3e4F5g6H7i8J9k0L1m2N3o4P5q6R7s")
    fake_pem = "-----BEGIN PRIVATE KEY-----\nMIIE_FAKE_KEY_MATERIAL\n-----END PRIVATE KEY-----"

    raw = (
        f"Project: demo-live-proj-999\n"
        f"Compute SA: 123456789012-compute@developer.gserviceaccount.com\n"
        f"Repo file: {fake_repo}/bigquery-ai/data/receipts/\n"
        "Named repo: /Users/alice/Git/bigquery-data-science/bigquery-ai/data/manifest.json\n"
        r"Win repo: C:\Users\alice\Git\bigquery-data-science\bigquery-ml\train.sql" + "\n"
        "File URI: file:///Users/alice/Git/bigquery-data-science/README.md\n"
        "Mac home: /Users/alice/Downloads/sample.csv\n"
        "Linux home: /home/bob/.config/gcloud/adc.json\n"
        "Nested home: /usr/local/example/home/carol/work/data.pdf\n"
        r"Win home: C:\Users\dana\Documents\out.csv" + "\n"
        f"Token: {fake_token}\n"
        f"API key: {fake_api_key}\n"
        f"{fake_pem}\n"
        "Keep URL1: https://example.com/home/about\n"
        "Keep URL2: https://example.com/Users/42\n"
        "Keep demo email: accounts@nexinovations.com\n"
        "Keep metrics: MAE=241.5037 R2=0.8569 Epoch=1730500000123\n"
    )
    scrubbed = scrub_output(raw, ["demo-live-proj-999"], repo_root=fake_repo)
    assert "Project: your-gcp-project-id" in scrubbed
    assert "Compute SA: 000000000000-compute@developer.gserviceaccount.com" in scrubbed
    assert "Repo file: <repo>/bigquery-ai/data/receipts/" in scrubbed
    assert "Named repo: <repo>/bigquery-ai/data/manifest.json" in scrubbed
    assert r"Win repo: <repo>\bigquery-ml\train.sql" in scrubbed
    assert "File URI: file://<repo>/README.md" in scrubbed
    assert "Mac home: <home>/Downloads/sample.csv" in scrubbed
    assert "Linux home: <home>/.config/gcloud/adc.json" in scrubbed
    assert "Nested home: <home>/work/data.pdf" in scrubbed
    assert r"Win home: <home>\Documents\out.csv" in scrubbed
    assert "Token: <redacted-access-token>" in scrubbed
    assert "API key: <redacted-api-key>" in scrubbed
    assert "<redacted-private-key>" in scrubbed
    assert "MIIE_FAKE_KEY_MATERIAL" not in scrubbed
    assert "alice" not in scrubbed and "bob" not in scrubbed and "carol" not in scrubbed
    assert "https://example.com/home/about" in scrubbed
    assert "https://example.com/Users/42" in scrubbed
    assert "accounts@nexinovations.com" in scrubbed
    assert "MAE=241.5037 R2=0.8569 Epoch=1730500000123" in scrubbed
    assert scrub_output(scrubbed, ["demo-live-proj-999"], repo_root=fake_repo) == scrubbed

    html_raw = (
        f"<td>{fake_repo}/bigquery-ai/data/doc.pdf</td>"
        "<td>/Users/alice/Downloads/sample.csv</td>"
        f"<td>{fake_token}</td>"
    )
    html_scrubbed = scrub_output(html_raw, [], repo_root=fake_repo, escape_html=True)
    assert "<td>&lt;repo&gt;/bigquery-ai/data/doc.pdf</td>" in html_scrubbed
    assert "<td>&lt;home&gt;/Downloads/sample.csv</td>" in html_scrubbed
    assert "<td>&lt;redacted-access-token&gt;</td>" in html_scrubbed
    assert scrub_output(html_scrubbed, [], repo_root=fake_repo, escape_html=True) == html_scrubbed


def test_sanitize_notebooks_strictly_code_outputs_only_preserves_everything_else(
    tmp_path: Path,
) -> None:
    fake_repo = tmp_path / "bigquery-data-science"
    nb_dir = fake_repo / "bigquery-ai" / "workflows" / "demo"
    nb_dir.mkdir(parents=True)
    nb_path = nb_dir / "demo.ipynb"

    fake_token = "ya29." + ("x9Yz012345" * 4)
    markdown_source = [
        "# Demo\n",
        "Markdown example untouched: projects/123456789012/locations/us and /Users/alice/doc.pdf\n",
    ]
    raw_source = ["Raw cell untouched: /home/bob/raw.txt and my-live-proj-999\n"]
    code_source = [
        'PROJECT_ID = "my-live-proj-999"\n',
        'SA = "123456789012-compute@developer.gserviceaccount.com"\n',
        'LOCAL = "/Users/alice/Git/bigquery-data-science/bigquery-ai/data"\n',
    ]
    png_payload = "iVBORw0KGgoAAAANSUhEUgAA_projects/123456789012/my-live-proj-999"

    notebook_doc = {
        "cells": [
            {
                "cell_type": "markdown",
                "id": "md-1",
                "metadata": {"keep": True},
                "source": markdown_source,
            },
            {
                "cell_type": "raw",
                "id": "raw-1",
                "metadata": {},
                "source": raw_source,
            },
            {
                "cell_type": "code",
                "id": "code-1",
                "execution_count": 7,
                "metadata": {"tags": ["demo"]},
                "source": code_source,
                "outputs": [
                    {
                        "name": "stdout",
                        "output_type": "stream",
                        "text": [
                            "Project: my-live-proj-999\n",
                            "SA: 123456789012-compute@developer.gserviceaccount.com\n",
                            f"Saved to {fake_repo}/bigquery-ai/data/out.csv\n",
                            "Home cache: /home/bob/.cache/demo.json\n",
                            "-----BEGIN PRIVATE KEY-----\n",
                            "FAKE_LINE_1\n",
                            "-----END PRIVATE KEY-----\n",
                            "Metrics: MAE=241.5037 accounts@nexinovations.com https://example.com/home/about\n",
                        ],
                    },
                    {
                        "output_type": "execute_result",
                        "execution_count": 7,
                        "metadata": {},
                        "data": {
                            "text/plain": [
                                f"path={fake_repo}/bigquery-ai/README.md token={fake_token}\n"
                            ],
                            "text/html": [
                                f"<table><tr><td>{fake_repo}/bigquery-ai/README.md</td>"
                                "<td>/Users/alice/Downloads/a.csv</td></tr></table>\n"
                            ],
                        },
                    },
                    {
                        "output_type": "display_data",
                        "metadata": {},
                        "data": {
                            "image/png": png_payload,
                        },
                    },
                ],
            },
        ],
        "metadata": {
            "kernelspec": {
                "display_name": "BigQuery Data Science",
                "language": "python",
                "name": "bigquery-data-science",
            }
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }

    original_text = json.dumps(notebook_doc, indent=2, ensure_ascii=False) + "\n"
    nb_path.write_text(original_text, encoding="utf-8")

    # 1. Read-only check detects issues and never writes to disk
    check_res = sanitize_notebooks(
        fake_repo,
        repo_root=fake_repo,
        fix=False,
        project_ids=("my-live-proj-999",),
        detect_env_project=False,
    )
    assert not check_res.ok
    assert check_res.scanned_notebooks == 1
    assert check_res.modified_notebooks == 0
    assert nb_path.read_text(encoding="utf-8") == original_text
    categories = {finding.category for finding in check_res.findings}
    assert {
        "runtime-project-id",
        "compute-service-account",
        "local-repo-path",
        "local-home-path",
        "private-key",
        "oauth-access-token",
    } <= categories

    # 2. Fix mode redacts ONLY code-cell text/HTML outputs, preserving everything else
    fix_res = sanitize_notebooks(
        fake_repo,
        repo_root=fake_repo,
        fix=True,
        project_ids=("my-live-proj-999",),
        detect_env_project=False,
    )
    assert fix_res.ok, fix_res.findings
    assert fix_res.modified_notebooks == 1
    assert fix_res.sanitized_outputs == 2

    fixed_text = nb_path.read_text(encoding="utf-8")
    assert fixed_text.endswith("\n")
    assert fixed_text.splitlines()[1].startswith('  "cells"')
    fixed = json.loads(fixed_text)

    # Non-output fields are 100% untouched
    assert fixed["cells"][0]["source"] == markdown_source
    assert fixed["cells"][1]["source"] == raw_source
    assert fixed["cells"][2]["source"] == code_source
    assert fixed["cells"][2]["execution_count"] == 7
    assert fixed["cells"][2]["metadata"] == {"tags": ["demo"]}
    assert fixed["metadata"] == notebook_doc["metadata"]

    # Binary image/png output is 100% untouched
    assert fixed["cells"][2]["outputs"][2]["data"]["image/png"] == png_payload

    # Stream output carries contextual placeholders and preserves legitimate results
    stream_joined = "".join(fixed["cells"][2]["outputs"][0]["text"])
    assert "Project: your-gcp-project-id" in stream_joined
    assert "SA: 000000000000-compute@developer.gserviceaccount.com" in stream_joined
    assert "Saved to <repo>/bigquery-ai/data/out.csv" in stream_joined
    assert "Home cache: <home>/.cache/demo.json" in stream_joined
    assert "<redacted-private-key>" in stream_joined
    assert "FAKE_LINE_1" not in stream_joined
    assert "Metrics: MAE=241.5037 accounts@nexinovations.com https://example.com/home/about" in (
        stream_joined
    )

    # Execute result uses plain <repo> in text/plain and escaped &lt;repo&gt;/&lt;home&gt; in HTML
    exec_data = fixed["cells"][2]["outputs"][1]["data"]
    assert "".join(exec_data["text/plain"]) == (
        "path=<repo>/bigquery-ai/README.md token=<redacted-access-token>\n"
    )
    assert "".join(exec_data["text/html"]) == (
        "<table><tr><td>&lt;repo&gt;/bigquery-ai/README.md</td>"
        "<td>&lt;home&gt;/Downloads/a.csv</td></tr></table>\n"
    )

    # 3. Second fix pass is a 100% idempotent no-op
    second_res = sanitize_notebooks(
        fake_repo,
        repo_root=fake_repo,
        fix=True,
        project_ids=("my-live-proj-999",),
        detect_env_project=False,
    )
    assert second_res.ok
    assert second_res.modified_notebooks == 0
    assert second_res.sanitized_outputs == 0
    assert nb_path.read_text(encoding="utf-8") == fixed_text


def test_sanitize_notebooks_cli_and_unhandled_error_outputs(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GOOGLE_CLOUD_PROJECT", raising=False)
    monkeypatch.delenv("GCLOUD_PROJECT", raising=False)
    monkeypatch.delenv("GCP_PROJECT", raising=False)

    # Full real repository must pass read-only check cleanly
    assert (
        main(["sanitize-notebooks", "--check", "--repo-root", str(REPO_ROOT), str(REPO_ROOT)]) == 0
    )

    # Local .env detection + unhandled execution error preservation
    work_root = tmp_path / "repo"
    nb_dir = work_root / "bigquery-ai"
    nb_dir.mkdir(parents=True)
    (work_root / ".env").write_text("GOOGLE_CLOUD_PROJECT=env-demo-proj-42\n", encoding="utf-8")
    nb_path = nb_dir / "err.ipynb"
    nb_doc = {
        "cells": [
            {
                "cell_type": "code",
                "execution_count": 1,
                "metadata": {},
                "source": ["raise ValueError('boom')\n"],
                "outputs": [
                    {
                        "output_type": "error",
                        "ename": "ValueError",
                        "evalue": "Failed on env-demo-proj-42 in /Users/alice/work.py",
                        "traceback": [
                            "Traceback: projects/123456789012/locations/us",
                        ],
                    }
                ],
            }
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb_path.write_text(json.dumps(nb_doc, indent=1) + "\n", encoding="utf-8")

    # --check fails on both env project ID / paths and error output
    assert (
        main(["sanitize-notebooks", "--check", "--repo-root", str(work_root), str(work_root)]) == 1
    )

    # --fix redacts evalue/traceback but refuses to delete the error output (still returns 1)
    assert main(["sanitize-notebooks", "--fix", "--repo-root", str(work_root), str(work_root)]) == 1
    repaired = json.loads(nb_path.read_text(encoding="utf-8"))
    err_out = repaired["cells"][0]["outputs"][0]
    assert err_out["output_type"] == "error"
    assert err_out["evalue"] == "Failed on your-gcp-project-id in <home>/work.py"
    assert err_out["traceback"] == ["Traceback: projects/000000000000/locations/us"]

    # With --allow-error-outputs, the redacted notebook now passes cleanly
    assert (
        main(
            [
                "sanitize-notebooks",
                "--check",
                "--allow-error-outputs",
                "--repo-root",
                str(work_root),
                str(work_root),
            ]
        )
        == 0
    )


def _stage_mirrored_parity_repo(dest: Path) -> Path:
    """Create a fast mirrored temp repository with real textual/PNG surfaces and stub assets."""
    import re

    for rel_file in (
        "README.md",
        "pyproject.toml",
        "CONTRIBUTING.md",
        "plugin.json",
        ".claude-plugin/marketplace.json",
        "bigquery-ml/README.md",
        "bigquery-ml/workflows/README.md",
        "bigquery-ai/README.md",
        "bigquery-ai/workflows/README.md",
        "docs/assets/readme_architecture.svg",
        "docs/assets/readme_architecture.html",
        "docs/assets/readme_architecture.png",
        "docs/assets/social_card.html",
        "docs/assets/social_card.png",
    ):
        src = REPO_ROOT / rel_file
        if src.is_file():
            target = dest / rel_file
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, target)

    # Copy skills/ directory directly (lightweight markdown + manifests)
    shutil.copytree(SKILLS_ROOT, dest / "skills")

    # Mirror bigquery-ml/ and bigquery-ai/ directory structure with tiny stub files
    for domain in ("bigquery-ml", "bigquery-ai"):
        domain_src = REPO_ROOT / domain
        for pattern in ("*.ipynb", "*.sql"):
            for path in sorted(domain_src.rglob(pattern)):
                if ".ipynb_checkpoints" in path.parts or ".venv" in path.parts:
                    continue
                stub = dest / path.relative_to(REPO_ROOT)
                stub.parent.mkdir(parents=True, exist_ok=True)
                stub.write_text("{}\n" if pattern == "*.ipynb" else "SELECT 1;\n", encoding="utf-8")
        ref_dir = domain_src / "reference"
        if ref_dir.is_dir():
            for ref_md in sorted(ref_dir.glob("*.md")):
                stub_ref = dest / ref_md.relative_to(REPO_ROOT)
                stub_ref.parent.mkdir(parents=True, exist_ok=True)
                stub_ref.write_text("# Ref\n", encoding="utf-8")

    # Ensure [notebooks] scope in temp README matches live mirrored total_notebooks cleanly
    counts = compute_repo_counts(dest, dest / "skills")
    readme_path = dest / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")
    readme_text = re.sub(
        r"(`?\[notebooks\]`?\*\* \| [^|\n]*\ball )\d+( notebooks)",
        rf"\g<1>{counts.total_notebooks}\g<2>",
        readme_text,
        count=1,
    )
    readme_path.write_text(readme_text, encoding="utf-8")
    return dest


def test_count_parity_passes_on_synced_temp_repo_and_detects_all_failure_modes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import struct

    # Direct PNG IHDR parser verification
    for rel_png, expected_dims in EXPECTED_PNG_DIMENSIONS.items():
        assert read_png_dimensions(REPO_ROOT / rel_png) == expected_dims

    clean_repo = _stage_mirrored_parity_repo(tmp_path / "clean_repo")
    clean_res = check_count_parity(clean_repo)
    assert clean_res.ok, [f.format() for f in clean_res.findings]
    assert clean_res.checked_files == 17
    assert clean_res.checked_visuals == 2
    assert clean_res.checked_workflows == clean_res.counts.total_workflows

    # Historical numbers appended below `## Audit Log` in skills/PLANS.md must not trigger errors
    plans_path = clean_repo / "skills" / "PLANS.md"
    plans_path.write_text(
        plans_path.read_text(encoding="utf-8")
        + "\n- **2026-01-01** — Historical note mentioning 999 walkthroughs and 123 cards.\n",
        encoding="utf-8",
    )
    assert check_count_parity(clean_repo).ok

    # CLI human and --json output succeed on clean temp repo
    assert main(["check-counts", "--repo-root", str(clean_repo)]) == 0
    _ = capsys.readouterr()
    assert main(["check-counts", "--repo-root", str(clean_repo), "--json"]) == 0
    json_payload = json.loads(capsys.readouterr().out)
    assert json_payload["ok"] is True
    assert json_payload["counts"]["total_notebooks"] == clean_res.counts.total_notebooks
    assert json_payload["findings"] == []

    # Failure mode (a1): stale walkthrough count in plugin.json
    stale_plugin_repo = tmp_path / "stale_plugin"
    shutil.copytree(clean_repo, stale_plugin_repo)
    plugin_path = stale_plugin_repo / "plugin.json"
    plugin_data = json.loads(plugin_path.read_text(encoding="utf-8"))
    plugin_data["description"] = plugin_data["description"].replace(
        f"{clean_res.counts.total_narratives} live-verified walkthroughs",
        "99 live-verified walkthroughs",
    )
    plugin_path.write_text(json.dumps(plugin_data, indent=2) + "\n", encoding="utf-8")
    stale_plugin_res = check_count_parity(stale_plugin_repo)
    assert not stale_plugin_res.ok
    assert any(f.path == "plugin.json" and f.category == "count" for f in stale_plugin_res.findings)
    assert main(["check-counts", "--repo-root", str(stale_plugin_repo)]) == 1

    # Failure mode (a2): stale count in README.md (Navigator heading & [notebooks] scope)
    stale_readme_repo = tmp_path / "stale_readme"
    shutil.copytree(clean_repo, stale_readme_repo)
    readme_path = stale_readme_repo / "README.md"
    readme_text = readme_path.read_text(encoding="utf-8")
    readme_text = readme_text.replace(
        f"All {clean_res.counts.total_workflows} Workflows",
        "All 999 Workflows",
    ).replace(
        f"for all {clean_res.counts.total_notebooks} notebooks",
        "for all 100 notebooks",
    )
    readme_path.write_text(readme_text, encoding="utf-8")
    stale_readme_res = check_count_parity(stale_readme_repo)
    assert not stale_readme_res.ok
    readme_msgs = [f.message for f in stale_readme_res.findings if f.path == "README.md"]
    assert any("Navigator heading" in msg for msg in readme_msgs)
    assert any("[notebooks] extra scope" in msg for msg in readme_msgs)

    # Failure mode (b): missing workflow slug in cross-skill-playbooks.md
    missing_wf_repo = tmp_path / "missing_workflow"
    shutil.copytree(clean_repo, missing_wf_repo)
    playbooks_path = (
        missing_wf_repo
        / "skills"
        / "bigquery-data-science"
        / "reference"
        / "cross-skill-playbooks.md"
    )
    filtered_lines = [
        line
        for line in playbooks_path.read_text(encoding="utf-8").splitlines()
        if "bigquery-ml/workflows/churn_retention/" not in line
    ]
    playbooks_path.write_text("\n".join(filtered_lines) + "\n", encoding="utf-8")
    missing_wf_res = check_count_parity(missing_wf_repo)
    assert not missing_wf_res.ok
    assert any(
        f.category == "workflow-index"
        and f.path == "skills/bigquery-data-science/reference/cross-skill-playbooks.md"
        and "churn_retention" in f.message
        for f in missing_wf_res.findings
    )

    # Failure mode (c): wrong PNG dimensions and corrupt header in social_card.png
    bad_png_repo = tmp_path / "bad_png"
    shutil.copytree(clean_repo, bad_png_repo)
    social_png = bad_png_repo / "docs" / "assets" / "social_card.png"
    bad_ihdr = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 800, 600)
    social_png.write_bytes(bad_ihdr)
    bad_png_res = check_count_parity(bad_png_repo)
    assert not bad_png_res.ok
    assert any(
        f.category == "visual"
        and f.path == "docs/assets/social_card.png"
        and "expected 1280x640, found 800x600" in f.message
        for f in bad_png_res.findings
    )
    assert main(["check-counts", "--repo-root", str(bad_png_repo)]) == 1

    social_png.write_bytes(b"not-a-png")
    corrupt_png_res = check_count_parity(bad_png_repo)
    assert not corrupt_png_res.ok
    assert any(
        f.category == "visual" and "invalid PNG" in f.message for f in corrupt_png_res.findings
    )


def test_count_parity_passes_on_live_repository() -> None:
    result = check_count_parity(REPO_ROOT, SKILLS_ROOT)
    assert result.ok, result.format_text()
    assert (
        main(
            [
                "check-counts",
                "--repo-root",
                str(REPO_ROOT),
                "--skills-root",
                str(SKILLS_ROOT),
            ]
        )
        == 0
    )


def _write_clean_prose_fixture_repo(root: Path) -> None:
    """Create a minimal clean repository fixture exercising all three prose style guardrails."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "README.md").write_text(
        "# Demo Repo\n\n"
        "![badge](https://example.com/badge.svg)\n"
        "<!-- single-line comment with ! -->\n"
        "<!--\nmulti-line comment with !\n-->\n"
        "Compare `x != y` and `` `!` `` safely; Namespace != Folder.\n\n"
        "> [!NOTE]\n"
        "> Standard GitHub callouts remain valid.\n\n"
        "!pip install google-cloud-bigquery\n"
        "!apt-get update\n"
        "!gcloud auth list\n\n"
        "```python\n"
        'print("Hello from Wave A!")\n'
        "```\n",
        encoding="utf-8",
    )
    for excluded_name in ("PLANS.md", "CHANGELOG.md"):
        (root / excluded_name).write_text(
            f"# {excluded_name}\n\n"
            "Tracks Wave A, Wave B, Wave C, Wave D, earlier draft, "
            "earlier version of this notebook, and revised after retesting.\n",
            encoding="utf-8",
        )
    for governance_name in ("CONTRIBUTING.md", "AGENTS.md", "CLAUDE.md"):
        (root / governance_name).write_text(
            f"# {governance_name}\n\n"
            "Document forbidden phrases like Wave A, earlier draft, and "
            "revised after retesting without prose exclamation marks (`` `!` ``).\n",
            encoding="utf-8",
        )

    skill_ref = root / "skills" / "bigquery-ml" / "reference"
    skill_ref.mkdir(parents=True)
    (root / "skills" / "bigquery-ml" / "SKILL.md").write_text(
        "---\nname: bigquery-ml\ndescription: Clean skill.\n---\n# BigQuery ML\n\n"
        "Calm evidence-first guidance.\n",
        encoding="utf-8",
    )
    (skill_ref / "guide.md").write_text(
        "# Guide\n\nConcise pattern summary with verified metrics.\n",
        encoding="utf-8",
    )

    long_url = "https://example.com/" + ("segment/" * 25) + "workflow/"
    for domain in ("bigquery-ml", "bigquery-ai"):
        wf_readme = root / domain / "workflows" / "README.md"
        wf_readme.parent.mkdir(parents=True, exist_ok=True)
        exact_85_words = " ".join(f"word{i}" for i in range(1, 83))
        wf_readme.write_text(
            "# Workflows\n\n"
            "| Workflow | Models | What It Shows |\n"
            "| --- | --- | --- |\n"
            f"| [Demo Workflow]({long_url}) | `LOGISTIC_REG` | {exact_85_words} |\n",
            encoding="utf-8",
        )

    nb_path = root / "bigquery-ml" / "workflows" / "demo" / "demo.ipynb"
    nb_path.parent.mkdir(parents=True, exist_ok=True)
    nb_payload = {
        "cells": [
            {
                "cell_type": "markdown",
                "source": [
                    "![tracker](https://example.com/pixel?a=1)\n",
                    "<!--- header table --->\n",
                    "# Demo Workflow\n\n",
                    "You do not need to wave a flag when checking `a != b`.\n\n",
                    "```sql\n",
                    "-- Wave B example inside fenced SQL!\n",
                    "SELECT 1;\n",
                    "```\n",
                ],
            }
        ],
        "metadata": {},
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    nb_path.write_text(json.dumps(nb_payload), encoding="utf-8")


def test_markdown_style_guardrails_allow_code_comments_images_magics_and_excluded_docs(
    tmp_path: Path,
) -> None:
    _write_clean_prose_fixture_repo(tmp_path)
    assert check_markdown_files(tmp_path) == []
    assert main(["check-markdown", "--repo-root", str(tmp_path)]) == 0
    assert MAX_WORKFLOW_INDEX_ROW_WORDS == 85


def test_markdown_prose_style_guardrails_reject_leaks_exclamations_and_bloated_rows(
    tmp_path: Path,
) -> None:
    # Guardrail A: Editorial-history / build-wave leaks in reader-facing .md and .ipynb
    leak_repo = tmp_path / "leak_repo"
    _write_clean_prose_fixture_repo(leak_repo)
    guide_path = leak_repo / "skills" / "bigquery-ml" / "reference" / "guide.md"
    guide_path.write_text(
        "# Guide\n\nAdded in Wave C after an earlier draft.\n",
        encoding="utf-8",
    )
    nb_path = leak_repo / "bigquery-ml" / "workflows" / "demo" / "demo.ipynb"
    nb_data = json.loads(nb_path.read_text(encoding="utf-8"))
    nb_data["cells"][0]["source"].append(
        "\nAn earlier version of this notebook was revised after retesting in Wave D.\n"
    )
    nb_path.write_text(json.dumps(nb_data), encoding="utf-8")

    leak_issues = check_markdown_files(leak_repo)
    assert any("guide.md" in iss and "Wave C" in iss for iss in leak_issues)
    assert any("guide.md" in iss and "earlier draft" in iss for iss in leak_issues)
    assert any(
        "demo.ipynb#cell-0" in iss and "earlier version of this notebook" in iss
        for iss in leak_issues
    )
    assert any(
        "demo.ipynb#cell-0" in iss and "revised after retesting" in iss for iss in leak_issues
    )
    assert any("demo.ipynb#cell-0" in iss and "Wave D" in iss for iss in leak_issues)
    assert main(["check-markdown", "--repo-root", str(leak_repo)]) == 1

    # Guardrail B: Prose exclamation marks across scoped docs, skills, and workflow notebooks
    bang_repo = tmp_path / "bang_repo"
    _write_clean_prose_fixture_repo(bang_repo)
    for rel_file in (
        "README.md",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "CLAUDE.md",
        "bigquery-ml/workflows/README.md",
        "skills/bigquery-ml/SKILL.md",
        "skills/bigquery-ml/reference/guide.md",
    ):
        target = bang_repo / rel_file
        target.write_text(
            target.read_text(encoding="utf-8") + "\nExciting breakthrough!\n",
            encoding="utf-8",
        )
    bang_nb = bang_repo / "bigquery-ml" / "workflows" / "demo" / "demo.ipynb"
    bang_nb_data = json.loads(bang_nb.read_text(encoding="utf-8"))
    bang_nb_data["cells"][0]["source"].append("\nAmazing recall!\n")
    bang_nb.write_text(json.dumps(bang_nb_data), encoding="utf-8")

    bang_issues = check_markdown_files(bang_repo)
    for expected_label in (
        "README.md",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "CLAUDE.md",
        "bigquery-ml/workflows/README.md",
        "skills/bigquery-ml/SKILL.md",
        "skills/bigquery-ml/reference/guide.md",
        "bigquery-ml/workflows/demo/demo.ipynb#cell-0",
    ):
        assert any(
            iss.startswith(f"{expected_label}:") and "exclamation mark" in iss
            for iss in bang_issues
        ), f"Expected exclamation finding for {expected_label}, got {bang_issues}"
    assert main(["check-markdown", "--repo-root", str(bang_repo)]) == 1

    # Guardrail C: Workflow-index table row word ceiling (>85 visible words)
    row_repo = tmp_path / "row_repo"
    _write_clean_prose_fixture_repo(row_repo)
    bloated_desc = " ".join(f"metric{i}" for i in range(1, 88))
    for domain in ("bigquery-ml", "bigquery-ai"):
        wf_readme = row_repo / domain / "workflows" / "README.md"
        wf_readme.write_text(
            "# Workflows\n\n"
            "| Workflow | Models | What It Shows |\n"
            "| --- | --- | --- |\n"
            f"| [Bloated Workflow](bloated/) | `LOGISTIC_REG` | {bloated_desc} |\n",
            encoding="utf-8",
        )

    row_issues = check_markdown_files(row_repo)
    for domain in ("bigquery-ml", "bigquery-ai"):
        expected_path = f"{domain}/workflows/README.md:5:"
        assert any(
            iss.startswith(expected_path)
            and f"exceeding max of {MAX_WORKFLOW_INDEX_ROW_WORDS}" in iss
            for iss in row_issues
        ), f"Expected row-budget finding for {domain}, got {row_issues}"
    assert main(["check-markdown", "--repo-root", str(row_repo)]) == 1

    # Guardrail D: Disallow fenced ```mermaid blocks inside .ipynb markdown cells
    # (GitHub's .ipynb previewer dumps raw Mermaid text and widens the viewport),
    # while still allowing valid vertical flowchart TD Mermaid in .md files.
    mermaid_repo = tmp_path / "mermaid_repo"
    _write_clean_prose_fixture_repo(mermaid_repo)
    (mermaid_repo / "README.md").write_text(
        "# Clean Repo\n\n"
        "Plain English overview.\n\n"
        "```mermaid\n"
        "flowchart TD\n"
        "    A[Start] --> B[End]\n"
        "```\n",
        encoding="utf-8",
    )
    assert check_markdown_files(mermaid_repo) == []

    mermaid_nb = mermaid_repo / "bigquery-ml" / "workflows" / "demo" / "demo.ipynb"
    mermaid_nb_data = json.loads(mermaid_nb.read_text(encoding="utf-8"))
    mermaid_nb_data["cells"][0]["source"].extend(
        [
            "\n",
            "```mermaid\n",
            "flowchart TD\n",
            "    A[Start] --> B[End]\n",
            "```\n",
        ]
    )
    mermaid_nb.write_text(json.dumps(mermaid_nb_data), encoding="utf-8")

    mermaid_issues = check_markdown_files(mermaid_repo)
    assert any(
        iss.startswith("bigquery-ml/workflows/demo/demo.ipynb#cell-0:")
        and "mermaid" in iss.lower()
        and ".ipynb" in iss
        for iss in mermaid_issues
    ), f"Expected .ipynb mermaid finding, got {mermaid_issues}"
    assert main(["check-markdown", "--repo-root", str(mermaid_repo)]) == 1


def test_markdown_check_enforces_zero_exclamations_in_guides(tmp_path: Path) -> None:
    guides_dir = tmp_path / "guides"
    guides_dir.mkdir(parents=True)
    guide_path = guides_dir / "demo.md"
    guide_path.write_text(
        "# Demo Guide\n\nCalm practitioner prose with `x != y` inline code.\n",
        encoding="utf-8",
    )
    assert check_markdown_files(tmp_path) == []

    guide_path.write_text(
        "# Demo Guide\n\nExciting forecasting breakthrough!\n",
        encoding="utf-8",
    )
    issues = check_markdown_files(tmp_path)
    assert any(
        issue.startswith("guides/demo.md:") and "exclamation mark" in issue for issue in issues
    ), f"Expected exclamation finding for guides/demo.md, got {issues}"
    assert main(["check-markdown", "--repo-root", str(tmp_path)]) == 1
