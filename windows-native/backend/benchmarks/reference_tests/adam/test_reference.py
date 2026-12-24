# Benchmark reference tests (ground truth for scoring). Written separately from the agent-generated tests.
import math
import numpy as np
import pytest


def test_importable_and_callable():
    from reproduction.adam import adam_step, Adam
    out = adam_step(np.zeros(2), np.ones(2), np.zeros(2), np.zeros(2), 1)
    assert len(out) == 3


def test_single_step_matches_hand_computation_with_large_eps():
    from reproduction.adam import adam_step
    # eps=1 makes eps placement observable: update = lr * ghat/(|g|+eps) = 0.1*2/(2+1)
    new, m, v = adam_step(np.array([1.0]), np.array([2.0]), np.zeros(1), np.zeros(1), 1, lr=0.1, eps=1.0)
    assert new[0] == pytest.approx(1.0 - 0.1 * 2.0 / 3.0, rel=1e-12)
    assert m[0] == pytest.approx(0.2) and v[0] == pytest.approx(0.004)


def test_three_step_trajectory_nondefault_hyperparameters():
    from reproduction.adam import adam_step
    lr, b1, b2, eps = 0.01, 0.8, 0.9, 1e-6
    gs = [0.5, -1.5, 2.0]
    th, m, v = 0.3, 0.0, 0.0
    ref = th
    th_arr, m_arr, v_arr = np.array([0.3]), np.zeros(1), np.zeros(1)
    for t, g in enumerate(gs, 1):
        m = b1 * m + (1 - b1) * g
        v = b2 * v + (1 - b2) * g * g
        ref -= lr * (m / (1 - b1 ** t)) / (math.sqrt(v / (1 - b2 ** t)) + eps)
        th_arr, m_arr, v_arr = adam_step(th_arr, np.array([g]), m_arr, v_arr, t, lr=lr, beta1=b1, beta2=b2, eps=eps)
    assert th_arr[0] == pytest.approx(ref, rel=1e-10)


def test_second_moment_uses_beta2_and_squared_gradient():
    from reproduction.adam import adam_step
    _, _, v = adam_step(np.zeros(1), np.array([3.0]), np.zeros(1), np.array([2.0]), 2, beta2=0.5)
    assert v[0] == pytest.approx(0.5 * 2.0 + 0.5 * 9.0)


def test_descends_against_gradient_direction():
    from reproduction.adam import adam_step
    new, _, _ = adam_step(np.array([0.0, 0.0]), np.array([1.0, -1.0]), np.zeros(2), np.zeros(2), 1, lr=0.5)
    assert new[0] < 0 < new[1]


def test_class_wrapper_matches_functional_form_and_keeps_state():
    from reproduction.adam import Adam, adam_step
    opt = Adam(lr=0.05)
    x = np.array([2.0, -1.0]); th, m, v = x.copy(), np.zeros(2), np.zeros(2)
    for t in range(1, 6):
        g = 2 * x
        x = opt.step(x, g)
        th, m, v = adam_step(th, 2 * th, m, v, t, lr=0.05)
    assert np.allclose(x, th)


def test_minimises_ill_conditioned_quadratic():
    from reproduction.adam import Adam
    A = np.diag([1.0, 25.0]); x = np.array([3.0, -2.0]); opt = Adam(lr=0.1)
    for _ in range(600):
        x = opt.step(x, A @ x)
    assert np.linalg.norm(x) < 0.1


def test_invalid_step_index_rejected():
    from reproduction.adam import adam_step
    with pytest.raises(ValueError):
        adam_step(np.zeros(1), np.ones(1), np.zeros(1), np.zeros(1), 0)
