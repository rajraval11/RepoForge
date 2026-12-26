"""Staged Gemini validation plan with an ENFORCED aggregate token budget (no network access in this module).

How the limit is enforced (gemini_live.py applies it when RF_GEMINI_PLAN is set):
* Only steps listed below may run, each at most once, and only in a stage named in RF_GEMINI_STAGES.
* Every step has a hard cap. The cap is applied to the real clients: each new Gemini client gets
  token_budget <= the step's remaining cap, and every workflow run gets max_tokens <= the step's remaining cap.
  The client refuses any request whose reserved size would exceed its budget, so a step cannot exceed its cap.
* Before a step starts, the ledger RESERVES its full cap. It is refused unless
      (actual tokens of finished steps) + (caps of started-but-unfinished steps) + (this cap) <= AGGREGATE_CAP.
  A crashed step therefore keeps its whole cap reserved, so the aggregate can never be exceeded.
* After the step, the reservation is replaced by the measured tokens of every real (non-cache) call it made.
* The first 429 / RESOURCE_EXHAUSTED stops the plan (no wait-and-resume in plan mode).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path

PLAN_ID = "gemini-validation-2026-12"
AGGREGATE_CAP = 300_000  # hard ceiling for the whole plan, all stages together

# step key = "<command>:<arg>" as accepted by gemini_live.py; cap = hard token limit for that step
STAGES: dict[str, list[dict]] = {
    "1-validation": [
        {"key": "model:", "cap": 1_000, "why": "model availability and countTokens probe (no generation)"},
        {"key": "review:", "cap": 15_000, "why": "independent reviewer on a deliberately invalid test (+ Docker controls)"},
        {"key": "runfresh:adam", "cap": 25_000, "why": "genuine reproduction, no interface given"},
        {"key": "runfresh:layernorm_heldout", "cap": 25_000, "why": "held-out paper"},
        {"key": "runfresh:focal_loss", "cap": 25_000, "why": "genuine reproduction"},
        {"key": "runfresh:attention", "cap": 25_000, "why": "genuine reproduction"},
        {"key": "runfresh:hard_distance_attention", "cap": 25_000, "why": "previously unseen component (generalization)"},
    ],
    "2-hard-benchmark": [
        {"key": "bench:hard_srh_adam", "cap": 40_000, "why": "A, B and C on a variant the textbook method fails"},
        {"key": "bench:hard_centered_rms_norm", "cap": 40_000, "why": "A, B and C on a second variant"},
    ],
    "3-ablation": [
        # Fair comparison after the 25 Dec offline reliability fixes: the Stage-2 C run used the previous repair/review
        # logic, so a fresh full C baseline on the corrected code runs first, under the same model, contract and budget
        # as both ablation variants. A and B (single-prompt baselines) do not use that logic; their Stage-2 rows stand.
        {"key": "benchc:hard_srh_adam", "cap": 25_000, "why": "full C on the corrected code (baseline for the ablation)"},
        {"key": "ablation:hard_srh_adam", "cap": 50_000, "why": "C without repair, and C without experiments"},
    ],
}
LEDGER_NAME = "plan-ledger.jsonl"
BASELINE = "benchc:hard_srh_adam"
RECOVERY = "benchc-resume:hard_srh_adam"
VARIANTS = "ablation:hard_srh_adam"
RECOVERY_ID = "run-d5f685405ccd"
SPENT = 8_885
BASE_CAP = 25_000
STAGE3_CAP = 75_000


class PlanRefused(Exception):
    """The step is not allowed by the approved plan or would break the aggregate budget. No request is sent."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def step_spec(key: str) -> tuple[str, dict] | None:
    # Recovery shares the failed baseline's original allocation. It is not an
    # additional 25k generation or an independently budgeted plan step.
    if key == RECOVERY:
        return "3-ablation", {"key": key, "cap": BASE_CAP - SPENT}
    for stage, steps in STAGES.items():
        for s in steps:
            if s["key"] == key:
                return stage, s
    return None


def total_caps() -> int:
    return sum(s["cap"] for steps in STAGES.values() for s in steps)


