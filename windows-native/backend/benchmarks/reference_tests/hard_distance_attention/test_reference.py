# HIDDEN reference tests for the hard benchmark task hard_distance_attention (never shown to any condition).
# A query whose every key is masked is not tested: the paper leaves that case to the implementation.
import math

import numpy as np

from reproduction.distance_attention import distance_attention as attn


def ref(Q, K, V, tau=1.0, slope=0.0, mask=None):
    n, m = Q.shape[0], K.shape[0]
    s = Q @ K.T / (tau * math.sqrt(Q.shape[1])) - slope * np.abs(np.arange(n)[:, None] - np.arange(m)[None, :])
    if mask is not None:
        s = np.where(mask, s, -np.inf)
    s = s - s.max(axis=1, keepdims=True)
    w = np.exp(s)
    w = w / w.sum(axis=1, keepdims=True)
    return w @ V, w


R = np.random.default_rng(7)
Q, K, V = R.normal(size=(4, 8)), R.normal(size=(5, 8)), R.normal(size=(5, 3))


def test_executable_and_shapes():
    out, w = attn(Q, K, V)
    assert np.shape(out) == (4, 3) and np.shape(w) == (4, 5)


def test_reduces_to_standard_attention():
    out, w = attn(Q, K, V, tau=1.0, slope=0.0)
    ro, rw = ref(Q, K, V)
    assert np.allclose(out, ro, atol=1e-10) and np.allclose(w, rw, atol=1e-10)


def test_weights_decay_with_distance():
    Kz = np.zeros((5, 8))                                   # identical keys: only the distance term differs
    _, w = attn(Q, Kz, V, slope=0.7)
    w = np.asarray(w)
    assert np.allclose(w[0, 1:] / w[0, :-1], math.exp(-0.7), rtol=1e-9)
    assert np.argmax(w[3]) == 3


def test_temperature_divides_the_scores():
    a, wa = attn(Q, K, V, tau=2.0)
    b, wb = attn(Q / 2.0, K, V, tau=1.0)
    assert np.allclose(a, b, atol=1e-10) and np.allclose(wa, wb, atol=1e-10)
    assert not np.allclose(wa, attn(Q, K, V, tau=1.0)[1], atol=1e-3)


def test_hand_computed_two_by_two():
    q = np.array([[1.0, 0.0], [0.0, 1.0]])
    k = np.array([[1.0, 0.0], [1.0, 1.0]])
    v = np.array([[1.0], [3.0]])
    _, w = attn(q, k, v, tau=2.0, slope=1.0)
    s00, s01 = 1 / (2 * math.sqrt(2)), 1 / (2 * math.sqrt(2)) - 1.0
    w00 = math.exp(s00) / (math.exp(s00) + math.exp(s01))
    assert abs(np.asarray(w)[0, 0] - w00) < 1e-12
    assert np.allclose(w, ref(q, k, v, 2.0, 1.0)[1], atol=1e-12)


def test_rows_are_probability_distributions():
    _, w = attn(Q, K, V, tau=0.5, slope=0.3)
    w = np.asarray(w)
    assert np.all(w >= 0) and np.allclose(w.sum(axis=1), 1.0, atol=1e-12)


def test_mask_excludes_keys():
    mask = np.ones((4, 5), bool)
    mask[:, 2] = False
    mask[1, 0] = False
    out, w = attn(Q, K, V, slope=0.2, mask=mask)
    ro, rw = ref(Q, K, V, slope=0.2, mask=mask)
    assert np.allclose(np.asarray(w)[~mask], 0.0, atol=1e-15) and np.allclose(out, ro, atol=1e-10)


def test_numerically_stable_for_large_scores():
    out, w = attn(Q * 1e3, K * 1e3, V, slope=0.1)
    assert np.all(np.isfinite(out)) and np.allclose(np.asarray(w).sum(axis=1), 1.0)
