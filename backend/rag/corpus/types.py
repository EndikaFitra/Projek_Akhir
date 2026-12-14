"""Shared data contracts for corpus normalization (TASK-02).

`normalizer.py` produces `NormalizedText`; `build.py` combines it with source metadata
into `CorpusDocument` rows written to `artifacts/corpus/documents.jsonl`.
"""

from dataclasses import dataclass, field

from pydantic import BaseModel, ConfigDict


@dataclass(frozen=True)
class NormalizationStats:
    """Structural facts detected while normalizing one document.

    Attributes:
        bab_count: Number of `BAB` headings in the output.
        pasal_numbers: Pasal numbers in output order, as strings (supports `5A`).
        inferred_pasal: Pasal numbers whose heading was absent in the source and was
            inserted by the ayat-restart rule (see PRD D6).
        pasal_gaps: Unresolved gaps in the Pasal sequence, formatted `"16->18"`.
        tables_converted: Number of HTML tables converted to text.
        headings_demoted: Number of source headings turned into plain paragraphs.
        has_preamble: Whether a `Pembukaan` section was emitted.
    """

    bab_count: int = 0
    pasal_numbers: tuple[str, ...] = ()
    inferred_pasal: tuple[str, ...] = ()
    pasal_gaps: tuple[str, ...] = ()
    tables_converted: int = 0
    headings_demoted: int = 0
    has_preamble: bool = False


@dataclass(frozen=True)
class NormalizedText:
    """Output of `normalize_markdown()` for one document.

    Attributes:
        markdown: Cleaned markdown with consistent heading hierarchy.
        first_heading: Text of the first heading in the *source* (fallback title).
        stats: Structural statistics for the QA report.
    """

    markdown: str
    first_heading: str | None = None
    stats: NormalizationStats = field(default_factory=NormalizationStats)


class CorpusDocument(BaseModel):
    """One line of `artifacts/corpus/documents.jsonl` (docs/DATA_CORPUS.md § 3)."""

    model_config = ConfigDict(extra="forbid")

    doc_id: str
    title: str
    category: str | None
    year: int | None
    source_file: str
    source_url: str | None
    sha256: str
    is_regulation: bool
    duplicate_of: str | None
    markdown: str
