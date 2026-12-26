"""Rule-based failure diagnosis from machine-collected evidence.

Failures are classified into distinct categories; only some are repairable by changing code.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

CATEGORIES = ["test_defect", "incorrect_implementation", "dependency_or_environment_failure", "missing_research_detail",
              "numerical_instability", "dataset_mismatch", "experimental_protocol_mismatch",
              "resource_limitation", "unexplained_scientific_discrepancy"]
APPROVED_PACKAGES = {"numpy", "scipy", "sklearn", "sympy", "pytest", "hypothesis", "math", "json", "typing",
                     "dataclasses", "functools", "itertools", "collections", "warnings", "time", "random", "enum", "abc"}

_NUM = re.compile(r"\b(nan|inf|overflow|non-finite|not finite|invalid value encountered|divide by zero|underflow)\b", re.I)
_CODE = re.compile(r"\b(SyntaxError|IndentationError|NameError|TypeError|AttributeError|UnboundLocalError|"
                   r"ZeroDivisionError|IndexError|KeyError|ValueError: (?!.*raises))", re.I)
_MODULE = re.compile(r"No module named '([\w\.]+)'")
_IMPORT_NAME = re.compile(r"cannot import name '(\w+)'")


_SHAPE = re.compile(r"\(shapes \([0-9, ]*\), \([0-9, ]*\) mismatch\)")  # numpy.testing assert_allclose/array_equal
_COLLECT_BLOCK = re.compile(r"_{3,}\s*ERROR collecting (tests/\S+\.py)\s*_{3,}\n(.*?)(?=\n_{3,}\s|\n={3,}|\Z)", re.S)
_TEST_ERR = re.compile(r"^E\s+(TypeError|SyntaxError|NameError|AttributeError|IndentationError|ValueError|"
                       r"hypothesis\.errors\.InvalidArgument|InvalidArgument|ImportError|ModuleNotFoundError)", re.M)


def _test_defect(stdout: str) -> dict | None:
    """Collection errors whose traceback never enters reproduction/ and is not a missing reproduction module."""
    files, evidence = [], []
    for fname, body in _COLLECT_BLOCK.findall(stdout or ""):
        if "reproduction/" in body or "No module named 'reproduction" in body or "cannot import name" in body:
            continue
        if _TEST_ERR.search(body):
            files.append(fname)
            evidence.append(next((ln.strip() for ln in body.splitlines() if ln.startswith("E ")), body[:200]))
    return {"files": files, "evidence": evidence} if files else None


# Skip reasons that mean "a library the tests need is missing" (pytest's own text or the model's custom pytest.skip text,
# e.g. 'PyTorch not available in sandbox' from live run-1a272ac21a1f).
_MISSING_LIB = re.compile(r"could not import|No module named|\b(not|isn't|is not) (available|installed)\b|\bunavailable\b|"
                          r"\b(torch|pytorch|tensorflow|jax)\b", re.I)


@dataclass
class Diagnosis:
    id: str
    category: str
    summary: str
    evidence: list[str]
    affected_tests: list[str]
    repairable: bool
    recommendation: str  # repair | investigate_environment | experiment | terminate
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return asdict(self)


def diagnose_test_failures(results: list, sandbox, collection_error: bool, attempt: int, module_skips=None) -> Diagnosis:
    """results: list[TestResult]; sandbox: SandboxResult."""
    failing = [r for r in results if r.status in ("failed", "error")]
    names = [r.name for r in failing]
    evidence: list[str] = []
    blob = "\n".join([(r.error or "") + " " + (r.actual or "") for r in failing] + [sandbox.stdout[-4000:], sandbox.stderr[-2000:]])
    did = f"diag-{attempt}"

    if sandbox.infra_error and ("output exceeds" in sandbox.infra_error or "output has" in sandbox.infra_error):
        return Diagnosis(did, "resource_limitation", "Execution output exceeded the sandbox collection limit",
                         [sandbox.infra_error], names, False, "terminate")
    if sandbox.infra_error and not failing:
        return Diagnosis(did, "dependency_or_environment_failure", "Sandbox infrastructure failed",
                         [sandbox.infra_error], names, False, "terminate")
    if sandbox.oom_killed or sandbox.timed_out:
        why = "out-of-memory kill" if sandbox.oom_killed else "execution timeout"
        return Diagnosis(did, "resource_limitation", f"Execution stopped by resource limit ({why})",
                         [f"sandbox flag: {why}"], names, False, "terminate")
    if module_skips:
        files = sorted({f for f, _ in module_skips})
        return Diagnosis(did, "test_defect", "Test file(s) were skipped at import time, so NO test in them executed (typically a module-level importorskip for a library absent from the sandbox); this says nothing about the paper's claims", [f'{f}: {r[:160]}' for f, r in module_skips], files, True, "amend_tests", {"test_files": files})
    if "ImportError while loading conftest" in (sandbox.stdout or "") + (sandbox.stderr or ""):
        # tests/conftest.py itself is broken (live runs aeb167f79d92, be5b978478a1: a model-written Hypothesis profile used a
        # non-existent keyword), so no test ran. That is a test-harness defect, never evidence against the implementation.
        ev = [ln.strip() for ln in ((sandbox.stdout or "") + "\n" + (sandbox.stderr or "")).splitlines()
              if "conftest" in ln or ln.startswith("E ")][:4]
        return Diagnosis(did, "test_defect", "tests/conftest.py failed to load, so no test executed; the test harness must be "
                         "restored, the implementation is not implicated", ev, names, True, "amend_tests",
                         {"test_files": ["tests/conftest.py"]})
    lib_missing = sorted(m for m in _MODULE.findall(blob) if m.split(".")[0] not in APPROVED_PACKAGES
                         and not m.startswith("reproduction"))
    if failing and lib_missing and all((r.error or "").startswith("test defect (no assertion executed)") for r in failing) \
            and "cannot import name" not in blob:
        # Tests import a library the sandbox lacks (live focal-loss run-526e52919cbc: torch): rewrite them without it.
        return Diagnosis(did, "test_defect", f"The generated tests import {lib_missing}, which the sandbox image does not provide; "
                         "no assertion ran. The tests must be rewritten with the installed libraries.",
                         [f"ModuleNotFoundError: {m}" for m in lib_missing][:4], names, True, "amend_tests",
                         {"test_files": "__all__"})
    if failing and all((r.error or "").startswith("test defect (no assertion executed)") for r in failing) \
            and "No module named 'reproduction" not in blob and "cannot import name" not in blob:
        return Diagnosis(did, "test_defect", "Hypothesis rejected the generated test's own input strategy; no assertion about "
                         "the paper executed. The tests, not the implementation, need review.",
                         [(r.error or "")[:200] for r in failing[:4]], names, True, "review_tests")
    if results and all(r.status == "skipped" for r in results) and any(_MISSING_LIB.search(r.actual or "") for r in results):
        # The generated suite gated every test on a library the sandbox does not have (typically torch): a TEST defect.
        return Diagnosis(did, "test_defect", "Every test was skipped because the generated tests depend on a library that is "
                         "not in the approved sandbox; no assertion ran. The tests must be rewritten without it.",
                         [r.actual or "skipped" for r in results[:5]], [], True, "amend_tests", {"test_files": "__all__"})
    if results and all(r.status == "skipped" for r in results):
        return Diagnosis(did, "dependency_or_environment_failure", "Every test was skipped. No assertion ran.",
                         [r.actual or "skipped" for r in results[:5]], [], False, "terminate")
    td = _test_defect(sandbox.stdout)
    if td:
        return Diagnosis(did, "test_defect", "The independently generated test file itself is invalid (error raised in tests/, "
                         "not in the implementation); it must be amended with a recorded justification, never scored as a scientific failure",
                         td["evidence"], td["files"], True, "amend_tests", {"test_files": td["files"]})
    mods = {m for m in _MODULE.findall(blob)}
    unapproved = sorted(m for m in mods if m.split(".")[0] not in APPROVED_PACKAGES and m.split(".")[0] != "reproduction")
    if unapproved:
        return Diagnosis(did, "dependency_or_environment_failure",
                         f"Generated code needs packages that are not in the approved sandbox image: {unapproved}",
                         [f"ModuleNotFoundError: {m}" for m in unapproved], names, True, "investigate_environment",
                         {"unapproved_modules": unapproved})
    if any(m.startswith("reproduction") for m in mods) or _IMPORT_NAME.search(blob):
        evidence.append("missing module/symbol in generated package")
        return Diagnosis(did, "incorrect_implementation", "Generated package does not provide the required interface",
                         evidence + [l for l in blob.splitlines() if "Error" in l][:3], names, True, "repair")
    if _NUM.search(blob):
        hits = sorted({m.group(0).lower() for m in _NUM.finditer(blob)})
        return Diagnosis(did, "numerical_instability", f"Non-finite values / overflow observed ({', '.join(hits)})",
                         [l.strip() for l in blob.splitlines() if _NUM.search(l)][:4], names, True, "repair")
    if _CODE.search(blob) or collection_error:
        return Diagnosis(did, "incorrect_implementation", "Runtime/syntax error in generated code",
                         [l.strip() for l in blob.splitlines() if "Error" in l][:4], names, True, "repair")
    if failing and all(_SHAPE.search((r.error or "") + " " + (r.actual or "")) for r in failing):
        # Every failure is an array-SHAPE mismatch inside the test's own comparison (historical Gemini runs 9adc44658473
        # and 594a42e04827 compared a (1, 4) result with a (4,) row of equal values and 'repaired' correct code twice).
        # This can be a test bug or an interface bug, so the independent verifier adjudicates FIRST (once); if it confirms
        # the test, the implementation is repaired and the failure remains evidence. Nothing is weakened or excused.
        return Diagnosis(did, "incorrect_implementation", "Array shapes differ in the tests' comparisons; the independent "
                         "verifier checks whether the test compares like with like before the code is changed",
                         [f"{r.name}: {_SHAPE.search((r.error or '') + ' ' + (r.actual or '')).group(0)}" for r in failing][:5],
                         names, True, "review_tests", {"review_first": True})
    return Diagnosis(did, "incorrect_implementation",
                     "Independent tests asserting paper-derived properties failed (implementation deviates from specification)",
                     [f"{r.name}: {r.actual}" for r in failing][:5], names, True, "repair")


def diagnose_discrepancy(exp: dict, sensitivity_material: bool | None) -> Diagnosis | None:
    """Classify a reported-vs-observed mismatch for an experiment that was declared comparable."""
    from .experiment_runner import comparison_outcome

    outcome = comparison_outcome(exp)
    if outcome["status"] != "inconsistent":  # only a usable, numerically decided mismatch is a scientific discrepancy
        return None
    rep = {outcome["metric"]: outcome["reported"]}
    obs = {outcome["metric"]: outcome["observed"], "relative_error": outcome["relative_error"], "tolerance": outcome["tolerance"]}
    if sensitivity_material:
        cat, rec, msg = "missing_research_detail", "experiment", "Discrepancy coincides with a sensitivity to an unspecified parameter"
    else:
        cat, rec, msg = "unexplained_scientific_discrepancy", "terminate", "Observed value differs from the reported value and no investigated assumption explains it"
    return Diagnosis(f"diag-{exp['id']}", cat, msg, [f"reported={rep} observed={obs}"], [], False, rec)
