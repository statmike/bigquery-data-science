"""Dynamic filesystem count, workflow-index, and visual-asset parity verification."""

from __future__ import annotations

import json
import re
import struct
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from bigquery_data_science.tooling.manifest import MANIFEST_FILENAME

_SKIP_DIRS: frozenset[str] = frozenset(
    {".venv", ".ipynb_checkpoints", "__pycache__", ".git", "node_modules"}
)
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_PNG_IHDR_CHUNK = b"IHDR"
_PNG_HEADER_BYTES = 24
_AUDIT_LOG_MARKER = "## Audit Log"

EXPECTED_PNG_DIMENSIONS: Mapping[str, tuple[int, int]] = MappingProxyType(
    {
        "docs/assets/readme_architecture.png": (1280, 504),
        "docs/assets/social_card.png": (1280, 640),
    }
)

_WORKFLOW_DOMAINS: tuple[tuple[str, str], ...] = (
    ("bigquery-ml", "bigquery-ml/reference/workflows-and-pipelines.md"),
    ("bigquery-ai", "bigquery-ai/reference/workflows.md"),
)

_WORKFLOW_TABLE_ROW_RE = re.compile(
    r"^\|\s*\[[^\]]+\]\(workflows/([a-z0-9_]+)/\)\s*\|", re.MULTILINE
)


@dataclass(frozen=True)
class RepoCounts:
    """Live filesystem ground-truth counts across notebooks, skills, SQL, and guides."""

    ml_notebooks: int
    ai_notebooks: int
    total_notebooks: int
    ml_narratives: int
    ai_narratives: int
    total_narratives: int
    ml_models: int
    ml_functions: int
    ml_workflows: int
    ml_pipelines: int
    ai_functions: int
    ai_workflows: int
    total_workflows: int
    ml_sql_scripts: int
    ai_sql_scripts: int
    total_sql_scripts: int
    ml_model_sql_scripts: int
    ml_function_sql_scripts: int
    ml_workflow_sql_scripts: int
    ml_pipeline_sql_scripts: int
    ai_function_sql_scripts: int
    ml_syntax_cards: int
    ai_syntax_cards: int
    total_syntax_cards: int
    total_skills: int
    ds_guides: int
    ml_guides: int
    ai_guides: int
    mlops_guides: int
    total_guides: int
    ml_domain_guides: int
    ai_domain_guides: int
    total_domain_guides: int

    def to_dict(self) -> dict[str, int]:
        """Convert all computed ground-truth counts to a JSON-serializable dictionary."""
        return {
            "ml_notebooks": self.ml_notebooks,
            "ai_notebooks": self.ai_notebooks,
            "total_notebooks": self.total_notebooks,
            "ml_narratives": self.ml_narratives,
            "ai_narratives": self.ai_narratives,
            "total_narratives": self.total_narratives,
            "ml_models": self.ml_models,
            "ml_functions": self.ml_functions,
            "ml_workflows": self.ml_workflows,
            "ml_pipelines": self.ml_pipelines,
            "ai_functions": self.ai_functions,
            "ai_workflows": self.ai_workflows,
            "total_workflows": self.total_workflows,
            "ml_sql_scripts": self.ml_sql_scripts,
            "ai_sql_scripts": self.ai_sql_scripts,
            "total_sql_scripts": self.total_sql_scripts,
            "ml_model_sql_scripts": self.ml_model_sql_scripts,
            "ml_function_sql_scripts": self.ml_function_sql_scripts,
            "ml_workflow_sql_scripts": self.ml_workflow_sql_scripts,
            "ml_pipeline_sql_scripts": self.ml_pipeline_sql_scripts,
            "ai_function_sql_scripts": self.ai_function_sql_scripts,
            "ml_syntax_cards": self.ml_syntax_cards,
            "ai_syntax_cards": self.ai_syntax_cards,
            "total_syntax_cards": self.total_syntax_cards,
            "total_skills": self.total_skills,
            "ds_guides": self.ds_guides,
            "ml_guides": self.ml_guides,
            "ai_guides": self.ai_guides,
            "mlops_guides": self.mlops_guides,
            "total_guides": self.total_guides,
            "ml_domain_guides": self.ml_domain_guides,
            "ai_domain_guides": self.ai_domain_guides,
            "total_domain_guides": self.total_domain_guides,
        }


@dataclass(frozen=True)
class CountParityFinding:
    """Single count, workflow-index, narrative-sync, or visual parity discrepancy."""

    category: str
    path: str
    message: str

    def to_dict(self) -> dict[str, str]:
        """Convert this finding to a JSON-serializable dictionary."""
        return {
            "category": self.category,
            "path": self.path,
            "message": self.message,
        }

    def format(self) -> str:
        """Render a concise one-line diagnostic."""
        return f"{self.path} [{self.category}]: {self.message}"


@dataclass
class CountParityResult:
    """Structured outcome of `check_count_parity`."""

    counts: RepoCounts
    checked_files: int
    checked_workflows: int
    checked_visuals: int
    findings: list[CountParityFinding] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        """Return True when zero count, index, or visual discrepancies were found."""
        return not self.findings

    def to_dict(self) -> dict[str, object]:
        """Convert the parity result to a JSON-serializable dictionary."""
        return {
            "ok": self.ok,
            "checked_files": self.checked_files,
            "checked_workflows": self.checked_workflows,
            "checked_visuals": self.checked_visuals,
            "counts": self.counts.to_dict(),
            "findings": [finding.to_dict() for finding in self.findings],
        }

    def format_text(self) -> str:
        """Render a human-readable summary for CLI output."""
        c = self.counts
        summary = (
            f"{c.total_notebooks} notebooks ({c.total_narratives} topic narratives: "
            f"{c.ml_narratives} ML + {c.ai_narratives} AI), "
            f"{c.total_workflows} workflows ({c.ml_workflows} ML + {c.ai_workflows} AI), "
            f"{c.ml_pipelines} pipelines, {c.total_sql_scripts} SQL scripts, "
            f"{c.total_syntax_cards} syntax cards, {c.total_guides} skill guides"
        )
        if self.ok:
            return (
                f"OK: count, workflow-index, and visual parity verified across "
                f"{self.checked_files} surfaces, {self.checked_workflows} workflows, and "
                f"{self.checked_visuals} PNGs ({summary})"
            )
        lines = [
            f"FAIL: {len(self.findings)} parity finding(s) across {self.checked_files} surfaces "
            f"({summary})"
        ]
        for finding in self.findings:
            lines.append(f"  - {finding.format()}")
        return "\n".join(lines)


def _iter_files(directory: Path, pattern: str) -> list[Path]:
    """Return sorted recursive matches under `directory`, skipping transient dirs."""
    if not directory.is_dir():
        return []
    return [
        path
        for path in sorted(directory.rglob(pattern))
        if path.is_file() and not (_SKIP_DIRS & set(path.parts))
    ]


