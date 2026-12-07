#!/usr/bin/env python3
r"""Static AST auditor for Scientific Python and Google Python Style compliance.

Checks Python source files or directories for reproducibility, numerical safety,
resource-management, and modularity hazards synthesized from:
- Wilson et al. (2014), "Best Practices for Scientific Computing" (arXiv:1210.0530)
- Wilson et al. (2017), "Good Enough Practices in Scientific Computing" (arXiv:1609.00037)
- Google Python Style Guide (https://google.github.io/styleguide/pyguide.html)
"""

# /// script
# requires-python = ">=3.10"
# dependencies = []
# ///

from __future__ import annotations

import argparse
import ast
import dataclasses
import io
import json
import pathlib
import re
import sys
import tokenize
from collections.abc import Iterable, Sequence
from typing import Any

SKIP_DIRS = frozenset({
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    "node_modules",
})
ROOT_ONLY_SKIP_DIRS = frozenset({"build", "dist"})

IMMUTABLE_CALL_DEFAULTS = frozenset({
    "tuple",
    "frozenset",
    "bytes",
    "Path",
    "PurePath",
    "PurePosixPath",
    "Decimal",
    "Fraction",
})

MODULE_ONLY_LIBS = frozenset({
    "os",
    "os.path",
    "sys",
    "json",
    "math",
    "re",
    "subprocess",
    "shutil",
    "tempfile",
    "time",
    "random",
    "pickle",
    "csv",
    "gzip",
    "hashlib",
    "glob",
    "statistics",
    "numpy",
    "numpy.random",
    "numpy.linalg",
    "numpy.fft",
    "scipy",
    "scipy.stats",
    "scipy.optimize",
    "scipy.linalg",
    "scipy.signal",
    "scipy.spatial",
    "scipy.special",
    "pandas",
    "torch",
    "torch.nn.functional",
    "matplotlib",
    "matplotlib.pyplot",
    "h5py",
})

_RNG_SYMBOL_NAMES = frozenset({
    "seed",
    "rand",
    "randn",
    "randint",
    "random",
    "choice",
    "choices",
    "normal",
    "uniform",
    "shuffle",
    "permutation",
    "gauss",
    "normalvariate",
    "randrange",
    "sample",
    "manual_seed",
})

GLOBAL_RNG_CALLS = frozenset({
    "random.seed",
    "random.random",
    "random.uniform",
    "random.gauss",
    "random.normalvariate",
    "random.randint",
    "random.randrange",
    "random.choice",
    "random.choices",
    "random.shuffle",
    "random.sample",
    "np.random.seed",
    "numpy.random.seed",
    "np.random.rand",
    "numpy.random.rand",
    "np.random.randn",
    "numpy.random.randn",
    "np.random.randint",
    "numpy.random.randint",
    "np.random.random",
    "numpy.random.random",
    "np.random.choice",
    "numpy.random.choice",
    "np.random.normal",
    "numpy.random.normal",
    "np.random.uniform",
    "numpy.random.uniform",
    "np.random.shuffle",
    "numpy.random.shuffle",
    "np.random.permutation",
    "numpy.random.permutation",
})

RESOURCE_OPEN_CALLS = frozenset({
    "open",
    "io.open",
    "gzip.open",
    "bz2.open",
    "lzma.open",
    "h5py.File",
    "tarfile.open",
    "zipfile.ZipFile",
})

LOG_METHODS = frozenset({
    "debug",
    "info",
    "warning",
    "warn",
    "error",
    "critical",
    "exception",
})

SIDE_EFFECT_TOP_CALLS = GLOBAL_RNG_CALLS | frozenset({
    "print",
    "open",
    "subprocess.run",
    "subprocess.Popen",
    "subprocess.call",
    "subprocess.check_call",
    "subprocess.check_output",
    "os.makedirs",
    "os.remove",
    "shutil.rmtree",
    "plt.plot",
    "plt.savefig",
    "plt.show",
    "np.save",
    "np.savez",
    "torch.save",
    "torch.manual_seed",
    "torch.cuda.manual_seed_all",
})

NON_SEMANTIC_PATH_RE = re.compile(
    r"(?:^|[/\\])(?:fig(?:ure)?[_-]?\d+[a-z]?|tab(?:le)?[_-]?\d+[a-z]?|"
    r"result[_-]?\d+|output[_-]?\d+|temp[_-]?\d+|test_out[_-]?\d+)\."
    r"(?:png|pdf|svg|eps|jpg|jpeg|csv|tsv|parquet|json|tex|npy|npz|pt|pth|h5)$",
    re.IGNORECASE,
)

