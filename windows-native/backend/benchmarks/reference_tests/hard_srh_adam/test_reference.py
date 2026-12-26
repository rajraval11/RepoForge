# HIDDEN reference tests for the hard benchmark task hard_srh_adam (never shown to any condition).
import math

import numpy as np
import pytest

from reproduction.srh_adam import srh_adam_step as step


def ref(theta, g, m, v, t, lr=1e-3, b1=0.9, b2=0.999, eps=1e-8):
    """Independent re-derivation of the paper's equations."""
    m = b1 * m + (1 - b1) * g
    v = b2 * v + (1 - b2) * g * g
    mh = m / (1 - b1 ** t)
    vh = v / (1 - b2 ** (t / 2))
    return theta - lr * mh / np.sqrt(vh + eps), m, v


def test_executable():
    out = step(np.zeros(3), np.ones(3), np.zeros(3), np.zeros(3), 1)
    assert len(out) == 3 and np.shape(out[0]) == (3,)


def test_first_step_uses_square_root_horizon():
    th, _, _ = step(np.array([0.0]), np.array([1.0]), np.zeros(1), np.zeros(1), 1)
    expected = -1e-3 / math.sqrt(0.001 / (1 - 0.999 ** 0.5) + 1e-8)
    assert th[0] == pytest.approx(expected, rel=1e-6)
    assert abs(th[0]) == pytest.approx(0.707e-3, rel=2e-3)        # the paper's "about 0.707 alpha"


def test_epsilon_is_inside_the_square_root():
    g, eps = np.array([1e-4]), 1e-4
    th, _, _ = step(np.zeros(1), g, np.zeros(1), np.zeros(1), 1, eps=eps)
    expected, _, _ = ref(np.zeros(1), g, np.zeros(1), np.zeros(1), 1, eps=eps)
    assert th[0] == pytest.approx(expected[0], rel=1e-6)


def test_three_step_trajectory():
    th, m, v = np.array([1.0, -2.0]), np.zeros(2), np.zeros(2)
    rth, rm, rv = th.copy(), m.copy(), v.copy()
    for t in range(1, 4):
        g = np.array([0.5, -1.0]) * t
        th, m, v = step(th, g, m, v, t)
        rth, rm, rv = ref(rth, g, rm, rv, t)
        assert np.allclose(th, rth, rtol=1e-9, atol=1e-12) and np.allclose(m, rm) and np.allclose(v, rv)


def test_inputs_are_not_modified():
    th, g, m, v = np.array([1.0, 2.0]), np.array([0.3, -0.4]), np.array([0.1, 0.1]), np.array([0.2, 0.2])
    copies = [a.copy() for a in (th, g, m, v)]
    step(th, g, m, v, 2)
    assert all(np.array_equal(a, b) for a, b in zip((th, g, m, v), copies))


def test_rejects_step_count_below_one():
    with pytest.raises(ValueError):
        step(np.zeros(1), np.ones(1), np.zeros(1), np.zeros(1), 0)


def test_scale_invariance_for_large_gradients():
    def run(scale):
        th, m, v = np.zeros(2), np.zeros(2), np.zeros(2)
        for t in range(1, 4):
            th, m, v = step(th, scale * np.array([3.0, -5.0]) * t, m, v, t)
        return th
    assert np.allclose(run(1.0), run(100.0), rtol=1e-6)


def test_tiny_gradient_update_is_bounded_by_inner_epsilon():
    g, eps, lr = np.array([1e-12]), 1e-8, 1e-3
    th, m, _ = step(np.zeros(1), g, np.zeros(1), np.zeros(1), 1, lr=lr, eps=eps)
    mhat = m / (1 - 0.9)
    assert np.all(np.isfinite(th)) and abs(th[0]) <= lr * abs(mhat[0]) / math.sqrt(eps) * (1 + 1e-9)
