# HELD-OUT benchmark paper: these tests (and the paper) were NOT used while developing any component.
import numpy as np
import pytest


def _f():
    import importlib, pkgutil, reproduction
    for m in pkgutil.iter_modules(reproduction.__path__):
        mod = importlib.import_module(f"reproduction.{m.name}")
        for name in ("layer_norm", "layernorm", "layer_normalization"):
            if hasattr(mod, name):
                return getattr(mod, name)
    pytest.fail("no layer_norm function found under reproduction/")


def test_executable():
    f = _f()
    assert np.asarray(f(np.arange(6.0).reshape(2, 3))).shape == (2, 3)


def test_zero_mean_unit_variance_per_example():
    y = np.asarray(_f()(np.random.default_rng(0).normal(3, 5, size=(4, 16))))
    assert np.allclose(y.mean(-1), 0, atol=1e-6) and np.allclose(y.var(-1), 1, atol=1e-3)


def test_hand_computed_values():
    y = np.asarray(_f()(np.array([[1.0, 2.0, 3.0]]), eps=0.0)) if "eps" in _f().__code__.co_varnames else np.asarray(_f()(np.array([[1.0, 2.0, 3.0]])))
    assert np.allclose(y, [[-1.2247449, 0.0, 1.2247449]], atol=1e-3)


def test_scale_invariance():
    x = np.random.default_rng(1).normal(size=(3, 8))
    assert np.allclose(_f()(x), _f()(10.0 * x), atol=1e-4)


def test_independent_of_batch():
    x = np.random.default_rng(2).normal(size=(5, 8))
    assert np.allclose(np.asarray(_f()(x))[2], np.asarray(_f()(x[2:3]))[0])
