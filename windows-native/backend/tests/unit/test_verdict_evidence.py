"""Regression tests for the P0 verdict defect: absence of evidence must never become scientific support.

Every experiment record here is built the way run_experiment builds it (analyse() on raw rows), so the tests exercise the
real data path, not hand-written conclusion strings.
"""
import json
import math

import pytest

from app.agents.verification import VerificationAgent
from app.schemas.experiment import ExperimentSpec
from app.services.assumption_registry import apply_experiments, register
from app.services.experiment_runner import analyse, comparison_outcome, run_experiment
from app.services.failure_diagnosis import diagnose_discrepancy
from app.services.sandbox import SandboxResult

CLAIM = {"id": "c1", "statement": "ratio is about 1.0", "source_page": 1, "source_excerpt": "x", "equation_ids": [],
         "implementation_paths": []}


def spec(**kw):
    base = dict(id="exp-1", hypothesis="h", script="experiments/x.py", varied={"p": [1]}, primary_metric="m", seeds=[0, 1],
                claim_ids=["c1"], reported_metrics={"m": 1.0}, comparison_valid=True, tolerance=0.1)
    base.update(kw)
    return ExperimentSpec(**base)


def experiment(s: ExperimentSpec, rows, status="completed"):
    """Mirror run_experiment's record layout."""
    metrics, conclusion = analyse(s, rows) if status == "completed" else (None, f"experiment did not complete ({status})")
    return {"id": s.id, "status": status, "comparison_valid": s.comparison_valid, "reported_metrics": s.reported_metrics,
            "metrics": metrics, "conclusion": conclusion,
            "configuration": {"primary_metric": s.primary_metric, "tolerance": s.tolerance, "claim_ids": s.claim_ids,
                              "seeds": s.seeds, "assumption_id": s.assumption_id}}


def rows(*vals, metric="m"):
    return [{"value": 1, "seed": i, "metrics": {metric: v}} for i, v in enumerate(vals)]


def verdict(tests=(), exps=(), blocked=False):
    return VerificationAgent.compute_verdicts([dict(CLAIM)], list(tests), list(exps), blocked)[0]


def t(status, i=0):
    return {"id": f"t{i}", "name": f"t{i}", "claim_ids": ["c1"], "status": status, "category": "mathematical"}


# 1. empty experiment results never establish support -------------------------------------------------------------
def test_empty_rows_with_declared_comparison_is_inconclusive_not_supported():
    e = experiment(spec(), [])
    assert comparison_outcome(e)["status"] == "unusable"
    v = verdict(exps=[e])
    assert v["verdict"] == "inconclusive", v
    assert "no finite values" in e["conclusion"] and "not possible" in e["conclusion"]


def test_exact_reported_p0_reproduction_case():
    """Zero rows + reported metric + comparison_valid=True + no tests: previously returned 'supported'."""
    e = {"id": "e", "status": "completed", "comparison_valid": True, "reported_metrics": {"m": 1.0},
         "conclusion": "no finite values were produced for the primary metric",
         "metrics": {"primary_metric": "m", "per_value": {}, "n_runs": 0, "nonfinite_runs": 0},
         "configuration": {"claim_ids": ["c1"], "primary_metric": "m", "tolerance": 0.1}}
    assert verdict(exps=[e])["verdict"] == "inconclusive"


# 2. missing metrics never establish support -------------------------------------------------------------------------
def test_rows_missing_the_primary_metric_are_unusable():
    e = experiment(spec(), rows(1.0, 1.0, metric="other"))
    assert comparison_outcome(e)["status"] == "unusable" and verdict(exps=[e])["verdict"] == "inconclusive"


def test_reported_metric_name_mismatch_is_unusable():
    e = experiment(spec(reported_metrics={"different_metric": 1.0}), rows(1.0, 1.0))
    o = comparison_outcome(e)
    assert o["status"] == "unusable" and "do not include" in o["reason"]
    assert verdict(exps=[e])["verdict"] == "inconclusive"