JPEG_PLOT_RE = re.compile(r"\.(?:jpg|jpeg)$", re.IGNORECASE)
_ARRAY_BASE_TYPES = frozenset({
    "ndarray",
    "NDArray",
    "Tensor",
    "Array",
    "FloatTensor",
    "LongTensor",
    "BoolTensor",
    "DataArray",
})
_TRANSPARENT_WRAPPERS = frozenset({"Optional", "Union", "Annotated"})


def _is_array_annotation(ann: ast.AST | None) -> bool:
    """Returns True when an annotation represents an array/tensor (not a Sequence/list of arrays)."""
    if ann is None:
        return False
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        return _is_array_annotation(ann.left) or _is_array_annotation(ann.right)
    if isinstance(ann, ast.Subscript):
        base = (dotted_name(ann.value) or "").split(".")[-1]
        if base in _TRANSPARENT_WRAPPERS:
            elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
            return any(_is_array_annotation(e) for e in elts[:1] if base == "Annotated") or (
                base != "Annotated" and any(_is_array_annotation(e) for e in elts)
            )
        return base in _ARRAY_BASE_TYPES
    base = (dotted_name(ann) or "").split(".")[-1]
    return base in _ARRAY_BASE_TYPES


def _collect_frozen_dataclasses(tree: ast.Module) -> set[str]:
    """Returns class names decorated with `@dataclass(frozen=True)` in `tree`."""
    frozen: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for dec in node.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            dname = (dotted_name(dec.func) or "").split(".")[-1]
            if dname != "dataclass":
                continue
            if any(
                kw.arg == "frozen" and isinstance(kw.value, ast.Constant) and kw.value.value is True
                for kw in dec.keywords
            ):
                frozen.add(node.name)
    return frozen


def _numeric_const_value(node: ast.AST) -> int | float | None:
    """Extracts a numeric literal (including unary +/-) while excluding booleans."""
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        inner = _numeric_const_value(node.operand)
        if inner is not None:
            return -inner if isinstance(node.op, ast.USub) else inner
    return None


@dataclasses.dataclass(frozen=True)
class Finding:
    """Single static analysis finding on a Python source file."""

    file: str
    line: int
    severity: str
    rule: str
    message: str


def dotted_name(node: ast.AST) -> str | None:
    """Extracts a dotted identifier such as 'np.random.seed' from an AST node."""
    parts: list[str] = []
    cur: ast.AST | None = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
        return ".".join(reversed(parts))
    return None


def is_test_path(path: pathlib.Path, root: pathlib.Path | None = None) -> bool:
    """Returns True when `path` (relative to `root`) is a pytest/unittest test module."""
    rel_parts = (
        path.relative_to(root).parts
        if (root is not None and path.is_relative_to(root))
        else (path.name,)
    )
    return (
        path.name.startswith("test_")
        or path.name.endswith("_test.py")
        or "tests" in rel_parts
    )


def extract_suppressed_lines(source: str) -> dict[int, str]:
    """Collects inline '# noqa', '# pylint: disable=', and '# sci-lint: ignore' lines."""
    suppressed: dict[int, str] = {}
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok_type, tok_str, (srow, _), _, _ in tokens:
            if tok_type == tokenize.COMMENT:
                lowered = tok_str.lower()
                if (
                    "noqa" in lowered
                    or "pylint: disable" in lowered
                    or "sci-lint: ignore" in lowered
                ):
                    suppressed[srow] = lowered
    except tokenize.TokenError:
        pass
    return suppressed


def is_suppressed(line: int, rule: str, suppressed_lines: dict[int, str]) -> bool:
    """Checks whether a finding on `line` is suppressed by an inline comment."""
    comment = suppressed_lines.get(line)
    if not comment:
        return False
    if "sci-lint: ignore" in comment:
        return True
    if re.search(r"#\s*noqa\b(?!:)", comment):
        return True
    return rule.lower() in comment


def is_main_guard(node: ast.If) -> bool:
    """Returns True if `node` is `if __name__ == '__main__':`."""
    test = node.test
    if not isinstance(test, ast.Compare) or len(test.ops) != 1:
        return False
    if not isinstance(test.ops[0], ast.Eq) or len(test.comparators) != 1:
        return False
    left, right = test.left, test.comparators[0]
    return (
        isinstance(left, ast.Name)
        and left.id == "__name__"
        and isinstance(right, ast.Constant)
        and right.value == "__main__"
    )


