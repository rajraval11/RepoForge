"""Deliberately introduced implementation errors (applied to the known-correct reference implementations)."""
from __future__ import annotations

from app.agents.reference_kb import SPECS

# algo -> list of (bug_id, description, [(old, new), ...]) string patches on the correct source file
BUGS: dict[str, tuple[str, list[tuple[str, str, list[tuple[str, str]]]]]] = {
    "adam": ("reproduction/adam.py", [
        ("no_bias_correction", "bias correction omitted", [("m_hat = m_new / (1.0 - beta1 ** t)", "m_hat = m_new"), ("v_hat = v_new / (1.0 - beta2 ** t)", "v_hat = v_new")]),
        ("eps_inside_sqrt", "epsilon added inside the square root", [("np.sqrt(v_hat) + eps", "np.sqrt(v_hat + eps)")]),
        ("v_uses_beta1", "second moment decays with beta1", [("v_new = beta2 * v + (1.0 - beta2) * grad * grad", "v_new = beta1 * v + (1.0 - beta1) * grad * grad")]),
        ("ascent_not_descent", "update sign flipped", [("theta - lr * m_hat", "theta + lr * m_hat")]),
        ("v_not_squared", "second moment uses |g| instead of g^2", [("(1.0 - beta2) * grad * grad", "(1.0 - beta2) * np.abs(grad)")]),
        ("t_zero_allowed", "no validation of step index", [("    if t < 1:\n        raise ValueError(\"t must be >= 1\")\n", "")]),
        ("bias_corr_wrong_exponent", "bias correction uses beta^(t-1)", [("(1.0 - beta1 ** t)", "(1.0 - beta1 ** (t - 1 + 1e-9))")]),
    ]),
    "focal_loss": ("reproduction/focal_loss.py", [
        ("modulator_uses_p", "modulating factor uses (1-p) instead of (1-p_t)", [("(1.0 - pt) ** gamma", "(1.0 - p) ** gamma")]),
        ("alpha_swapped", "alpha assigned to the wrong class", [("np.where(y == 1, alpha, 1.0 - alpha)", "np.where(y == 1, 1.0 - alpha, alpha)")]),
        ("no_clipping", "probabilities not clipped before log", [("    p = np.clip(p, eps, 1.0 - eps)\n", "")]),
        ("pt_not_flipped", "p_t = p for both classes", [("pt = np.where(y == 1, p, 1.0 - p)", "pt = p")]),
        ("mean_is_sum", "'mean' reduction returns the sum", [("return float(np.mean(loss))", "return float(np.sum(loss))")]),
        ("gamma_as_exponent_on_pt", "factor pt^gamma instead of (1-pt)^gamma", [("(1.0 - pt) ** gamma", "pt ** gamma")]),
        ("no_range_validation", "p outside [0,1] accepted", [("    if np.any(p < 0) or np.any(p > 1) or np.any(np.isnan(p)):\n        raise ValueError(\"p must lie in [0, 1]\")\n", "")]),
    ]),
    "attention": ("reproduction/attention.py", [
        ("no_scaling", "dot products not scaled", [("/ np.sqrt(d)", "")]),
        ("scale_by_d", "scaled by d instead of sqrt(d)", [("/ np.sqrt(d)", "/ d")]),
        ("no_max_subtraction", "unstable softmax", [("    row_max = np.max(scores, axis=-1, keepdims=True)\n    row_max = np.where(np.isfinite(row_max), row_max, 0.0)\n    e = np.exp(scores - row_max)", "    e = np.exp(scores)")]),
        ("softmax_over_queries", "softmax normalises over the wrong axis", [("np.sum(e, axis=-1, keepdims=True)", "np.sum(e, axis=-2, keepdims=True)")]),
        ("mask_inverted", "mask semantics inverted", [("scores = np.where(mask, scores, -np.inf)", "scores = np.where(~mask, scores, -np.inf)")]),
        ("weights_not_applied_to_values", "output returns weights @ k-sized values wrongly (uses k)", [("return np.matmul(weights, v), weights", "return np.matmul(weights, k[..., : v.shape[-1]] if k.shape[-1] >= v.shape[-1] else v), weights")]),
        ("no_dim_validation", "dimension mismatch not rejected", [("    if k.shape[-1] != d:\n        raise ValueError(\"q and k must share the last dimension\")\n", "")]),
    ]),
}


def correct_sources(algo: str) -> dict[str, str]:
    return dict(SPECS[algo]["sources_correct"])


def apply_bug(algo: str, bug_id: str) -> dict[str, str]:
    path, bugs = BUGS[algo]
    src = correct_sources(algo)
    for bid, _desc, patches in bugs:
        if bid == bug_id:
            code = src[path]
            for old, new in patches:
                assert old in code, f"seeded bug {algo}/{bid}: pattern not found, bug would be a no-op"
                code = code.replace(old, new)
            assert code != src[path]
            return {**src, path: code}
    raise KeyError(bug_id)
