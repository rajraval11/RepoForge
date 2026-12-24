"""Reference knowledge for the focal loss (component-level reproduction)."""

SOURCE_CORRECT = {
    "reproduction/__init__.py": "",
    "reproduction/focal_loss.py": r'''"""Binary focal loss FL(p_t) = -alpha_t * (1 - p_t)**gamma * log(p_t)."""
import numpy as np


def focal_loss(p, y, gamma=2.0, alpha=None, eps=1e-12, reduction="mean"):
    """p: predicted probability of the positive class in [0, 1]; y: labels in {0, 1}."""
    p = np.asarray(p, dtype=float)
    y = np.asarray(y, dtype=float)
    if p.shape != y.shape:
        raise ValueError("p and y must have the same shape")
    if p.size == 0:
        raise ValueError("empty input")
    if np.any(p < 0) or np.any(p > 1) or np.any(np.isnan(p)):
        raise ValueError("p must lie in [0, 1]")
    if not np.all((y == 0) | (y == 1)):
        raise ValueError("y must contain only 0 or 1")
    if gamma < 0:
        raise ValueError("gamma must be >= 0")
    if reduction not in ("mean", "sum", "none"):
        raise ValueError("reduction must be 'mean', 'sum' or 'none'")
    p = np.clip(p, eps, 1.0 - eps)
    pt = np.where(y == 1, p, 1.0 - p)
    alpha_t = 1.0 if alpha is None else np.where(y == 1, alpha, 1.0 - alpha)
    loss = -alpha_t * (1.0 - pt) ** gamma * np.log(pt)
    if reduction == "mean":
        return float(np.mean(loss))
    if reduction == "sum":
        return float(np.sum(loss))
    return loss
''',
}
SOURCE_FAULTY = {
    "reproduction/__init__.py": "",
    "reproduction/focal_loss.py": SOURCE_CORRECT["reproduction/focal_loss.py"].replace(
        "loss = -alpha_t * (1.0 - pt) ** gamma * np.log(pt)", "loss = -alpha_t * (1.0 - p) ** gamma * np.log(pt)"),
}

CONFTEST = r'''from hypothesis import settings, HealthCheck
settings.register_profile("repro", derandomize=True, max_examples=60, deadline=None,
                          suppress_health_check=list(HealthCheck))
settings.load_profile("repro")
'''

