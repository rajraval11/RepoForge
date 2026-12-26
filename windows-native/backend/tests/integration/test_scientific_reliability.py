"""Regression tests built from the real Stage-2 Gemini failures (25 Dec 2026), replayed offline without any LLM call.

Fixtures in tests/fixtures/historical/ are exports of the historical runs (verification/export_case.py):
- run-6b931472cf80 (SRH-Adam, full system C): test A asserted np.isclose(np.sqrt(1 - 0.999), 0.70710678); the failing
  sets [A], [A, B], [A] never matched exactly, so A was never reviewed; repair 1 replaced the paper's beta2**(t/2) with
  the textbook beta2**t 'to satisfy the expected ratio in the test suite', breaking the passing differential test.
- run-b470e726baf9 (centred RMS norm): assert_allclose(out (4, 6), beta (6,)) failed on shape only; the LLM reviewer
  called the test faithful and correct code was 'repaired' twice.
- run-e884f8439f55 (attention): the experiment script imported torch; the runtime repair kept torch, so it never ran.
"""
import json
from pathlib import Path

import pytest

from app.agents.verification import VerificationAgent
from app.orchestration import transitions as T
from app.orchestration.graph import DEFAULT_CONFTEST
from app.schemas.agent_io import CodeBundle, SourceFile
from app.schemas.experiment import ExperimentSpec
from app.schemas.test_result import TestSpec
from app.services import code_generator as cg
from app.services import test_audit
from app.services import version_manager as vm

from ..conftest import requires_docker
from .test_test_syntax_fix import job  # noqa: F401  (same real-run fixture)

CASES = Path(__file__).resolve().parent.parent / "fixtures" / "historical"
SRH, RMS, ATT = "6b931472cf80", "b470e726baf9", "e884f8439f55"
A, B = "test_first_update_size_claim", "test_differential_vs_numpy_reference"
RMS_T = "test_constant_example_maps_to_beta"


def case(rid: str) -> dict:
    return json.loads((CASES / f"run-{rid}.json").read_text(encoding="utf-8"))


def tfile(c: dict) -> tuple[str, str]:
    f = next(f for f in c["files"] if f["path"].startswith("tests/") and f["path"] != "tests/conftest.py")
    return f["path"], f["content"]


def source(c: dict, version: int) -> tuple[str, str]:
    f = next(f for f in c["files"] if f["path"].startswith("reproduction/") and f["path"] != "reproduction/__init__.py"
             and f["version"] == version)
    return f["path"], f["content"]


def failing(c: dict) -> list[dict]:
    return [t for t in c["tests"] if t["status"] in ("failed", "error")]


def seed(ex, c: dict, *, versions=(1,), tests=None, runs=()):
    """Historical frozen tests + source versions in order; test records and test_run records as given."""
    path, content = tfile(c)
    vm.save_file(ex.run_id, path, content, role="test", author="verification", reason="historical frozen test", frozen=True)
    vm.save_file(ex.run_id, "tests/conftest.py", DEFAULT_CONFTEST, role="test", author="system", reason="framework", frozen=True)
    vm.save_file(ex.run_id, "reproduction/__init__.py", "", role="source", author="implementation", reason="package")
    for v in versions:
        p, body = source(c, v)
        vm.save_file(ex.run_id, p, body, role="source", author="implementation", reason=f"historical v{v}")
    ex._replace("test_spec", [(t["id"], TestSpec(id=t["id"], name=t["name"], file=path, category=t["category"],
                                                 claim_ids=["claim-adam-moments"], expected=t["expected"] or "e").model_dump())
                              for t in c["tests"]])
    ex._replace("test", [(t["id"], {**t, "claim_ids": ["claim-adam-moments"]}) for t in (tests or c["tests"])])
    ex._replace("test_run", [(f"run-{i + 1:02d}", r) for i, r in enumerate(runs)])