def _discover_topic_slugs(category_dir: Path) -> list[str]:
    """Return sorted topic subdirectory names under `category_dir` containing a `.ipynb`."""
    if not category_dir.is_dir():
        return []
    slugs: list[str] = []
    for child in sorted(category_dir.iterdir()):
        if not child.is_dir() or child.name in _SKIP_DIRS:
            continue
        if any(nb.is_file() for nb in child.glob("*.ipynb")):
            slugs.append(child.name)
    return slugs


def _count_markdown_files(directory: Path, *, exclude_index: bool = False) -> int:
    """Count top-level `.md` files inside `directory`."""
    if not directory.is_dir():
        return 0
    return sum(
        1
        for path in directory.glob("*.md")
        if path.is_file() and (not exclude_index or path.name != "INDEX.md")
    )


def compute_repo_counts(
    repo_root: Path,
    skills_root: Path | None = None,
) -> RepoCounts:
    """Dynamically compute all live ground-truth counts from `repo_root` and `skills_root`."""
    resolved_repo = repo_root.resolve()
    resolved_skills = (
        skills_root.resolve() if skills_root is not None else (resolved_repo / "skills").resolve()
    )

    ml_root = resolved_repo / "bigquery-ml"
    ai_root = resolved_repo / "bigquery-ai"

    ml_notebooks = len(_iter_files(ml_root, "*.ipynb"))
    ai_notebooks = len(_iter_files(ai_root, "*.ipynb"))

    ml_narratives = _count_markdown_files(resolved_skills / "bigquery-ml" / "narrative")
    ai_narratives = _count_markdown_files(resolved_skills / "bigquery-ai" / "narrative")

    ml_models = len(_discover_topic_slugs(ml_root / "models"))
    ml_functions = len(_discover_topic_slugs(ml_root / "functions"))
    ml_workflows = len(_discover_topic_slugs(ml_root / "workflows"))
    ml_pipelines = len(_discover_topic_slugs(ml_root / "pipelines"))

    ai_functions = len(_discover_topic_slugs(ai_root / "functions"))
    ai_workflows = len(_discover_topic_slugs(ai_root / "workflows"))

    ml_sql_scripts = len(_iter_files(ml_root, "*.sql"))
    ai_sql_scripts = len(_iter_files(ai_root, "*.sql"))

    ml_model_sql = len(_iter_files(ml_root / "models", "*.sql"))
    ml_function_sql = len(_iter_files(ml_root / "functions", "*.sql"))
    ml_workflow_sql = len(_iter_files(ml_root / "workflows", "*.sql"))
    ml_pipeline_sql = len(_iter_files(ml_root / "pipelines", "*.sql"))
    ai_function_sql = len(_iter_files(ai_root / "functions", "*.sql"))

    ml_syntax_cards = _count_markdown_files(
        resolved_skills / "bigquery-ml" / "syntax",
        exclude_index=True,
    )
    ai_syntax_cards = _count_markdown_files(
        resolved_skills / "bigquery-ai" / "syntax",
        exclude_index=True,
    )

    total_skills = (
        sum(
            1
            for child in resolved_skills.iterdir()
            if child.is_dir() and (child / "SKILL.md").is_file()
        )
        if resolved_skills.is_dir()
        else 0
    )

    ds_guides = _count_markdown_files(resolved_skills / "bigquery-data-science" / "reference")
    ml_guides = _count_markdown_files(resolved_skills / "bigquery-ml" / "reference")
    ai_guides = _count_markdown_files(resolved_skills / "bigquery-ai" / "reference")
    mlops_guides = _count_markdown_files(resolved_skills / "bigquery-mlops" / "reference")
    total_guides = (
        sum(
            _count_markdown_files(child / "reference")
            for child in resolved_skills.iterdir()
            if child.is_dir() and (child / "SKILL.md").is_file()
        )
        if resolved_skills.is_dir()
        else 0
    )

    ml_domain_guides = _count_markdown_files(ml_root / "reference")
    ai_domain_guides = _count_markdown_files(ai_root / "reference")

    return RepoCounts(
        ml_notebooks=ml_notebooks,
        ai_notebooks=ai_notebooks,
        total_notebooks=ml_notebooks + ai_notebooks,
        ml_narratives=ml_narratives,
        ai_narratives=ai_narratives,
        total_narratives=ml_narratives + ai_narratives,
        ml_models=ml_models,
        ml_functions=ml_functions,
        ml_workflows=ml_workflows,
        ml_pipelines=ml_pipelines,
        ai_functions=ai_functions,
        ai_workflows=ai_workflows,
        total_workflows=ml_workflows + ai_workflows,
        ml_sql_scripts=ml_sql_scripts,
        ai_sql_scripts=ai_sql_scripts,
        total_sql_scripts=ml_sql_scripts + ai_sql_scripts,
        ml_model_sql_scripts=ml_model_sql,
        ml_function_sql_scripts=ml_function_sql,
        ml_workflow_sql_scripts=ml_workflow_sql,
        ml_pipeline_sql_scripts=ml_pipeline_sql,
        ai_function_sql_scripts=ai_function_sql,
        ml_syntax_cards=ml_syntax_cards,
        ai_syntax_cards=ai_syntax_cards,
        total_syntax_cards=ml_syntax_cards + ai_syntax_cards,
        total_skills=total_skills,
        ds_guides=ds_guides,
        ml_guides=ml_guides,
        ai_guides=ai_guides,
        mlops_guides=mlops_guides,
        total_guides=total_guides,
        ml_domain_guides=ml_domain_guides,
        ai_domain_guides=ai_domain_guides,
        total_domain_guides=ml_domain_guides + ai_domain_guides,
    )


def read_png_dimensions(png_path: Path) -> tuple[int, int]:
    """Parse `(width, height)` directly from a PNG file's IHDR header using stdlib `struct`."""
    with png_path.open("rb") as handle:
        header = handle.read(_PNG_HEADER_BYTES)
    if len(header) < _PNG_HEADER_BYTES:
        raise ValueError(f"truncated PNG header ({len(header)} bytes)")
    if header[:8] != _PNG_SIGNATURE:
        raise ValueError("invalid PNG signature")
    if header[12:16] != _PNG_IHDR_CHUNK:
        raise ValueError(f"missing IHDR chunk (found {header[12:16]!r})")
    width, height = struct.unpack(">II", header[16:24])
    return int(width), int(height)


def _read_text_or_record(
    path: Path,
    rel_label: str,
    findings: list[CountParityFinding],
    category: str = "count",
) -> str | None:
    """Read UTF-8 text from `path`, recording a finding when missing."""
    if not path.is_file():
        findings.append(
            CountParityFinding(category=category, path=rel_label, message="file missing")
        )
        return None
    return path.read_text(encoding="utf-8")


