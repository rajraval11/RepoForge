"""One bounded correction of syntactically invalid generated tests (regression from live Gemini runs run-68f0d0c717cb and
run-375524ab8304, and historical run-a529d28a6bbe, where a single syntax slip ended the run with every claim untested)."""
import pytest

from app.database.repositories import ProjectRepo, RecordRepo, RunRepo
from app.database.session import session_scope
from app.orchestration.graph import RunExecutor
from app.schemas.agent_io import SourceFile, TestBundle
from app.schemas.test_result import TestSpec
from app.services import version_manager as vm

from ..conftest import upload_paper

BROKEN = "import numpy as np\ndef test_a():\n    assert np.allclose(1, 1),\n"
FIXED = "import numpy as np\ndef test_a():\n    assert np.allclose(1, 1)\n"


@pytest.fixture()
def job(client):
    pid = client.post("/api/v1/projects", json={"name": "syntax"}).json()["id"]
    upload_paper(client, pid, "adam")
    with session_scope() as db:
        rid = RunRepo(db).create(pid, {"max_runtime_seconds": 120, "max_repair_iterations": 0, "max_experiments": 0,
                                       "max_tokens": 5000, "objective": None}).id
        ProjectRepo(db).touch(ProjectRepo(db).get(pid), latest_run_id=rid)
    ex = RunExecutor(rid)
    ex.n_extract_paper({})
    ex.n_construct_requirements({})
    return ex


def _bundle(content):
    claim = "claim-adam-moments"
    return TestBundle(files=[SourceFile(path="tests/test_x.py", content=content)],
                      specs=[TestSpec(id="test-test_a", name="test_a", file="tests/test_x.py", category="mathematical",
                                      claim_ids=[claim], expected="e")]), []


def test_unparseable_tests_get_exactly_one_correction(job, monkeypatch):
    calls = []
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: _bundle(BROKEN))
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: (calls.append((files, ev, names))
                                                                               or ({"tests/test_x.py": FIXED}, "removed stray comma")))
    out = job.n_generate_tests({})
    assert out == {} and len(calls) == 1
    files, ev, names = calls[0]
    assert files == {"tests/test_x.py": BROKEN} and names == ["test_a"] and "syntax error" in ev[0]
    v = vm.latest_files(job.run_id)["tests/test_x.py"]
    assert v.content == FIXED and v.frozen and v.version == 1 and v.author == "verification"
    with session_scope() as db:
        rec = RecordRepo(db).get(job.run_id, "test_generation_fix", "syntax")
    assert rec["fixed"] == ["tests/test_x.py"] and rec["still_rejected"] == []


def test_failed_correction_still_ends_untested_never_contradicted(job, monkeypatch):
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: _bundle(BROKEN))
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: ({}, "rejected: still invalid"))
    out = job.n_generate_tests({})
    assert out["terminate_reason"] == "no valid independent tests could be generated"
    assert "tests/test_x.py" not in vm.latest_files(job.run_id)


# --- sandbox-library awareness (live runs 526e52919cbc, 1e0a5a17e6a2, 15b45e5f2772, 1a272ac21a1f wrote torch tests) ----------
TORCH = "import numpy as np\nimport torch\ndef test_a():\n    assert np.allclose(torch.ones(1).numpy(), 1)\n"
NUMPY_ONLY = "import numpy as np\ndef test_a():\n    assert np.allclose(np.ones(1), 1)\n"


def test_tests_importing_unavailable_library_get_one_correction_before_freezing(job, monkeypatch):
    calls = []
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: _bundle(TORCH))
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: (calls.append(ev)
                                                                               or ({"tests/test_x.py": NUMPY_ONLY}, "torch removed")))
    assert job.n_generate_tests({}) == {} and len(calls) == 1
    assert "['torch']" in calls[0][0] and "NOT installed" in calls[0][0]
    assert "SANDBOX LIBRARIES" in job.ver_agent.sandbox_note and "numpy" in job.ver_agent.sandbox_note
    v = vm.latest_files(job.run_id)["tests/test_x.py"]
    assert v.content == NUMPY_ONLY and v.frozen and v.version == 1
    with session_scope() as db:
        rec = RecordRepo(db).get(job.run_id, "test_generation_fix", "dependency")
    assert rec["fixed"] == ["tests/test_x.py"] and rec["still_unavailable_imports"] == {}
    assert len(rec["original_sha256"]["tests/test_x.py"]) == 64  # the uncorrected original stays auditable


