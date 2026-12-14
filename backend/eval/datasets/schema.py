"""Pydantic schema and constants for the RAG evaluation test set (TASK-09).

The schema mirrors `docs/EVALUATION.md` § 3. Ground-truth contexts are verbatim
document excerpts (never chunk ids) so the dataset stays neutral across chunking
methods.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class QuestionType(StrEnum):
    """Supported question categories."""

    FACTUAL = "factual"
    PROCEDURAL = "procedural"
    MULTI_HOP = "multi_hop"
    TABULAR = "tabular"
    UNANSWERABLE = "unanswerable"


class Split(StrEnum):
    """Dev/test split of an item."""

    DEV = "dev"
    TEST = "test"


# Target proportions from docs/EVALUATION.md § 3 (sums to 1.0).
TYPE_PROPORTIONS: dict[QuestionType, float] = {
    QuestionType.FACTUAL: 0.40,
    QuestionType.PROCEDURAL: 0.20,
    QuestionType.MULTI_HOP: 0.20,
    QuestionType.TABULAR: 0.10,
    QuestionType.UNANSWERABLE: 0.10,
}

QUESTION_ORDER: tuple[QuestionType, ...] = (
    QuestionType.FACTUAL,
    QuestionType.PROCEDURAL,
    QuestionType.MULTI_HOP,
    QuestionType.TABULAR,
    QuestionType.UNANSWERABLE,
)

UNANSWERABLE_REFERENCE = (
    "Informasi tersebut tidak diatur dalam korpus peraturan akademik yang tersedia."
)


class QuestionItem(BaseModel):
    """One validated test-set item (`docs/EVALUATION.md` § 3).

    Attributes mirror the JSON example in the spec. ``unanswerable`` items may
    omit contexts and source documents because the reference answer is a refusal.
    """

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    id: str = Field(pattern=r"^Q\d{3,}$")
    split: Split
    type: QuestionType
    question: str = Field(min_length=10, max_length=500)
    reference: str = Field(min_length=10, max_length=2000)
    reference_contexts: list[str] = Field(default_factory=list)
    source_docs: list[str] = Field(default_factory=list)
    source_pasal: list[str] = Field(default_factory=list)
    validated: bool

    @model_validator(mode="after")
    def _require_grounding(self) -> QuestionItem:
        """Answerable items must carry contexts and sources."""
        if self.type is QuestionType.UNANSWERABLE:
            return self
        if not self.reference_contexts:
            raise ValueError("answerable item needs at least one reference context")
        if not self.source_docs:
            raise ValueError("answerable item needs at least one source document")
        return self
