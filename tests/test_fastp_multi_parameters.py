"""Multi-fastp parameter selection and validation."""

from types import SimpleNamespace
from typing import cast
from unittest.mock import Mock

import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.context import RenderContext

from coda_bio_plugin.fastp.multi_parameters import parse_multi_parameters


def make_context() -> tuple[RenderContext, Mock]:
    store = Mock()
    store.manifest = SimpleNamespace(dimensions={})
    return cast(RenderContext, SimpleNamespace(store=store)), store


def parameters() -> dict[str, JsonValue]:
    return {
        "artifact": "org.example.fastp.{sample}",
        "dimension": "sample",
        "axis": [
            {"value": "Sample B", "token": "sample-b"},
            {"value": "Sample A", "token": "sample-a"},
        ],
    }


def test_explicit_axis_preserves_order_and_defaults() -> None:
    context, store = make_context()
    spec = parse_multi_parameters(
        context,
        "bio.fastp_multi_overview",
        parameters(),
        supports_table=False,
    )

    assert [sample.artifact_type for sample in spec.samples] == [
        "org.example.fastp.sample-b",
        "org.example.fastp.sample-a",
    ]
    assert [sample.binding.value for sample in spec.samples] == [
        "Sample B",
        "Sample A",
    ]
    assert spec.section is None
    assert spec.caption is None
    assert not spec.include_table
    assert spec.max_visible_rows is None
    assert spec.copy_rows == "all"
    store.require.assert_not_called()
    assert spec.round_digits is None
    assert spec.selection.round_digits is None


def test_curve_parameters() -> None:
    context, store = make_context()
    values = parameters()
    values.update(
        {
            "section": "read1_after_filtering",
            "include_table": True,
            "max_visible_rows": 12,
            "copy_rows": "visible",
            "caption": "After filtering.",
        }
    )
    spec = parse_multi_parameters(
        context,
        "bio.fastp_multi_quality_curves",
        values,
        supports_table=True,
        requires_section=True,
    )

    assert spec.section == "read1_after_filtering"
    assert spec.include_table
    assert spec.max_visible_rows == 12
    assert spec.copy_rows == "visible"
    assert spec.caption == "After filtering."
    store.require.assert_not_called()


@pytest.mark.parametrize("section", [None, "", "read1", True, 1])
def test_invalid_read_section(section: JsonValue) -> None:
    context, store = make_context()
    values = parameters()
    values["section"] = section
    with pytest.raises(ValueError, match="section"):
        parse_multi_parameters(
            context,
            "bio.fastp_multi_quality_curves",
            values,
            supports_table=True,
            requires_section=True,
        )
    store.require.assert_not_called()


def test_missing_read_selection_defaults_to_before_filtering() -> None:
    context, store = make_context()
    spec = parse_multi_parameters(
        context,
        "bio.fastp_multi_content_curves",
        parameters(),
        supports_table=True,
        requires_section=True,
    )

    assert spec.section is None
    assert spec.stage == "before_filtering"
    assert not spec.include_per_base
    store.require.assert_not_called()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("section", "read1_after_filtering"),
        ("include_table", True),
        ("unsupported", True),
    ],
)
def test_table_only_components_reject_unsupported_parameters(
    name: str,
    value: JsonValue,
) -> None:
    context, store = make_context()
    values = parameters()
    values[name] = value
    with pytest.raises(ValueError):
        parse_multi_parameters(
            context,
            "bio.fastp_multi_overview",
            values,
            supports_table=False,
        )
    store.require.assert_not_called()


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("max_visible_rows", True),
        ("max_visible_rows", 0),
        ("max_visible_rows", -1),
        ("max_visible_rows", "12"),
        ("copy_rows", "invalid"),
        ("round_digits", True),
        ("round_digits", False),
        ("round_digits", -1),
        ("round_digits", 2.5),
        ("round_digits", "2"),
    ],
)
def test_invalid_table_policies(
    name: str,
    value: JsonValue,
) -> None:
    context, store = make_context()
    values = parameters()
    values[name] = value
    with pytest.raises(ValueError, match=name):
        parse_multi_parameters(
            context,
            "bio.fastp_multi_overview",
            values,
            supports_table=False,
        )
    store.require.assert_not_called()


def test_duplicate_expanded_addresses() -> None:
    context, store = make_context()
    values = parameters()
    values["artifact"] = "org.example.fastp.{sample.value}"
    values["axis"] = [
        {"value": "A B", "token": "sample-a"},
        {"value": "A B", "token": "sample-b"},
    ]
    # The axis validator or address validator must reject this selection.
    with pytest.raises(ValueError):
        parse_multi_parameters(
            context,
            "bio.fastp_multi_overview",
            values,
            supports_table=False,
        )
    store.require.assert_not_called()


@pytest.mark.parametrize("stage", [None, "", "before", True, 1])
def test_invalid_stage(stage: JsonValue) -> None:
    context, store = make_context()
    values = parameters()
    values["stage"] = stage

    with pytest.raises(ValueError, match="stage"):
        parse_multi_parameters(
            context,
            "bio.fastp_multi_quality_curves",
            values,
            supports_table=True,
            requires_section=True,
            supports_per_base=True,
        )

    store.require.assert_not_called()


@pytest.mark.parametrize("stage", ["before_filtering", "after_filtering"])
def test_stage_selection(stage: str) -> None:
    context, store = make_context()
    values = parameters()
    values["stage"] = stage

    spec = parse_multi_parameters(
        context,
        "bio.fastp_multi_quality_curves",
        values,
        supports_table=True,
        requires_section=True,
        supports_per_base=True,
    )

    assert spec.section is None
    assert spec.stage == stage
    assert not spec.include_per_base
    store.require.assert_not_called()


def test_section_and_stage_are_mutually_exclusive() -> None:
    context, store = make_context()
    values = parameters()
    values.update(
        {
            "section": "read1_after_filtering",
            "stage": "after_filtering",
        }
    )

    with pytest.raises(ValueError, match="either 'section' or 'stage'"):
        parse_multi_parameters(
            context,
            "bio.fastp_multi_quality_curves",
            values,
            supports_table=True,
            requires_section=True,
        )

    store.require.assert_not_called()


@pytest.mark.parametrize("digits", [0, 2])
def test_round_digits_reaches_wrapper(digits: int) -> None:
    ctx, store = make_context()
    values = parameters()
    values["round_digits"] = digits

    result = parse_multi_parameters(
        ctx,
        "test.component",
        values,
        supports_table=True,
    )

    assert result.selection.round_digits == digits
    assert result.round_digits == digits