# ------------------------------------------------------------------ fix 3: objective test-defect analysis (static only)
def test_historical_constant_assertion_is_an_objective_test_defect():
    c = case(SRH)
    path, content = tfile(c)
    found = test_audit.objective_defects({path: content}, failing(c))
    assert set(found) == {A} and found[A]["kind"] == "constant_assertion" and found[A]["line"] == 22
    assert "fails for EVERY implementation" in found[A]["evidence"]


def test_implementation_dependent_assertion_in_the_same_test_is_not_excused():
    # the second assertion of A (too-tight rtol on the implementation's update) is a real failure mode: never excused
    c = case(SRH)
    path, content = tfile(c)
    err = (f"assert False\n{path}:23: in {A}\n    assert np.isclose(update_magnitude, alpha * 0.70710678, rtol=1e-4)\n"
           "E   assert False")
    assert test_audit.objective_defects({path: content}, [{"name": A, "status": "failed", "error": err}]) == {}


def test_assertions_on_arrays_the_implementation_could_mutate_are_not_constant():
    c = case(SRH)
    path, content = tfile(c)
    line = next(i for i, ln in enumerate(content.splitlines(), 1) if "assert_array_equal(theta, theta_copy)" in ln)
    err = f"AssertionError: \nArrays are not equal\n{path}:{line}: in test_input_immutability\n"
    assert test_audit.objective_defects({path: content}, [{"name": "test_input_immutability", "status": "failed",
                                                           "error": err}]) == {}


def test_historical_differential_failure_is_genuine_evidence():
    c = case(SRH)
    path, content = tfile(c)
    line = next(i for i, ln in enumerate(content.splitlines(), 1) if "assert_allclose(out_theta, ref_theta)" in ln)
    err = (f"AssertionError: \nNot equal to tolerance rtol=1e-07, atol=0\n\nMismatched elements: 2 / 2 (100%)\n"
           f" x: array([ 0.999, -0.999])\n y: array([ 0.998, -0.998])\n{path}:{line}: in {B}\n")
    assert test_audit.objective_defects({path: content}, [{"name": B, "status": "failed", "error": err}]) == {}


def test_historical_broadcast_shape_mismatch_is_an_objective_test_defect():
    c = case(RMS)
    path, content = tfile(c)
    found = test_audit.objective_defects({path: content}, failing(c))
    assert set(found) == {RMS_T} and found[RMS_T]["kind"] == "broadcast_shape"
    assert "(4, 6)" in found[RMS_T]["evidence"] and "(6,)" in found[RMS_T]["evidence"]


def _rms_variant(expected_expr: str, err_shapes: str, x: str, y: str):
    c = case(RMS)
    path, content = tfile(c)
    content = content.replace("np.testing.assert_allclose(out, beta, atol=1e-12, rtol=1e-12)",
                              f"np.testing.assert_allclose(out, {expected_expr}, atol=1e-12, rtol=1e-12)")
    err = (f"AssertionError: \nNot equal to tolerance rtol=1e-12, atol=1e-12\n\n(shapes {err_shapes} mismatch)\n x: {x}\n"
           f" y: {y}\n{path}:25: in {RMS_T}\n    np.testing.assert_allclose(...)\n")
    return test_audit.objective_defects({path: content}, [{"name": RMS_T, "status": "failed", "error": err}])


def test_implementation_output_with_the_smaller_shape_may_be_a_real_bug_and_is_not_excused():
    # mirrored case: the implementation returned (6,) where the test expects a (4, 6) result
    assert _rms_variant("np.zeros((4, 6))", "(6,), (4, 6)", "array([0., 0., 0., 0., 0., 0.])",
                        "array([[0., 0., 0., 0., 0., 0.],\n       [0., 0., 0., 0., 0., 0.],\n"
                        "       [0., 0., 0., 0., 0., 0.],\n       [0., 0., 0., 0., 0., 0.]])") == {}


def test_broadcastable_shapes_with_different_values_are_genuine_failures():
    ones = "array([[1., 1., 1., 1., 1., 1.],\n       [0., 0., 0., 0., 0., 0.],\n       [0., 0., 0., 0., 0., 0.],\n" \
           "       [0., 0., 0., 0., 0., 0.]])"
    assert _rms_variant("beta", "(4, 6), (6,)", ones, "array([0., 0., 0., 0., 0., 0.])") == {}