TESTS = {
    "tests/conftest.py": CONFTEST,
    "tests/test_focal_loss.py": r'''
import math
import numpy as np
import pytest
from hypothesis import given, strategies as st
from sklearn.metrics import log_loss
from reproduction.focal_loss import focal_loss


def test_gamma_zero_equals_cross_entropy_closed_form():
    p = np.array([0.9, 0.2, 0.6, 0.05]); y = np.array([1, 0, 0, 1])
    pt = np.where(y == 1, p, 1 - p)
    assert focal_loss(p, y, gamma=0.0) == pytest.approx(float(np.mean(-np.log(pt))), rel=1e-9)


def test_gamma_zero_matches_sklearn_log_loss():
    rng = np.random.default_rng(3)
    p = rng.uniform(0.01, 0.99, size=200); y = rng.integers(0, 2, size=200)
    assert focal_loss(p, y, gamma=0.0) == pytest.approx(log_loss(y, p), rel=1e-7)


def test_known_value_easy_example_downweighted_by_hundred():
    # pt = 0.9, gamma = 2 -> factor (1-0.9)^2 = 0.01 times cross entropy -ln(0.9)
    expected = 0.01 * -math.log(0.9)
    assert focal_loss([0.9], [1], gamma=2.0) == pytest.approx(expected, rel=1e-9)
    assert focal_loss([0.1], [0], gamma=2.0) == pytest.approx(expected, rel=1e-9)


def test_hard_example_is_barely_downweighted():
    # pt = 0.1 -> factor (0.9)^2 = 0.81
    ce = -math.log(0.1)
    assert focal_loss([0.1], [1], gamma=2.0) == pytest.approx(0.81 * ce, rel=1e-9)
    assert focal_loss([0.9], [0], gamma=2.0) == pytest.approx(0.81 * ce, rel=1e-9)


def test_alpha_weights_positive_class_alpha_and_negative_class_one_minus_alpha():
    a = 0.25
    lp = focal_loss([0.7], [1], gamma=2.0, alpha=a)
    ln = focal_loss([0.3], [0], gamma=2.0, alpha=a)   # same pt = 0.7
    base = focal_loss([0.7], [1], gamma=2.0)
    assert lp == pytest.approx(a * base, rel=1e-9)
    assert ln == pytest.approx((1 - a) * base, rel=1e-9)


@given(st.floats(min_value=0.001, max_value=0.999), st.sampled_from([0, 1]),
       st.floats(min_value=0.0, max_value=5.0), st.floats(min_value=0.0, max_value=5.0))
def test_loss_is_nonincreasing_in_gamma(p, y, g1, g2):
    lo, hi = sorted((g1, g2))
    assert focal_loss([p], [y], gamma=hi) <= focal_loss([p], [y], gamma=lo) + 1e-12


@given(st.floats(min_value=0.0, max_value=1.0), st.sampled_from([0, 1]), st.floats(min_value=0.0, max_value=5.0))
def test_loss_is_nonnegative_and_finite(p, y, gamma):
    v = focal_loss([p], [y], gamma=gamma)
    assert math.isfinite(v) and v >= 0.0


@given(st.floats(min_value=0.001, max_value=0.999), st.floats(min_value=0.0, max_value=4.0))
def test_label_flip_symmetry(p, gamma):
    assert focal_loss([p], [1], gamma=gamma) == pytest.approx(focal_loss([1 - p], [0], gamma=gamma), rel=1e-9, abs=1e-15)


def test_perfect_prediction_has_near_zero_loss():
    assert focal_loss([1.0, 0.0], [1, 0], gamma=2.0) < 1e-20


def test_probabilities_exactly_zero_or_one_do_not_produce_inf_or_nan():
    v = focal_loss([0.0, 1.0], [1, 0], gamma=2.0)
    assert math.isfinite(v)
    v32 = focal_loss(np.array([0.0, 1.0], dtype=np.float32), np.array([1, 0]), gamma=2.0)
    assert math.isfinite(v32)


def test_reductions_are_consistent():
    p = np.array([0.8, 0.3, 0.55]); y = np.array([1, 0, 1])
    none = focal_loss(p, y, reduction="none")
    assert none.shape == (3,)
    assert focal_loss(p, y, reduction="sum") == pytest.approx(none.sum())
    assert focal_loss(p, y, reduction="mean") == pytest.approx(none.mean())


def test_invalid_inputs_raise_value_error():
    with pytest.raises(ValueError): focal_loss([1.5], [1])
    with pytest.raises(ValueError): focal_loss([-0.1], [0])
    with pytest.raises(ValueError): focal_loss([0.5], [2])
    with pytest.raises(ValueError): focal_loss([0.5, 0.5], [1])
    with pytest.raises(ValueError): focal_loss([0.5], [1], gamma=-1.0)
    with pytest.raises(ValueError): focal_loss([0.5], [1], reduction="bogus")
    with pytest.raises(ValueError): focal_loss([], [])
''',
}
TEST_SPECS = [
    ("test_gamma_zero_equals_cross_entropy_closed_form", "mathematical", ["claim-fl-ce-reduction"], "gamma=0 equals cross entropy"),
    ("test_gamma_zero_matches_sklearn_log_loss", "differential", ["claim-fl-ce-reduction"], "gamma=0 matches sklearn log_loss"),
    ("test_known_value_easy_example_downweighted_by_hundred", "mathematical", ["claim-fl-downweight"], "pt=0.9, gamma=2 gives 0.01 * CE"),
    ("test_hard_example_is_barely_downweighted", "mathematical", ["claim-fl-downweight"], "pt=0.1, gamma=2 gives 0.81 * CE"),
    ("test_alpha_weights_positive_class_alpha_and_negative_class_one_minus_alpha", "mathematical", ["claim-fl-alpha"], "alpha_t = alpha for y=1, 1-alpha for y=0"),
    ("test_loss_is_nonincreasing_in_gamma", "property", ["claim-fl-gamma-monotonic"], "loss non-increasing in gamma"),
    ("test_loss_is_nonnegative_and_finite", "property", ["claim-fl-nonneg"], "loss is finite and non-negative"),
    ("test_label_flip_symmetry", "property", ["claim-fl-downweight"], "FL(p, y=1) == FL(1-p, y=0)"),
    ("test_perfect_prediction_has_near_zero_loss", "boundary", ["claim-fl-nonneg"], "loss ~0 at pt=1"),
    ("test_probabilities_exactly_zero_or_one_do_not_produce_inf_or_nan", "stability", [], "finite loss at p in {0,1}, float32 inputs"),
    ("test_reductions_are_consistent", "mathematical", [], "mean/sum/none are consistent"),
    ("test_invalid_inputs_raise_value_error", "boundary", [], "invalid inputs raise ValueError"),
]

