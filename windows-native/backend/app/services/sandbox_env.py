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


def prompt_block(installed: dict[str, str], python: str) -> str:
    have = ", ".join(f"{k} {v}" for k, v in installed.items())
    names = importable(installed)
    absent = [m for m in NOTABLE_ABSENT if m not in names]
    return (f"SANDBOX LIBRARIES (exact; the tests run offline in this image and nothing can be installed): Python {python}; {have}. "
            f"Import ONLY these, the Python standard library, and the module under test from `reproduction.`. "
            + (f"NOT installed: {', '.join(absent)} - do not import them, not even inside a test or via pytest.importorskip; "
               f"write any differential reference with NumPy/SciPy inside the test instead." if absent else ""))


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
