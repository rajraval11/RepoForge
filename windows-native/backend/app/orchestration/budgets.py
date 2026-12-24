"""Hard limits: runtime, tokens, repair iterations, experiments. No unbounded retry loops anywhere."""
from __future__ import annotations

from dataclasses import dataclass

from ..database.repositories import RunRepo
from ..database.session import session_scope


class RunCancelled(Exception):
    pass


class BudgetExhausted(Exception):
    def __init__(self, what: str):
        super().__init__(what)
        self.what = what


@dataclass
class Budget:
    max_runtime_seconds: int
    max_repair_iterations: int
    max_experiments: int
    max_tokens: int

    @classmethod
    def from_config(cls, cfg: dict) -> "Budget":
        return cls(int(cfg["max_runtime_seconds"]), int(cfg["max_repair_iterations"]),
                   int(cfg["max_experiments"]), int(cfg["max_tokens"]))


def load_usage(run_id: str) -> dict:
    with session_scope() as db:
        return dict(RunRepo(db).get(run_id).usage or {})


def add_usage(run_id: str, **deltas: float) -> dict:
    with session_scope() as db:
        r = RunRepo(db)
        run = r.get(run_id)
        usage = dict(run.usage or {})
        for k, v in deltas.items():
            usage[k] = (usage.get(k) or 0) + v
        r.update(run, usage=usage)
        return usage


def set_usage(run_id: str, **vals) -> None:
    with session_scope() as db:
        r = RunRepo(db)
        run = r.get(run_id)
        r.update(run, usage={**(run.usage or {}), **vals})


def guard(run_id: str, budget: Budget, *, check_budget: bool = True) -> None:
    """Called at the start of every node. Raises RunCancelled / BudgetExhausted."""
    with session_scope() as db:
        run = RunRepo(db).get(run_id)
        if run.cancel_requested:
            raise RunCancelled()
        usage = run.usage or {}
    if not check_budget:
        return
    if (usage.get("elapsed_seconds") or 0) >= budget.max_runtime_seconds:
        raise BudgetExhausted(f"runtime budget of {budget.max_runtime_seconds}s exhausted")
    if (usage.get("tokens") or 0) >= budget.max_tokens:
        raise BudgetExhausted(f"token budget of {budget.max_tokens} exhausted")


def remaining_seconds(run_id: str, budget: Budget) -> float:
    return budget.max_runtime_seconds - (load_usage(run_id).get("elapsed_seconds") or 0)