def executable_body_lines(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> int:
    """Counts function lines excluding a leading docstring block."""
    if not fn.body or fn.end_lineno is None:
        return 0
    start_line = fn.body[0].lineno
    first = fn.body[0]
    if (
        isinstance(first, ast.Expr)
        and isinstance(first.value, ast.Constant)
        and isinstance(first.value.value, str)
        and first.end_lineno is not None
    ):
        if len(fn.body) == 1:
            return 0
        start_line = fn.body[1].lineno
    return max(0, fn.end_lineno - start_line + 1)


def _collect_imported_rng_aliases(tree: ast.Module) -> set[str]:
    """Finds direct symbol aliases imported from `random`, `numpy.random`, or `torch`."""
    aliases: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in {
            "random",
            "numpy.random",
            "np.random",
            "torch",
            "torch.cuda",
        }:
            for alias in node.names:
                if alias.name in _RNG_SYMBOL_NAMES:
                    aliases.add(alias.asname or alias.name)
    return aliases


def check_imports(tree: ast.Module, rel_file: str) -> list[Finding]:
    """Audits Google Style §2.2 & §3.13 import conventions."""
    out: list[Finding] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and len(node.names) > 1:
            out.append(
                Finding(
                    rel_file,
                    node.lineno,
                    "WARNING",
                    "multiple_imports_on_line",
                    "Place each import on its own line (Google Python Style §3.13).",
                )
            )
        elif isinstance(node, ast.ImportFrom):
            if any(alias.name == "*" for alias in node.names):
                out.append(
                    Finding(
                        rel_file,
                        node.lineno,
                        "ERROR",
                        "wildcard_import",
                        "Wildcard `from ... import *` pollutes namespace and breaks reproducibility (Google §2.2).",
                    )
                )
            if node.level and node.level > 0:
                out.append(
                    Finding(
                        rel_file,
                        node.lineno,
                        "WARNING",
                        "relative_import",
                        "Avoid relative imports; import via the full package path (Google §2.2).",
                    )
                )
            mod = node.module or ""
            is_submodule_only = mod in {"scipy", "numpy", "matplotlib"} and all(
                alias.name in {"stats", "optimize", "linalg", "signal", "spatial", "special", "fft", "random", "pyplot"}
                for alias in node.names
            )
            if mod in MODULE_ONLY_LIBS and not is_submodule_only:
                out.append(
                    Finding(
                        rel_file,
                        node.lineno,
                        "WARNING",
                        "symbol_import_instead_of_module",
                        f"Import module `{mod}` directly rather than individual symbols (Google §2.2).",
                    )
                )
    return out


def check_mutable_globals(tree: ast.Module, rel_file: str, is_test: bool) -> list[Finding]:
    """Flags mutable module-level state (`global` statements or lowercase mutable containers)."""
    if is_test:
        return []
    out: list[Finding] = []
    for stmt in tree.body:
        if isinstance(stmt, (ast.Assign, ast.AnnAssign)):
            val = stmt.value
            if not isinstance(val, (ast.List, ast.Dict, ast.Set)):
                continue
            targets = stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]
            for tgt in targets:
                if isinstance(tgt, ast.Name) and not tgt.id.isupper() and not (
                    tgt.id.startswith("_") and tgt.id[1:].isupper()
                ):
                    out.append(
                        Finding(
                            rel_file,
                            stmt.lineno,
                            "WARNING",
                            "mutable_module_global",
                            f"Mutable module-level variable `{tgt.id}` couples global state; pass state explicitly or use `UPPER_CASE` immutable constants (Google §2.5).",
                        )
                    )
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            out.append(
                Finding(
                    rel_file,
                    node.lineno,
                    "WARNING",
                    "mutable_module_global",
                    f"`global {', '.join(node.names)}` mutates module-level state; pass explicit state or config objects instead (Google §2.5).",
                )
            )
    return out


def check_top_level_exec(tree: ast.Module, rel_file: str) -> list[Finding]:
    """Flags top-level side effects outside `if __name__ == '__main__':` (Google §3.17)."""
    out: list[Finding] = []
    for stmt in tree.body:
        if isinstance(stmt, ast.If) and is_main_guard(stmt):
            continue
        if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call):
            cname = dotted_name(stmt.value.func) or ""
            if cname in SIDE_EFFECT_TOP_CALLS or cname.endswith(".parse_args"):
                out.append(
                    Finding(
                        rel_file,
                        stmt.lineno,
                        "WARNING",
                        "unprotected_top_level_exec",
                        f"Top-level call `{cname}(...)` runs on import; move inside `def main()` under `if __name__ == '__main__':` (Google §3.17).",
                    )
                )
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)) and isinstance(
            stmt.value, ast.Call
        ):
            cname = dotted_name(stmt.value.func) or ""
            if cname.endswith(".parse_args") or cname in RESOURCE_OPEN_CALLS:
                out.append(
                    Finding(
                        rel_file,
                        stmt.lineno,
                        "WARNING",
                        "unprotected_top_level_exec",
                        f"Top-level `{cname}(...)` executes at import time; wrap CLI/IO inside `main()` (Google §3.17).",
                    )
                )
    return out


