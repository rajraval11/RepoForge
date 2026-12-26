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


# --- API keyword check against the pinned sandbox versions (25 Dec) -------------------------------------------------
def test_invalid_api_keywords_seen_in_historical_gemini_tests_are_caught():
    src = ("import numpy as np\nfrom hypothesis import given, settings, strategies as st\n"
           "from hypothesis.extra import numpy as hnp\nimport hypothesis.extra.numpy as npst\n"
           "@given(hnp.arrays(np.float64, (3,), element_strategy=st.floats(-1, 1)))\n"        # run 3f258310102f
           "def test_a(x): pass\n"
           "@given(npst.arrays(np.float64, 3, element_st=st.floats(allow_inf=False)))\n"     # 79127e5944fe, history
           "def test_b(x): np.testing.assert_allclose(x, x, rtol=1e-6, abs_tol=0)\n"
           "settings(derender=True)\n")                                                       # aeb167f79d92
    found = senv.invalid_api_keywords(src)
    assert sorted(f.split("(")[0] + "(" + f.split("(")[1].split("=")[0] for f in found) == sorted([
        "arrays(element_strategy", "arrays(element_st", "floats(allow_inf", "assert_allclose(abs_tol", "settings(derender"])
    assert all("not a parameter" in f for f in found)


def test_valid_calls_and_user_defined_functions_are_not_flagged():
    ok = ("import numpy as np\nfrom hypothesis import settings, strategies as st\nfrom hypothesis.extra.numpy import arrays\n"
          "x = arrays(np.float32, (2, 3), elements=st.floats(-1, 1, width=32, allow_nan=False, allow_infinity=False))\n"
          "settings(derandomize=True, deadline=None, max_examples=50)\n"
          "np.testing.assert_allclose(1.0, 1.0, rtol=1e-7, atol=0)\n"
          "def floats(allow_inf=True): return 1.0\nfloats(allow_inf=False)\n")   # a local helper named floats is fine
    assert senv.invalid_api_keywords(ok) == []
    assert senv.invalid_api_keywords("def broken(:\n") == []


def test_shape_mismatch_is_reviewed_before_any_code_repair():
    """Historical runs 9adc44658473 / 594a42e04827: assert_allclose of a (1, 4) result against a (4,) row."""
    msg = "AssertionError: \nNot equal to tolerance rtol=1e-05, atol=1e-05\n\n(shapes (1, 4), (4,) mismatch)\n x: array([[1.7]])"
    t = TestResult(id="t1", name="t1", category="property", claim_ids=["c1"], status="failed", expected=None,
                   actual="AssertionError: ", duration_ms=1.0, error=msg)
    d = diagnose_test_failures([t], SandboxResult("pytest", 1, "", "", False, False, 1.0), False, 1)
    assert d.recommendation == "review_tests" and d.extra == {"review_first": True} and "(shapes (1, 4), (4,) mismatch)" in d.evidence[0]
    other = t.model_copy(update={"error": "AssertionError: assert 0.5 == 0.25"})
    assert diagnose_test_failures([t, other], SandboxResult("pytest", 1, "", "", False, False, 1.0), False, 1).recommendation == "repair"


def test_api_keyword_table_matches_the_sandbox_image():
    """The table must describe the PINNED versions, so it is compared with the real signatures inside the image."""
    import json
    import subprocess
    from pathlib import Path

    import pytest

    from ..conftest import docker_ready
    if not docker_ready():
        pytest.skip("Docker daemon / sandbox image not available")
    probe = Path(__file__).resolve().parents[3] / "verification"
    out = subprocess.run(["docker", "run", "--rm", "--network", "none", "--read-only", "--cap-drop", "ALL", "--user",
                          "10001:10001", "--entrypoint", "python", "-v", f"{probe}:/v:ro", "reproforge-sandbox:latest",
                          "/v/sandbox_signatures.py"], capture_output=True, text=True, timeout=120)
    real = json.loads(out.stdout)
    assert real["hypothesis"] == senv.PINNED["hypothesis"] and real["numpy"] == senv.PINNED["numpy"]
    for name, allowed in senv.API_KEYWORDS.items():
        assert set(real[name]) == allowed, name
