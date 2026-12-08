"""Bounded decimal arithmetic for numeric expressions."""

import ast
import operator
import re
from decimal import Decimal, DecimalException, localcontext


class CalculatorError(ValueError):
    pass


_OPERATORS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_NUMBER = re.compile(r"(?:\d+(?:\.\d*)?|\.\d+)")
_MAX_MAGNITUDE = Decimal("1e100")


def calculate(expression: str) -> Decimal:
    expression = expression.strip()
    if not expression or len(expression) > 256:
        raise CalculatorError("Expression must contain 1 to 256 characters.")
    if not re.fullmatch(r"[0-9.()+*/%\- \t]+", expression):
        raise CalculatorError("Only decimal arithmetic is supported.")
    try:
        tree = ast.parse(expression, mode="eval")
    except (SyntaxError, RecursionError):
        raise CalculatorError("Invalid arithmetic syntax.") from None
    if sum(1 for _ in ast.walk(tree)) > 64:
        raise CalculatorError("Expression has too many operations.")

    def evaluate(node: ast.AST, depth: int = 0) -> Decimal:
        if depth > 16:
            raise CalculatorError("Expression is nested too deeply.")
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            literal = ast.get_source_segment(expression, node) or ""
            if len(literal) > 40 or not _NUMBER.fullmatch(literal):
                raise CalculatorError("Unsupported numeric literal.")
            return Decimal(literal)
        if isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
            operand = evaluate(node.operand, depth + 1)
            return operand if isinstance(node.op, ast.UAdd) else -operand
        if isinstance(node, ast.BinOp) and type(node.op) in _OPERATORS:
            left = evaluate(node.left, depth + 1)
            right = evaluate(node.right, depth + 1)
            if isinstance(node.op, ast.Pow) and (abs(right) > 32 or right != right.to_integral_value()):
                raise CalculatorError("Exponents must be integers between -32 and 32.")
            result = _OPERATORS[type(node.op)](left, right)
            if not result.is_finite() or abs(result) > _MAX_MAGNITUDE:
                raise CalculatorError("Arithmetic result is out of bounds.")
            return result
        raise CalculatorError("Unsupported arithmetic operation.")

    # AST folds away grouping parentheses, so bound their depth explicitly.
    nesting = 0
    for char in expression:
        nesting += (char == "(") - (char == ")")
        if nesting > 16:
            raise CalculatorError("Expression is nested too deeply.")
    try:
        with localcontext(prec=28, Emax=100, Emin=-100):
            return evaluate(tree.body).normalize()
    except (DecimalException, ZeroDivisionError):
        raise CalculatorError("Undefined arithmetic or result out of bounds.") from None