def _check_mutable_defaults(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    rel_file: str,
    frozen_classes: set[str],
) -> list[Finding]:
    """Audits mutable or runtime-call default arguments (Google §2.12)."""
    out: list[Finding] = []
    allowed = IMMUTABLE_CALL_DEFAULTS | frozen_classes
    defaults = list(fn.args.defaults) + [
        d for d in fn.args.kw_defaults if d is not None
    ]
    for dnode in defaults:
        is_mut_lit = isinstance(
            dnode,
            (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp),
        )
        cname = dotted_name(dnode.func) if isinstance(dnode, ast.Call) else None
        is_mut_call = isinstance(dnode, ast.Call) and (
            (cname.split(".")[-1] if cname else "") not in allowed
        )
        if is_mut_lit or is_mut_call:
            out.append(
                Finding(
                    rel_file,
                    dnode.lineno,
                    "ERROR",
                    "mutable_default_arg",
                    f"Function `{fn.name}` uses a mutable/call default; default to `None` and initialize inside body (Google §2.12).",
                )
            )
    return out


def _check_function_defaults_and_signature(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    user_args: list[ast.arg],
    rel_file: str,
    is_test: bool,
    frozen_classes: set[str],
) -> list[Finding]:
    """Audits mutable defaults, argument count, chunk length, and docstrings."""
    out = _check_mutable_defaults(fn, rel_file, frozen_classes)
    if len(user_args) > 7 and not is_test:
        out.append(
            Finding(
                rel_file,
                fn.lineno,
                "WARNING",
                "too_many_arguments",
                f"Function `{fn.name}` takes {len(user_args)} parameters (>7); bundle cohesive settings into a frozen `@dataclass` (Wilson 2014 §1).",
            )
        )

    body_len = executable_body_lines(fn)
    if body_len > 65 and not is_test:
        out.append(
            Finding(
                rel_file,
                fn.lineno,
                "WARNING",
                "long_function",
                f"Function `{fn.name}` spans {body_len} executable lines (>65); decompose into smaller single-purpose chunks (Wilson 2017 §2b, Google §3.18).",
            )
        )

    has_override = any(
        (dotted_name(dec) or "").endswith("override") for dec in fn.decorator_list
    )
    if (
        not is_test
        and not fn.name.startswith("_")
        and fn.name != "main"
        and not has_override
        and body_len > 10
        and ast.get_docstring(fn) is None
    ):
        out.append(
            Finding(
                rel_file,
                fn.lineno,
                "WARNING",
                "missing_docstring",
                f"Public function `{fn.name}` ({body_len} lines) lacks a Google-style docstring specifying Args/Returns/units (Google §3.8).",
            )
        )
    return out


def _check_function_body_invariants(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    user_args: list[ast.arg],
    rel_file: str,
    is_test: bool,
) -> list[Finding]:
    """Checks public precondition asserts and array/tensor truthiness traps."""
    out: list[Finding] = []
    param_names = {a.arg for a in user_args}
    array_params = {
        a.arg for a in user_args if _is_array_annotation(a.annotation)
    }

    if not is_test and not fn.name.startswith("_"):
        for stmt in fn.body[:4]:
            if isinstance(stmt, ast.Assert):
                names = {
                    n.id for n in ast.walk(stmt.test) if isinstance(n, ast.Name)
                }
                if names & param_names:
                    out.append(
                        Finding(
                            rel_file,
                            stmt.lineno,
                            "WARNING",
                            "assert_public_precondition",
                            f"Public function `{fn.name}` uses `assert` to validate inputs (`python -O` strips asserts); raise `ValueError` instead (Google §2.4.4).",
                        )
                    )

    for sub in ast.walk(fn):
        if isinstance(sub, ast.If):
            tname: str | None = None
            if isinstance(sub.test, ast.Name):
                tname = sub.test.id
            elif (
                isinstance(sub.test, ast.UnaryOp)
                and isinstance(sub.test.op, ast.Not)
                and isinstance(sub.test.operand, ast.Name)
            ):
                tname = sub.test.operand.id
            if tname in array_params:
                out.append(
                    Finding(
                        rel_file,
                        sub.lineno,
                        "ERROR",
                        "ambiguous_array_truthiness",
                        f"Implicit truthiness check on array/tensor `{tname}` raises ValueError on multi-element arrays; check `{tname} is None` or `{tname}.size == 0` / `.numel() == 0` (Google §2.14.4).",
                    )
                )
    return out


