"""Structure of the hard benchmark, and honest offline behaviour on its variant papers (no Docker, no model).
The Docker validation (faithful 8/8, textbook fails every trap test) is benchmarks/hard/validate.py."""
import ast
from pathlib import Path

import pytest

from app.agents.reference_kb import SPECS
from app.services.pdf_parser import normalize_ws, parse_pdf
from benchmarks.baseline import SNAP_CALLS, TASK_SPECS
from benchmarks.hard.solutions import FAITHFUL, TEXTBOOK
from benchmarks.hard.tasks import TASKS

BENCH = Path(__file__).resolve().parents[2] / "benchmarks"


@pytest.mark.parametrize("name", sorted(TASKS))
def test_task_is_complete_and_its_traps_exist_in_the_hidden_suite(name):
    t = TASKS[name]
    suite = (BENCH / "reference_tests" / name / "test_reference.py").read_text(encoding="utf-8")
    names = {n.name for n in ast.parse(suite).body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}
    assert len(names) >= 8 and set(t["trap_tests"]) <= names and len(t["trap_tests"]) >= 3
    assert t["requirements"][0].startswith("module reproduction/") and t["unspecified"] and t["textbook"]
    module = t["requirements"][0].split()[1]
    assert set(FAITHFUL[name]) == set(TEXTBOOK[name]) == {module}
    assert FAITHFUL[name][module] != TEXTBOOK[name][module]
    assert TASK_SPECS[name]["requirements"] == t["requirements"] and name in SNAP_CALLS   # same contract for A, B, C


@pytest.mark.parametrize("name", sorted(TASKS))
def test_rendered_pdf_contains_every_equation_and_the_variant_banner(name):
    paper = parse_pdf((BENCH / "papers" / f"{name}.pdf").read_bytes())
    text = normalize_ws(" ".join(p.text for p in paper.pages))
    for page in TASKS[name]["pages"]:
        for kind, s in page:
            if kind == "e":
                assert normalize_ws(s) in text
    assert "SYNTHETIC VARIANT" in text and "not a published paper" in text


def test_hidden_material_never_reaches_a_condition():
    """Conditions receive only the PDF and requirements. Solutions and reference suites are not in any prompt input."""
    for name, t in TASKS.items():
        contract = "\n".join(t["requirements"])
        for code in (FAITHFUL[name], TEXTBOOK[name]):
            assert not any(body.strip() in contract for body in code.values())
        assert "trap" not in contract.lower() and "textbook" not in contract.lower()


@pytest.mark.parametrize("name", sorted(TASKS))
def test_offline_provider_refuses_variant_papers_instead_of_running_textbook_code(name):
    """Regression (25 Dec): the SRH variant matched Adam's detection patterns and its LHS-only equation patterns, so the
    scripted provider would have tested TEXTBOOK Adam against a paper that says something different."""
    from app.agents.reference_kb import _understand
    u = _understand({"paper": parse_pdf((BENCH / "papers" / f"{name}.pdf").read_bytes())})
    assert u["algorithm_id"] is None and not u["claims"] and not u["components"]


def test_offline_provider_still_handles_its_known_papers():
    from app.agents.reference_kb import _understand
    for algo, pdf in (("adam", "adam.pdf"), ("focal_loss", "focal_loss.pdf"), ("attention", "attention.pdf"),
                      ("adam", "real/adam_arxiv_1412.6980.pdf")):
        u = _understand({"paper": parse_pdf((BENCH / "papers" / pdf).read_bytes())})
        assert u["algorithm_id"] == algo and len(u["equations"]) == len(SPECS[algo]["equations"])
