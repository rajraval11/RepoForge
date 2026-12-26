"""Objective, implementation-free checks of a FAILING independent test (static analysis only; nothing is executed).

A failing assertion is objective evidence of a defect in the TEST, not in the code, in two situations:

1. constant assertion: the failing assertion uses no value that can come from the implementation (taint analysis from
   the names imported from `reproduction`, including arguments the implementation could mutate). It fails for every
   possible implementation, so its expected value is wrong. Historical Gemini run 6b931472cf80 asserted
   `np.isclose(np.sqrt(1 - 0.999), 0.70710678)`; the code was then 'repaired' to the textbook formula to satisfy it.
2. broadcast shape: a NumPy closeness/equality assertion fails ONLY because the expected value has a smaller shape that
   broadcasts to the implementation's output, and every element agrees within the assertion's own tolerance
   (`assert_allclose` does not broadcast). Historical run b470e726baf9 compared a (4, 6) output with a (6,) `beta`.
   When the IMPLEMENTATION's output is the smaller one, that may be a real shape bug, so nothing is concluded.

Anything uncertain (star imports, dynamic imports, helpers, fixtures, unparseable values) yields no finding: the test
then goes through the normal review / repair path. A finding never passes a test; it only stops repairs and LLM
verdicts from treating the failure as evidence about the paper.
"""
from __future__ import annotations

import ast
import re

_FRAME = re.compile(r"^(tests/[\w./-]+\.py):(\d+): in (\w+)\s*$", re.M)
_SHAPES = re.compile(r"\(shapes (\([0-9, ]*\)), (\([0-9, ]*\)) mismatch\)")
_TOL = re.compile(r"rtol=([0-9.eE+-]+), atol=([0-9.eE+-]+)")
_DECIMALS = re.compile(r"almost equal to (\d+) decimals")
_COMPARE = {"assert_allclose", "assert_array_almost_equal", "assert_array_equal", "assert_almost_equal", "assert_equal"}
_DYNAMIC = {"__import__", "import_module", "importorskip", "exec", "eval", "importlib", "globals", "locals", "getattr",
            "vars", "__dict__"}


def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


def _immutable(node: ast.AST, immut: set[str]) -> bool:
    if isinstance(node, ast.Constant):
        return True
    if isinstance(node, ast.Name):
        return node.id in immut
    if isinstance(node, ast.UnaryOp):
        return _immutable(node.operand, immut)
    if isinstance(node, ast.BinOp):
        return _immutable(node.left, immut) and _immutable(node.right, immut)
    if isinstance(node, ast.Tuple):
        return all(_immutable(e, immut) for e in node.elts)
    return False


def _targets(t: ast.AST) -> set[str]:
    """Names bound or mutated by an assignment target (a[0] = ..., a.b = ... mutate a)."""
    if isinstance(t, ast.Name):
        return {t.id}
    if isinstance(t, (ast.Tuple, ast.List)):
        return set().union(*(_targets(e) for e in t.elts)) if t.elts else set()
    if isinstance(t, ast.Starred):
        return _targets(t.value)
    if isinstance(t, (ast.Subscript, ast.Attribute)):
        base = t.value
        while isinstance(base, (ast.Subscript, ast.Attribute)):
            base = base.value
        return {base.id} if isinstance(base, ast.Name) else set()
    return set()


