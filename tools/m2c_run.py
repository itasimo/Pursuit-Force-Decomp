#!/usr/bin/env python3
"""Run m2c with one change: integer +/- that may involve a pointer prints as
explicit byte arithmetic.

m2c's `ptr + n` means "n bytes past ptr" (it is the machine's addu), but in C
it means n elements. Its drafts are fine to read but compile to wrong
addresses whenever the pointee is bigger than a byte. Here such additions
print as M2C_ADD(a, b) / M2C_SUB(a, b) (include/m2c_macros.h): the sum of
the two as plain 32-bit numbers, cast back to the type C gives a + b.

Usage: same arguments as m2c.
"""
import sys

from m2c import if_statements as IS
from m2c import main as m2c_main
from m2c import translate as T


def _plain_int(e):
    try:
        return e.type.is_int()
    except Exception:
        return False


def _ptr_form(expr, fmt):
    """None unless expr is an integer +/- that may involve a pointer, else
    M2C_ADD/M2C_SUB text (byte arithmetic, whatever the C types are)."""
    if not isinstance(expr, T.BinaryOp) or expr.op not in ("+", "-") or expr.is_floating():
        return None
    left, right = T.late_unwrap(expr.left), T.late_unwrap(expr.right)
    if all(_plain_int(e) for e in (expr, left, right)):
        return None
    macro = "M2C_ADD" if expr.op == "+" else "M2C_SUB"
    return f"{macro}({left.format(fmt)}, {right.format(fmt)})"


_orig_format = T.BinaryOp.format


def _format(self, fmt):
    form = _ptr_form(self.normalize_for_formatting(), fmt)
    return form if form is not None else _orig_format(self, fmt)


_orig_assign = T.format_assignment


def _assign(dest, source, fmt):
    src = T.late_unwrap(source)
    if isinstance(src, T.BinaryOp):
        form = _ptr_form(src.normalize_for_formatting(), fmt)
        if form is not None:
            d = T.late_unwrap(dest) if isinstance(dest, T.Expression) else dest
            return f"{d.format(fmt)} = {form};"
    return _orig_assign(dest, source, fmt)


def _unwrap(e):
    while isinstance(e, T.EvalOnceExpr) and not e.uses_var():
        e = e.wrapped_expr
    return e


def _simplify_condition(expr):
    """m2c's simplify_condition, but only rewriting in boolean positions.

    The original also rewrites inside operands whose value matters, e.g. SNC's
    bool idiom `andi; sltu $zero; andi 0xFF` became `x & 0x20000 & 0xFF`
    (always 0) instead of `((x & 0x20000) != 0) & 0xFF`."""
    expr = _unwrap(expr)
    if isinstance(expr, T.UnaryOp) and expr.op == "!":
        inner = _simplify_condition(expr.expr)
        if isinstance(inner, T.Condition):
            return inner.negated()
        return T.UnaryOp(expr=inner, op="!", type=expr.type)
    if not isinstance(expr, T.BinaryOp):
        return expr
    if expr.op in ("&&", "||"):
        return T.BinaryOp(left=_simplify_condition(expr.left), op=expr.op,
                          right=_simplify_condition(expr.right), type=expr.type)
    left, right = _unwrap(expr.left), _unwrap(expr.right)
    if expr.op in ("==", "!=") and right == T.Literal(0):
        if isinstance(left, T.UnaryOp) and left.op == "!":
            return _simplify_condition(left.expr) if expr.op == "==" else _simplify_condition(left)
        if isinstance(left, T.BinaryOp) and (left.is_comparison() or left.op in ("&&", "||")):
            return _simplify_condition(left.negated() if expr.op == "==" else left)
        if isinstance(left, T.BinaryOp) and left.op == "&" and expr.op == "!=":
            return left   # used as a truth value only
    return expr


_orig_struct_format = T.StructAccess.format


def _struct_format(self, fmt):
    """A load or store at offset 0 prints as M2C_FIELD(ptr, T *, 0) instead of
    `*ptr`, like every other offset. `*ptr` takes its width from ptr's C type,
    which after M2C_ADD/M2C_FIELD is often an integer or void * (a compile
    error) or a pointer to the wrong size; m2c knows the access's real type."""
    text = _orig_struct_format(self, fmt)
    if fmt.valid_syntax and self.offset == 0 and text.startswith("*"):
        var = T.late_unwrap(self.struct_var)
        return f"M2C_FIELD({var.format(fmt)}, {T.Type.ptr(self.type).format(fmt)}, 0)"
    return text


T.StructAccess.format = _struct_format
T.simplify_condition = _simplify_condition
IS.simplify_condition = _simplify_condition
T.BinaryOp.format = _format
T.format_assignment = _assign

if __name__ == "__main__":
    sys.argv[0] = "m2c"
    m2c_main.main()
