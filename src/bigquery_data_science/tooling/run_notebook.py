"""Headless Jupyter notebook runner using `jupyter_client` and `nbformat`."""

from __future__ import annotations

import html
import json
import os
import queue
import re
from collections.abc import Iterable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from bigquery_data_science.installer import (
    DEFAULT_KERNEL_DISPLAY_NAME,
    DEFAULT_KERNEL_NAME,
)
from bigquery_data_science.tooling.narrative_drift import sync_all_narratives

DEFAULT_CELL_TIMEOUT_SECONDS = 600
DEFAULT_PROJECT_PLACEHOLDER = "your-gcp-project-id"
DEFAULT_PROJECT_NUMBER_PLACEHOLDER = "projects/000000000000"
DEFAULT_BQCX_NUMBER_PLACEHOLDER = "bqcx-000000000000-"
DEFAULT_SERVICE_AGENT_NUMBER_PLACEHOLDER = "service-000000000000@"
DEFAULT_COMPUTE_SA_PLACEHOLDER = "000000000000-compute@developer.gserviceaccount.com"
DEFAULT_REPO_PATH_PLACEHOLDER = "<repo>"
DEFAULT_HOME_PATH_PLACEHOLDER = "<home>"
DEFAULT_ACCESS_TOKEN_PLACEHOLDER = "<redacted-access-token>"
DEFAULT_API_KEY_PLACEHOLDER = "<redacted-api-key>"
DEFAULT_PRIVATE_KEY_PLACEHOLDER = "<redacted-private-key>"
_IOPUB_POLL_SECONDS = 1.0
_REPO_DIR_NAME = "bigquery-data-science"
_DEFAULT_JSON_INDENT = 1
_BINARY_MIME_PREFIXES: tuple[str, ...] = (
    "image/",
    "audio/",
    "video/",
    "application/pdf",
    "application/octet-stream",
)
_SKIP_DIR_NAMES: frozenset[str] = frozenset(
    {
        ".git",
        ".venv",
        ".ipynb_checkpoints",
        "__pycache__",
        "node_modules",
        "dist",
        "build",
    }
)
_PROJECT_ENV_KEYS: tuple[str, ...] = (
    "GOOGLE_CLOUD_PROJECT",
    "GCLOUD_PROJECT",
    "GCP_PROJECT",
)
_ANSI_OR_BOUNDARY = r"((?:\x1b\[[0-9;]*[A-Za-z])+|(?<![A-Za-z0-9-]))"
_PATH_LEADING_BOUNDARY = r"((?:\x1b\[[0-9;]*[A-Za-z])+|file://|(?<![A-Za-z0-9._/-]))"
_PATH_TRAILING_BOUNDARY = r"""(?=[/\\]|$|["'\s,\\<>)\]}:;`])"""
_POSIX_HOME_PREFIX = r"""(?:/usr/local/[^/\s"'<>`]+)?/(?:Users|home)/[^/\s"'<>`]+"""
_WINDOWS_HOME_PREFIX = r"""[A-Za-z]:[/\\]Users[/\\][^/\\\s"'<>`]+"""
_PROJECT_NUMBER_PATH_RE = re.compile(
    r"""projects/(?!0{11,13}(?=/|$|["'\s,\\<>)\]}:;\x1b?&#]|\.(?!\d)))\d{11,13}(?=/|$|["'\s,\\<>)\]}:;\x1b?&#]|\.(?!\d))"""
)
_BQCX_PROJECT_NUMBER_RE = re.compile(_ANSI_OR_BOUNDARY + r"bqcx-(?!0{11,13}-)\d{11,13}-")
_SERVICE_AGENT_PROJECT_NUMBER_RE = re.compile(
    _ANSI_OR_BOUNDARY + r"service-(?!0{11,13}@)\d{11,13}@"
)
_COMPUTE_SA_PROJECT_NUMBER_RE = re.compile(
    _ANSI_OR_BOUNDARY + r"(?!0{11,13}-)\d{11,13}-compute@developer\.gserviceaccount\.com"
)
_WORKSTATION_REPO_PATH_RE = re.compile(
    _PATH_LEADING_BOUNDARY
    + rf"(?:{_POSIX_HOME_PREFIX}|{_WINDOWS_HOME_PREFIX})"
    + rf"""(?:[/\\][^/\\\s"'<>`]+)*[/\\]{re.escape(_REPO_DIR_NAME)}"""
    + _PATH_TRAILING_BOUNDARY
)
_WORKSTATION_HOME_PATH_RE = re.compile(
    _PATH_LEADING_BOUNDARY
    + rf"(?:{_POSIX_HOME_PREFIX}|{_WINDOWS_HOME_PREFIX})"
    + _PATH_TRAILING_BOUNDARY
)
_OAUTH_ACCESS_TOKEN_RE = re.compile(r"\bya29\.[A-Za-z0-9._-]{30,}\b")
_GOOGLE_API_KEY_RE = re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")
_PRIVATE_KEY_PEM_RE = re.compile(
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----[\s\S]*?-----END (?:[A-Z ]+ )?PRIVATE KEY-----"
)
_AUDIT_PATTERN_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (
        _PROJECT_NUMBER_PATH_RE,
        "project-number-path",
        f"unscrubbed project number path (replace with '{DEFAULT_PROJECT_NUMBER_PLACEHOLDER}')",
    ),
    (
        _BQCX_PROJECT_NUMBER_RE,
        "connection-service-account",
        f"unscrubbed BigQuery connection SA (replace with '{DEFAULT_BQCX_NUMBER_PLACEHOLDER}')",
    ),
    (
        _SERVICE_AGENT_PROJECT_NUMBER_RE,
        "service-agent",
        f"unscrubbed service agent (replace with '{DEFAULT_SERVICE_AGENT_NUMBER_PLACEHOLDER}')",
    ),
    (
        _COMPUTE_SA_PROJECT_NUMBER_RE,
        "compute-service-account",
        f"unscrubbed Compute default SA (replace with '{DEFAULT_COMPUTE_SA_PLACEHOLDER}')",
    ),
    (
        _OAUTH_ACCESS_TOKEN_RE,
        "oauth-access-token",
        f"OAuth access token (replace with '{DEFAULT_ACCESS_TOKEN_PLACEHOLDER}')",
    ),
    (
        _GOOGLE_API_KEY_RE,
        "api-key",
        f"API key (replace with '{DEFAULT_API_KEY_PLACEHOLDER}')",
    ),
    (
        _PRIVATE_KEY_PEM_RE,
        "private-key",
        f"PEM private key block (replace with '{DEFAULT_PRIVATE_KEY_PLACEHOLDER}')",
    ),
)


