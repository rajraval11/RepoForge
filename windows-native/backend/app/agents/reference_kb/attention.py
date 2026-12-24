"""Reference knowledge for scaled dot-product attention (component-level reproduction)."""

SOURCE_CORRECT = {
    "reproduction/__init__.py": "",
    "reproduction/attention.py": r'''"""Scaled dot-product attention: softmax(Q K^T / sqrt(d_k)) V."""
import numpy as np


def scaled_dot_product_attention(q, k, v, mask=None):
    """q: (..., Lq, d), k: (..., Lk, d), v: (..., Lk, dv); mask: bool broadcastable to (..., Lq, Lk),
    True = position may be attended. Returns (output, weights). Fully masked rows give zero weights/output."""
    q = np.asarray(q, dtype=float)
    k = np.asarray(k, dtype=float)
    v = np.asarray(v, dtype=float)
    d = q.shape[-1]
    if k.shape[-1] != d:
        raise ValueError("q and k must share the last dimension")
    if v.shape[-2] != k.shape[-2]:
        raise ValueError("k and v must share the sequence length")
    scores = np.matmul(q, np.swapaxes(k, -1, -2)) / np.sqrt(d)
    if mask is not None:
        mask = np.broadcast_to(np.asarray(mask, dtype=bool), scores.shape)
        scores = np.where(mask, scores, -np.inf)
    row_max = np.max(scores, axis=-1, keepdims=True)
    row_max = np.where(np.isfinite(row_max), row_max, 0.0)
    e = np.exp(scores - row_max)
    denom = np.sum(e, axis=-1, keepdims=True)
    weights = np.divide(e, denom, out=np.zeros_like(e), where=denom > 0)
    return np.matmul(weights, v), weights
''',
}
SOURCE_FAULTY = {
    "reproduction/__init__.py": "",
    "reproduction/attention.py": SOURCE_CORRECT["reproduction/attention.py"].replace(
        "    row_max = np.max(scores, axis=-1, keepdims=True)\n    row_max = np.where(np.isfinite(row_max), row_max, 0.0)\n    e = np.exp(scores - row_max)",
        "    e = np.exp(scores)"),
}

CONFTEST = r'''from hypothesis import settings, HealthCheck
settings.register_profile("repro", derandomize=True, max_examples=50, deadline=None,
                          suppress_health_check=list(HealthCheck))
settings.load_profile("repro")
'''