@pytest.mark.parametrize("rep", [None, float("nan"), float("inf"), "1.0", True])
def test_missing_or_nonfinite_reported_value_is_unusable(rep):
    e = experiment(spec(reported_metrics={"m": rep}), rows(1.0, 1.0))
    assert comparison_outcome(e)["status"] == "unusable" and verdict(exps=[e])["verdict"] == "inconclusive"


# 3. NaN and infinite measurements never establish support -------------------------------------------------------------
@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), None, "1.0"])
def test_all_nonfinite_measurements_are_unusable(bad):
    e = experiment(spec(), rows(bad, bad))
    assert comparison_outcome(e)["status"] == "unusable" and verdict(exps=[e])["verdict"] == "inconclusive"


def test_partially_nonfinite_measurements_do_not_count_as_consistent():
    e = experiment(spec(), rows(1.0, float("nan")))  # the finite half alone would look 'consistent'
    o = comparison_outcome(e)
    assert o["status"] == "unusable" and "1 of 2" in o["reason"]
    assert verdict(exps=[e])["verdict"] == "inconclusive"
    assert not e["conclusion"].startswith("consistent")


# 4 + 5. skipped tests and collection errors never create false contradictions -----------------------------------------
@pytest.mark.parametrize("statuses,expected", [
    (["skipped", "skipped"], "not_tested"),
    (["error"], "inconclusive"),
    (["error", "skipped"], "inconclusive"),
    (["passed", "error"], "inconclusive"),
    (["passed", "skipped"], "supported"),
])
def test_unexecuted_tests_never_contradict(statuses, expected):
    v = verdict(tests=[t(s, i) for i, s in enumerate(statuses)])
    assert v["verdict"] == expected and v["verdict"] != "contradicted_under_tested_conditions"


def test_collection_errors_with_unusable_experiment_stay_inconclusive_even_when_blocked():
    e = experiment(spec(), [])
    assert verdict(tests=[t("error")], exps=[e], blocked=True)["verdict"] == "inconclusive"


# 6. failed experiments never count as successful evidence -------------------------------------------------------------
@pytest.mark.parametrize("status", ["failed", "running", "planned"])
def test_failed_or_unfinished_experiment_is_not_evidence(status):
    e = experiment(spec(), [], status=status)
    assert comparison_outcome(e)["status"] == "unusable" and verdict(exps=[e])["verdict"] == "inconclusive"


def test_failed_experiment_with_stale_consistent_text_is_still_not_evidence():
    e = experiment(spec(), [], status="failed")
    e["conclusion"] = "consistent with reported m=1.0"  # text must never decide a verdict
    assert verdict(exps=[e])["verdict"] == "inconclusive"


def test_skipped_for_budget_experiment_is_not_evidence():
    e = experiment(spec(), [], status="skipped")
    assert comparison_outcome(e)["status"] == "not_comparable" and verdict(exps=[e])["verdict"] == "not_tested"


# 7. comparisons require matching metrics and valid protocols -----------------------------------------------------------
@pytest.mark.parametrize("valid", [False, None])
def test_undeclared_or_invalid_protocol_never_decides(valid):
    e = experiment(spec(comparison_valid=valid), rows(1.0, 1.0))
    assert comparison_outcome(e)["status"] == "not_comparable" and verdict(exps=[e])["verdict"] == "not_tested"


def test_comparison_recomputed_from_numbers_not_conclusion_text():
    e = experiment(spec(), rows(1.0, 1.0))
    e["conclusion"] = "inconsistent with reported m=1.0"  # tampered text
    assert comparison_outcome(e)["status"] == "consistent" and verdict(exps=[e])["verdict"] == "supported"


