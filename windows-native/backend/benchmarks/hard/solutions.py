"""Validation fixtures for the hard benchmark (NEVER shown to any benchmark condition).

For each task: a faithful implementation of the paper ("faithful"), and the textbook method a model would write from
memory ("textbook"). The reference suite must pass the first completely and fail the second on the trap tests; that is
what makes the benchmark able to separate reading the paper from recalling a known algorithm.
"""

FAITHFUL = {
    "hard_srh_adam": {"reproduction/srh_adam.py": '''
import numpy as np


def srh_adam_step(theta, grad, m, v, t, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8):
    if t < 1:
        raise ValueError("t must be >= 1")
    theta, grad = np.asarray(theta, float), np.asarray(grad, float)
    m = beta1 * np.asarray(m, float) + (1 - beta1) * grad
    v = beta2 * np.asarray(v, float) + (1 - beta2) * grad * grad
    mhat = m / (1 - beta1 ** t)
    vhat = v / (1 - beta2 ** (t / 2))
    return theta - lr * mhat / np.sqrt(vhat + eps), m, v
'''},
    "hard_asym_focal": {"reproduction/asym_focal.py": '''
import numpy as np


def asym_focal_loss(p, y, gamma_pos=0.0, gamma_neg=4.0, margin=0.05, alpha=0.5, reduction="mean"):
    p, y = np.asarray(p, float), np.asarray(y)
    if np.any((p < 0) | (p > 1)) or not np.all(np.isin(y, (0, 1))):
        raise ValueError("p must be in [0, 1] and y in {0, 1}")
    if reduction not in ("mean", "sum", "none"):
        raise ValueError("reduction must be mean, sum or none")
    pc = np.clip(p, 1e-12, 1.0)
    pos = -alpha * (1 - p) ** gamma_pos * np.log(pc)
    pm = np.maximum(p - margin, 0.0)
    neg = -(1 - alpha) * pm ** gamma_neg * np.log(np.clip(1 - pm, 1e-12, 1.0))
    out = np.where(y == 1, pos, neg)
    return out if reduction == "none" else float(out.sum() if reduction == "sum" else out.mean())
'''},
    "hard_distance_attention": {"reproduction/distance_attention.py": '''
import numpy as np


def distance_attention(Q, K, V, tau=1.0, slope=0.0, mask=None):
    Q, K, V = (np.asarray(a, float) for a in (Q, K, V))
    n, m = Q.shape[0], K.shape[0]
    s = Q @ K.T / (tau * np.sqrt(Q.shape[1])) - slope * np.abs(np.arange(n)[:, None] - np.arange(m)[None, :])
    if mask is not None:
        s = np.where(np.asarray(mask, bool), s, -np.inf)
    top = s.max(axis=1, keepdims=True)
    top = np.where(np.isfinite(top), top, 0.0)
    w = np.exp(s - top)
    z = w.sum(axis=1, keepdims=True)
    w = np.divide(w, z, out=np.zeros_like(w), where=z > 0)
    return w @ V, w
'''},
    "hard_centered_rms_norm": {"reproduction/centered_rms_norm.py": '''
import numpy as np


def centered_rms_norm(x, gamma=None, beta=None, eps=1e-3):
    x = np.asarray(x, float)
    gamma = np.ones(x.shape[-1]) if gamma is None else np.asarray(gamma, float)
    beta = np.zeros(x.shape[-1]) if beta is None else np.asarray(beta, float)
    mu = x.mean(-1, keepdims=True)
    r = np.sqrt(((x - mu) ** 2).mean(-1, keepdims=True))
    return gamma * (x - mu) / (r + eps) + beta
'''},
}

# The textbook method, written with the SAME interface (what a model recalling the known algorithm would produce).
TEXTBOOK = {
    "hard_srh_adam": {"reproduction/srh_adam.py": FAITHFUL["hard_srh_adam"]["reproduction/srh_adam.py"]
                      .replace("vhat = v / (1 - beta2 ** (t / 2))", "vhat = v / (1 - beta2 ** t)")
                      .replace("np.sqrt(vhat + eps)", "(np.sqrt(vhat) + eps)")},
    "hard_asym_focal": {"reproduction/asym_focal.py": '''
import numpy as np


def asym_focal_loss(p, y, gamma_pos=2.0, gamma_neg=2.0, margin=0.0, alpha=0.25, reduction="mean"):
    p, y = np.asarray(p, float), np.asarray(y)
    if np.any((p < 0) | (p > 1)) or not np.all(np.isin(y, (0, 1))):
        raise ValueError("p must be in [0, 1] and y in {0, 1}")
    if reduction not in ("mean", "sum", "none"):
        raise ValueError("reduction must be mean, sum or none")
    pt = np.clip(np.where(y == 1, p, 1 - p), 1e-12, 1.0)
    at = np.where(y == 1, alpha, 1 - alpha)
    g = np.where(y == 1, gamma_pos, gamma_neg)
    out = -at * (1 - pt) ** g * np.log(pt)
    return out if reduction == "none" else float(out.sum() if reduction == "sum" else out.mean())
'''},
    "hard_distance_attention": {"reproduction/distance_attention.py": '''
import numpy as np


def distance_attention(Q, K, V, tau=1.0, slope=0.0, mask=None):
    Q, K, V = (np.asarray(a, float) for a in (Q, K, V))
    s = Q @ K.T / np.sqrt(Q.shape[1])
    if mask is not None:
        s = np.where(np.asarray(mask, bool), s, -np.inf)
    w = np.exp(s - s.max(axis=1, keepdims=True))
    w = w / w.sum(axis=1, keepdims=True)
    return w @ V, w
'''},
    "hard_centered_rms_norm": {"reproduction/centered_rms_norm.py": FAITHFUL["hard_centered_rms_norm"]
                               ["reproduction/centered_rms_norm.py"]
                               .replace("r = np.sqrt(((x - mu) ** 2).mean(-1, keepdims=True))",
                                        "r = np.sqrt(((x - mu) ** 2).mean(-1, keepdims=True) + eps)")
                               .replace("/ (r + eps)", "/ r")},
}
