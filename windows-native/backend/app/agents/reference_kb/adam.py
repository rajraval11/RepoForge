"""Reference knowledge for the Adam optimizer (component-level reproduction)."""

SOURCE_CORRECT = {
    "reproduction/__init__.py": "",
    "reproduction/adam.py": r'''"""Adam optimizer (first-order, adaptive moment estimation)."""
import numpy as np


def adam_step(theta, grad, m, v, t, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8):
    """One Adam update. `t` is the 1-based step count. Returns (theta_new, m_new, v_new)."""
    if t < 1:
        raise ValueError("t must be >= 1")
    theta = np.asarray(theta, dtype=float)
    grad = np.asarray(grad, dtype=float)
    m_new = beta1 * m + (1.0 - beta1) * grad
    v_new = beta2 * v + (1.0 - beta2) * grad * grad
    m_hat = m_new / (1.0 - beta1 ** t)
    v_hat = v_new / (1.0 - beta2 ** t)
    theta_new = theta - lr * m_hat / (np.sqrt(v_hat) + eps)
    return theta_new, m_new, v_new


class Adam:
    """Stateful wrapper around adam_step. Moments start at zero."""

    def __init__(self, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8):
        self.lr, self.beta1, self.beta2, self.eps = lr, beta1, beta2, eps
        self.t = 0
        self.m = None
        self.v = None

    def step(self, params, grads):
        params = np.asarray(params, dtype=float)
        grads = np.asarray(grads, dtype=float)
        if self.m is None:
            self.m = np.zeros_like(params)
            self.v = np.zeros_like(params)
        self.t += 1
        new, self.m, self.v = adam_step(params, grads, self.m, self.v, self.t,
                                        self.lr, self.beta1, self.beta2, self.eps)
        return new
''',
}
# Known-faulty first draft: bias correction omitted (used only when fault injection is enabled for testing).
SOURCE_FAULTY = {
    "reproduction/__init__.py": "",
    "reproduction/adam.py": SOURCE_CORRECT["reproduction/adam.py"]
    .replace("m_hat = m_new / (1.0 - beta1 ** t)", "m_hat = m_new")
    .replace("v_hat = v_new / (1.0 - beta2 ** t)", "v_hat = v_new"),
}

CONFTEST = r'''from hypothesis import settings, HealthCheck
settings.register_profile("repro", derandomize=True, max_examples=60, deadline=None,
                          suppress_health_check=list(HealthCheck))
settings.load_profile("repro")
'''