class _Module:
    """Taint facts for one test file. `ok` is False when the analysis cannot be trusted."""

    def __init__(self, source: str):
        self.ok = False
        try:
            self.tree = ast.parse(source)
        except SyntaxError:
            return
        self.impl: set[str] = set()
        self.modules: set[str] = set()  # names bound by imports (np, pytest, ...): never mutated by a call
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom):
                if node.module and node.module.split(".")[0] == "reproduction" or node.level:
                    if any(a.name == "*" for a in node.names):
                        return  # unknown names come from the implementation
                    self.impl |= {a.asname or a.name for a in node.names}
                else:
                    self.modules |= {a.asname or a.name for a in node.names}
            elif isinstance(node, ast.Import):
                for a in node.names:
                    bound = a.asname or a.name.split(".")[0]
                    (self.impl if a.name.split(".")[0] == "reproduction" else self.modules).add(bound)
            elif isinstance(node, ast.Name) and node.id in _DYNAMIC or isinstance(node, ast.Attribute) and node.attr in _DYNAMIC:
                return  # dynamic access could reach the implementation without a visible name
        if not self.impl:
            return  # a test that never imports the implementation is not analysed here
        self.modules -= self.impl
        self.tainted = set(self.impl)
        top = [n for n in self.tree.body]
        changed = True
        while changed:  # module-level helpers, fixtures and globals derived from the implementation
            changed = False
            for n in top:
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    if n.name not in self.tainted and _names(n) & self.tainted:
                        self.tainted.add(n.name)
                        changed = True
                elif isinstance(n, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and _names(n) & self.tainted:
                    new = set().union(*(_targets(t) for t in getattr(n, "targets", [getattr(n, "target", None)]) if t))
                    if new - self.tainted:
                        self.tainted |= new
                        changed = True
        self.ok = True

    def function(self, name: str) -> ast.FunctionDef | None:
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
                return node
        return None

    def function_taint(self, fn: ast.FunctionDef, mutation: bool = True) -> set[str]:
        """Names that may hold implementation-derived values. With mutation=False only direct data flow is followed
        (values returned by the implementation), not arguments it might modify in place."""
        tainted = set(self.tainted)
        params = [a.arg for a in fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs]
        free: set[str] = set()  # parameters supplied by @given / @parametrize data rather than by fixtures
        for dec in fn.decorator_list:
            if not isinstance(dec, ast.Call):
                continue
            fname = dec.func.attr if isinstance(dec.func, ast.Attribute) else getattr(dec.func, "id", "")
            if _names(dec) & tainted:
                continue  # data generated with the implementation stays tainted
            if fname == "given":
                free |= {k.arg for k in dec.keywords if k.arg}
                if dec.args:
                    free |= set([p for p in params if p != "self"][-len(dec.args):])
            elif fname == "parametrize" and dec.args and isinstance(dec.args[0], ast.Constant):
                free |= {p.strip() for p in str(dec.args[0].value).split(",")}
        tainted |= {p for p in params if p not in free}  # fixtures and `self` are treated as implementation-derived
        stmts = [n for n in ast.walk(fn) if isinstance(n, ast.stmt) and n is not fn]
        immut: set[str] = set()
        binds: dict[str, list[ast.AST]] = {}
        for s in stmts:
            if isinstance(s, ast.Assign):
                for t in s.targets:
                    for nm in _targets(t):
                        binds.setdefault(nm, []).append(s.value if isinstance(t, ast.Name) else t)
            elif isinstance(s, (ast.AugAssign, ast.AnnAssign, ast.For, ast.With)):
                for nm in _targets(getattr(s, "target", None) or ast.Tuple(elts=[])):
                    binds.setdefault(nm, []).append(s)
        changed = True
        while changed:
            changed = False
            for nm, vals in binds.items():
                if nm not in immut and nm not in params and all(_immutable(v, immut) for v in vals):
                    immut.add(nm)
                    changed = True
        changed = True
        while changed:
            changed = False
            for s in stmts:
                new: set[str] = set()
                if isinstance(s, ast.Assign) and _names(s.value) & tainted:
                    new |= set().union(*(_targets(t) for t in s.targets))
                elif isinstance(s, (ast.AugAssign, ast.AnnAssign)) and s.value is not None and _names(s.value) & tainted:
                    new |= _targets(s.target)
                elif isinstance(s, ast.For) and _names(s.iter) & tainted:
                    new |= _targets(s.target)
                elif isinstance(s, ast.With):
                    for it in s.items:
                        if it.optional_vars is not None and _names(it.context_expr) & tainted:
                            new |= _targets(it.optional_vars)
                elif isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and _names(s) & tainted:
                    new.add(s.name)
                if isinstance(s, (ast.For, ast.AsyncFor)):
                    own = [s.iter]
                elif isinstance(s, (ast.While, ast.If)):
                    own = [s.test]
                elif isinstance(s, (ast.With, ast.AsyncWith)):
                    own = [it.context_expr for it in s.items]
                elif isinstance(s, (ast.Try, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    own = []  # their bodies are visited as separate statements
                else:
                    own = [s]
                for node in (n for part in own for n in ast.walk(part)):
                    if isinstance(node, ast.NamedExpr) and _names(node.value) & tainted:
                        new.add(node.target.id)
                    if mutation and isinstance(node, ast.Call) and _names(node) & tainted:
                        # the implementation (or an object derived from it) may mutate any mutable argument it receives
                        for a in list(node.args) + [k.value for k in node.keywords]:
                            new |= {x for x in _names(a) if x not in immut and x not in self.modules}
                        if isinstance(node.func, ast.Attribute):
                            new |= {x for x in _names(node.func.value) if x not in immut and x not in self.modules}
                if new - tainted:
                    tainted |= new
                    changed = True
        return tainted


def _statement_at(fn: ast.FunctionDef, line: int) -> ast.stmt | None:
    best = None
    for node in ast.walk(fn):
        if isinstance(node, ast.stmt) and node is not fn and node.lineno <= line <= (node.end_lineno or node.lineno):
            if best is None or (node.end_lineno - node.lineno) <= (best.end_lineno - best.lineno):
                best = node
    return best


def _is_assertion(s: ast.stmt) -> bool:
    if isinstance(s, ast.Assert):
        return True
    if isinstance(s, ast.Expr) and isinstance(s.value, ast.Call):
        f = s.value.func
        name = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        return name.startswith("assert")
    return False


def _failing_line(error: str, test_name: str) -> tuple[str, int] | None:
    hits = [(p, int(n)) for p, n, fn in _FRAME.findall(error or "") if fn == test_name]
    return hits[-1] if hits else None


# ---------------------------------------------------------------- printed NumPy arrays (assert_allclose messages)
def _parse_array(text: str):
    t = text.strip()
    if "..." in t or "nan" in t:
        return None
    t = re.sub(r",\s*dtype=[\w.]+\s*\)$", ")", t)
    if t.startswith("array(") and t.endswith(")"):
        t = t[len("array("):-1]
    t = re.sub(r"(?<![\w.])-?inf(?![\w])", lambda m: m.group(0).replace("inf", "1e999"), t)
    try:
        return ast.literal_eval(t)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return None


def _shape(v) -> tuple[int, ...] | None:
    if isinstance(v, (list, tuple)):
        if not v:
            return (0,)
        subs = {_shape(x) for x in v}
        if len(subs) != 1 or None in subs:
            return None
        return (len(v),) + subs.pop()
    return () if isinstance(v, (int, float, bool)) else None


def _at(v, idx):
    for i in idx:
        v = v[i]
    return v


def _indices(shape):
    if not shape:
        yield ()
        return
    for i in range(shape[0]):
        for rest in _indices(shape[1:]):
            yield (i,) + rest


def _broadcasts_to(small: tuple, big: tuple) -> bool:
    if len(small) > len(big) or small == big:
        return False
    return all(s in (1, b) for s, b in zip(reversed(small), reversed(big)))


def _printed(error: str, label: str) -> str | None:
    m = re.search(rf"^ {label}: (.*?)(?=^ [xy]: |^\S|\Z)", error, re.M | re.S)
    return m.group(1) if m else None


def _shape_finding(mod: _Module, tainted: set[str], stmt: ast.stmt, error: str) -> str | None:
    if not (isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Call)):
        return None
    call = stmt.value
    fname = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
    m = _SHAPES.search(error)
    if fname not in _COMPARE or not m:
        return None
    kw = {k.arg: k.value for k in call.keywords if k.arg}
    args = list(call.args[:2]) + [kw[k] for k in ("actual", "desired") if k in kw][: max(0, 2 - len(call.args))]
    if len(args) != 2:
        return None
    t0, t1 = (bool(_names(a) & tainted) for a in args)
    if t0 == t1:
        return None  # need exactly one side produced by the implementation
    sx, sy = ast.literal_eval(m.group(1)), ast.literal_eval(m.group(2))
    x, y = _parse_array(_printed(error, "x") or ""), _parse_array(_printed(error, "y") or "")
    if x is None or y is None or _shape(x) != tuple(sx) or _shape(y) != tuple(sy):
        return None
    actual, expected = (x, y) if t0 else (y, x)
    sa, se = (tuple(sx), tuple(sy)) if t0 else (tuple(sy), tuple(sx))
    if not _broadcasts_to(se, sa):
        return None  # the implementation's output is the smaller / incompatible one: possibly a real shape bug
    tol = _TOL.search(error)
    dec = _DECIMALS.search(error)
    rtol, atol = (float(tol.group(1)), float(tol.group(2))) if tol else (0.0, 1.5 * 10 ** -int(dec.group(1)) if dec else 0.0)
    off = len(sa) - len(se)
    for idx in _indices(sa):
        a = _at(actual, idx)
        e = _at(expected, tuple(0 if se[j] == 1 else idx[j + off] for j in range(len(se))))
        if isinstance(a, bool) or isinstance(e, bool):
            if a != e:
                return None
        elif abs(a - e) > atol + rtol * abs(e):
            return None
    src = ast.unparse(stmt)[:200]
    return (f"`{src}` compares the implementation output (shape {sa}) with an expected value of shape {se}. Every one of "
            f"the {len(list(_indices(sa)))} elements agrees under NumPy broadcasting within the assertion's own tolerance "
            f"(rtol={rtol:g}, atol={atol:g}), but {fname} does not broadcast, so this assertion fails for ANY implementation "
            f"that returns an output of this shape with these values. Compare with np.broadcast_to(expected, actual.shape); if the claim fixes the "
            f"output shape, assert that shape explicitly.")


def objective_defects(test_files: dict[str, str], failing: list[dict]) -> dict[str, dict]:
    """{test name: {"kind", "file", "line", "evidence"}} for failing tests with an OBJECTIVE test defect."""
    out: dict[str, dict] = {}
    mods: dict[str, _Module] = {}
    for t in failing:
        if t.get("status") != "failed":
            continue  # errors (exceptions) are diagnosed elsewhere; only genuine assertion failures are examined
        name = re.sub(r"\[.*\]$", "", t.get("name") or "")
        err = t.get("error") or ""
        loc = _failing_line(err, name)
        if loc is None or loc[0] not in test_files:
            continue
        path, line = loc
        mod = mods.setdefault(path, _Module(test_files[path]))
        if not mod.ok:
            continue
        fn = mod.function(name)
        stmt = _statement_at(fn, line) if fn is not None else None
        if stmt is None or not _is_assertion(stmt):
            continue
        tainted = mod.function_taint(fn)
        if "AssertionError" not in err and "assert " not in err:
            continue
        if not (_names(stmt) & tainted):
            out[t["name"]] = {"kind": "constant_assertion", "file": path, "line": line, "evidence": (
                f"`{ast.unparse(stmt)[:200]}` ({path}:{line}) uses no value produced by the implementation: it depends only "
                f"on constants and inputs defined in the test, so it fails for EVERY implementation. Its expected value is "
                f"wrong (or the property is impossible as written). Re-derive the expected value from the paper's equations; "
                f"do not remove or loosen the test's other assertions.")}
            continue
        # which side the implementation RETURNED (data flow only); the printed values are compared at assertion time,
        # so a possible in-place modification of the expected array does not affect the shape/value check below
        shape = _shape_finding(mod, mod.function_taint(fn, mutation=False), stmt, err)
        if shape:
            out[t["name"]] = {"kind": "broadcast_shape", "file": path, "line": line, "evidence": f"({path}:{line}) {shape}"}
    return out
