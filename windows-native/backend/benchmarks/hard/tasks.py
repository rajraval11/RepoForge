"""Hard benchmark: four components that DELIBERATELY DIFFER from a well-known textbook method.

Why: on Adam, focal loss and attention a single prompt already scored 24/24, because a model can reproduce those from
memory without reading the paper. Each task below changes the mathematics in a documented way, so an implementation
written from memory fails specific hidden reference tests ("trap" tests) while a faithful reading passes them.

Fairness: every condition (A single prompt, B self-test + repair, C full ReproForge, and the ablations) receives the
SAME PDF and the SAME interface contract (`requirements`). Reference tests and the validation solutions in
`solutions/` are never shown to any condition. These methods are synthetic and are labelled as such in each PDF.
"""
from __future__ import annotations

BANNER = "SYNTHETIC VARIANT for ReproForge benchmarking. Deliberately differs from the textbook method; not a published paper."

TASKS: dict[str, dict] = {
    "hard_srh_adam": {
        "title": "Square-Root-Horizon Moment Estimation (synthetic variant)",
        "textbook": "Adam (Kingma and Ba): bias correction 1 - beta2^t and epsilon added outside the square root",
        "unspecified": "the paper calls epsilon 'a small constant' and gives no value",
        "requirements": [
            "module reproduction/srh_adam.py",
            "srh_adam_step(theta, grad, m, v, t, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8) -> (theta_new, m_new, v_new)",
            "t is the 1-based step count; raise ValueError when t < 1",
            "inputs are NumPy arrays (or floats) of equal shape; never modify the inputs in place",
        ],
        "trap_tests": ["test_first_step_uses_square_root_horizon", "test_epsilon_is_inside_the_square_root",
                       "test_three_step_trajectory"],
        "pages": [
            [("p", "We describe a first-order optimizer that keeps exponential moving averages of the gradient and of the squared gradient, like adaptive moment methods, but corrects the second moment over a shorter, square-root horizon."),
             ("e", "m_t = beta1 * m_{t-1} + (1 - beta1) * g_t"),
             ("e", "v_t = beta2 * v_{t-1} + (1 - beta2) * g_t^2"),
             ("p", "The first moment receives the usual correction. The second moment is corrected with half the step count in the exponent, which we call the square-root horizon."),
             ("e", "mhat_t = m_t / (1 - beta1^t)"),
             ("e", "vhat_t = v_t / (1 - beta2^(t/2))"),
             ("p", "The stabilising constant epsilon is added INSIDE the square root, not after it."),
             ("e", "theta_t = theta_{t-1} - alpha * mhat_t / sqrt(vhat_t + epsilon)"),
             ("p", "Here alpha is the step size and epsilon is a small constant. Both moments start at zero.")],
            [("p", "Because of the square-root horizon, the first update is smaller than alpha: for a unit gradient and beta2 = 0.999 its magnitude is about 0.707 times alpha."),
             ("p", "For gradients much larger than the square root of epsilon, the update is approximately invariant to rescaling of the gradient by a positive constant."),
             ("p", "Moving epsilon inside the square root keeps the denominator at least the square root of epsilon, which bounds the update when gradients are tiny.")],
        ],
        "snap": "from reproduction.srh_adam import srh_adam_step\nimport numpy as np\n\ndef compute():\n"
                "    th, m, v = np.array([1.0, -2.0]), np.zeros(2), np.zeros(2)\n    out = []\n"
                "    for t in range(1, 4):\n        th, m, v = srh_adam_step(th, np.array([0.5, -1.0]) * t, m, v, t)\n"
                "        out.append(np.asarray(th).tolist())\n    return {'theta': out}\n",
    },
    "hard_asym_focal": {
        "title": "Asymmetric Focusing with Probability Shifting (synthetic variant)",
        "textbook": "focal loss (Lin et al.): one gamma for both classes, alpha = 0.25, no probability shifting",
        "unspecified": "how probabilities exactly equal to 0 or 1 are clipped before the logarithm",
        "requirements": [
            "module reproduction/asym_focal.py",
            "asym_focal_loss(p, y, gamma_pos=0.0, gamma_neg=4.0, margin=0.05, alpha=0.5, reduction='mean') -> float or array",
            "p: predicted probabilities of the positive class in [0, 1]; y: labels in {0, 1}; same shape",
            "reduction is 'mean', 'sum' or 'none' (per-element losses); raise ValueError for any other value",
            "raise ValueError when p is outside [0, 1] or y contains values other than 0 and 1",
        ],
        "trap_tests": ["test_easy_negatives_below_margin_cost_nothing", "test_positive_uses_gamma_pos_and_alpha",
                       "test_negative_uses_shifted_probability_and_gamma_neg"],
        "pages": [
            [("p", "Multi-label problems have many more negative than positive labels. We focus the two classes differently and shift the probability of negatives so that very easy negatives are discarded."),
             ("e", "L_pos = -alpha * (1 - p)^gamma_pos * log(p)"),
             ("e", "p_m = max(p - margin, 0)"),
             ("e", "L_neg = -(1 - alpha) * p_m^gamma_neg * log(1 - p_m)"),
             ("p", "The loss of an example is L_pos when its label is 1 and L_neg when its label is 0. We use gamma_pos = 0, gamma_neg = 4, margin = 0.05 and alpha = 0.5."),
             ("p", "A negative whose predicted probability is below the margin contributes exactly zero loss.")],
            [("p", "With gamma_pos = 0 the positive term is the alpha-weighted cross entropy."),
             ("p", "The negative loss increases with the predicted probability, and both terms are non-negative."),
             ("p", "The batch loss is the mean over all elements; the sum and the per-element losses are also reported.")],
        ],
        "snap": "from reproduction.asym_focal import asym_focal_loss\nimport numpy as np\n\ndef compute():\n"
                "    p = np.array([0.9, 0.3, 0.02, 0.6]); y = np.array([1, 1, 0, 0])\n"
                "    return {'none': np.asarray(asym_focal_loss(p, y, reduction='none')).tolist(),\n"
                "            'mean': float(asym_focal_loss(p, y))}\n",
    },
    "hard_distance_attention": {
        "title": "Distance-Penalised Temperature Attention (synthetic variant)",
        "textbook": "scaled dot-product attention (Vaswani et al.): softmax(Q K^T / sqrt(d_k)) V with no distance term",
        "unspecified": "the output for a query whose every key is masked",
        "requirements": [
            "module reproduction/distance_attention.py",
            "distance_attention(Q, K, V, tau=1.0, slope=0.0, mask=None) -> (output, weights)",
            "Q has shape (n, d), K (m, d), V (m, dv); output (n, dv), weights (n, m)",
            "mask is an optional boolean array of shape (n, m); False marks a key the query may not attend to",
        ],
        "trap_tests": ["test_weights_decay_with_distance", "test_temperature_divides_the_scores",
                       "test_hand_computed_two_by_two"],
        "pages": [
            [("p", "We modify dot-product attention with a temperature and a linear penalty on the distance between the query position and the key position."),
             ("e", "S_ij = (q_i . k_j) / (tau * sqrt(d_k)) - slope * |i - j|"),
             ("e", "A = softmax_j(S)"),
             ("e", "output = A V"),
             ("p", "Positions are the row indices 0, 1, 2 ... of the queries and of the keys. Masked keys receive zero weight."),
             ("p", "With tau = 1 and slope = 0 the function reduces to standard scaled dot-product attention.")],
            [("p", "For identical keys, the weight of a key decays by a factor exp(-slope) per unit of distance from the query position."),
             ("p", "A larger temperature flattens the attention distribution. The weights of every query are non-negative and sum to one."),
             ("p", "The behaviour of a query whose every key is masked is left to the implementation.")],
        ],
        "snap": "from reproduction.distance_attention import distance_attention\nimport numpy as np\n\ndef compute():\n"
                "    r = np.random.default_rng(0); Q, K, V = r.normal(size=(3, 4)), r.normal(size=(3, 4)), r.normal(size=(3, 2))\n"
                "    out, w = distance_attention(Q, K, V, tau=2.0, slope=0.5)\n"
                "    return {'out': np.asarray(out).tolist(), 'w': np.asarray(w).tolist()}\n",
    },
    "hard_centered_rms_norm": {
        "title": "Centered RMS Normalization with an Outer Epsilon (synthetic variant)",
        "textbook": "layer normalization (Ba et al.): epsilon added to the variance inside the square root",
        "unspecified": "the axis convention for inputs with more than two dimensions",
        "requirements": [
            "module reproduction/centered_rms_norm.py",
            "centered_rms_norm(x, gamma=None, beta=None, eps=1e-3) -> array of the same shape as x",
            "normalize over the LAST axis; gamma and beta have the size of that axis and default to ones and zeros",
        ],
        "trap_tests": ["test_small_variance_row_uses_outer_epsilon", "test_moderate_spread_is_shrunk_by_outer_epsilon",
                       "test_hand_computed_values"],
        "pages": [
            [("p", "We normalize each example by the root mean square of its centered features. Unlike layer normalization, the stabilising constant epsilon is added to the root mean square itself, outside the square root, and it is deliberately not tiny."),
             ("e", "mu = mean(x)"),
             ("e", "r = sqrt(mean((x - mu)^2))"),
             ("e", "y = gamma * (x - mu) / (r + epsilon) + beta"),
             ("p", "We use epsilon = 1e-3. Statistics are computed over the features of one example."),
             ("p", "For features with a spread much larger than epsilon, the output has zero mean and unit root mean square.")],
            [("p", "For features with a spread comparable to epsilon, the outer epsilon shrinks the output towards beta; a constant example maps exactly to beta."),
             ("p", "Because no batch statistics are used, the result for one example does not depend on the other examples.")],
        ],
        "snap": "from reproduction.centered_rms_norm import centered_rms_norm\nimport numpy as np\n\ndef compute():\n"
                "    x = np.array([[1.0, 2.0, 4.0], [0.0, 0.002, 0.004]])\n"
                "    return {'y': np.asarray(centered_rms_norm(x)).tolist()}\n",
    },
}