def test_values_that_cannot_be_read_are_never_excused():
    assert _rms_variant("beta", "(4, 6), (6,)", "array([[0., 0., ..., 0.]])", "array([0., 0., 0., 0., 0., 0.])") == {}


def test_dynamic_access_to_the_implementation_disables_the_analysis():
    c = case(SRH)
    path, content = tfile(c)
    dyn = (content.replace("import pytest\n", "import pytest\nimport importlib\n")
           + "\n\ndef _impl():\n    return importlib.import_module('reproduction.srh_adam')\n")
    err = next(t for t in failing(c))["error"].replace(f"{path}:22:", f"{path}:23:")
    assert test_audit.objective_defects({path: dyn}, [{"name": A, "status": "failed", "error": err}]) == {}


# ------------------------------------------------------------------ fix 1: per-test persistence
def test_a_test_failing_in_both_of_the_last_two_runs_is_reviewed_although_the_failing_sets_differ(job):  # noqa: F811
    c = case(SRH)
    a_only = [dict(t, error="AssertionError: assert False") if t["name"] == A else t for t in c["tests"]]  # not objective
    runs = c["test_runs"][:2]                                     # historical failing sets [A] then [A, B]
    job._replace("test", [(t["id"], t) for t in a_only])
    job._replace("test_run", [(f"run-{i + 1:02d}", r) for i, r in enumerate(runs)])
    out = job.n_evaluate_tests({"repair_iter": 1, "amendments_done": 0})
    assert out["diagnosis"]["recommendation"] == "review_tests"
    assert out["diagnosis"]["extra"]["review_targets"] == [A]   # B failed once only: not reviewed yet
    assert T.after_evaluate({"amendments_done": 0, **out}, 3) == "review_tests"
    # the historical third execution ([A, B] -> [A]) also routes A to review; a reviewed test is not reviewed again
    job._replace("test_run", [(f"run-{i + 1:02d}", r) for i, r in enumerate(c["test_runs"])])
    assert job.n_evaluate_tests({"repair_iter": 2})["diagnosis"]["extra"]["review_targets"] == [A]
    again = job.n_evaluate_tests({"repair_iter": 2, "reviewed_tests": [A]})
    assert again["diagnosis"]["recommendation"] == "repair"


def test_review_is_restricted_to_the_repeatedly_failing_tests(job, monkeypatch):  # noqa: F811
    c = case(SRH)
    job._replace("test", [(t["id"], dict(t, status="failed", error="AssertionError")) if t["name"] in (A, B) else (t["id"], t)
                          for t in c["tests"]])
    seen = []
    monkeypatch.setattr(job.ver_agent, "review_failing_test",
                        lambda files, failing, claims, suspect, req: (seen.append([f["name"] for f in failing]) or
                                                                      (True, "faithful", {})))
    out = job.n_review_tests({"diagnosis": {"extra": {"review_targets": [A]}}, "reviewed_tests": []})
    assert seen == [[A]] and out["reviewed_tests"] == [A]