def test_negative_or_missing_tolerance_is_unusable():
    e = experiment(spec(), rows(1.0, 1.0))
    e["configuration"]["tolerance"] = -0.1
    assert comparison_outcome(e)["status"] == "unusable"
    del e["configuration"]["tolerance"]
    assert comparison_outcome(e)["status"] == "unusable"


# 8. verdicts use actual executed evidence ------------------------------------------------------------------------------
def test_unlinked_experiment_does_not_affect_claim():
    e = experiment(spec(claim_ids=["other"]), rows(5.0, 5.0))
    assert verdict(tests=[t("passed")], exps=[e])["verdict"] == "supported"


def test_evidence_summary_reports_unusable_comparison():
    v = verdict(tests=[t("passed")], exps=[experiment(spec(), [])])
    assert v["verdict"] == "supported"  # supported by the executed test, not by the empty experiment
    assert "unusable" in v["evidence_summary"] and "1/1 executed tests passed" in v["evidence_summary"]


# 9. missing evidence -> not_tested / inconclusive ----------------------------------------------------------------------
def test_no_evidence_at_all_is_not_tested():
    assert verdict()["verdict"] == "not_tested"


# 10. valid supporting and contradicting evidence still works -----------------------------------------------------------
def test_valid_consistent_experiment_supports():
    e = experiment(spec(), rows(1.04, 0.98))
    o = comparison_outcome(e)
    assert o["status"] == "consistent" and math.isclose(o["observed"], 1.01)
    assert verdict(exps=[e])["verdict"] == "supported"
    assert e["conclusion"].startswith("consistent")


def test_hypothesis_strategy_defect_is_an_error_not_a_scientific_failure():
    """Regression from live Gemini focal-loss run-58bee5802533: InvalidArgument from the test's own strategy was scored as failed."""
    from app.schemas.test_result import TestSpec
    from app.services.test_runner import parse_junit
    xml = b"""<?xml version="1.0"?><testsuites><testsuite name="pytest">
<testcase classname="tests.test_focal_loss" name="test_props" time="0.1"><failure message="hypothesis.errors.InvalidArgument: min_value=0.01 cannot be exactly represented as a float of width 32">trace</failure></testcase>
<testcase classname="tests.test_focal_loss" name="test_real" time="0.1"><failure message="AssertionError: assert 0.5 == 0.25">trace</failure></testcase>
</testsuite></testsuites>"""
    specs = [TestSpec(id=f"test-{n}", name=n, file="tests/test_focal_loss.py", category="property", claim_ids=["c1"], expected="e")
             for n in ("test_props", "test_real")]
    res, _ = parse_junit(xml, specs)
    st = {r.name: r.status for r in res}
    assert st == {"test_props": "error", "test_real": "failed"}  # a genuine assertion failure stays a failure
    only_defect = VerificationAgent.compute_verdicts([dict(CLAIM)], [res[0].model_dump()], [], False)[0]
    assert only_defect["verdict"] == "inconclusive"


def test_import_failure_inside_a_test_is_never_a_contradiction():
    """Regression from live Gemini focal-loss run-526e52919cbc: every test hit `No module named 'torch'` inside its body and
    all three claims were reported contradicted_under_tested_conditions although no assertion executed."""
    from app.schemas.test_result import TestSpec
    from app.services.test_runner import parse_junit
    cases = [("t_torch", "ModuleNotFoundError: No module named 'torch'"),
             ("t_impl", "ModuleNotFoundError: No module named 'reproduction.focal'"),
             ("t_name", "ImportError: cannot import name 'focal_loss' from 'reproduction.focal_loss'"),
             ("t_real", "AssertionError: assert 0.5 == 0.25")]
    xml = ("<?xml version='1.0'?><testsuites><testsuite name='pytest'>" + "".join(
        f"<testcase classname='tests.test_f' name='{n}' time='0.1'><failure message=\"{m}\">trace</failure></testcase>"
        for n, m in cases) + "</testsuite></testsuites>").encode()
    specs = [TestSpec(id=f"test-{n}", name=n, file="tests/test_f.py", category="mathematical", claim_ids=["c1"], expected="e")
             for n, _ in cases]
    res, _ = parse_junit(xml, specs)
    assert {r.name: r.status for r in res} == {"t_torch": "error", "t_impl": "error", "t_name": "error", "t_real": "failed"}
    torch_only = VerificationAgent.compute_verdicts([dict(CLAIM)], [r.model_dump() for r in res[:1]], [], False)[0]
    assert torch_only["verdict"] == "inconclusive"
    from app.services.failure_diagnosis import diagnose_test_failures
    from app.services.sandbox import SandboxResult
    sbr = SandboxResult("pytest", 1, "", "", False, False, 1.0)
    d_torch = diagnose_test_failures(res[:1], sbr, False, 1)  # tests need rewriting without the missing library
    assert d_torch.category == "test_defect" and d_torch.recommendation == "amend_tests" and d_torch.extra["test_files"] == "__all__"
    assert diagnose_test_failures(res[1:2], sbr, False, 1).category == "incorrect_implementation"  # missing generated module