@dataclass(frozen=True)
class OutputFinding:
    """One unsanitized output string or error cell found in a notebook."""

    notebook: str
    cell_index: int
    output_index: int
    category: str
    detail: str

    def format(self) -> str:
        """Return a concise single-line diagnostic string."""
        return (
            f"{self.notebook}#cell-{self.cell_index}[output-{self.output_index}] "
            f"({self.category}): {self.detail}"
        )


@dataclass(frozen=True)
class NotebookSanitizeResult:
    """Summary of auditing or sanitizing notebook code-cell outputs."""

    scanned_notebooks: int
    modified_notebooks: int
    sanitized_outputs: int
    findings: tuple[OutputFinding, ...]

    @property
    def ok(self) -> bool:
        """Return True when zero unsanitized outputs or errors remain."""
        return not self.findings


@dataclass(frozen=True)
class NotebookRunResult:
    """Summary of a headless notebook execution run."""

    notebook_path: Path
    executed_cells: int
    error_cells: list[tuple[int, str, str]]
    synced_narratives: int = 0
    sanitized_outputs: int = 0

    @property
    def ok(self) -> bool:
        """Return True when zero cells raised unhandled execution errors."""
        return not self.error_cells


def _load_dotenv_into_env(env: dict[str, str], start_dir: Path) -> None:
    """Load `KEY=VALUE` pairs from the nearest ancestor `.env` into `env`."""
    for candidate_dir in [start_dir.resolve(), *start_dir.resolve().parents]:
        dotenv_path = candidate_dir / ".env"
        if not dotenv_path.is_file():
            continue
        for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            clean_key = key.strip()
            clean_value = value.strip().strip("'\"")
            if clean_key and clean_value and not env.get(clean_key, "").strip():
                env[clean_key] = clean_value
        break


