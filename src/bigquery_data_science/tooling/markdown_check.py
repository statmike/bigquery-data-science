"""Verify Markdown code fences, GFM tables, Mermaid layout, and prose style guardrails."""

from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

MAX_MERMAID_HORIZONTAL_FANOUT = 3
MAX_WORKFLOW_INDEX_ROW_WORDS = 85

_FENCE_OPEN_RE = re.compile(r"^(`{3,}|~{3,})(.*)$")
_INLINE_CODE_RE = re.compile(r"`([^`]+)`")
_UNESCAPED_PIPE_RE = re.compile(r"(?<!\\)\|")
_GFM_SEPARATOR_ROW_RE = re.compile(r"\|[\s:\-|]+\|")
_MERMAID_EDGE_RE = re.compile(
    r"^\s*([A-Za-z0-9_]+)(?:\[[^\]]*\])?\s*(?:-->|---|-\.->|==>)\s*([A-Za-z0-9_]+)"
)
_UNQUOTED_PAREN_LABEL_RE = re.compile(r'\b[A-Za-z0-9_]+\[(?!")[^\]]*\([^\]]*\]')

# Guardrail A: Editorial-history and internal build-wave leaks.
_EDITORIAL_HISTORY_EXCLUDED_FILENAMES: frozenset[str] = frozenset(
    {
        "PLANS.md",
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "CLAUDE.md",
    }
)
_EDITORIAL_HISTORY_WAVE_RE = re.compile(r"\b(?:Wave|WAVE)\s+[A-D]\b")
_EDITORIAL_HISTORY_PHRASE_RE = re.compile(
    r"\b(?:earlier\s+draft|earlier\s+version\s+of\s+this\s+notebook|revised\s+after\s+retesting)\b",
    re.IGNORECASE,
)

# Guardrail B: Prose exclamation marks in scoped reader-facing docs and workflow notebooks.
_GUIDES_DIRNAME = "guides"
_EXCLAMATION_SCOPED_FILES: frozenset[str] = frozenset(
    {
        "README.md",
        "CONTRIBUTING.md",
        "AGENTS.md",
        "CLAUDE.md",
        "bigquery-ml/README.md",
        "bigquery-ai/README.md",
        "bigquery-ml/workflows/README.md",
        "bigquery-ai/workflows/README.md",
    }
)
_LEGACY_EXCLAMATION_EXEMPTIONS: frozenset[str] = frozenset(
    {
        # Legacy pre-v0.14.1 skill reference files with pre-existing emphasis '!':
        "skills/bigquery-ai/reference/embeddings-and-search.md",
        "skills/bigquery-mlops/reference/orchestration-and-pipelines.md",
    }
)
_INLINE_CODE_OR_COMMENT_RE = re.compile(r"(<!--|``.+?``|`[^`\n]+`)")
_MARKDOWN_IMAGE_RE = re.compile(r"!\[[^\]]*\](?:\([^)]*\)|\[[^\]]*\])")
_MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)]*\)")
_GITHUB_ALERT_RE = re.compile(r"\[!(?:NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]")
_INEQUALITY_OP_RE = re.compile(r"!==?")
_SHELL_MAGIC_RE = re.compile(r"^!(?:pip3?|apt-get|gcloud|bq|uv|python3?|bash|sh)\b")

# Guardrail C: Scannable workflow-index table row word ceiling.
_WORKFLOW_INDEX_FILES: frozenset[str] = frozenset(
    {
        "bigquery-ml/workflows/README.md",
        "bigquery-ai/workflows/README.md",
    }
)
_VISIBLE_WORD_TOKEN_RE = re.compile(r"[A-Za-z0-9]")


def _normalize_rel_path(rel_path: str) -> str:
    """Normalize a relative repository path to forward-slash POSIX notation."""
    return rel_path.replace("\\", "/").lstrip("./")


def _should_check_editorial_history(rel_path: str) -> bool:
    """Return True when `rel_path` is reader-facing and must not leak build/draft history."""
    norm = _normalize_rel_path(rel_path)
    return PurePosixPath(norm).name not in _EDITORIAL_HISTORY_EXCLUDED_FILENAMES