class Ledger:
    def __init__(self, path: Path, plan_id: str = PLAN_ID, aggregate_cap: int = AGGREGATE_CAP):
        self.path, self.plan_id, self.aggregate_cap = Path(path), plan_id, aggregate_cap

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        rows = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines() if line.strip()]
        return [r for r in rows if r.get("plan") == self.plan_id]

    def committed(self) -> int:
        """Measured tokens of finished steps + full caps of steps that started but never finished (crash-safe)."""
        started = {r["key"]: r for r in self.entries() if r["event"] == "start"}
        finished = {r["key"]: r for r in self.entries() if r["event"] == "finish"}
        return sum(finished[k]["actual"] if k in finished else s["cap"] for k, s in started.items())

    def check(self, key: str, approved_stages: set[str], approved: bool) -> tuple[str, dict]:
        if not approved:
            raise PlanRefused("the plan is not approved (set RF_GEMINI_PLAN_APPROVED=1 only after the user approves it)")
        found = step_spec(key)
        if not found:
            raise PlanRefused(f"step {key!r} is not part of plan {self.plan_id}")
        stage, spec = found
        if stage not in approved_stages:
            raise PlanRefused(f"stage {stage!r} is not approved (approved: {sorted(approved_stages) or 'none'})")
        if any(r["key"] == key and r["event"] == "start" for r in self.entries()):
            raise PlanRefused(f"step {key!r} already ran once in this plan; repeats are not allowed")
        if any(r["event"] == "stop" for r in self.entries()):
            raise PlanRefused("the plan was stopped (quota signal or explicit stop); no further steps run")
        if stage == "3-ablation":
            rows = self.entries()
            finished = {r["key"]: r for r in rows if r["event"] == "finish"}
            started = {r["key"]: r["cap"] for r in rows if r["event"] == "start"}
            base = finished.get(BASELINE, {})
            if key == RECOVERY and (
                started.get(BASELINE) != BASE_CAP or base.get("actual") != SPENT
                or base.get("status") != "harness_error" or VARIANTS in started
            ):
                raise PlanRefused("Only the recorded interrupted baseline can be resumed")
            if key == VARIANTS and finished.get(RECOVERY if RECOVERY in started else BASELINE, {}).get("status") != "ok":
                raise PlanRefused("The corrected baseline must succeed before either variant")
            spent = sum(finished[k]["actual"] if k in finished else cap
                        for k, cap in started.items() if k in (BASELINE, RECOVERY, VARIANTS))
            if spent + spec["cap"] > STAGE3_CAP:
                raise PlanRefused("Stage 3 cap exceeded")
        used = self.committed()
        if used + spec["cap"] > self.aggregate_cap:
            raise PlanRefused(f"step {key!r} (cap {spec['cap']:,}) would exceed the aggregate budget: "
                              f"{used:,} committed of {self.aggregate_cap:,}")
        return stage, spec

    def _append(self, row: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"plan": self.plan_id, "time": _now(), **row}) + "\n")

    def start(self, key: str, cap: int) -> None:
        self._append({"event": "start", "key": key, "cap": cap})

    def finish(self, key: str, actual: int, status: str) -> None:
        self._append({"event": "finish", "key": key, "actual": int(actual), "status": status})

    def stop(self, reason: str) -> None:
        self._append({"event": "stop", "key": "-", "reason": reason[:300]})


def from_env(evidence_dir: Path) -> tuple[Ledger, set[str], bool] | None:
    """None unless RF_GEMINI_PLAN names this plan; then (ledger, approved stages, approved flag)."""
    if os.environ.get("RF_GEMINI_PLAN") != PLAN_ID:
        return None
    stages = {s.strip() for s in os.environ.get("RF_GEMINI_STAGES", "").split(",") if s.strip()}
    return Ledger(evidence_dir / LEDGER_NAME), stages, os.environ.get("RF_GEMINI_PLAN_APPROVED") == "1"


class StepMeter:
    """Shared remaining budget of the running step across every Gemini client it creates."""

    def __init__(self, cap: int):
        self.cap, self.clients = cap, []

    def used(self) -> int:
        return sum((c.get("prompt_tokens") or 0) + (c.get("output_tokens") or 0)
                   for llm in self.clients for c in getattr(llm, "call_log", []) if not c.get("cache_hit"))

    def remaining(self) -> int:
        return max(0, self.cap - self.used())
