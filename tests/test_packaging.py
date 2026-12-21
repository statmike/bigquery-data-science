"""Packaging, version-parity, README link, and notebook hygiene tests."""

from __future__ import annotations

import ast
import json
import os
import re
import struct
import subprocess
import sys
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "0.15.1"
SKILL_NAMES: tuple[str, ...] = (
    "bigquery-data-science",
    "bigquery-ml",
    "bigquery-ai",
    "bigquery-mlops",
)
GOVERNANCE_FILES: tuple[str, ...] = (
    "LICENSE",
    "CONTRIBUTING.md",
    "CODE_OF_CONDUCT.md",
    "SECURITY.md",
    "CITATION.cff",
    "CHANGELOG.md",
)
RELATIVE_LINK_RE = re.compile(
    r"\[([^\]\n]+)\]\((?!https?://|mailto:|#|data:)([^)\s#]+)(?:#[^)\s]*)?\)"
)


def _extract_init_fallback_version(init_path: Path) -> str:
    """Extract the `ExceptHandler` fallback `__version__` string from `__init__.py`."""
    tree = ast.parse(init_path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.ExceptHandler):
            for statement in node.body:
                if isinstance(statement, ast.Assign):
                    for target in statement.targets:
                        if (
                            isinstance(target, ast.Name)
                            and target.id == "__version__"
                            and isinstance(statement.value, ast.Constant)
                            and isinstance(statement.value.value, str)
                        ):
                            return statement.value.value
    raise AssertionError("No fallback __version__ assignment found in __init__.py")


def test_pyproject_metadata_and_zero_runtime_dependencies() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    assert project["name"] == "bigquery-data-science"
    assert project["version"] == EXPECTED_VERSION
    assert project["dependencies"] == []
    assert project["scripts"]["bigquery-data-science"] == "bigquery_data_science.cli:main"
    assert (
        project["entry-points"]["statmike.agent_skills"]["bigquery_data_science"]
        == "bigquery_data_science:get_skills_dir"
    )


