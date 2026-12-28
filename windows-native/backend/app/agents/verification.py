"""Agent 3: Scientific Verification. Writes tests from the paper (never from code) and issues evidence-based verdicts.

The LLM may write tests and explanatory text; verdicts are a deterministic function of executed results.
"""
from __future__ import annotations

import json
import re

from ..schemas.agent_io import CodeBundle, ReviewDecision, TestBundle, VerdictExplanations
from ..schemas.claim import Verdict
from ..security.execution_policy import scan_source
from ..services import sandbox_env as senv
from ..services.experiment_runner import comparison_outcome
from ..services.llm_client import LLMClient, QuotaExhausted
from . import load_prompt
from .context import view_for_tests


class VerificationAgent:
    def __init__(self, llm: LLMClient, use_llm_explanations: bool = False):
        self.llm = llm
        self.use_llm_explanations = use_llm_explanations
        self.paper_note = ""
        # Exact sandbox libraries; the executor replaces this with what the sandbox image reports.
        self.sandbox_note = senv.prompt_block(senv.PINNED, senv.PINNED_PYTHON)

    # ------------------------------------------------------------ test generation (independent of code)
    def generate_tests(self, u: dict) -> tuple[TestBundle, list[str]]:
        bundle = self.llm.structured("generate_tests", TestBundle, load_prompt("tests"),
                                     self.sandbox_note + self.paper_note + "\n\nWrite independent tests for:\n" + view_for_tests(u),
                                     context={"algorithm_id": u.get("algorithm_id"), "understanding": u})
        warnings: list[str] = []
        claim_ids = {c["id"] for c in u["claims"]}
        functions = bundle.test_functions()
        good = []
        for s in bundle.specs:
            if (s.file, s.name) not in functions:
                warnings.append(f"spec {s.id} dropped: function {s.name} not found in {s.file}")
                continue
            s.claim_ids = [c for c in s.claim_ids if c in claim_ids]
            good.append(s)
        bundle.specs = good
        return bundle, warnings

    def fix_tests(self, test_files: dict[str, str], evidence: list[str], required_names: list[str]) -> tuple[dict[str, str], str]:
        """Repair a defect in the test files themselves. Returns (changed files, justification). Never sees the implementation."""
        prompt = (self.sandbox_note + self.paper_note + "\n\nSandbox error evidence:\n" + "\n".join(evidence[:8]) + "\n\nCurrent test files:\n"
                  + "\n".join(f"--- {p} ---\n{c}" for p, c in test_files.items()))
        res = self.llm.structured("fix_tests", CodeBundle, load_prompt("fix_tests"), prompt, context={"evidence": evidence})
        out = {f.path: f.content for f in res.files if f.path in test_files and f.content != test_files[f.path]}
        if any(scan_source(body, filename=p) for p, body in out.items()):
            return {}, "rejected: amendment failed static policy validation"
        merged = {**test_files, **out}
        missing = [n for n in required_names if not any(re.search(rf"def {re.escape(n)}\(", c) for c in merged.values())]
        if missing:  # a fix may not drop or rename registered tests
            return {}, f"rejected: amendment removed registered tests {missing[:3]}"
        return out, res.notes

    def review_failing_test(self, test_files: dict[str, str], failing: list[dict], claims: list[dict], suspect_reason: str,
                            required_names: list[str]) -> tuple[bool, str, dict[str, str]]:
        """Independent adjudication of a persistently failing test. Returns (test_valid, reason, amended files).
        Sees the test, the evidence and the claims; never the implementation."""
        ev = [{"test": f["name"], "claims": f["claim_ids"], "error": (f.get("error") or "")[:1200]} for f in failing[:4]]
        cl = [{"id": c["id"], "statement": c["statement"]} for c in claims if any(c["id"] in f["claim_ids"] for f in failing)]
        used = {p: c for p, c in test_files.items()
                if any(re.search(rf"def {re.escape(f['name'])}\(", c) for f in failing)}
        prompt = (f"{self.sandbox_note}{self.paper_note}\n\nFailing evidence: {json.dumps(ev, separators=(',', ':'))}\nClaims: {json.dumps(cl, separators=(',', ':'))}\n"
                  f"Implementation agent's suspicion about the test: {suspect_reason or 'none (the test failed again after a code repair)'}\n"
                  + "\n".join(f"--- {p} ---\n{c}" for p, c in used.items()))
        res = self.llm.structured("review_test", ReviewDecision, load_prompt("review_test"), prompt, context={"failing": ev})
        if res.test_valid:
            return True, res.reason, {}
        changed = {f.path: f.content for f in res.files if f.path in used and f.content != used[f.path]}
        merged = {**test_files, **changed}
        missing = [n for n in required_names if not any(re.search(rf"def {re.escape(n)}\(", c) for c in merged.values())]
        if not changed or missing or not res.reason.strip() or any(scan_source(body, filename=p) for p, body in changed.items()):
            return False, "review found a defect but proposed no safe, complete amendment", {}
        return False, res.reason, changed

    # ------------------------------------------------------------ verdicts (deterministic)
    @staticmethod
    def invalidated_tests(reviews: list[dict], amendments: list[dict], tests: list[dict] | None = None) -> frozenset[str]:
        """Tests the independent reviewer judged INVALID and that were not replaced by a reviewed amendment.

        Such a test's failure is a defect in the test, not evidence about the paper, so it must never support or
        contradict a claim. (Regression: live Gemini LayerNorm run-60e9198a4bb9 scored a rejected test as a failure.)
        """
        rejected = {n for r in reviews if r.get("test_valid") is False and not r.get("amended") for n in r.get("tests") or []}
        replaced = {n for a in amendments if str(a.get("justification", "")).startswith("REVIEWED")
                    for n in rejected if n in a.get("justification", "")}
        invalid = rejected - replaced
        if tests is not None:
            # A test the reviewer already found DEFECTIVE and rewrote, which still FAILS and whose rewritten form was never
            # confirmed valid by a later review, cannot contradict a claim: the only judgement on record is that this test was
            # wrong. Its passes still count (the rewrite never saw the implementation). Regression: live LayerNorm
            # run-7590fcd36eec compared normalize(x_batch)[0] with normalize(x_single) for unrelated rows, the amended
            # test kept that bug, and correct per-row code was reported 'contradicted'.
            disputed: set[str] = set(replaced)
            for r in reviews:
                names = set(r.get("tests") or [])
                if r.get("test_valid") is False and r.get("amended"):
                    disputed |= names
                elif r.get("test_valid") is True:
                    disputed -= names  # a later review confirmed the (amended) test faithfully encodes the claim
            failing = {t.get("name") for t in tests if t.get("status") == "failed"}
            invalid |= disputed & failing
        return frozenset(invalid)

    @staticmethod
    def compute_verdicts(claims: list[dict], tests: list[dict], experiments: list[dict],
                         blocked_by_environment: bool, invalid_tests: frozenset[str] = frozenset()) -> list[dict]:
        if invalid_tests:  # a reviewer-rejected test is non-evidence: treated exactly like a test that could not run
            tests = [dict(t, status="error") if t.get("name") in invalid_tests and t.get("status") in ("passed", "failed")
                     else t for t in tests]
        from ..services.failure_diagnosis import _MISSING_LIB
        out = []
        for c in claims:
            lt = [t for t in tests if c["id"] in (t.get("claim_ids") or [])]
            ran = [t for t in lt if t.get("status") in ("passed", "failed")]  # only executed assertions are evidence
            if not ran:
                # A test skipped because it needs a library the sandbox lacks is an INVALID test, not a deliberate skip. When
                # NOTHING else covers the claim it could not be evaluated -> counts like an error (inconclusive), never as
                # quietly 'not_tested'. When other executed tests exist, the claim is judged on them and the skip is only
                # reported (an optional differential check must not erase 4/4 executed passes).
                lt = [dict(t, status="error") if t.get("status") == "skipped" and _MISSING_LIB.search(t.get("actual") or "")
                      else t for t in lt]
            errors = sum(t.get("status") == "error" for t in lt)
            skipped = sum(t.get("status") == "skipped" for t in lt)
            passed = [t for t in ran if t["status"] == "passed"]
            failed = [t for t in ran if t["status"] == "failed"]
            linked = [e for e in experiments if c["id"] in ((e.get("configuration") or {}).get("claim_ids") or [])]
            outcomes = [(e, comparison_outcome(e)) for e in linked]
            cons = [e for e, o in outcomes if o["status"] == "consistent"]
            incons = [e for e, o in outcomes if o["status"] == "inconsistent"]
            unusable = [(e, o) for e, o in outcomes if o["status"] == "unusable"]
            le = cons + incons  # usable comparisons only: matching metric, finite data, valid protocol
            ev = []
            if lt:
                ev.append(f"{len(passed)}/{len(ran)} executed tests passed, {skipped} skipped, {errors} errors")
            if le:
                ev.append(f"{len(cons)}/{len(le)} comparable experiments consistent with the paper")
            if unusable:
                ev.append(f"{len(unusable)} declared comparison(s) unusable ({unusable[0][1]['reason'][:120]})")
            if not ran and not le and (errors or unusable):
                v, why = Verdict.inconclusive, ("test errors or invalid tests prevented evaluation of this claim" if errors else
                                                "the linked comparison produced no usable measurement")
            elif not ran and not le:
                v, why = Verdict.not_tested, "no executed test or comparable experiment covers this claim"
            elif blocked_by_environment and not passed and not cons:
                v, why = Verdict.inconclusive, "execution was blocked by an environment or resource failure"
            elif errors and not failed and not incons:
                v, why = Verdict.inconclusive, "some linked tests could not be evaluated"
            elif not failed and not incons:
                v, why = Verdict.supported, "all linked evidence agrees with the claim"
            elif (passed or cons) and (failed or incons):
                v, why = Verdict.partially_supported, "some linked evidence agrees and some does not"
            else:
                v, why = Verdict.contradicted_under_tested_conditions, \
                    "linked executed evidence disagrees with the claim under the tested conditions"
            c = dict(c)
            c["verdict"] = v.value
            c["test_ids"] = [t["id"] for t in lt]
            c["experiment_ids"] = [e["id"] for e in experiments if c["id"] in (e.get("configuration") or {}).get("claim_ids", [])]
            c["evidence_summary"] = "; ".join(ev) or "none"
            c["verdict_reason"] = why
            out.append(c)
        return out

    def explain(self, claims: list[dict], weak_notes: list[str], tests: list[dict], experiments: list[dict]) -> dict[str, str]:
        ctx_claims = []
        for c in claims:
            fails = [t["name"] for t in tests if c["id"] in t["claim_ids"] and t["status"] == "failed"]
            ctx_claims.append({"id": c["id"], "verdict": c["verdict"], "evidence_summary": c["evidence_summary"],
                               "reason": c["verdict_reason"], "failed_tests": fails,
                               "experiments": [{"id": e["id"], "conclusion": e.get("conclusion")} for e in experiments
                                               if e["id"] in c["experiment_ids"]]})
        m: dict[str, str] = {}
        if self.use_llm_explanations:  # optional: costs one LLM call per run
            try:
                res = self.llm.structured("explain_verdicts", VerdictExplanations, load_prompt("explain"),
                                          json.dumps({"claims": ctx_claims, "weak_test_notes": weak_notes}, separators=(",", ":"))[:20000],
                                          context={"claims": ctx_claims, "weak_test_notes": weak_notes})
                m = {i.claim_id: i.explanation for i in res.items}
            except QuotaExhausted:
                raise
            except Exception:
                m = {}
        survivors = [n for n in weak_notes if n.startswith("surviving mutant")]
        for c in ctx_claims:  # deterministic explanation: a pure function of the executed evidence (no tokens spent)
            if c["id"] in m:
                continue
            parts = [f"Verdict '{c['verdict']}': {c['reason']} ({c['evidence_summary']})."]
            if c["failed_tests"]:
                parts.append("Failing tests: " + ", ".join(c["failed_tests"][:4]) + ".")
            for e in c["experiments"][:2]:
                parts.append(f"Experiment {e['id']}: {(e['conclusion'] or 'no conclusion')[:220]}.")
            if c["verdict"] == "supported" and survivors:
                parts.append("Caution: the test-suite let sampled code mutants survive, so passing tests are weaker evidence than they look.")
            m[c["id"]] = " ".join(parts)
        return m

    @staticmethod
    def weak_test_notes(mutation: dict | None, tests: list[dict]) -> list[str]:
        notes = []
        if mutation and mutation.get("mutants"):
            surv = [m for m in mutation["mutants"] if m["status"] == "survived"]
            score = mutation.get("mutation_score")
            if score is not None and score < 0.8:
                notes.append(f"mutation score {score:.0%}: {len(surv)} of {len(mutation['mutants'])} sampled code mutants survived the "
                             f"test-suite; passing tests may be weaker than they look (survivors can include equivalent mutants).")
            for m in surv[:5]:
                notes.append(f"surviving mutant {m['id']} at {m['file']}:{m['line']} ({m['description']})")
        elif mutation is None:
            notes.append("mutation testing was not run; test strength is unmeasured.")
        skipped = [t["name"] for t in tests if t["status"] == "skipped"]
        if skipped:
            notes.append(f"{len(skipped)} test(s) skipped (optional dependency unavailable in the sandbox): {', '.join(skipped[:4])}")
        return notes