def _build_execution_env(cwd: Path | None = None) -> dict[str, str]:
    """Build subprocess environment with `.env`, quota project, and `PATH`."""
    env = dict(os.environ)
    _load_dotenv_into_env(env, cwd if cwd is not None else Path.cwd())
    project_id = ""
    for env_key in _PROJECT_ENV_KEYS:
        candidate = env.get(env_key, "").strip()
        if candidate:
            project_id = candidate
            break
    if project_id and project_id != DEFAULT_PROJECT_PLACEHOLDER:
        existing_quota = env.get("GOOGLE_CLOUD_QUOTA_PROJECT", "").strip()
        if not existing_quota or existing_quota == DEFAULT_PROJECT_PLACEHOLDER:
            env["GOOGLE_CLOUD_QUOTA_PROJECT"] = project_id
    env["GOOGLE_API_USE_CLIENT_CERTIFICATE"] = "false"
    local_bin = str(Path.home() / ".local" / "bin")
    current_path = env.get("PATH", "")
    if local_bin not in current_path.split(os.pathsep):
        env["PATH"] = f"{local_bin}{os.pathsep}{current_path}" if current_path else local_bin
    return env


def _detect_env_project_ids(start_dir: Path) -> set[str]:
    """Collect runtime GCP project IDs from env and `.env` without network calls."""
    env = dict(os.environ)
    _load_dotenv_into_env(env, start_dir)
    candidates: set[str] = set()
    for env_key in _PROJECT_ENV_KEYS:
        value = env.get(env_key, "").strip()
        if value and value != DEFAULT_PROJECT_PLACEHOLDER:
            candidates.add(value)
    return candidates


def _detect_runtime_project_ids(env: Mapping[str, str]) -> set[str]:
    """Collect candidate runtime GCP project IDs from `env` and ADC."""
    candidates: set[str] = set()
    for env_key in _PROJECT_ENV_KEYS:
        value = env.get(env_key, "").strip()
        if value and value != DEFAULT_PROJECT_PLACEHOLDER:
            candidates.add(value)
    try:
        import google.auth

        _, adc_project = google.auth.default()
        if adc_project and str(adc_project) != DEFAULT_PROJECT_PLACEHOLDER:
            candidates.add(str(adc_project))
    except Exception:
        pass
    return candidates


def _is_binary_mime(mime_type: str) -> bool:
    """Return True when `mime_type` carries binary or image payload data."""
    return mime_type.lower().startswith(_BINARY_MIME_PREFIXES)


def _format_placeholder(token: str, *, escape_html: bool) -> str:
    """Format `token` for plain text or HTML output rendering."""
    return html.escape(token, quote=False) if escape_html else token


def _build_repo_root_pattern(repo_root: Path | None) -> re.Pattern[str] | None:
    """Build a boundary-aware regex matching `repo_root` paths when provided."""
    if repo_root is None:
        return None
    resolved = repo_root.resolve()
    candidates = tuple(
        dict.fromkeys(
            path_text for path_text in (str(resolved), resolved.as_posix()) if len(path_text) > 1
        )
    )
    if not candidates:
        return None
    escaped = "|".join(re.escape(candidate) for candidate in candidates)
    return re.compile(_PATH_LEADING_BOUNDARY + rf"(?:{escaped})" + _PATH_TRAILING_BOUNDARY)


def _scrub_text_with_pattern(
    text: str,
    project_ids: Sequence[str],
    placeholder: str,
    repo_root_pattern: re.Pattern[str] | None,
    *,
    escape_html: bool = False,
) -> str:
    """Apply contextual redaction rules to `text` using a precompiled repo pattern."""
    scrubbed = text
    for project_id in project_ids:
        if project_id and project_id != placeholder:
            scrubbed = scrubbed.replace(project_id, placeholder)

    repo_token = _format_placeholder(DEFAULT_REPO_PATH_PLACEHOLDER, escape_html=escape_html)
    home_token = _format_placeholder(DEFAULT_HOME_PATH_PLACEHOLDER, escape_html=escape_html)
    if repo_root_pattern is not None:
        scrubbed = repo_root_pattern.sub(rf"\g<1>{repo_token}", scrubbed)
    scrubbed = _WORKSTATION_REPO_PATH_RE.sub(rf"\g<1>{repo_token}", scrubbed)
    scrubbed = _WORKSTATION_HOME_PATH_RE.sub(rf"\g<1>{home_token}", scrubbed)

    scrubbed = _PROJECT_NUMBER_PATH_RE.sub(DEFAULT_PROJECT_NUMBER_PLACEHOLDER, scrubbed)
    scrubbed = _BQCX_PROJECT_NUMBER_RE.sub(rf"\g<1>{DEFAULT_BQCX_NUMBER_PLACEHOLDER}", scrubbed)
    scrubbed = _SERVICE_AGENT_PROJECT_NUMBER_RE.sub(
        rf"\g<1>{DEFAULT_SERVICE_AGENT_NUMBER_PLACEHOLDER}",
        scrubbed,
    )
    scrubbed = _COMPUTE_SA_PROJECT_NUMBER_RE.sub(
        rf"\g<1>{DEFAULT_COMPUTE_SA_PLACEHOLDER}",
        scrubbed,
    )

    access_token = _format_placeholder(DEFAULT_ACCESS_TOKEN_PLACEHOLDER, escape_html=escape_html)
    api_key_token = _format_placeholder(DEFAULT_API_KEY_PLACEHOLDER, escape_html=escape_html)
    private_key_token = _format_placeholder(
        DEFAULT_PRIVATE_KEY_PLACEHOLDER,
        escape_html=escape_html,
    )
    scrubbed = _OAUTH_ACCESS_TOKEN_RE.sub(access_token, scrubbed)
    scrubbed = _GOOGLE_API_KEY_RE.sub(api_key_token, scrubbed)
    return _PRIVATE_KEY_PEM_RE.sub(private_key_token, scrubbed)