EXPERIMENT_SCRIPT = r'''
import json, sys, time
import numpy as np
from scipy.optimize import minimize
from sklearn.metrics import average_precision_score
from reproduction.focal_loss import focal_loss


def make_imbalanced(seed, n=1200, d=5, pos_frac=0.05):
    rng = np.random.default_rng(seed)
    y = (rng.uniform(size=n) < pos_frac).astype(float)
    X = rng.normal(size=(n, d)) + y[:, None] * 1.0
    idx = rng.permutation(n)
    tr, va = idx[:800], idx[800:]          # fixed split
    return X[tr], y[tr], X[va], y[va]


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30, 30)))


def fit(seed, gamma, alpha):
    Xt, yt, Xv, yv = make_imbalanced(seed)
    def f(w):
        p = sigmoid(Xt @ w[:-1] + w[-1])
        return focal_loss(p, yt, gamma=gamma, alpha=alpha)
    res = minimize(f, np.zeros(Xt.shape[1] + 1), method="L-BFGS-B", options={"maxiter": 100})
    pv = sigmoid(Xv @ res.x[:-1] + res.x[-1])
    pred = pv > 0.5
    recall = float(np.sum(pred & (yv == 1)) / max(1, np.sum(yv == 1)))
    return {"val_average_precision": float(average_precision_score(yv, pv)), "val_minority_recall": recall,
            "train_focal_loss": float(res.fun)}


def main(cfg_path, out_path):
    cfg = json.load(open(cfg_path))
    (pname, values), = cfg["varied"].items()
    ctrl = cfg.get("controlled", {})
    rows = []
    for v in values:
        for seed in cfg["seeds"]:
            t0 = time.time()
            if cfg["experiment"] == "ce_ratio":
                pt = float(v)
                fl = float(focal_loss([pt], [1], gamma=ctrl.get("gamma", 2.0)))
                ce = float(focal_loss([pt], [1], gamma=0.0))
                m = {"fl_over_ce_ratio": fl / ce}
            elif cfg["experiment"] == "eps_clip":
                m = {"loss_at_p_1e-9": float(focal_loss([1e-9], [1], gamma=ctrl.get("gamma", 2.0), eps=float(v)))}
            else:
                kw = {"gamma": ctrl.get("gamma", 2.0), "alpha": ctrl.get("alpha", 0.25)}
                kw[pname] = v
                m = fit(seed, **kw)
            rows.append({"value": v, "seed": seed, "metrics": m, "seconds": round(time.time() - t0, 4)})
    json.dump({"experiment": cfg["experiment"], "varied_param": pname, "rows": rows}, open(out_path, "w"))


main(sys.argv[1], sys.argv[2])
'''

SPEC = {
    "id": "focal_loss",
    "title": "Focal Loss for Dense Object Detection (component)",
    "detect": [r"focal loss", r"modulating factor", r"class imbalance", r"well-classified"],
    "equations": [
        {"id": "eq-fl-pt", "pattern": r"^\s*p_t\s*=", "description": "Probability of the true class"},
        {"id": "eq-fl", "pattern": r"^\s*FL\(p_t\)\s*=", "description": "Focal loss definition"},
        {"id": "eq-fl-ce", "pattern": r"^\s*CE\(p_t\)\s*=", "description": "Cross entropy"},
    ],
    "claims": [
        {"id": "claim-fl-ce-reduction", "pattern": r"gamma (is|=|equal to) (set to )?0.{0,40}(cross[- ]entropy)|(cross[- ]entropy).{0,60}gamma (is|=|equals?) 0",
         "statement": "With gamma = 0 the focal loss reduces to the standard cross entropy.", "equations": ["eq-fl", "eq-fl-ce"]},
        {"id": "claim-fl-downweight", "pattern": r"well[- ]classified examples",
         "statement": "The modulating factor (1 - p_t)^gamma down-weights well-classified (easy) examples.", "equations": ["eq-fl", "eq-fl-pt"]},
        {"id": "claim-fl-gamma-monotonic", "pattern": r"larger values of gamma|as gamma increases|increasing gamma",
         "statement": "Increasing gamma reduces the loss contribution of easy examples further.", "equations": ["eq-fl"]},
        {"id": "claim-fl-alpha", "pattern": r"alpha-balanced|weighting factor alpha",
         "statement": "alpha_t weights the positive class by alpha and the negative class by 1 - alpha.", "equations": ["eq-fl"]},
        {"id": "claim-fl-nonneg", "pattern": r"non-negative|never negative",
         "statement": "The loss is non-negative and vanishes as p_t approaches 1.", "equations": ["eq-fl"]},
    ],
    "components": [
        {"id": "comp-focal", "name": "Binary focal loss", "description": "Focal loss on predicted probabilities with optional alpha balancing",
         "equation_ids": ["eq-fl", "eq-fl-pt", "eq-fl-ce"], "file": "reproduction/focal_loss.py",
         "signature": "focal_loss(p, y, gamma=2.0, alpha=None, eps=1e-12, reduction='mean') -> float | ndarray"},
    ],
    "details": [
        {"id": "asm-fl-alpha", "parameter": "alpha", "specified_pattern": r"alpha\s*=\s*0?\.[0-9]",
         "mention_pattern": r"weighting factor alpha", "description": "Class-balance factor alpha has no stated value",
         "chosen": "alpha = None (no balancing) by default; experiments use 0.25", "alternatives": ["0.25", "0.5", "0.75"], "risk": "high"},
        {"id": "asm-fl-eps", "parameter": "probability clipping epsilon", "specified_pattern": r"clip",
         "mention_pattern": None, "description": "Numerical clipping of probabilities inside log() is not specified",
         "chosen": "eps = 1e-12", "alternatives": ["1e-7", "1e-3"], "risk": "medium"},
        {"id": "asm-fl-reduction", "parameter": "reduction", "specified_pattern": r"averaged over|sum(med)? over|normalized by",
         "mention_pattern": None, "description": "Reduction over examples (mean vs sum) is not specified",
         "chosen": "mean (sum and none also supported)", "alternatives": ["sum", "normalised by positive count"], "risk": "low"},
    ],
    "reported": [
        {"id": "rep-fl-ratio", "metric": "fl_over_ce_ratio", "pattern": r"ratio of about ([0-9]+(?:\.[0-9]+)?) relative to cross[- ]entropy", "group": 1,
         "context": "FL/CE at p_t = 0.9, gamma = 2", "comparable": True},
    ],
    "dataset_patterns": {"COCO": r"\bCOCO\b"},
    "metrics": ["fl_over_ce_ratio", "val_average_precision", "val_minority_recall"],
    "requirements": [
        "Module reproduction/focal_loss.py exposes focal_loss(p, y, gamma=2.0, alpha=None, eps=1e-12, reduction='mean') using NumPy.",
        "p are probabilities of the positive class in [0,1]; y in {0,1}; same shape. Invalid p, y, shape mismatch, empty input, gamma<0 or unknown reduction raise ValueError.",
        "p_t = p if y==1 else 1-p; FL = -alpha_t * (1-p_t)^gamma * log(p_t); alpha_t = alpha for y==1 and 1-alpha for y==0 (1 when alpha is None).",
        "Probabilities are clipped to [eps, 1-eps] before log. reduction in {'mean' (returns float), 'sum' (float), 'none' (ndarray)}.",
    ],
    "sources_correct": SOURCE_CORRECT,
    "sources_faulty": SOURCE_FAULTY,
    "fault_description": "modulating factor uses (1-p) instead of (1-p_t)",
    "tests": TESTS,
    "test_specs": TEST_SPECS,
    "experiment_script": ("experiments/exp_focal.py", EXPERIMENT_SCRIPT),
}


