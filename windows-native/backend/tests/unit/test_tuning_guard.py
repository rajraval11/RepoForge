"""Test-tuning guard. Regression from the first live Gemini Adam run (run-3a2b7595fd86): repair 1 changed the default
epsilon from 1e-8 to 0.0 'for bound compatibility' to satisfy a scientifically wrong test."""
from app.services.code_generator import interface_drift

V1 = '''import numpy as np
def adam_update(theta, g, m, v, t, alpha: float = 0.001, beta1: float = 0.9, beta2: float = 0.999, epsilon: float = 1e-8):
    m_next = beta1 * m + (1.0 - beta1) * g
    return theta - alpha * m_next, m_next, v
'''


def test_the_observed_gemini_epsilon_tuning_is_rejected():
    v2 = V1.replace("epsilon: float = 1e-8", "epsilon: float = 0.0")
    assert interface_drift(V1, v2) == ["adam_update(epsilon) default changed 1e-08 -> 0.0"]


def test_behavioural_fix_inside_the_body_is_allowed():
    fixed = V1.replace("theta - alpha * m_next", "theta - alpha * m_next / (np.sqrt(v) + epsilon)")
    assert interface_drift(V1, fixed) == []


def test_renaming_removing_or_reordering_public_interface_is_rejected():
    assert any("removed or renamed" in p for p in interface_drift(V1, V1.replace("def adam_update", "def adam_step")))
    assert any("parameters changed" in p for p in interface_drift(V1, V1.replace("theta, g, m, v, t", "g, theta, m, v, t")))
    assert any("default 0.001 removed" in p for p in interface_drift(V1, V1.replace("alpha: float = 0.001", "alpha: float")))


def test_methods_and_private_helpers():
    old = "class Adam:\n    def __init__(self, lr=1e-3, eps=1e-8):\n        pass\n    def step(self, p, g):\n        return p\n" \
          "def _helper(x=1):\n    return x\n"
    assert interface_drift(old, old.replace("eps=1e-8", "eps=0")) == ["Adam.__init__(eps) default changed 1e-08 -> 0"]
    assert interface_drift(old, old.replace("_helper(x=1)", "_helper(x=2)")) == []  # private helpers may change
    assert interface_drift(old, old + "def extra():\n    pass\n") == []  # adding a function is fine


def test_unparseable_new_code_is_not_reported_as_drift_here():
    assert interface_drift("def f(a=1):\n    pass\n", "def f(:") != []  # removed (cannot parse) -> rejected
