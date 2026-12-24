"""Runs pre-registered experiment specs in the sandbox and analyses the machine-collected results.

Nothing here selects parameters to match reported numbers: all designs are fixed before execution,
only the declared `varied` parameter changes, and the validation metrics are reported, never optimised.
"""
from __future__ import annotations

import json
import math
import statistics
import time
from typing import Any

from ..schemas.experiment import Experiment, ExperimentSpec
from . import version_manager as vm
from .sandbox import DockerSandbox


def _finite(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def comparison_outcome(exp: dict) -> dict:
    """Decide, from stored numbers only, whether an experiment is usable evidence against a value reported in the paper.

    Works on new and historical experiment records. Never reads the free-text conclusion.
    status is one of:
      consistent / inconsistent  usable comparison against the reported value of the SAME metric
      unusable                   a comparison was declared but the evidence cannot decide it (no data, NaN/inf, wrong metric,
                                 failed run, missing reported value)
      not_comparable             no comparison was declared, or the experiment never ran (skipped)
    """
    cfg = exp.get("configuration") or {}
    m = exp.get("metrics") or {}
    pm = cfg.get("primary_metric") or m.get("primary_metric")
    rep_map = exp.get("reported_metrics") or {}
    out = {"status": "not_comparable", "reason": "", "metric": pm, "observed": None, "reported": None,
           "relative_error": None, "tolerance": cfg.get("tolerance")}
    if exp.get("comparison_valid") is not True or not rep_map:
        out["reason"] = "no comparison with a reported value was declared"
        return out
    if exp.get("status") == "skipped":
        out["reason"] = "experiment was not run"
        return out
    out["status"] = "unusable"
    if exp.get("status") != "completed":
        out["reason"] = f"experiment {exp.get('status') or 'did not complete'}; no measurement exists"
        return out
    if not pm:
        out["reason"] = "no primary metric was recorded"
        return out
    if pm not in rep_map:
        out["reason"] = f"reported metrics {sorted(rep_map)} do not include the measured primary metric {pm!r}"
        return out
    rep = rep_map[pm]
    if not _finite(rep):
        out["reason"] = f"reported value for {pm!r} is missing or not finite"
        return out
    out["reported"] = float(rep)
    per = m.get("per_value") or {}
    n_finite = sum(int(v.get("n") or 0) for v in per.values() if isinstance(v, dict))
    n_runs, nonfinite = m.get("n_runs"), m.get("nonfinite_runs")
    if n_finite <= 0:
        out["reason"] = f"no finite measurement of {pm!r} was produced"
        return out
    if not isinstance(n_runs, int) or not isinstance(nonfinite, int) or nonfinite > 0 or n_finite != n_runs:
        out["reason"] = f"{nonfinite if isinstance(nonfinite, int) else 'unknown'} of {n_runs} runs produced missing/NaN/infinite {pm!r}"
        return out
    means = [v.get("mean") for v in per.values() if isinstance(v, dict)]
    if not means or not all(_finite(x) for x in means):
        out["reason"] = f"aggregated {pm!r} is not finite"
        return out
    observed = statistics.fmean(means)
    tol = cfg.get("tolerance")
    if not _finite(tol) or tol < 0:
        out["reason"] = "no valid pre-registered tolerance"
        return out
    err = abs(observed - out["reported"]) / max(abs(out["reported"]), 1e-12)
    out.update(observed=observed, relative_error=err, tolerance=float(tol),
               status="consistent" if err <= tol else "inconsistent",
               reason=f"observed {observed:.6g} vs reported {out['reported']:.6g}: relative error {err:.2%}, tolerance {tol:.0%}")
    return out


def analyse(spec: ExperimentSpec, rows: list[dict]) -> tuple[dict, str]:
    """Return (metrics, conclusion). Pure function of the collected rows."""
    pm = spec.primary_metric
    rows = [r for r in rows if isinstance(r, dict)]
    by_value: dict[str, list[float]] = {}
    nonfinite = 0
    for r in rows:
        mets = r.get("metrics") if isinstance(r.get("metrics"), dict) else {}
        x = mets.get(pm)
        if _finite(x):
            by_value.setdefault(repr(r.get("value")), []).append(float(x))
        else:
            nonfinite += 1  # missing key, None, NaN, inf or non-numeric all count as unusable
    summary = {k: {"mean": statistics.fmean(v), "std": (statistics.stdev(v) if len(v) > 1 else 0.0), "n": len(v)}
               for k, v in by_value.items()}
    all_metrics: dict[str, dict] = {}
    for r in rows:  # also expose the mean of every other numeric metric per value
        mets = r.get("metrics") if isinstance(r.get("metrics"), dict) else {}
        for mk, mv in mets.items():
            if _finite(mv):
                all_metrics.setdefault(str(mk), {}).setdefault(repr(r.get("value")), []).append(float(mv))
    others = {mk: {k: statistics.fmean(v) for k, v in d.items()} for mk, d in all_metrics.items()}
    metrics: dict[str, Any] = {"primary_metric": pm, "per_value": summary, "all_metrics_mean_per_value": others,
                               "n_runs": len(rows), "nonfinite_runs": nonfinite}
    parts: list[str] = []
    means = [v["mean"] for v in summary.values()]
    declared = bool(spec.reported_metrics) and spec.comparison_valid is True
    if not means:
        metrics["comparison"] = _outcome_for(spec, metrics)
        msg = f"no finite values were produced for the primary metric {pm!r} ({len(rows)} rows)"
        return metrics, msg + ("; comparison with the paper not possible" if declared else "")
    overall = statistics.fmean(means)
    metrics["overall_mean"] = overall
    if len(summary) > 1:
        spread = max(means) - min(means)
        noise = max(v["std"] for v in summary.values())
        rel = spread / max(abs(overall), 1e-12)
        material = spread > 2 * noise and rel > 0.05
        metrics.update({"spread_between_values": spread, "max_within_value_std": noise, "relative_spread": rel,
                        "sensitivity": "material" if material else "negligible"})
        param = next(iter(spec.varied))
        parts.append(f"{pm} varied by {spread:.4g} (relative {rel:.1%}) across {param}={list(spec.varied[param])} versus "
                     f"seed-to-seed std up to {noise:.3g}: sensitivity is {'MATERIAL' if material else 'negligible within the tested range'}")
    outcome = _outcome_for(spec, metrics)
    metrics["comparison"] = outcome
    if outcome["status"] in ("consistent", "inconsistent"):
        metrics.update({"reported_value": outcome["reported"], "relative_error_vs_reported": outcome["relative_error"],
                        "tolerance": outcome["tolerance"]})
        parts.insert(0, f"{outcome['status']} with reported {pm}={outcome['reported']}: observed mean {outcome['observed']:.4g} "
                        f"(relative error {outcome['relative_error']:.1%}, pre-registered tolerance {outcome['tolerance']:.0%})")
    elif outcome["status"] == "unusable":
        parts.insert(0, f"comparison with the paper not possible: {outcome['reason']}")
    elif spec.comparison_valid is False:
        parts.append(f"no comparison with the paper is made: {spec.comparison_note or 'protocol not comparable'}")
    return metrics, "; ".join(parts) or f"mean {pm} = {overall:.4g}"


def _outcome_for(spec: ExperimentSpec, metrics: dict) -> dict:
    return comparison_outcome({"status": "completed", "comparison_valid": spec.comparison_valid,
                               "reported_metrics": spec.reported_metrics, "metrics": metrics,
                               "configuration": {"primary_metric": spec.primary_metric, "tolerance": spec.tolerance}})


def run_experiment(run_id: str, spec: ExperimentSpec, sandbox: DockerSandbox, timeout: int,
                   extra_files: dict[str, bytes] | None = None) -> Experiment:
    t0 = time.time()
    seed0 = spec.seeds[0] if spec.seeds else None
    base = dict(id=spec.id, hypothesis=spec.hypothesis,
                configuration={"varied": spec.varied, "controlled": spec.controlled, "seeds": spec.seeds,
                               "script": spec.script, "primary_metric": spec.primary_metric, "tolerance": spec.tolerance,
                               "assumption_id": spec.assumption_id, "claim_ids": spec.claim_ids, "kind": spec.kind},
                dataset=spec.dataset, seed=seed0, reported_metrics=spec.reported_metrics,
                comparison_valid=spec.comparison_valid)
    cfg_path = f"experiments/configs/{spec.id}.json"
    out_name = f"{spec.id}.json"
    cfg = {"experiment": spec.kind, "varied": spec.varied, "controlled": spec.controlled, "seeds": spec.seeds}
    vm.save_file(run_id, cfg_path, json.dumps(cfg, indent=2), role="config", author="experimentation",
                 reason=f"pre-registered configuration for {spec.id}")
    files = vm.sandbox_payload(run_id, {"source", "experiment", "config"})
    files.update(extra_files or {})
    try:
        res = sandbox.execute(files, "script", {"script": spec.script, "args": [cfg_path, f"out/{out_name}"], "timeout": timeout - 10},
                              timeout=timeout)
    except ValueError as e:  # input policy rejection (size/path) before any container starts: a recorded failure, not a crash
        total = sum(len(b) for b in files.values())
        return Experiment(**base, status="failed", metrics=None, runtime_seconds=round(time.time() - t0, 3), logs=None,
                          conclusion=f"experiment inputs rejected by the sandbox policy ({e}; {total} bytes); no results are reported")
    log = (res.stdout + "\n" + res.stderr).strip()[-6000:]
    runtime = round(time.time() - t0, 3)
    raw = res.files.get(out_name)
    if res.exit_code != 0 or raw is None:
        why = "timeout" if res.timed_out else "out of memory" if res.oom_killed else f"exit code {res.exit_code}"
        return Experiment(**base, status="failed", metrics=None, runtime_seconds=runtime, logs=log,
                          conclusion=f"experiment did not complete ({why}); no results are reported")
    try:
        doc = json.loads(raw)
        rows = doc.get("rows") if isinstance(doc, dict) else None
        if not isinstance(rows, list):
            raise ValueError("output JSON has no 'rows' list")
    except (ValueError, UnicodeDecodeError) as e:  # malformed script output is a failed experiment, never data
        return Experiment(**base, status="failed", metrics=None, runtime_seconds=runtime, logs=log,
                          conclusion=f"experiment output was not valid ({type(e).__name__}: {str(e)[:120]}); no results are reported")
    metrics, conclusion = analyse(spec, rows)
    metrics["raw_rows"] = rows
    return Experiment(**base, status="completed", metrics=metrics, runtime_seconds=runtime, logs=log, conclusion=conclusion)
