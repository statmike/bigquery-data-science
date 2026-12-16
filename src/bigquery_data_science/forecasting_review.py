"""Static SQL forecasting guardrails and backtesting triage helpers."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

RULE_TIMESFM_UNPINNED_MODEL = "TIMESFM_UNPINNED_MODEL"
RULE_AI_EVALUATE_STATUS_EMPTY_STRING = "AI_EVALUATE_STATUS_EMPTY_STRING"
RULE_AI_EVALUATE_UNSUPPORTED_COVARIATES = "AI_EVALUATE_UNSUPPORTED_COVARIATES"

SEVERITY_INFO = "INFO"
SEVERITY_WARNING = "WARNING"
SEVERITY_ERROR = "ERROR"

_MODEL_ARGUMENT_RE = re.compile(r"\bmodel\s*(?:=>|=)", re.IGNORECASE)
_TABFM_EVALUATE_ARGUMENT_RE = re.compile(r"\b(?:label_col|n_ensembles)\s*(?:=>|=)", re.IGNORECASE)
_TABFM_MODEL_PIN_RE = re.compile(r"\bmodel\s*(?:=>|=)\s*['\"]\s*TabFM\b", re.IGNORECASE)
_TIMESFM_EVALUATE_ARGUMENT_RE = re.compile(
    r"\b(?:horizon|data_col|timestamp_col|id_cols|context_window|"
    r"target_cols|past_covariate_cols|future_covariate_cols)\s*(?:=>|=)",
    re.IGNORECASE,
)
_TIMESFM_MODEL_PIN_RE = re.compile(r"\bmodel\s*(?:=>|=)\s*['\"]\s*TimesFM\b", re.IGNORECASE)
_UNSUPPORTED_EVALUATE_COVARIATE_RE = re.compile(
    r"\b(target_cols|past_covariate_cols|future_covariate_cols)\s*(?:=>|=)",
    re.IGNORECASE,
)
_NULL_SUCCESS_STATUS_COLUMNS = r"ai_evaluate_status|ai_detect_anomalies_status"
_STATUS_EMPTY_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(
        rf"(?<![A-Za-z0-9_])`?({_NULL_SUCCESS_STATUS_COLUMNS})`?"
        r"(?![A-Za-z0-9_])\s*(?:!=|<>|=(?!>))\s*(?:''|\"\")",
        re.IGNORECASE,
    ),
    re.compile(
        r"(?:''|\"\")\s*(?:!=|<>|=(?!>))\s*(?:`?[A-Za-z_][A-Za-z0-9_]*`?\s*\.\s*)*"
        rf"`?({_NULL_SUCCESS_STATUS_COLUMNS})`?(?![A-Za-z0-9_])",
        re.IGNORECASE,
    ),
)

FORECASTING_WALKTHROUGH_ALIASES: Mapping[str, str] = MappingProxyType(
    {
        "timesfm_backtesting": "timesfm_backtesting",
        "arima_backtesting": "arima_backtesting",
        "forecasting_backtesting": "timesfm_backtesting",
        "rolling_origin": "timesfm_backtesting",
        "walk_forward": "arima_backtesting",
        "fva": "timesfm_backtesting",
        "horizon_decay": "timesfm_backtesting",
        "interval_calibration": "timesfm_backtesting",
    }
)

_FORECAST_BACKTEST_DIRECT_RE = re.compile(
    r"(?<![a-z0-9])(?:(?:timesfm|arima|forecast(?:ing)?)[\s_-]+backtest(?:ing)?|"
    r"rolling[\s_-]+origin|walk[\s_-]+forward|forecast[\s_-]+value[\s_-]+added|fva|"
    r"horizon[\s_-]+decay|interval[\s_-]+calibration|winkler|tracking[\s_-]+signal|"
    r"seasonal[\s_-]+naive|trained[\s_-]+horizon|covariate[\s_-]+leakage)(?![a-z0-9])",
    re.IGNORECASE,
)
_FORECAST_BACKTEST_DOMAIN_RE = re.compile(
    r"(?<![a-z0-9])(?:forecast(?:s|ing)?|time[\s_-]+series|timesfm|arima|"
    r"ai\.forecast|ml\.forecast|horizon|wape|mase)(?![a-z0-9])",
    re.IGNORECASE,
)
_FORECAST_BACKTEST_METHOD_RE = re.compile(
    r"(?<![a-z0-9])(?:back[\s_-]*test(?:ing)?|cross[\s_-]+validation|cv|embargo|"
    r"reporting[\s_-]+lag|prediction[\s_-]+intervals?|interval[\s_-]+coverage|"
    r"(?:re)?calibrat(?:e|ed|ion)|pinball|residual[\s_-]+quantiles?|"
    r"out[\s_-]+of[\s_-]+fold|oof)(?![a-z0-9])",
    re.IGNORECASE,
)
_TIMESFM_BACKTEST_SIGNAL_RE = re.compile(
    r"(?<![a-z0-9])(?:timesfm|ai\.forecast|ai\.evaluate|ai\.detect_anomalies|"
    r"past_covariate_cols|future_covariate_cols|target_cols|context_window|"
    r"zero[\s_-]+training)(?![a-z0-9])",
    re.IGNORECASE,
)
_ARIMA_BACKTEST_SIGNAL_RE = re.compile(
    r"(?<![a-z0-9])(?:arima|ml\.forecast|ml\.explain_forecast|"
    r"trained_horizon|holiday_region|create[\s_-]+model)(?![a-z0-9])",
    re.IGNORECASE,
)

_TIMESFM_FUNCTIONS: tuple[str, ...] = ("AI.FORECAST", "AI.DETECT_ANOMALIES", "AI.EVALUATE")
_SKILLS_TIMESFM_PRIMARY: tuple[str, ...] = ("bigquery-ai", "bigquery-ml", "bigquery-mlops")
_SKILLS_ARIMA_PRIMARY: tuple[str, ...] = ("bigquery-ml", "bigquery-ai", "bigquery-mlops")
_SKILLS_CROSS_PRIMARY: tuple[str, ...] = ("bigquery-data-science", *_SKILLS_TIMESFM_PRIMARY)

CallArgumentExtractor = Callable[[str], Sequence[tuple[str, str]]]


@dataclass(frozen=True)
class ForecastingFinding:
    """Static SQL finding emitted by forecasting guardrails."""

    severity: str
    rule: str
    message: str
    remediation: str


def is_forecasting_backtest_query(text: str) -> bool:
    """Return True when text targets forecasting backtesting or calibration."""
    normalized_text = text.strip().lower()
    return _FORECAST_BACKTEST_DIRECT_RE.search(normalized_text) is not None or (
        _FORECAST_BACKTEST_DOMAIN_RE.search(normalized_text) is not None
        and _FORECAST_BACKTEST_METHOD_RE.search(normalized_text) is not None
    )


def select_forecasting_backtest_skills(text: str) -> tuple[str, tuple[str, ...]]:
    """Choose primary and collaborating skills for a backtesting query."""
    normalized_text = text.strip().lower()
    has_timesfm = _TIMESFM_BACKTEST_SIGNAL_RE.search(normalized_text) is not None
    has_arima = _ARIMA_BACKTEST_SIGNAL_RE.search(normalized_text) is not None
    if has_timesfm and not has_arima:
        return (_SKILLS_TIMESFM_PRIMARY[0], _SKILLS_TIMESFM_PRIMARY)
    if has_arima and not has_timesfm:
        return (_SKILLS_ARIMA_PRIMARY[0], _SKILLS_ARIMA_PRIMARY)
    return (_SKILLS_CROSS_PRIMARY[0], _SKILLS_CROSS_PRIMARY)


def is_forecast_evaluate_call(top_raw_arguments: str, top_masked_arguments: str) -> bool:
    """Return True when an AI.EVALUATE call targets the TimesFM branch."""
    if (
        _TABFM_EVALUATE_ARGUMENT_RE.search(top_masked_arguments) is not None
        or _TABFM_MODEL_PIN_RE.search(top_raw_arguments) is not None
    ):
        return False
    return (
        _TIMESFM_EVALUATE_ARGUMENT_RE.search(top_masked_arguments) is not None
        or _TIMESFM_MODEL_PIN_RE.search(top_raw_arguments) is not None
    )


def _check_unpinned_timesfm_models(
    calls_by_function: Mapping[str, Sequence[tuple[str, str]]],
) -> ForecastingFinding | None:
    """Flag TimesFM calls that omit an explicit model => version pin."""
    unpinned_functions = [
        function_name
        for function_name, calls in calls_by_function.items()
        if any(_MODEL_ARGUMENT_RE.search(masked_value) is None for _, masked_value in calls)
    ]
    if not unpinned_functions:
        return None
    function_label = " / ".join(f"`{name}`" for name in unpinned_functions)
    return ForecastingFinding(
        severity=SEVERITY_INFO,
        rule=RULE_TIMESFM_UNPINNED_MODEL,
        message=(
            f"TimesFM {function_label} call omits an explicit `model =>` argument; "
            "unpinned calls track the moving TimesFM default version."
        ),
        remediation=(
            "Pin `model => 'TimesFM 2.5'` (GA univariate) or `model => 'TimesFM 3.0'` "
            "(Preview covariates/multivariate) explicitly; see walkthrough "
            "`timesfm_backtesting` for reproducible multi-fold evaluation."
        ),
    )


def _check_evaluate_status_empty_string(masked_sql: str) -> ForecastingFinding | None:
    """Flag empty-string comparisons on NULL-on-success TimesFM status columns."""
    matched_columns = list(
        dict.fromkeys(
            match.group(1).lower()
            for pattern in _STATUS_EMPTY_PATTERNS
            for match in pattern.finditer(masked_sql)
        )
    )
    if not matched_columns:
        return None
    column_label = " / ".join(f"`{name}`" for name in matched_columns)
    return ForecastingFinding(
        severity=SEVERITY_WARNING,
        rule=RULE_AI_EVALUATE_STATUS_EMPTY_STRING,
        message=(
            f"Query compares {column_label} against `''`; unlike `ai_forecast_status` "
            "(which returns `''`), `ai_evaluate_status` and `ai_detect_anomalies_status` "
            "return `NULL` on success, so `= ''` matches zero rows and `!= ''` / `<> ''` "
            "silently drops every successful row."
        ),
        remediation=(
            "Filter successful rows with `IS NULL` (for example, "
            "`WHERE ai_evaluate_status IS NULL`) and failed rows with `IS NOT NULL`."
        ),
    )


def _check_evaluate_unsupported_covariates(
    evaluate_calls: Sequence[tuple[str, str]],
) -> ForecastingFinding | None:
    """Flag covariate or multivariate arguments passed to AI.EVALUATE."""
    unsupported_arguments = list(
        dict.fromkeys(
            match.group(1).lower()
            for _, top_masked_arguments in evaluate_calls
            for match in _UNSUPPORTED_EVALUATE_COVARIATE_RE.finditer(top_masked_arguments)
        )
    )
    if not unsupported_arguments:
        return None
    argument_label = ", ".join(f"`{name}`" for name in unsupported_arguments)
    return ForecastingFinding(
        severity=SEVERITY_ERROR,
        rule=RULE_AI_EVALUATE_UNSUPPORTED_COVARIATES,
        message=(
            f"`AI.EVALUATE` does not accept {argument_label}; its TimesFM branch supports "
            "univariate `data_col` only."
        ),
        remediation=(
            "Mask the holdout target window to `NULL`, forecast with "
            "`AI.FORECAST(..., model => 'TimesFM 3.0')`, and score predictions against "
            "actuals with `ML.METRICS(task_type => 'regression', ...)` (see walkthrough "
            "`timesfm_backtesting`)."
        ),
    )


def review_forecasting_sql(
    masked_sql: str,
    detected_symbols: Sequence[str],
    extract_call_arguments: CallArgumentExtractor,
) -> list[ForecastingFinding]:
    """Run static TimesFM and forecasting SQL guardrails."""
    symbol_set = frozenset(detected_symbols)
    calls_by_function: dict[str, Sequence[tuple[str, str]]] = {
        name: extract_call_arguments(name) if name in symbol_set else ()
        for name in _TIMESFM_FUNCTIONS
    }
    evaluate_calls = calls_by_function["AI.EVALUATE"]
    calls_by_function["AI.EVALUATE"] = tuple(
        pair for pair in evaluate_calls if is_forecast_evaluate_call(*pair)
    )
    candidates = (
        _check_unpinned_timesfm_models(calls_by_function),
        _check_evaluate_status_empty_string(masked_sql),
        _check_evaluate_unsupported_covariates(evaluate_calls),
    )
    return [finding for finding in candidates if finding is not None]
