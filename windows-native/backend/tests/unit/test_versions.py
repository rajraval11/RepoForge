import pytest

from app.database.repositories import ProjectRepo, RunRepo
from app.database.session import session_scope
from app.services import version_manager as vm
from app.services.code_generator import save_bundle
from app.schemas.agent_io import SourceFile


@pytest.fixture()
def run_id(client):
    with session_scope() as db:
        p = ProjectRepo(db).create("v", None)
        r = RunRepo(db).create(p.id, {"max_runtime_seconds": 60, "max_repair_iterations": 1, "max_experiments": 1, "max_tokens": 1000})
        return r.id


def test_version_history_is_append_only_and_deduplicated(run_id):
    a = vm.save_file(run_id, "reproduction/a.py", "x = 1\n", role="source", author="implementation", reason="init")
    b = vm.save_file(run_id, "reproduction/a.py", "x = 1\n", role="source", author="implementation", reason="same")
    c = vm.save_file(run_id, "reproduction/a.py", "x = 2\n", role="source", author="implementation", reason="fix")
    assert (a["version"], b["version"], b["changed"], c["version"]) == (1, 1, False, 2)
    assert vm.get_content(run_id, "reproduction/a.py", 1) == "x = 1\n" and vm.get_content(run_id, "reproduction/a.py") == "x = 2\n"
    assert [v["version"] for v in vm.all_versions(run_id)] == [1, 2]


def test_frozen_tests_cannot_be_silently_modified(run_id):
    vm.save_file(run_id, "tests/test_a.py", "def test_a(): assert True\n", role="test", author="verification", reason="gen", frozen=True)
    with pytest.raises(vm.FrozenTestViolation):
        vm.save_file(run_id, "tests/test_a.py", "def test_a(): pass\n", role="test", author="implementation", reason="weaken")
    assert vm.frozen_test_report(run_id)["unrecorded_changes"] == []


def test_amendment_requires_justification_and_is_recorded(run_id):
    vm.save_file(run_id, "tests/test_b.py", "def test_b(): assert 1\n", role="test", author="verification", reason="gen", frozen=True)
    with pytest.raises(ValueError):
        vm.amend_test(run_id, "tests/test_b.py", "def test_b(): assert 2\n", justification="short", author="verification")
    vm.amend_test(run_id, "tests/test_b.py", "def test_b(): assert 2\n",
                  justification="Tolerance in the original test contradicted the paper's stated epsilon.", author="verification")
    rep = vm.frozen_test_report(run_id)
    assert len(rep["amendments"]) == 1 and rep["unrecorded_changes"] == []
    assert rep["amendments"][0]["old_sha256"] != rep["amendments"][0]["new_sha256"]


def test_implementation_agent_cannot_write_tests_or_unsafe_or_policy_violating_files(run_id):
    files = [SourceFile(path="tests/test_x.py", content="def test_x(): pass\n"),
             SourceFile(path="../escape.py", content="x=1"),
             SourceFile(path="reproduction/net.py", content="import socket\n"),
             SourceFile(path="reproduction/ok.py", content="import numpy as np\n")]
    rep = save_bundle(run_id, files, author="implementation", reason="t", allowed_roles={"source"})
    assert [s["path"] for s in rep.saved] == ["reproduction/ok.py"]
    assert len(rep.rejected) == 3 and rep.policy_findings
