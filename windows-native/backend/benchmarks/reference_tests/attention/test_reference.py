# Benchmark reference tests (ground truth for scoring). Written separately from the agent-generated tests.
import math
import numpy as np
import pytest


def test_importable_and_callable():
    from reproduction.attention import scaled_dot_product_attention as f
    out, w = f(np.ones((2, 3)), np.ones((4, 3)), np.ones((4, 5)))
    assert out.shape == (2, 5) and w.shape == (2, 4)


def test_hand_computed_example_d4():
    from reproduction.attention import scaled_dot_product_attention as f
    q = np.array([[2.0, 0.0, 0.0, 0.0]]); k = np.array([[1.0, 0, 0, 0], [0, 1.0, 0, 0]]); v = np.array([[1.0], [3.0]])
    s = np.array([2.0 / 2.0, 0.0])  # scale by sqrt(4)=2
    w = np.exp(s) / np.exp(s).sum()
    out, wt = f(q, k, v)
    assert np.allclose(wt, [w]) and np.allclose(out, [[w @ v[:, 0]]])


def test_weights_normalised_over_keys_axis():
    from reproduction.attention import scaled_dot_product_attention as f
    rng = np.random.default_rng(5)
    _, w = f(rng.normal(size=(3, 6)), rng.normal(size=(7, 6)), rng.normal(size=(7, 2)))
    assert np.allclose(w.sum(axis=-1), 1.0) and w.shape == (3, 7)


def test_batched_inputs():
    from reproduction.attention import scaled_dot_product_attention as f
    rng = np.random.default_rng(6)
    q, k, v = rng.normal(size=(2, 4, 3)), rng.normal(size=(2, 5, 3)), rng.normal(size=(2, 5, 2))
    out, w = f(q, k, v)
    for b in range(2):
        o1, w1 = f(q[b], k[b], v[b])
        assert np.allclose(out[b], o1) and np.allclose(w[b], w1)


def test_boolean_mask_blocks_positions():
    from reproduction.attention import scaled_dot_product_attention as f
    rng = np.random.default_rng(7)
    q, k, v = rng.normal(size=(2, 3)), rng.normal(size=(4, 3)), rng.normal(size=(4, 2))
    mask = np.array([[True, False, True, False], [True, True, False, False]])
    _, w = f(q, k, v, mask=mask)
    assert np.all(w[~mask] == 0) and np.allclose(w.sum(-1), 1.0)


def test_large_magnitude_scores_do_not_overflow():
    from reproduction.attention import scaled_dot_product_attention as f
    rng = np.random.default_rng(8)
    out, w = f(800 * rng.normal(size=(2, 4)), 800 * rng.normal(size=(3, 4)), rng.normal(size=(3, 2)))
    assert np.all(np.isfinite(out)) and np.all(np.isfinite(w))


def test_scaling_matches_independent_softmax_for_large_dimension():
    from reproduction.attention import scaled_dot_product_attention as f
    rng = np.random.default_rng(9)
    d = 128
    q, k, v = rng.normal(size=(2, d)), rng.normal(size=(5, d)), rng.normal(size=(5, 3))
    s = q @ k.T / math.sqrt(d)
    ref = np.exp(s - s.max(-1, keepdims=True)); ref /= ref.sum(-1, keepdims=True)
    out, w = f(q, k, v)
    assert np.allclose(w, ref, atol=1e-10) and np.allclose(out, ref @ v, atol=1e-10)


def test_dimension_mismatch_rejected():
    from reproduction.attention import scaled_dot_product_attention as f
    with pytest.raises(ValueError):
        f(np.ones((2, 3)), np.ones((4, 5)), np.ones((4, 2)))