def design_experiments(reported):
    ratio = reported.get("rep-fl-ratio")
    return [
        {"id": "exp-fl-ce-ratio", "kind": "ce_ratio", "hypothesis": "At p_t = 0.9 and gamma = 2 the focal loss equals (1-0.9)^2 = 0.01 times cross entropy.",
         "assumption_id": None, "claim_ids": ["claim-fl-downweight"], "script": "experiments/exp_focal.py",
         "varied": {"pt": [0.9]}, "controlled": {"gamma": 2.0}, "seeds": [0], "dataset": "analytic (no data)",
         "primary_metric": "fl_over_ce_ratio", "reported_metrics": {"fl_over_ce_ratio": ratio} if ratio is not None else None,
         "comparison_valid": True if ratio is not None else None,
         "comparison_note": "Closed-form property; protocol comparable.", "priority": 3},
        {"id": "exp-fl-alpha", "kind": "fit", "hypothesis": "Minority-class average precision depends materially on the unspecified alpha.",
         "assumption_id": "asm-fl-alpha", "claim_ids": ["claim-fl-alpha"], "script": "experiments/exp_focal.py",
         "varied": {"alpha": [0.25, 0.5, 0.75]}, "controlled": {"gamma": 2.0}, "seeds": [0, 1, 2],
         "dataset": "synthetic imbalanced Gaussian (5% positives; 800 train / 400 validation)", "primary_metric": "val_average_precision",
         "reported_metrics": None, "comparison_valid": False,
         "comparison_note": "Paper reports detection benchmarks; synthetic data used, so values are not compared.", "priority": 2},
        {"id": "exp-fl-eps", "kind": "eps_clip", "hypothesis": "Loss at extreme probabilities (p=1e-9) depends on the unspecified clipping epsilon.",
         "assumption_id": "asm-fl-eps", "claim_ids": [], "script": "experiments/exp_focal.py",
         "varied": {"eps": [1e-12, 1e-7, 1e-3]}, "controlled": {"gamma": 2.0}, "seeds": [0], "dataset": "analytic (no data)",
         "primary_metric": "loss_at_p_1e-9", "reported_metrics": None, "comparison_valid": False,
         "comparison_note": "No reported value for this quantity.", "priority": 1},
    ]
