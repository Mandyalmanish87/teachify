"""Constrained recursive-descent AST validator & evaluator for mathematical graph expressions.

Never uses Python eval(), exec(), or dynamic code generation.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import re
from typing import Callable

MAX_EXPR_LENGTH = 160
MAX_EXPR_TOKENS = 80
MAX_AST_DEPTH = 10

_UNARY_FUNCS: dict[str, Callable[[float], float]] = {
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "exp": math.exp,
    "ln": math.log,
    "log": math.log10,
    "log10": math.log10,
    "sqrt": math.sqrt,
    "abs": abs,
}

_BINARY_FUNCS: dict[str, Callable[[float, float], float]] = {
    "min": min,
    "max": max,
}

_CONSTANTS: dict[str, float] = {
    "pi": math.pi,
    "e": math.e,
}

_TOKEN_RE = re.compile(
    r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<ident>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>[+\-*/^(),]))"
)


@dataclass(frozen=True)
class _Tok:
    kind: str
    value: str


def _tokenize(expr: str) -> list[_Tok]:
    if not isinstance(expr, str) or not expr.strip():
        raise ValueError("Mathematical expression cannot be empty.")
    if len(expr) > MAX_EXPR_LENGTH:
        raise ValueError(f"Expression exceeds maximum length ({MAX_EXPR_LENGTH} chars).")
    if "__" in expr or ";" in expr or "=" in expr:
        raise ValueError("Expression contains disallowed assignment or statement characters.")

    pos = 0
    tokens: list[_Tok] = []
    n = len(expr)
    while pos < n:
        if expr[pos].isspace():
            pos += 1
            continue
        m = _TOKEN_RE.match(expr, pos)
        if not m:
            raise ValueError(f"Unsupported character '{expr[pos]}' in math expression '{expr}'.")
        pos = m.end()
        if m.group("num") is not None:
            tokens.append(_Tok("num", m.group("num")))
        elif m.group("ident") is not None:
            tokens.append(_Tok("ident", m.group("ident")))
        else:
            op = m.group("op")
            if op == "(":
                tokens.append(_Tok("lparen", op))
            elif op == ")":
                tokens.append(_Tok("rparen", op))
            elif op == ",":
                tokens.append(_Tok("comma", op))
            else:
                tokens.append(_Tok("op", op))
        if len(tokens) > MAX_EXPR_TOKENS:
            raise ValueError(f"Expression exceeds maximum token limit ({MAX_EXPR_TOKENS}).")
    return tokens


_RESERVED_MATH_SYMBOLS = frozenset(set(_UNARY_FUNCS) | set(_BINARY_FUNCS) | set(_CONSTANTS) | {"x"})


class _Parser:
    def __init__(self, tokens: list[_Tok], allowed_vars: set[str]) -> None:
        self.tokens = tokens
        self.pos = 0
        self.allowed_vars = allowed_vars

    def _peek(self) -> _Tok | None:
        return self.tokens[self.pos] if self.pos < len(self.tokens) else None

    def _consume(self) -> _Tok:
        tok = self.tokens[self.pos]
        self.pos += 1
        return tok

    def parse(self) -> Callable[[dict[str, float]], float]:
        fn = self._parse_add_sub(0)
        if self.pos < len(self.tokens):
            raise ValueError(f"Unexpected token '{self.tokens[self.pos].value}' in math expression.")
        return fn

    def _check_depth(self, depth: int) -> None:
        if depth > MAX_AST_DEPTH:
            raise ValueError(f"Expression exceeds maximum nesting depth ({MAX_AST_DEPTH}).")

    def _parse_add_sub(self, depth: int) -> Callable[[dict[str, float]], float]:
        self._check_depth(depth)
        left = self._parse_mul_div(depth)
        while True:
            tok = self._peek()
            if tok and tok.kind == "op" and tok.value in {"+", "-"}:
                self._consume()
                right = self._parse_mul_div(depth)
                op = tok.value
                prev = left
                if op == "+":
                    left = lambda env, a=prev, b=right: a(env) + b(env)
                else:
                    left = lambda env, a=prev, b=right: a(env) - b(env)
            else:
                break
        return left

    def _parse_mul_div(self, depth: int) -> Callable[[dict[str, float]], float]:
        self._check_depth(depth)
        left = self._parse_pow(depth)
        while True:
            tok = self._peek()
            if tok and tok.kind == "op" and tok.value in {"*", "/"}:
                self._consume()
                right = self._parse_pow(depth)
                op = tok.value
                prev = left
                if op == "*":
                    left = lambda env, a=prev, b=right: a(env) * b(env)
                else:
                    def _safe_div(
                        env: dict[str, float],
                        a: Callable[[dict[str, float]], float] = prev,
                        b: Callable[[dict[str, float]], float] = right,
                    ) -> float:
                        denom = b(env)
                        if abs(denom) < 1e-12:
                            raise ValueError("Division by zero.")
                        return a(env) / denom
                    left = _safe_div
            else:
                break
        return left

    def _parse_pow(self, depth: int) -> Callable[[dict[str, float]], float]:
        self._check_depth(depth)
        base = self._parse_unary(depth)
        tok = self._peek()
        if tok and tok.kind == "op" and tok.value == "^":
            self._consume()
            exp = self._parse_pow(depth + 1)
            def _safe_pow(
                env: dict[str, float],
                a: Callable[[dict[str, float]], float] = base,
                b: Callable[[dict[str, float]], float] = exp,
            ) -> float:
                av = a(env)
                bv = b(env)
                if abs(av) > 1e6 or abs(bv) > 20:
                    raise ValueError("Power magnitude out of safe bounds.")
                res = av ** bv
                if not math.isfinite(res):
                    raise ValueError("Non-finite exponentiation result.")
                return float(res)
            return _safe_pow
        return base

    def _parse_unary(self, depth: int) -> Callable[[dict[str, float]], float]:
        self._check_depth(depth)
        tok = self._peek()
        if tok and tok.kind == "op" and tok.value in {"+", "-"}:
            self._consume()
            inner = self._parse_unary(depth + 1)
            if tok.value == "-":
                return lambda env, a=inner: -a(env)
            return inner
        return self._parse_primary(depth)

    def _parse_primary(self, depth: int) -> Callable[[dict[str, float]], float]:
        self._check_depth(depth)
        tok = self._peek()
        if not tok:
            raise ValueError("Unexpected end of mathematical expression.")
        if tok.kind == "num":
            self._consume()
            val = float(tok.value)
            return lambda _env, v=val: v
        if tok.kind == "lparen":
            self._consume()
            inner = self._parse_add_sub(depth + 1)
            close = self._peek()
            if not close or close.kind != "rparen":
                raise ValueError("Unclosed '(' in mathematical expression.")
            self._consume()
            return inner
        if tok.kind == "ident":
            self._consume()
            name = tok.value
            next_tok = self._peek()
            if next_tok and next_tok.kind == "lparen":
                self._consume()
                lower = name.lower()
                if lower in _UNARY_FUNCS:
                    arg1 = self._parse_add_sub(depth + 1)
                    close = self._peek()
                    if not close or close.kind != "rparen":
                        raise ValueError(f"Expected ')' after '{name}(...)'.")
                    self._consume()
                    fn = _UNARY_FUNCS[lower]
                    def _apply_unary(
                        env: dict[str, float],
                        a: Callable[[dict[str, float]], float] = arg1,
                        f: Callable[[float], float] = fn,
                    ) -> float:
                        val = f(a(env))
                        if not math.isfinite(val):
                            raise ValueError("Non-finite function result.")
                        return float(val)
                    return _apply_unary
                if lower in _BINARY_FUNCS:
                    arg1 = self._parse_add_sub(depth + 1)
                    comma = self._peek()
                    if not comma or comma.kind != "comma":
                        raise ValueError(f"Expected ',' in '{name}(a, b)'.")
                    self._consume()
                    arg2 = self._parse_add_sub(depth + 1)
                    close = self._peek()
                    if not close or close.kind != "rparen":
                        raise ValueError(f"Expected ')' after '{name}(a, b)'.")
                    self._consume()
                    fn2 = _BINARY_FUNCS[lower]
                    return lambda env, a=arg1, b=arg2, f=fn2: float(f(a(env), b(env)))
                raise ValueError(f"Unsupported mathematical function '{name}'.")

            if name in self.allowed_vars:
                def _lookup(env: dict[str, float], var_name: str = name) -> float:
                    if var_name not in env:
                        raise ValueError(f"Missing variable '{var_name}' in evaluation environment.")
                    val = float(env[var_name])
                    if not math.isfinite(val):
                        raise ValueError(f"Non-finite value for variable '{var_name}'.")
                    return val
                return _lookup
            if name.lower() in _CONSTANTS:
                cval = _CONSTANTS[name.lower()]
                return lambda _env, v=cval: v
            raise ValueError(f"Unsupported variable or symbol '{name}' in math expression.")
        raise ValueError(f"Unexpected token '{tok.value}' in math expression.")


def compile_safe_parametric_expression(
    expr: str, *, allowed_vars: tuple[str, ...]
) -> Callable[[dict[str, float]], float]:
    """Validate and compile a constrained mathematical expression over named variables."""
    tokens = _tokenize(expr)
    return _Parser(tokens, set(allowed_vars)).parse()


def validate_safe_parametric_math_expression(
    expr: str,
    *,
    probe_env: dict[str, float],
    x_probes: tuple[float, ...] | None = (0.5, 1.0, 2.0, -0.5),
) -> str:
    """Validate expression grammar and evaluate safely over named parameters (and optional x)."""
    allowed_keys = tuple(probe_env.keys()) + (("x",) if x_probes is not None and "x" not in probe_env else ())
    fn = compile_safe_parametric_expression(expr, allowed_vars=allowed_keys)
    ok = False
    candidates = x_probes if x_probes is not None else (None,)
    for x_val in candidates:
        env = dict(probe_env)
        if x_val is not None:
            env["x"] = x_val
        try:
            v = fn(env)
            if math.isfinite(v):
                ok = True
                break
        except ValueError:
            continue
    if not ok:
        raise ValueError(f"Expression '{expr}' produced no finite values across standard test inputs.")
    return expr.strip()


def compile_safe_math_expression(expr: str, *, allowed_vars: tuple[str, ...] = ("x",)) -> Callable[[float], float]:
    """Validate and compile a constrained mathematical expression over allowed variable names."""
    fn = compile_safe_parametric_expression(expr, allowed_vars=allowed_vars)
    var_name = allowed_vars[0] if allowed_vars else "x"
    return lambda x, _fn=fn, _k=var_name: _fn({_k: x})


def validate_safe_math_expression(expr: str, *, allowed_vars: tuple[str, ...] = ("x",)) -> str:
    """Validate expression safety/grammar and verify it evaluates cleanly without crashing."""
    fn = compile_safe_math_expression(expr, allowed_vars=allowed_vars)
    # Smoke-probe a few test values so obvious non-numeric constructions fail at validation time
    ok = False
    for probe in (0.5, 1.0, 2.0, -0.5):
        try:
            v = fn(probe)
            if math.isfinite(v):
                ok = True
                break
        except ValueError:
            continue
    if not ok:
        raise ValueError(f"Expression '{expr}' produced no finite values across standard test inputs.")
    return expr.strip()
