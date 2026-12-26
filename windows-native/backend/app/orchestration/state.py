from __future__ import annotations

from typing import Any, TypedDict


class RunState(TypedDict, total=False):
    """Small, serialisable workflow state. Large evidence lives in the database, so any checkpoint can resume."""

    run_id: str
    tests_green: bool
    module_skips: list[tuple[str, str]]
    diagnosis: dict[str, Any] | None
    repair_iter: int
    env_checked: bool
    experiments_done: int
    experiments_designed: bool
    pending_experiments: list[str]
    amendments_done: int
    test_review_pending: bool
    suspect_reason: str
    reviewed_tests: list[str]
    review_amended: bool
    second_review: list[str]        # amended tests that still fail and are queued for their second review
    second_review_tests: list[str]  # tests already given the one second review after their amendment still failed
    terminate_reason: str | None  # set when the run must stop early -> partial report
    blocked_by_environment: bool