def _should_check_exclamations(rel_path: str) -> bool:
    """Return True when `rel_path` is in scope for the prose exclamation-mark guardrail."""
    norm = _normalize_rel_path(rel_path)
    if norm in _LEGACY_EXCLAMATION_EXEMPTIONS:
        return False
    if norm in _EXCLAMATION_SCOPED_FILES:
        return True
    parts = PurePosixPath(norm).parts
    if len(parts) >= 2 and parts[0] == _GUIDES_DIRNAME and parts[-1].endswith(".md"):
        return True
    if len(parts) == 3 and parts[0] == "skills" and parts[2] == "SKILL.md":
        return True
    if (
        len(parts) == 4
        and parts[0] == "skills"
        and parts[2] == "reference"
        and parts[3].endswith(".md")
    ):
        return True
    return (
        len(parts) >= 3
        and parts[0] in {"bigquery-ml", "bigquery-ai"}
        and parts[1] == "workflows"
        and parts[-1].endswith(".ipynb")
    )


def _table_row_word_limit(rel_path: str) -> int | None:
    """Return the maximum visible word budget for table data rows in `rel_path`, if any."""
    norm = _normalize_rel_path(rel_path)
    if norm in _WORKFLOW_INDEX_FILES:
        return MAX_WORKFLOW_INDEX_ROW_WORDS
    return None


def _strip_comments_and_inline_code(line: str, in_comment: bool) -> tuple[str, bool]:
    """Strip HTML comments and inline code spans from a prose line, tracking comment state."""
    chunks: list[str] = []
    pos = 0
    while pos < len(line):
        if in_comment:
            end_idx = line.find("-->", pos)
            if end_idx == -1:
                return "".join(chunks), True
            pos = end_idx + 3
            in_comment = False
            continue
        match = _INLINE_CODE_OR_COMMENT_RE.search(line, pos)
        if match is None:
            chunks.append(line[pos:])
            break
        chunks.append(line[pos : match.start()])
        token = match.group(1)
        if token == "<!--":
            in_comment = True
            pos = match.end()
        else:
            chunks.append(" ")
            pos = match.end()
    return "".join(chunks), in_comment


def _has_prose_exclamation(prose_without_code_or_comments: str) -> bool:
    """Return True if non-code, non-comment prose contains a standalone exclamation mark."""
    stripped = prose_without_code_or_comments.lstrip()
    if _SHELL_MAGIC_RE.match(stripped):
        return False
    cleaned = _MARKDOWN_IMAGE_RE.sub(" ", prose_without_code_or_comments)
    cleaned = _MARKDOWN_LINK_RE.sub(r"\1", cleaned)
    cleaned = _GITHUB_ALERT_RE.sub(" ", cleaned)
    cleaned = _INEQUALITY_OP_RE.sub(" ", cleaned)
    return "!" in cleaned


def _count_visible_table_row_words(row: str) -> int:
    """Count visible alphanumeric words in a GFM table row, excluding link URLs and pipes."""
    without_images = _MARKDOWN_IMAGE_RE.sub(" ", row)
    without_urls = _MARKDOWN_LINK_RE.sub(r"\1", without_images)
    without_pipes = without_urls.replace(r"\|", " ").replace("|", " ")
    return sum(1 for token in without_pipes.split() if _VISIBLE_WORD_TOKEN_RE.search(token))