def test_version_parity_across_code_manifests_and_docs() -> None:
    import bigquery_data_science

    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    pyproject_version = pyproject["project"]["version"]
    assert pyproject_version == EXPECTED_VERSION
    assert bigquery_data_science.__version__ == pyproject_version

    fallback_version = _extract_init_fallback_version(
        REPO_ROOT / "src" / "bigquery_data_science" / "__init__.py"
    )
    assert fallback_version == pyproject_version

    changelog = (REPO_ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert f"## [{pyproject_version}]" in changelog

    citation = (REPO_ROOT / "CITATION.cff").read_text(encoding="utf-8")
    assert f'version: "{pyproject_version}"' in citation or (
        f"version: {pyproject_version}" in citation
    )

    plugin_json = json.loads((REPO_ROOT / "plugin.json").read_text(encoding="utf-8"))
    assert plugin_json["version"] == pyproject_version

    marketplace = json.loads(
        (REPO_ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8")
    )
    assert marketplace["version"] == pyproject_version
    assert marketplace["metadata"]["version"] == pyproject_version
    assert len(marketplace["plugins"]) == 4
    for entry in marketplace["plugins"]:
        assert entry["version"] == pyproject_version

    for skill_name in SKILL_NAMES:
        manifest = json.loads(
            (REPO_ROOT / "skills" / skill_name / "skill.manifest.json").read_text(encoding="utf-8")
        )
        assert manifest["version"] == pyproject_version
        skill_md = (REPO_ROOT / "skills" / skill_name / "SKILL.md").read_text(encoding="utf-8")
        assert (
            f'version: "{pyproject_version}"' in skill_md[:1000]
            or f"version: {pyproject_version}" in skill_md[:1000]
        )


def test_wheel_and_sdist_hatch_configuration() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    wheel_cfg = pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]
    assert wheel_cfg["packages"] == ["src/bigquery_data_science"]
    force_include = wheel_cfg["force-include"]
    assert any(
        str(val).startswith("bigquery_data_science/_skills") for val in force_include.values()
    )
    sdist_excludes = pyproject["tool"]["hatch"]["build"]["targets"]["sdist"]["exclude"]
    for required_exclude in ("/.github", "/.agents", "/.claude", "/uv.lock"):
        assert required_exclude in sdist_excludes


def test_readme_relative_links_resolve_on_disk() -> None:
    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    matches = list(RELATIVE_LINK_RE.finditer(readme_text))
    assert matches, "Expected relative links in README.md"
    for match in matches:
        target = match.group(2).strip()
        resolved = (REPO_ROOT / target).resolve()
        assert resolved.exists(), f"Broken relative link in README.md: {target} -> {resolved}"


def test_hatch_fancy_pypi_readme_substitutions_leave_zero_relative_links() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    hook = pyproject["tool"]["hatch"]["metadata"]["hooks"]["fancy-pypi-readme"]
    rendered = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for sub in hook["substitutions"]:
        rendered = re.sub(sub["pattern"], sub["replacement"], rendered)
    remaining = list(RELATIVE_LINK_RE.finditer(rendered))
    assert not remaining, f"Un-rewritten relative links after fancy-pypi-readme: {remaining}"
    assert "https://github.com/statmike/bigquery-data-science/blob/main/" in rendered
    assert "```mermaid" not in rendered
    assert (
        "https://raw.githubusercontent.com/statmike/bigquery-data-science/main/docs/assets/readme_architecture.png"
        in rendered
    )
    assert (REPO_ROOT / "docs" / "assets" / "social_card.png").is_file()
    assert (REPO_ROOT / "docs" / "assets" / "readme_architecture.png").is_file()
    assert (REPO_ROOT / "docs" / "assets" / "readme_architecture.svg").is_file()


def test_governance_and_ci_workflow_files_exist() -> None:
    for filename in GOVERNANCE_FILES:
        path = REPO_ROOT / filename
        assert path.is_file() and path.stat().st_size > 100, (
            f"Missing or empty governance file: {filename}"
        )
    assert (REPO_ROOT / ".github" / "workflows" / "ci.yml").is_file()
    assert (REPO_ROOT / ".github" / "workflows" / "release.yml").is_file()
    assert (REPO_ROOT / "scripts" / "check_install.sh").is_file()


def test_social_card_png_dimensions_and_html_source_exist() -> None:
    png_path = REPO_ROOT / "docs" / "assets" / "social_card.png"
    html_path = REPO_ROOT / "docs" / "assets" / "social_card.html"
    assert png_path.is_file() and html_path.is_file()
    raw = png_path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", raw[16:24])
    assert (width, height) == (1280, 640)


def test_ci_and_release_workflows_use_native_node24_actions() -> None:
    for rel in (".github/workflows/ci.yml", ".github/workflows/release.yml"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "FORCE_JAVASCRIPT_ACTIONS_TO_NODE24" not in text, rel
        assert not re.search(
            r"actions/(checkout|upload-artifact|download-artifact)@v[1-6]\b",
            text,
        ), rel
        assert not re.search(r"astral-sh/setup-uv@v([1-6]|8|9|10)(?!\.)\b", text), rel
        assert "actions/checkout@v7" in text, rel
        assert re.search(r"astral-sh/setup-uv@v(10\.\d+\.\d+|7)\b", text), rel
    release_text = (REPO_ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
    assert "actions/upload-artifact@v7" in release_text
    assert "actions/download-artifact@v8" in release_text
    assert "pypa/gh-action-pypi-publish@release/v1" in release_text


def test_release_workflow_tag_parity_accepts_rc_and_enforces_exact_prod() -> None:
    release_text = (REPO_ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    match = re.search(
        r"Verify git tag matches pyproject\.toml version.*?python3 - <<'PY'\n(.*?)\n\s*PY\b",
        release_text,
        re.DOTALL,
    )
    assert match is not None, "Could not locate tag-parity Python script in release.yml"
    lines = match.group(1).splitlines()
    indent = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
    script = "\n".join(line[indent:] if len(line) >= indent else line for line in lines)

    version = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"][
        "version"
    ]

    for valid_tag in (f"v{version}", f"v{version}rc1", f"v{version}rc12"):
        proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=REPO_ROOT,
            env={**os.environ, "GIT_TAG": valid_tag},
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, f"Expected valid tag {valid_tag!r} to pass: {proc.stderr}"

    for invalid_tag in (
        version,
        "v9.9.9",
        "v9.9.9rc1",
        f"v{version}rc",
        f"v{version}-rc1",
        f"v{version}a1",
        f"v{version}rc1extra",
    ):
        proc = subprocess.run(
            [sys.executable, "-c", script],
            cwd=REPO_ROOT,
            env={**os.environ, "GIT_TAG": invalid_tag},
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode != 0, f"Expected invalid tag {invalid_tag!r} to fail"


def test_all_notebooks_have_unified_kernelspec_and_clean_links() -> None:
    notebooks = sorted((REPO_ROOT / "bigquery-ml").rglob("*.ipynb")) + sorted(
        (REPO_ROOT / "bigquery-ai").rglob("*.ipynb")
    )
    assert len(notebooks) == 124
    leak_proj_num_re = re.compile(r"projects/[1-9]\d{10,12}/")
    v0110_executed = (
        "bigquery-ai/functions/ai_chunk_document/ai_chunk_document.ipynb",
        "bigquery-ai/functions/ai_translate/ai_translate.ipynb",
        "bigquery-ai/functions/ai_rank/ai_rank.ipynb",
        "bigquery-ai/workflows/enterprise_search_rerank/enterprise_search_rerank.ipynb",
        "bigquery-ai/workflows/rare_fraud_detection/rare_fraud_detection.ipynb",
        "bigquery-ai/workflows/document_rag/document_rag.ipynb",
        "bigquery-ai/workflows/content_analysis/content_analysis.ipynb",
        "bigquery-ai/workflows/content_moderation/content_moderation.ipynb",
        "bigquery-ai/workflows/document_intelligence/document_intelligence.ipynb",
        "bigquery-ai/workflows/log_analysis/log_analysis.ipynb",
        "bigquery-ai/workflows/claims_adjustment/claims_adjustment.ipynb",
        "bigquery-ai/data/claims/generate.ipynb",
        "bigquery-ml/pipelines/bigquery_pipelines/bigquery_pipelines.ipynb",
        "bigquery-ml/workflows/two_stage_fraud_cascade/two_stage_fraud_cascade.ipynb",
        "bigquery-ml/workflows/probability_calibration/probability_calibration.ipynb",
        "bigquery-ml/workflows/teacher_student_distillation/teacher_student_distillation.ipynb",
        "bigquery-ml/workflows/mlops_monitoring_finops/mlops_monitoring_finops.ipynb",
        "bigquery-ml/workflows/unstructured_feature_store/unstructured_feature_store.ipynb",
        "bigquery-ai/workflows/timesfm_backtesting/timesfm_backtesting.ipynb",
        "bigquery-ml/workflows/arima_backtesting/arima_backtesting.ipynb",
        "bigquery-ai/workflows/cold_start_forecasting/cold_start_forecasting.ipynb",
        "bigquery-ml/workflows/temporal_and_share_forecasting/temporal_and_share_forecasting.ipynb",
        "bigquery-ai/overview.ipynb",
    )
    for rel_nb in v0110_executed:
        nb_path = REPO_ROOT / rel_nb
        raw_text = nb_path.read_text(encoding="utf-8")
        assert not leak_proj_num_re.search(raw_text), (
            f"Unscrubbed numeric GCP project number in {nb_path}"
        )
    for nb_path in notebooks:
        raw_text = nb_path.read_text(encoding="utf-8")
        data = json.loads(raw_text)
        for cell in data.get("cells", []):
            cell_source = "".join(cell.get("source", []))
            assert "vertex-ai-mlops/blob/main/data+ai" not in cell_source
            assert "bq-ai-functions" not in cell_source
        kernelspec = data.get("metadata", {}).get("kernelspec", {})
        assert kernelspec.get("name") == "bigquery-data-science"
        assert kernelspec.get("display_name") == "BigQuery Data Science"


def test_uv_lock_contains_only_public_pypi_urls() -> None:
    lock_text = (REPO_ROOT / "uv.lock").read_text(encoding="utf-8")
    registries = set(re.findall(r'registry\s*=\s*"([^"]+)"', lock_text))
    assert registries == {"https://pypi.org/simple"}
    assert "devpi" not in lock_text
