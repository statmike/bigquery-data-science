"""Offline unit tests for installer, catalog lookup/search/triage, CLI, and MCP server."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import io
import json
import subprocess
from pathlib import Path

import pytest

import bigquery_data_science
from bigquery_data_science.adk import (
    get_bigquery_tools,
)
from bigquery_data_science.adk import (
    get_bigquery_walkthrough as adk_get_walkthrough,
)
from bigquery_data_science.adk import (
    lookup_bigquery_syntax as adk_lookup,
)
from bigquery_data_science.adk import (
    review_bigquery_sql as adk_review,
)
from bigquery_data_science.adk import (
    search_bigquery_gotchas as adk_search,
)
from bigquery_data_science.adk import (
    triage_bigquery_task as adk_triage,
)
from bigquery_data_science.catalog import (
    get_walkthrough,
    lookup_symbol,
    review,
    review_sql,
    search_catalog,
    triage_task,
)
from bigquery_data_science.cli import main
from bigquery_data_science.installer import (
    available_skills,
    discover_federated_skill_dirs,
    get_skill_path,
    get_skills_dir,
    install_kernel,
    install_mcp_config,
    install_skills,
    list_bundled_skills,
)
from bigquery_data_science.mcp_server import handle_message, serve_stdio


def test_get_skills_dir_and_list_bundled_skills() -> None:
    skills_dir = get_skills_dir()
    assert skills_dir.is_dir()
    skills = list_bundled_skills()
    assert len(skills) == 4
    by_name = {str(item["name"]): item for item in skills}
    assert set(by_name) == {
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    }
    assert by_name["bigquery-data-science"]["reference_count"] == 2
    assert by_name["bigquery-ml"]["syntax_count"] == 93
    assert by_name["bigquery-ml"]["narrative_count"] == 69
    assert by_name["bigquery-ai"]["syntax_count"] == 47
    assert by_name["bigquery-ai"]["narrative_count"] == 51
    assert not (get_skills_dir() / "bigquery-ai" / "narrative" / "overview.md").exists()
    assert by_name["bigquery-mlops"]["reference_count"] == 5
    assert by_name["bigquery-mlops"]["syntax_count"] == 0
    assert by_name["bigquery-mlops"]["narrative_count"] == 0
    assert available_skills() == [
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    ]


def test_list_bundled_skills_edge_cases(tmp_path: Path) -> None:
    assert list_bundled_skills(tmp_path / "missing_dir") == []

    custom_root = tmp_path / "skills"
    extra_dir = custom_root / "custom-extra-skill"
    extra_dir.mkdir(parents=True)
    (extra_dir / "SKILL.md").write_text(
        "---\nname: custom-extra-skill\ndescription: Custom skill.\n---\n# Title\n",
        encoding="utf-8",
    )
    (extra_dir / "skill.manifest.json").write_text("{invalid json", encoding="utf-8")
    listed = list_bundled_skills(custom_root)
    assert len(listed) == 1
    assert listed[0]["name"] == "custom-extra-skill"
    assert listed[0]["version"] == bigquery_data_science.__version__


def test_get_skill_path_and_unknown_skill_error() -> None:
    assert get_skill_path() == get_skills_dir()
    ml_path = get_skill_path("bigquery-ml")
    assert (ml_path / "SKILL.md").is_file()
    with pytest.raises(FileNotFoundError, match="Unknown skill"):
        get_skill_path("nonexistent-skill-xyz")


def test_discover_federated_skill_dirs_and_broken_entrypoint_resilience(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    discovered = discover_federated_skill_dirs()
    assert discovered
    assert any((d / "bigquery-ml" / "SKILL.md").is_file() for d in discovered)

    class _BrokenEntryPoint:
        name = "broken_ep"

        def load(self) -> object:
            raise RuntimeError("broken entry point")

    monkeypatch.setattr(
        importlib.metadata,
        "entry_points",
        lambda group: [_BrokenEntryPoint()],
    )
    fallback_dirs = discover_federated_skill_dirs()
    assert len(fallback_dirs) == 1


def test_install_skills_copy_and_symlink_and_idempotency(
    tmp_path: Path,
) -> None:
    copied = install_skills(target="all", dest=tmp_path, symlink=False)
    assert len(copied) == 8
    for name in (
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    ):
        agent_skill = tmp_path / ".agents" / "skills" / name
        claude_skill = tmp_path / ".claude" / "skills" / name
        assert (agent_skill / "SKILL.md").is_file()
        assert not agent_skill.is_symlink()
        assert (claude_skill / "SKILL.md").is_file()

    # Overwrite with symlinks idempotently
    linked = install_skills(target="agents", dest=tmp_path, symlink=True)
    assert len(linked) == 4
    for name in (
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    ):
        agent_skill = tmp_path / ".agents" / "skills" / name
        assert agent_skill.is_symlink()
        assert (agent_skill / "SKILL.md").is_file()


def test_install_skills_global_and_file_conflict_replacement(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_home = tmp_path / "fake_home"
    claude_skills = fake_home / ".claude" / "skills"
    claude_skills.mkdir(parents=True)
    # Create a conflicting regular file where the skill directory will be installed
    (claude_skills / "bigquery-ml").write_text("conflict", encoding="utf-8")

    monkeypatch.setattr(Path, "home", lambda: fake_home)
    installed = install_skills(
        target="claude",
        global_install=True,
        symlink=False,
    )
    assert len(installed) == 4
    assert (claude_skills / "bigquery-ml" / "SKILL.md").is_file()


def test_install_skills_custom_target_directory(tmp_path: Path) -> None:
    custom_dir = tmp_path / "custom_skills_bundle"
    installed = install_skills(target=str(custom_dir), symlink=False)
    assert len(installed) == 4
    for name in (
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    ):
        assert (custom_dir / name / "SKILL.md").is_file()


def test_install_kernel_with_and_without_ipykernel(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    jup_dir = tmp_path / "jupyter_data"
    monkeypatch.setenv("JUPYTER_DATA_DIR", str(jup_dir))
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda cmd, check=False: subprocess.CompletedProcess(cmd, 0),
    )
    rc = install_kernel(
        user=True,
        name="bigquery-data-science",
        display_name="BigQuery Data Science",
    )
    assert rc == 0
    kernel_json = jup_dir / "kernels" / "bigquery-data-science" / "kernel.json"
    assert kernel_json.is_file()
    payload = json.loads(kernel_json.read_text(encoding="utf-8"))
    assert payload["display_name"] == "BigQuery Data Science"

    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    assert install_kernel() == 1


def test_lookup_symbol_arima_plus_and_case_insensitivity() -> None:
    upper_res = lookup_symbol("ARIMA_PLUS")
    lower_res = lookup_symbol("arima_plus")
    tick_res = lookup_symbol("`ARIMA_PLUS`")
    assert upper_res.found is True
    assert upper_res.skill == "bigquery-ml"
    assert "TIME_SERIES_TIMESTAMP_COL" in upper_res.format_text()
    assert lower_res.syntax_card_path == upper_res.syntax_card_path
    assert tick_res.syntax_card_path == upper_res.syntax_card_path
    assert any("arima_plus.md" in nar for nar in upper_res.related_narratives)


def test_lookup_symbol_across_ai_and_ml_functions() -> None:
    for symbol, expected_skill in (
        ("AI.FORECAST", "bigquery-ai"),
        ("ML.ENTITY_FEATURES_AT_TIME", "bigquery-ml"),
        ("VECTOR_SEARCH", "bigquery-ai"),
        ("ML.PROCESS_DOCUMENT", "bigquery-ai"),
    ):
        res = bigquery_data_science.lookup(symbol)
        assert res["found"] is True
        assert res["skill"] == expected_skill


def test_lookup_symbol_empty_whitespace_and_backticks_return_not_found() -> None:
    for invalid_symbol in ("", "   ", "`", "```", "!!!"):
        res = lookup_symbol(invalid_symbol)
        assert res.found is False
        assert res.syntax_card_path == ""
        assert res.prerequisites == []
        assert res.gotchas == []


def test_lookup_symbol_canonical_aliases_and_body_fallback(
    tmp_path: Path,
) -> None:
    for alias in (
        "linear_regression",
        "logistic_regression",
        "WIDE_AND_DEEP_CLASSIFIER",
        "WIDE_AND_DEEP_REGRESSOR",
        "ML.GET_INSIGHTS",
        "IMPORT MODEL",
        "REMOTE MODEL",
        "VERTEX_AI_MODEL_ID",
        "TIMESFM",
        "TABFM",
        "arima-plus",
    ):
        res = lookup_symbol(alias)
        assert res.found is True, f"Expected alias {alias} to resolve"
        assert res.syntax_card_path, f"Expected non-empty syntax_card_path for {alias}"

    # Test secondary body-token fallback when H1/stem do not match
    custom_skills = tmp_path / "skills"
    syn_dir = custom_skills / "bigquery-ml" / "syntax"
    syn_dir.mkdir(parents=True)
    (syn_dir / "multi-function-card.md").write_text(
        "# Specialized Evaluation Card\n\nUse `ML.CUSTOM_COMPANION_TVF` for evaluation.\n",
        encoding="utf-8",
    )
    body_res = lookup_symbol(
        "ML.CUSTOM_COMPANION_TVF",
        skills_dir=custom_skills,
    )
    assert body_res.found is True
    assert body_res.syntax_card_path == "bigquery-ml/syntax/multi-function-card.md"


def test_lookup_unknown_symbol_returns_not_found() -> None:
    res = lookup_symbol("NONEXISTENT_BQ_FUNCTION_999")
    assert res.found is False
    assert "No exact syntax card" in res.format_text()


def test_search_catalog_filters_and_limits() -> None:
    hits = search_catalog("useQueryCache", limit=3)
    assert 1 <= len(hits) <= 3
    gotcha_hits = search_catalog(
        "ignore_feature_nulls",
        skill_filter="bigquery-ml",
        lens_filter="gotchas",
        limit=5,
    )
    assert gotcha_hits
    assert all(hit.skill == "bigquery-ml" for hit in gotcha_hits)

    for lens_name in ("skill", "reference", "syntax", "narrative"):
        lens_hits = search_catalog(
            "ARIMA_PLUS",
            skill_filter="bigquery-ml",
            lens_filter=lens_name,
            limit=2,
        )
        assert lens_hits
        assert all(hit.lens == lens_name for hit in lens_hits)

    assert search_catalog("") == []
    assert search_catalog("   ") == []
    one_char_hits = search_catalog("a", limit=2)
    assert len(one_char_hits) <= 2

    empty_hits = bigquery_data_science.search("xyznonexistenttoken999888")
    assert empty_hits == []


def test_triage_task_across_all_nine_domains_and_word_boundaries() -> None:
    decomp = triage_task("decompose seasonal time series with ML.TREND")
    assert "Time-Series Decomposition" in decomp.category
    assert "ML.TREND" in decomp.format_text()

    forecast = triage_task("forecast daily store sales with holidays")
    assert "Time-Series Forecasting" in forecast.category
    assert "ARIMA_PLUS" in forecast.format_text()
    assert "AI.FORECAST" in forecast.format_text()

    causal = triage_task("estimate causal treatment effect of a promo")
    assert "Causal Inference" in causal.category
    assert "AI.CAUSAL_EFFECT" in causal.format_text()
    assert "difference_in_differences" in causal.format_text()

    drivers = triage_task("why did revenue metric move across segments")
    assert "Key-Driver" in drivers.category
    assert "AI.KEY_DRIVERS" in drivers.format_text()
    assert "CONTRIBUTION_ANALYSIS" in drivers.format_text()

    rag = triage_task("hybrid vector and keyword search over SKU catalog")
    assert "Embeddings, Vector Search" in rag.category
    assert "VECTOR_SEARCH" in rag.format_text()

    docs = triage_task("extract fields from invoice PDFs and transcribe audio")
    assert "Unstructured Media" in docs.category
    assert "ML.PROCESS_DOCUMENT" in docs.format_text()

    leakage = triage_task("prevent point in time feature store label leakage")
    assert "Feature Retrieval" in leakage.category
    assert "ML.ENTITY_FEATURES_AT_TIME" in leakage.format_text()

    gen_sql = triage_task("summarize support tickets with AI.GENERATE and gemini")
    assert "Generative SQL" in gen_sql.category
    assert "AI.GENERATE" in gen_sql.format_text()

    tabular = triage_task("predict customer churn probability from tabular features")
    assert "Tabular Prediction" in tabular.category

    # Word-boundary collision regression checks (BUG-2)
    logistic = triage_task("train logistic regression classifier")
    assert "Tabular Prediction" in logistic.category

    categorical = triage_task("encode categorical columns for linear regression")
    assert "Feature Retrieval" in categorical.category

    average_spend = triage_task("predict average customer spend from tabular features")
    assert "Tabular Prediction" in average_spend.category

    provision = triage_task("provisioned throughput quota for gemini")
    assert "Generative SQL" in provision.category
    assert provision.recommended_skill == "bigquery-ai"
    assert provision.recommended_skills == [
        "bigquery-ai",
        "bigquery-ml",
        "bigquery-mlops",
    ]

    # Production MLOps & Multi-Skill Composition routing (Phase 5)
    mlops_orch = triage_task(
        "schedule retraining pipeline with Kubeflow KFP and Vertex AI Model Registry"
    )
    assert "MLOps Pipelines" in mlops_orch.category
    assert mlops_orch.recommended_skill == "bigquery-mlops"
    assert "bigquery-mlops" in mlops_orch.recommended_skills
    assert "bigquery-ml" in mlops_orch.recommended_skills
    assert "**Collaborating Skills:**" in mlops_orch.format_text()
    assert mlops_orch.to_dict()["recommended_skills"] == mlops_orch.recommended_skills

    mlops_ai_pipe = triage_task("orchestrate AI.GENERATE and VECTOR_SEARCH with Cloud Workflows")
    assert set(mlops_ai_pipe.recommended_skills) >= {
        "bigquery-ai",
        "bigquery-mlops",
    }

    mlops_wf = triage_task("orchestrate BigQuery pipelines with Cloud Workflows and Dataform")
    assert mlops_wf.recommended_skill == "bigquery-mlops"
    assert "bigquery-ai" in mlops_wf.recommended_skills

    mlops_drift = triage_task("monitor feature drift with ML.VALIDATE_DATA_DRIFT and export ONNX")
    assert mlops_drift.recommended_skill == "bigquery-mlops"
    assert "ML.VALIDATE_DATA_DRIFT" in mlops_drift.format_text()

    assert set(forecast.recommended_skills) >= {"bigquery-ml", "bigquery-ai"}
    assert set(leakage.recommended_skills) >= {"bigquery-ml", "bigquery-mlops"}


def test_get_walkthrough_resolves_narratives_and_variants() -> None:
    found = get_walkthrough("arima_plus")
    assert found["found"] is True
    assert found["skill"] == "bigquery-ml"
    assert "CREATE OR REPLACE MODEL" in str(found["content"])

    with_md = get_walkthrough("arima_plus.md")
    assert with_md["found"] is True
    assert with_md["path"] == "bigquery-ml/narrative/arima_plus.md"

    with_prefix = get_walkthrough("bigquery-ai/ai_forecast")
    assert with_prefix["found"] is True
    assert with_prefix["skill"] == "bigquery-ai"

    substring_match = get_walkthrough("xreg")
    assert substring_match["found"] is True
    assert substring_match["topic"] == "arima_plus_xreg"

    for mlops_topic in (
        "pipeline_scheduled_queries",
        "pipeline_dataform",
        "validate_data_drift",
        "export_model",
        "import_model",
        "remote_model",
    ):
        wt_res = get_walkthrough(mlops_topic)
        assert wt_res["found"] is True, f"Expected walkthrough for {mlops_topic}"

    missing = get_walkthrough("nonexistent_walkthrough_999")
    assert missing["found"] is False


def test_mcp_server_jsonrpc_protocol_and_tools() -> None:
    init_resp = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    result = init_resp["result"]
    assert isinstance(result, dict)
    assert result["serverInfo"]["version"] == bigquery_data_science.__version__

    # Notification returns None
    assert handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    ping_resp = handle_message({"jsonrpc": "2.0", "id": 10, "method": "ping"})
    assert ping_resp == {"jsonrpc": "2.0", "id": 10, "result": {}}

    list_resp = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    assert list_resp is not None
    tools = list_resp["result"]["tools"]  # type: ignore[index]
    tool_names = {t["name"] for t in tools}
    assert tool_names == {
        "triage_bigquery_task",
        "lookup_bigquery_syntax",
        "search_bigquery_gotchas",
        "get_bigquery_walkthrough",
        "review_bigquery_sql",
    }

    for call_id, name, args in (
        (3, "triage_bigquery_task", {"query": "forecast sales"}),
        (31, "triage_bigquery_task", {"task": "forecast sales"}),
        (4, "lookup_bigquery_syntax", {"symbol": "AI.FORECAST"}),
        (
            5,
            "search_bigquery_gotchas",
            {"query": "useQueryCache", "limit": False},
        ),
        (
            51,
            "search_bigquery_gotchas",
            {"query": "useQueryCache", "limit": -5},
        ),
        (
            52,
            "search_bigquery_gotchas",
            {"query": "xyznonexistenttoken999888"},
        ),
        (6, "get_bigquery_walkthrough", {"topic": "ai_forecast"}),
        (
            61,
            "review_bigquery_sql",
            {"sql": "SELECT AI.GENERATE('hi', endpoint => 'gemini-3.8-flash')"},
        ),
    ):
        call_resp = handle_message(
            {
                "jsonrpc": "2.0",
                "id": call_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": args},
            }
        )
        assert call_resp is not None
        call_res = call_resp["result"]
        assert isinstance(call_res, dict)
        assert call_res["isError"] is False
        assert call_res["content"][0]["text"]

    # Invalid/empty tool arguments return isError=True
    for bad_id, bad_name, bad_args in (
        (90, "triage_bigquery_task", {"query": "   "}),
        (91, "lookup_bigquery_syntax", {"symbol": "```"}),
        (92, "search_bigquery_gotchas", {"query": ""}),
        (93, "get_bigquery_walkthrough", {"topic": ""}),
        (94, "review_bigquery_sql", {"sql": "   "}),
    ):
        bad_resp = handle_message(
            {
                "jsonrpc": "2.0",
                "id": bad_id,
                "method": "tools/call",
                "params": {"name": bad_name, "arguments": bad_args},
            }
        )
        assert bad_resp is not None
        assert bad_resp["result"]["isError"] is True  # type: ignore[index]

    err_method = handle_message({"jsonrpc": "2.0", "id": 7, "method": "unknown/method"})
    assert err_method is not None
    assert err_method["error"]["code"] == -32601  # type: ignore[index]

    err_tool = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 8,
            "method": "tools/call",
            "params": {"name": "unknown_tool", "arguments": {}},
        }
    )
    assert err_tool is not None
    assert err_tool["result"]["isError"] is True  # type: ignore[index]


def test_mcp_serve_stdio_content_length_and_error_recovery() -> None:
    ping_req = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "ping"})
    ping_bytes = ping_req.encode()
    framed = (
        f"Content-Length: {len(ping_bytes)}\r\n"
        "Content-Type: application/vscode-jsonrpc; charset=utf-8\r\n"
        "\r\n"
    ).encode() + ping_bytes

    notif_line = (
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n"
    ).encode()
    bad_header = b"Content-Length: invalid\r\n"
    bad_json = b"{malformed json\n"
    non_dict = b"[1, 2, 3]\n"
    line_req = (json.dumps({"jsonrpc": "2.0", "id": 2, "method": "ping"}) + "\n").encode()

    in_stream = io.BytesIO(
        b"\n" + framed + b"\n" + notif_line + bad_header + bad_json + non_dict + line_req
    )
    out_stream = io.BytesIO()
    assert serve_stdio(stdin=in_stream, stdout=out_stream) == 0

    lines = [
        json.loads(line)
        for line in out_stream.getvalue().decode("utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 3
    assert lines[0] == {"jsonrpc": "2.0", "id": 1, "result": {}}
    assert lines[1]["error"]["code"] == -32700
    assert lines[2] == {"jsonrpc": "2.0", "id": 2, "result": {}}


def test_cli_user_and_maintainer_subcommands_end_to_end(tmp_path: Path) -> None:
    assert main(["list"]) == 0
    assert main(["path", "bigquery-ai"]) == 0
    assert main(["path", "nonexistent-skill-xyz"]) == 1
    assert (
        main(
            [
                "install",
                "--target",
                "agents",
                "--dest",
                str(tmp_path),
            ]
        )
        == 0
    )
    assert main(["lookup", "ARIMA_PLUS"]) == 0
    assert main(["lookup", "NONEXISTENT_SYMBOL_999"]) == 1
    assert main(["search", "TimesFM", "--limit", "2"]) == 0
    assert main(["search", "xyznonexistenttoken999888"]) == 0
    assert main(["triage", "forecast daily demand"]) == 0
    assert main(["validate", "skills", "--all"]) == 0
    if (
        main(["check-narratives", "skills", "--repo-root", "."]) == 0
        and main(["manifest", "skills", "--check"]) == 0
    ):
        skills_target = "skills"
    else:
        import shutil

        staged_skills = tmp_path / "staged_skills"
        shutil.copytree("skills", staged_skills)
        skills_target = str(staged_skills)
        assert main(["sync-syntax", skills_target, "--repo-root", "."]) == 0
        assert main(["sync-narratives", skills_target, "--repo-root", "."]) == 0
        assert main(["manifest", skills_target]) == 0
    assert main(["check-syntax-sync", skills_target, "--repo-root", "."]) == 0
    assert main(["sync-syntax", skills_target, "--repo-root", ".", "--check"]) == 0
    assert main(["check-narratives", skills_target, "--repo-root", "."]) == 0
    assert main(["manifest", skills_target, "--check"]) == 0
    assert main(["check-reference", "bigquery-ml"]) == 0
    assert (
        main(
            [
                "check-links",
                "bigquery-ml",
                "--sibling",
                "bigquery-ai",
                "--repo-root",
                ".",
            ]
        )
        == 0
    )
    assert main(["check-pinned-models", "bigquery-ml", "--repo-root", "."]) == 0


def test_mcp_resources_and_prompts_protocol() -> None:
    res_list = handle_message(
        {"jsonrpc": "2.0", "id": 100, "method": "resources/list", "params": {}}
    )
    assert res_list is not None
    resources = res_list["result"]["resources"]  # type: ignore[index]
    uris = {r["uri"] for r in resources}
    assert "bqds://skill/bigquery-data-science" in uris
    assert "bqds://skill/bigquery-mlops" in uris
    assert "bqds://reference/bigquery-data-science/namespace-matrix" in uris
    assert "bqds://reference/bigquery-data-science/cross-skill-playbooks" in uris
    assert "bqds://reference/bigquery-mlops/orchestration-and-pipelines" in uris

    tmpl_list = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 101,
            "method": "resources/templates/list",
            "params": {},
        }
    )
    assert tmpl_list is not None
    templates = tmpl_list["result"]["resourceTemplates"]  # type: ignore[index]
    assert len(templates) == 4

    for idx, uri in enumerate(
        (
            "bqds://skill/bigquery-ml",
            "bqds://reference/bigquery-data-science/namespace-matrix",
            "bqds://reference/bigquery-mlops/feature-store-and-point-in-time",
            "bqds://syntax/bigquery-ai/aiforecast",
            "bqds://syntax/bigquery-ml/arima-plus",
            "bqds://syntax/ARIMA_PLUS",
            "bqds://narrative/bigquery-ai/ai_agg",
            "bqds://narrative/bigquery-ml/pipeline_scheduled_queries",
            "bqds://narrative/arima_plus",
        ),
        start=110,
    ):
        read_resp = handle_message(
            {
                "jsonrpc": "2.0",
                "id": idx,
                "method": "resources/read",
                "params": {"uri": uri},
            }
        )
        assert read_resp is not None
        contents = read_resp["result"]["contents"]  # type: ignore[index]
        assert contents[0]["uri"] == uri
        assert contents[0]["text"]

    for bad_uri in (
        "http://example.com/bad",
        "bqds://../secret",
        "bqds://skill/nonexistent",
        "bqds://unknown_lens/foo/bar",
        "bqds://syntax/NONEXISTENT_999",
    ):
        bad_read = handle_message(
            {
                "jsonrpc": "2.0",
                "id": 130,
                "method": "resources/read",
                "params": {"uri": bad_uri},
            }
        )
        assert bad_read is not None
        assert bad_read["error"]["code"] == -32602  # type: ignore[index]

    prompts_list = handle_message(
        {"jsonrpc": "2.0", "id": 140, "method": "prompts/list", "params": {}}
    )
    assert prompts_list is not None
    prompt_names = {p["name"] for p in prompts_list["result"]["prompts"]}  # type: ignore[index]
    assert prompt_names == {
        "design_bigquery_pipeline",
        "audit_bigquery_sql",
        "compare_ml_vs_ai",
        "prevent_feature_leakage",
    }

    for idx, (pname, pargs) in enumerate(
        (
            (
                "design_bigquery_pipeline",
                {"goal": "forecast sales", "constraints": "daily"},
            ),
            ("audit_bigquery_sql", {"sql": "SELECT AI.FORECAST(TABLE t)"}),
            ("compare_ml_vs_ai", {"task": "churn prediction"}),
            ("prevent_feature_leakage", {}),
        ),
        start=150,
    ):
        p_resp = handle_message(
            {
                "jsonrpc": "2.0",
                "id": idx,
                "method": "prompts/get",
                "params": {"name": pname, "arguments": pargs},
            }
        )
        assert p_resp is not None
        assert p_resp["result"]["messages"][0]["content"]["text"]  # type: ignore[index]

    for bad_pname, bad_pargs in (
        ("design_bigquery_pipeline", {}),
        ("audit_bigquery_sql", {}),
        ("compare_ml_vs_ai", {}),
        ("unknown_prompt", {}),
    ):
        bad_p = handle_message(
            {
                "jsonrpc": "2.0",
                "id": 160,
                "method": "prompts/get",
                "params": {"name": bad_pname, "arguments": bad_pargs},
            }
        )
        assert bad_p is not None
        assert bad_p["error"]["code"] == -32602  # type: ignore[index]


def test_review_sql_detects_all_empirical_guardrails(tmp_path: Path) -> None:
    clean_sql = (
        "SELECT AI.GENERATE('Summarize', endpoint => 'gemini-3.8-flash') FROM my_dataset.my_table"
    )
    clean_res = review_sql(clean_sql)
    assert clean_res.ok is True
    assert "AI.GENERATE" in clean_res.detected_symbols
    assert clean_res.findings == []
    assert "PASS" in clean_res.format_text()

    bad_sql = """
    CREATE OR REPLACE MODEL `my_ds.bst`
    OPTIONS(model_type = 'BOOSTED_TREE_CLASSIFIER') AS
    SELECT
      AI.PARSE_DOCUMENT(TABLE doc),
      AI.GENERATE(OBJ.GET_ACCESS_URL(ref, 'r')),
      AI.GENERATE('text', endpoint => 'gemini-1.5-pro')
    FROM HYBRID_SEARCH(TABLE my_ds.idx, 'query')
    JOIN ML.FORECAST(MODEL m)
    JOIN AI.FORECAST(TABLE s, data_col => 'y', timestamp_col => 'ts', past_covariate_cols => ['x'])
    JOIN ML.ENTITY_FEATURES_AT_TIME(TABLE e, TABLE f)
    JOIN ML.METRICS(TABLE p)
    JOIN ML.DECODE_IMAGE(ref)
    """
    bad_res = review_sql(bad_sql)
    assert bad_res.ok is False
    rules = {f.rule for f in bad_res.findings}
    assert "LEGACY_PARSE_DOCUMENT_TVF" in rules
    assert "NONEXISTENT_HYBRID_TVF" in rules
    assert "DEPRECATED_MODEL_ENDPOINT" in rules
    assert "UNPINNED_FORECAST_MODEL" in rules
    assert "TIMESFM_COVARIATES_REQUIRE_3_0" in rules
    assert "UNNECESSARY_GET_ACCESS_URL" in rules
    assert "MISSING_XGBOOST_VERSION" in rules
    assert "ENTERPRISE_RESERVATION_REQUIRED" in rules
    assert "FEATURE_TIME_NULL_SEMANTICS" in rules
    assert "ML_METRICS_BOOL_POSITIVE_CLASS" in rules
    assert "FAIL" in bad_res.format_text()

    dict_res = review(clean_sql)
    assert dict_res["ok"] is True

    sql_file = tmp_path / "query.sql"
    sql_file.write_text(clean_sql, encoding="utf-8")
    assert main(["review-sql", str(sql_file)]) == 0
    assert main(["review-sql", str(sql_file), "--json"]) == 0
    assert main(["review-sql", "SELECT AI.PARSE_DOCUMENT('gs://bucket/doc.pdf')"]) == 0
    assert main(["review-sql", "SELECT * FROM AI.PARSE_DOCUMENT(TABLE x)"]) == 1


def test_cli_json_flags_and_install_mcp(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert main(["list", "--json"]) == 0
    assert main(["lookup", "AI.AGG", "--json"]) == 0
    assert main(["search", "TimesFM", "--limit", "2", "--json"]) == 0
    assert main(["triage", "forecast daily demand", "--json"]) == 0

    # Project-scoped install --mcp preserves existing keys
    mcp_file = tmp_path / ".mcp.json"
    mcp_file.write_text(
        json.dumps({"mcpServers": {"other-server": {"command": "other"}}}),
        encoding="utf-8",
    )
    assert (
        main(
            [
                "install",
                "--target",
                "agents",
                "--dest",
                str(tmp_path),
                "--mcp",
            ]
        )
        == 0
    )
    loaded = json.loads(mcp_file.read_text(encoding="utf-8"))
    assert "other-server" in loaded["mcpServers"]
    assert loaded["mcpServers"]["bigquery-data-science"] == {
        "command": "bigquery-data-science",
        "args": ["mcp"],
    }

    # Global install_mcp_config across targets
    fake_home = tmp_path / "fake_home"
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    global_paths = install_mcp_config(target="all", global_install=True)
    assert len(global_paths) == 2
    assert (fake_home / ".claude.json").is_file()
    assert (fake_home / ".gemini" / "settings.json").is_file()


def test_adk_toolset_wrappers() -> None:
    tools = get_bigquery_tools()
    assert len(tools) == 5
    triage_dict = adk_triage("forecast daily store sales")
    assert "Time-Series Forecasting" in str(triage_dict["category"])
    lookup_dict = adk_lookup("AI.AGG")
    assert lookup_dict["found"] is True
    hits = adk_search("TimesFM", skill="bigquery-ai", limit=2)
    assert len(hits) == 2
    wt = adk_get_walkthrough("ai_agg")
    assert wt["found"] is True
    rev = adk_review("SELECT AI.GENERATE('hi', endpoint => 'gemini-3.8-flash')")
    assert rev["ok"] is True


def test_catalog_triage_lookup_and_walkthrough_v0110_functions(
    tmp_path: Path,
) -> None:
    chunk_triage = triage_task("chunk PDF documents with AI.CHUNK_DOCUMENT")
    assert chunk_triage.recommended_skill == "bigquery-ai"
    chunk_text = chunk_triage.format_text()
    assert "AI.CHUNK_DOCUMENT" in chunk_text
    assert "AI.PARSE_DOCUMENT" in chunk_text
    assert "bq-created-layout-parser" in chunk_text

    trans_triage = triage_task("translate multilingual text with translation-llm")
    assert trans_triage.recommended_skill == "bigquery-ai"
    trans_text = trans_triage.format_text()
    assert "AI.TRANSLATE" in trans_text
    assert "ML.TRANSLATE" in trans_text
    assert "status = 'OK'" in trans_text

    gen_triage = triage_task("classify support tickets with AI.CLASSIFY and AI.IF")
    gen_text = gen_triage.format_text()
    assert "AI.COUNT_TOKENS" in gen_text
    assert "optimization_mode" in gen_text
    assert "output_schema" in gen_text

    emb_triage = triage_task("embed documents for RAG with AI.EMBED")
    emb_text = emb_triage.format_text()
    assert "gemini-embedding-2" in emb_text
    assert "embeddinggemma-300m" in emb_text
    assert "AI.CHUNK_DOCUMENT" in emb_text

    tab_triage = triage_task("predict customer churn probability from tabular features")
    assert "2026-11-17" in tab_triage.format_text()
    assert "ML.METRICS" in tab_triage.format_text()

    alias_triage = triage_task("reusable column aliases for AI.GENERATE struct unpacking")
    assert alias_triage.recommended_skill == "bigquery-ai"
    assert "reusable_column_aliases_mode" in alias_triage.format_text()

    for query_symbol, expected_canonical in (
        ("AI.CHUNK_DOCUMENT", "AI.CHUNK_DOCUMENT"),
        ("chunk_document", "AI.CHUNK_DOCUMENT"),
        ("document_chunking", "AI.CHUNK_DOCUMENT"),
        ("aichunk_document", "AI.CHUNK_DOCUMENT"),
        ("AI.PARSE_DOCUMENT", "AI.PARSE_DOCUMENT"),
        ("parse_document", "AI.PARSE_DOCUMENT"),
        ("aiparse_document", "AI.PARSE_DOCUMENT"),
        ("AI.TRANSLATE", "AI.TRANSLATE"),
        ("translate", "AI.TRANSLATE"),
        ("aitranslate", "AI.TRANSLATE"),
        ("translation-llm", "AI.TRANSLATE"),
    ):
        lookup_res = lookup_symbol(query_symbol)
        assert lookup_res.found is True
        assert lookup_res.skill == "bigquery-ai"
        assert lookup_res.prerequisites
        assert lookup_res.gotchas
        assert expected_canonical in lookup_res.format_text()

    gotcha_hits = search_catalog("AI.TRANSLATE", lens_filter="gotchas", limit=5)
    assert gotcha_hits
    assert any("status = 'OK'" in hit.snippet for hit in gotcha_hits)

    custom_skills = tmp_path / "skills"
    syn_dir = custom_skills / "bigquery-ai" / "syntax"
    nar_dir = custom_skills / "bigquery-ai" / "narrative"
    syn_dir.mkdir(parents=True)
    nar_dir.mkdir(parents=True)
    (syn_dir / "aichunk_document.md").write_text(
        "# `AI.CHUNK_DOCUMENT`\n\nChunks documents with `chunk_size => 500`.\n",
        encoding="utf-8",
    )
    (syn_dir / "aitranslate.md").write_text(
        "# `AI.TRANSLATE`\n\nTranslates text with `model => 'nmt'`.\n",
        encoding="utf-8",
    )
    (nar_dir / "ai_chunk_document.md").write_text(
        "# AI.CHUNK_DOCUMENT Walkthrough\n",
        encoding="utf-8",
    )
    (nar_dir / "ai_translate.md").write_text(
        "# AI.TRANSLATE Walkthrough\n",
        encoding="utf-8",
    )
    on_disk_chunk = lookup_symbol("layout_parser", skills_dir=custom_skills)
    assert on_disk_chunk.found is True
    assert on_disk_chunk.syntax_card_path == "bigquery-ai/syntax/aichunk_document.md"
    wt_chunk = get_walkthrough("chunk_document", skills_dir=custom_skills)
    assert wt_chunk["found"] is True
    assert wt_chunk["path"] == "bigquery-ai/narrative/ai_chunk_document.md"
    wt_trans = get_walkthrough("tllm", skills_dir=custom_skills)
    assert wt_trans["found"] is True
    assert wt_trans["path"] == "bigquery-ai/narrative/ai_translate.md"

    for invalid_topic in ("", "   ", "../../README", "```", "pipeline_"):
        invalid_wt = get_walkthrough(invalid_topic)
        assert invalid_wt["found"] is False
        assert invalid_wt["path"] == ""


def test_review_sql_v0110_translate_chunk_document_and_tabfm_rules() -> None:
    clean_chunk = (
        "SELECT chunk_id, content FROM AI.CHUNK_DOCUMENT("
        "'gs://my-bucket/*.pdf', chunk_size => 500) WHERE status = ''"
    )
    res_chunk = review_sql(clean_chunk)
    assert res_chunk.ok is True
    assert res_chunk.findings == []

    clean_trans = (
        "SELECT tr.result FROM ("
        "SELECT AI.TRANSLATE(body, 'ja', model => 'translation-llm', "
        "return_details => TRUE) AS tr FROM docs) WHERE tr.status = 'OK'"
    )
    res_trans = review_sql(clean_trans)
    assert res_trans.ok is True
    assert res_trans.findings == []

    # Mixed queries: zero false positives on status = '' or connection_id =>
    mixed_chunk_trans = (
        "SELECT chunk_id, AI.TRANSLATE(content, 'es', model => 'nmt') AS es_text "
        "FROM AI.CHUNK_DOCUMENT('gs://my-bucket/doc.pdf') WHERE status = ''"
    )
    assert review_sql(mixed_chunk_trans).findings == []

    mixed_gen_trans = (
        "SELECT AI.TRANSLATE(body, 'es'), "
        "AI.GENERATE(body, connection_id => 'us.conn', endpoint => 'gemini-3.8-flash') "
        "FROM docs"
    )
    assert review_sql(mixed_gen_trans).findings == []

    # Adversarial edge cases: error-audit status filter, aliased CTEs, scalar status = '',
    # string literals containing '--', '/*', 'AI.PARSE_DOCUMENT', and options => on CHUNK_DOCUMENT
    assert (
        review_sql(
            "SELECT * FROM AI.CHUNK_DOCUMENT('gs://b/d.pdf') WHERE status IS NULL OR status != ''"
        ).findings
        == []
    )
    assert (
        review_sql("SELECT AI.TRANSLATE(body, 'es') FROM tickets WHERE status = ''").findings == []
    )
    assert (
        review_sql(
            "WITH c AS ("
            "SELECT content FROM AI.CHUNK_DOCUMENT('gs://b/d.pdf') AS ch WHERE ch.status = '') "
            "SELECT AI.TRANSLATE(content, 'es', return_details => TRUE) FROM c"
        ).findings
        == []
    )
    assert (
        review_sql(
            "SELECT gen.result, tr.result FROM ("
            "SELECT AI.GENERATE(p, endpoint => 'gemini-3.8-flash') AS gen, "
            "AI.TRANSLATE(p, 'es', return_details => TRUE) AS tr FROM t) "
            "WHERE gen.status = '' AND tr.status = 'OK'"
        ).findings
        == []
    )
    assert (
        review_sql(
            "SELECT AI.TRANSLATE("
            "'AI.PARSE_DOCUMENT was replaced by AI.CHUNK_DOCUMENT', 'es', model => 'nmt')"
        ).findings
        == []
    )

    comment_in_str = review_sql(
        "SELECT AI.TRANSLATE('Hello -- world ) test', 'es', connection_id => 'us.conn')"
    )
    assert comment_in_str.ok is False
    assert any(f.rule == "AI_TRANSLATE_CONNECTION_ID" for f in comment_in_str.findings)

    wildcard_and_comment = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT('gs://my-bucket/*.pdf') WHERE status = '';\n"
        "SELECT * FROM AI.CHUNK_DOCUMENT('gs://my-bucket/doc.pdf', chunk_size => 5000);\n"
        "/* trailing comment */"
    )
    assert wildcard_and_comment.ok is False
    assert any(f.rule == "AI_CHUNK_DOCUMENT_CHUNK_SIZE" for f in wildcard_and_comment.findings)

    err_options = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT('gs://b/f.pdf', options => JSON '{\"chunk_size\": 500}')"
    )
    assert err_options.ok is False
    assert any(f.rule == "AI_CHUNK_DOCUMENT_OPTIONS_ARG" for f in err_options.findings)

    err_float_size = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT('gs://b/f.pdf', chunk_size => 500.5)"
    )
    assert err_float_size.ok is False
    assert any(f.rule == "AI_CHUNK_DOCUMENT_CHUNK_SIZE" for f in err_float_size.findings)

    warn_trans_null = review_sql(
        "SELECT tr.result FROM ("
        "SELECT AI.TRANSLATE(body, 'es', return_details => TRUE) AS tr FROM t) "
        "WHERE tr.status IS NULL"
    )
    assert any(f.rule == "AI_TRANSLATE_STATUS_OK" for f in warn_trans_null.findings)

    # Negative fixtures
    err_conn = review_sql("SELECT AI.TRANSLATE(body, 'es', connection_id => 'us.conn') FROM docs")
    assert err_conn.ok is False
    assert any(f.rule == "AI_TRANSLATE_CONNECTION_ID" for f in err_conn.findings)

    warn_status = review_sql(
        "SELECT * FROM (SELECT AI.TRANSLATE(body, 'es', return_details => TRUE) "
        "AS tr FROM docs) WHERE tr.status = ''"
    )
    assert any(f.rule == "AI_TRANSLATE_STATUS_OK" for f in warn_status.findings)

    err_size = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT('gs://my-bucket/doc.pdf', chunk_size => 2500)"
    )
    assert err_size.ok is False
    assert any(f.rule == "AI_CHUNK_DOCUMENT_CHUNK_SIZE" for f in err_size.findings)

    warn_chunk_null = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT('gs://my-bucket/doc.pdf') WHERE status IS NULL"
    )
    assert any(f.rule == "AI_CHUNK_DOCUMENT_STATUS_FILTER" for f in warn_chunk_null.findings)

    # 1) Legacy FROM AI.PARSE_DOCUMENT(TABLE ...) or endpoint => triggers LEGACY_PARSE_DOCUMENT_TVF
    legacy_tvf_res = review_sql("SELECT * FROM AI.PARSE_DOCUMENT(TABLE docs)")
    assert legacy_tvf_res.ok is False
    legacy_finding = next(
        f for f in legacy_tvf_res.findings if f.rule == "LEGACY_PARSE_DOCUMENT_TVF"
    )
    assert legacy_finding.severity == "ERROR"
    assert legacy_finding.remediation.index("AI.CHUNK_DOCUMENT") < legacy_finding.remediation.index(
        "ML.PROCESS_DOCUMENT"
    )

    legacy_ep_res = review_sql(
        "SELECT AI.PARSE_DOCUMENT("
        "ref, endpoint => 'projects/p/locations/us/processors/1') FROM docs"
    )
    assert legacy_ep_res.ok is False
    assert any(f.rule == "LEGACY_PARSE_DOCUMENT_TVF" for f in legacy_ep_res.findings)

    # 2) Scalar SELECT AI.PARSE_DOCUMENT('gs://bucket/doc.pdf') passes with 0 errors
    scalar_parse_res = review_sql("SELECT AI.PARSE_DOCUMENT('gs://bucket/doc.pdf')")
    assert scalar_parse_res.ok is True
    assert scalar_parse_res.error_count == 0
    assert scalar_parse_res.findings == []

    # 3) Chaining AI.PARSE_DOCUMENT into AI.CHUNK_DOCUMENT without 'raw-docai'
    warn_parse_chunk = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT(("
        "SELECT AI.PARSE_DOCUMENT(ref) AS parsed_document FROM docs))"
    )
    assert warn_parse_chunk.ok is True
    assert warn_parse_chunk.error_count == 0
    assert any(
        f.rule == "PARSE_DOCUMENT_CHUNK_SCHEMA" and f.severity == "WARNING"
        for f in warn_parse_chunk.findings
    )

    clean_parse_chunk = review_sql(
        "SELECT * FROM AI.CHUNK_DOCUMENT(("
        'SELECT AI.PARSE_DOCUMENT(ref, options => JSON \'{"schema": "raw-docai"}\') '
        "AS parsed_document FROM docs)) WHERE status = ''"
    )
    assert clean_parse_chunk.ok is True
    assert clean_parse_chunk.findings == []

    # 4) gemini-4-hydrogen and gemini-4-carbon with thinking_budget or thinking_level: "XHIGH"
    g4_hydrogen_budget = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-hydrogen', "
        'model_params => JSON \'{"generation_config": '
        '{"thinking_config": {"thinking_budget": 1024}}}\')'
    )
    assert g4_hydrogen_budget.ok is True
    assert any(f.rule == "GEMINI_4_THINKING_BUDGET" for f in g4_hydrogen_budget.findings)

    g4_carbon_xhigh = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-carbon', "
        'model_params => JSON \'{"generation_config": '
        '{"thinking_config": {"thinking_level": "XHIGH"}}}\')'
    )
    assert g4_carbon_xhigh.ok is True
    assert any(f.rule == "GEMINI_4_THINKING_BUDGET" for f in g4_carbon_xhigh.findings)

    g4_argon_clean = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-argon', "
        'model_params => JSON \'{"generation_config": '
        '{"thinking_config": {"thinking_level": "HIGH"}}}\')'
    )
    assert g4_argon_clean.ok is True
    assert g4_argon_clean.findings == []

    deprecated_ep = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-3.1-flash-lite-preview')"
    )
    assert deprecated_ep.ok is False
    ep_finding = next(f for f in deprecated_ep.findings if f.rule == "DEPRECATED_MODEL_ENDPOINT")
    assert "gemini-3.1-flash-lite" in ep_finding.remediation
    assert "gemini-3.8-flash" in ep_finding.remediation

    unlisted_ep = review_sql("SELECT AI.GENERATE('hi', endpoint => 'gemini-1.5-pro-002')")
    assert unlisted_ep.ok is False
    unlisted_finding = next(
        f for f in unlisted_ep.findings if f.rule == "DEPRECATED_MODEL_ENDPOINT"
    )
    assert "gemini-3.8-flash" in unlisted_finding.remediation
    assert "gemini-4-argon" in unlisted_finding.remediation
    assert "gemini-embedding-2" in unlisted_finding.remediation

    unpinned_gen = review_sql("SELECT AI.GENERATE('hi')")
    unpinned_finding = next(f for f in unpinned_gen.findings if f.rule == "UNPINNED_AI_ENDPOINT")
    assert "gemini-3.8-flash" in unpinned_finding.remediation
    assert "gemini-4-argon" in unpinned_finding.remediation

    # gemini-embedding-2 rejects task_type and title (inline and via CREATE MODEL handle)
    emb2_task_type = review_sql(
        "SELECT AI.EMBED(body, connection_id => 'us.conn', "
        "endpoint => 'gemini-embedding-2', task_type => 'RETRIEVAL_DOCUMENT') FROM docs"
    )
    assert emb2_task_type.ok is True
    assert emb2_task_type.error_count == 0
    assert emb2_task_type.warning_count == 1
    assert emb2_task_type.findings[0].code == "GEMINI_EMBEDDING_2_UNSUPPORTED_ARGS"

    emb2_title = review_sql(
        "SELECT AI.EMBED(body, connection_id => 'us.conn', "
        "endpoint => 'gemini-embedding-2', title => 'Doc 1') FROM docs"
    )
    assert any(f.rule == "GEMINI_EMBEDDING_2_UNSUPPORTED_ARGS" for f in emb2_title.findings)

    emb2_handle_struct = review_sql(
        "CREATE OR REPLACE MODEL `p.d.emb_m` REMOTE WITH CONNECTION `p.us.c` "
        "OPTIONS (endpoint = 'gemini-embedding-2');\n"
        "SELECT * FROM AI.GENERATE_EMBEDDING(MODEL `p.d.emb_m`, TABLE docs, "
        "STRUCT('RETRIEVAL_DOCUMENT' AS task_type));"
    )
    assert any(f.rule == "GEMINI_EMBEDDING_2_UNSUPPORTED_ARGS" for f in emb2_handle_struct.findings)

    # Multi-statement script where stmt 1 uses gemini-embedding-2 cleanly and stmt 2 uses
    # task_type with gemini-embedding-001 (plus selecting column 'title') is clean
    emb2_multi_clean = review_sql(
        "SELECT title, AI.EMBED(body, connection_id => 'us.conn', "
        "endpoint => 'gemini-embedding-2', "
        "model_params => JSON '{\"outputDimensionality\": 768}') FROM docs;\n"
        "SELECT AI.EMBED(body, connection_id => 'us.conn', "
        "endpoint => 'gemini-embedding-001', task_type => 'RETRIEVAL_DOCUMENT', "
        "title => 'Doc Title') FROM docs;"
    )
    assert emb2_multi_clean.findings == []

    for fn_expr in (
        "SELECT * FROM AI.CHUNK_DOCUMENT(OBJ.GET_ACCESS_URL(ref, 'r'))",
        "SELECT AI.SIMILARITY(OBJ.GET_ACCESS_URL(ref, 'r'), 'shoe') FROM docs",
        "SELECT AI.AGG(OBJ.GET_ACCESS_URL(ref, 'r'), 'Summarize') FROM docs",
    ):
        url_res = review_sql(fn_expr)
        assert any(f.rule == "UNNECESSARY_GET_ACCESS_URL" for f in url_res.findings)

    predict_res = review_sql(
        "SELECT * FROM AI.PREDICT(TABLE train_t, TABLE pred_t, label_col => 'y')"
    )
    assert predict_res.ok is True
    predict_info = next(
        f for f in predict_res.findings if f.rule == "AI_PREDICT_RESERVATION_REMINDER"
    )
    assert "2026-11-17" in predict_info.message


def test_live_skills_v0110_chunk_translate_and_newly_ga_functions() -> None:
    for sym, card_rel, nar_slug in (
        ("AI.CHUNK_DOCUMENT", "bigquery-ai/syntax/aichunk_document.md", "ai_chunk_document"),
        ("AI.TRANSLATE", "bigquery-ai/syntax/aitranslate.md", "ai_translate"),
    ):
        res = lookup_symbol(sym)
        assert res.found is True
        assert res.skill == "bigquery-ai"
        assert res.syntax_card_path == card_rel
        assert f"bigquery-ai/narrative/{nar_slug}.md" in res.related_narratives
        assert res.prerequisites, f"Missing prerequisites row for {sym}"
        assert str(res.prerequisites[0].get("Status", "")).startswith("GA")

        wt = get_walkthrough(nar_slug)
        assert wt["found"] is True
        assert wt["skill"] == "bigquery-ai"
        assert sym in wt["content"]

    rag_wt = get_walkthrough("document_rag")
    assert rag_wt["found"] is True
    assert "AI.CHUNK_DOCUMENT" in rag_wt["content"]

    newly_ga = (
        "AI.COUNT_TOKENS",
        "AI.IF",
        "AI.SCORE",
        "AI.CLASSIFY",
        "AI.EMBED",
        "AI.SIMILARITY",
    )
    for sym in newly_ga:
        info = lookup_symbol(sym)
        assert info.found is True
        assert info.skill == "bigquery-ai"
        assert info.syntax_card_path is not None
        assert info.prerequisites, f"Missing namespace-matrix row for {sym}"
        status_val = str(info.prerequisites[0].get("Status", ""))
        assert status_val.startswith("GA"), f"Expected GA status for {sym}, got {status_val!r}"
        assert status_val != "Preview"

    for sym, subfeature in (
        ("AI.IF", "optimization_mode"),
        ("AI.CLASSIFY", "optimization_mode"),
        ("AI.EMBED", "embeddinggemma-300m"),
        ("AI.SIMILARITY", "embeddinggemma-300m"),
    ):
        info = lookup_symbol(sym)
        combined = (info.syntax_content or "") + "\n" + "\n".join(info.gotchas)
        assert subfeature in combined

    ga_sql = """
    SELECT
      AI.COUNT_TOKENS('hello world', endpoint => 'gemini-3.8-flash') AS tok,
      AI.IF(('Is positive?', review), connection_id => 'us.conn') AS is_pos,
      AI.SCORE(('Rate clarity 1-5', review), connection_id => 'us.conn') AS clarity,
      AI.CLASSIFY(review, categories => ['billing', 'tech'], connection_id => 'us.conn') AS cat,
      AI.EMBED(
        content => review, connection_id => 'us.conn', endpoint => 'gemini-embedding-2'
      ) AS emb,
      AI.SIMILARITY(
        content1 => 'a', content2 => 'b',
        connection_id => 'us.conn', endpoint => 'gemini-embedding-2'
      ) AS sim
    FROM my_dataset.reviews;
    """
    rev = review_sql(ga_sql)
    assert rev.ok is True
    assert set(rev.detected_symbols) >= set(newly_ga)

    agg_sql = """
    SELECT AI.AGG(
      review,
      'Summarize the main themes and overall sentiment.',
      connection_id => 'us.conn',
      output_schema => 'themes ARRAY<STRING>, sentiment STRING'
    ) AS summary
    FROM my_dataset.reviews;
    """
    agg_rev = review_sql(agg_sql)
    assert agg_rev.ok is True
    assert "AI.AGG" in agg_rev.detected_symbols


def test_v0140_ai_rank_embeddinggemma2_neon_ai_index_and_finops_triage() -> None:
    # 1. Lookup AI.RANK & aliases + enterprise_search_rerank walkthrough + governance MCP resource
    for sym in ("AI.RANK", "ai_rank", "rerank", "semantic_ranker"):
        res = lookup_symbol(sym)
        assert res.found is True
        assert res.skill == "bigquery-ai"
        assert res.syntax_card_path == "bigquery-ai/syntax/airank.md"
        assert res.prerequisites
        assert str(res.prerequisites[0].get("Status", "")).startswith("GA")

    esr_wt = get_walkthrough("enterprise_search")
    assert esr_wt["found"] is True
    assert esr_wt["path"] == "bigquery-ai/narrative/enterprise_search_rerank.md"

    gov_resp = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 910,
            "method": "resources/read",
            "params": {"uri": "bqds://reference/bigquery-mlops/governance-iam-and-finops"},
        }
    )
    assert gov_resp is not None
    gov_text = gov_resp["result"]["contents"][0]["text"]  # type: ignore[index]
    assert "gen_ai_stats" in gov_text
    assert "bigquery.connections.use" in gov_text

    # 2. FinOps / IAM / Governance triage routing -> bigquery-mlops
    for query_text in (
        "audit gen_ai_stats thoughts_token_count and daily GenAI token quotas",
        "least-privilege IAM isolation and Authorized View boundary for connections",
        "enforce disable_on_demand_billing and Custom Org Policies for BQML",
    ):
        tri = triage_task(query_text)
        assert tri.recommended_skill == "bigquery-mlops"
        assert "bigquery-mlops" in tri.recommended_skills
        assert "governance-iam-and-finops.md" in tri.format_text()

    rank_tri = triage_task("rerank search candidates with AI.RANK and CREATE AI INDEX")
    assert rank_tri.recommended_skill == "bigquery-ai"
    assert "AI.RANK" in rank_tri.format_text()

    # 3. gemini-4-neon thinking_budget / XHIGH caught by GEMINI_4_THINKING_BUDGET
    neon_bad = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-neon', "
        'model_params => JSON \'{"generation_config": '
        '{"thinking_config": {"thinking_budget": 512}}}\')'
    )
    assert neon_bad.ok is True
    assert any(f.rule == "GEMINI_4_THINKING_BUDGET" for f in neon_bad.findings)

    neon_xhigh = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-neon', "
        'model_params => JSON \'{"generation_config": '
        '{"thinking_config": {"thinking_level": "XHIGH"}}}\')'
    )
    assert any(f.rule == "GEMINI_4_THINKING_BUDGET" for f in neon_xhigh.findings)

    neon_clean = review_sql(
        "SELECT AI.GENERATE('hi', endpoint => 'gemini-4-neon', "
        'model_params => JSON \'{"generation_config": '
        '{"thinking_config": {"thinking_level": "HIGH"}}}\')'
    )
    assert neon_clean.ok is True
    assert neon_clean.findings == []

    # 4. EMBEDDINGGEMMA_2_TASK_TYPE warning (and clean without task_type)
    gemma2_bad = review_sql(
        "SELECT AI.EMBED(body, model => 'embeddinggemma-2', "
        "task_type => 'RETRIEVAL_DOCUMENT') FROM docs"
    )
    assert gemma2_bad.ok is True
    assert any(
        f.rule == "EMBEDDINGGEMMA_2_TASK_TYPE" and f.severity == "WARNING"
        for f in gemma2_bad.findings
    )
    gemma2_clean = review_sql("SELECT AI.EMBED(body, model => 'embeddinggemma-2') FROM docs")
    assert gemma2_clean.ok is True
    assert gemma2_clean.findings == []

    # 5. AI.RANK rules: INFO prereq, ERROR on connection_id, WARNING on AS rank/score
    rank_clean = review_sql(
        "SELECT rank, score, title FROM AI.RANK("
        "(SELECT ROW_NUMBER() OVER (ORDER BY d) AS vector_rank, title, body FROM t), "
        "'body', 'inflation outlook', top_n => 5)"
    )
    assert rank_clean.ok is True
    assert [f.rule for f in rank_clean.findings] == ["AI_RANK_PREREQ"]
    assert rank_clean.findings[0].severity == "INFO"

    rank_conn_err = review_sql(
        "SELECT * FROM AI.RANK(TABLE t, 'body', 'query', connection_id => 'p.us.c')"
    )
    assert rank_conn_err.ok is False
    assert any(
        f.rule == "AI_RANK_CONNECTION_ID" and f.severity == "ERROR" for f in rank_conn_err.findings
    )

    rank_reserved = review_sql(
        "SELECT * FROM AI.RANK("
        "(SELECT ROW_NUMBER() OVER (ORDER BY d) AS rank, body FROM t), "
        "'body', 'query', top_n => 5)"
    )
    assert rank_reserved.ok is True
    assert any(
        f.rule == "AI_RANK_RESERVED_COLUMN" and f.severity == "WARNING"
        for f in rank_reserved.findings
    )

    search_rerank = review_sql(
        "SELECT base.title, rerank_score FROM AI.SEARCH(TABLE d.t, 'body', 'q', rerank => TRUE)"
    )
    assert search_rerank.ok is True
    assert any(f.rule == "AI_RANK_PREREQ" for f in search_rerank.findings)

    # 6. AI_INDEX_MUTUAL_EXCLUSIVITY (same table conflicts vs distinct tables clean)
    conflict_vec = review_sql(
        "CREATE AI INDEX idx_ai ON `p.d.articles` (AUTO COLUMNS);\n"
        "CREATE VECTOR INDEX idx_vec ON `p.d.articles`(emb) OPTIONS(index_type='IVF');"
    )
    assert conflict_vec.ok is True
    assert any(
        f.rule == "AI_INDEX_MUTUAL_EXCLUSIVITY" and f.severity == "WARNING"
        for f in conflict_vec.findings
    )

    conflict_auto = review_sql(
        "CREATE OR REPLACE TABLE `p.d.kb` ("
        "body STRING, emb STRUCT<result ARRAY<FLOAT64>, status STRING> "
        "GENERATED ALWAYS AS (AI.EMBED(body, model => 'embeddinggemma-300m')) STORED);\n"
        "CREATE AI INDEX idx_ai ON `p.d.kb` (AUTO COLUMNS);"
    )
    assert any(f.rule == "AI_INDEX_MUTUAL_EXCLUSIVITY" for f in conflict_auto.findings)

    distinct_tables = review_sql(
        "CREATE OR REPLACE TABLE `p.d.kb_auto` ("
        "body STRING, emb STRUCT<result ARRAY<FLOAT64>, status STRING> "
        "GENERATED ALWAYS AS (AI.EMBED(body, model => 'embeddinggemma-300m')) STORED);\n"
        "CREATE AI INDEX idx_ai ON `p.d.kb_ai_index` (AUTO COLUMNS);"
    )
    assert not any(f.rule == "AI_INDEX_MUTUAL_EXCLUSIVITY" for f in distinct_tables.findings)


def test_review_sql_tabfm_model_and_n_ensembles_guardrails() -> None:
    valid_predict_queries = (
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 1)",
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 32)",
        "SELECT * FROM AI.PREDICT(TABLE train_t, TABLE pred_t, label_col => 'y', n_ensembles => 8)",
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.0')",
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.0');\n"
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 8);",
    )
    for query_text in valid_predict_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is True, f"Unexpected errors for {query_text}: {review_result}"
        assert review_result.error_count == 0

    valid_evaluate_queries = (
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 1)",
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 32)",
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.0')",
    )
    for query_text in valid_evaluate_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is True
        assert review_result.error_count == 0
        assert review_result.findings == []

    tabfm_1_0_predict = review_sql(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.0', n_ensembles => 4)"
    )
    assert tabfm_1_0_predict.ok is False
    tabfm_1_0_finding = next(
        finding for finding in tabfm_1_0_predict.findings if finding.rule == "TABFM_1_0_ENSEMBLES"
    )
    assert tabfm_1_0_finding.severity == "ERROR"
    assert "Ensemble is not supported for model TabFM 1.0." in tabfm_1_0_finding.message

    tabfm_1_0_evaluate = review_sql(
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', n_ensembles => 1, model => 'TabFM 1.0')"
    )
    assert tabfm_1_0_evaluate.ok is False
    assert any(
        finding.rule == "TABFM_1_0_ENSEMBLES" and finding.severity == "ERROR"
        for finding in tabfm_1_0_evaluate.findings
    )

    out_of_range_queries = (
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 0)",
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => -1)",
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 33)",
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1', n_ensembles => 64)",
    )
    for query_text in out_of_range_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is False
        assert any(
            finding.rule == "TABFM_ENSEMBLES_RANGE" and finding.severity == "ERROR"
            for finding in review_result.findings
        )

    both_invalid = review_sql(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.0', n_ensembles => 0)"
    )
    assert both_invalid.ok is False
    both_rules = {finding.rule for finding in both_invalid.findings if finding.severity == "ERROR"}
    assert {"TABFM_1_0_ENSEMBLES", "TABFM_ENSEMBLES_RANGE"} <= both_rules

    bogus_tabfm = review_sql(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 9.9')"
    )
    assert bogus_tabfm.ok is False
    assert any(
        finding.rule == "DEPRECATED_MODEL_ENDPOINT" and finding.severity == "ERROR"
        for finding in bogus_tabfm.findings
    )


def test_review_sql_tabfm_double_billing_unpinned_model_and_auto_class_weights() -> None:
    # 1. TABFM_DOUBLE_BILLING (WARNING): AI.PREDICT + tabular AI.EVALUATE in one script
    double_billed = review_sql(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1');\n"
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1');"
    )
    assert double_billed.ok is True
    assert double_billed.error_count == 0
    double_findings = [f for f in double_billed.findings if f.rule == "TABFM_DOUBLE_BILLING"]
    assert len(double_findings) == 1
    assert double_findings[0].severity == "WARNING"
    assert "ML.METRICS" in double_findings[0].remediation
    assert not any(f.rule == "TABFM_UNPINNED_MODEL" for f in double_billed.findings)

    # Single-function scripts must NOT trigger TABFM_DOUBLE_BILLING
    predict_only = review_sql(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1')"
    )
    assert not any(f.rule == "TABFM_DOUBLE_BILLING" for f in predict_only.findings)
    assert not any(f.rule == "TABFM_UNPINNED_MODEL" for f in predict_only.findings)

    eval_only = review_sql(
        "SELECT * FROM AI.EVALUATE("
        "TABLE train_t, TABLE test_t, label_col => 'y', model => 'TabFM 1.1')"
    )
    assert eval_only.findings == []

    # TimesFM forecasting AI.EVALUATE alongside AI.PREDICT must NOT trigger
    # TABFM_DOUBLE_BILLING or TABFM_UNPINNED_MODEL
    timesfm_plus_tabfm_queries = (
        (
            "SELECT * FROM AI.PREDICT("
            "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1');\n"
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist_t, TABLE act_t, data_col => 'sales', timestamp_col => 'dt');"
        ),
        (
            "SELECT * FROM AI.PREDICT("
            "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1');\n"
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist_t, TABLE act_t, horizon => 14, id_cols => ['store_id']);"
        ),
        (
            "SELECT * FROM AI.PREDICT("
            "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1');\n"
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist_t, TABLE act_t, model => 'TimesFM 2.5', context_window => 512);"
        ),
    )
    for mixed_query in timesfm_plus_tabfm_queries:
        mixed_res = review_sql(mixed_query)
        assert mixed_res.ok is True
        mixed_rules = {f.rule for f in mixed_res.findings}
        assert "TABFM_DOUBLE_BILLING" not in mixed_rules, mixed_query
        assert "TABFM_UNPINNED_MODEL" not in mixed_rules, mixed_query

    # Commented-out AI.EVALUATE alongside AI.PREDICT must NOT trigger TABFM_DOUBLE_BILLING
    commented_eval = review_sql(
        "-- SELECT * FROM AI.EVALUATE(TABLE train_t, TABLE test_t, label_col => 'y');\n"
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.1');"
    )
    assert not any(f.rule == "TABFM_DOUBLE_BILLING" for f in commented_eval.findings)

    # 2. TABFM_UNPINNED_MODEL (INFO): AI.PREDICT or tabular AI.EVALUATE omitting model =>
    unpinned_predict = review_sql(
        "SELECT * FROM AI.PREDICT(TABLE train_t, TABLE pred_t, label_col => 'y')"
    )
    assert unpinned_predict.ok is True
    unpinned_predict_finding = next(
        f for f in unpinned_predict.findings if f.rule == "TABFM_UNPINNED_MODEL"
    )
    assert unpinned_predict_finding.severity == "INFO"
    assert "TabFM 1.1" in unpinned_predict_finding.remediation

    unpinned_tabfm_eval = review_sql(
        "SELECT * FROM AI.EVALUATE(TABLE train_t, TABLE test_t, label_col => 'y')"
    )
    assert unpinned_tabfm_eval.ok is True
    unpinned_eval_finding = next(
        f for f in unpinned_tabfm_eval.findings if f.rule == "TABFM_UNPINNED_MODEL"
    )
    assert unpinned_eval_finding.severity == "INFO"
    assert "TabFM 1.1" in unpinned_eval_finding.remediation

    # Nested subquery column named `model` must not suppress TABFM_UNPINNED_MODEL
    nested_col_unpinned = review_sql(
        "SELECT * FROM AI.PREDICT("
        "(SELECT model, x, y FROM train_t), TABLE pred_t, label_col => 'y')"
    )
    assert any(
        f.rule == "TABFM_UNPINNED_MODEL" and f.severity == "INFO"
        for f in nested_col_unpinned.findings
    )

    # Explicit TabFM 1.0 or TabFM 1.1 pin suppresses TABFM_UNPINNED_MODEL
    pinned_1_0 = review_sql(
        "SELECT * FROM AI.PREDICT("
        "TABLE train_t, TABLE pred_t, label_col => 'y', model => 'TabFM 1.0')"
    )
    assert not any(f.rule == "TABFM_UNPINNED_MODEL" for f in pinned_1_0.findings)

    # Standalone TimesFM AI.EVALUATE without model => must NOT trigger TABFM_UNPINNED_MODEL
    timesfm_unpinned_eval = review_sql(
        "SELECT * FROM AI.EVALUATE("
        "TABLE hist_t, TABLE act_t, data_col => 'sales', timestamp_col => 'dt', horizon => 30)"
    )
    assert timesfm_unpinned_eval.ok is True
    assert not any(f.rule == "TABFM_UNPINNED_MODEL" for f in timesfm_unpinned_eval.findings)

    # 3. AUTO_CLASS_WEIGHTS_CALIBRATION (INFO): CREATE MODEL with auto_class_weights = TRUE
    acw_positive_queries = (
        (
            "CREATE OR REPLACE MODEL `my_ds.fraud_bst`\n"
            "OPTIONS(\n"
            "  model_type = 'BOOSTED_TREE_CLASSIFIER',\n"
            "  xgboost_version = '2.1',\n"
            "  auto_class_weights = TRUE\n"
            ") AS SELECT * FROM `my_ds.train`"
        ),
        (
            "CREATE MODEL IF NOT EXISTS `my_ds.fraud_lr`\n"
            "OPTIONS (model_type='LOGISTIC_REG', AUTO_CLASS_WEIGHTS=true)\n"
            "AS SELECT * FROM `my_ds.train`"
        ),
        (
            "CREATE TEMP MODEL tmp_clf\n"
            "OPTIONS(\n"
            "  model_type = 'LOGISTIC_REG',\n"
            "  auto_class_weights\n  =\n  TrUe\n"
            ") AS SELECT * FROM `my_ds.train`"
        ),
    )
    for acw_sql in acw_positive_queries:
        acw_res = review_sql(acw_sql)
        assert acw_res.ok is True
        acw_findings = [f for f in acw_res.findings if f.rule == "AUTO_CLASS_WEIGHTS_CALIBRATION"]
        assert len(acw_findings) == 1, acw_sql
        assert acw_findings[0].severity == "INFO"
        assert "50/50" in acw_findings[0].message
        assert "Brier" in acw_findings[0].message
        assert "log_loss" in acw_findings[0].message
        assert "logit(p_adj)" in acw_findings[0].remediation
        assert "Platt" in acw_findings[0].remediation

    # Multiple CREATE MODEL statements emit AUTO_CLASS_WEIGHTS_CALIBRATION once
    multi_acw = review_sql(
        "CREATE OR REPLACE MODEL m1 OPTIONS(model_type = 'LOGISTIC_REG', "
        "auto_class_weights = TRUE) AS SELECT * FROM t;\n"
        "CREATE OR REPLACE MODEL m2 OPTIONS(model_type = 'BOOSTED_TREE_CLASSIFIER', "
        "xgboost_version = '2.1', auto_class_weights = TRUE) AS SELECT * FROM t;"
    )
    assert sum(1 for f in multi_acw.findings if f.rule == "AUTO_CLASS_WEIGHTS_CALIBRATION") == 1

    # Negative / exclusion cases for AUTO_CLASS_WEIGHTS_CALIBRATION
    acw_negative_queries = (
        (
            "CREATE OR REPLACE MODEL `my_ds.fraud_bst`\n"
            "OPTIONS(\n"
            "  model_type = 'BOOSTED_TREE_CLASSIFIER',\n"
            "  xgboost_version = '2.1',\n"
            "  auto_class_weights = FALSE\n"
            ") AS SELECT * FROM `my_ds.train`"
        ),
        (
            "-- auto_class_weights = TRUE\n"
            "CREATE OR REPLACE MODEL `my_ds.fraud_lr`\n"
            "OPTIONS(model_type = 'LOGISTIC_REG') AS SELECT * FROM `my_ds.train`"
        ),
        (
            "SELECT 'auto_class_weights = TRUE' AS note "
            "FROM `my_ds.cfg` WHERE auto_class_weights = TRUE"
        ),
    )
    for clean_acw_sql in acw_negative_queries:
        clean_acw_res = review_sql(clean_acw_sql)
        assert not any(
            f.rule == "AUTO_CLASS_WEIGHTS_CALIBRATION" for f in clean_acw_res.findings
        ), clean_acw_sql


def test_rare_event_fraud_triage_and_walkthrough_aliases(tmp_path: Path) -> None:
    general_fraud = triage_task("detect rare-event credit card fraud with extreme class imbalance")
    assert "Rare-Event Fraud" in general_fraud.category
    assert general_fraud.recommended_skill == "bigquery-data-science"
    assert set(general_fraud.recommended_skills) >= {
        "bigquery-data-science",
        "bigquery-ai",
        "bigquery-ml",
        "bigquery-mlops",
    }
    general_text = general_fraud.format_text()
    for expected_token in (
        "rare_fraud_detection",
        "anomaly_fraud_detection",
        "two_stage_fraud_cascade",
        "AI.PREDICT",
        "AI.EVALUATE",
        "BOOSTED_TREE_CLASSIFIER",
        "ML.METRICS",
        "logit(p_adj)",
    ):
        assert expected_token in general_text

    cascade_triage = triage_task(
        "two-stage fraud cascade for scoring 10 million rows with grey-zone re-ranking"
    )
    assert "Rare-Event Fraud" in cascade_triage.category
    assert cascade_triage.recommended_skill == "bigquery-data-science"
    assert set(cascade_triage.recommended_skills) >= {
        "bigquery-data-science",
        "bigquery-ml",
        "bigquery-ai",
        "bigquery-mlops",
    }
    cascade_text = cascade_triage.format_text()
    assert "two_stage_fraud_cascade" in cascade_text
    assert "rare_fraud_detection" in cascade_text
    assert "anomaly_fraud_detection" in cascade_text

    cascade_tabfm_scale = triage_task("two-stage cascade to cut TabFM token cost at scale")
    assert "Rare-Event Fraud" in cascade_tabfm_scale.category
    assert cascade_tabfm_scale.recommended_skill == "bigquery-data-science"
    assert "two_stage_fraud_cascade" in cascade_tabfm_scale.format_text()

    acw_cal_triage = triage_task(
        "auto_class_weights calibration for imbalanced BOOSTED_TREE_CLASSIFIER"
    )
    assert "Rare-Event Fraud" in acw_cal_triage.category
    assert acw_cal_triage.recommended_skill == "bigquery-ml"
    assert "auto_class_weights = TRUE" in acw_cal_triage.format_text()

    # Non-fraud two-stage retrieval/reranking must stay in Embeddings, Vector Search
    retrieval_rerank = triage_task(
        "two-stage retrieval and reranking with VECTOR_SEARCH and AI.RANK"
    )
    assert "Embeddings, Vector Search" in retrieval_rerank.category

    ai_prior_shift = triage_task(
        "recalibrate AI.PREDICT probabilities under Bayes prior-odds shift for rare fraud"
    )
    assert "Rare-Event Fraud" in ai_prior_shift.category
    assert ai_prior_shift.recommended_skill == "bigquery-ai"
    assert set(ai_prior_shift.recommended_skills) >= {"bigquery-ai", "bigquery-ml"}

    ml_fraud = triage_task(
        "compare PCA ML.DETECT_ANOMALIES and BOOSTED_TREE_CLASSIFIER for imbalanced fraud"
    )
    assert "Rare-Event Fraud" in ml_fraud.category
    assert ml_fraud.recommended_skill == "bigquery-ml"
    assert set(ml_fraud.recommended_skills) >= {"bigquery-ml", "bigquery-ai"}

    head_to_head = triage_task(
        "compare TabFM AI.PREDICT vs BOOSTED_TREE_CLASSIFIER for rare-event fraud "
        "with ML.METRICS under concept drift"
    )
    assert "Rare-Event Fraud" in head_to_head.category
    assert head_to_head.recommended_skill == "bigquery-data-science"

    claims_fraud = triage_task("log-odds prior shift recalibration for insurance claims fraud")
    assert "Rare-Event Fraud" in claims_fraud.category
    claims_media = triage_task("claims adjustment for auto insurance damage images")
    assert "Unstructured Media" in claims_media.category

    custom_skills = tmp_path / "skills"
    ai_narrative_dir = custom_skills / "bigquery-ai" / "narrative"
    ml_narrative_dir = custom_skills / "bigquery-ml" / "narrative"
    ai_narrative_dir.mkdir(parents=True)
    ml_narrative_dir.mkdir(parents=True)
    (ai_narrative_dir / "rare_fraud_detection.md").write_text(
        "# Rare-Event Fraud Detection\n\n"
        "Stratified context with `AI.PREDICT`, `AI.EVALUATE`, and Bayes "
        "prior-odds recalibration.\n",
        encoding="utf-8",
    )
    (ml_narrative_dir / "anomaly_fraud_detection.md").write_text(
        "# Anomaly / Fraud Detection\n\n"
        "`PCA`, `AUTOENCODER`, `ML.DETECT_ANOMALIES`, and `BOOSTED_TREE_CLASSIFIER` "
        "with `auto_class_weights = TRUE` calibration.\n",
        encoding="utf-8",
    )
    (ml_narrative_dir / "two_stage_fraud_cascade.md").write_text(
        "# Two-Stage Rare-Event Fraud Cascade\n\n"
        "Stage-1 `BOOSTED_TREE_CLASSIFIER` filter + Stage-2 `AI.PREDICT` "
        "`TabFM 1.1` grey-zone re-ranker evaluated with `ML.METRICS`.\n",
        encoding="utf-8",
    )

    for alias in (
        "rare_fraud_detection",
        "rare_fraud",
        "rare_event_fraud",
        "prior_shift",
        "prior_odds",
        "bayes_recalibration",
        "class_imbalance",
    ):
        walkthrough = get_walkthrough(alias, skills_dir=custom_skills)
        assert walkthrough["found"] is True, f"Expected alias {alias} to resolve"
        assert walkthrough["path"] == "bigquery-ai/narrative/rare_fraud_detection.md"

    for ml_alias in ("anomaly_fraud", "auto_class_weights_calibration"):
        ml_walkthrough = get_walkthrough(ml_alias, skills_dir=custom_skills)
        assert ml_walkthrough["found"] is True, f"Expected alias {ml_alias} to resolve"
        assert ml_walkthrough["path"] == "bigquery-ml/narrative/anomaly_fraud_detection.md"

    for cascade_alias in (
        "two_stage_fraud_cascade",
        "two_stage_cascade",
        "fraud_cascade",
        "rare_event_cascade",
    ):
        cascade_walkthrough = get_walkthrough(cascade_alias, skills_dir=custom_skills)
        assert cascade_walkthrough["found"] is True, f"Expected alias {cascade_alias} to resolve"
        assert cascade_walkthrough["path"] == "bigquery-ml/narrative/two_stage_fraud_cascade.md"

    search_hits = search_catalog(
        "prior-odds recalibration Bayes AI.PREDICT",
        skill_filter="bigquery-ai",
        lens_filter="narrative",
        limit=5,
        skills_dir=custom_skills,
    )
    assert any(
        hit.file_path == "bigquery-ai/narrative/rare_fraud_detection.md" for hit in search_hits
    )


def test_live_rare_fraud_detection_walkthrough_and_search() -> None:
    for topic in ("rare_fraud_detection", "rare_fraud", "prior_shift", "prior_odds"):
        walkthrough = get_walkthrough(topic)
        assert walkthrough["found"] is True, f"Expected live walkthrough for {topic}"
        assert walkthrough["skill"] == "bigquery-ai"
        assert walkthrough["path"] == "bigquery-ai/narrative/rare_fraud_detection.md"
        content = str(walkthrough["content"])
        assert "AI.PREDICT" in content
        assert "AI.EVALUATE" in content

    ml_walkthrough = get_walkthrough("anomaly_fraud")
    assert ml_walkthrough["found"] is True
    assert ml_walkthrough["skill"] == "bigquery-ml"
    assert ml_walkthrough["path"] == "bigquery-ml/narrative/anomaly_fraud_detection.md"

    search_hits = search_catalog(
        "rare fraud Bayes AI.PREDICT",
        skill_filter="bigquery-ai",
        lens_filter="narrative",
        limit=5,
    )
    assert any(
        hit.file_path == "bigquery-ai/narrative/rare_fraud_detection.md" for hit in search_hits
    )


def test_live_two_stage_fraud_cascade_walkthrough_and_search() -> None:
    for topic in (
        "two_stage_fraud_cascade",
        "two_stage_cascade",
        "fraud_cascade",
        "rare_event_cascade",
    ):
        walkthrough = get_walkthrough(topic)
        assert walkthrough["found"] is True, f"Expected live walkthrough for {topic}"
        assert walkthrough["skill"] == "bigquery-ml"
        assert walkthrough["path"] == "bigquery-ml/narrative/two_stage_fraud_cascade.md"
        content = str(walkthrough["content"])
        assert "BOOSTED_TREE_CLASSIFIER" in content
        assert "AI.PREDICT" in content
        assert "ML.METRICS" in content

    cal_walkthrough = get_walkthrough("auto_class_weights_calibration")
    assert cal_walkthrough["found"] is True
    assert cal_walkthrough["skill"] == "bigquery-ml"
    assert cal_walkthrough["path"] == "bigquery-ml/narrative/anomaly_fraud_detection.md"

    search_hits = search_catalog(
        "two-stage fraud cascade BOOSTED_TREE_CLASSIFIER AI.PREDICT",
        skill_filter="bigquery-ml",
        lens_filter="narrative",
        limit=5,
    )
    assert any(
        hit.file_path == "bigquery-ml/narrative/two_stage_fraud_cascade.md" for hit in search_hits
    )


def test_wave_b_triage_and_walkthrough_aliases(tmp_path: Path) -> None:
    # 1. probability_calibration triage routing + regression guards
    platt_triage = triage_task(
        "calibrate predicted probabilities with Platt scaling, Brier score, ECE, "
        "and reliability curve in BigQuery ML"
    )
    assert "Probability Calibration" in platt_triage.category
    assert platt_triage.recommended_skill == "bigquery-ml"
    assert "bigquery-ml" in platt_triage.recommended_skills
    platt_text = platt_triage.format_text()
    for expected_token in (
        "probability_calibration",
        "anomaly_fraud_detection",
        "rare_fraud_detection",
        "LOGISTIC_REG",
        "ML.ROC_CURVE",
        "ML.METRICS",
        "ECE",
    ):
        assert expected_token in platt_text

    threshold_triage = triage_task(
        "cost-sensitive decision threshold optimization for expected dollar loss and Top-K budget"
    )
    assert "Probability Calibration" in threshold_triage.category
    assert threshold_triage.recommended_skill == "bigquery-ml"
    assert "probability_calibration" in threshold_triage.format_text()

    generic_cal_triage = triage_task("model calibration for a binary classifier in BigQuery")
    assert "Probability Calibration" in generic_cal_triage.category
    assert generic_cal_triage.recommended_skill == "bigquery-ml"
    assert "probability_calibration" in generic_cal_triage.format_text()

    # Existing rare-event/cascade/tabular triage queries must not regress
    acw_fraud = triage_task("auto_class_weights calibration for imbalanced BOOSTED_TREE_CLASSIFIER")
    assert "Rare-Event Fraud" in acw_fraud.category
    assert acw_fraud.recommended_skill == "bigquery-ml"
    assert "auto_class_weights = TRUE" in acw_fraud.format_text()
    assert "probability_calibration" in acw_fraud.format_text()

    cascade_brier = triage_task("two-stage fraud cascade with Brier score on 10M rows")
    assert "Rare-Event Fraud" in cascade_brier.category
    assert "two_stage_fraud_cascade" in cascade_brier.format_text()

    # 2. teacher_student_distillation triage routing + regression guards
    distill_triage = triage_task(
        "teacher-student distillation from zero-shot AI.CLASSIFY to TF-IDF LOGISTIC_REG "
        "and embeddinggemma-300m student models"
    )
    assert "Distillation" in distill_triage.category
    assert distill_triage.recommended_skill == "bigquery-ml"
    assert distill_triage.recommended_skills == ["bigquery-ml", "bigquery-ai"]
    distill_text = distill_triage.format_text()
    for expected_token in (
        "teacher_student_distillation",
        "AI.CLASSIFY",
        "LOGISTIC_REG",
        "ML.TF_IDF",
        "embeddinggemma-300m",
        "ML.METRICS",
    ):
        assert expected_token in distill_text

    bootstrap_triage = triage_task(
        "bootstrap training labels with zero-shot pseudo-labeling and audit gen_ai_stats cost"
    )
    assert "Distillation" in bootstrap_triage.category
    assert bootstrap_triage.recommended_skill == "bigquery-ml"
    assert bootstrap_triage.recommended_skills == ["bigquery-ml", "bigquery-ai"]
    assert "teacher_student_distillation" in bootstrap_triage.format_text()

    # Regression guards against overly broad distillation keywords
    student_grades = triage_task("predict student exam scores from tabular features")
    assert "Tabular Prediction" in student_grades.category
    plain_classify = triage_task("classify support tickets with AI.CLASSIFY and AI.IF")
    assert "Generative SQL" in plain_classify.category

    # 3. mlops_monitoring_finops triage routing + regression guards
    ext_mon_triage = triage_task(
        "monitor external model inference logs in BigQuery with delayed-label evaluation "
        "and AI.AGG drift incident triage"
    )
    assert "External-Model Monitoring" in ext_mon_triage.category
    assert ext_mon_triage.recommended_skill == "bigquery-mlops"
    assert ext_mon_triage.recommended_skills == ["bigquery-mlops", "bigquery-ml", "bigquery-ai"]
    ext_mon_text = ext_mon_triage.format_text()
    for expected_token in (
        "mlops_monitoring_finops",
        "ML.VALIDATE_DATA_DRIFT",
        "ML.DESCRIBE_DATA",
        "ML.BUCKETIZE",
        "ML.METRICS",
        "precision, recall, accuracy, and F1 via `ML.METRICS`",
        "AI.AGG",
        "gen_ai_stats",
        "monitoring-drift-and-evaluation.md",
        "governance-iam-and-finops.md",
    ):
        assert expected_token in ext_mon_text
    assert "PR-AUC" not in ext_mon_text
    assert "ROC-AUC" not in ext_mon_text

    finops_audit_triage = triage_task(
        "run a gen_ai_stats FinOps audit for BigQuery AI workflows and external models"
    )
    assert "External-Model Monitoring" in finops_audit_triage.category
    assert finops_audit_triage.recommended_skill == "bigquery-mlops"
    assert finops_audit_triage.recommended_skills == [
        "bigquery-mlops",
        "bigquery-ml",
        "bigquery-ai",
    ]
    assert "mlops_monitoring_finops" in finops_audit_triage.format_text()
    assert "governance-iam-and-finops.md" in finops_audit_triage.format_text()

    # Governance & MLOps pipeline queries keep their routes and also surface mlops_monitoring_finops
    gov_triage = triage_task("audit gen_ai_stats thoughts_token_count and daily GenAI token quotas")
    assert "Enterprise Governance" in gov_triage.category
    assert gov_triage.recommended_skill == "bigquery-mlops"
    assert "governance-iam-and-finops.md" in gov_triage.format_text()
    assert "mlops_monitoring_finops" in gov_triage.format_text()

    drift_pipe_triage = triage_task(
        "monitor feature drift with ML.VALIDATE_DATA_DRIFT and export ONNX"
    )
    assert "MLOps Pipelines" in drift_pipe_triage.category
    assert drift_pipe_triage.recommended_skill == "bigquery-mlops"
    assert "mlops_monitoring_finops" in drift_pipe_triage.format_text()

    # Log triage stays in Generative SQL (no collision with drift/incident triage)
    log_triage = triage_task("log triage for server error logs with AI.AGG")
    assert "Generative SQL" in log_triage.category

    # 4. Isolated walkthrough aliases and narrative search across all 3 Wave B workflows
    custom_skills = tmp_path / "skills"
    ml_narrative_dir = custom_skills / "bigquery-ml" / "narrative"
    ml_narrative_dir.mkdir(parents=True)
    (ml_narrative_dir / "probability_calibration.md").write_text(
        "# Probability Calibration, Platt Scaling & Cost-Sensitive Thresholding\n\n"
        "Strict 3-way split with `BOOSTED_TREE_CLASSIFIER`, `LOGISTIC_REG` Platt scaling, "
        "`ML.ROC_CURVE`, Brier score, ECE, and reliability curves.\n",
        encoding="utf-8",
    )
    (ml_narrative_dir / "teacher_student_distillation.md").write_text(
        "# Zero-Shot Teacher to Trained Student Distillation\n\n"
        "Bootstrap labels with `AI.CLASSIFY`, train `LOGISTIC_REG` over `ML.TF_IDF` "
        "and `AI.EMBED` (`embeddinggemma-300m`), and audit gold parity with `ML.METRICS`.\n",
        encoding="utf-8",
    )
    (ml_narrative_dir / "mlops_monitoring_finops.md").write_text(
        "# External-Model Monitoring, Delayed Labels & GenAI FinOps Audit\n\n"
        "Model-free `ML.VALIDATE_DATA_DRIFT`, `ML.DESCRIBE_DATA`, delayed-label "
        "`ML.METRICS`, typed `AI.AGG` incident triage, and `gen_ai_stats` audit.\n",
        encoding="utf-8",
    )

    for cal_alias in (
        "probability_calibration",
        "platt_scaling",
        "platt-scaling",
        "calibration",
        "brier_score",
        "ece",
        "threshold_optimization",
        "cost_sensitive",
        "cost-sensitive",
        "reliability_curve",
    ):
        wt = get_walkthrough(cal_alias, skills_dir=custom_skills)
        assert wt["found"] is True, f"Expected alias {cal_alias} to resolve"
        assert wt["path"] == "bigquery-ml/narrative/probability_calibration.md"

    for distill_alias in (
        "teacher_student_distillation",
        "distillation",
        "teacher_student",
        "teacher-student",
        "pseudo_labeling",
        "bootstrap_labels",
        "zero_shot_distillation",
    ):
        wt = get_walkthrough(distill_alias, skills_dir=custom_skills)
        assert wt["found"] is True, f"Expected alias {distill_alias} to resolve"
        assert wt["path"] == "bigquery-ml/narrative/teacher_student_distillation.md"

    for mlops_alias in (
        "mlops_monitoring_finops",
        "external_model_monitoring",
        "finops_audit",
        "gen_ai_stats_audit",
        "gen-ai-stats-audit",
        "drift_triage",
    ):
        wt = get_walkthrough(mlops_alias, skills_dir=custom_skills)
        assert wt["found"] is True, f"Expected alias {mlops_alias} to resolve"
        assert wt["path"] == "bigquery-ml/narrative/mlops_monitoring_finops.md"

    for query_text, expected_path in (
        (
            "Platt scaling Brier ECE reliability LOGISTIC_REG",
            "bigquery-ml/narrative/probability_calibration.md",
        ),
        (
            "teacher student distillation AI.CLASSIFY ML.TF_IDF AI.EMBED",
            "bigquery-ml/narrative/teacher_student_distillation.md",
        ),
        (
            "ML.VALIDATE_DATA_DRIFT delayed ML.METRICS AI.AGG gen_ai_stats",
            "bigquery-ml/narrative/mlops_monitoring_finops.md",
        ),
    ):
        hits = search_catalog(
            query_text,
            skill_filter="bigquery-ml",
            lens_filter="narrative",
            limit=5,
            skills_dir=custom_skills,
        )
        assert any(hit.file_path == expected_path for hit in hits), (
            f"Expected {expected_path} in search hits for {query_text!r}"
        )


def test_live_probability_calibration_walkthrough_and_search() -> None:
    for topic in (
        "probability_calibration",
        "platt_scaling",
        "calibration",
        "brier_score",
        "ece",
        "threshold_optimization",
        "cost_sensitive",
        "reliability_curve",
    ):
        walkthrough = get_walkthrough(topic)
        assert walkthrough["found"] is True, f"Expected live walkthrough for {topic}"
        assert walkthrough["skill"] == "bigquery-ml"
        assert walkthrough["path"] == "bigquery-ml/narrative/probability_calibration.md"
        content = str(walkthrough["content"])
        assert "BOOSTED_TREE_CLASSIFIER" in content
        assert "LOGISTIC_REG" in content
        assert "ML.PREDICT" in content

    search_hits = search_catalog(
        "probability calibration Platt scaling LOGISTIC_REG Brier",
        skill_filter="bigquery-ml",
        lens_filter="narrative",
        limit=5,
    )
    assert any(
        hit.file_path == "bigquery-ml/narrative/probability_calibration.md" for hit in search_hits
    )


def test_live_teacher_student_distillation_walkthrough_and_search() -> None:
    for topic in (
        "teacher_student_distillation",
        "distillation",
        "teacher_student",
        "pseudo_labeling",
        "bootstrap_labels",
        "zero_shot_distillation",
    ):
        walkthrough = get_walkthrough(topic)
        assert walkthrough["found"] is True, f"Expected live walkthrough for {topic}"
        assert walkthrough["skill"] == "bigquery-ml"
        assert walkthrough["path"] == "bigquery-ml/narrative/teacher_student_distillation.md"
        content = str(walkthrough["content"])
        assert "AI.CLASSIFY" in content
        assert "LOGISTIC_REG" in content
        assert "ML.TF_IDF" in content
        assert "AI.EMBED" in content
        assert "ML.METRICS" in content

    search_hits = search_catalog(
        "teacher student distillation AI.CLASSIFY ML.TF_IDF AI.EMBED",
        skill_filter="bigquery-ml",
        lens_filter="narrative",
        limit=5,
    )
    assert any(
        hit.file_path == "bigquery-ml/narrative/teacher_student_distillation.md"
        for hit in search_hits
    )


def test_live_mlops_monitoring_finops_walkthrough_and_search() -> None:
    for topic in (
        "mlops_monitoring_finops",
        "external_model_monitoring",
        "finops_audit",
        "gen_ai_stats_audit",
        "drift_triage",
    ):
        walkthrough = get_walkthrough(topic)
        assert walkthrough["found"] is True, f"Expected live walkthrough for {topic}"
        assert walkthrough["skill"] == "bigquery-ml"
        assert walkthrough["path"] == "bigquery-ml/narrative/mlops_monitoring_finops.md"
        content = str(walkthrough["content"])
        assert "ML.VALIDATE_DATA_DRIFT" in content
        assert "ML.DESCRIBE_DATA" in content
        assert "ML.METRICS" in content
        assert "AI.AGG" in content
        assert "gen_ai_stats" in content

    search_hits = search_catalog(
        "ML.VALIDATE_DATA_DRIFT ML.METRICS AI.AGG gen_ai_stats",
        skill_filter="bigquery-ml",
        lens_filter="narrative",
        limit=5,
    )
    assert any(
        hit.file_path == "bigquery-ml/narrative/mlops_monitoring_finops.md" for hit in search_hits
    )


def test_wave_c_unstructured_feature_store_triage_and_walkthrough_aliases(
    tmp_path: Path,
) -> None:
    ufs_queries = (
        "build an unstructured feature store combining AI.EMBED support notes and "
        "ML.ENTITY_FEATURES_AT_TIME",
        "why does ignore_feature_nulls wipe ARRAY<FLOAT64> embeddings to an empty array "
        "in ML.ENTITY_FEATURES_AT_TIME",
        "prevent temporal leakage when joining support tickets with ML.ENTITY_FEATURES_AT_TIME "
        "for churn modeling",
        "point-in-time embeddings with embeddinggemma-300m and ML.FEATURES_AT_TIME",
    )
    for query_text in ufs_queries:
        triage_res = triage_task(query_text)
        assert "Unstructured Point-in-Time Feature Store" in triage_res.category, query_text
        assert triage_res.recommended_skill == "bigquery-mlops", query_text
        assert triage_res.recommended_skills == [
            "bigquery-mlops",
            "bigquery-ai",
            "bigquery-ml",
        ], query_text
        rendered = triage_res.format_text()
        for expected_token in (
            "unstructured_feature_store",
            "AI.EMBED",
            "embeddinggemma-300m",
            "ML.ENTITY_FEATURES_AT_TIME",
            "ML.FEATURES_AT_TIME",
            "ignore_feature_nulls",
            "ARRAY<FLOAT64>",
            "LEFT JOIN",
            "BOOSTED_TREE_CLASSIFIER",
            "feature-store-and-temporal-joins.md",
        ):
            assert expected_token in rendered, f"{expected_token!r} missing for {query_text!r}"

    # Regression guards: non-unstructured feature-store, ticket-generation, and vector search routes
    plain_pit = triage_task("prevent point in time feature store label leakage")
    assert "Feature Retrieval" in plain_pit.category
    assert "unstructured_feature_store" in plain_pit.format_text()

    plain_tickets = triage_task("summarize support tickets with AI.GENERATE and gemini")
    assert "Generative SQL" in plain_tickets.category

    classify_tickets = triage_task("classify support tickets with AI.CLASSIFY and AI.IF")
    assert "Generative SQL" in classify_tickets.category

    plain_vec = triage_task("hybrid vector and keyword search over SKU catalog")
    assert "Embeddings, Vector Search" in plain_vec.category

    # Isolated walkthrough aliases and narrative search
    custom_skills = tmp_path / "skills"
    ml_narrative_dir = custom_skills / "bigquery-ml" / "narrative"
    ml_narrative_dir.mkdir(parents=True)
    (ml_narrative_dir / "unstructured_feature_store.md").write_text(
        "# Unstructured Feature Store & Point-in-Time Embeddings\n\n"
        "Combine `AI.EMBED` (`embeddinggemma-300m`) and `AI.GENERATE` with two-table "
        "`ML.ENTITY_FEATURES_AT_TIME(..., ignore_feature_nulls => TRUE)` to avoid the "
        "`ARRAY<FLOAT64>` empty-array wipe, then train `BOOSTED_TREE_CLASSIFIER` and "
        "serve via `ML.FEATURES_AT_TIME`.\n",
        encoding="utf-8",
    )

    for alias in (
        "unstructured_feature_store",
        "unstructured-feature-store",
        "unstructured_features",
        "point_in_time_embeddings",
        "point-in-time-embeddings",
        "pit_embeddings",
        "temporal_embeddings",
        "embedding_feature_store",
        "empty_array_wipe",
        "empty-array-wipe",
        "array_ignore_feature_nulls",
    ):
        wt = get_walkthrough(alias, skills_dir=custom_skills)
        assert wt["found"] is True, f"Expected alias {alias} to resolve"
        assert wt["path"] == "bigquery-ml/narrative/unstructured_feature_store.md"

    hits = search_catalog(
        "ARRAY<FLOAT64> ignore_feature_nulls AI.EMBED ML.ENTITY_FEATURES_AT_TIME",
        skill_filter="bigquery-ml",
        lens_filter="narrative",
        limit=5,
        skills_dir=custom_skills,
    )
    assert any(
        hit.file_path == "bigquery-ml/narrative/unstructured_feature_store.md" for hit in hits
    )


def test_live_unstructured_feature_store_walkthrough_and_search() -> None:
    for topic in (
        "unstructured_feature_store",
        "point_in_time_embeddings",
        "pit_embeddings",
        "empty_array_wipe",
        "array_ignore_feature_nulls",
    ):
        walkthrough = get_walkthrough(topic)
        assert walkthrough["found"] is True, f"Expected live walkthrough for {topic}"
        assert walkthrough["skill"] == "bigquery-ml"
        assert walkthrough["path"] == "bigquery-ml/narrative/unstructured_feature_store.md"
        content = str(walkthrough["content"])
        assert "ML.ENTITY_FEATURES_AT_TIME" in content
        assert "ML.FEATURES_AT_TIME" in content
        assert "AI.EMBED" in content
        assert "BOOSTED_TREE_CLASSIFIER" in content
        assert "ignore_feature_nulls" in content

    search_hits = search_catalog(
        "unstructured feature store AI.EMBED ML.ENTITY_FEATURES_AT_TIME ignore_feature_nulls",
        skill_filter="bigquery-ml",
        lens_filter="narrative",
        limit=5,
    )
    assert any(
        hit.file_path == "bigquery-ml/narrative/unstructured_feature_store.md"
        for hit in search_hits
    )


def test_review_sql_forecasting_guardrails() -> None:
    clean_queries = (
        (
            "SELECT * FROM AI.FORECAST("
            "TABLE sales, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5') WHERE ai_forecast_status = ''"
        ),
        (
            "SELECT * FROM AI.FORECAST("
            "TABLE sales, target_cols => ['daily_units'], timestamp_col => 'date', "
            "past_covariate_cols => ['foot_traffic'], future_covariate_cols => ['promo_flag'], "
            "model => 'TimesFM 3.0') WHERE ai_forecast_status != ''"
        ),
        (
            "SELECT * FROM AI.DETECT_ANOMALIES("
            "TABLE hist, TABLE target, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5') WHERE ai_detect_anomalies_status IS NULL"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5') WHERE ai_evaluate_status IS NULL"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 3.0') WHERE COALESCE(ai_evaluate_status, '') = ''"
        ),
        (
            "-- WHERE ai_evaluate_status = ''\n"
            "SELECT 'ai_detect_anomalies_status <> \"\"' AS note, * "
            "FROM AI.DETECT_ANOMALIES("
            "TABLE hist, TABLE target, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5') WHERE ai_detect_anomalies_status IS NOT NULL"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "(SELECT date, daily_units FROM AI.FORECAST("
            "TABLE sales, target_cols => ['daily_units'], timestamp_col => 'date', "
            "model => 'TimesFM 3.0')), "
            "TABLE actuals, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5')"
        ),
    )
    for query_text in clean_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is True, f"Unexpected error for {query_text}: {review_result}"
        assert review_result.findings == [], (
            f"Unexpected findings for {query_text}: {review_result}"
        )

    # 1. TIMESFM_UNPINNED_MODEL (INFO) across AI.FORECAST, AI.DETECT_ANOMALIES, forecast AI.EVALUATE
    unpinned_timesfm_queries = (
        (
            "SELECT * FROM AI.FORECAST("
            "TABLE sales, data_col => 'daily_units', timestamp_col => 'date')"
        ),
        (
            "SELECT * FROM AI.DETECT_ANOMALIES("
            "TABLE hist, TABLE target, data_col => 'daily_units', timestamp_col => 'date')"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, data_col => 'daily_units', timestamp_col => 'date')"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "(SELECT model, date, daily_units FROM hist), "
            "TABLE actuals, horizon => 14, id_cols => ['series_id'])"
        ),
    )
    for query_text in unpinned_timesfm_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is True
        unpinned_finding = next(
            finding
            for finding in review_result.findings
            if finding.rule == "TIMESFM_UNPINNED_MODEL"
        )
        assert unpinned_finding.severity == "INFO"
        assert "TimesFM 2.5" in unpinned_finding.remediation
        assert "TimesFM 3.0" in unpinned_finding.remediation
        assert "timesfm_backtesting" in unpinned_finding.remediation

    # TabFM AI.EVALUATE with label_col => must NOT trigger TIMESFM_UNPINNED_MODEL
    tabfm_unpinned = review_sql(
        "SELECT * FROM AI.EVALUATE(TABLE train_t, TABLE test_t, label_col => 'y')"
    )
    assert tabfm_unpinned.ok is True
    assert any(finding.rule == "TABFM_UNPINNED_MODEL" for finding in tabfm_unpinned.findings)
    assert not any(finding.rule == "TIMESFM_UNPINNED_MODEL" for finding in tabfm_unpinned.findings)

    # 2. AI_EVALUATE_STATUS_EMPTY_STRING (WARNING) for = '', != '', <> '' on NULL-on-success cols
    bad_status_queries = (
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5') WHERE ai_evaluate_status = ''"
        ),
        "SELECT * FROM my_ds.eval_results WHERE ai_evaluate_status != ''",
        "SELECT * FROM my_ds.eval_results WHERE e.ai_evaluate_status <> ''",
        (
            "SELECT * FROM AI.DETECT_ANOMALIES("
            "TABLE hist, TABLE target, data_col => 'daily_units', timestamp_col => 'date', "
            "model => 'TimesFM 2.5') WHERE ai_detect_anomalies_status = ''"
        ),
        "SELECT * FROM my_ds.anomaly_results WHERE ai_detect_anomalies_status != ''",
        'SELECT * FROM my_ds.anomaly_results WHERE "" <> a.ai_detect_anomalies_status',
        "SELECT * FROM my_ds.eval_results AS t WHERE '' = `t`.`ai_evaluate_status`",
    )
    for query_text in bad_status_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is True
        status_finding = next(
            finding
            for finding in review_result.findings
            if finding.rule == "AI_EVALUATE_STATUS_EMPTY_STRING"
        )
        assert status_finding.severity == "WARNING"
        assert "IS NULL" in status_finding.remediation
        assert "IS NOT NULL" in status_finding.remediation

    # 3. AI_EVALUATE_UNSUPPORTED_COVARIATES (ERROR)
    bad_covariate_queries = (
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, target_cols => ['daily_units'], "
            "timestamp_col => 'date', model => 'TimesFM 3.0')"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, data_col => 'daily_units', timestamp_col => 'date', "
            "past_covariate_cols => ['foot_traffic'], model => 'TimesFM 3.0')"
        ),
        (
            "SELECT * FROM AI.EVALUATE("
            "TABLE hist, TABLE actuals, data_col => 'daily_units', timestamp_col => 'date', "
            "future_covariate_cols => ['promo_flag'], model => 'TimesFM 3.0')"
        ),
    )
    for query_text in bad_covariate_queries:
        review_result = review_sql(query_text)
        assert review_result.ok is False
        assert review_result.error_count == 1
        cov_finding = next(
            finding
            for finding in review_result.findings
            if finding.rule == "AI_EVALUATE_UNSUPPORTED_COVARIATES"
        )
        assert cov_finding.severity == "ERROR"
        assert "AI.FORECAST" in cov_finding.remediation
        assert "TimesFM 3.0" in cov_finding.remediation
        assert "ML.METRICS" in cov_finding.remediation
        assert "timesfm_backtesting" in cov_finding.remediation


def test_forecasting_backtesting_triage_and_walkthrough_aliases(tmp_path: Path) -> None:
    import ast
    from types import MappingProxyType

    from bigquery_data_science.forecasting_review import (
        FORECASTING_WALKTHROUGH_ALIASES,
        is_forecasting_backtest_query,
    )

    # Verify immutability, required aliases, and zero internal imports in forecasting_review.py
    assert isinstance(FORECASTING_WALKTHROUGH_ALIASES, MappingProxyType)
    expected_aliases = {
        "timesfm_backtesting",
        "arima_backtesting",
        "forecasting_backtesting",
        "rolling_origin",
        "walk_forward",
        "fva",
        "horizon_decay",
        "interval_calibration",
    }
    assert expected_aliases <= set(FORECASTING_WALKTHROUGH_ALIASES)

    module_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "bigquery_data_science"
        / "forecasting_review.py"
    )
    module_tree = ast.parse(module_path.read_text(encoding="utf-8"))
    for node in ast.walk(module_tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert not alias.name.startswith("bigquery_data_science")
        elif isinstance(node, ast.ImportFrom) and node.module is not None:
            assert not node.module.startswith("bigquery_data_science")

    # General rolling-origin, walk-forward, FVA, horizon decay, and interval calibration routing
    general_queries = (
        "design rolling-origin backtesting for multi-series retail demand",
        "walk-forward CV against Seasonal Naive with reporting-lag embargo",
        "compute Forecast Value Added (FVA) and Brown tracking signal in BigQuery",
        "measure horizon decay across 14-day demand forecasts",
        "forecasting interval calibration with out-of-fold empirical residuals",
        "compare TimesFM AI.FORECAST vs ARIMA_PLUS_XREG rolling-origin backtesting",
    )
    for query_text in general_queries:
        assert is_forecasting_backtest_query(query_text) is True, query_text
        triage_res = triage_task(query_text)
        assert "Rolling-Origin Forecasting Backtesting" in triage_res.category, query_text
        assert triage_res.recommended_skill == "bigquery-data-science", query_text
        assert set(triage_res.recommended_skills) >= {
            "bigquery-data-science",
            "bigquery-ai",
            "bigquery-ml",
            "bigquery-mlops",
        }
        rendered = triage_res.format_text()
        for expected_token in (
            "timesfm_backtesting",
            "arima_backtesting",
            "AI.FORECAST",
            "ARIMA_PLUS_XREG",
            "ML.METRICS",
            "FVA",
        ):
            assert expected_token in rendered, f"{expected_token!r} missing for {query_text!r}"

    # Explicit TimesFM signal -> bigquery-ai primary
    timesfm_triage = triage_task(
        "rolling-origin backtesting with TimesFM 3.0 past_covariate_cols and AI.FORECAST"
    )
    assert "Rolling-Origin Forecasting Backtesting" in timesfm_triage.category
    assert timesfm_triage.recommended_skill == "bigquery-ai"
    assert timesfm_triage.recommended_skills == ["bigquery-ai", "bigquery-ml", "bigquery-mlops"]

    # Explicit ARIMA signal -> bigquery-ml primary
    arima_triage = triage_task(
        "walk-forward backtesting for ARIMA_PLUS_XREG with trained_horizon and ML.EXPLAIN_FORECAST"
    )
    assert "Rolling-Origin Forecasting Backtesting" in arima_triage.category
    assert arima_triage.recommended_skill == "bigquery-ml"
    assert arima_triage.recommended_skills == ["bigquery-ml", "bigquery-ai", "bigquery-mlops"]

    # Regression guards: existing non-backtesting routes must remain untouched
    assert is_forecasting_backtest_query("forecast daily store sales with holidays") is False
    assert (
        is_forecasting_backtest_query("calibrate predicted probabilities with Platt scaling")
        is False
    )
    assert is_forecasting_backtest_query("cross validation for logistic regression") is False
    assert (
        "Time-Series Forecasting"
        in triage_task("forecast daily store sales with holidays").category
    )
    assert (
        "Probability Calibration"
        in triage_task("calibrate predicted probabilities with Platt scaling and ECE").category
    )
    assert (
        "Rare-Event Fraud"
        in triage_task("recalibrate AI.EVALUATE TabFM probabilities for rare fraud").category
    )
    assert (
        "Tabular Prediction"
        in triage_task("cross validation for logistic regression classifier").category
    )

    # Isolated walkthrough alias resolution for both Stage 1 narratives
    custom_skills = tmp_path / "skills"
    ai_nar = custom_skills / "bigquery-ai" / "narrative"
    ml_nar = custom_skills / "bigquery-ml" / "narrative"
    ai_nar.mkdir(parents=True)
    ml_nar.mkdir(parents=True)
    (ai_nar / "timesfm_backtesting.md").write_text(
        "# TimesFM Rolling-Origin Backtesting\n\n`AI.FORECAST` FVA and interval calibration.\n",
        encoding="utf-8",
    )
    (ml_nar / "arima_backtesting.md").write_text(
        "# ARIMA_PLUS Walk-Forward Backtesting\n\n`ARIMA_PLUS_XREG` and `ML.EXPLAIN_FORECAST`.\n",
        encoding="utf-8",
    )

    for alias_name in (
        "timesfm_backtesting",
        "forecasting_backtesting",
        "rolling_origin",
        "rolling-origin",
        "fva",
        "horizon_decay",
        "horizon-decay",
        "interval_calibration",
        "interval-calibration",
    ):
        walkthrough = get_walkthrough(alias_name, skills_dir=custom_skills)
        assert walkthrough["found"] is True, f"Expected alias {alias_name} to resolve"
        assert walkthrough["path"] == "bigquery-ai/narrative/timesfm_backtesting.md"

    for ml_alias_name in ("arima_backtesting", "walk_forward", "walk-forward"):
        ml_walkthrough = get_walkthrough(ml_alias_name, skills_dir=custom_skills)
        assert ml_walkthrough["found"] is True, f"Expected alias {ml_alias_name} to resolve"
        assert ml_walkthrough["path"] == "bigquery-ml/narrative/arima_backtesting.md"


def test_cold_start_and_temporal_share_forecasting_triage_and_aliases(tmp_path: Path) -> None:
    import ast
    import sys
    from types import MappingProxyType

    from bigquery_data_science.forecasting_review import (
        FORECASTING_WALKTHROUGH_ALIASES,
        is_cold_start_forecasting_query,
        is_forecasting_backtest_query,
        is_temporal_share_forecasting_query,
    )

    # 1. Verify immutable 19-alias map and strict Layer 0 stdlib-only invariant
    assert isinstance(FORECASTING_WALKTHROUGH_ALIASES, MappingProxyType)
    assert len(FORECASTING_WALKTHROUGH_ALIASES) == 19
    cold_start_aliases = (
        "cold_start_forecasting",
        "cold_start",
        "sbc_profiling",
        "intermittent_demand",
    )
    temporal_share_aliases = (
        "temporal_and_share_forecasting",
        "temporal_reconciliation",
        "thief",
        "market_share",
        "compositional_forecasting",
        "degree_days",
        "holiday_ramps",
    )
    for alias_name in cold_start_aliases:
        assert FORECASTING_WALKTHROUGH_ALIASES[alias_name] == "cold_start_forecasting"
    for alias_name in temporal_share_aliases:
        assert FORECASTING_WALKTHROUGH_ALIASES[alias_name] == "temporal_and_share_forecasting"

    module_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "bigquery_data_science"
        / "forecasting_review.py"
    )
    module_source = module_path.read_text(encoding="utf-8")
    assert len(module_source.splitlines()) < 350
    module_tree = ast.parse(module_source)
    for node in ast.walk(module_tree):
        if isinstance(node, ast.Import):
            for imported in node.names:
                top_level = imported.name.split(".", 1)[0]
                assert not imported.name.startswith("bigquery_data_science")
                assert top_level in sys.stdlib_module_names
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "Relative imports are forbidden in Layer 0 leaf"
            assert node.module is not None
            top_level = node.module.split(".", 1)[0]
            assert not node.module.startswith("bigquery_data_science")
            assert top_level in sys.stdlib_module_names

    # 2. Cold-start / intermittent-demand / Syntetos-Boylan (SBC, ADI, CV²) triage routing
    for cv_squared_query in (
        "forecasting CV-squared",
        "forecasting CV_squared",
        "forecasting CV squared",
        "forecasting CV²",
    ):
        assert is_forecasting_backtest_query(cv_squared_query) is False, cv_squared_query

    cold_start_queries = (
        "cold-start forecasting for new product launches with AI.EMBED and VECTOR_SEARCH",
        "Syntetos-Boylan (SBC) profiling with ADI and CV² before demand forecasting",
        "ADI/CV²",
        "SBC ADI/CV²",
        "forecasting CV-squared for intermittent demand",
        "forecast intermittent and lumpy SKU demand where MAPE explodes",
        "compute ADI and CV^2 to classify flatline and sporadic retail SKUs",
        "Day-0 semantic analog donor matching with embeddinggemma-300m and TimesFM 3.0",
        "Empirical-Bayes donor scaling for 7-day cold-start SKU launch forecasts",
        "recommend a cold-start forecasting workflow for new product launches",
    )
    for query_text in cold_start_queries:
        assert is_cold_start_forecasting_query(query_text) is True, query_text
        assert is_forecasting_backtest_query(query_text) is False, query_text
        assert is_temporal_share_forecasting_query(query_text) is False, query_text
        triage_result = triage_task(query_text)
        assert "Cold-Start, Intermittent-Demand" in triage_result.category, query_text
        assert triage_result.recommended_skill == "bigquery-ai", query_text
        assert triage_result.recommended_skills == [
            "bigquery-ai",
            "bigquery-ml",
            "bigquery-mlops",
        ], query_text
        rendered = triage_result.format_text()
        for expected_token in (
            "cold_start_forecasting",
            "arima_backtesting",
            "AI.EMBED",
            "VECTOR_SEARCH",
            "AI.FORECAST",
            "ML.METRICS",
            "SBC",
            "ADI",
            "CV²",
        ):
            assert expected_token in rendered, f"{expected_token!r} missing for {query_text!r}"

    # 3. Temporal reconciliation (THieF), compositional market share (CLR), and regressors
    temporal_share_queries = (
        "temporal reconciliation with THieF across daily, weekly, and 4-week forecasts",
        "align daily and weekly ARIMA_PLUS forecasts using structural WLS (wls_struct)",
        "compositional market-share forecasting with Centered Log-Ratio CLR softmax closure",
        "CLR market share",
        "CLR shares",
        "market share CLR",
        "forecast channel market share so daily totals sum to 100% without negative values",
        "add heating and cooling degree days (HDD/CDD) to ARIMA_PLUS_XREG utility demand",
        "model moving-holiday lead/lag ramps and Fourier harmonics in BigQuery ML",
        "reconcile daily and weekly forecasts across S&OP planning cadences",
    )
    for query_text in temporal_share_queries:
        assert is_temporal_share_forecasting_query(query_text) is True, query_text
        assert is_cold_start_forecasting_query(query_text) is False, query_text
        triage_result = triage_task(query_text)
        assert "Temporal Reconciliation, Compositional Market-Share" in triage_result.category, (
            query_text
        )
        assert triage_result.recommended_skill == "bigquery-ml", query_text
        assert triage_result.recommended_skills == ["bigquery-ml", "bigquery-ai"], query_text
        rendered = triage_result.format_text()
        for expected_token in (
            "temporal_and_share_forecasting",
            "hierarchical_forecasting",
            "timesfm_backtesting",
            "THieF",
            "CLR",
            "ARIMA_PLUS_XREG",
            "ML.METRICS",
            "AI.FORECAST",
        ):
            assert expected_token in rendered, f"{expected_token!r} missing for {query_text!r}"

    # 4. Non-regression guards across backtesting, hierarchical, fraud, calibration, and peers
    regression_cases = (
        (
            "rolling-origin backtesting with TimesFM 3.0 past_covariate_cols and AI.FORECAST",
            "Rolling-Origin Forecasting Backtesting",
            "bigquery-ai",
        ),
        (
            "walk-forward CV against Seasonal Naive with reporting-lag embargo",
            "Rolling-Origin Forecasting Backtesting",
            "bigquery-data-science",
        ),
        (
            "hierarchical forecasting with ARIMA_PLUS hierarchical_time_series_cols",
            "Time-Series Forecasting",
            "bigquery-data-science",
        ),
        (
            "forecast daily store sales with holidays",
            "Time-Series Forecasting",
            "bigquery-data-science",
        ),
        (
            "decompose seasonal time series with ML.TREND",
            "Time-Series Decomposition",
            "bigquery-ml",
        ),
        (
            "detect rare-event credit card fraud with extreme class imbalance",
            "Rare-Event Fraud",
            "bigquery-data-science",
        ),
        (
            "calibrate predicted probabilities with Platt scaling, Brier score, and ECE",
            "Probability Calibration",
            "bigquery-ml",
        ),
        (
            "teacher-student distillation from zero-shot AI.CLASSIFY to LOGISTIC_REG",
            "Distillation",
            "bigquery-ml",
        ),
        (
            "monitor external model inference logs with delayed-label evaluation",
            "External-Model Monitoring",
            "bigquery-mlops",
        ),
        (
            "prevent cold-start row drops in ML.ENTITY_FEATURES_AT_TIME with AI.EMBED",
            "Unstructured Point-in-Time Feature Store",
            "bigquery-mlops",
        ),
        (
            "synthetic control with donor pool for retail demand intervention",
            "Causal Inference",
            "bigquery-ml",
        ),
        (
            "estimate causal treatment effect of a new product launch on demand",
            "Causal Inference",
            "bigquery-ml",
        ),
        (
            "why did market share metric move across segments",
            "Key-Driver",
            "bigquery-ai",
        ),
        (
            "hybrid vector and keyword search over SKU catalog",
            "Embeddings, Vector Search",
            "bigquery-ai",
        ),
        (
            "cold start recommendations with matrix factorization",
            "Tabular Prediction",
            "bigquery-ml",
        ),
        (
            "cold start product recommendations using matrix factorization",
            "Tabular Prediction",
            "bigquery-ml",
        ),
        (
            "cold-start SKU recommendations with collaborative filtering",
            "Embeddings, Vector Search",
            "bigquery-ai",
        ),
        (
            "cold-start user recommendations with collaborative filtering",
            "Tabular Prediction",
            "bigquery-ml",
        ),
        (
            "softmax classification with DNN_CLASSIFIER on tabular data",
            "Tabular Prediction",
            "bigquery-ml",
        ),
    )
    for query_text, expected_category, expected_skill in regression_cases:
        assert is_cold_start_forecasting_query(query_text) is False, query_text
        assert is_temporal_share_forecasting_query(query_text) is False, query_text
        triage_result = triage_task(query_text)
        assert expected_category in triage_result.category, (
            f"Expected {expected_category!r} for {query_text!r}, got {triage_result.category!r}"
        )
        assert triage_result.recommended_skill == expected_skill, query_text

    # 5. Isolated walkthrough resolution across all 19 forecasting aliases (including 11 new)
    custom_skills = tmp_path / "skills"
    ai_narratives_dir = custom_skills / "bigquery-ai" / "narrative"
    ml_narratives_dir = custom_skills / "bigquery-ml" / "narrative"
    ai_narratives_dir.mkdir(parents=True)
    ml_narratives_dir.mkdir(parents=True)
    (ai_narratives_dir / "timesfm_backtesting.md").write_text(
        "# TimesFM Rolling-Origin Backtesting\n",
        encoding="utf-8",
    )
    (ml_narratives_dir / "arima_backtesting.md").write_text(
        "# ARIMA_PLUS Walk-Forward Backtesting\n",
        encoding="utf-8",
    )
    (ai_narratives_dir / "cold_start_forecasting.md").write_text(
        "# Cold-Start & Intermittent-Demand Forecasting\n\n"
        "Syntetos-Boylan (`SBC`), `AI.EMBED`, `VECTOR_SEARCH`, and `AI.FORECAST`.\n",
        encoding="utf-8",
    )
    (ml_narratives_dir / "temporal_and_share_forecasting.md").write_text(
        "# Temporal Reconciliation, Market Share & Calendar/Weather Regressors\n\n"
        "`ARIMA_PLUS_XREG`, `THieF` WLS reconciliation, and `CLR` softmax closure.\n",
        encoding="utf-8",
    )

    expected_paths = {
        "timesfm_backtesting": "bigquery-ai/narrative/timesfm_backtesting.md",
        "arima_backtesting": "bigquery-ml/narrative/arima_backtesting.md",
        "cold_start_forecasting": "bigquery-ai/narrative/cold_start_forecasting.md",
        "temporal_and_share_forecasting": "bigquery-ml/narrative/temporal_and_share_forecasting.md",
    }
    for alias_name, target_stem in FORECASTING_WALKTHROUGH_ALIASES.items():
        walkthrough = get_walkthrough(alias_name, skills_dir=custom_skills)
        assert walkthrough["found"] is True, f"Expected alias {alias_name} to resolve"
        assert walkthrough["path"] == expected_paths[target_stem], alias_name

        hyphen_variant = alias_name.replace("_", "-")
        if hyphen_variant != alias_name:
            hyphen_walkthrough = get_walkthrough(hyphen_variant, skills_dir=custom_skills)
            assert hyphen_walkthrough["found"] is True, (
                f"Expected hyphen alias {hyphen_variant} to resolve"
            )
            assert hyphen_walkthrough["path"] == expected_paths[target_stem], hyphen_variant