def _check_mermaid_block(
    mermaid_lines: list[str],
    label: str,
    start_line: int,
) -> list[str]:
    """Validate a single `mermaid` fenced block for syntax and vertical-first layout."""
    issues: list[str] = []
    non_empty = [
        (offset, line.strip())
        for offset, line in enumerate(mermaid_lines)
        if line.strip() and not line.strip().startswith("%%")
    ]
    if not non_empty:
        issues.append(f"{label}:{start_line}: empty mermaid block")
        return issues

    first_offset, header = non_empty[0]
    if header.startswith(("flowchart LR", "graph LR")):
        issues.append(
            f"{label}:{start_line + first_offset}: top-level '{header}' shrinks font width; "
            "use vertical 'flowchart TD' instead"
        )

    subgraph_depth = 0
    fanout_targets: dict[str, set[str]] = {}

    for offset, raw_line in enumerate(mermaid_lines):
        stripped = raw_line.strip()
        line_no = start_line + offset
        if not stripped or stripped.startswith("%%"):
            continue
        if stripped.startswith("subgraph "):
            subgraph_depth += 1
        elif stripped == "end":
            subgraph_depth -= 1
            if subgraph_depth < 0:
                issues.append(f"{label}:{line_no}: unmatched 'end' in mermaid block")
        if _UNQUOTED_PAREN_LABEL_RE.search(stripped):
            issues.append(
                f"{label}:{line_no}: unquoted parentheses in Mermaid node label "
                '(wrap label in double quotes: id["Label (Detail)"])'
            )
        edge_match = _MERMAID_EDGE_RE.match(stripped)
        if edge_match and "-->" in stripped and stripped.count("-->") == 1:
            src_node, dst_node = edge_match.group(1), edge_match.group(2)
            fanout_targets.setdefault(src_node, set()).add(dst_node)

    if subgraph_depth != 0:
        issues.append(
            f"{label}:{start_line}: unbalanced 'subgraph ... end' in mermaid block "
            f"(depth={subgraph_depth})"
        )

    for src_node, targets in sorted(fanout_targets.items()):
        if len(targets) > MAX_MERMAID_HORIZONTAL_FANOUT:
            issues.append(
                f"{label}:{start_line}: Mermaid node '{src_node}' fans out to "
                f"{len(targets)} parallel nodes ({sorted(targets)}), exceeding max "
                f"horizontal width of {MAX_MERMAID_HORIZONTAL_FANOUT}"
            )

    return issues


def check_markdown_text(
    text: str,
    label: str,
    *,
    check_editorial_history: bool = False,
    check_exclamations: bool = False,
    max_table_row_words: int | None = None,
    disallow_mermaid: bool = False,
) -> list[str]:
    """Check `text` for fences, GFM tables, Mermaid layout, and optional prose style guardrails."""
    issues: list[str] = []
    lines = text.splitlines()
    in_fence = False
    fence_char = ""
    fence_len = 0
    fence_lang = ""
    fence_start_line = 0
    fence_lines: list[str] = []

    table_expected_cols: int | None = None
    table_start_line = 0
    table_row_count = 0
    in_html_comment = False

    for idx, line in enumerate(lines, start=1):
        stripped = line.lstrip()
        fence_match = _FENCE_OPEN_RE.match(stripped)
        if fence_match:
            marker = fence_match.group(1)
            rest = fence_match.group(2).strip()
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
                fence_len = len(marker)
                fence_lang = rest.split()[0].lower() if rest else ""
                fence_start_line = idx
                fence_lines = []
                table_expected_cols = None
                table_row_count = 0
                continue
            if marker[0] == fence_char and len(marker) >= fence_len and not rest:
                if fence_lang == "mermaid":
                    if disallow_mermaid:
                        issues.append(
                            f"{label}:{fence_start_line}: 'mermaid' fenced block inside .ipynb "
                            "markdown cell (GitHub and Colab notebook viewers render Mermaid as "
                            "raw text; use native Markdown tables/lists in notebooks and keep "
                            "Mermaid diagrams in .md files)"
                        )
                    else:
                        issues.extend(
                            _check_mermaid_block(
                                fence_lines,
                                label,
                                fence_start_line + 1,
                            )
                        )
                in_fence = False
                fence_char = ""
                fence_len = 0
                fence_lang = ""
                fence_lines = []
                continue

        if in_fence:
            fence_lines.append(line)
            continue

        prose_cleaned, in_html_comment = _strip_comments_and_inline_code(line, in_html_comment)

        if check_editorial_history:
            for pattern in (_EDITORIAL_HISTORY_WAVE_RE, _EDITORIAL_HISTORY_PHRASE_RE):
                for leak_match in pattern.finditer(line):
                    issues.append(
                        f"{label}:{idx}: editorial-history or build-wave phrase "
                        f"'{leak_match.group(0)}' belongs only in PLANS.md or CHANGELOG.md"
                    )

        if check_exclamations and _has_prose_exclamation(prose_cleaned):
            issues.append(
                f"{label}:{idx}: exclamation mark '!' in reader-facing prose "
                "(keep tone calm and evidence-first)"
            )

        row_stripped = stripped.rstrip()
        if row_stripped.startswith("|") and row_stripped.endswith("|"):
            table_row_count += 1
            for code_match in _INLINE_CODE_RE.finditer(row_stripped):
                code_span = code_match.group(1)
                if _UNESCAPED_PIPE_RE.search(code_span):
                    issues.append(
                        f"{label}:{idx}: unescaped '|' inside inline code `{code_span}` "
                        "in GFM table row"
                    )
            cleaned = _INLINE_CODE_RE.sub("CODE", row_stripped).replace(r"\|", "ESC")
            cols = len(cleaned.strip("|").split("|"))
            if table_expected_cols is None:
                table_expected_cols = cols
                table_start_line = idx
            elif cols != table_expected_cols:
                issues.append(
                    f"{label}:{idx}: GFM table row has {cols} columns, "
                    f"expected {table_expected_cols} (table started at line {table_start_line})"
                )
            if (
                max_table_row_words is not None
                and table_row_count >= 3
                and not _GFM_SEPARATOR_ROW_RE.fullmatch(row_stripped)
            ):
                word_count = _count_visible_table_row_words(row_stripped)
                if word_count > max_table_row_words:
                    issues.append(
                        f"{label}:{idx}: workflow-index table row has {word_count} visible "
                        f"words, exceeding max of {max_table_row_words}"
                    )
        else:
            table_expected_cols = None
            table_row_count = 0

    if in_fence:
        issues.append(
            f"{label}:{fence_start_line}: unclosed code fence "
            f"('{fence_char * fence_len}{fence_lang}')"
        )

    return issues


