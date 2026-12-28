"""Exercise the real freeze and amendment routes using only scripted model responses."""
import pytest

from app.orchestration import transitions
from app.orchestration.graph import RunExecutor
from app.services import version_manager as vm
from .test_test_syntax_fix import job, _bundle

CORRECT = """def test_a():
    x = [4, 0, 6]
    reference = [4, 5, 6]
    assert mae(predict(x), reference) == 0.375
"""
WRONG = CORRECT.replace("[4, 0, 6]", "[4, 5, 6]")


def prepare(job, monkeypatch, correction):
    u = job._get("extraction", "extraction")
    quote = "MAE was 0.375."
    u["claims"] = [dict(id="claim-adam-moments", statement=quote, source_excerpt=quote, source_page=2)]
    u["reported_results"] = [{"value": 0.375, "source_page": 2}]
    job._put("extraction", "extraction", u)
    job._put("paper", "paper", {"pages": [{"page": 2, "text": quote,
             "tables": ["Observed | 4 | 0 | 6\nClean | 4 | 5 | 6"]}]})
    calls = []
    def fix(files, evidence, names):
        calls.append(evidence)
        return {"tests/test_x.py": correction}, "reviewed the input data"
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: _bundle(WRONG))
    monkeypatch.setattr(job.ver_agent, "fix_tests", fix)
    assert job.n_generate_tests({}) == {}
    assert len(calls) == 1 and "page 2" in calls[0][0]
    assert "Observed | 4 | 0" in job.ver_agent.paper_note == job.exp_agent.paper_note


def test_fixed_before_freeze(job, monkeypatch):
    prepare(job, monkeypatch, CORRECT)
    version = vm.latest_files(job.run_id)["tests/test_x.py"]
    assert version.frozen and version.content == CORRECT
    assert not job._get("test_generation_fix", "protocol")["still_mismatched"]
    assert not job._protocol_issues()


@pytest.mark.parametrize("green", [True, False])
def test_substitution_is_never_a_pass_or_an_implementation_repair(job, monkeypatch, green):
    prepare(job, monkeypatch, WRONG)
    resumed = RunExecutor(job.run_id)
    assert resumed._protocol_issues()
    result = resumed.n_evaluate_tests({"tests_green": green})
    assert transitions.after_evaluate(result, 3) == "amend_tests"
    result = resumed.n_evaluate_tests({"tests_green": green, "amendments_done": 2})
    assert transitions.after_evaluate(result, 3) == "verify"
    assert not result["tests_green"] and "protocol" in result["terminate_reason"]
