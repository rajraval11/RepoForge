"""Generates the benchmark/demo PDFs.

IMPORTANT: these are SYNTHETIC SUMMARIES written for ReproForge testing. They paraphrase the core idea of
well-known methods in original wording, include deliberately unspecified details, and are NOT the original papers.
Real papers can be uploaded through the API; these exist so tests and benchmarks are reproducible offline.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pymupdf

OUT = Path(__file__).parent / "papers"
BANNER = "SYNTHETIC SUMMARY for ReproForge testing. Paraphrases a published idea; not the original paper."

PAPERS = {
    "adam": {
        "title": "Adaptive Moment Estimation for Stochastic Optimization (synthetic summary)",
        "pages": [
            [("p", "We describe Adam, a first-order method for stochastic optimization that adapts the step of every parameter using estimates of the first and second moments of the gradient."),
             ("p", "Adam maintains exponential moving averages of the gradient and of the squared gradient, controlled by decay rates beta1 and beta2. We use beta1 = 0.9 and beta2 = 0.999 in all settings."),
             ("e", "m_t = beta1 * m_{t-1} + (1 - beta1) * g_t"),
             ("e", "v_t = beta2 * v_{t-1} + (1 - beta2) * g_t^2"),
             ("p", "Because both moving averages are initialized at zero, the raw estimates are biased towards zero, so we apply a bias correction."),
             ("e", "mhat_t = m_t / (1 - beta1^t)"),
             ("e", "vhat_t = v_t / (1 - beta2^t)"),
             ("e", "theta_t = theta_{t-1} - alpha * mhat_t / (sqrt(vhat_t) + epsilon)"),
             ("p", "Here alpha is the step size and epsilon is a small constant that prevents division by zero.")],
            [("p", "The magnitude of each update is approximately bounded by the step size alpha, and in the worst sparse case by alpha times (1 - beta1) / sqrt(1 - beta2)."),
             ("p", "The update is invariant to rescaling of the gradient by a constant positive factor, because the factor cancels between the numerator and the denominator."),
             ("p", "At the first step the magnitude of the update is approximately equal to alpha, giving a ratio of about 1.0."),
             ("p", "On a simple convex quadratic objective the method drives the parameter close to the minimum."),
             ("p", "On logistic regression with MNIST, the reported training cost after 45 epochs was 0.30. The MNIST data and the original training protocol are not provided here.")],
        ],
    },
    "focal_loss": {
        "title": "Down-weighting Easy Examples with a Focal Loss (synthetic summary)",
        "pages": [
            [("p", "Severe class imbalance lets easy negative examples dominate the training signal. We propose a focal loss that reshapes the cross entropy to down-weight easy examples."),
             ("e", "p_t = p if y is 1, and 1 - p otherwise"),
             ("e", "CE(p_t) = -log(p_t)"),
             ("e", "FL(p_t) = -alpha_t * (1 - p_t)^gamma * log(p_t)"),
             ("p", "The modulating factor reduces the loss of well-classified examples, so training concentrates on hard examples."),
             ("p", "When gamma is set to 0, the focal loss is identical to the cross entropy."),
             ("p", "Larger values of gamma reduce the contribution of easy examples further.")],
            [("p", "We also use an alpha-balanced variant, where the weighting factor alpha is applied to the positive class and 1 - alpha to the negative class."),
             ("p", "The loss is non-negative and approaches zero as p_t approaches 1."),
             ("p", "For an example classified with p_t of 0.9 and gamma of 2, the focal loss is about 100 times lower than cross-entropy, a ratio of about 0.01 relative to cross-entropy."),
             ("p", "Our dense detection experiments on COCO are out of scope for this summary.")],
        ],
    },
    "attention": {
        "title": "Scaled Dot-Product Attention (synthetic summary)",
        "pages": [
            [("p", "We describe an attention function that maps a set of queries and keys to weights over values. The output is a weighted sum of the values, where the weights come from a softmax over scaled query-key dot products."),
             ("e", "Attention(Q, K, V) = softmax(Q K^T / sqrt(d_k)) V"),
             ("p", "We scale the dot products by dividing them by the square root of d_k to counteract their growth in magnitude."),
             ("p", "For independent components with unit variance, the dot product has variance d_k."),
             ("e", "Var(q.k) = d_k"),
             ("p", "Empirically the unscaled dot product shows a variance of about 1.0 times d_k in a numerical check.")],
            [("p", "The attention weights are non-negative and sum to one for every query."),
             ("p", "Masking sets the scores of disallowed positions so that they receive no attention, which is needed for decoding."),
             ("p", "The original model was evaluated on WMT translation tasks, which are out of scope for this summary.")],
        ],
    },
    # held-out: not used while developing the reference knowledge base
    "layernorm_heldout": {
        "title": "Layer Normalization (synthetic summary, HELD-OUT)",
        "pages": [
            [("p", "Layer normalization computes statistics over the features of a single example rather than over a batch."),
             ("e", "mu = mean(x)"),
             ("e", "sigma2 = mean((x - mu)^2)"),
             ("e", "y = gamma * (x - mu) / sqrt(sigma2 + epsilon) + beta"),
             ("p", "After normalization and before the affine transform every example has zero mean and unit variance across its features."),
             ("p", "The output is invariant to rescaling of the input by a positive constant when epsilon is negligible."),
             ("p", "Because no batch statistics are used, the result for one example does not depend on the batch size. The constant epsilon is not given a value.")],
        ],
    },
}


def render(name: str, spec: dict) -> Path:
    doc = pymupdf.open()
    for blocks in spec["pages"]:
        page = doc.new_page()
        y = 60
        page.insert_text((50, 36), spec.get("banner", BANNER), fontsize=7.5, color=(0.5, 0.1, 0.1))
        if doc.page_count == 1:
            page.insert_text((50, y), spec["title"], fontsize=15)
            y += 34
        for kind, text in blocks:
            if kind == "e":
                page.insert_text((80, y + 11), text, fontsize=11, fontname="cour")
                y += 26
            else:
                rect = pymupdf.Rect(50, y, 545, y + 140)
                rc = page.insert_textbox(rect, text, fontsize=11, fontname="helv")
                lines = max(1, round((140 - rc) / 14.5)) if rc >= 0 else 9
                y += lines * 14.5 + 12
    doc.set_metadata({"title": spec["title"]})
    path = OUT / f"{name}.pdf"
    doc.save(path)
    doc.close()
    return path


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for n, s in PAPERS.items():
        print("wrote", render(n, s))