def test_uncorrected_dependency_is_recorded_and_the_file_still_frozen(job, monkeypatch):
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: _bundle(TORCH))
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: ({}, "rejected"))
    assert job.n_generate_tests({}) == {}  # still runs; the runtime failure is then a test defect -> amend or inconclusive
    with session_scope() as db:
        rec = RecordRepo(db).get(job.run_id, "test_generation_fix", "dependency")
    assert rec["still_unavailable_imports"] == {"tests/test_x.py": ["torch"]}
    assert vm.latest_files(job.run_id)["tests/test_x.py"].content == TORCH


def test_model_conftest_is_replaced_by_the_framework_profile(job, monkeypatch):
    from app.orchestration.graph import DEFAULT_CONFTEST
    bad = "from hypothesis import settings\nsettings.register_profile('p', derender=True)\nsettings.load_profile('p')\n"
    b, w = _bundle(NUMPY_ONLY)
    b.files.append(SourceFile(path="tests/conftest.py", content=bad))
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: (b, w))
    assert job.n_generate_tests({}) == {}
    c = vm.latest_files(job.run_id)["tests/conftest.py"]
    assert c.content == DEFAULT_CONFTEST and c.author == "system" and c.frozen and c.version == 1


def test_broken_conftest_is_restored_without_an_llm_call(job, monkeypatch):
    from app.orchestration.graph import DEFAULT_CONFTEST
    vm.save_file(job.run_id, "tests/conftest.py", "import hypothesis\nhypothesis.settings(derand=True)\n", role="test",
                 author="verification", reason="legacy model conftest", frozen=True)
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda *a: pytest.fail("no LLM call is needed to restore the harness"))
    diag = {"id": "diag-1", "category": "test_defect", "evidence": ["ImportError while loading conftest"],
            "extra": {"test_files": ["tests/conftest.py"]}}
    assert job.n_amend_tests({"diagnosis": diag}) == {"amendments_done": 1}
    assert vm.latest_files(job.run_id)["tests/conftest.py"].content == DEFAULT_CONFTEST
    rep = vm.frozen_test_report(job.run_id)
    assert rep["unrecorded_changes"] == [] and rep["amendments"][0]["author"] == "system"


# --- invalid API keywords for the pinned sandbox libraries, corrected before freezing (25 Dec) ------------------------
BAD_KW = ("import numpy as np\nfrom hypothesis import given, strategies as st\nfrom hypothesis.extra.numpy import arrays\n"
          "@given(arrays(np.float64, (3,), element_st=st.floats(-1, 1)))\ndef test_a(x):\n    assert np.all(np.abs(x) <= 1)\n")
GOOD_KW = BAD_KW.replace("element_st=", "elements=")


def test_invalid_api_keyword_gets_the_single_pre_freeze_correction(job, monkeypatch):
    calls = []
    monkeypatch.setattr(job.ver_agent, "generate_tests", lambda u: _bundle(BAD_KW))
    monkeypatch.setattr(job.ver_agent, "fix_tests", lambda files, ev, names: (calls.append(ev)
                                                                               or ({"tests/test_x.py": GOOD_KW}, "elements=")))
    assert job.n_generate_tests({}) == {} and len(calls) == 1
    assert "element_st" in calls[0][0] and "not a parameter of arrays" in calls[0][0]
    assert vm.latest_files(job.run_id)["tests/test_x.py"].content == GOOD_KW
    with session_scope() as db:
        rec = RecordRepo(db).get(job.run_id, "test_generation_fix", "api")
    assert rec["fixed"] == ["tests/test_x.py"] and rec["still_invalid_api_keywords"] == {}