# ------------------------------------------------------------------ fix 2: regression guard for paper-derived behaviour
def _srh_after_repair(job, *, prev_failing=(A,), cur_failing=(A, B), test_v=1):
    """State after historical repair 1 (v1 paper formula -> v2 textbook formula) and its test run."""
    c = case(SRH)
    seed(job, c, versions=(1, 2))
    src = source(c, 1)[0]
    names = [t["name"] for t in c["tests"]]
    tv = {"tests/conftest.py": 1, tfile(c)[0]: 1}
    job._put("repair", "repair-1", {"iteration": 1, "root_cause": c["repairs"][0]["root_cause"], "diagnosis": "incorrect_implementation",
                                    "files": [{"path": src, "version": 2, "changed": True}], "notes": ""})
    runs = [{"attempt": 1, "failing_tests": list(prev_failing), "passed_tests": [n for n in names if n not in prev_failing],
             "source_versions": {"reproduction/__init__.py": 1, src: 1}, "test_versions": tv},
            {"attempt": 2, "failing_tests": list(cur_failing), "passed_tests": [n for n in names if n not in cur_failing],
             "source_versions": {"reproduction/__init__.py": 1, src: 2}, "test_versions": {**tv, tfile(c)[0]: test_v}}]
    tests = [dict(t, status="failed" if t["name"] in cur_failing else "passed",
                  error=t["error"] or ("AssertionError: \nNot equal to tolerance" if t["name"] in cur_failing else None))
             for t in c["tests"]]
    job._replace("test", [(t["id"], {**t, "claim_ids": ["claim-adam-moments"]}) for t in tests])
    job._replace("test_run", [(f"run-{i + 1:02d}", r) for i, r in enumerate(runs)])
    return c, src


def test_historical_formula_tuning_repair_is_reverted_and_the_tests_rerun(job):  # noqa: F811
    c, src = _srh_after_repair(job)
    out = job.n_evaluate_tests({"repair_iter": 1, "amendments_done": 0})
    assert out["diagnosis"]["recommendation"] == "rerun_tests"
    assert T.after_evaluate({"repair_iter": 1, **out}, 3) == "run_tests"          # no LLM call before the re-run
    latest = vm.latest_files(job.run_id)[src]
    assert latest.version == 3 and latest.author == "system" and latest.content == source(c, 1)[1]
    assert "beta2 ** (t / 2.0)" in latest.content and "reverted repair 1" in latest.reason
    rec = job._get("repair", "repair-1")
    assert rec["reverted"] is True and rec["regressed_tests"] == [B]
    # both historical versions stay on record (nothing is deleted)
    assert [v["version"] for v in vm.all_versions(job.run_id) if v["path"] == src] == [1, 2, 3]
    # the next evaluation does not revert again (bounded: once per repair)
    assert job._revert_regressing_repair({"repair_iter": 1}, job._list("test_run")) is None


def test_the_next_repair_is_told_which_change_was_undone(job, monkeypatch):  # noqa: F811
    _srh_after_repair(job)
    job.n_evaluate_tests({"repair_iter": 1})
    seen = {}

    def fake_repair(u, current, failures, d, n):
        seen.update(d)
        raise RuntimeError("stop")
    monkeypatch.setattr(job.impl_agent, "repair", fake_repair)
    with pytest.raises(RuntimeError):
        job.n_diagnose_repair({"repair_iter": 1, "diagnosis": {"category": "incorrect_implementation", "summary": "x"}})
    assert seen["summary"].startswith("Repair 1 was REVERTED") and B in seen["summary"]


def test_a_legitimate_formula_correction_is_kept(job):  # noqa: F811
    # historical repair 2: textbook beta2**t (v2) -> paper beta2**(t/2) (v3); it broke no passing test (B started passing)
    c = case(SRH)
    seed(job, c, versions=(1, 2, 3))
    src = source(c, 1)[0]
    names = [t["name"] for t in c["tests"]]
    tv = {"tests/conftest.py": 1, tfile(c)[0]: 1}
    job._put("repair", "repair-2", {"iteration": 2, "root_cause": c["repairs"][1]["root_cause"], "files": [
        {"path": src, "version": 3, "changed": True}], "diagnosis": "incorrect_implementation", "notes": ""})
    job._replace("test_run", [(f"run-{i + 1:02d}", {**r, "passed_tests": [n for n in names if n not in r["failing_tests"]],
                                                     "test_versions": tv}) for i, r in enumerate(c["test_runs"])])
    assert job._revert_regressing_repair({"repair_iter": 2}, job._list("test_run")) is None
    out = job.n_evaluate_tests({"repair_iter": 2, "amendments_done": 0})
    assert out["diagnosis"]["recommendation"] != "rerun_tests"
    assert vm.latest_files(job.run_id)[src].version == 3 and job._get("repair", "repair-2").get("reverted") is None