def _format_tuple(values: Sequence[int]) -> str:
    """Format an integer tuple concisely for mismatch messages."""
    if len(values) == 1:
        return str(values[0])
    return "(" + ", ".join(str(v) for v in values) + ")"


def _assert_pattern_counts(
    rel_path: str,
    text: str,
    label: str,
    pattern: str,
    expected: Sequence[int],
    findings: list[CountParityFinding],
    *,
    flags: int = 0,
) -> None:
    """Verify every regex match in `text` reports the exact expected integer counts."""
    matches = list(re.finditer(pattern, text, flags))
    expected_tuple = tuple(expected)
    if not matches:
        findings.append(
            CountParityFinding(
                category="count",
                path=rel_path,
                message=(
                    f"missing expected count phrase for {label} "
                    f"(expected {_format_tuple(expected_tuple)})"
                ),
            )
        )
        return
    for match in matches:
        found = tuple(int(group) for group in match.groups())
        if found != expected_tuple:
            findings.append(
                CountParityFinding(
                    category="count",
                    path=rel_path,
                    message=(
                        f"{label} mismatch: expected {_format_tuple(expected_tuple)}, "
                        f"found {_format_tuple(found)}"
                    ),
                )
            )


def _check_readme(
    repo_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> None:
    """Verify all dynamic count surfaces in root `README.md`."""
    rel = "README.md"
    text = _read_text_or_record(repo_root / rel, rel, findings)
    if text is None:
        return

    checks: tuple[tuple[str, str, tuple[int, ...]], ...] = (
        (
            "summary line (topic notebooks & SQL)",
            r"distilled directly from (\d+) live-executed (?:topic )?notebooks "
            r"and (\d+) SQL scripts",
            (counts.total_narratives, counts.total_sql_scripts),
        ),
        (
            "skills.sh badge",
            r"skills\.sh-(\d+)%20Agent%20Skills",
            (counts.total_skills,),
        ),
        (
            "BigQuery ML badge",
            r"BigQuery%20ML-(\d+)%20Notebooks%20%26%20(\d+)%20SQL",
            (counts.ml_narratives, counts.ml_sql_scripts),
        ),
        (
            "BigQuery AI badge",
            r"BigQuery%20AI-(\d+)%20Notebooks%20%26%20(\d+)%20SQL",
            (counts.ai_narratives, counts.ai_sql_scripts),
        ),
        (
            "BigQuery MLOps badge",
            r"BigQuery%20MLOps-(\d+)%20Pipelines",
            (counts.ml_pipelines,),
        ),
        (
            "metric strip topic notebooks",
            r"`(\d+) live-verified (?:topic )?notebooks`",
            (counts.total_narratives,),
        ),
        (
            "metric strip SQL scripts",
            r"`(\d+) SQL scripts`",
            (counts.total_sql_scripts,),
        ),
        (
            "metric strip composable skills",
            r"`(\d+) Composable Agent Skills`",
            (counts.total_skills,),
        ),
        (
            "metric strip reference guides",
            r"`(\d+) Reference & Playbook Guides`",
            (counts.total_guides,),
        ),
        (
            "metric strip syntax cards",
            r"`(\d+) <25 KB syntax cards`",
            (counts.total_syntax_cards,),
        ),
        (
            "Mermaid bigquery-ml header",
            r"bigquery-ml/</b> \((\d+) Notebooks · (\d+) SQL\)",
            (counts.ml_narratives, counts.ml_sql_scripts),
        ),
        (
            "Mermaid bigquery-ml models & families",
            r"(\d+) CREATE MODEL · (\d+) ML\.\* Families",
            (counts.ml_models, counts.ml_functions),
        ),
        (
            "Mermaid bigquery-ml workflows & pipelines",
            r"(\d+) Applied Workflows · (\d+) MLOps Pipelines",
            (counts.ml_workflows, counts.ml_pipelines),
        ),
        (
            "Mermaid bigquery-ai header",
            r"bigquery-ai/</b> \((\d+) Notebooks · (\d+) SQL\)",
            (counts.ai_narratives, counts.ai_sql_scripts),
        ),
        (
            "Mermaid bigquery-ai functions",
            r"(\d+) AI\.\* & Cloud AI SQL Functions",
            (counts.ai_functions,),
        ),
        (
            "Mermaid bigquery-ai workflows",
            r"(\d+) Multi-Function Workflows",
            (counts.ai_workflows,),
        ),
        (
            "Mermaid domain reference guides",
            r"<b>(\d+) Deep Reference Guides</b><br/>bigquery-ml/reference/ \((\d+) Guides\)"
            r"<br/>bigquery-ai/reference/ \((\d+) Guides\)",
            (counts.total_domain_guides, counts.ml_domain_guides, counts.ai_domain_guides),
        ),
        (
            "Mermaid MLOps orchestrators",
            r"(\d+) Orchestrators · Vertex AI Registry",
            (counts.ml_pipelines,),
        ),
        (
            "Mermaid Lens 1 routers",
            r"(\d+) SKILL\.md Routers",
            (counts.total_skills,),
        ),
        (
            "Mermaid Lens 2 guides",
            r"(\d+) Decision & Governance Guides",
            (counts.total_guides,),
        ),
        (
            "Mermaid Lens 3 syntax cards",
            r"(\d+) Surgical Syntax Cards",
            (counts.total_syntax_cards,),
        ),
        (
            "Mermaid Lens 4 walkthroughs",
            r"(\d+) Worked Walkthroughs",
            (counts.total_narratives,),
        ),
        (
            "What you just found layer 1 counts",
            r"model type \(`(\d+)`\), `ML\.\*` function \(`(\d+)` families\), `AI\.\*` / Cloud AI "
            r"function \(`(\d+)`\), composed workflow \(`(\d+)`\), and MLOps orchestration "
            r"pipeline \(`(\d+)`\)",
            (
                counts.ml_models,
                counts.ml_functions,
                counts.ai_functions,
                counts.total_workflows,
                counts.ml_pipelines,
            ),
        ),
        (
            "What you just found SQL & domain guides",
            r"\(`(\d+)` `\.sql` files\) and `(\d+)` deep domain reference guides",
            (counts.total_sql_scripts, counts.total_domain_guides),
        ),
        (
            "What you just found 4 progressive lenses",
            r"`(\d+)` reference guides \$\\to\$ `(\d+)` `<25 KB` syntax cards \$\\to\$ "
            r"`(\d+)` clean narratives",
            (counts.total_guides, counts.total_syntax_cards, counts.total_narratives),
        ),
        (
            "Journey 2 search comment",
            r"Search across all (\d+) syntax cards, (\d+) reference guides, and (\d+) narratives",
            (counts.total_syntax_cards, counts.total_guides, counts.total_narratives),
        ),
        (
            "Journey 3 heading",
            r"### Journey 3 — Run the (\d+) ground-truth (?:topic )?notebooks",
            (counts.total_narratives,),
        ),
        (
            "[notebooks] extra scope",
            r"`?\[notebooks\]`?\*\* \| [^|\n]*\ball (\d+) notebooks",
            (counts.total_notebooks,),
        ),
        (
            "Bundled Skills table bigquery-ml models",
            r"(\d+) `CREATE MODEL` types",
            (counts.ml_models,),
        ),
        (
            "Bundled Skills table bigquery-ml workflows & pipelines",
            r"(\d+) workflows, and (\d+) production orchestration patterns",
            (counts.ml_workflows, counts.ml_pipelines),
        ),
        (
            "Bundled Skills table bigquery-ai functions",
            r"(\d+) SQL functions across",
            (counts.ai_functions,),
        ),
        (
            "Bundled Skills table bigquery-ai workflows",
            r"plus (\d+) multi-function workflows",
            (counts.ai_workflows,),
        ),
        (
            "Bundled Skills table bigquery-mlops orchestrators",
            r"across (\d+) orchestration engines",
            (counts.ml_pipelines,),
        ),
        (
            "Lens 4 narrative file count",
            r"`skills/\*/narrative/\*\.md` \(`(\d+)` files\)",
            (counts.total_narratives,),
        ),
        (
            "Navigator heading",
            r"### 7-Stage Problem-First Data Science Navigator "
            r"\(All (\d+) Workflows & (\d+) Pipelines\)",
            (counts.total_workflows, counts.ml_pipelines),
        ),
        (
            "Hub intro count",
            r"Instead of scrolling through (\d+) individual rows",
            (counts.total_narratives,),
        ),
        (
            "Hub table bigquery-ml reference guides",
            r"`1` overview \+ `(\d+)` guides",
            (counts.ml_domain_guides,),
        ),
        (
            "Hub table bigquery-ml/models/",
            r"bigquery-ml/models/\)\*\* \| `(\d+)` folders \(`(\d+)` `\.ipynb`, `(\d+)` `\.sql`\)",
            (counts.ml_models, counts.ml_models, counts.ml_model_sql_scripts),
        ),
        (
            "Hub table bigquery-ml/functions/",
            r"bigquery-ml/functions/\)\*\* \| `(\d+)` folders "
            r"\(`(\d+)` `\.ipynb`, `(\d+)` `\.sql`\)",
            (counts.ml_functions, counts.ml_functions, counts.ml_function_sql_scripts),
        ),
        (
            "Hub table bigquery-ml/workflows/",
            r"bigquery-ml/workflows/\)\*\* \| `(\d+)` folders "
            r"\(`(\d+)` `\.ipynb`, `(\d+)` `\.sql`\)",
            (counts.ml_workflows, counts.ml_workflows, counts.ml_workflow_sql_scripts),
        ),
        (
            "Hub table bigquery-ml/pipelines/",
            r"bigquery-ml/pipelines/\)\*\* \| `(\d+)` folders "
            r"\(`(\d+)` `\.ipynb`, `(\d+)` `\.sql`\)",
            (counts.ml_pipelines, counts.ml_pipelines, counts.ml_pipeline_sql_scripts),
        ),
        (
            "Hub table bigquery-ai reference guides",
            r"`3` setup/overview/data \+ `(\d+)` guides",
            (counts.ai_domain_guides,),
        ),
        (
            "Hub table bigquery-ai/functions/",
            r"bigquery-ai/functions/\)\*\* \| `(\d+)` folders "
            r"\(`(\d+)` `\.ipynb`, `(\d+)` `\.sql`\)",
            (counts.ai_functions, counts.ai_functions, counts.ai_function_sql_scripts),
        ),
        (
            "Hub table bigquery-ai/workflows/",
            r"bigquery-ai/workflows/\)\*\* \| `(\d+)` folders \(`(\d+)` `\.ipynb`\)",
            (counts.ai_workflows, counts.ai_workflows),
        ),
        (
            "Hub table Agent Skills summary",
            r"`(\d+)` `SKILL\.md` \+ `(\d+)` guides \+ `(\d+)` syntax cards \+ `(\d+)` narratives",
            (
                counts.total_skills,
                counts.total_guides,
                counts.total_syntax_cards,
                counts.total_narratives,
            ),
        ),
    )
    for label, pattern, expected in checks:
        _assert_pattern_counts(rel, text, label, pattern, expected, findings)


def _check_pyproject(
    repo_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> None:
    """Verify description and `[notebooks]` scope comment in `pyproject.toml`."""
    rel = "pyproject.toml"
    text = _read_text_or_record(repo_root / rel, rel, findings)
    if text is None:
        return
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        findings.append(
            CountParityFinding(category="count", path=rel, message=f"invalid TOML: {exc}")
        )
        return
    project = data.get("project")
    description = project.get("description", "") if isinstance(project, dict) else ""
    _assert_pattern_counts(
        rel,
        str(description),
        "project.description live-verified count",
        r"(\d+) live-verified",
        (counts.total_narratives,),
        findings,
    )
    _assert_pattern_counts(
        rel,
        text,
        "[notebooks] optional-dependencies comment",
        r"# Core notebook runtime for all (\d+) notebooks",
        (counts.total_notebooks,),
        findings,
    )


def _check_contributing(
    repo_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> None:
    """Verify topic-notebook and total-notebook counts in `CONTRIBUTING.md`."""
    rel = "CONTRIBUTING.md"
    text = _read_text_or_record(repo_root / rel, rel, findings)
    if text is None:
        return
    _assert_pattern_counts(
        rel,
        text,
        "intro live-executed count",
        r"\*\*(\d+) live-executed BigQuery ML and BigQuery AI "
        r"(?:topic )?notebooks and SQL scripts\*\*",
        (counts.total_narratives,),
        findings,
    )
    _assert_pattern_counts(
        rel,
        text,
        "sync_headers.py total notebook count",
        r"verifies all (\d+) notebooks",
        (counts.total_notebooks,),
        findings,
    )


def _check_plugin_and_marketplace(
    repo_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> None:
    """Verify `plugin.json` and `.claude-plugin/marketplace.json` counts."""
    plugin_rel = "plugin.json"
    plugin_text = _read_text_or_record(repo_root / plugin_rel, plugin_rel, findings)
    if plugin_text is not None:
        try:
            plugin_data = json.loads(plugin_text)
        except json.JSONDecodeError as exc:
            findings.append(
                CountParityFinding(
                    category="count", path=plugin_rel, message=f"invalid JSON: {exc}"
                )
            )
        else:
            desc = str(plugin_data.get("description", "")) if isinstance(plugin_data, dict) else ""
            _assert_pattern_counts(
                plugin_rel,
                desc,
                "description live-verified walkthroughs",
                r"(\d+) live-verified walkthroughs",
                (counts.total_narratives,),
                findings,
            )

    mp_rel = ".claude-plugin/marketplace.json"
    mp_text = _read_text_or_record(repo_root / mp_rel, mp_rel, findings)
    if mp_text is not None:
        try:
            mp_data = json.loads(mp_text)
        except json.JSONDecodeError as exc:
            findings.append(
                CountParityFinding(category="count", path=mp_rel, message=f"invalid JSON: {exc}")
            )
        else:
            meta = mp_data.get("metadata") if isinstance(mp_data, dict) else None
            meta_desc = str(meta.get("description", "")) if isinstance(meta, dict) else ""
            _assert_pattern_counts(
                mp_rel,
                meta_desc,
                "metadata.description live-executed count",
                r"(\d+) live-executed",
                (counts.total_narratives,),
                findings,
            )
            plugins = mp_data.get("plugins") if isinstance(mp_data, dict) else None
            if isinstance(plugins, list):
                mlops_entries = [
                    p for p in plugins if isinstance(p, dict) and p.get("name") == "bigquery-mlops"
                ]
                if mlops_entries:
                    _assert_pattern_counts(
                        mp_rel,
                        str(mlops_entries[0].get("description", "")),
                        "bigquery-mlops orchestration patterns",
                        r"(\d+) orchestration patterns",
                        (counts.ml_pipelines,),
                        findings,
                    )


def _check_skill_files(
    skills_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> None:
    """Verify counts in all 4 `SKILL.md` files, playbooks, and `skills/PLANS.md`."""
    # 6. skills/bigquery-data-science/SKILL.md
    ds_rel = "skills/bigquery-data-science/SKILL.md"
    ds_text = _read_text_or_record(
        skills_root / "bigquery-data-science" / "SKILL.md", ds_rel, findings
    )
    if ds_text is not None:
        ds_checks: tuple[tuple[str, str, tuple[int, ...]], ...] = (
            (
                "total workflows and pipelines",
                r"across the (\d+) workflows and (\d+) pipelines",
                (counts.total_workflows, counts.ml_pipelines),
            ),
            ("bigquery-ml model types", r"across (\d+) model types", (counts.ml_models,)),
            (
                "bigquery-ml end-to-end workflows",
                r"and (\d+) end-to-end workflows",
                (counts.ml_workflows,),
            ),
            (
                "bigquery-ai functions",
                r"— (\d+) zero-training foundation & Cloud AI functions",
                (counts.ai_functions,),
            ),
            (
                "bigquery-ai composed workflows",
                r"plus (\d+) composed workflows",
                (counts.ai_workflows,),
            ),
            (
                "bigquery-mlops orchestrators",
                r"the (\d+) production orchestrators",
                (counts.ml_pipelines,),
            ),
            (
                "Unified Workflow Index link",
                r"Unified (\d+)-Workflow Index",
                (counts.total_workflows,),
            ),
        )
        for label, pattern, expected in ds_checks:
            _assert_pattern_counts(ds_rel, ds_text, label, pattern, expected, findings)

    # 7. skills/bigquery-ml/SKILL.md
    ml_rel = "skills/bigquery-ml/SKILL.md"
    ml_text = _read_text_or_record(skills_root / "bigquery-ml" / "SKILL.md", ml_rel, findings)
    if ml_text is not None:
        ml_checks: tuple[tuple[str, str, tuple[int, ...]], ...] = (
            (
                "model/workflow/pipeline summary",
                r"(\d+) model types, \d+ functions, (\d+) workflows, and "
                r"(\d+) (?:orchestration )?pipelines",
                (counts.ml_models, counts.ml_workflows, counts.ml_pipelines),
            ),
            (
                "Lens 2 workflows-and-pipelines entry",
                r"— (\d+) composed workflows .*? and (\d+) production orchestration pipelines",
                (counts.ml_workflows, counts.ml_pipelines),
            ),
            (
                "Lens 3 syntax cards count",
                r"\((\d+) H2-sliced syntax cards\)",
                (counts.ml_syntax_cards,),
            ),
            (
                "Lens 4 extracted notebook narratives",
                r"(\d+) extracted notebook narratives",
                (counts.ml_narratives,),
            ),
        )
        for label, pattern, expected in ml_checks:
            _assert_pattern_counts(ml_rel, ml_text, label, pattern, expected, findings)

    # 8. skills/bigquery-ai/SKILL.md
    ai_rel = "skills/bigquery-ai/SKILL.md"
    ai_text = _read_text_or_record(skills_root / "bigquery-ai" / "SKILL.md", ai_rel, findings)
    if ai_text is not None:
        ai_checks: tuple[tuple[str, str, tuple[int, ...]], ...] = (
            (
                "functions and composed workflows",
                r"all (\d+) functions and (\d+) composed workflows",
                (counts.ai_functions, counts.ai_workflows),
            ),
            (
                "Lens 2 workflows entry",
                r"— (\d+) composed end-to-end workflows",
                (counts.ai_workflows,),
            ),
            (
                "Lens 3 syntax cards count",
                r"\((\d+) H2-sliced syntax cards\)",
                (counts.ai_syntax_cards,),
            ),
            (
                "Lens 4 extracted notebook narratives",
                r"(\d+) extracted notebook narratives",
                (counts.ai_narratives,),
            ),
        )
        for label, pattern, expected in ai_checks:
            _assert_pattern_counts(ai_rel, ai_text, label, pattern, expected, findings)

    # 9. skills/bigquery-mlops/SKILL.md
    mlops_rel = "skills/bigquery-mlops/SKILL.md"
    mlops_text = _read_text_or_record(
        skills_root / "bigquery-mlops" / "SKILL.md", mlops_rel, findings
    )
    if mlops_text is not None:
        mlops_checks: tuple[tuple[str, str, tuple[int, ...]], ...] = (
            (
                "frontmatter orchestrator count",
                r"across (\d+) production orchestrators",
                (counts.ml_pipelines,),
            ),
            ("sister skill model types", r"the (\d+) model types", (counts.ml_models,)),
            (
                "unified workflow + pipeline index",
                r"unified (\d+)-workflow \+ (\d+)-pipeline",
                (counts.total_workflows, counts.ml_pipelines),
            ),
        )
        for label, pattern, expected in mlops_checks:
            _assert_pattern_counts(mlops_rel, mlops_text, label, pattern, expected, findings)

    # 10. skills/bigquery-data-science/reference/cross-skill-playbooks.md
    pb_rel = "skills/bigquery-data-science/reference/cross-skill-playbooks.md"
    pb_text = _read_text_or_record(
        skills_root / "bigquery-data-science" / "reference" / "cross-skill-playbooks.md",
        pb_rel,
        findings,
    )
    if pb_text is not None:
        pb_checks: tuple[tuple[str, str, tuple[int, ...], int], ...] = (
            (
                "H1 Unified Workflow Index",
                r"^# .*Unified (\d+)-Workflow Index$",
                (counts.total_workflows,),
                re.MULTILINE,
            ),
            (
                "TOC Unified Workflow Index label and anchor",
                r"all (\d+) workflows & (\d+) pipelines\]\("
                r"#3-unified-7-stage-problem-first-index-of-all-(\d+)-workflows--(\d+)-pipelines\)",
                (
                    counts.total_workflows,
                    counts.ml_pipelines,
                    counts.total_workflows,
                    counts.ml_pipelines,
                ),
                0,
            ),
            (
                "Section 3 H2 Unified Workflow Index",
                r"^## 3\. Unified 7-stage problem-first index of all "
                r"(\d+) workflows & (\d+) pipelines$",
                (counts.total_workflows, counts.ml_pipelines),
                re.MULTILINE,
            ),
        )
        for label, pattern, expected, flags in pb_checks:
            _assert_pattern_counts(pb_rel, pb_text, label, pattern, expected, findings, flags=flags)

    # 11. skills/PLANS.md (active portion strictly above `## Audit Log`)
    plans_rel = "skills/PLANS.md"
    plans_text = _read_text_or_record(skills_root / "PLANS.md", plans_rel, findings)
    if plans_text is not None:
        active_plans = plans_text.split(_AUDIT_LOG_MARKER, 1)[0]
        plans_checks: tuple[tuple[str, str, tuple[int, ...]], ...] = (
            (
                "Lens 3 syntax cards per domain",
                r"`bigquery-ml/reference/\*\.md` \((\d+) cards\) and "
                r"`bigquery-ai/reference/\*\.md` \((\d+) cards\)",
                (counts.ml_syntax_cards, counts.ai_syntax_cards),
            ),
            (
                "Lens 4 walkthrough total",
                r"Lens 4 \(`narrative/<topic>\.md`, (\d+) walkthroughs\)",
                (counts.total_narratives,),
            ),
            (
                "Lens 4 ML and AI topic notebooks",
                r"all (\d+) `bigquery-ml` topic notebooks and (\d+) `bigquery-ai` topic notebooks",
                (counts.ml_narratives, counts.ai_narratives),
            ),
            (
                "Mermaid Lens 2 total guides",
                r"skills/\*/reference/\*\.md · (\d+) Guides",
                (counts.total_guides,),
            ),
            (
                "Mermaid Lens 2 bigquery-data-science guides",
                r"bigquery-data-science/reference/</b> \((\d+)\)",
                (counts.ds_guides,),
            ),
            (
                "Mermaid Lens 2 ML & AI guides",
                r"bigquery-ml/ \((\d+)\) &amp; bigquery-ai/ \((\d+)\)",
                (counts.ml_guides, counts.ai_guides),
            ),
            (
                "Mermaid Lens 2 bigquery-mlops guides",
                r"bigquery-mlops/reference/</b> \((\d+)\)",
                (counts.mlops_guides,),
            ),
            (
                "Mermaid Lens 3 total syntax cards",
                r"Lens 3 — (\d+) Per-Statement Syntax Cards",
                (counts.total_syntax_cards,),
            ),
            (
                "Mermaid Lens 3 ML & AI syntax cards",
                r"(\d+) ML Cards · (\d+) AI Cards",
                (counts.ml_syntax_cards, counts.ai_syntax_cards),
            ),
            (
                "Mermaid Lens 4 total walkthroughs",
                r"Lens 4 — (\d+) Worked Walkthroughs",
                (counts.total_narratives,),
            ),
            (
                "Mermaid Lens 4 ML & AI walkthroughs",
                r"(\d+) ML Walkthroughs · (\d+) AI Walkthroughs",
                (counts.ml_narratives, counts.ai_narratives),
            ),
        )
        for label, pattern, expected in plans_checks:
            _assert_pattern_counts(plans_rel, active_plans, label, pattern, expected, findings)


def _check_domain_readmes(
    repo_root: Path,
    skills_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> None:
    """Verify workflow/model/pipeline counts in domain READMEs and AI workflow guide."""
    ml_readme_rel = "bigquery-ml/README.md"
    ml_readme = _read_text_or_record(repo_root / ml_readme_rel, ml_readme_rel, findings)
    if ml_readme is not None:
        for label, pattern, expected in (
            (
                "Mermaid CREATE MODEL types",
                r"CREATE MODEL \((\d+) Model Types\)",
                (counts.ml_models,),
            ),
            (
                "Mermaid orchestration pipelines",
                r"(\d+) Production Orchestration Pipelines",
                (counts.ml_pipelines,),
            ),
            (
                "Project Structure workflows count",
                r"workflows/\s+◄ End-to-end composed SQL logic \((\d+) workflows\)",
                (counts.ml_workflows,),
            ),
            (
                "Project Structure pipelines count",
                r"pipelines/\s+◄ Orchestration / MLOps \((\d+) pipelines:",
                (counts.ml_pipelines,),
            ),
        ):
            _assert_pattern_counts(ml_readme_rel, ml_readme, label, pattern, expected, findings)
        ml_wf_rows = _WORKFLOW_TABLE_ROW_RE.findall(ml_readme)
        if len(ml_wf_rows) != counts.ml_workflows:
            findings.append(
                CountParityFinding(
                    category="count",
                    path=ml_readme_rel,
                    message=(
                        f"Workflows table row count mismatch: expected {counts.ml_workflows}, "
                        f"found {len(ml_wf_rows)}"
                    ),
                )
            )

    ai_readme_rel = "bigquery-ai/README.md"
    ai_readme = _read_text_or_record(repo_root / ai_readme_rel, ai_readme_rel, findings)
    if ai_readme is not None:
        _assert_pattern_counts(
            ai_readme_rel,
            ai_readme,
            "Project Structure workflows count",
            r"workflows/\s+◄ End-to-end composed workflows \((\d+) workflows\)",
            (counts.ai_workflows,),
            findings,
        )
        ai_wf_rows = _WORKFLOW_TABLE_ROW_RE.findall(ai_readme)
        if len(ai_wf_rows) != counts.ai_workflows:
            findings.append(
                CountParityFinding(
                    category="count",
                    path=ai_readme_rel,
                    message=(
                        f"Workflows table row count mismatch: expected {counts.ai_workflows}, "
                        f"found {len(ai_wf_rows)}"
                    ),
                )
            )

    ai_wf_guide_rel = "skills/bigquery-ai/reference/workflows.md"
    ai_wf_guide = _read_text_or_record(
        skills_root / "bigquery-ai" / "reference" / "workflows.md",
        ai_wf_guide_rel,
        findings,
    )
    if ai_wf_guide is not None:
        _assert_pattern_counts(
            ai_wf_guide_rel,
            ai_wf_guide,
            "intro workflow count",
            r"These (\d+) workflows compose several functions",
            (counts.ai_workflows,),
            findings,
        )


def _check_visual_sources_and_pngs(
    repo_root: Path,
    counts: RepoCounts,
    findings: list[CountParityFinding],
) -> int:
    """Verify SVG/HTML architecture & social card counts plus PNG IHDR header dimensions."""
    svg_rel = "docs/assets/readme_architecture.svg"
    svg_text = _read_text_or_record(repo_root / svg_rel, svg_rel, findings)
    if svg_text is not None:
        for label, pattern, expected in (
            (
                "bigquery-ml notebooks & SQL",
                r"bigquery-ml/</tspan> \((\d+) Notebooks · (\d+) SQL\)",
                (counts.ml_narratives, counts.ml_sql_scripts),
            ),
            (
                "bigquery-ml models & families",
                r"(\d+) CREATE MODEL · (\d+) ML\.\* Families",
                (counts.ml_models, counts.ml_functions),
            ),
            (
                "bigquery-ml workflows & pipelines",
                r"(\d+) Applied Workflows · (\d+) MLOps Pipelines",
                (counts.ml_workflows, counts.ml_pipelines),
            ),
            (
                "bigquery-ai notebooks & SQL",
                r"bigquery-ai/</tspan> \((\d+) Notebooks · (\d+) SQL\)",
                (counts.ai_narratives, counts.ai_sql_scripts),
            ),
            (
                "bigquery-ai functions",
                r"(\d+) AI\.\* &amp; Cloud AI SQL Functions",
                (counts.ai_functions,),
            ),
            (
                "bigquery-ai workflows",
                r"(\d+) Multi-Function Workflows",
                (counts.ai_workflows,),
            ),
            (
                "domain reference guide total",
                r">(\d+) Deep Reference Guides<",
                (counts.total_domain_guides,),
            ),
            (
                "bigquery-ml reference guides",
                r"bigquery-ml/reference/ \((\d+) Guides\)",
                (counts.ml_domain_guides,),
            ),
            (
                "bigquery-ai reference guides",
                r"bigquery-ai/reference/ \((\d+) Guides\)",
                (counts.ai_domain_guides,),
            ),
            (
                "composable skills header",
                r"2\. (\d+) Composable Agent Skills",
                (counts.total_skills,),
            ),
            (
                "MLOps orchestrators",
                r"(\d+) Orchestrators · Vertex AI Registry",
                (counts.ml_pipelines,),
            ),
            (
                "Lens 1 routers",
                r"(\d+) SKILL\.md Routers",
                (counts.total_skills,),
            ),
            (
                "Lens 2 guides",
                r"(\d+) Decision &amp; Governance Guides",
                (counts.total_guides,),
            ),
            (
                "Lens 3 syntax cards",
                r"(\d+) Surgical Syntax Cards",
                (counts.total_syntax_cards,),
            ),
            (
                "Lens 4 walkthroughs",
                r"(\d+) Worked Walkthroughs",
                (counts.total_narratives,),
            ),
        ):
            _assert_pattern_counts(svg_rel, svg_text, label, pattern, expected, findings)

    arch_html_rel = "docs/assets/readme_architecture.html"
    arch_html = _read_text_or_record(repo_root / arch_html_rel, arch_html_rel, findings)
    if arch_html is not None:
        _assert_pattern_counts(
            arch_html_rel,
            arch_html,
            "title notebook & syntax card counts",
            r"<title>bigquery-data-science — Architecture "
            r"\((\d+) (?:topic )?notebooks · (\d+) syntax cards\)</title>",
            (counts.total_narratives, counts.total_syntax_cards),
            findings,
        )

    social_html_rel = "docs/assets/social_card.html"
    social_html = _read_text_or_record(repo_root / social_html_rel, social_html_rel, findings)
    if social_html is not None:
        _assert_pattern_counts(
            social_html_rel,
            social_html,
            "tagline live-verified notebooks, SQL & skills",
            r"(\d+) live-verified (?:topic )?notebooks &amp; (\d+) SQL scripts "
            r"distilled into (\d+) Composable Agent Skills",
            (counts.total_narratives, counts.total_sql_scripts, counts.total_skills),
            findings,
        )
        _assert_pattern_counts(
            social_html_rel,
            social_html,
            "stats bar counts",
            r">(\d+) (?:topic )?notebooks &nbsp;&middot;&nbsp; "
            r"(\d+) SQL scripts &nbsp;&middot;&nbsp; "
            r"(\d+) Composable Skills &nbsp;&middot;&nbsp; "
            r"(\d+) Reference Guides &nbsp;&middot;&nbsp; "
            r"(\d+) &lt;25 KB syntax cards",
            (
                counts.total_narratives,
                counts.total_sql_scripts,
                counts.total_skills,
                counts.total_guides,
                counts.total_syntax_cards,
            ),
            findings,
        )

    checked_visuals = 0
    for rel_png, expected_dims in EXPECTED_PNG_DIMENSIONS.items():
        checked_visuals += 1
        png_path = repo_root / rel_png
        if not png_path.is_file():
            findings.append(
                CountParityFinding(category="visual", path=rel_png, message="PNG asset missing")
            )
            continue
        try:
            dims = read_png_dimensions(png_path)
        except (OSError, ValueError) as exc:
            findings.append(
                CountParityFinding(category="visual", path=rel_png, message=f"invalid PNG: {exc}")
            )
            continue
        if dims != expected_dims:
            exp_w, exp_h = expected_dims
            findings.append(
                CountParityFinding(
                    category="visual",
                    path=rel_png,
                    message=(
                        f"unexpected PNG dimensions: expected {exp_w}x{exp_h}, "
                        f"found {dims[0]}x{dims[1]}"
                    ),
                )
            )
    return checked_visuals


def _load_narrative_aliases(skill_dir: Path) -> dict[str, str]:
    """Invert `skill.manifest.json` `narrative_sources` to `{rel_nb_path: narrative_md_name}`."""
    manifest_path = skill_dir / MANIFEST_FILENAME
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    declared = data.get("narrative_sources") if isinstance(data, dict) else None
    if not isinstance(declared, dict):
        return {}
    return {str(rel_nb): str(md_name) for md_name, rel_nb in declared.items()}


def _check_workflow_index_completeness(
    repo_root: Path,
    skills_root: Path,
    findings: list[CountParityFinding],
) -> int:
    """Assert every workflow folder under both domains is indexed across all required surfaces."""
    root_readme_path = repo_root / "README.md"
    root_readme = root_readme_path.read_text(encoding="utf-8") if root_readme_path.is_file() else ""
    playbooks_path = (
        skills_root / "bigquery-data-science" / "reference" / "cross-skill-playbooks.md"
    )
    playbooks_text = playbooks_path.read_text(encoding="utf-8") if playbooks_path.is_file() else ""

    checked_workflows = 0
    for domain, guide_rel in _WORKFLOW_DOMAINS:
        workflows_dir = repo_root / domain / "workflows"
        slugs = _discover_topic_slugs(workflows_dir)
        checked_workflows += len(slugs)

        dom_readme_path = repo_root / domain / "README.md"
        dom_readme = (
            dom_readme_path.read_text(encoding="utf-8") if dom_readme_path.is_file() else ""
        )
        wf_readme_path = workflows_dir / "README.md"
        wf_readme = wf_readme_path.read_text(encoding="utf-8") if wf_readme_path.is_file() else None
        if wf_readme is None:
            findings.append(
                CountParityFinding(
                    category="workflow-index",
                    path=f"{domain}/workflows/README.md",
                    message="missing required workflow index README.md",
                )
            )
        guide_path = skills_root / guide_rel
        guide_text = guide_path.read_text(encoding="utf-8") if guide_path.is_file() else ""

        nb_to_narrative = _load_narrative_aliases(skills_root / domain)

        for slug in slugs:
            if f"workflows/{slug}/" not in dom_readme:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path=f"{domain}/README.md",
                        message=f"missing workflow link 'workflows/{slug}/'",
                    )
                )

            if wf_readme is not None and f"({slug}/)" not in wf_readme:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path=f"{domain}/workflows/README.md",
                        message=f"missing workflow link '({slug}/)'",
                    )
                )

            if f"{domain}/workflows/{slug}/" not in root_readme:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path="README.md",
                        message=f"missing workflow link '{domain}/workflows/{slug}/'",
                    )
                )

            if f"{domain}/workflows/{slug}/" not in playbooks_text:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path="skills/bigquery-data-science/reference/cross-skill-playbooks.md",
                        message=f"missing workflow entry '{domain}/workflows/{slug}/'",
                    )
                )

            if f"`{slug}`" not in guide_text:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path=f"skills/{guide_rel}",
                        message=f"missing workflow row '`{slug}`'",
                    )
                )

            nbs = sorted(nb for nb in (workflows_dir / slug).glob("*.ipynb") if nb.is_file())
            rel_nb = f"workflows/{slug}/{nbs[0].name}"
            nar_name = nb_to_narrative.get(rel_nb, f"{slug}.md")
            nar_path = skills_root / domain / "narrative" / nar_name
            if not nar_path.is_file():
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path=f"skills/{domain}/narrative/{nar_name}",
                        message=(
                            f"missing Lens 4 narrative for workflow '{domain}/workflows/{slug}/'"
                        ),
                    )
                )
            if f"narrative/{nar_name}" not in guide_text:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path=f"skills/{guide_rel}",
                        message=f"missing Lens 4 narrative link 'narrative/{nar_name}'",
                    )
                )
            if f"narrative/{nar_name}" not in playbooks_text:
                findings.append(
                    CountParityFinding(
                        category="workflow-index",
                        path="skills/bigquery-data-science/reference/cross-skill-playbooks.md",
                        message=f"missing Lens 4 narrative link 'narrative/{nar_name}'",
                    )
                )

    return checked_workflows


