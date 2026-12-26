import pytest

from custom_components.metragen.api import MetragenApiClientError
from custom_components.metragen.api.parsers.json_values import (
    parse_json_object,
    read_integer,
    read_number,
)


@pytest.mark.parametrize(
    ("value", "number"),
    [("39150", 39150.0), (5, 5.0), (0, 0.0), ("0", 0.0), (6.1, 6.1), (" 7 ", 7.0)],
)
def test_a_number_is_read_from_text_or_json(value, number):
    assert read_number(value) == number


@pytest.mark.parametrize(
    "value",
    [None, "", " ", "n/d", True, [], {}, float("nan"), float("inf"), 10**400],
)
def test_what_is_not_a_number_is_none(value):
    assert read_number(value) is None


@pytest.mark.parametrize(("value", "number"), [(7, 7), ("7", 7), (7.5, None)])
def test_an_integer_has_no_decimals(value, number):
    assert read_integer(value) == number


@pytest.mark.parametrize(
    ("text", "message"),
    [("<html>oops</html>", "not JSON"), ("[]", "unexpected shape")],
)
def test_what_is_not_an_object_is_refused(text, message):
    with pytest.raises(MetragenApiClientError, match=f"the grid: .*{message}"):
        parse_json_object(text, "the grid")