def test_no_revert_when_a_test_was_amended_between_the_runs(job):  # noqa: F811
    _srh_after_repair(job, test_v=2)
    assert job._revert_regressing_repair({"repair_iter": 1}, job._list("test_run")) is None


# ------------------------------------------------------------------ fix 3 in the workflow: amend, never repair / trust LLM
def test_constant_assertion_goes_to_a_recorded_amendment_not_to_code_repair(job, monkeypatch):  # noqa: F811
    c = case(SRH)
    seed(job, c, runs=c["test_runs"][:1])
    out = job.n_evaluate_tests({"repair_iter": 0, "amendments_done": 0})
    d = out["diagnosis"]
    assert d["category"] == "test_defect" and d["recommendation"] == "amend_tests"
    assert d["extra"]["test_files"] == [tfile(c)[0]] and d["extra"]["objective_defects"] == [A]
    assert T.after_evaluate({"amendments_done": 0, **out}, 3) == "amend_tests"
    assert job._get("test_audit", "audit-01")["defects"][A]["kind"] == "constant_assertion"
    seen = {}
    fixed = tfile(c)[1].replace("assert np.isclose(expected_ratio, 0.70710678, rtol=1e-5)",
                                    "expected_ratio = np.sqrt(1.0 / (1.0 + np.sqrt(beta2)))")
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: (seen.update(ev=ev, names=names) or
                                                                               ({tfile(c)[0]: fixed}, "paper ratio")))
    assert job.n_amend_tests({**out, "amendments_done": 0}) == {"amendments_done": 1}
    assert "OBJECTIVE TEST DEFECT (constant_assertion)" in seen["ev"][0] and A in seen["names"]
    rep = vm.frozen_test_report(job.run_id)
    assert rep["unrecorded_changes"] == [] and len(rep["amendments"]) == 1


def test_broadcast_shape_defect_is_amended_instead_of_asking_the_llm(job):  # noqa: F811
    c = case(RMS)
    seed(job, c, runs=c["test_runs"][:1])
    out = job.n_evaluate_tests({"repair_iter": 0, "amendments_done": 0})
    assert out["diagnosis"]["recommendation"] == "amend_tests"       # was 'review_tests' (review_first) historically
    assert "broadcast_shape" in out["diagnosis"]["evidence"][0]


def test_llm_reviewer_cannot_overrule_the_objective_evidence(job, monkeypatch):  # noqa: F811
    c = case(RMS)
    seed(job, c, runs=c["test_runs"][:1])
    hist = c["reviews"][0]["reason"]                                 # the historical 'valid' verdict
    seen = {}
    monkeypatch.setattr(job.ver_agent, "review_failing_test",
                        lambda files, failing, claims, suspect, req: (seen.update(s=suspect) or (True, hist, {})))
    path, content = tfile(c)
    amended = content.replace("np.testing.assert_allclose(out, beta, atol=1e-12, rtol=1e-12)",
                              "np.testing.assert_allclose(out, np.broadcast_to(beta, out.shape), atol=1e-12, rtol=1e-12)")
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: ({path: amended}, "broadcast the expected row"))
    out = job.n_review_tests({"amendments_done": 0, "reviewed_tests": []})
    assert "OBJECTIVE EVIDENCE" in seen["s"]                          # the reviewer was shown the evidence
    assert out["review_amended"] is True and out["amendments_done"] == 1
    assert T.after_review(out, 3) == "run_tests"
    rv = job._list("test_review")[-1]
    assert rv["objective_override"] is True and rv["test_valid"] is False and rv["llm_test_valid"] is True
    assert hist[:60] in rv["reason"]                                  # the overruled reason stays on record
    assert vm.latest_files(job.run_id)[path].content == amended


