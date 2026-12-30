"""Source-preserving GenBank annotation records."""

from collections import Counter
from dataclasses import dataclass
from typing import Literal

from Bio.SeqFeature import SeqFeature
from Bio.SeqRecord import SeqRecord

type Topology = Literal["linear", "circular", "not supplied"]


@dataclass(frozen=True, slots=True)
class AnnotationDiagnostic:
    """A parser or structural observation, not a biological quality score."""

    message: str
    record_index: int | None = None


@dataclass(frozen=True, slots=True)
class AnnotatedFeature:
    """One source annotation, irrespective of its number of location parts."""

    source_index: int
    source: SeqFeature

    @property
    def type(self) -> str:
        """Return the reported feature type."""
        return str(self.source.type)

    def qualifier_values(self, key: str) -> tuple[str, ...]:
        """Retain all values, including empty presence-style values."""
        return tuple(self.source.qualifiers.get(key, ()))


@dataclass(frozen=True, slots=True)
class AnnotatedRecord:
    """One source record with stable record-local feature identities."""

    source_index: int
    source: SeqRecord
    features: tuple[AnnotatedFeature, ...]

    @property
    def id(self) -> str:
        """Return the exact parsed record ID."""
        return str(self.source.id)

    @property
    def name(self) -> str:
        """Return the reported record name."""
        return str(self.source.name)

    @property
    def description(self) -> str:
        """Return the reported description."""
        return str(self.source.description)

    @property
    def length(self) -> int:
        """Return declared/parsed sequence length, or zero if absent."""
        sequence = self.source.seq
        return 0 if sequence is None else len(sequence)

    @property
    def sequence_available(self) -> bool:
        """Whether the entire sequence content is defined."""
        sequence = self.source.seq
        return sequence is not None and bool(sequence.defined)

    @property
    def topology(self) -> Topology:
        """Return reported topology without inferring it."""
        value = self.source.annotations.get("topology")
        if value == "linear":
            return "linear"
        if value == "circular":
            return "circular"
        return "not supplied"

    @property
    def feature_counts(self) -> Counter[str]:
        """Count source annotations, not drawable location parts."""
        return Counter(feature.type for feature in self.features)


@dataclass(frozen=True, slots=True)
class AnnotationCollection:
    """All records in source order, with retained diagnostics.

    Source Biopython objects are retained without transformation. Although
    these wrappers are frozen, the underlying Biopython objects are mutable
    and must be treated as read-only by consumers.
    """

    records: tuple[AnnotatedRecord, ...]
    diagnostics: tuple[AnnotationDiagnostic, ...] = ()
