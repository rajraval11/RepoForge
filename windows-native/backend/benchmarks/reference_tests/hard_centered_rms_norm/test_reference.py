# HIDDEN reference tests for the hard benchmark task hard_centered_rms_norm (never shown to any condition).
# Only 1-D and 2-D inputs are used: the axis convention for higher dimensions is unspecified by the paper.
import numpy as np

from reproduction.centered_rms_norm import centered_rms_norm as norm


def ref(x, gamma=None, beta=None, eps=1e-3):
    x = np.asarray(x, float)
    gamma = np.ones(x.shape[-1]) if gamma is None else gamma
    beta = np.zeros(x.shape[-1]) if beta is None else beta
    mu = x.mean(-1, keepdims=True)
    r = np.sqrt(((x - mu) ** 2).mean(-1, keepdims=True))
    return gamma * (x - mu) / (r + eps) + beta


def test_executable_and_shape():
    assert np.shape(norm(np.arange(6.0).reshape(2, 3))) == (2, 3)


def test_small_variance_row_uses_outer_epsilon():
    assert np.allclose(norm(np.array([[0.0, 0.002]])), [[-0.5, 0.5]], atol=1e-12)


def test_moderate_spread_is_shrunk_by_outer_epsilon():
    assert np.allclose(norm(np.array([[0.0, 0.02]])), [[-0.01 / 0.011, 0.01 / 0.011]], atol=1e-12)


def test_hand_computed_values():
    x = np.array([[1.0, 2.0, 4.0]])
    dev = x - 7.0 / 3.0
    r = np.sqrt((dev ** 2).mean())
    assert np.allclose(norm(x), dev / (r + 1e-3), atol=1e-12)


def test_constant_row_maps_to_beta():
    beta = np.array([1.0, -2.0, 3.0])
    assert np.allclose(norm(np.full((1, 3), 5.0), gamma=np.array([2.0, 3.0, 4.0]), beta=beta), beta, atol=1e-12)


def test_affine_parameters_and_defaults():
    x = np.random.default_rng(3).normal(size=(4, 6))
    g, b = np.linspace(0.5, 2.0, 6), np.linspace(-1.0, 1.0, 6)
    assert np.allclose(norm(x, gamma=g, beta=b), ref(x, g, b), atol=1e-12)
    assert np.allclose(norm(x), ref(x), atol=1e-12)


def test_rows_are_independent():
    x = np.random.default_rng(4).normal(size=(5, 7))
    assert np.allclose(np.asarray(norm(x))[2], np.asarray(norm(x[2:3]))[0], atol=1e-12)


def test_large_spread_has_unit_rms_and_zero_mean():
    y = np.asarray(norm(np.random.default_rng(5).normal(scale=1e3, size=(3, 64))))
    assert np.allclose(y.mean(-1), 0.0, atol=1e-9) and np.allclose(np.sqrt((y ** 2).mean(-1)), 1.0, atol=1e-5)