TESTS = {
    "tests/conftest.py": CONFTEST,
    "tests/test_adam_math.py": r'''
import math
import numpy as np
import pytest
from hypothesis import given, strategies as st
from reproduction.adam import adam_step, Adam

B1, B2, EPS = 0.9, 0.999, 1e-8


def test_moment_updates_follow_equations():
    # m_t = b1 m + (1-b1) g ; v_t = b2 v + (1-b2) g^2 (checked with hand-computed numbers)
    g = np.array([2.0, -4.0]); m = np.array([1.0, 1.0]); v = np.array([0.5, 0.25])
    _, m_new, v_new = adam_step(np.zeros(2), g, m, v, t=3)
    assert np.allclose(m_new, [0.9 * 1 + 0.1 * 2.0, 0.9 * 1 + 0.1 * -4.0])
    assert np.allclose(v_new, [0.999 * 0.5 + 0.001 * 4.0, 0.999 * 0.25 + 0.001 * 16.0])


def test_first_step_magnitude_is_step_size():
    # With zero-initialised moments and bias correction: mhat=g, vhat=g^2 -> |update| = lr*|g|/(|g|+eps) ~ lr
    for g in (0.5, -3.0, 100.0):
        lr = 0.01
        new, _, _ = adam_step(np.array([0.0]), np.array([g]), np.zeros(1), np.zeros(1), 1, lr=lr)
        expected = -lr * g / (abs(g) + EPS)
        assert new[0] == pytest.approx(expected, rel=1e-9), f"g={g}"
        assert abs(new[0]) / lr == pytest.approx(1.0, rel=1e-6)


def test_bias_correction_makes_constant_gradient_unbiased():
    # For a constant gradient g from zero moments, m_t = (1-b1^t) g and v_t = (1-b2^t) g^2, so after
    # bias correction mhat=g and vhat=g^2 at EVERY step: each update equals lr*g/(|g|+eps).
    g, lr, T = 0.7, 0.05, 25
    theta, m, v = np.array([1.0]), np.zeros(1), np.zeros(1)
    for t in range(1, T + 1):
        theta, m, v = adam_step(theta, np.array([g]), m, v, t, lr=lr)
    assert theta[0] == pytest.approx(1.0 - T * lr * g / (abs(g) + EPS), rel=1e-9)


def test_bias_correction_factors_explicit():
    # t=2, g1=1, g2=1 -> m2=(1-.9^2), v2=(1-.999^2)
    th, m, v = np.zeros(1), np.zeros(1), np.zeros(1)
    for t in (1, 2):
        th, m, v = adam_step(th, np.ones(1), m, v, t, lr=1.0)
    assert m[0] == pytest.approx(1 - 0.9 ** 2) and v[0] == pytest.approx(1 - 0.999 ** 2)
    assert th[0] == pytest.approx(-2 * (1.0 / (1.0 + EPS)), rel=1e-9)


@given(st.floats(min_value=1.0, max_value=1e3), st.floats(min_value=0.1, max_value=1e3),
       st.integers(min_value=1, max_value=20))
def test_update_invariant_to_positive_gradient_rescaling(g, c, t):
    # Property: scaling the whole gradient history by c>0 leaves the update (nearly) unchanged.
    # (Gradient magnitudes stay >> eps so that eps does not break exact invariance.)
    def run(scale):
        th, m, v = np.zeros(1), np.zeros(1), np.zeros(1)
        for k in range(1, t + 1):
            th, m, v = adam_step(th, np.array([g * (1 + 0.1 * k) * scale]), m, v, k, lr=0.1)
        return th[0]
    assert run(c) == pytest.approx(run(1.0), rel=1e-5, abs=1e-9)


@given(st.lists(st.floats(min_value=-10, max_value=10, allow_nan=False), min_size=1, max_size=60))
def test_update_magnitude_bounded_by_step_size_times_paper_bound(grads):
    # Paper: |update| <= alpha * (1-b1)/sqrt(1-b2) in the worst (sparse) case, ~alpha otherwise.
    lr = 0.1
    bound = lr * max(1.0, (1 - B1) / math.sqrt(1 - B2)) * 1.01
    th, m, v = np.zeros(1), np.zeros(1), np.zeros(1)
    for t, g in enumerate(grads, start=1):
        new, m, v = adam_step(th, np.array([g]), m, v, t, lr=lr)
        assert abs(new[0] - th[0]) <= bound
        th = new


@given(st.floats(min_value=1e-6, max_value=1e3), st.sampled_from([1.0, -1.0]))
def test_first_update_moves_against_gradient_sign(mag, sign):
    new, _, _ = adam_step(np.zeros(1), np.array([sign * mag]), np.zeros(1), np.zeros(1), 1, lr=0.1)
    assert np.sign(new[0]) == -sign


def test_zero_gradient_leaves_parameters_unchanged_no_nan():
    new, m, v = adam_step(np.array([1.5, -2.0]), np.zeros(2), np.zeros(2), np.zeros(2), 1)
    assert np.array_equal(new, [1.5, -2.0]) and np.all(m == 0) and np.all(v == 0)


def test_zero_learning_rate_is_noop():
    new, _, _ = adam_step(np.array([1.0]), np.array([5.0]), np.zeros(1), np.zeros(1), 1, lr=0.0)
    assert new[0] == 1.0


def test_step_index_must_be_one_based():
    with pytest.raises(ValueError):
        adam_step(np.zeros(1), np.ones(1), np.zeros(1), np.zeros(1), 0)


def test_numerical_stability_extreme_gradients():
    for g in (1e-200, 1e-30, 1e100, -1e100):
        new, m, v = adam_step(np.array([0.0]), np.array([g]), np.zeros(1), np.zeros(1), 1)
        assert np.all(np.isfinite(new)), f"non-finite update for g={g}"


def _reference_adam(theta0, grads, lr, b1, b2, eps):
    # independent scalar re-derivation from the paper equations (no shared code with the implementation)
    th, m, v = float(theta0), 0.0, 0.0
    for t, g in enumerate(grads, start=1):
        m = b1 * m + (1 - b1) * g
        v = b2 * v + (1 - b2) * g * g
        th -= lr * (m / (1 - b1 ** t)) / (math.sqrt(v / (1 - b2 ** t)) + eps)
    return th


def test_differential_against_independent_reference_loop():
    rng = np.random.default_rng(0)
    grads = rng.normal(size=(80, 3))
    opt = Adam(lr=0.02)
    p = np.array([0.3, -1.0, 2.0])
    for g in grads:
        p = opt.step(p, g)
    for j, th0 in enumerate([0.3, -1.0, 2.0]):
        assert p[j] == pytest.approx(_reference_adam(th0, grads[:, j], 0.02, B1, B2, EPS), rel=1e-9)


def test_differential_against_torch_if_available():
    torch = pytest.importorskip("torch")
    rng = np.random.default_rng(1)
    grads = rng.normal(size=(40, 4))
    x = torch.zeros(4, dtype=torch.float64, requires_grad=True)
    opt_t = torch.optim.Adam([x], lr=0.01, betas=(B1, B2), eps=EPS)
    ours, mine = Adam(lr=0.01), np.zeros(4)
    for g in grads:
        x.grad = torch.tensor(g); opt_t.step(); mine = ours.step(mine, g)
    assert np.allclose(x.detach().numpy(), mine, rtol=1e-6, atol=1e-9)


def test_converges_on_convex_quadratic():
    # f(x) = (x-3)^2 ; gradient 2(x-3)
    opt, x = Adam(lr=0.1), np.array([0.0])
    for _ in range(400):
        x = opt.step(x, 2 * (x - 3.0))
    assert abs(x[0] - 3.0) < 0.05


def test_class_keeps_state_between_steps():
    opt = Adam(lr=0.1)
    a = opt.step(np.zeros(1), np.ones(1))
    b = opt.step(a, np.ones(1))
    assert opt.t == 2 and b[0] < a[0] < 0
''',
}
TEST_SPECS = [
    ("test_moment_updates_follow_equations", "mathematical", ["claim-adam-moments"], "m and v follow the exponential-moving-average equations"),
    ("test_first_step_magnitude_is_step_size", "mathematical", ["claim-adam-first-step", "claim-adam-bounded-step"], "first update magnitude is approximately alpha"),
    ("test_bias_correction_makes_constant_gradient_unbiased", "mathematical", ["claim-adam-bias-correction"], "bias-corrected moments equal g for a constant gradient"),
    ("test_bias_correction_factors_explicit", "mathematical", ["claim-adam-bias-correction"], "moments equal (1-beta^t) for unit gradients"),
    ("test_update_invariant_to_positive_gradient_rescaling", "property", ["claim-adam-scale-invariance"], "update invariant to positive gradient rescaling"),
    ("test_update_magnitude_bounded_by_step_size_times_paper_bound", "property", ["claim-adam-bounded-step"], "|update| <= alpha*(1-b1)/sqrt(1-b2)"),
    ("test_first_update_moves_against_gradient_sign", "property", ["claim-adam-first-step"], "first update opposes gradient sign"),
    ("test_zero_gradient_leaves_parameters_unchanged_no_nan", "boundary", ["claim-adam-moments"], "zero gradient yields no change and no NaN"),
    ("test_zero_learning_rate_is_noop", "boundary", [], "lr=0 leaves parameters unchanged"),
    ("test_step_index_must_be_one_based", "boundary", ["claim-adam-bias-correction"], "t<1 raises ValueError"),
    ("test_numerical_stability_extreme_gradients", "stability", [], "finite updates for extreme gradient magnitudes"),
    ("test_differential_against_independent_reference_loop", "differential", ["claim-adam-moments", "claim-adam-bias-correction"], "matches independent scalar reference"),
    ("test_differential_against_torch_if_available", "differential", ["claim-adam-moments"], "matches torch.optim.Adam (skipped if torch absent)"),
    ("test_converges_on_convex_quadratic", "mathematical", ["claim-adam-convergence"], "converges near the minimum of a convex quadratic"),
    ("test_class_keeps_state_between_steps", "mathematical", ["claim-adam-moments"], "Adam class maintains t, m, v across steps"),
]