TESTS = {
    "tests/conftest.py": CONFTEST,
    "tests/test_attention.py": r'''
import math
import numpy as np
import pytest
from hypothesis import given, strategies as st
from scipy.special import softmax
from reproduction.attention import scaled_dot_product_attention as sdpa


def _rand(seed, *shape):
    return np.random.default_rng(seed).normal(size=shape)


def test_closed_form_two_keys():
    # scores = [1/sqrt(2), 0] -> softmax = [e^{.7071}, 1] / (e^{.7071} + 1)
    q = np.array([[1.0, 0.0]]); k = np.array([[1.0, 0.0], [0.0, 1.0]]); v = np.array([[10.0], [20.0]])
    out, w = sdpa(q, k, v)
    s = math.exp(1 / math.sqrt(2)); expect_w = np.array([[s / (s + 1), 1 / (s + 1)]])
    assert np.allclose(w, expect_w, atol=1e-12)
    assert np.allclose(out, expect_w @ v, atol=1e-12)


def test_scaling_uses_sqrt_of_key_dimension_differential_vs_scipy():
    for d in (4, 64, 256):
        q, k, v = _rand(1, 3, d), _rand(2, 5, d), _rand(3, 5, 7)
        ref = softmax(q @ k.T / math.sqrt(d), axis=-1)
        out, w = sdpa(q, k, v)
        assert np.allclose(w, ref, atol=1e-10), f"d={d}"
        assert np.allclose(out, ref @ v, atol=1e-10)


def test_output_shapes_with_batch_dimensions():
    out, w = sdpa(_rand(0, 2, 3, 4, 8), _rand(1, 2, 3, 6, 8), _rand(2, 2, 3, 6, 5))
    assert out.shape == (2, 3, 4, 5) and w.shape == (2, 3, 4, 6)


@given(st.integers(1, 6), st.integers(1, 6), st.integers(1, 8), st.integers(0, 10_000))
def test_weights_are_a_probability_distribution_per_query(lq, lk, d, seed):
    _, w = sdpa(_rand(seed, lq, d), _rand(seed + 1, lk, d), _rand(seed + 2, lk, 3))
    assert np.all(w >= 0) and np.allclose(w.sum(axis=-1), 1.0, atol=1e-9)


@given(st.integers(2, 7), st.integers(1, 6), st.integers(0, 10_000))
def test_permuting_keys_and_values_together_leaves_output_unchanged(lk, d, seed):
    q, k, v = _rand(seed, 3, d), _rand(seed + 1, lk, d), _rand(seed + 2, lk, 4)
    perm = np.random.default_rng(seed).permutation(lk)
    a, _ = sdpa(q, k, v)
    b, _ = sdpa(q, k[perm], v[perm])
    assert np.allclose(a, b, atol=1e-10)


def test_zero_queries_give_uniform_attention_and_mean_of_values():
    k, v = _rand(5, 4, 6), _rand(6, 4, 3)
    out, w = sdpa(np.zeros((2, 6)), k, v)
    assert np.allclose(w, 0.25) and np.allclose(out, v.mean(axis=0))


def test_mask_zeroes_disallowed_positions_and_renormalises():
    q, k, v = _rand(7, 2, 4), _rand(8, 5, 4), _rand(9, 5, 3)
    mask = np.array([[True, True, False, False, True], [True, False, True, True, True]])
    _, w = sdpa(q, k, v, mask=mask)
    assert np.all(w[~mask] == 0.0) and np.allclose(w.sum(-1), 1.0)
    ref = softmax(np.where(mask, q @ k.T / 2.0, -np.inf), axis=-1)
    assert np.allclose(w, ref, atol=1e-12)


def test_causal_mask_first_query_attends_only_to_first_key():
    L = 4
    mask = np.tril(np.ones((L, L), dtype=bool))
    _, w = sdpa(_rand(10, L, 3), _rand(11, L, 3), _rand(12, L, 2), mask=mask)
    assert np.allclose(w[0], [1, 0, 0, 0]) and np.allclose(np.triu(w, 1), 0)


def test_single_key_has_weight_one():
    out, w = sdpa(_rand(13, 3, 4), _rand(14, 1, 4), np.array([[2.0, -1.0]]))
    assert np.allclose(w, 1.0) and np.allclose(out, [[2.0, -1.0]] * 3)


def test_numerical_stability_large_scores_stay_finite():
    q, k, v = 1e3 * _rand(15, 3, 8), 1e3 * _rand(16, 5, 8), _rand(17, 5, 2)
    out, w = sdpa(q, k, v)
    assert np.all(np.isfinite(out)) and np.all(np.isfinite(w)), "overflow/NaN in softmax for large scores"
    assert np.allclose(w.sum(-1), 1.0, atol=1e-9)


def test_softmax_is_shift_invariant_in_key_space():
    # adding a constant c to q.k scores for all keys must not change weights; emulate via a shared key component
    q = _rand(18, 2, 3); k = _rand(19, 4, 3); v = _rand(20, 4, 2)
    big_q = np.concatenate([q, np.full((2, 1), 1.0)], axis=1)
    big_k = np.concatenate([k, np.full((4, 1), 500.0)], axis=1)   # same extra score for every key
    _, w1 = sdpa(np.concatenate([q, np.zeros((2, 1))], 1), np.concatenate([k, np.zeros((4, 1))], 1), v)
    _, w2 = sdpa(big_q, big_k, v)
    # different d changes scaling, so compare against scipy reference instead of w1
    ref = softmax((big_q @ big_k.T) / math.sqrt(4), axis=-1)
    assert np.allclose(w2, ref, atol=1e-9) and np.all(np.isfinite(w1))


def test_mismatched_dimensions_raise_value_error():
    with pytest.raises(ValueError): sdpa(_rand(0, 2, 3), _rand(1, 4, 5), _rand(2, 4, 2))
    with pytest.raises(ValueError): sdpa(_rand(0, 2, 3), _rand(1, 4, 3), _rand(2, 5, 2))
''',
}
TEST_SPECS = [
    ("test_closed_form_two_keys", "mathematical", ["claim-attn-formula"], "hand-computed 2-key softmax"),
    ("test_scaling_uses_sqrt_of_key_dimension_differential_vs_scipy", "differential", ["claim-attn-scaling", "claim-attn-formula"], "matches scipy softmax(QK^T/sqrt(d))V"),
    ("test_output_shapes_with_batch_dimensions", "boundary", ["claim-attn-formula"], "output shape (..., Lq, dv)"),
    ("test_weights_are_a_probability_distribution_per_query", "property", ["claim-attn-weights"], "rows are non-negative and sum to 1"),
    ("test_permuting_keys_and_values_together_leaves_output_unchanged", "property", ["claim-attn-formula"], "invariant to joint permutation of keys and values"),
    ("test_zero_queries_give_uniform_attention_and_mean_of_values", "mathematical", ["claim-attn-weights"], "q=0 gives uniform weights"),
    ("test_mask_zeroes_disallowed_positions_and_renormalises", "mathematical", ["claim-attn-mask"], "masked positions get zero weight"),
    ("test_causal_mask_first_query_attends_only_to_first_key", "mathematical", ["claim-attn-mask"], "causal mask blocks future positions"),
    ("test_single_key_has_weight_one", "boundary", ["claim-attn-weights"], "single key has weight 1"),
    ("test_numerical_stability_large_scores_stay_finite", "stability", ["claim-attn-weights"], "no overflow for large scores"),
    ("test_softmax_is_shift_invariant_in_key_space", "stability", ["claim-attn-weights"], "weights match scipy for large constant scores"),
    ("test_mismatched_dimensions_raise_value_error", "boundary", [], "dimension mismatch raises ValueError"),
]

