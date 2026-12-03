"""Document summarization (#249): the prompt of a summary of a document's chunks, which the
document chat streams (#651, ``features/chat/service.py``).

Deliberately not a subclass of ``SearchResultsSummarizer`` (``features/summarization/base.py``):
every one of its abstract methods takes a search ``query`` as a required first argument, and a
document summary has none. It shares its prompt rendering with
``TemplatedSearchResultsSummarizer`` (``templated.py``) via ``TemplateGenerationMixin``.
"""
from typing import Optional, Sequence

from classconfig import ConfigurableFactory, ConfigurableMixin, ConfigurableValue
from classconfig.configurable import CreatableMixin
from ruamel.yaml.scalarstring import LiteralScalarString

from semant_demo.features.documents.schemas import DocumentChunk
from semant_demo.features.summarization.schemas import SummaryLength
from semant_demo.features.summarization.templated import ModelOptions, SummaryInput, SummaryLengths, \
    TemplateGenerationMixin
from semant_demo.utils.template import Template, TemplateTransformer


class TemplatedDocumentSummarizer(TemplateGenerationMixin, ConfigurableMixin, CreatableMixin):
    """
    The summary prompt of a document from a (possibly truncated) sequence of its chunks.
    Prompts and options come from the configuration; the model is the ``document_summary``
    feature's tier.

    Chunks are labelled ``[docN]`` in the prompt (N = 1-based position in ``chunks``), the
    same citation convention ``TemplatedSearchResultsSummarizer`` uses (and the one the e2e
    fake LLM provider recognizes): the caller builds citations from the same chunk order it
    passed in, so citation N always refers to ``chunks[N - 1]``.
    """

    chunk_limit: int = ConfigurableValue(
        user_default=40,
        desc="Maximum number of chunks summarized for one document: longer documents are "
             "summarized from their first chunk_limit chunks in the collection, in document order. "
             "At most 200 (the most chunks the document chat reads at once; a larger value "
             "is used as 200), and the chunks must also fit the document_summary feature's "
             "max_input_tokens, as the summary is not cut to fit: about 40 at the default limit."
    )

    gen_summary_model_options: ModelOptions = ConfigurableFactory(
        ModelOptions,
        desc="Model options for document summary generation."
    )
    gen_summary_error_summary: str = ConfigurableValue(
        user_default="N/A",
        desc="Unused since the document summary is streamed by the document chat (#651), which "
             "reports a failure as an error; kept so existing configurations still load.",
        voluntary=True
    )
    gen_summary_lengths: SummaryLengths = ConfigurableValue(
        user_default={"default": "short", "short": 150, "detailed": 400},
        desc="Length levels of the document summary: short and detailed are word limits given to the prompts "
             "as brevity (the token limit stays max_completion_tokens of the model options, or the feature's "
             "max_output_tokens). default is the level used when a request names none (short when omitted), "
             "i.e. by API clients that omit length. The frontend panels always send the level the user sees "
             "(Short initially), so this default does not change them.",
        transform=SummaryLengths.model_validate,
        voluntary=True
    )
    gen_summary_system_prompt: Template = ConfigurableValue(
        user_default=LiteralScalarString("""Jsi asistent pro sumarizaci historických dokumentů.
Dostaneš úryvky (chunky) jednoho dokumentu v pořadí, v jakém se v dokumentu vyskytují; každý je označen unikátním ID jako [doc1], [doc2], … [docN].
Tvým úkolem je vytvořit jediný, souvislý souhrn celého dokumentu, který pokryje jeho klíčové body.
Po každém faktu, který z úryvku získáš, připoj ID daného úryvku v hranatých závorkách – například: „Obec byla založena v roce 1850 [doc2].“
Pokud stejný fakt podporuje více úryvků, uveď všechna jejich ID: „Kronikář zaznamenal neúrodu [doc1][doc3].“
Nikdy neslučuj více id do jednoho, jako [doc2-4] nebo [doc2, doc3, doc4], ale vždy je uváděj jednotlivě.
Nevymýšlej žádná fakta, která v úryvcích nejsou. Pokud je dokument zkrácen jen na jeho první úryvky, shrň pouze to, co je v nich obsaženo, a nepředstírej znalost zbytku dokumentu.
{% if length == "detailed" %}Piš přehledně a podrobně: rozveď jednotlivé části dokumentu a uveď i méně významné, ale zajímavé informace.{% else %}Piš přehledně a stručně, uveď jen nejdůležitější body.{% endif %}
{% if brevity %}Souhrn by neměl být delší než {{ brevity }} slov.{% endif %}
Odpověz pouze souhrnem, bez dalších komentářů nebo úvodních frází.
"""),
        desc="System prompt for document summary generation.",
        transform=TemplateTransformer()
    )
    gen_summary_prompt: Template = ConfigurableValue(
        user_default=LiteralScalarString("""Vytvoř souhrn následujícího dokumentu{% if document_title %} s názvem "{{ document_title }}"{% endif %}.

{% for chunk in chunks %}
[doc{{ loop.index }}] {{ chunk.text }}
{% endfor %}
"""),
        desc="Prompt for document summary generation.",
        transform=TemplateTransformer()
    )

    def summary_input(self, chunks: Sequence[DocumentChunk], document_title: Optional[str] = None,
                      length: Optional[SummaryLength] = None) -> SummaryInput:
        """
        The summary of a document from ``chunks`` (already cut by the caller to ``chunk_limit``,
        in document order; ``[docN]`` is ``chunks[N - 1]``) as the document chat streams it (#651):
        the configured prompts and length level, the ``document_summary`` tier.

        There is no caller-supplied prompt override: nothing in the API lets a client set one
        (#358 review).

        :param document_title: optional document title given to the model for context
        :param length: length level of the summary; None for the configured default
        """
        level, words = self.gen_summary_lengths.resolve(length)
        return SummaryInput.of("document_summary",
                               self._messages(self.gen_summary_system_prompt, self.gen_summary_prompt,
                                              {"chunks": chunks, "document_title": document_title,
                                               "length": level.value, "brevity": words}),
                               self.gen_summary_model_options)


def load_document_summarizer(path: str) -> TemplatedDocumentSummarizer:
    """The document summarizer configured in the YAML file at ``path``."""
    return TemplatedDocumentSummarizer.create(path)