def _is_float_annotation(ann: ast.AST | None) -> bool:
    """Returns True for `float`, `float | None`, or `Optional[float]` annotations."""
    if ann is None:
        return False
    if dotted_name(ann) == "float":
        return True
    if isinstance(ann, ast.BinOp) and isinstance(ann.op, ast.BitOr):
        return _is_float_annotation(ann.left) or _is_float_annotation(ann.right)
    if isinstance(ann, ast.Subscript) and (dotted_name(ann.value) or "").endswith(("Optional", "Union")):
        elts = ann.slice.elts if isinstance(ann.slice, ast.Tuple) else [ann.slice]
        return any(_is_float_annotation(e) for e in elts)
    return False


def _check_unclosed_figures_and_float_bounds(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
    user_args: Sequence[ast.arg],
    rel_file: str,
    is_test: bool,
) -> list[Finding]:
    """Checks unclosed `plt.figure`/`plt.subplots` and single-sided float `NaN` guards."""
    if is_test:
        return []
    out: list[Finding] = []
    float_params = {a.arg for a in user_args if _is_float_annotation(a.annotation)}
    checked_finite: set[str] = set()
    fig_open_lines: list[int] = []
    has_plt_close = False
    returns_non_constant = False

    for sub in ast.walk(fn):
        if isinstance(sub, ast.Return) and sub.value is not None and not isinstance(sub.value, ast.Constant):
            returns_non_constant = True
        elif isinstance(sub, ast.Call):
            cname = dotted_name(sub.func) or ""
            if cname.endswith(("isnan", "isfinite")):
                for arg in sub.args:
                    aname = dotted_name(arg)
                    if aname:
                        checked_finite.add(aname)
            elif cname in {"plt.figure", "plt.subplots", "pyplot.figure", "pyplot.subplots"}:
                fig_open_lines.append(sub.lineno)
            elif cname in {"plt.close", "pyplot.close"}:
                has_plt_close = True

    if fig_open_lines and not has_plt_close and not returns_non_constant:
        out.append(
            Finding(
                rel_file,
                fig_open_lines[0],
                "WARNING",
                "unclosed_matplotlib_figure",
                f"Function `{fn.name}` creates a Matplotlib figure without calling `plt.close(fig)` or returning the figure.",
            )
        )

    for sub in ast.walk(fn):
        if isinstance(sub, ast.If) and isinstance(sub.test, ast.Compare):
            v_info = _extract_var_in_simple_bound(sub.test)
            raises_ve = any(isinstance(s, ast.Raise) for s in sub.body)
            if raises_ve and v_info and v_info[0] in float_params and v_info[0] not in checked_finite:
                out.append(
                    Finding(
                        rel_file,
                        sub.lineno,
                        "WARNING",
                        "nan_unsafe_range_check",
                        f"Single-sided check on float `{v_info[0]}` lets `NaN` pass silently; negate the valid bound (`if not {v_info[0]} >= lo:`) or check `math.isfinite`.",
                    )
                )
    return out


def check_functions_and_docstrings(
    tree: ast.Module, path: pathlib.Path, rel_file: str, root: pathlib.Path | None = None
) -> list[Finding]:
    """Audits module/class/function docstrings, defaults, and complexity."""
    out: list[Finding] = []
    is_test = is_test_path(path, root)
    if (
        not is_test
        and path.name != "__init__.py"
        and tree.body
        and ast.get_docstring(tree) is None
    ):
        out.append(
            Finding(
                rel_file,
                1,
                "WARNING",
                "missing_docstring",
                "Module is missing a top-level summary docstring (Google §3.8.1).",
            )
        )

    frozen_classes = _collect_frozen_dataclasses(tree)
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            if (
                not is_test
                and not node.name.startswith("_")
                and ast.get_docstring(node) is None
            ):
                out.append(
                    Finding(
                        rel_file,
                        node.lineno,
                        "WARNING",
                        "missing_docstring",
                        f"Public class `{node.name}` is missing a docstring (Google §3.8.3).",
                    )
                )
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            all_args = (
                list(node.args.posonlyargs)
                + list(node.args.args)
                + list(node.args.kwonlyargs)
            )
            uargs = [a for a in all_args if a.arg not in {"self", "cls"}]
            out.extend(
                _check_function_defaults_and_signature(
                    node, uargs, rel_file, is_test, frozen_classes
                )
            )
            out.extend(
                _check_function_body_invariants(node, uargs, rel_file, is_test)
            )
            out.extend(
                _check_unclosed_figures_and_float_bounds(node, uargs, rel_file, is_test)
            )
    return out