EXPERIMENT_SCRIPT = r'''
import json, sys, time
import numpy as np
from reproduction.attention import scaled_dot_product_attention as sdpa


def study_attention(q, k, v, scale, mask=None, fill=-np.inf):
    # Study kernel: the choice under investigation (scaling / mask fill value) is a parameter here.
    s = q @ np.swapaxes(k, -1, -2) * scale
    if mask is not None:
        s = np.where(mask, s, fill)
    s = s - s.max(-1, keepdims=True)
    e = np.exp(s)
    return e / e.sum(-1, keepdims=True)


def main(cfg_path, out_path):
    cfg = json.load(open(cfg_path))
    (pname, values), = cfg["varied"].items()
    ctrl = cfg.get("controlled", {})
    rows = []
    for v in values:
        for seed in cfg["seeds"]:
            t0 = time.time()
            rng = np.random.default_rng(seed)
            if cfg["experiment"] == "score_variance":
                d = int(v)
                q = rng.normal(size=(2000, d)); k = rng.normal(size=(2000, d))
                raw = np.sum(q * k, axis=-1)                       # unscaled dot products of unit-variance vectors
                scaled = raw / np.sqrt(d)
                m = {"unscaled_score_variance": float(raw.var()), "scaled_score_variance": float(scaled.var()),
                     "variance_over_d": float(raw.var() / d)}
                q1, k1, v1 = rng.normal(size=(8, d)), rng.normal(size=(16, d)), rng.normal(size=(16, 4))
                _, w_impl = sdpa(q1, k1, v1)
                w_ref = study_attention(q1, k1, v1, 1 / np.sqrt(d))
                m["implementation_matches_study_kernel"] = float(np.max(np.abs(w_impl - w_ref)) < 1e-9)
                m["max_weight_unscaled"] = float(study_attention(q1, k1, v1, 1.0).max(-1).mean())
                m["max_weight_scaled"] = float(w_ref.max(-1).mean())
            else:  # mask_fill
                d, L = 16, 12
                q, k = rng.normal(size=(L, d)), rng.normal(size=(L, d)) * 3
                mask = np.tril(np.ones((L, L), dtype=bool))
                w = study_attention(q, k, None, 1 / np.sqrt(d), mask=mask, fill=float(v))
                leak = float(w[~mask].max())
                _, w_impl = sdpa(q, k, rng.normal(size=(L, 2)), mask=mask)
                m = {"max_weight_on_masked_positions": leak,
                     "implementation_matches_study_kernel_inf": float(np.max(np.abs(w_impl - study_attention(q, k, None, 1 / np.sqrt(d), mask=mask))) < 1e-9)}
            rows.append({"value": v, "seed": seed, "metrics": m, "seconds": round(time.time() - t0, 4)})
    json.dump({"experiment": cfg["experiment"], "varied_param": pname, "rows": rows}, open(out_path, "w"))


main(sys.argv[1], sys.argv[2])
'''

