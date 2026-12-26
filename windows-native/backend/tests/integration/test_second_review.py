"""Second independent review when a reviewer-amended test still fails (regression: historical Gemini LayerNorm run
7590fcd36eec; the amendment kept the defect, the code was 'repaired' twice and the claim ended inconclusive)."""
from app.agents.verification import VerificationAgent
from app.orchestration import transitions as T

from .test_test_syntax_fix import job  # noqa: F401  (same real-run fixture)

FAIL = {"id": "test-t1", "name": "t1", "category": "property", "claim_ids": ["claim-adam-moments"], "status": "failed",
        "expected": "e", "actual": "AssertionError: Not equal to tolerance", "duration_ms": 1.0,
        "error": "AssertionError: Not equal to tolerance\nFalsifying example: x_single=[[1,0]], x_batch=[[0,0]]"}
AMENDED = {"tests": ["t1"], "test_valid": False, "reason": "zero-variance rows", "amended": True}


def _seed(ex, *, tests=(FAIL,), reviews=(AMENDED,), failing=("t1",)):
    ex._replace("test", [(t["id"], t) for t in tests])
    ex._replace("test_review", [(f"review-{i + 1}", r) for i, r in enumerate(reviews)])
    ex._replace("test_run", [("run-01", {"attempt": 1, "failing_tests": list(failing), "passed": 0, "failed": len(failing),
                                         "skipped": 0, "source_versions": {}, "duration_s": 1.0})])


def test_amended_test_that_still_fails_gets_one_second_review(job):  # noqa: F811
    _seed(job)
    state = {"amendments_done": 1, "repair_iter": 0, "reviewed_tests": ["t1"]}
    out = job.n_evaluate_tests(state)
    assert out["diagnosis"]["recommendation"] == "review_tests" and out["second_review"] == ["t1"]
    assert out["suspect_reason"].startswith("SECOND REVIEW")
    assert T.after_evaluate({**state, **out}, 3) == "review_tests"          # routed to the verifier, not to code repair


def test_second_review_happens_at_most_once_and_respects_the_amendment_budget(job):  # noqa: F811
    _seed(job)
    runs = job._list("test_run")
    assert job._needs_second_review({"amendments_done": 1, "second_review_tests": ["t1"]}, runs, "incorrect_implementation") == []
    assert job._needs_second_review({"amendments_done": T.MAX_TEST_AMENDMENTS}, runs, "incorrect_implementation") == []
    assert job._needs_second_review({"amendments_done": 1}, runs, "test_defect") == []   # not a genuine assertion failure
    _seed(job, failing=("t1", "t2"))                                                       # an un-amended test also fails:
    assert job._needs_second_review({"amendments_done": 1}, job._list("test_run"), "incorrect_implementation") == []
    _seed(job, reviews=({"tests": ["t1"], "test_valid": False, "reason": "r", "amended": False},))
    assert job._needs_second_review({"amendments_done": 1}, job._list("test_run"), "incorrect_implementation") == []


def _review(ex, monkeypatch, decision):
    _seed(ex)
    monkeypatch.setattr(ex.ver_agent, "review_failing_test", lambda files, failing, claims, suspect, req: (
        decision[0], decision[1], decision[2]) if suspect.startswith("SECOND REVIEW") else (_ for _ in ()).throw(AssertionError))
    state = {"amendments_done": 1, "second_review": ["t1"], "reviewed_tests": ["t1"],
             "suspect_reason": "SECOND REVIEW. This test was already amended..."}
    return ex.n_review_tests(state)


def test_confirmed_amendment_counts_as_evidence_again(job, monkeypatch):  # noqa: F811
    out = _review(job, monkeypatch, (True, "the claim predicts equal rows for these inputs", {}))
    assert out["second_review_tests"] == ["t1"] and out["second_review"] == []
    reviews = job._list("test_review")
    assert reviews[-1]["second_review"] is True and reviews[-1]["test_valid"] is True
    assert VerificationAgent.invalidated_tests(reviews, [], job._list("test")) == frozenset()   # failure is now evidence


def test_second_review_that_still_finds_a_defect_without_a_fix_keeps_the_test_out_of_the_verdict(job, monkeypatch):  # noqa: F811
    out = _review(job, monkeypatch, (False, "review found a defect but proposed no safe, complete amendment", {}))
    assert out["terminate_reason"] and out["blocked_by_environment"] is True
    assert VerificationAgent.invalidated_tests(job._list("test_review"), [], job._list("test")) == {"t1"}
    v = VerificationAgent.compute_verdicts([{"id": "claim-adam-moments", "statement": "s", "source_page": 1,
                                             "source_excerpt": "x", "equation_ids": [], "implementation_paths": []}],
                                           job._list("test"), [], False,
                                           VerificationAgent.invalidated_tests(job._list("test_review"), [], job._list("test")))[0]
    assert v["verdict"] == "inconclusive"                                       # never 'contradicted' by a disputed test


SHAPE = {**FAIL, "actual": "AssertionError: ", "error": "AssertionError: \nNot equal to tolerance\n(shapes (1, 4), (4,) mismatch)"}


def test_shape_mismatch_goes_to_review_once_then_to_repair(job):  # noqa: F811
    _seed(job, tests=(SHAPE,), reviews=())
    first = job.n_evaluate_tests({"amendments_done": 0, "repair_iter": 0})
    assert first["diagnosis"]["recommendation"] == "review_tests"
    assert T.after_evaluate({"amendments_done": 0, **first}, 3) == "review_tests"
    # the verifier confirmed the test (it was reviewed and found valid): now the implementation must change
    _seed(job, tests=(SHAPE,), reviews=({"tests": ["t1"], "test_valid": True, "reason": "faithful"},))
    again = job.n_evaluate_tests({"amendments_done": 0, "repair_iter": 0, "reviewed_tests": ["t1"]})
    assert again["diagnosis"]["recommendation"] == "repair"
    # this fixture allows 0 repairs, so the run stops honestly instead of repairing; with budget left it would repair
    assert again["terminate_reason"] == "repair budget of 0 iteration(s) exhausted"
    routed = {k: v for k, v in again.items() if k != "terminate_reason"}
    assert T.after_evaluate({"amendments_done": 0, "repair_iter": 0, **routed}, 3) == "diagnose_repair"