def test_suite_gated_on_unavailable_library_is_routed_to_test_amendment():
    """Regression from live Gemini runs run-1e0a5a17e6a2 and run-15b45e5f2772: every test skipped on importorskip('torch')."""
    from app.orchestration import transitions as T
    from app.schemas.test_result import TestResult
    from app.services.failure_diagnosis import diagnose_test_failures
    from app.services.sandbox import SandboxResult
    sk = [TestResult(id=f"t{i}", name=f"t{i}", category="differential", claim_ids=["c1"], status="skipped", expected=None,
                     actual="could not import 'torch': No module named 'torch'", duration_ms=None, error=None) for i in range(3)]
    d = diagnose_test_failures(sk, SandboxResult("pytest", 0, "", "", False, False, 1.0), False, 1)
    assert d.category == "test_defect" and d.recommendation == "amend_tests" and d.extra["test_files"] == "__all__"
    assert T.after_evaluate({"tests_green": False, "diagnosis": d.to_dict()}, 2) == "amend_tests"
    # tests that cannot run for want of a library are INVALID tests: the claim is explicitly inconclusive (was not_tested)
    v = VerificationAgent.compute_verdicts([dict(CLAIM)], [s.model_dump() for s in sk], [], False)[0]
    assert v["verdict"] == "inconclusive" and "3 errors" in v["evidence_summary"]
    custom = [s.model_copy(update={"actual": "PyTorch not available in sandbox"}) for s in sk]  # live run-1a272ac21a1f
    assert diagnose_test_failures(custom, SandboxResult("pytest", 0, "", "", False, False, 1.0), False, 1).recommendation == "amend_tests"
    other = [s.model_copy(update={"actual": "requires a GPU"}) for s in sk]
    assert diagnose_test_failures(other, SandboxResult("pytest", 0, "", "", False, False, 1.0), False, 1).recommendation == "terminate"


def test_reviewer_rejected_test_is_not_evidence():
    """Regression from live Gemini LayerNorm run-60e9198a4bb9: 1 passed + 1 reviewer-rejected failure gave partially_supported."""
    reviews = [{"tests": ["t1"], "test_valid": False, "reason": "ragged inputs crash inside the test"}]
    invalid = VerificationAgent.invalidated_tests(reviews, [])
    assert invalid == {"t1"}
    tests = [t("passed", 0), t("failed", 1)]
    assert VerificationAgent.compute_verdicts([dict(CLAIM)], tests, [], False)[0]["verdict"] == "partially_supported"  # old
    v = VerificationAgent.compute_verdicts([dict(CLAIM)], tests, [], False, invalid)[0]
    assert v["verdict"] == "inconclusive" and "1 errors" in v["evidence_summary"]
    only_rejected = VerificationAgent.compute_verdicts([dict(CLAIM)], [t("failed", 1)], [], False, invalid)[0]
    assert only_rejected["verdict"] == "inconclusive"  # never contradicted by a test the reviewer rejected


