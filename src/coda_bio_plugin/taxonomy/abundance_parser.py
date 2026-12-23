"""Parse the compact single-profile taxonomy abundance TSV.

Each data row supplies non-overlapping abundance mass. Source records
are preserved as terminal nodes so duplicate taxon-only lineages can
aggregate without losing reported values or source locations.
"""

import csv
import io
import math
from typing import cast

from ..community.model import (
    AbundanceDenominator,
    AbundanceObservation,
    AbundanceUnit,
    ProfileCompleteness,
    ProfileProvenance,
    SourceLocation,
    TaxonomyNode,
    TaxonomyProfile,
    TaxonomyRank,
)
from ..community.validation import validate_profile
from .tsv import TsvReader, parse_metadata

FORMAT = "bio.taxonomy_abundance"


class TaxonomyAbundanceParseError(ValueError):
    """The compact taxonomy abundance input is malformed."""


def _error(message: str) -> TaxonomyAbundanceParseError:
    return TaxonomyAbundanceParseError(f"{FORMAT}: {message}")


def _choice(
    metadata: dict[str, str],
    key: str,
    choices: tuple[str, ...],
) -> str:
    value = metadata[key]
    if value not in choices:
        raise _error(f"{key} must be one of {choices!r}, got {value!r}")
    return value


def _rank_keys(metadata: dict[str, str]) -> tuple[str, ...]:
    ranks = tuple(part.strip() for part in metadata["ranks"].split(","))
    if any(not rank for rank in ranks):
        raise _error("ranks must contain nonempty comma-separated rank keys")
    if len(set(ranks)) != len(ranks):
        raise _error("ranks contains duplicate keys")
    if {"feature_id", "abundance"} & set(ranks):
        raise _error("rank keys must not use reserved column names")
    return ranks


def _header(
    reader: TsvReader,
    ranks: tuple[str, ...],
    offset: int,
) -> tuple[list[str], bool]:
    try:
        header = next(reader)
    except StopIteration as exc:
        raise _error("missing TSV header") from exc

    if len(header) != len(set(header)):
        raise _error(f"line {offset + 1}: duplicate header columns")

    required = {*ranks, "abundance"}
    permitted = required | {"feature_id"}
    missing = sorted(required - set(header))
    extra = sorted(set(header) - permitted)

    if missing or extra:
        raise _error(
            f"invalid header; missing columns: {missing!r}; unknown columns: {extra!r}"
        )
    return header, "feature_id" in header


def _value(raw: str, line: int) -> float | None:
    if not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise _error(f"line {line}: invalid abundance {raw!r}") from exc
    if not math.isfinite(value) or value < 0:
        raise _error(f"line {line}: abundance must be finite and non-negative")
    return value


def _taxon_path(
    row: dict[str, str],
    ranks: tuple[str, ...],
    nodes: list[TaxonomyNode],
    identities: dict[tuple[str, str, str], str],
) -> str:
    parent_id = "root"

    for rank in ranks:
        label = row[rank].strip()
        if not label:
            continue

        identity = (parent_id, rank, label)
        node_id = identities.get(identity)
        if node_id is None:
            node_id = f"taxon-{len(identities) + 1}"
            identities[identity] = node_id
            nodes.append(
                TaxonomyNode(
                    node_id=node_id,
                    parent_id=parent_id,
                    label=label,
                    kind="taxon",
                    rank=rank,
                )
            )
        parent_id = node_id

    return parent_id


def _terminal(
    row: dict[str, str],
    *,
    has_features: bool,
    parent_id: str,
    record_number: int,
    line: int,
    feature_ids: set[str],
) -> TaxonomyNode:
    if not has_features:
        return TaxonomyNode(
            node_id=f"record-{record_number}",
            parent_id=parent_id,
            label=f"Source record {record_number}",
            kind="record",
        )

    feature_id = row["feature_id"].strip()
    if not feature_id:
        raise _error(f"line {line}: feature_id must not be empty")
    if feature_id in feature_ids:
        raise _error(f"line {line}: duplicate feature_id {feature_id!r}")
    feature_ids.add(feature_id)

    return TaxonomyNode(
        node_id=f"feature-{record_number}",
        parent_id=parent_id,
        label=feature_id,
        kind="feature",
        feature_id=feature_id,
    )


def _rows(
    reader: TsvReader,
    header: list[str],
    ranks: tuple[str, ...],
    has_features: bool,
    offset: int,
) -> tuple[tuple[TaxonomyNode, ...], tuple[AbundanceObservation, ...]]:
    nodes = [
        TaxonomyNode(
            node_id="root",
            parent_id=None,
            label="All supplied records",
            kind="root",
        )
    ]
    observations: list[AbundanceObservation] = []
    identities: dict[tuple[str, str, str], str] = {}
    feature_ids: set[str] = set()

    for record_number, fields in enumerate(reader, start=1):
        line = offset + reader.line_num
        if len(fields) != len(header):
            raise _error(
                f"line {line}: expected {len(header)} fields, got {len(fields)}"
            )

        row = dict(zip(header, fields, strict=True))
        parent_id = _taxon_path(row, ranks, nodes, identities)
        terminal = _terminal(
            row,
            has_features=has_features,
            parent_id=parent_id,
            record_number=record_number,
            line=line,
            feature_ids=feature_ids,
        )
        nodes.append(terminal)
        observations.append(
            AbundanceObservation(
                node_id=terminal.node_id,
                kind="direct",
                value=_value(row["abundance"], line),
                source_text=row["abundance"],
                location=SourceLocation(
                    line=line,
                    record_id=terminal.feature_id,
                ),
            )
        )

    return tuple(nodes), tuple(observations)


def parse_taxonomy_abundance(text: str) -> TaxonomyProfile:
    """Parse a UTF-8-decoded compact single-profile TSV.

    Column order is unrestricted. Taxonomy columns are interpreted only
    according to the required ranks metadata.

    Fraction and percent observations are bounded individually by shared
    validation. Profile totals are not silently normalized.
    """
    metadata, body, offset = parse_metadata(text, error=_error)
    ranks = _rank_keys(metadata)

    units = cast(
        AbundanceUnit,
        _choice(metadata, "units", ("fraction", "percent", "count")),
    )
    denominator = cast(
        AbundanceDenominator,
        _choice(
            metadata,
            "denominator",
            (
                "all_reads",
                "classified_reads",
                "profiled_organisms",
                "supplied_features",
                "unknown",
            ),
        ),
    )
    completeness = cast(
        ProfileCompleteness,
        _choice(
            metadata,
            "completeness",
            ("complete", "subset", "unknown"),
        ),
    )

    reader = csv.reader(
        io.StringIO(body, newline=""),
        delimiter="\t",
        strict=True,
    )
    try:
        header, has_features = _header(reader, ranks, offset)
        nodes, observations = _rows(
            reader,
            header,
            ranks,
            has_features,
            offset,
        )
    except csv.Error as exc:
        raise _error(f"line {offset + reader.line_num}: malformed TSV: {exc}") from exc

    profile = TaxonomyProfile(
        ranks=tuple(
            TaxonomyRank(key=rank, label=rank.replace("_", " ").capitalize())
            for rank in ranks
        ),
        nodes=nodes,
        observations=observations,
        units=units,
        denominator=denominator,
        completeness=completeness,
        provenance=ProfileProvenance(
            format=FORMAT,
            metadata=tuple(metadata.items()),
        ),
    )
    validate_profile(profile)
    return profile
