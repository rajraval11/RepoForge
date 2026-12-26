# HIDDEN reference tests for the hard benchmark task hard_asym_focal (never shown to any condition).
# Probabilities exactly 0 (for positives) or 1 (for negatives) are not used: their clipping is unspecified by the paper.
import math

import numpy as np
import pytest

from reproduction.asym_focal import asym_focal_loss as loss


def ref(p, y, gp=0.0, gn=4.0, margin=0.05, alpha=0.5):
    p, y = np.asarray(p, float), np.asarray(y)
    pos = -alpha * (1 - p) ** gp * np.log(p, where=p > 0, out=np.zeros_like(p))
    pm = np.maximum(p - margin, 0.0)
    neg = -(1 - alpha) * pm ** gn * np.log1p(-pm)
    return np.where(y == 1, pos, neg)


def test_executable():
    v = loss(np.array([0.9, 0.2]), np.array([1, 0]))
    assert np.isfinite(float(v))


def test_easy_negatives_below_margin_cost_nothing():
    out = np.asarray(loss(np.array([0.01, 0.04, 0.0]), np.array([0, 0, 0]), reduction="none"), float)
    assert np.allclose(out, 0.0, atol=1e-15)


def test_positive_uses_gamma_pos_and_alpha():
    v = float(loss(np.array([0.7]), np.array([1]), reduction="sum"))
    assert v == pytest.approx(-0.5 * math.log(0.7), rel=1e-9)        # gamma_pos = 0, alpha = 0.5


def test_negative_uses_shifted_probability_and_gamma_neg():
    v = float(loss(np.array([0.6]), np.array([0]), reduction="sum"))
    pm = 0.55
    assert v == pytest.approx(-0.5 * pm ** 4 * math.log(1 - pm), rel=1e-9)


def test_reductions_are_consistent():
    p, y = np.array([0.9, 0.3, 0.02, 0.6, 0.5]), np.array([1, 1, 0, 0, 1])
    per = np.asarray(loss(p, y, reduction="none"), float)
    assert per.shape == (5,) and np.allclose(per, ref(p, y), rtol=1e-9, atol=1e-15)
    assert float(loss(p, y, reduction="sum")) == pytest.approx(per.sum(), rel=1e-12)
    assert float(loss(p, y)) == pytest.approx(per.mean(), rel=1e-12)


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        loss(np.array([1.2]), np.array([1]))
    with pytest.raises(ValueError):
        loss(np.array([0.5]), np.array([2]))
    with pytest.raises(ValueError):
        loss(np.array([0.5]), np.array([1]), reduction="max")


def test_non_negative_and_negative_loss_increases_with_probability():
    p = np.linspace(0.06, 0.95, 40)
    neg = np.asarray(loss(p, np.zeros(40, int), reduction="none"), float)
    pos = np.asarray(loss(p, np.ones(40, int), reduction="none"), float)
    assert np.all(neg >= 0) and np.all(pos >= 0) and np.all(np.diff(neg) > 0)


def test_parameters_are_honoured():
    p, y = np.array([0.8, 0.3, 0.7]), np.array([1, 0, 0])
    got = np.asarray(loss(p, y, gamma_pos=2.0, gamma_neg=2.0, margin=0.0, alpha=0.25, reduction="none"), float)
    assert np.allclose(got, ref(p, y, 2.0, 2.0, 0.0, 0.25), rtol=1e-9)