def check_count_parity(
    repo_root: Path,
    skills_root: Path | None = None,
) -> CountParityResult:
    """Verify dynamic counts, workflow index completeness, and PNG dimensions across the repo."""
    resolved_repo = repo_root.resolve()
    resolved_skills = (
        skills_root.resolve() if skills_root is not None else (resolved_repo / "skills").resolve()
    )
    counts = compute_repo_counts(resolved_repo, resolved_skills)
    findings: list[CountParityFinding] = []

    ml_topic_notebooks = (
        counts.ml_models + counts.ml_functions + counts.ml_workflows + counts.ml_pipelines
    )
    if counts.ml_narratives != ml_topic_notebooks:
        findings.append(
            CountParityFinding(
                category="narrative-sync",
                path="skills/bigquery-ml/narrative",
                message=(
                    f"narrative count ({counts.ml_narratives}) does not match "
                    f"bigquery-ml topic notebooks ({ml_topic_notebooks})"
                ),
            )
        )

    ai_topic_notebooks = counts.ai_functions + counts.ai_workflows
    if counts.ai_narratives != ai_topic_notebooks:
        findings.append(
            CountParityFinding(
                category="narrative-sync",
                path="skills/bigquery-ai/narrative",
                message=(
                    f"narrative count ({counts.ai_narratives}) does not match "
                    f"bigquery-ai topic notebooks ({ai_topic_notebooks})"
                ),
            )
        )

    _check_readme(resolved_repo, counts, findings)
    _check_pyproject(resolved_repo, counts, findings)
    _check_contributing(resolved_repo, counts, findings)
    _check_plugin_and_marketplace(resolved_repo, counts, findings)
    _check_skill_files(resolved_skills, counts, findings)
    _check_domain_readmes(resolved_repo, resolved_skills, counts, findings)
    checked_visuals = _check_visual_sources_and_pngs(resolved_repo, counts, findings)
    checked_workflows = _check_workflow_index_completeness(resolved_repo, resolved_skills, findings)

    checked_files = sum(
        1
        for path in (
            resolved_repo / "README.md",
            resolved_repo / "pyproject.toml",
            resolved_repo / "CONTRIBUTING.md",
            resolved_repo / "plugin.json",
            resolved_repo / ".claude-plugin" / "marketplace.json",
            resolved_skills / "bigquery-data-science" / "SKILL.md",
            resolved_skills / "bigquery-ml" / "SKILL.md",
            resolved_skills / "bigquery-ai" / "SKILL.md",
            resolved_skills / "bigquery-mlops" / "SKILL.md",
            resolved_skills / "bigquery-data-science" / "reference" / "cross-skill-playbooks.md",
            resolved_skills / "PLANS.md",
            resolved_repo / "bigquery-ml" / "README.md",
            resolved_repo / "bigquery-ai" / "README.md",
            resolved_skills / "bigquery-ai" / "reference" / "workflows.md",
            resolved_repo / "docs" / "assets" / "readme_architecture.svg",
            resolved_repo / "docs" / "assets" / "readme_architecture.html",
            resolved_repo / "docs" / "assets" / "social_card.html",
        )
        if path.is_file()
    )
    return CountParityResult(
        counts=counts,
        checked_files=checked_files,
        checked_workflows=checked_workflows,
        checked_visuals=checked_visuals,
        findings=findings,
    )
