import pytest

from app.agents.verification import VerificationAgent
from app.schemas.test_result import TestResult
from app.services.failure_diagnosis import diagnose_test_failures
from app.services.sandbox import SandboxResult


@pytest.mark.parametrize("statuses,expected", [
    (["skipped"], "not_tested"),
    (["skipped", "error"], "inconclusive"),
    (["error"], "inconclusive"),
    (["passed", "error"], "inconclusive"),
    (["passed", "skipped"], "supported"),
    (["failed", "skipped"], "contradicted_under_tested_conditions"),
])
def test_unexecuted_assertions_are_not_negative_evidence(statuses, expected):
    tests = [{"status": status, "id": str(i), "claim_ids": ["c"]} for i, status in enumerate(statuses)]
    result = VerificationAgent.compute_verdicts([{"id": "c"}], tests, [], False)[0]
    assert result["verdict"] == expected


def test_all_tests_skipped_does_not_trigger_implementation_repair():
    t = TestResult(id="t", name="test", category="boundary", claim_ids=["c"], status="skipped",
                   expected=None, actual="missing optional library", duration_ms=None, error=None)
    sb = SandboxResult("pytest", 0, "", "", False, False, 0)
    d = diagnose_test_failures([t], sb, False, 1)
    assert not d.repairable and d.recommendation == "terminate"