def scrub_output(
    text: str,
    project_ids: Iterable[str] = (),
    placeholder: str = DEFAULT_PROJECT_PLACEHOLDER,
    *,
    repo_root: Path | None = None,
    escape_html: bool = False,
) -> str:
    """Replace sensitive runtime identifiers and paths with contextual placeholders."""
    unique_ids = tuple(dict.fromkeys(project_ids))
    repo_root_pattern = _build_repo_root_pattern(repo_root)
    return _scrub_text_with_pattern(
        text,
        unique_ids,
        placeholder,
        repo_root_pattern,
        escape_html=escape_html,
    )


def _scrub_value(
    value: Any,
    targets: Sequence[str],
    placeholder: str,
    repo_root_pattern: re.Pattern[str] | None,
    *,
    escape_html: bool = False,
) -> tuple[Any, bool]:
    """Recursively scrub `str`, `list`, and `dict` values without altering numbers."""
    if isinstance(value, str):
        scrubbed_text = _scrub_text_with_pattern(
            value,
            targets,
            placeholder,
            repo_root_pattern,
            escape_html=escape_html,
        )
        return scrubbed_text, scrubbed_text != value
    if isinstance(value, list):
        changed = False
        scrubbed_list: list[Any] = []
        for item in value:
            new_item, item_changed = _scrub_value(
                item,
                targets,
                placeholder,
                repo_root_pattern,
                escape_html=escape_html,
            )
            scrubbed_list.append(new_item)
            changed = changed or item_changed
        return (scrubbed_list if changed else value), changed
    if isinstance(value, dict):
        changed = False
        scrubbed_dict: dict[Any, Any] = {}
        for key, item_value in value.items():
            new_key, key_changed = (
                _scrub_value(
                    key,
                    targets,
                    placeholder,
                    repo_root_pattern,
                    escape_html=escape_html,
                )
                if isinstance(key, str)
                else (key, False)
            )
            new_value, value_changed = _scrub_value(
                item_value,
                targets,
                placeholder,
                repo_root_pattern,
                escape_html=escape_html,
            )
            scrubbed_dict[new_key] = new_value
            changed = changed or key_changed or value_changed
        return (scrubbed_dict if changed else value), changed
    return value, False


def _scrub_text_lines(
    value: Any,
    targets: Sequence[str],
    placeholder: str,
    repo_root_pattern: re.Pattern[str] | None,
    *,
    escape_html: bool = False,
) -> tuple[Any, bool]:
    """Scrub a string or nbformat line array, preserving line-array structure."""
    if isinstance(value, str):
        scrubbed_text = _scrub_text_with_pattern(
            value,
            targets,
            placeholder,
            repo_root_pattern,
            escape_html=escape_html,
        )
        return scrubbed_text, scrubbed_text != value
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        joined = "".join(value)
        scrubbed_joined = _scrub_text_with_pattern(
            joined,
            targets,
            placeholder,
            repo_root_pattern,
            escape_html=escape_html,
        )
        if scrubbed_joined == joined:
            return value, False
        return (scrubbed_joined.splitlines(keepends=True) if scrubbed_joined else []), True
    return _scrub_value(
        value,
        targets,
        placeholder,
        repo_root_pattern,
        escape_html=escape_html,
    )


