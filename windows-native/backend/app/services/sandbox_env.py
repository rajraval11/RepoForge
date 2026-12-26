"""What generated tests may import: the exact libraries inside the Docker sandbox image.

The sandbox reports its installed packages (runner.py `manifest` mode). When that probe is unavailable, the pinned
versions from `sandbox/requirements.txt` are used. The verification agent is told this list verbatim, and generated
tests are checked against it before they are frozen (live Gemini runs 526e52919cbc, 1e0a5a17e6a2, 15b45e5f2772 and
1a272ac21a1f wrote torch-based tests for an image without torch, so no assertion ran).
"""
from __future__ import annotations

import ast
import sys

# sandbox/requirements.txt (the image is built from it; torch only with --build-arg INSTALL_TORCH=1)
PINNED = {"numpy": "1.26.4", "scipy": "1.13.1", "scikit-learn": "1.5.2", "sympy": "1.13.3", "pytest": "8.3.3",
          "hypothesis": "6.115.0"}
PINNED_PYTHON = "3.11"
# distribution -> import names it provides (including transitive dependencies installed with it)
IMPORT_NAMES = {"numpy": {"numpy"}, "scipy": {"scipy"}, "scikit-learn": {"sklearn", "joblib", "threadpoolctl"},
                "sympy": {"sympy", "mpmath"}, "pytest": {"pytest", "_pytest", "pluggy", "iniconfig", "packaging"},
                "hypothesis": {"hypothesis", "attr", "attrs", "sortedcontainers"}, "torch": {"torch"}}
# commonly requested by models; named explicitly in the prompt when absent
NOTABLE_ABSENT = ("torch", "tensorflow", "jax", "pandas", "numba", "cupy")
LOCAL = {"reproduction", "tests", "conftest"}


def libraries(manifest: dict | None) -> tuple[dict[str, str], str, str]:
    """(installed {distribution: version}, python version, source) from a sandbox manifest, else the pinned list."""
    pk = {k: v for k, v in ((manifest or {}).get("packages") or {}).items() if v}
    if pk:
        py = str((manifest or {}).get("python") or PINNED_PYTHON).split()[0]
        return dict(sorted(pk.items())), py, "detected from the sandbox image"
    return dict(PINNED), PINNED_PYTHON, "pinned image requirements (sandbox probe unavailable)"


def importable(installed: dict[str, str]) -> set[str]:
    mods = set(sys.stdlib_module_names) | LOCAL
    for dist in installed:
        mods |= IMPORT_NAMES.get(dist, {dist.replace("-", "_")})
    return mods


def prompt_block(installed: dict[str, str], python: str, what: str = "tests") -> str:
    have = ", ".join(f"{k} {v}" for k, v in installed.items())
    names = importable(installed)
    absent = [m for m in NOTABLE_ABSENT if m not in names]
    if what == "tests":
        tail = ("not even inside a test or via pytest.importorskip; write any differential reference with NumPy/SciPy inside "
                "the test instead.")
    else:
        tail = f"use NumPy/SciPy (and the module under test) in the {what} instead."
    return (f"SANDBOX LIBRARIES (exact; the {what} run offline in this image and nothing can be installed): Python {python}; {have}. "
            f"Import ONLY these, the Python standard library, and the module under test from `reproduction.`. "
            + (f"NOT installed: {', '.join(absent)} - do not import them, {tail}" if absent else ""))


# Keyword arguments accepted by frequently misused test APIs, for the PINNED sandbox versions (hypothesis 6.115,
# numpy 1.26). Historical Gemini tests called arrays(element_strategy=...), arrays(element_st=...) and
# floats(allow_inf=...): each cost a sandbox run and an amendment although it is detectable before freezing.
API_KEYWORDS = {
    "arrays": {"dtype", "shape", "elements", "fill", "unique"},
    "floats": {"min_value", "max_value", "allow_nan", "allow_infinity", "allow_subnormal", "width", "exclude_min",
               "exclude_max"},
    "integers": {"min_value", "max_value"},
    "array_shapes": {"min_dims", "max_dims", "min_side", "max_side"},
    "lists": {"elements", "min_size", "max_size", "unique_by", "unique"},
    "assert_allclose": {"actual", "desired", "rtol", "atol", "equal_nan", "err_msg", "verbose"},
    "settings": {"backend", "parent", "max_examples", "derandomize", "database", "verbosity", "phases", "stateful_step_count",
                 "report_multiple_bugs", "suppress_health_check", "deadline", "print_blob"},
}
# module aliases that make a bare name above unambiguous (st.floats, hnp.arrays, np.testing.assert_allclose, ...)
_API_OWNERS = {"arrays": ("hypothesis",), "array_shapes": ("hypothesis",), "floats": ("hypothesis",),
               "integers": ("hypothesis",), "lists": ("hypothesis",), "settings": ("hypothesis",),
               "assert_allclose": ("numpy",)}


def invalid_api_keywords(source: str) -> list[str]:
    """'floats(allow_inf=...)'-style calls whose keyword does not exist in the pinned library version.
    Only names imported from hypothesis/numpy are checked, so a user-defined floats() is never flagged."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    owners: dict[str, str] = {}  # local alias -> top-level module
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                owners[(a.asname or a.name).split(".")[0]] = a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                owners[a.asname or a.name] = node.module.split(".")[0]
    found: list[str] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        if isinstance(f, ast.Name):
            name, root = f.id, owners.get(f.id)
        elif isinstance(f, ast.Attribute):
            name, base = f.attr, f.value
            while isinstance(base, ast.Attribute):
                base = base.value
            root = owners.get(base.id) if isinstance(base, ast.Name) else None
        else:
            continue
        if name not in API_KEYWORDS or root not in _API_OWNERS[name]:
            continue
        for kw in node.keywords:
            if kw.arg and kw.arg not in API_KEYWORDS[name]:
                found.append(f"{name}({kw.arg}=...) on line {node.lineno}: '{kw.arg}' is not a parameter of {name} "
                             f"in the sandbox version (valid: {', '.join(sorted(API_KEYWORDS[name]))})")
    return found


def unavailable_imports(source: str, allowed: set[str]) -> list[str]:
    """Top-level module names a test file imports (import / from-import / importorskip) that the sandbox lacks."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return []
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            found.add(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            f = node.func
            name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
            if name == "importorskip" and node.args and isinstance(node.args[0], ast.Constant) \
                    and isinstance(node.args[0].value, str):
                found.add(node.args[0].value.split(".")[0])
    return sorted(m for m in found if m not in allowed)
