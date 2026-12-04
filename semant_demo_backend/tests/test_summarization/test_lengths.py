"""Summary length levels (#360): configuration, both summarizers and the chat routes that stream them (#651)."""
from types import SimpleNamespace

import pytest
import yaml
from asgi_lifespan import LifespanManager
from classconfig.configurable import ConfigError
from httpx import ASGITransport, AsyncClient

from semant_demo.config import SCRIPT_PATH
from semant_demo.features.search.schemas import SearchRequest
from semant_demo.features.summarization.document import TemplatedDocumentSummarizer, load_document_summarizer
from semant_demo.features.summarization.schemas import SummaryLength
from semant_demo.features.summarization.templated import SummaryLengths, TemplatedSearchResultsSummarizer, \
    load_summarizer
from semant_demo.main import create_app
from semant_demo.routes.dependencies import get_llm, get_search_backends, get_summarizer_loader
from semant_demo.utils.template import Template
from tests.app_support import make_test_config, offline_weaviate
from tests.auth_support import auth_headers, register
from tests.fakes import FakeLlm
from tests.test_search_service import FakeChunks, backends as search_backends
from tests.test_summarization import test_document_service as documents
from tests.test_summarization.test_service import results

CONFIGS = SCRIPT_PATH / "configs"
LENGTHS = {"default": "short", "short": 50, "detailed": 250}
# Echoes what the prompts get, so a test can see the chosen level without depending on the wording.
ECHO = Template("length={{ length }} brevity={{ brevity }}")


def search_summarizer(llm, lengths=LENGTHS) -> TemplatedSearchResultsSummarizer:
    summarizer = load_summarizer(str(CONFIGS / "search_summarizer.yaml"), llm)
    summarizer.gen_results_summary_lengths = SummaryLengths.model_validate(lengths)
    summarizer.gen_results_summary_system_prompt = ECHO
    return summarizer


def document_summarizer(lengths=LENGTHS) -> TemplatedDocumentSummarizer:
    summarizer = load_document_summarizer(str(CONFIGS / "document_summarizer.yaml"))
    summarizer.gen_summary_lengths = SummaryLengths.model_validate(lengths)
    summarizer.gen_summary_system_prompt = ECHO
    return summarizer


def sent(llm) -> str:
    """The system prompt of the only model call."""
    [(_, messages, _)] = llm.calls
    return messages[0]["content"]


SUMMARIZERS = [
    (TemplatedSearchResultsSummarizer, "search_summarizer.yaml", "gen_results_summary"),
    (TemplatedDocumentSummarizer, "document_summarizer.yaml", "gen_summary"),
]


def write_config(tmp_path, name: str, change) -> str:
    """The bundled configuration ``name`` changed by ``change`` (a function of the loaded YAML)."""
    config = yaml.safe_load((CONFIGS / name).read_text())
    change(config)
    path = tmp_path / name
    path.write_text(yaml.safe_dump(config, allow_unicode=True))
    return str(path)


@pytest.mark.parametrize("cls, name, prefix", SUMMARIZERS)
def test_bundled_length_levels(cls, name, prefix):
    lengths: SummaryLengths = getattr(cls.create(str(CONFIGS / name)), f"{prefix}_lengths")

    assert lengths.default == SummaryLength.short
    assert lengths.short < lengths.detailed


@pytest.mark.parametrize("cls, name, prefix", SUMMARIZERS)
def test_a_configuration_from_before_length_levels_loads_with_the_defaults(tmp_path, cls, name, prefix):
    def before_360(config):
        del config[f"{prefix}_lengths"]

    summarizer = cls.create(write_config(tmp_path, name, before_360))

    assert getattr(summarizer, f"{prefix}_lengths").resolve(None)[0] == SummaryLength.short


@pytest.mark.parametrize("cls, name, prefix", SUMMARIZERS)
def test_a_malformed_length_level_fails_at_load(tmp_path, cls, name, prefix):
    def malformed(config):
        config[f"{prefix}_lengths"]["short"] = 0

    with pytest.raises(ConfigError, match="short"):
        cls.create(write_config(tmp_path, name, malformed))


def test_the_token_limit_is_the_model_options_for_every_level():
    # The level sets only the word limit; the token limit stays a safety limit (#441 review).
    search = search_summarizer(FakeLlm())
    search.gen_results_summary_model_options.max_completion_tokens = 700
    document = document_summarizer()
    document.gen_summary_model_options.max_completion_tokens = 900
    hits = results("Lhota.").results

    for length in SummaryLength:
        assert search.results_summary_input("q", hits, length).max_tokens == 700
        assert document.summary_input(hits, length=length).max_tokens == 900


