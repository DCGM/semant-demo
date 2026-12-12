"""The settings of the evidence spike's model-calling methods (``configs/evidence_spike.yaml``)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from semant_demo.adapters.llm.models import ModelCatalog

QUOTES_FEATURE = "evidence_quotes"


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SentenceSimilaritySection(_Section):
    search_vectors: Path = Path("semant_demo/configs/search_vectors_qwen.yaml")
    """The application's search vectors file (relative to the backend directory)."""
    vector: str | None = None
    """A vector id of that file; None: its default."""
    margin: float = Field(0.05, ge=0)


class SpikeConfig(_Section):
    concurrency: int = Field(4, ge=1)
    sentence_similarity: SentenceSimilaritySection = SentenceSimilaritySection()
    models: dict[str, Any]
    """A model catalog (``ModelCatalog`` format) declaring ``QUOTES_FEATURE``."""

    @model_validator(mode="after")
    def _check(self) -> "SpikeConfig":
        if QUOTES_FEATURE not in self.catalog().features:
            raise ValueError(f"models does not declare {QUOTES_FEATURE}")
        return self

    def catalog(self) -> ModelCatalog:
        return ModelCatalog.from_dict(self.models)


def load_config(path: Path) -> tuple[SpikeConfig, str]:
    """The configuration and the SHA-256 of its file."""
    raw = path.read_bytes()
    return SpikeConfig.model_validate(yaml.safe_load(raw) or {}), hashlib.sha256(raw).hexdigest()