def _extract_var_in_simple_bound(comp: ast.Compare) -> tuple[str, str] | None:
    """Returns (var_name, 'low'|'high') if `comp` is a simple `x < c` or `x > c`."""
    if len(comp.ops) != 1 or len(comp.comparators) != 1:
        return None
    op = comp.ops[0]
    lname, rname = dotted_name(comp.left), dotted_name(comp.comparators[0])
    if lname and _numeric_const_value(comp.comparators[0]) is not None:
        if isinstance(op, (ast.Lt, ast.LtE)):
            return (lname, "low")
        if isinstance(op, (ast.Gt, ast.GtE)):
            return (lname, "high")
    if rname and _numeric_const_value(comp.left) is not None:
        if isinstance(op, (ast.Gt, ast.GtE)):
            return (rname, "low")
        if isinstance(op, (ast.Lt, ast.LtE)):
            return (rname, "high")
    return None


def _collect_managed_calls(tree: ast.Module) -> set[int]:
    """Returns AST node IDs of calls wrapped in `with` or `enter_context`."""
    managed: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                ctx = item.context_expr
                if isinstance(ctx, ast.Call):
                    managed.add(id(ctx))
                    for arg in ctx.args:
                        if isinstance(arg, ast.Call):
                            managed.add(id(arg))
        elif isinstance(node, ast.Call):
            cname = dotted_name(node.func) or ""
            if cname.endswith((".enter_context", "closing")):
                for arg in node.args:
                    if isinstance(arg, ast.Call):
                        managed.add(id(arg))
    return managed


def _audit_except_and_bounds(node: ast.AST, rel_file: str) -> list[Finding]:
    """Checks bare/swallowed except handlers and NaN-unsafe range guards."""
    out: list[Finding] = []
    if isinstance(node, ast.ExceptHandler):
        if node.type is None:
            out.append(Finding(
                rel_file, node.lineno, "ERROR", "bare_except",
                "Bare `except:` traps SystemExit and KeyboardInterrupt; catch specific exception types (Google §2.4).",
            ))
        elif dotted_name(node.type) in {"Exception", "BaseException"} or (
            isinstance(node.type, ast.Tuple)
            and any(dotted_name(elt) in {"Exception", "BaseException"} for elt in node.type.elts)
        ):
            logged_or_raised = any(
                isinstance(sub, ast.Raise)
                or (
                    isinstance(sub, ast.Call)
                    and (dotted_name(sub.func) or "").split(".")[-1] in LOG_METHODS | {"warn"}
                )
                for sub in ast.walk(node)
            )
            if not logged_or_raised:
                out.append(Finding(
                    rel_file, node.lineno, "WARNING", "swallowed_broad_except",
                    "Broad `except Exception:` without logging or re-raising silently masks numerical/data corruption (Google §2.4).",
                ))
    elif isinstance(node, ast.If) and any(isinstance(s, ast.Raise) for s in node.body):
        for sub_t in ast.walk(node.test):
            if (
                isinstance(sub_t, ast.BoolOp)
                and isinstance(sub_t.op, ast.Or)
                and len(sub_t.values) == 2
                and isinstance(sub_t.values[0], ast.Compare)
                and isinstance(sub_t.values[1], ast.Compare)
            ):
                v0 = _extract_var_in_simple_bound(sub_t.values[0])
                v1 = _extract_var_in_simple_bound(sub_t.values[1])
                if v0 and v1 and v0[0] == v1[0] and {v0[1], v1[1]} == {"low", "high"}:
                    out.append(Finding(
                        rel_file, node.lineno, "WARNING", "nan_unsafe_range_check",
                        f"Range check on `{v0[0]}` using `or` silently lets `NaN` pass! Rewrite as `if not lo <= {v0[0]} <= hi:` (Google §3.10.2).",
                    ))
    return out