@pytest.mark.parametrize("length, expected", [
    (None, "length=short brevity=50"),
    (SummaryLength.short, "length=short brevity=50"),
    (SummaryLength.detailed, "length=detailed brevity=250"),
])
def test_the_results_summary_follows_the_length_level(length, expected):
    summary = search_summarizer(FakeLlm()).results_summary_input("q", results("Jan Novák.").results, length)

    assert summary.messages[0]["content"] == expected


def test_the_configured_default_level_is_used_when_none_is_requested():
    summarizer = search_summarizer(FakeLlm(), {**LENGTHS, "default": "detailed"})

    assert summarizer.results_summary_input("q", results("Lhota.").results).messages[0]["content"] \
        == "length=detailed brevity=250"


async def test_the_results_summary_of_a_search_uses_the_default_level():
    # A search request has no length level: its optional results summary is the configured default.
    llm = FakeLlm()
    request = SearchRequest(query="kronikář",
                            search_title_generate=False, search_summary_generate=False,
                            search_results_summary_generate=True)
    response = results("Jan Novák byl kronikář.")

    failures = await search_summarizer(llm)(request, response)

    assert failures == [] and response.results_summary == "fake reply"
    assert sent(llm) == "length=short brevity=50"


@pytest.mark.parametrize("length, expected", [
    (None, "length=short brevity=50"),
    (SummaryLength.detailed, "length=detailed brevity=250"),
])
def test_the_document_summary_follows_the_length_level(length, expected):
    summary = document_summarizer().summary_input([documents.chunk(0)], length=length)

    assert summary.messages[0]["content"] == expected


@pytest.mark.parametrize("name", ["search_summarizer.yaml", "document_summarizer.yaml"])
def test_bundled_prompts_ask_for_a_different_summary_per_level(name):
    config = yaml.safe_load((CONFIGS / name).read_text())
    prompt = next(Template(value) for key, value in config.items() if key.endswith("summary_system_prompt"))
    values = {"results": [], "chunks": [], "query": "q"}

    short = prompt.render({**values, "length": "short", "brevity": 100})
    detailed = prompt.render({**values, "length": "detailed", "brevity": 300})

    assert short != detailed
    assert "100" in short and "300" in detailed


@pytest.fixture
async def app(tmp_path):
    app = create_app(make_test_config(tmp_path), weaviate_connector=offline_weaviate)
    async with LifespanManager(app):
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            yield SimpleNamespace(app=app, client=client)


def search_summary_body(**fields) -> tuple[dict, FakeChunks]:
    hits = results("Jan Novák byl kronikář.").results
    return ({"summarize": "short", "chunk_ids": [str(h.id) for h in hits], "criteria": {"text_query": "kronikář"},
             **fields}, FakeChunks(hits))


@pytest.mark.parametrize("length, expected", [("detailed", "length=detailed brevity=250"),
                                              ("short", "length=short brevity=50")])
async def test_the_search_chat_route_passes_the_length_level(app, length, expected):
    llm = FakeLlm()
    body, chunks = search_summary_body(summarize=length)
    app.app.dependency_overrides[get_summarizer_loader] = lambda: lambda: search_summarizer(llm)
    app.app.dependency_overrides[get_search_backends] = lambda: search_backends(chunks)
    app.app.dependency_overrides[get_llm] = lambda: llm

    response = await app.client.post("/api/search/chat", json=body)

    assert response.status_code == 200, response.text
    assert sent(llm) == expected
    assert llm.operations == ["search_summary"]


async def test_an_unknown_level_is_rejected_before_any_model_call(app):
    llm = FakeLlm()
    body, chunks = search_summary_body(summarize="medium")
    app.app.dependency_overrides[get_search_backends] = lambda: search_backends(chunks)
    app.app.dependency_overrides[get_llm] = lambda: llm
    assert (await register(app.client, email="a@example.com", password="StrongPassw0rd!")).status_code == 201
    headers = await auth_headers(app.client, "a@example.com", "StrongPassw0rd!")

    search = await app.client.post("/api/search/chat", json=body)
    document = await app.client.post(
        f"/api/user_collections/{documents.COLLECTION}/documents/{documents.DOCUMENT}/chat",
        json={"summarize": "medium"}, headers=headers)

    assert (search.status_code, document.status_code) == (422, 422)
    assert llm.calls == [] and llm.operations == []
