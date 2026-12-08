from decimal import Decimal

import pytest

from tools.calculator import CalculatorError, calculate


@pytest.mark.parametrize(("expression", "expected"), [
    ("(18 + 6) * 3", "72"),
    ("2 ** 8 - 6 % 4", "254"),
    ("0.1 + .2", "0.3"),
    ("-4 / 8", "-0.5"),
    ("2 ** -3", "0.125"),
])
def test_calculation(expression, expected):
    assert calculate(expression) == Decimal(expected)


@pytest.mark.parametrize("expression", [
    "__import__('os')", "open('file')", "(1).__class__", "1 // 2", "1/0", "5 % 0",
    "10 ** (10 ** 10)", "2 ** 0.5", "9" * 257, "(" * 17 + "1" + ")" * 17,
    "1+" * 32 + "1", "((1+2)", "0x10", "1e9",
])
def test_unsafe_or_unsupported_expression(expression):
    with pytest.raises(CalculatorError):
        calculate(expression)