def _audit_call_expression(
    node: ast.Call,
    managed_calls: set[int],
    rng_aliases: set[str],
    rel_file: str,
) -> list[Finding]:
    """Audits global RNG calls, unclosed files, f-string logging, and JPEG plots."""
    out: list[Finding] = []
    cname = dotted_name(node.func) or ""
    if cname in GLOBAL_RNG_CALLS or cname in rng_aliases:
        out.append(
            Finding(
                rel_file,
                node.lineno,
                "WARNING",
                "legacy_global_rng",
                f"Global RNG call `{cname}(...)` couples stochastic state across modules; pass an isolated `np.random.default_rng(seed)` or `random.Random(seed)` (Wilson 2014 §2).",
            )
        )
    if cname in RESOURCE_OPEN_CALLS and id(node) not in managed_calls:
        out.append(
            Finding(
                rel_file,
                node.lineno,
                "WARNING",
                "unclosed_resource",
                f"Resource `{cname}(...)` opened outside a `with` context manager; wrap in `with` for deterministic cleanup (Google §3.11).",
            )
        )
    parts = cname.split(".")
    if (
        len(parts) >= 2
        and parts[-1] in LOG_METHODS
        and any("log" in seg.lower() for seg in parts[:-1])
        and node.args
        and isinstance(node.args[0], ast.JoinedStr)
    ):
        out.append(
            Finding(
                rel_file,
                node.lineno,
                "WARNING",
                "fstring_in_logging",
                f"`{cname}(f'...')` eagerly formats strings even when log level is disabled; use `%`-pattern `{cname}('... %s', val)` (Google §3.10.1).",
            )
        )
    if cname.endswith("savefig") and node.args:
        first_arg = node.args[0]
        jpg_consts = [
            sub.value
            for sub in ast.walk(first_arg)
            if isinstance(sub, ast.Constant)
            and isinstance(sub.value, str)
            and JPEG_PLOT_RE.search(sub.value)
        ]
        if jpg_consts:
            out.append(
                Finding(
                    rel_file,
                    node.lineno,
                    "ERROR",
                    "jpeg_scientific_figure",
                    f"`savefig({jpg_consts[0]!r})` uses lossy JPEG compression; save scientific figures as vector `.pdf`/`.svg` or lossless `.png`.",
                )
            )
    out.extend(_audit_scientific_fit_and_plot_kwargs(node, cname, rel_file))
    return out


def _audit_scientific_fit_and_plot_kwargs(
    node: ast.Call, cname: str, rel_file: str
) -> list[Finding]:
    """Checks curve_fit covariance scaling and rotated Matplotlib text anchor mode."""
    out: list[Finding] = []
    kw_map = {kw.arg: kw.value for kw in node.keywords if kw.arg is not None}
    if cname.endswith("curve_fit") and "sigma" in kw_map:
        sig_node = kw_map["sigma"]
        is_none = isinstance(sig_node, ast.Constant) and sig_node.value is None
        if not is_none and "absolute_sigma" not in kw_map:
            out.append(
                Finding(
                    rel_file,
                    node.lineno,
                    "WARNING",
                    "curve_fit_missing_absolute_sigma",
                    "`curve_fit(..., sigma=...)` omits `absolute_sigma=True`, causing SciPy to silently rescale `pcov` by reduced chi-squared.",
                )
            )
    if cname.endswith((".text", ".annotate")) and "rotation" in kw_map and "rotation_mode" not in kw_map:
        rot_val = _numeric_const_value(kw_map["rotation"])
        ha_node = kw_map.get("ha") or kw_map.get("horizontalalignment")
        non_ortho = rot_val is not None and (abs(float(rot_val)) % 90.0) != 0.0
        non_center = (
            isinstance(ha_node, ast.Constant)
            and isinstance(ha_node.value, str)
            and ha_node.value.lower() != "center"
        )
        if non_ortho and non_center:
            out.append(
                Finding(
                    rel_file,
                    node.lineno,
                    "WARNING",
                    "rotated_text_missing_anchor_mode",
                    "Rotated non-centered text omits `rotation_mode='anchor'`, causing labels to drift off anchor and collide with bars/lines.",
                )
            )
    return out


def check_exceptions_numerics_and_resources(
    tree: ast.Module, rel_file: str
) -> list[Finding]:
    """Audits bare excepts, RNG state, NaN hazards, unclosed files, logging, and paths."""
    out: list[Finding] = []
    managed = _collect_managed_calls(tree)
    rng_aliases = _collect_imported_rng_aliases(tree)

    for node in ast.walk(tree):
        out.extend(_audit_except_and_bounds(node, rel_file))
        if isinstance(node, ast.Compare):
            left_expr = node.left
            for op, comp in zip(node.ops, node.comparators):
                if isinstance(op, (ast.Eq, ast.NotEq)):
                    for side in (left_expr, comp):
                        fval = _numeric_const_value(side)
                        if isinstance(fval, float) and fval != 0.0:
                            out.append(
                                Finding(
                                    rel_file,
                                    node.lineno,
                                    "WARNING",
                                    "exact_float_equality",
                                    f"Exact equality check against float `{fval}` is brittle under IEEE-754 rounding; use `math.isclose` or `np.allclose` with explicit `rtol`/`atol` (Wilson 2014 §5).",
                                )
                            )
                            break
                left_expr = comp
        elif isinstance(node, ast.Call):
            out.extend(_audit_call_expression(node, managed, rng_aliases, rel_file))
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and len(node.value) <= 200
            and NON_SEMANTIC_PATH_RE.search(node.value)
        ):
            out.append(
                Finding(
                    rel_file,
                    node.lineno,
                    "WARNING",
                    "non_semantic_artifact_path",
                    f"Artifact path `{node.value}` uses manuscript-order or placeholder numbering; name files semantically (e.g., `perplexity_vs_rank.pdf`, Wilson 2017 §4f).",
                )
            )
    return out