def test_without_amendment_budget_an_objective_defect_is_inconclusive_never_contradicted(job, monkeypatch):  # noqa: F811
    c = case(RMS)
    seed(job, c, runs=c["test_runs"][:1])
    out = job.n_evaluate_tests({"repair_iter": 0, "amendments_done": T.MAX_TEST_AMENDMENTS})
    assert "objective test defect" in out["terminate_reason"]       # no repair is spent on correct code
    monkeypatch.setattr(job.ver_agent, "review_failing_test", lambda *a: (True, c["reviews"][0]["reason"], {}))
    rv = job.n_review_tests({"amendments_done": T.MAX_TEST_AMENDMENTS, "reviewed_tests": []})
    assert "unresolved" in rv["terminate_reason"]
    invalid = VerificationAgent.invalidated_tests(job._list("test_review"), [], job._list("test"))
    assert RMS_T in invalid
    claim = {"id": "claim-adam-moments", "statement": "s", "source_page": 1, "source_excerpt": "x", "equation_ids": [],
             "implementation_paths": []}
    only = [dict(t, claim_ids=["claim-adam-moments"]) for t in job._list("test") if t["name"] == RMS_T]
    assert VerificationAgent.compute_verdicts([claim], only, [], False, invalid)[0]["verdict"] == "inconclusive"


# ------------------------------------------------------------------ fix 4: experiment dependencies checked before execution
def _att_plan():
    c = case(ATT)
    script = next(f for f in c["files"] if f["path"] == "experiments/exp_variance.py" and f["version"] == 1)
    spec = ExperimentSpec(id="exp_variance", hypothesis="variance of q.k grows with d_k", script=script["path"],
                          varied={"d_k": [16, 64, 256, 1024]}, seeds=[0, 1, 2], primary_metric="empirical_variance",
                          kind="variance_check")
    from types import SimpleNamespace
    return SimpleNamespace(specs=[spec], scripts=[SourceFile(path=script["path"], content=script["content"])]), script


def test_historical_torch_experiment_gets_one_correction_before_execution(job, monkeypatch):  # noqa: F811
    plan, script = _att_plan()
    cg.save_bundle(job.run_id, plan.scripts, author="experimentation", reason="pre-registered", allowed_roles={"experiment"})
    numpy_only = (script["content"].replace("import torch\n", "").replace("torch.manual_seed(s)", "rng = np.random.default_rng(s)")
                  .replace("torch.randn(1000, d_k)", "rng.standard_normal((1000, d_k))")
                  .replace("torch.matmul(q, k.T)", "np.matmul(q, k.T)")
                  .replace("float(torch.var(scores).item())", "float(np.var(scores))"))
    calls = []
    monkeypatch.setattr(job.exp_agent, "repair_script",
                        lambda path, s, log, spec: (calls.append((path, log, spec.id)) or (numpy_only, "numpy instead of torch")))
    assert job._correct_experiment_dependencies(plan) == {}
    assert len(calls) == 1 and "['torch']" in calls[0][1] and "BEFORE any execution" in calls[0][1]
    v = vm.latest_files(job.run_id)[script["path"]]
    assert v.version == 2 and "torch" not in v.content
    rec = job._get("experiment_generation_fix", "dependency")["files"][0]
    assert rec["fixed"] is True and rec["still_unavailable_imports"] == [] and len(rec["original_sha256"]) == 64
    assert [x["version"] for x in vm.all_versions(job.run_id) if x["path"] == script["path"]] == [1, 2]  # original kept


def test_uncorrectable_experiment_is_reported_not_executed(job, monkeypatch):  # noqa: F811
    plan, script = _att_plan()
    cg.save_bundle(job.run_id, plan.scripts, author="experimentation", reason="pre-registered", allowed_roles={"experiment"})
    monkeypatch.setattr(job.exp_agent, "repair_script", lambda *a: (None, "could not"))
    assert job._correct_experiment_dependencies(plan) == {script["path"]: ["torch"]}
    assert job._get("experiment_generation_fix", "dependency")["files"][0]["fixed"] is False


