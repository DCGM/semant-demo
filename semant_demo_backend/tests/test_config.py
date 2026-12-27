"""Each setting has one effective source: one assignment, one environment variable."""
import ast
import inspect
import textwrap
from collections import Counter
from pathlib import Path

import pytest

from semant_demo.config import DEFAULT_SEARCH_HYBRID_ALPHA, Config


def _config_init_tree() -> ast.FunctionDef:
    source = textwrap.dedent(inspect.getsource(Config.__init__))
    return ast.parse(source).body[0]


def test_each_setting_is_assigned_once():
    assigned = Counter(
        target.attr
        for node in ast.walk(_config_init_tree())
        if isinstance(node, ast.Assign)
        for target in node.targets
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self"
    )
    duplicated = {name: count for name, count in assigned.items() if count > 1}
    assert assigned, "no settings found; test is not inspecting Config"
    assert duplicated == {}


def test_each_environment_variable_is_read_once():
    read = Counter(
        node.args[0].value
        for node in ast.walk(_config_init_tree())
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "get"
        and node.args
        and isinstance(node.args[0], ast.Constant)
    )
    duplicated = {name: count for name, count in read.items() if count > 1}
    assert read, "no environment reads found; test is not inspecting Config"
    assert duplicated == {}


def test_explicit_environ_ignores_process_environment(monkeypatch):
    monkeypatch.setenv("TOPICER_URL", "http://from-process-env")
    monkeypatch.setenv("SQL_DB_URL", "sqlite+aiosqlite:///from-process-env.db")

    config = Config(environ={})

    assert config.TOPICER_URL == "http://topicer:8089"
    assert config.SQL_DB_URL == "sqlite+aiosqlite:///tasks.db"


def test_default_constructor_reads_process_environment(monkeypatch):
    monkeypatch.setenv("SQL_DB_URL", "sqlite+aiosqlite:///from-process-env.db")

    assert Config().SQL_DB_URL == "sqlite+aiosqlite:///from-process-env.db"


def test_topicer_defaults():
    config = Config(environ={})

    assert config.TOPICER_URL == "http://topicer:8089"
    assert config.TOPICER_CONFIG_NAME == "llm-openrouter"
    assert config.TOPICER_TIMEOUT == 600.0
    assert not hasattr(config, "TOPICER_READ_WRITE_TIMEOUT")


@pytest.mark.parametrize(
    ("env_name", "raw_value", "attribute", "expected"),
    [
        ("SQL_DB_URL", "sqlite+aiosqlite:////tmp/x.db", "SQL_DB_URL", "sqlite+aiosqlite:////tmp/x.db"),
        ("JWT_SECRET", "s3cret", "JWT_SECRET", "s3cret"),
        ("TOPICER_URL", "http://t:1", "TOPICER_URL", "http://t:1"),
        ("TOPICER_CONFIG_NAME", "cfg", "TOPICER_CONFIG_NAME", "cfg"),
        ("TOPICER_TIMEOUT", "12.5", "TOPICER_TIMEOUT", 12.5),
        ("WEAVIATE_HOST", "w", "WEAVIATE_HOST", "w"),
        ("WEAVIATE_REST_PORT", "18080", "WEAVIATE_REST_PORT", 18080),
        ("WEAVIATE_GRPC_PORT", "15051", "WEAVIATE_GRPC_PORT", 15051),
        ("ALLOWED_ORIGIN", "http://ui", "ALLOWED_ORIGIN", "http://ui"),
        ("RAG_CONFIGS_PATH", "/rag", "RAG_CONFIGS_PATH", "/rag"),
    ],
)
def test_environment_variable_sets_setting(env_name, raw_value, attribute, expected):
    assert getattr(Config(environ={env_name: raw_value}), attribute) == expected


def test_model_choice_is_not_configured_per_feature():
    # Models come only from the tier catalog (LLM_MODELS_CONFIG).
    config = Config(environ={})

    assert config.LLM_MODELS_CONFIG.endswith("llm_models.yaml")
    for retired in ("OPENAI_MODEL", "OLLAMA_MODEL", "GOOGLE_MODEL", "MODEL_TEMPERATURE",
                    "SPAN_CHAT_API_KEY", "SPAN_CHAT_API_URL", "SPAN_CHAT_MODEL"):
        assert not hasattr(config, retired)


@pytest.mark.parametrize("environ", [{}, {"FEEDBACK_LOG_PATH": ""}])
def test_unset_or_empty_feedback_log_path_uses_the_default(environ):
    config = Config(environ=environ)

    assert config.FEEDBACK_LOG_PATH.endswith("feedback.log.jsonl")
    assert Path(config.FEEDBACK_LOG_PATH).is_absolute()


def test_feedback_log_path_is_read_from_the_environment():
    assert Config(environ={"FEEDBACK_LOG_PATH": "/data/feedback.jsonl"}).FEEDBACK_LOG_PATH == "/data/feedback.jsonl"


@pytest.mark.parametrize("environ, expected", [
    ({}, DEFAULT_SEARCH_HYBRID_ALPHA),
    ({"SEARCH_HYBRID_ALPHA": ""}, DEFAULT_SEARCH_HYBRID_ALPHA),
    ({"SEARCH_HYBRID_ALPHA": "  "}, DEFAULT_SEARCH_HYBRID_ALPHA),
    ({"SEARCH_HYBRID_ALPHA": "0"}, 0.0),
    ({"SEARCH_HYBRID_ALPHA": "1"}, 1.0),
    ({"SEARCH_HYBRID_ALPHA": " 0.5 "}, 0.5),
])
def test_search_hybrid_alpha_is_read_or_defaults(environ, expected):
    assert Config(environ=environ).SEARCH_HYBRID_ALPHA == expected


def test_the_hybrid_alpha_default_is_the_benchmark_choice():
    # 0.75 from the search relevance benchmark (#883, #892); a change needs new evidence.
    assert DEFAULT_SEARCH_HYBRID_ALPHA == 0.75


@pytest.mark.parametrize("value", ["many", "0,5", "nan", "inf", "-inf", "-0.1", "1.01"])
def test_an_invalid_search_hybrid_alpha_stops_the_configuration(value):
    # A mistyped weight must not silently change every ranking (#892).
    with pytest.raises(ValueError, match="SEARCH_HYBRID_ALPHA"):
        Config(environ={"SEARCH_HYBRID_ALPHA": value})
