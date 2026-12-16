import pytest

from coda_bio_plugin.shared.numbers import format_table_value


@pytest.mark.parametrize(
    ("text", "digits", "expected"),
    [
        ("12.3456", None, "12.3456"),
        (" 12.3456 ", None, " 12.3456 "),
        ("12.3456", 2, "12.35"),
        ("12.3", 2, "12.30"),
        ("12.6", 0, "13"),
        ("12345", 2, "12345"),
        ("1.234e-2", 3, "0.012"),
        ("-12.3456", 2, "-12.35"),
        ("-0.004", 2, "0.00"),
        ("Unavailable", 2, "Unavailable"),
        ("100-150", 2, "100-150"),
        ("10 + 2 part", 2, "10 + 2 part"),
        ("", 2, ""),
    ],
)
def test_format_table_value(
    text: str,
    digits: int | None,
    expected: str,
) -> None:
    assert format_table_value(text, digits) == expected