def sanitize_notebook_outputs(
    notebook: Any,
    project_ids: Iterable[str],
    placeholder: str = DEFAULT_PROJECT_PLACEHOLDER,
    *,
    repo_root: Path | None = None,
) -> int:
    """Replace sensitive values strictly inside code-cell outputs."""
    targets = tuple(
        project_id
        for project_id in dict.fromkeys(project_ids)
        if project_id and project_id != placeholder
    )
    repo_root_pattern = _build_repo_root_pattern(repo_root)

    cells = notebook.get("cells", []) if isinstance(notebook, Mapping) else []
    sanitized_count = 0
    for cell in cells:
        if not isinstance(cell, Mapping) or cell.get("cell_type") != "code":
            continue
        outputs = cell.get("outputs", [])
        if not isinstance(outputs, list):
            continue
        for output in outputs:
            if not isinstance(output, MutableMapping):
                continue
            changed = False
            if "text" in output:
                new_text, text_changed = _scrub_text_lines(
                    output["text"],
                    targets,
                    placeholder,
                    repo_root_pattern,
                )
                if text_changed:
                    output["text"] = new_text
                    changed = True

            data = output.get("data")
            if isinstance(data, MutableMapping):
                for mime_type, mime_value in list(data.items()):
                    if isinstance(mime_type, str) and _is_binary_mime(mime_type):
                        continue
                    mime_lower = mime_type.lower() if isinstance(mime_type, str) else ""
                    is_html = mime_lower == "text/html"
                    if mime_lower.startswith("text/"):
                        new_value, value_changed = _scrub_text_lines(
                            mime_value,
                            targets,
                            placeholder,
                            repo_root_pattern,
                            escape_html=is_html,
                        )
                    else:
                        new_value, value_changed = _scrub_value(
                            mime_value,
                            targets,
                            placeholder,
                            repo_root_pattern,
                            escape_html=is_html,
                        )
                    if value_changed:
                        data[mime_type] = new_value
                        changed = True

            metadata = output.get("metadata")
            if isinstance(metadata, MutableMapping):
                for meta_key, meta_value in list(metadata.items()):
                    new_key, key_changed = (
                        _scrub_value(meta_key, targets, placeholder, repo_root_pattern)
                        if isinstance(meta_key, str)
                        else (meta_key, False)
                    )
                    new_meta, meta_changed = _scrub_value(
                        meta_value,
                        targets,
                        placeholder,
                        repo_root_pattern,
                    )
                    if key_changed:
                        del metadata[meta_key]
                        metadata[new_key] = new_meta
                        changed = True
                    elif meta_changed:
                        metadata[meta_key] = new_meta
                        changed = True

            if "evalue" in output and isinstance(output["evalue"], str):
                new_evalue, eval_changed = _scrub_value(
                    output["evalue"],
                    targets,
                    placeholder,
                    repo_root_pattern,
                )
                if eval_changed:
                    output["evalue"] = new_evalue
                    changed = True

            traceback_lines = output.get("traceback")
            if isinstance(traceback_lines, list):
                new_traceback, traceback_changed = _scrub_value(
                    traceback_lines,
                    targets,
                    placeholder,
                    repo_root_pattern,
                )
                if traceback_changed:
                    output["traceback"] = new_traceback
                    changed = True

            if changed:
                sanitized_count += 1

    return sanitized_count


