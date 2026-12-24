# Benchmark reference tests (ground truth for scoring). Written separately from the agent-generated tests.
import math
import numpy as np
import pytest


def test_importable_and_callable():
    from reproduction.focal_loss import focal_loss
    assert isinstance(focal_loss([0.7], [1]), float)


def test_hand_computed_values_mixed_batch():
    from reproduction.focal_loss import focal_loss
    p = [0.8, 0.3]; y = [1, 0]
    exp = 0.5 * (-(0.2 ** 2) * math.log(0.8) - (0.3 ** 2) * math.log(0.7))
    assert focal_loss(p, y, gamma=2.0) == pytest.approx(exp, rel=1e-10)


def test_negative_class_uses_complementary_probability():
    from reproduction.focal_loss import focal_loss
    # y=0, p=0.9 -> pt=0.1 -> (1-pt)^g = 0.81, -log(0.1)
    assert focal_loss([0.9], [0], gamma=2.0) == pytest.approx(0.81 * -math.log(0.1), rel=1e-10)


def test_alpha_balancing_assignment():
    from reproduction.focal_loss import focal_loss
    a = 0.8
    assert focal_loss([0.6], [1], gamma=1.0, alpha=a) == pytest.approx(a * 0.4 * -math.log(0.6), rel=1e-10)
    assert focal_loss([0.4], [0], gamma=1.0, alpha=a) == pytest.approx((1 - a) * 0.4 * -math.log(0.6), rel=1e-10)


def test_gamma_zero_is_binary_cross_entropy():
    from reproduction.focal_loss import focal_loss
    rng = np.random.default_rng(11)
    p = rng.uniform(0.02, 0.98, 50); y = rng.integers(0, 2, 50)
    bce = -np.mean(y * np.log(p) + (1 - y) * np.log(1 - p))
    assert focal_loss(p, y, gamma=0.0) == pytest.approx(bce, rel=1e-10)


def test_sum_and_none_reductions():
    from reproduction.focal_loss import focal_loss
    p = np.array([0.9, 0.2, 0.5]); y = np.array([1, 1, 0])
    per = focal_loss(p, y, reduction="none")
    assert per.shape == (3,) and focal_loss(p, y, reduction="sum") == pytest.approx(per.sum())


def test_extreme_probabilities_stay_finite():
    from reproduction.focal_loss import focal_loss
    assert math.isfinite(focal_loss([0.0, 1.0, 0.0, 1.0], [1, 0, 0, 1]))


def test_rejects_invalid_inputs():
    from reproduction.focal_loss import focal_loss
    for args in (([1.2], [1]), ([0.5], [3]), ([0.5, 0.5], [1])):
        with pytest.raises(ValueError):
            focal_loss(*args)