EXPERIMENT_SCRIPT = r'''
import json, sys, time
import numpy as np
from reproduction.adam import adam_step, Adam


def make_logreg(seed, n=400, d=10):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, d)); w = rng.normal(size=d)
    y = (X @ w + 0.5 * rng.normal(size=n) > 0).astype(float)
    idx = rng.permutation(n)
    tr, va = idx[:300], idx[300:]          # fixed 300/100 train/validation split per seed
    return X[tr], y[tr], X[va], y[va]


def loss_grad(w, X, y):
    p = 1.0 / (1.0 + np.exp(-(X @ w)))
    loss = -np.mean(y * np.log(p + 1e-12) + (1 - y) * np.log(1 - p + 1e-12))
    return loss, X.T @ (p - y) / len(y)


def run_logreg(seed, lr, eps, steps=200, beta1=0.9, beta2=0.999):
    Xt, yt, Xv, yv = make_logreg(seed)
    w = np.zeros(Xt.shape[1]); opt = Adam(lr=lr, beta1=beta1, beta2=beta2, eps=eps)
    for _ in range(steps):
        _, g = loss_grad(w, Xt, yt)
        w = opt.step(w, g)
    tl, _ = loss_grad(w, Xt, yt); vl, _ = loss_grad(w, Xv, yv)
    acc = float(np.mean(((Xv @ w) > 0) == (yv > 0.5)))
    return {"train_loss": float(tl), "val_loss": float(vl), "val_accuracy": acc}


def run_first_step(seed, grad_scale, lr=0.01):
    rng = np.random.default_rng(seed)
    g = rng.normal(size=8) * grad_scale
    new, _, _ = adam_step(np.zeros(8), g, np.zeros(8), np.zeros(8), 1, lr=lr)
    return {"first_step_ratio": float(np.mean(np.abs(new) / lr))}


def main(cfg_path, out_path):
    cfg = json.load(open(cfg_path))
    (pname, values), = cfg["varied"].items()
    ctrl = cfg.get("controlled", {})
    rows = []
    for v in values:
        for seed in cfg["seeds"]:
            t0 = time.time()
            if cfg["experiment"] == "first_step":
                m = run_first_step(seed, v, lr=ctrl.get("lr", 0.01))
            else:
                kw = {"lr": ctrl.get("lr", 0.05), "eps": ctrl.get("eps", 1e-8), "steps": ctrl.get("steps", 200)}
                kw[pname] = v
                m = run_logreg(seed, **kw)
            rows.append({"value": v, "seed": seed, "metrics": m, "seconds": round(time.time() - t0, 4)})
    json.dump({"experiment": cfg["experiment"], "varied_param": pname, "rows": rows}, open(out_path, "w"))


main(sys.argv[1], sys.argv[2])
'''

