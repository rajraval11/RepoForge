"""Conditional edges of the workflow. Pure functions of state + budget, so they are unit-testable."""
from __future__ import annotations

from .state import RunState

TERMINATE = "verify"  # early termination still produces a (partial) verified report
MAX_TEST_AMENDMENTS = 2  # bounded: a test may be amended at most twice per run, each time recorded and justified


def after_extract(s: RunState) -> str:
    return TERMINATE if s.get("terminate_reason") else "construct_requirements"


def after_requirements(s: RunState) -> str:
    return TERMINATE if s.get("terminate_reason") else "generate_tests"


def after_tests_generated(s: RunState) -> str:
    return TERMINATE if s.get("terminate_reason") else "plan_implementation"


def after_plan(s: RunState) -> str:
    return TERMINATE if s.get("terminate_reason") else "generate_code"


def after_code(s: RunState) -> str:
    return TERMINATE if s.get("terminate_reason") else "run_tests"


def after_evaluate(s: RunState, max_repairs: int) -> str:
    """Branches: pass -> experiments; env failure -> investigate; recoverable failure -> repair; else give up (partial)."""
    if s.get("terminate_reason"):
        return TERMINATE
    if s.get("tests_green"):
        return "run_experiments"
    d = s.get("diagnosis") or {}
    if d.get("recommendation") == "rerun_tests":  # a regressing repair was reverted: test the restored code (no LLM)
        return "run_tests"
    if d.get("recommendation") == "review_tests":
        if s.get("amendments_done", 0) < MAX_TEST_AMENDMENTS:
            return "review_tests"
        return "diagnose_repair" if s.get("repair_iter", 0) < max_repairs else TERMINATE
    if d.get("recommendation") == "amend_tests":
        return "amend_tests" if s.get("amendments_done", 0) < MAX_TEST_AMENDMENTS else TERMINATE
    if d.get("recommendation") == "investigate_environment" and not s.get("env_checked"):
        return "investigate_env"
    if d.get("repairable") and s.get("repair_iter", 0) < max_repairs:
        return "diagnose_repair"
    return TERMINATE


def after_env(s: RunState, max_repairs: int) -> str:
    if s.get("terminate_reason"):
        return TERMINATE
    return "diagnose_repair" if s.get("repair_iter", 0) < max_repairs else TERMINATE


def after_amend(s: RunState) -> str:
    return TERMINATE if s.get("terminate_reason") else "run_tests"


def after_repair(s: RunState) -> str:
    if s.get("terminate_reason"):
        return TERMINATE
    return "review_tests" if s.get("test_review_pending") else "run_tests"


def after_review(s: RunState, max_repairs: int) -> str:
    if s.get("terminate_reason"):
        return TERMINATE
    if s.get("review_amended"):
        return "run_tests"
    return "diagnose_repair" if s.get("repair_iter", 0) < max_repairs else TERMINATE


def after_experiment(s: RunState, max_experiments: int) -> str:
    """Keep investigating while uncertainties remain and budget allows; otherwise assess discrepancies."""
    if s.get("terminate_reason"):
        return TERMINATE
    pending = s.get("pending_experiments") or []
    if pending and s.get("experiments_done", 0) < max_experiments:
        return "run_experiments"
    return "assess_results"