def test_reviewed_and_amended_test_counts_again():
    reviews = [{"tests": ["t1"], "test_valid": False, "reason": "r", "amended": True}]
    assert VerificationAgent.invalidated_tests(reviews, []) == frozenset()
    legacy = [{"tests": ["t1"], "test_valid": False, "reason": "r"}]  # record written before the 'amended' flag existed
    amend = [{"path": "tests/x.py", "justification": "REVIEWED after implementation failure (t1): bound was conditional"}]
    assert VerificationAgent.invalidated_tests(legacy, amend) == frozenset()
    assert VerificationAgent.invalidated_tests([{"tests": ["t1"], "test_valid": True, "reason": "ok"}], []) == frozenset()


def test_valid_inconsistent_experiment_contradicts():
    e = experiment(spec(), rows(2.0, 2.0))
    assert comparison_outcome(e)["status"] == "inconsistent"
    assert verdict(exps=[e])["verdict"] == "contradicted_under_tested_conditions"


def test_mixed_valid_evidence_is_partial():
    e = experiment(spec(), rows(2.0, 2.0))
    assert verdict(tests=[t("passed")], exps=[e])["verdict"] == "partially_supported"
    assert verdict(tests=[t("failed")], exps=[experiment(spec(), rows(1.0, 1.0))])["verdict"] == "partially_supported"


def test_failed_executed_test_contradicts():
    assert verdict(tests=[t("failed")])["verdict"] == "contradicted_under_tested_conditions"


# downstream consumers -----------------------------------------------------------------------------------------------
def test_empty_comparison_is_not_reported_as_a_scientific_discrepancy():
    assert diagnose_discrepancy(experiment(spec(), []), False) is None
    assert diagnose_discrepancy(experiment(spec(), rows(1.0, 1.0)), False) is None
    d = diagnose_discrepancy(experiment(spec(), rows(2.0, 2.0)), False)
    assert d is not None and d.category == "unexplained_scientific_discrepancy"


def test_assumption_not_marked_investigated_by_empty_experiment():
    a = register([{"id": "asm", "description": "d", "source_evidence": None, "chosen_interpretation": "x",
                   "alternatives": ["y"], "risk_level": "high"}])
    s = spec(assumption_id="asm", reported_metrics=None, comparison_valid=False, varied={"p": [1, 2]})
    empty = apply_experiments(a, [experiment(s, [])], False)[0]
    assert empty.status == "not_investigated" and "no usable" in empty.uncertainty
    nan = apply_experiments(a, [experiment(s, rows(float("nan"), 1.0))], False)[0]
    assert nan.status == "not_investigated"
    good_rows = [{"value": v, "seed": i, "metrics": {"m": float(v) + 0.01 * i}} for v in (1, 2) for i in range(2)]
    ok = apply_experiments(a, [experiment(s, good_rows)], False)[0]
    assert ok.status == "investigated"


@pytest.mark.parametrize("raw", [b"not json", b"[]", b'{"rows": {"a": 1}}', b'{"no_rows": []}', b"\xff\xfe"])
def test_malformed_experiment_output_is_a_failed_experiment_not_a_crash(client, raw):
    from app.database.repositories import ProjectRepo, RunRepo
    from app.database.session import session_scope
    with session_scope() as db:
        p = ProjectRepo(db).create("malformed", None)
        run_id = RunRepo(db).create(p.id, {"max_runtime_seconds": 60, "max_repair_iterations": 0, "max_experiments": 1,
                                           "max_tokens": 1000}).id

    class FakeSandbox:  # returns exactly what a hostile/buggy script could write; nothing is executed here
        def execute(self, files, mode, args, timeout):
            return SandboxResult(mode, 0, "", "", False, False, 0.1, files={"exp-1.json": raw})

    e = run_experiment(run_id, spec(), FakeSandbox(), 30)
    assert e.status == "failed" and e.metrics is None and "not valid" in e.conclusion
    assert verdict(exps=[e.model_dump()])["verdict"] == "inconclusive"