def iter_python_files(target: pathlib.Path) -> Iterable[pathlib.Path]:
    """Yields Python files under `target`, following symlinked directories safely."""
    if not target.exists():
        return
    if target.is_file():
        if target.suffix == ".py":
            yield target
        return
    for item in sorted(target.rglob("*.py")):
        rel_parts = item.relative_to(target).parts
        if any(part in SKIP_DIRS for part in rel_parts):
            continue
        if rel_parts and rel_parts[0] in ROOT_ONLY_SKIP_DIRS:
            continue
        yield item


def audit_file(path: pathlib.Path, root: pathlib.Path) -> list[Finding]:
    """Runs all AST, bytecode-compile, and token checks on a single Python file."""
    rel = str(path.relative_to(root)) if path.is_relative_to(root) else str(path)
    try:
        source = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return [
            Finding(
                rel,
                1,
                "ERROR",
                "unreadable_source_file",
                f"Cannot read UTF-8 Python source file: {exc}",
            )
        ]
    suppressed = extract_suppressed_lines(source)
    allow_top_await = "workflow_template" in path.name or ("*" in suppressed.get(0, set()))
    compile_flags = ast.PyCF_ALLOW_TOP_LEVEL_AWAIT if allow_top_await else 0
    try:
        tree = ast.parse(source, filename=rel)
        compile(source, rel, "exec", flags=compile_flags)
    except SyntaxError as exc:
        return [
            Finding(
                rel,
                exc.lineno or 1,
                "ERROR",
                "syntax_error",
                f"Python syntax error: {exc.msg}",
            )
        ]
    is_test = is_test_path(path, root)
    raw_findings: list[Finding] = []
    raw_findings.extend(check_imports(tree, rel))
    raw_findings.extend(check_mutable_globals(tree, rel, is_test))
    raw_findings.extend(check_top_level_exec(tree, rel))
    raw_findings.extend(check_functions_and_docstrings(tree, path, rel, root))
    raw_findings.extend(check_exceptions_numerics_and_resources(tree, rel))

    filtered = [
        f for f in raw_findings if not is_suppressed(f.line, f.rule, suppressed)
    ]
    filtered.sort(key=lambda item: (item.file, item.line, item.rule))
    return filtered


def audit_target(target: pathlib.Path) -> dict[str, Any]:
    """Audits a file or directory and returns a structured JSON-ready report."""
    resolved = target.resolve() if target.exists() else target
    root = resolved if (resolved.exists() and resolved.is_dir()) else resolved.parent
    files = list(iter_python_files(resolved))
    all_findings: list[Finding] = []
    if not files:
        all_findings.append(
            Finding(
                str(resolved),
                1,
                "ERROR",
                "no_python_files_scanned",
                "Target matched zero `.py` source files; pass a `.py` file or non-empty Python directory.",
            )
        )
    for py_file in files:
        all_findings.extend(audit_file(py_file, root))

    by_rule: dict[str, int] = {}
    errors = 0
    warnings = 0
    for item in all_findings:
        by_rule[item.rule] = by_rule.get(item.rule, 0) + 1
        if item.severity == "ERROR":
            errors += 1
        else:
            warnings += 1

    return {
        "target": str(resolved),
        "files_scanned": len(files),
        "clean": len(all_findings) == 0,
        "counts": {
            "total": len(all_findings),
            "errors": errors,
            "warnings": warnings,
            "by_rule": by_rule,
        },
        "findings": [dataclasses.asdict(f) for f in all_findings],
    }


def parse_cli(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parses CLI options for audit_scientific_python."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "target",
        type=pathlib.Path,
        help="Python file or directory to audit.",
    )
    parser.add_argument(
        "--output",
        "-o",
        type=pathlib.Path,
        default=None,
        help="Optional path to write JSON audit report.",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Exit with code 1 if any ERROR or WARNING finding is reported.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_cli(argv)
    if not args.target.exists() and not args.target.is_symlink():
        sys.stderr.write(f"Target path does not exist: {args.target}\n")
        return 2
    report = audit_target(args.target)
    payload = json.dumps(report, indent=2) + "\n"
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("w", encoding="utf-8") as handle:
            handle.write(payload)
    sys.stdout.write(payload)
    if args.strict and not report["clean"]:
        return 1
    if report["counts"]["errors"] > 0:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
