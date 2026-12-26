"""The staged Gemini plan's aggregate budget is enforced before any request (no network in these tests)."""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "gemini_budget", Path(__file__).resolve().parents[3] / "verification" / "gemini_budget.py")
gb = importlib.util.module_from_spec(_SPEC)
sys.modules["gemini_budget"] = gb
_SPEC.loader.exec_module(gb)

ALL = set(gb.STAGES)


def _ledger(tmp_path, cap=gb.AGGREGATE_CAP):
    return gb.Ledger(tmp_path / gb.LEDGER_NAME, aggregate_cap=cap)


def test_plan_is_self_consistent():
    keys = [s["key"] for steps in gb.STAGES.values() for s in steps]
    assert len(keys) == len(set(keys)) and all(s["cap"] > 0 for steps in gb.STAGES.values() for s in steps)
    assert gb.total_caps() <= gb.AGGREGATE_CAP          # every planned step fits even if each one used its whole cap


def test_nothing_runs_without_approval_or_outside_the_plan(tmp_path):
    led = _ledger(tmp_path)
    with pytest.raises(gb.PlanRefused, match="not approved"):
        led.check("runfresh:adam", ALL, approved=False)
    with pytest.raises(gb.PlanRefused, match="not part of plan"):
        led.check("runfresh:some_other_paper", ALL, approved=True)
    with pytest.raises(gb.PlanRefused, match="stage"):
        led.check("bench:hard_srh_adam", {"1-validation"}, approved=True)
    assert led.check("runfresh:adam", {"1-validation"}, approved=True)[1]["cap"] == 25_000


def test_each_step_runs_once_and_a_stop_ends_the_plan(tmp_path):
    led = _ledger(tmp_path)
    led.start("runfresh:adam", 25_000)
    led.finish("runfresh:adam", 14_000, "ok")
    with pytest.raises(gb.PlanRefused, match="already ran"):
        led.check("runfresh:adam", ALL, approved=True)
    led.stop("quota signal")
    with pytest.raises(gb.PlanRefused, match="stopped"):
        led.check("runfresh:focal_loss", ALL, approved=True)


def test_aggregate_counts_actuals_and_reserves_crashed_steps_in_full(tmp_path):
    led = _ledger(tmp_path, cap=60_000)
    led.start("runfresh:adam", 25_000)
    led.finish("runfresh:adam", 12_000, "ok")                 # actual replaces the reservation
    led.start("runfresh:focal_loss", 25_000)                   # crashed: never finished -> whole cap stays reserved
    assert led.committed() == 37_000
    assert led.check("model:", ALL, approved=True)              # 37,000 + 1,000 fits
    with pytest.raises(gb.PlanRefused, match="exceed the aggregate"):
        led.check("runfresh:attention", ALL, approved=True)     # 37,000 + 25,000 > 60,000


def test_ledger_ignores_other_plans_and_is_append_only(tmp_path):
    led = _ledger(tmp_path)
    led.path.write_text(json.dumps({"plan": "other", "event": "start", "key": "runfresh:adam", "cap": 9}) + "\n")
    assert led.committed() == 0 and led.check("runfresh:adam", ALL, approved=True)
    led.start("runfresh:adam", 25_000)
    assert len(led.path.read_text().splitlines()) == 2


def test_step_meter_shares_one_cap_across_clients_and_ignores_cache_hits():
    m = gb.StepMeter(10_000)
    m.clients.append(SimpleNamespace(call_log=[{"prompt_tokens": 3_000, "output_tokens": 1_000}]))
    m.clients.append(SimpleNamespace(call_log=[{"prompt_tokens": 2_000, "output_tokens": 500},
                                               {"prompt_tokens": 9_999, "output_tokens": 9_999, "cache_hit": True}]))
    assert m.used() == 6_500 and m.remaining() == 3_500
    m.clients.append(SimpleNamespace(call_log=[{"prompt_tokens": 9_000, "output_tokens": 0}]))
    assert m.remaining() == 0


def test_from_env_requires_the_exact_plan_id(tmp_path, monkeypatch):
    monkeypatch.delenv("RF_GEMINI_PLAN", raising=False)
    assert gb.from_env(tmp_path) is None
    monkeypatch.setenv("RF_GEMINI_PLAN", gb.PLAN_ID)
    monkeypatch.setenv("RF_GEMINI_STAGES", "1-validation, 2-hard-benchmark")
    monkeypatch.delenv("RF_GEMINI_PLAN_APPROVED", raising=False)
    led, stages, approved = gb.from_env(tmp_path)
    assert stages == {"1-validation", "2-hard-benchmark"} and approved is False


def test_stage3_runs_a_fresh_full_c_baseline_first_and_fits_the_remaining_budget(tmp_path):
    # Stage 2 C used the pre-fix repair/review logic, so a corrected-code C run is part of the comparison
    assert [s["key"] for s in gb.STAGES["3-ablation"]] == ["benchc:hard_srh_adam", "ablation:hard_srh_adam"]
    led = _ledger(tmp_path)
    led.start("bench:hard_srh_adam", 40_000)
    led.finish("bench:hard_srh_adam", 89_114, "ok")            # the plan's measured use after Stages 1 and 2
    for s in gb.STAGES["3-ablation"]:
        assert led.check(s["key"], {"3-ablation"}, approved=True)
        led.start(s["key"], s["cap"])                          # worst case: every step uses its whole cap
        led.finish(s["key"], s["cap"], "ok")                   # variants require a successful baseline
    assert led.committed() == 89_114 + 75_000 <= gb.AGGREGATE_CAP


def test_recovery_shares_the_baseline_cap_and_cannot_repeat(tmp_path):
    led = _ledger(tmp_path)
    led.start(gb.BASELINE, 25_000)
    led.finish(gb.BASELINE, 8_885, "harness_error")
    with pytest.raises(gb.PlanRefused, match="baseline must succeed"):
        led.check(gb.VARIANTS, ALL, True)
    with pytest.raises(gb.PlanRefused, match="not approved"):
        led.check(gb.RECOVERY, ALL, False)
    stage, spec = led.check(gb.RECOVERY, ALL, True)
    assert stage == "3-ablation" and spec["cap"] == 16_115
    led.start(gb.RECOVERY, spec["cap"])
    assert led.committed() == 25_000
    for key in (gb.RECOVERY, gb.BASELINE, gb.VARIANTS):
        with pytest.raises(gb.PlanRefused):
            led.check(key, ALL, True)
    led.finish(gb.RECOVERY, 16_115, "ok")
    led.start(gb.VARIANTS, led.check(gb.VARIANTS, ALL, True)[1]["cap"])
    assert led.committed() == 75_000


@pytest.mark.parametrize("amount,status", [(8886, "harness_error"), (8885, "ok"), (8885, "quota_exhausted")])
def test_recovery_rejects_other_outcomes(tmp_path, amount, status):
    led = _ledger(tmp_path)
    led.start(gb.BASELINE, 25_000)
    led.finish(gb.BASELINE, amount, status)
    with pytest.raises(gb.PlanRefused):
        led.check(gb.RECOVERY, ALL, True)


def test_stage3_limit_applies_even_when_aggregate_has_headroom(tmp_path):
    led = _ledger(tmp_path)
    led.start(gb.BASELINE, 25_000)
    led.finish(gb.BASELINE, 8_885, "harness_error")
    led.start(gb.RECOVERY, 16_115)
    led.finish(gb.RECOVERY, 16_116, "ok")
    with pytest.raises(gb.PlanRefused, match="Stage 3 cap"):
        led.check(gb.VARIANTS, ALL, True)