def test_valid_experiment_scripts_never_trigger_a_correction(job, monkeypatch):  # noqa: F811
    plan, script = _att_plan()
    ok = script["content"].replace("import torch\n", "")
    cg.save_bundle(job.run_id, [SourceFile(path=script["path"], content=ok)], author="experimentation", reason="r",
                   allowed_roles={"experiment"})
    monkeypatch.setattr(job.exp_agent, "repair_script", lambda *a: pytest.fail("no correction needed"))
    assert job._correct_experiment_dependencies(plan) == {}
    assert job._get("experiment_generation_fix", "dependency") is None


def test_experiment_repair_prompt_names_the_sandbox_libraries(job, monkeypatch):  # noqa: F811
    plan, script = _att_plan()
    job._sandbox_libraries()
    seen = {}
    monkeypatch.setattr(job.exp_agent.llm, "structured",
                        lambda task, schema, system, prompt, context=None: (seen.update(p=prompt) or CodeBundle(files=[])))
    job.exp_agent.repair_script(script["path"], script["content"], "ModuleNotFoundError: No module named 'torch'", plan.specs[0])
    assert "SANDBOX LIBRARIES" in seen["p"] and "NOT installed: torch" in seen["p"] and "numpy" in seen["p"]


# ------------------------------------------------------------------ the historical SRH loop, executed in the Docker sandbox
@requires_docker
def test_srh_history_replayed_in_the_sandbox(job, monkeypatch):  # noqa: F811
    c = case(SRH)
    path, content = tfile(c)
    src = source(c, 1)[0]
    seed(job, c, tests=[], runs=())
    first = job.n_run_tests({})
    assert job._list("test_run")[-1]["failing_tests"] == [A] and first["tests_green"] is False
    # historical repair 1 (formula tuned to the defective test), applied exactly as the repair node records it
    rep = cg.save_bundle(job.run_id, [SourceFile(path=src, content=source(c, 2)[1])], author="implementation",
                         reason="repair 1", allowed_roles={"source"})
    job._put("repair", "repair-1", {"iteration": 1, "root_cause": c["repairs"][0]["root_cause"],
                                    "diagnosis": "incorrect_implementation", "files": [s for s in rep.saved if s["changed"]]})
    job.n_run_tests({"repair_iter": 1})
    assert sorted(job._list("test_run")[-1]["failing_tests"]) == sorted([A, B])     # B regressed, as in history
    out = job.n_evaluate_tests({"repair_iter": 1})
    assert out["diagnosis"]["recommendation"] == "rerun_tests"
    job.n_run_tests({"repair_iter": 1})
    assert job._list("test_run")[-1]["failing_tests"] == [A]                          # paper formula restored
    out = job.n_evaluate_tests({"repair_iter": 1, "amendments_done": 0})
    assert out["diagnosis"]["recommendation"] == "amend_tests"                        # objective defect, not repair 2
    fixed = content.replace("    assert np.isclose(expected_ratio, 0.70710678, rtol=1e-5)\n"
                            "    assert np.isclose(update_magnitude, alpha * 0.70710678, rtol=1e-4)\n",
                            "    expected_ratio = np.sqrt(1.0 / (1.0 + np.sqrt(beta2)))\n"
                            "    assert np.isclose(update_magnitude, alpha * expected_ratio, rtol=1e-4)\n")
    assert fixed != content
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: ({path: fixed}, "ratio from Eq. 4"))
    job.n_amend_tests({**out, "amendments_done": 0})
    green = job.n_run_tests({"repair_iter": 1})
    assert green["tests_green"] is True and vm.get_content(job.run_id, src) == source(c, 1)[1]


@requires_docker
def test_rms_history_replayed_in_the_sandbox(job):  # noqa: F811
    c = case(RMS)
    seed(job, c, tests=[], runs=())
    job.n_run_tests({})
    assert job._list("test_run")[-1]["failing_tests"] == [RMS_T]
    out = job.n_evaluate_tests({"repair_iter": 0, "amendments_done": 0})
    assert out["diagnosis"]["recommendation"] == "amend_tests"
    assert job._get("test_audit", "audit-01")["defects"][RMS_T]["kind"] == "broadcast_shape"
