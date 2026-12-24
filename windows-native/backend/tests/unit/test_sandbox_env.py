"""Sandbox library awareness and the invalid-test classifications added after the 18 incomplete live Gemini runs."""
from app.services import sandbox_env as senv
from app.services.failure_diagnosis import diagnose_test_failures
from app.services.sandbox import SandboxResult
from app.services.test_runner import parse_junit
from app.schemas.test_result import TestResult, TestSpec

ALLOWED = senv.importable(senv.PINNED)


def test_unavailable_imports_finds_every_form():
    src = ("import numpy as np\nimport math, os.path\nfrom scipy import special\nfrom reproduction.adam import adam_step\n"
           "from . import helpers\nimport pytest\nimport torch\nfrom jax import numpy as jnp\n"
           "def test_x():\n    t = pytest.importorskip('tensorflow')\n    import pandas\n")
    assert senv.unavailable_imports(src, ALLOWED) == ["jax", "pandas", "tensorflow", "torch"]
    assert senv.unavailable_imports("import numpy\nfrom hypothesis.extra.numpy import arrays\nimport sklearn\n", ALLOWED) == []
    assert senv.unavailable_imports("def broken(:\n", ALLOWED) == []  # syntax is reported by the policy scan instead


def test_libraries_come_from_the_sandbox_manifest_when_available():
    manifest = {"python": "3.11.10", "packages": {"numpy": "1.26.4", "scipy": "1.13.1", "torch": "2.5.1", "jax": None}}
    installed, py, source = senv.libraries(manifest)
    assert installed == {"numpy": "1.26.4", "scipy": "1.13.1", "torch": "2.5.1"} and py == "3.11.10" and "detected" in source
    block = senv.prompt_block(installed, py)
    assert "torch 2.5.1" in block and "NOT installed: tensorflow, jax" in block
    assert senv.unavailable_imports("import torch\n", senv.importable(installed)) == []


def test_pinned_fallback_says_torch_is_absent():
    for m in (None, {}, {"packages": {}}, {"image": "fixture", "packages": {}}):
        installed, py, source = senv.libraries(m)
        assert installed == senv.PINNED and py == "3.11" and "pinned" in source
    block = senv.prompt_block(senv.PINNED, "3.11")
    assert "numpy 1.26.4" in block and "hypothesis 6.115.0" in block and "NOT installed: torch" in block


def test_pinned_list_matches_the_image_requirements():
    from pathlib import Path
    req = Path(__file__).resolve().parents[2] / "sandbox" / "requirements.txt"
    pins = dict(line.split("==") for line in req.read_text().split() if "==" in line)
    assert pins == senv.PINNED


def test_ragged_input_built_by_the_test_is_a_test_defect():
    """Live LayerNorm run-60e9198a4bb9: ragged nested lists crashed in np.asarray and were 'repaired' in the implementation."""
    msg = "ValueError: setting an array element with a sequence. The requested array has an inhomogeneous shape"
    xml = (f"<?xml version='1.0'?><testsuites><testsuite name='pytest'><testcase classname='tests.test_ln' name='t1' time='0.1'>"
           f"<failure message=\"{msg}\">trace</failure></testcase></testsuite></testsuites>").encode()
    res, _ = parse_junit(xml, [TestSpec(id="test-t1", name="t1", file="tests/test_ln.py", category="property",
                                        claim_ids=["c1"], expected="e")])
    assert res[0].status == "error" and res[0].error.startswith("test defect (no assertion executed)")
    d = diagnose_test_failures(res, SandboxResult("pytest", 1, "", "", False, False, 1.0), False, 1)
    assert d.category == "test_defect" and d.recommendation == "review_tests"


def test_broken_conftest_is_a_harness_defect_not_an_implementation_bug():
    """Live runs aeb167f79d92 / be5b978478a1: `settings(derender=True)` in a model conftest was 'repaired' in the code twice."""
    out = ("ImportError while loading conftest '/work/tests/conftest.py'.\n"
           "E   TypeError: settings.__init__() got an unexpected keyword argument 'derand'\n")
    tests = [TestResult(id=f"t{i}", name=f"t{i}", category="mathematical", claim_ids=["c1"], status="error", expected=None,
                        actual="not executed (collection/import error)", duration_ms=None, error="test did not run")
             for i in range(3)]
    d = diagnose_test_failures(tests, SandboxResult("pytest", 4, out, "", False, False, 1.0), True, 1)
    assert d.category == "test_defect" and d.recommendation == "amend_tests"
    assert d.extra["test_files"] == ["tests/conftest.py"]