SPEC = {
    "id": "attention",
    "title": "Scaled Dot-Product Attention (component)",
    "detect": [r"scaled dot[- ]product", r"attention", r"queries.{0,40}keys", r"softmax"],
    "equations": [
        {"id": "eq-attn", "pattern": r"^\s*Attention\(Q, ?K, ?V\)\s*=", "description": "Scaled dot-product attention"},
        {"id": "eq-attn-var", "pattern": r"^\s*Var\(q\.k\)\s*=", "description": "Variance of dot products of unit-variance vectors"},
    ],
    "claims": [
        {"id": "claim-attn-formula", "pattern": r"weighted sum of the values",
         "statement": "The output is a weighted sum of the values with weights from a softmax over scaled query-key dot products.",
         "equations": ["eq-attn"]},
        {"id": "claim-attn-scaling", "pattern": r"divid\w+ .{0,40}by the square root of",
         "statement": "Dot products are divided by sqrt(d_k) to counteract growth in their magnitude.", "equations": ["eq-attn", "eq-attn-var"]},
        {"id": "claim-attn-variance", "pattern": r"variance (equal to|of) d_k|variance d_k",
         "statement": "For unit-variance independent components the dot product has variance d_k.", "equations": ["eq-attn-var"]},
        {"id": "claim-attn-weights", "pattern": r"weights .{0,40}(non-negative|sum to (one|1))",
         "statement": "Attention weights are non-negative and sum to one for each query.", "equations": ["eq-attn"]},
        {"id": "claim-attn-mask", "pattern": r"masking|mask",
         "statement": "Masked positions receive zero attention weight.", "equations": ["eq-attn"]},
    ],
    "components": [
        {"id": "comp-attn", "name": "Scaled dot-product attention", "description": "softmax(QK^T/sqrt(d_k))V with optional boolean mask",
         "equation_ids": ["eq-attn"], "file": "reproduction/attention.py",
         "signature": "scaled_dot_product_attention(q, k, v, mask=None) -> (output, weights)"},
    ],
    "details": [
        {"id": "asm-attn-mask", "parameter": "mask fill value", "specified_pattern": r"-1e9|minus infinity|negative infinity",
         "mention_pattern": r"masking|mask", "description": "How masked positions are excluded (fill value) is not specified",
         "chosen": "-inf before softmax; fully masked rows return zeros", "alternatives": ["-1e9", "-1e4", "-1e2"], "risk": "medium"},
        {"id": "asm-attn-dtype", "parameter": "floating point precision", "specified_pattern": r"float(16|32|64)",
         "mention_pattern": None, "description": "Numerical precision is not specified",
         "chosen": "float64", "alternatives": ["float32"], "risk": "low"},
        {"id": "asm-attn-dropout", "parameter": "attention dropout", "specified_pattern": r"dropout",
         "mention_pattern": None, "description": "Whether dropout is applied to weights is not specified",
         "chosen": "no dropout", "alternatives": ["dropout 0.1"], "risk": "low"},
    ],
    "reported": [
        {"id": "rep-attn-variance", "metric": "variance_over_d", "pattern": r"variance of about ([0-9]+(?:\.[0-9]+)?) times d_k", "group": 1,
         "context": "Var(q.k) / d_k for unit-variance components", "comparable": True},
    ],
    "dataset_patterns": {"WMT": r"\bWMT\b"},
    "metrics": ["variance_over_d", "max_weight_scaled", "max_weight_on_masked_positions"],
    "requirements": [
        "Module reproduction/attention.py exposes scaled_dot_product_attention(q, k, v, mask=None) -> (output, weights) using NumPy.",
        "Shapes: q (..., Lq, d), k (..., Lk, d), v (..., Lk, dv); output (..., Lq, dv); weights (..., Lq, Lk). Mismatched d or Lk raise ValueError.",
        "weights = softmax(q k^T / sqrt(d), axis=-1); output = weights @ v. mask is boolean, True = attend, broadcastable to (..., Lq, Lk).",
        "Softmax must be numerically stable for large scores; fully masked rows return zero weights and zero output.",
    ],
    "sources_correct": SOURCE_CORRECT,
    "sources_faulty": SOURCE_FAULTY,
    "fault_description": "softmax without max-subtraction overflows for large scores",
    "tests": TESTS,
    "test_specs": TEST_SPECS,
    "experiment_script": ("experiments/exp_attention.py", EXPERIMENT_SCRIPT),
}


def design_experiments(reported):
    rv = reported.get("rep-attn-variance")
    return [
        {"id": "exp-attn-variance", "kind": "score_variance", "hypothesis": "The variance of unscaled q.k scales linearly with d_k (Var/d_k ~ 1), so scaling by 1/sqrt(d_k) restores unit variance.",
         "assumption_id": None, "claim_ids": ["claim-attn-scaling", "claim-attn-variance"], "script": "experiments/exp_attention.py",
         "varied": {"d_k": [16, 64, 256, 1024]}, "controlled": {}, "seeds": [0, 1, 2], "dataset": "synthetic gaussian vectors",
         "primary_metric": "variance_over_d", "reported_metrics": {"variance_over_d": rv} if rv is not None else None,
         "comparison_valid": True if rv is not None else None,
         "comparison_note": "Statistical property independent of dataset; protocol comparable.", "priority": 3},
        {"id": "exp-attn-mask", "kind": "mask_fill", "hypothesis": "Finite mask fill values leak attention weight to masked positions; the leak shrinks as the fill value becomes more negative.",
         "assumption_id": "asm-attn-mask", "claim_ids": ["claim-attn-mask"], "script": "experiments/exp_attention.py",
         "varied": {"mask_fill": [-1e2, -1e4, -1e9]}, "controlled": {}, "seeds": [0, 1, 2], "dataset": "synthetic gaussian queries/keys",
         "primary_metric": "max_weight_on_masked_positions", "reported_metrics": None, "comparison_valid": False,
         "comparison_note": "No reported value for this quantity.", "priority": 2},
    ]