def test_valid_experiment_output_round_trips_through_run_experiment(client):
    from app.database.repositories import ProjectRepo, RunRepo
    from app.database.session import session_scope
    with session_scope() as db:
        p = ProjectRepo(db).create("valid-output", None)
        run_id = RunRepo(db).create(p.id, {"max_runtime_seconds": 60, "max_repair_iterations": 0, "max_experiments": 1,
                                           "max_tokens": 1000}).id
    payload = json.dumps({"experiment": "default", "varied_param": "p", "rows": rows(1.02, 0.99)}).encode()

    class FakeSandbox:
        def execute(self, files, mode, args, timeout):
            return SandboxResult(mode, 0, "", "", False, False, 0.1, files={"exp-1.json": payload})

    e = run_experiment(run_id, spec(), FakeSandbox(), 30).model_dump()
    assert e["status"] == "completed" and comparison_outcome(e)["status"] == "consistent"
    assert e["metrics"]["comparison"]["status"] == "consistent"
    assert verdict(exps=[e])["verdict"] == "supported"


def test_amended_test_that_still_fails_without_confirmation_cannot_contradict():
    """Regression from live LayerNorm run-7590fcd36eec: the reviewer rewrote a defective batch-independence test, the
    rewrite kept the defect (it compared unrelated rows) and correct per-row code was reported contradicted."""
    amended = [{"tests": ["t1", "t0"], "test_valid": False, "reason": "zero-variance rows", "amended": True}]
    tests = [t("passed", 0), t("failed", 1)]
    invalid = VerificationAgent.invalidated_tests(amended, [], tests)
    assert invalid == {"t1"}  # the amended test that passed (t0) still counts as evidence
    v = VerificationAgent.compute_verdicts([dict(CLAIM)], tests, [], False, invalid)[0]
    assert v["verdict"] == "inconclusive" and "1 errors" in v["evidence_summary"]
    only = VerificationAgent.compute_verdicts([dict(CLAIM)], [t("failed", 1)], [], False,
                                              VerificationAgent.invalidated_tests(amended, [], [t("failed", 1)]))[0]
    assert only["verdict"] == "inconclusive"
    # a later review that CONFIRMS the amended test restores it as contradicting evidence
    confirmed = amended + [{"tests": ["t1"], "test_valid": True, "reason": "faithful"}]
    assert VerificationAgent.invalidated_tests(confirmed, [], tests) == frozenset()
    # without test results the earlier behaviour is unchanged
    assert VerificationAgent.invalidated_tests(amended, []) == frozenset()


def test_optional_missing_library_skip_does_not_erase_executed_passes():
    """Found by the browser E2E on 25 Dec: the offline Adam reference suite has one torch-gated differential test that skips.
    With 4/4 executed passes the claim was downgraded to 'inconclusive'. Executed evidence decides; the skip is reported only."""
    skipped = dict(t("skipped", 9), actual="could not import 'torch': No module named 'torch'")
    v = VerificationAgent.compute_verdicts([dict(CLAIM)], [t("passed", 0), t("passed", 1), skipped], [], False)[0]
    assert v["verdict"] == "supported" and "2/2 executed tests passed, 1 skipped, 0 errors" in v["evidence_summary"]
    failing = VerificationAgent.compute_verdicts([dict(CLAIM)], [t("failed", 0), skipped], [], False)[0]
    assert failing["verdict"] == "contradicted_under_tested_conditions"  # the skip never softens or hardens a real failure
    only = VerificationAgent.compute_verdicts([dict(CLAIM)], [skipped], [], False)[0]
    assert only["verdict"] == "inconclusive"  # nothing executed: still explicit, never 'supported' or 'not_tested'
