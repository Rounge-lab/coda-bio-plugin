import pytest
from workflow_coda.artifact_store import JsonValue
from workflow_coda.theme import DEFAULT_THEME_PAIR

from coda_bio_plugin.shared.assets import core_table_assets, guard_core_table_js
from coda_bio_plugin.shared.figures import bind_theme
from coda_bio_plugin.shared.rendering import (
    caption_html,
    parse_parameters,
    parse_table_policy,
)


def test_caption_uses_caller_namespace_and_escapes_text() -> None:
    assert caption_html(None, namespace="coda-bio-example") == ""
    assert caption_html("<caption>&", namespace="coda-bio-example") == (
        '<p class="coda-bio-example__caption">&lt;caption&gt;&amp;</p>'
    )


def test_common_parameters_are_tool_independent() -> None:
    spec = parse_parameters(
        "bio.example",
        {
            "artifact": "org.example.data",
            "caption": "Author caption",
            "include_table": True,
        },
        supports_table=True,
    )
    assert spec.artifact_type == "org.example.data"
    assert spec.caption == "Author caption"
    assert spec.include_table is True


def test_table_script_activates_enhancements_without_global_guard() -> None:
    javascript = guard_core_table_js("INITIALIZE_TABLES();")

    assert javascript.startswith('document.documentElement.classList.add("coda-js");\n')
    assert javascript.count("INITIALIZE_TABLES();") == 1
    assert "document.currentScript" not in javascript
    assert "data-coda-bio-table-initialized" not in javascript
    assert "// core.table" not in javascript


def test_theme_binding_accepts_tool_supplied_presentation_updates() -> None:
    binding = bind_theme(
        DEFAULT_THEME_PAIR,
        lambda theme: ({"line.color": theme.series[0]},),
        extra_layout=lambda theme: {"shapes[0].fillcolor": theme.colors["primary"]},
    )

    for theme, style in (
        (DEFAULT_THEME_PAIR.light, binding.light),
        (DEFAULT_THEME_PAIR.dark, binding.dark),
    ):
        assert style.traces == ({"line.color": theme.series[0]},)
        assert style.layout["shapes[0].fillcolor"] == theme.colors["primary"]
        assert style.layout["font.family"] == theme.font_body
        assert "xaxis.range" not in style.layout
        assert "yaxis.range" not in style.layout


def test_rounding_is_disabled_by_default() -> None:
    policy = parse_table_policy("test.component", {})
    assert policy.round_digits is None


@pytest.mark.parametrize("digits", [None, 0, 2, 6])
def test_round_digits_policy(digits: int | None) -> None:
    policy = parse_table_policy(
        "test.component",
        {"round_digits": digits},
    )
    assert policy.round_digits == digits


@pytest.mark.parametrize("value", [True, False, -1, 2.5, "2", [], {}])
def test_invalid_round_digits_policy(value: JsonValue) -> None:
    with pytest.raises(
        ValueError,
        match=r"test\.component: parameter 'round_digits'",
    ):
        parse_table_policy(
            "test.component",
            {"round_digits": value},
        )


def test_core_table_assets_include_per_table_initialization_guard() -> None:
    css, javascript = core_table_assets()

    assert ".coda-table" in css
    guard = 'if (root.getAttribute("data-coda-table-enhanced") === "true")'
    marker = 'root.setAttribute("data-coda-table-enhanced", "true");'
    listener = 'button.addEventListener("click", function () {'

    assert guard in javascript
    assert (
        javascript.index(guard) < javascript.index(marker) < javascript.index(listener)
    )