def _iter_output_strings(value: Any) -> Iterable[str]:
    """Yield every string nested inside a JSON-compatible output payload."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from _iter_output_strings(item)
    elif isinstance(value, Mapping):
        for key, item_value in value.items():
            if isinstance(key, str):
                yield key
            yield from _iter_output_strings(item_value)


def _find_text_issues(
    text: str,
    targets: Sequence[str],
    placeholder: str,
    repo_root_pattern: re.Pattern[str] | None,
) -> list[tuple[str, str]]:
    """Return `(category, detail)` pairs for unsanitized patterns found in `text`."""
    issues: list[tuple[str, str]] = []
    for project_id in targets:
        if project_id and project_id != placeholder and project_id in text:
            issues.append(
                (
                    "runtime-project-id",
                    f"runtime GCP project ID (replace with '{placeholder}')",
                )
            )
            break

    remaining_text = text
    has_repo_path = False
    if repo_root_pattern is not None and repo_root_pattern.search(remaining_text):
        has_repo_path = True
        remaining_text = repo_root_pattern.sub(
            rf"\g<1>{DEFAULT_REPO_PATH_PLACEHOLDER}", remaining_text
        )
    if _WORKSTATION_REPO_PATH_RE.search(remaining_text):
        has_repo_path = True
        remaining_text = _WORKSTATION_REPO_PATH_RE.sub(
            rf"\g<1>{DEFAULT_REPO_PATH_PLACEHOLDER}",
            remaining_text,
        )
    if has_repo_path:
        issues.append(
            (
                "local-repo-path",
                f"local repository path (replace with '{DEFAULT_REPO_PATH_PLACEHOLDER}/...')",
            )
        )
    if _WORKSTATION_HOME_PATH_RE.search(remaining_text):
        issues.append(
            (
                "local-home-path",
                f"local workstation home path (replace with '{DEFAULT_HOME_PATH_PLACEHOLDER}/...')",
            )
        )

    for pattern, category, detail in _AUDIT_PATTERN_RULES:
        if pattern.search(text):
            issues.append((category, detail))
    return issues


def audit_notebook_outputs(
    notebook: Mapping[str, Any],
    notebook_label: str,
    *,
    project_ids: Iterable[str] = (),
    placeholder: str = DEFAULT_PROJECT_PLACEHOLDER,
    repo_root: Path | None = None,
    check_error_outputs: bool = True,
) -> list[OutputFinding]:
    """Audit code-cell outputs in `notebook` without modifying any cells."""
    targets = tuple(
        project_id
        for project_id in dict.fromkeys(project_ids)
        if project_id and project_id != placeholder
    )
    repo_root_pattern = _build_repo_root_pattern(repo_root)
    cells = notebook.get("cells", [])
    if not isinstance(cells, list):
        return []

    findings: list[OutputFinding] = []
    for cell_index, cell in enumerate(cells):
        if not isinstance(cell, Mapping) or cell.get("cell_type") != "code":
            continue
        outputs = cell.get("outputs", [])
        if not isinstance(outputs, list):
            continue
        for output_index, output in enumerate(outputs):
            if not isinstance(output, Mapping):
                continue
            seen_categories: set[str] = set()
            if check_error_outputs and output.get("output_type") == "error":
                error_name = str(output.get("ename", "Error"))
                findings.append(
                    OutputFinding(
                        notebook=notebook_label,
                        cell_index=cell_index,
                        output_index=output_index,
                        category="execution-error",
                        detail=f"unhandled cell execution error ({error_name})",
                    )
                )
                seen_categories.add("execution-error")

            text_chunks: list[str] = []
            if "text" in output:
                raw_text_field = output["text"]
                if isinstance(raw_text_field, list) and all(
                    isinstance(item, str) for item in raw_text_field
                ):
                    text_chunks.append("".join(raw_text_field))
                else:
                    text_chunks.extend(_iter_output_strings(raw_text_field))
            data = output.get("data")
            if isinstance(data, Mapping):
                for mime_type, mime_value in data.items():
                    if isinstance(mime_type, str) and _is_binary_mime(mime_type):
                        continue
                    if (
                        isinstance(mime_type, str)
                        and mime_type.lower().startswith("text/")
                        and isinstance(mime_value, list)
                        and all(isinstance(item, str) for item in mime_value)
                    ):
                        text_chunks.append("".join(mime_value))
                    else:
                        text_chunks.extend(_iter_output_strings(mime_value))
            metadata = output.get("metadata")
            if isinstance(metadata, Mapping):
                text_chunks.extend(_iter_output_strings(metadata))
            evalue = output.get("evalue")
            if isinstance(evalue, str):
                text_chunks.append(evalue)
            traceback_lines = output.get("traceback")
            if isinstance(traceback_lines, list):
                text_chunks.extend(_iter_output_strings(traceback_lines))

            for chunk in text_chunks:
                for category, detail in _find_text_issues(
                    chunk,
                    targets,
                    placeholder,
                    repo_root_pattern,
                ):
                    if category in seen_categories:
                        continue
                    seen_categories.add(category)
                    findings.append(
                        OutputFinding(
                            notebook=notebook_label,
                            cell_index=cell_index,
                            output_index=output_index,
                            category=category,
                            detail=detail,
                        )
                    )

    return findings


def _detect_json_indent(raw_text: str) -> int:
    """Detect the leading-space indentation width of a formatted JSON notebook."""
    for line in raw_text.splitlines()[1:10]:
        if line.strip():
            indent = len(line) - len(line.lstrip(" "))
            if indent > 0:
                return indent
    return _DEFAULT_JSON_INDENT


def discover_notebooks(target: Path) -> list[Path]:
    """Discover `.ipynb` files under `target`, excluding build and venv folders."""
    resolved = target.resolve()
    if resolved.is_file():
        return [resolved]
    roots: list[Path] = []
    if (resolved / "bigquery-ml").is_dir() or (resolved / "bigquery-ai").is_dir():
        for domain in ("bigquery-ml", "bigquery-ai"):
            domain_dir = resolved / domain
            if domain_dir.is_dir():
                roots.append(domain_dir)
    else:
        roots.append(resolved)

    notebooks: list[Path] = []
    for search_root in roots:
        for candidate in sorted(search_root.rglob("*.ipynb")):
            if any(part in _SKIP_DIR_NAMES for part in candidate.parts):
                continue
            notebooks.append(candidate)
    return notebooks


def sanitize_notebooks(
    target: Path,
    *,
    repo_root: Path | None = None,
    fix: bool = False,
    project_ids: Iterable[str] = (),
    placeholder: str = DEFAULT_PROJECT_PLACEHOLDER,
    detect_env_project: bool = True,
    check_error_outputs: bool = True,
) -> NotebookSanitizeResult:
    """Audit or redact code-cell outputs across one notebook or a directory tree."""
    resolved_target = target.resolve()
    resolved_root = (
        repo_root.resolve()
        if repo_root is not None
        else (resolved_target.parent if resolved_target.is_file() else resolved_target)
    )
    effective_project_ids: list[str] = list(dict.fromkeys(project_ids))
    if detect_env_project:
        for env_project in sorted(_detect_env_project_ids(resolved_root)):
            if env_project not in effective_project_ids:
                effective_project_ids.append(env_project)

    notebooks = discover_notebooks(resolved_target)
    modified_notebooks = 0
    sanitized_outputs = 0
    all_findings: list[OutputFinding] = []

    for notebook_path in notebooks:
        label = (
            notebook_path.relative_to(resolved_root).as_posix()
            if notebook_path.is_relative_to(resolved_root)
            else str(notebook_path)
        )
        try:
            raw_text = notebook_path.read_text(encoding="utf-8")
            notebook_data = json.loads(raw_text)
        except (OSError, json.JSONDecodeError) as exc:
            all_findings.append(
                OutputFinding(
                    notebook=label,
                    cell_index=0,
                    output_index=0,
                    category="invalid-json",
                    detail=f"failed to parse notebook JSON ({exc})",
                )
            )
            continue

        if not isinstance(notebook_data, dict):
            continue

        if fix:
            changed_outputs = sanitize_notebook_outputs(
                notebook_data,
                effective_project_ids,
                placeholder=placeholder,
                repo_root=resolved_root,
            )
            if changed_outputs > 0:
                indent = _detect_json_indent(raw_text)
                trailing_newline = "\n" if raw_text.endswith("\n") else ""
                serialized = (
                    json.dumps(
                        notebook_data,
                        indent=indent,
                        ensure_ascii=raw_text.isascii(),
                    )
                    + trailing_newline
                )
                notebook_path.write_text(serialized, encoding="utf-8")
                modified_notebooks += 1
                sanitized_outputs += changed_outputs

        all_findings.extend(
            audit_notebook_outputs(
                notebook_data,
                label,
                project_ids=effective_project_ids,
                placeholder=placeholder,
                repo_root=resolved_root,
                check_error_outputs=check_error_outputs,
            )
        )

    return NotebookSanitizeResult(
        scanned_notebooks=len(notebooks),
        modified_notebooks=modified_notebooks,
        sanitized_outputs=sanitized_outputs,
        findings=tuple(all_findings),
    )


def _resolve_kernel_name(requested: str) -> str:
    """Return `requested` if installed in Jupyter kernelspecs, else `'python3'`."""
    import jupyter_client

    jc_mod: Any = jupyter_client
    try:
        specs = jc_mod.kernelspec.find_kernel_specs()
        if requested in specs:
            return requested
    except Exception:
        pass
    return "python3"


def execute_notebook(
    notebook_path: Path,
    kernel_name: str = DEFAULT_KERNEL_NAME,
    timeout_seconds: int = DEFAULT_CELL_TIMEOUT_SECONDS,
    allow_errors: bool = False,
    sync_narratives: bool = False,
    repo_root: Path | None = None,
    skills_root: Path | None = None,
    sanitize_outputs: bool = True,
) -> NotebookRunResult:
    """Execute `notebook_path` in-place with `cwd` set to its parent folder."""
    import jupyter_client
    import nbformat

    jc_mod: Any = jupyter_client
    nb_mod: Any = nbformat

    resolved_nb = notebook_path.resolve()
    if not resolved_nb.is_file():
        raise FileNotFoundError(f"Notebook not found: {resolved_nb}")

    notebook = nb_mod.read(resolved_nb, as_version=4)
    effective_kernel = _resolve_kernel_name(kernel_name)
    env = _build_execution_env(cwd=resolved_nb.parent)

    km = jc_mod.KernelManager(kernel_name=effective_kernel)
    km.start_kernel(cwd=str(resolved_nb.parent), env=env)
    kc = km.client()
    kc.start_channels()

    executed_cells = 0
    error_cells: list[tuple[int, str, str]] = []

    try:
        kc.wait_for_ready(timeout=60)
        exec_count = 0
        display_targets: dict[str, list[tuple[list[Any], int]]] = {}
        for cell_idx, cell in enumerate(notebook.cells):
            if getattr(cell, "cell_type", None) != "code":
                continue
            source = str(getattr(cell, "source", "")).strip()
            if not source:
                cell.outputs = []
                cell.execution_count = None
                continue

            exec_count += 1
            executed_cells += 1
            msg_id = kc.execute(cell.source, store_history=True)
            outputs: list[Any] = []

            while True:
                try:
                    msg = kc.get_iopub_msg(timeout=timeout_seconds)
                except queue.Empty as exc:
                    raise TimeoutError(
                        f"Cell {cell_idx} timed out after {timeout_seconds}s"
                    ) from exc

                if msg.get("parent_header", {}).get("msg_id") != msg_id:
                    continue

                msg_type = msg.get("msg_type", "")
                content = msg.get("content", {})

                if msg_type == "status" and content.get("execution_state") == "idle":
                    break
                if msg_type == "stream":
                    outputs.append(
                        nb_mod.v4.new_output(
                            "stream",
                            name=content.get("name", "stdout"),
                            text=content.get("text", ""),
                        )
                    )
                elif msg_type in ("display_data", "update_display_data"):
                    transient = content.get("transient")
                    display_id = (
                        transient.get("display_id") if isinstance(transient, dict) else None
                    )
                    has_display_id = isinstance(display_id, str) and bool(display_id)
                    if (
                        msg_type == "update_display_data"
                        and has_display_id
                        and str(display_id) in display_targets
                    ):
                        for target_outputs, target_idx in display_targets[str(display_id)]:
                            target_outputs[target_idx]["data"] = content.get("data", {})
                            target_outputs[target_idx]["metadata"] = content.get("metadata", {})
                    else:
                        new_out = nb_mod.v4.new_output(
                            "display_data",
                            data=content.get("data", {}),
                            metadata=content.get("metadata", {}),
                        )
                        if has_display_id:
                            display_targets.setdefault(str(display_id), []).append(
                                (outputs, len(outputs))
                            )
                        outputs.append(new_out)
                elif msg_type == "execute_result":
                    outputs.append(
                        nb_mod.v4.new_output(
                            "execute_result",
                            data=content.get("data", {}),
                            metadata=content.get("metadata", {}),
                            execution_count=exec_count,
                        )
                    )
                elif msg_type == "error":
                    ename = str(content.get("ename", "Error"))
                    evalue = str(content.get("evalue", ""))
                    outputs.append(
                        nb_mod.v4.new_output(
                            "error",
                            ename=ename,
                            evalue=evalue,
                            traceback=content.get("traceback", []),
                        )
                    )
                    error_cells.append((cell_idx, ename, evalue))

            cell.outputs = outputs
            cell.execution_count = exec_count
            if error_cells and not allow_errors:
                break
    finally:
        kc.stop_channels()
        km.shutdown_kernel(now=True)

    notebook.metadata.setdefault("kernelspec", {})
    notebook.metadata["kernelspec"]["name"] = DEFAULT_KERNEL_NAME
    notebook.metadata["kernelspec"]["display_name"] = DEFAULT_KERNEL_DISPLAY_NAME
    notebook.metadata["kernelspec"]["language"] = "python"

    resolved_repo = repo_root.resolve() if repo_root is not None else Path.cwd().resolve()
    sanitized = 0
    if sanitize_outputs:
        sanitized = sanitize_notebook_outputs(
            notebook,
            _detect_runtime_project_ids(env),
            repo_root=resolved_repo,
        )

    nb_mod.write(notebook, resolved_nb)

    synced = 0
    if sync_narratives and (not error_cells or allow_errors):
        resolved_skills = (
            skills_root.resolve() if skills_root is not None else (resolved_repo / "skills")
        )
        if resolved_skills.is_dir():
            synced = sync_all_narratives(resolved_skills, resolved_repo)

    return NotebookRunResult(
        notebook_path=resolved_nb,
        executed_cells=executed_cells,
        error_cells=error_cells,
        synced_narratives=synced,
        sanitized_outputs=sanitized,
    )