SPEC = {
    "id": "adam",
    "title": "Adaptive Moment Estimation (Adam)",
    "detect": [r"\badam\b", r"bias[- ]correct", r"moving averages? of the gradient", r"squared gradient"],
    "equations": [
        # "pattern": ASCII form used by the synthetic benchmark PDFs. "math": structural pattern on the normalize_math()
        # form of LaTeX-typeset PDFs (real arXiv paper: 'mt ←β1 · mt−1 + (1 −β1) · gt', hat rendered as a leading 'b').
        # The math patterns require the right-hand-side structure, not just the symbol, so prose cannot match them.
        {"id": "eq-adam-m", "pattern": r"^\s*m_t\s*=", "description": "First-moment (mean) exponential moving average",
         "math": r"^m_?t = beta_?1 \* m_?\{?t-1\}? \+ \(1 - beta_?1\) \* g_?t\b"},
        {"id": "eq-adam-v", "pattern": r"^\s*v_t\s*=", "description": "Second-moment (uncentered variance) moving average",
         "math": r"^v_?t = beta_?2 \* v_?\{?t-1\}? \+ \(1 - beta_?2\) \* g"},
        {"id": "eq-adam-mhat", "pattern": r"^\s*mhat_t\s*=", "description": "Bias-corrected first moment",
         # exponent t: 'beta1^t' (ASCII) or 'betat 1' (PDF: superscript t, then the wrapped subscript 1)
         "math": r"^(?:bm|mhat|m hat)_?t = m_?t ?/ ?\(1 - beta(?:_?1\^\{?t\}?|t ?1)\)"},
        {"id": "eq-adam-vhat", "pattern": r"^\s*vhat_t\s*=", "description": "Bias-corrected second moment",
         "math": r"^(?:bv|vhat|v hat)_?t = v_?t ?/ ?\(1 - beta(?:_?2\^\{?t\}?|t ?2)\)"},
        {"id": "eq-adam-update", "pattern": r"^\s*theta_t\s*=", "description": "Parameter update rule",
         "math": r"^theta_?t = theta_?\{?t-1\}? - alpha \* (?:bm|mhat|m)_?t ?/ ?\(sqrt"},
    ],
    "claims": [
        {"id": "claim-adam-moments", "pattern": r"exponential moving averages? of the gradient",
         "statement": "Adam maintains exponential moving averages of the gradient and the squared gradient.",
         "equations": ["eq-adam-m", "eq-adam-v"]},
        {"id": "claim-adam-bias-correction", "pattern": r"biased towards zero",
         "statement": "Zero-initialised moment estimates are biased towards zero and are corrected by dividing by (1 - beta^t).",
         "equations": ["eq-adam-mhat", "eq-adam-vhat"]},
        {"id": "claim-adam-bounded-step", "pattern": r"approximately bounded by the step ?size",
         "statement": "The per-step update magnitude is approximately bounded by the step size alpha.",
         "equations": ["eq-adam-update"]},
        {"id": "claim-adam-scale-invariance", "pattern": r"invariant to rescaling",
         "statement": "The update is invariant to rescaling the gradient by a positive constant.",
         "equations": ["eq-adam-update"]},
        {"id": "claim-adam-convergence", "pattern": r"convex quadratic",
         "statement": "On a simple convex quadratic objective Adam drives the parameter close to the minimum.",
         "equations": ["eq-adam-update"]},
        {"id": "claim-adam-first-step", "pattern": r"first step the magnitude",
         "statement": "At the first step the update magnitude is approximately the step size alpha (ratio about 1).",
         "equations": ["eq-adam-update"]},
    ],
    "components": [
        {"id": "comp-adam", "name": "Adam optimizer", "description": "Adaptive moment estimation update with bias correction",
         "equation_ids": ["eq-adam-m", "eq-adam-v", "eq-adam-mhat", "eq-adam-vhat", "eq-adam-update"],
         "file": "reproduction/adam.py",
         "signature": "adam_step(theta, grad, m, v, t, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8) -> (theta_new, m_new, v_new); class Adam(lr, beta1, beta2, eps).step(params, grads) -> new_params"},
    ],
    "details": [
        {"id": "asm-adam-eps", "parameter": "epsilon", "specified_pattern": r"epsilon\s*=\s*[0-9]",
         "mention_pattern": r"epsilon is a small constant",
         "description": "Numerical-stability constant epsilon has no stated value",
         "chosen": "epsilon = 1e-8", "alternatives": ["1e-7", "1e-6", "1e-4", "1e-2"], "risk": "medium"},
        {"id": "asm-adam-lr", "parameter": "step size alpha", "specified_pattern": r"alpha\s*=\s*[0-9]",
         "mention_pattern": r"alpha is the step size",
         "description": "Step size alpha has no stated default for the experiments",
         "chosen": "alpha = 1e-3 default; experiments use 0.05", "alternatives": ["1e-3", "1e-2", "5e-2", "1e-1"], "risk": "high"},
        {"id": "asm-adam-seed", "parameter": "random seed", "specified_pattern": r"random seed",
         "mention_pattern": None, "description": "No random seeds are reported for data generation",
         "chosen": "seeds 0, 1, 2 (pre-registered)", "alternatives": ["other seeds"], "risk": "low"},
    ],
    "reported": [
        {"id": "rep-adam-first-step", "metric": "first_step_ratio", "pattern": r"ratio of about ([0-9]+(?:\.[0-9]+)?)", "group": 1,
         "context": "first update magnitude divided by alpha", "comparable": True},
        {"id": "rep-adam-mnist", "metric": "training_cost", "pattern": r"training cost after [0-9]+ epochs was ([0-9]+(?:\.[0-9]+)?)", "group": 1,
         "context": "MNIST logistic regression, 45 epochs", "comparable": False,
         "note": "MNIST data and the original training protocol are not available; no comparison is made."},
    ],
    "dataset_patterns": {"MNIST": r"\bMNIST\b"},
    "metrics": ["first_step_ratio", "val_loss", "val_accuracy"],
    "requirements": [
        "Module reproduction/adam.py exposes adam_step(theta, grad, m, v, t, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8) -> (theta_new, m_new, v_new) using NumPy.",
        "t is the 1-based step index; t < 1 raises ValueError.",
        "Class Adam(lr, beta1, beta2, eps) with step(params, grads) -> new params keeps internal t, m, v (zero-initialised).",
        "m_t = beta1*m_{t-1} + (1-beta1)*g_t; v_t = beta2*v_{t-1} + (1-beta2)*g_t^2; apply bias correction mhat=m/(1-beta1^t), vhat=v/(1-beta2^t); theta -= lr*mhat/(sqrt(vhat)+eps).",
    ],
    "sources_correct": SOURCE_CORRECT,
    "sources_faulty": SOURCE_FAULTY,
    "fault_description": "bias correction omitted in first draft",
    "tests": TESTS,
    "test_specs": TEST_SPECS,
    "experiment_script": ("experiments/exp_adam.py", EXPERIMENT_SCRIPT),
}


