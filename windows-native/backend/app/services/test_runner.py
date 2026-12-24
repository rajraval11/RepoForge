"""Executes the frozen independent tests in the sandbox and converts JUnit XML into TestResult records."""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass

from ..schemas.test_result import TestResult, TestSpec
from . import version_manager as vm
from .sandbox import DockerSandbox, SandboxResult


@dataclass
class TestRunOutcome:
    __test__ = False
    results: list[TestResult]
    sandbox: SandboxResult
    log: str
    collection_error: bool
    module_skips: list = None  # [(test file, reason)] for files skipped at import time (e.g. module-level importorskip)


# Failures that prove NO claim assertion executed: Hypothesis rejected the test's own strategy, or an import failed
# (a library absent from the sandbox, or a missing generated module). These are errors, never scientific failures.
# Regression: live Gemini focal-loss run-526e52919cbc scored 'No module named torch' as contradicting all 3 claims.
_TEST_SETUP_DEFECT = re.compile(r"hypothesis\.errors\.(InvalidArgument|InvalidDefinition|FailedHealthCheck|Unsatisfiable)\b"
                                r"|\b(ModuleNotFoundError|ImportError): (No module named|cannot import name)"
                                # ragged nested lists built by the TEST (live LayerNorm run-60e9198a4bb9): the input itself is
                                # invalid, so the claim's assertion never ran; the test needs review, not the implementation.
                                r"|ValueError: setting an array element with a sequence")


def _first_line(s: str, n: int = 300) -> str:
    return (s or "").strip().splitlines()[0][:n] if (s or "").strip() else ""


def parse_junit(xml_bytes: bytes, specs: list[TestSpec]) -> tuple[list[TestResult], bool]:
    r, c, _ = parse_junit_ex(xml_bytes, specs)
    return r, c


def parse_junit_ex(xml_bytes: bytes, specs: list[TestSpec]) -> tuple[list[TestResult], bool, list[tuple[str, str]]]:
    module_skips: list[tuple[str, str]] = []
    by_name = {s.name: s for s in specs}
    seen: set[str] = set()
    out: list[TestResult] = []
    collection_error = False
    root = ET.fromstring(xml_bytes)
    for tc in root.iter("testcase"):
        name = re.sub(r"\[.*\]$", "", tc.get("name") or "")
        spec = by_name.get(name)
        status, detail = "passed", ""
        for ch in tc:
            if ch.tag in ("failure", "error"):
                status = "failed" if ch.tag == "failure" else "error"
                detail = (ch.get("message") or "") + "\n" + (ch.text or "")
            elif ch.tag == "skipped":
                status, detail = "skipped", ch.get("message") or ""
        if status == "failed" and _TEST_SETUP_DEFECT.search(detail):
            # Hypothesis rejected the TEST's own strategy before generating any input: no claim assertion ever ran.
            status, detail = "error", "test defect (no assertion executed): " + detail
        if not spec and status == "skipped" and (name.startswith("tests.") or not tc.get("classname")):
            path = name if name.endswith(".py") else name.replace(".", "/") + ".py"
            module_skips.append((path, detail))  # whole file skipped at import: nothing ran
            collection_error = True
            continue
        if not spec and status == "error" and "collection" in detail.lower():
            collection_error = True  # a collection failure is evidence for the diagnosis, not a test result
            continue
        seen.add(name)
        out.append(TestResult(
            id=spec.id if spec else f"test-{name}", name=name, category=spec.category if spec else "mathematical",
            claim_ids=spec.claim_ids if spec else [], status=status, expected=spec.expected if spec else None,
            actual=("passed" if status == "passed" else _first_line(detail) or status),
            duration_ms=round(float(tc.get("time") or 0) * 1000, 1),
            error=detail.strip()[:1500] if status in ("failed", "error") else None))
    for s in specs:  # tests that never ran (import/collection errors) are errors, never silently dropped
        if s.name not in seen:
            collection_error = True
            out.append(TestResult(id=s.id, name=s.name, category=s.category, claim_ids=s.claim_ids, status="error",
                                  expected=s.expected, actual="not executed (collection/import error)", duration_ms=None,
                                  error="test did not run; see execution log"))
    return out, collection_error, module_skips


def run_tests(run_id: str, specs: list[TestSpec], sandbox: DockerSandbox, timeout: int) -> TestRunOutcome:
    drift = vm.frozen_test_report(run_id)["unrecorded_changes"]
    if drift:
        raise vm.FrozenTestViolation(f"frozen tests changed without a recorded amendment: {drift}")
    files = vm.sandbox_payload(run_id, {"source", "test"})
    res = sandbox.execute(files, "pytest", {"paths": ["tests"]}, timeout=timeout)
    log = (res.stdout + ("\n" + res.stderr if res.stderr else "")).strip()
    if "junit.xml" in res.files:
        results, coll, skips = parse_junit_ex(res.files["junit.xml"], specs)
    else:
        skips = []
        coll = True
        results = [TestResult(id=s.id, name=s.name, category=s.category, claim_ids=s.claim_ids, status="error",
                              expected=s.expected, actual="not executed", duration_ms=None,
                              error=("timeout" if res.timed_out else res.infra_error or "no JUnit output"))
                   for s in specs]
    return TestRunOutcome(results, res, log[-20000:], coll, skips)
