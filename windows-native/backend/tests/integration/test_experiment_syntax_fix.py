"""One bounded syntax correction for generated experiment scripts (regression: historical Gemini run 9ee046fba0c7 rejected
both experiment scripts for 'invalid syntax', so no experiment ran even though every test passed)."""
from types import SimpleNamespace

import pytest

from app.database.repositories import RecordRepo
from app.database.session import session_scope
from app.schemas.agent_io import SourceFile
from app.services import code_generator as cg
from app.services import version_manager as vm

from .test_test_syntax_fix import job  # noqa: F401  (same real-run fixture)

BROKEN = "import json, sys\ndef main(cfg, out):\n    json.dump({'rows': []}, open(out, 'w'),\nmain(*sys.argv[1:])\n"
FIXED = "import json, sys\ndef main(cfg, out):\n    json.dump({'rows': []}, open(out, 'w'))\nmain(*sys.argv[1:])\n"
PATH = "experiments/exp_a.py"


def _plan(content):
    return SimpleNamespace(scripts=[SourceFile(path=PATH, content=content)],
                           specs=[SimpleNamespace(id="exp-a", script=PATH)])


def _save(ex, content):
    return cg.save_bundle(ex.run_id, [SourceFile(path=PATH, content=content)], author="experimentation",
                          reason="pre-registered experiment harness", allowed_roles={"experiment"})


def _record(ex):
    with session_scope() as db:
        return RecordRepo(db).get(ex.run_id, "experiment_generation_fix", "syntax")


def test_rejected_script_gets_exactly_one_correction(job, monkeypatch):  # noqa: F811
    rep = _save(job, BROKEN)
    assert rep.rejected and "syntax error" in rep.rejected[0]["reason"]
    calls = []
    monkeypatch.setattr(job.exp_agent, "repair_script",
                        lambda path, script, log, spec: (calls.append((path, script, log, spec.id)) or (FIXED, "closed paren")))
    job._correct_experiment_syntax(_plan(BROKEN), rep.rejected)
    assert len(calls) == 1 and calls[0][1] == BROKEN and "SyntaxError" in calls[0][2] and calls[0][3] == "exp-a"
    v = vm.latest_files(job.run_id)[PATH]
    assert v.content == FIXED and v.version == 1 and v.author == "experimentation"
    rec = _record(job)["files"][0]
    assert rec["fixed"] is True and rec["experiment"] == "exp-a" and len(rec["original_sha256"]) == 64


def test_a_correction_that_is_still_invalid_is_rejected_again_and_recorded(job, monkeypatch):  # noqa: F811
    rep = _save(job, BROKEN)
    still_broken = FIXED.replace("def main(cfg, out):", "def main(cfg, out)")   # missing colon: still a SyntaxError
    monkeypatch.setattr(job.exp_agent, "repair_script", lambda *a: (still_broken, "tried"))
    job._correct_experiment_syntax(_plan(BROKEN), rep.rejected)
    assert PATH not in vm.latest_files(job.run_id)              # never saved: the experiment simply does not run
    assert _record(job)["files"][0]["fixed"] is False


def test_unsafe_correction_is_blocked_by_the_same_policy_scan(job, monkeypatch):  # noqa: F811
    rep = _save(job, BROKEN)
    unsafe = FIXED.replace("import json, sys", "import json, sys, subprocess")
    monkeypatch.setattr(job.exp_agent, "repair_script", lambda *a: (unsafe, "added a helper"))
    job._correct_experiment_syntax(_plan(BROKEN), rep.rejected)
    assert PATH not in vm.latest_files(job.run_id) and _record(job)["files"][0]["fixed"] is False


def test_valid_scripts_never_trigger_a_model_call(job, monkeypatch):  # noqa: F811
    rep = _save(job, FIXED)
    assert not rep.rejected
    monkeypatch.setattr(job.exp_agent, "repair_script", lambda *a: pytest.fail("no correction needed"))
    job._correct_experiment_syntax(_plan(FIXED), rep.rejected)
    assert _record(job) is None