def design_experiments(reported: dict[str, float | None]):
    first = reported.get("rep-adam-first-step")
    specs = [
        {"id": "exp-adam-first-step", "kind": "first_step", "hypothesis": "With zero-initialised moments and bias correction the first update magnitude equals alpha regardless of gradient scale (ratio ~1).",
         "assumption_id": None, "claim_ids": ["claim-adam-first-step", "claim-adam-bounded-step"],
         "script": "experiments/exp_adam.py", "varied": {"grad_scale": [1e-3, 1.0, 1e3]}, "controlled": {"lr": 0.01},
         "seeds": [0, 1, 2], "dataset": "synthetic gaussian gradients", "primary_metric": "first_step_ratio",
         "reported_metrics": {"first_step_ratio": first} if first is not None else None,
         "comparison_valid": True if first is not None else None,
         "comparison_note": "Algebraic property independent of dataset; protocol comparable.", "priority": 3},
        {"id": "exp-adam-lr", "kind": "logreg", "hypothesis": "Final validation loss on logistic regression is sensitive to the unspecified step size alpha.",
         "assumption_id": "asm-adam-lr", "claim_ids": ["claim-adam-convergence"],
         "script": "experiments/exp_adam.py", "varied": {"lr": [1e-3, 1e-2, 5e-2, 1e-1]}, "controlled": {"eps": 1e-8, "steps": 200},
         "seeds": [0, 1, 2], "dataset": "synthetic logistic regression (300 train / 100 validation per seed)", "primary_metric": "val_loss",
         "reported_metrics": None, "comparison_valid": False,
         "comparison_note": "Paper reports MNIST results; synthetic data used, so values are not compared with the paper.", "priority": 2},
        {"id": "exp-adam-eps", "kind": "logreg", "hypothesis": "Final validation loss is insensitive to epsilon within [1e-8, 1e-4] but degrades when epsilon approaches gradient scale.",
         "assumption_id": "asm-adam-eps", "claim_ids": [],
         "script": "experiments/exp_adam.py", "varied": {"eps": [1e-8, 1e-6, 1e-4, 1e-2]}, "controlled": {"lr": 0.05, "steps": 200},
         "seeds": [0, 1, 2], "dataset": "synthetic logistic regression (300 train / 100 validation per seed)", "primary_metric": "val_loss",
         "reported_metrics": None, "comparison_valid": False,
         "comparison_note": "No reported epsilon-sensitivity result in the paper.", "priority": 1},
    ]
    return specs