def check_markdown_file(md_path: Path, repo_root: Path | None = None) -> list[str]:
    """Check a single Markdown file for fences, GFM tables, Mermaid, and prose style rules."""
    resolved_path = md_path.resolve()
    if repo_root is not None:
        try:
            rel_path = resolved_path.relative_to(repo_root.resolve()).as_posix()
            label = rel_path
        except ValueError:
            rel_path = md_path.name
            label = str(md_path)
    else:
        rel_path = md_path.name
        label = str(md_path)
    return check_markdown_text(
        resolved_path.read_text(encoding="utf-8"),
        label,
        check_editorial_history=_should_check_editorial_history(rel_path),
        check_exclamations=_should_check_exclamations(rel_path),
        max_table_row_words=_table_row_word_limit(rel_path),
    )


def check_markdown_files(repo_root: Path) -> list[str]:
    """Scan all tracked/domain `.md` files and `.ipynb` markdown cells under `repo_root`."""
    resolved_root = repo_root.resolve()
    issues: list[str] = []

    for md_path in sorted(resolved_root.rglob("*.md")):
        if any(
            part in md_path.parts
            for part in (".venv", ".git", ".agents", ".claude", "node_modules")
        ):
            continue
        issues.extend(check_markdown_file(md_path, resolved_root))

    for nb_path in sorted(resolved_root.rglob("*.ipynb")):
        if any(
            part in nb_path.parts
            for part in (".venv", ".git", "node_modules", ".ipynb_checkpoints")
        ):
            continue
        rel_nb = nb_path.relative_to(resolved_root).as_posix()
        try:
            nb_data = json.loads(nb_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            issues.append(f"{rel_nb}: invalid notebook JSON ({exc})")
            continue
        if not isinstance(nb_data, dict):
            continue
        cells = nb_data.get("cells", [])
        if not isinstance(cells, list):
            continue
        check_editorial = _should_check_editorial_history(rel_nb)
        check_bangs = _should_check_exclamations(rel_nb)
        for cell_idx, cell in enumerate(cells):
            if not isinstance(cell, dict) or cell.get("cell_type") != "markdown":
                continue
            raw_source = cell.get("source", [])
            source = (
                "".join(str(s) for s in raw_source)
                if isinstance(raw_source, list)
                else str(raw_source)
            )
            issues.extend(
                check_markdown_text(
                    source,
                    f"{rel_nb}#cell-{cell_idx}",
                    check_editorial_history=check_editorial,
                    check_exclamations=check_bangs,
                    disallow_mermaid=True,
                )
            )

    return issues
