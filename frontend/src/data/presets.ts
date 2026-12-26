import type { ReproductionRun } from '../types/contracts';

export const PRESET_RUNS: ReproductionRun[] = [
  // =========================================================================
  // RUN #04 (DEFAULT ACTIVE): Focal Loss for Dense Object Detection
  // =========================================================================
  {
    id: 'rf-893-b15',
    runNumber: 'Run #04',
    label: 'Run #04: Lin_et_al_Focal_Loss_Dense_Detection.pdf',
    status: 'completed',
    elapsedSeconds: 92,
    budgetSeconds: 180,
    provenance: 'Illustrative example',
    modeLabel: 'Illustrative example',
    createdAt: '2026-12-24T09:12:00Z',
    paper: {
      title: 'Focal Loss for Dense Object Detection',
      authors: 'Tsung-Yi Lin, Priya Goyal, Ross Girshick, Kaiming He, Piotr Dollár',
      venue: 'ICCV',
      year: 2017,
      filename: 'Lin_et_al_ICCV_2017.pdf',
      totalPages: 9,
      abstract:
        'We discover that extreme foreground-background class imbalance encountered during training of dense detectors is the central cause of lower accuracy compared to two-stage detectors. We propose to address this by reshaping the standard cross entropy loss such that it down-weights the loss assigned to well-classified examples.',
      twinType: 'loss_manifold',
      scopeDisclosure: 'Component-Level CPU Reproduction (Synthetic Class-Imbalance Benchmark + SymPy Exact Oracle)',
      isMutationStressTest: false,
      symbols: [
        {
          symbol: 'p_t',
          name: 'Estimated class probability',
          domain: '(0, 1]',
          specifiedValue: 'Model sigmoid output',
          role: 'Measures confidence on ground-truth class y',
        },
        {
          symbol: 'γ',
          name: 'Focusing parameter',
          domain: '[0, 5]',
          specifiedValue: 'γ = 2.0 (default)',
          role: 'Down-weights easy negatives smoothly',
        },
        {
          symbol: 'α_t',
          name: 'Balanced weighting factor',
          domain: '[0.1, 0.9]',
          specifiedValue: 'Unspecified in Sec 3.1 (0.25 in Table 1b)',
          role: 'Balances foreground vs. background frequency',
        },
        {
          symbol: 'ε',
          name: 'Numerical floor clamp',
          domain: '[1e-8, 1e-5]',
          specifiedValue: 'Not stated in text',
          role: 'Prevents log(0) singularity in finite precision',
        },
      ],
      ambiguities: [
        {
          id: 'amb-fl-1',
          parameter: 'α_t',
          description: 'Parameter α_t is unspecified in Section 3.1 equation derivation; optimal value depends on prior foreground ratio.',
          preregisteredRange: '[0.1, 0.5]',
          selectedDefault: '0.25',
          sensitivityFinding: 'Optimal stability at α_t = 0.25 with γ = 2.0; α_t > 0.45 over-weights easy positives under 1:1000 imbalance.',
          resolved: true,
        },
        {
          id: 'amb-fl-2',
          parameter: 'log(p_t) clamp ε',
          description: 'Paper writes analytical log(p_t) without specifying finite-precision clamping boundary.',
          preregisteredRange: '[1e-8, 1e-5]',
          selectedDefault: '1e-7',
          sensitivityFinding: 'Unclamped v1 triggers NaN at p_t = 0.0; clamping min=1e-7 preserves < 2.5e-7 residual against SymPy.',
          resolved: true,
        },
        {
          id: 'amb-fl-3',
          parameter: 'Reduction mode',
          description: 'Equation (2) defines per-anchor scalar loss; paper normalizes by number of positive anchors in Sec 4.',
          preregisteredRange: '{mean, sum/N_pos}',
          selectedDefault: 'mean (component oracle)',
          sensitivityFinding: 'Scalar invariance verified for both modes; full COCO AP requires RetinaNet backbone.',
          resolved: false,
        },
      ],
      claims: [
        {
          id: 'fl-01',
          code: '#FL-01',
          title: 'Cross-Entropy Equivalence (γ = 0)',
          section: 'Sec 3.0',
          pageNumber: 2,
          column: 2,
          line: 9,
          equationLabel: 'Equation (1)',
          equationDisplay: 'CE(p_t) = −log(p_t)',
          equationLatex: 'CE(p_t) = -\\log(p_t)',
          verdict: 'VERIFIED',
          summary: 'When focusing parameter γ = 0 and α_t = 1, Focal Loss collapses identically to standard binary cross-entropy.',
          ambiguityLog: 'No unspecified terms. Exact algebraic identity verified to < 1e-6 vs. torch.nn.functional.binary_cross_entropy.',
          linkedFile: 'src/implementation.py',
          linkedLines: 'L44-L47',
          linkedTestId: 't-fl-3',
        },
        {
          id: 'fl-02',
          code: '#FL-02',
          title: 'Loss scaling dynamic (Sec 3.1)',
          section: 'Sec 3.1',
          pageNumber: 3,
          column: 2,
          line: 14,
          equationLabel: 'Equation (2)',
          equationDisplay: 'FL(p_t) = −α_t (1 − p_t)^γ log(p_t)',
          equationLatex: 'FL(p_t) = -\\alpha_t (1 - p_t)^\\gamma \\log(p_t)',
          verdict: 'VERIFIED',
          summary: 'Modulating factor (1 - p_t)^γ scales down loss on well-classified examples (p_t → 1) by up to 1000× when γ = 2.',
          ambiguityLog: 'Parameter α_t unspecified in Sec 3.1. Tested range: [0.1, 0.5]; optimal: α_t = 0.25.',
          linkedFile: 'src/implementation.py',
          linkedLines: 'L44-L47',
          linkedTestId: 't-fl-1',
        },
        {
          id: 'fl-03',
          code: '#FL-03',
          title: 'Bounded gradient stability under p_t → 0',
          section: 'Sec 3.2',
          pageNumber: 3,
          column: 2,
          line: 29,
          equationLabel: 'Eq (2) Derivative',
          equationDisplay: '∂FL/∂z = α_t (1−p_t)^γ (γ p_t log(p_t) + p_t − 1)',
          equationLatex: '\\frac{\\partial FL}{\\partial z} = \\alpha_t(1-p_t)^\\gamma(\\gamma p_t \\log p_t + p_t - 1)',
          verdict: 'VERIFIED',
          summary: 'Finite-precision autograd matches symbolic SymPy Jacobian after applying lower clamp ε = 1e-7.',
          ambiguityLog: 'Requires explicit p_t.clamp(min=1e-7) so backward pass avoids 0 * (-inf) = NaN.',
          linkedFile: 'src/implementation.py',
          linkedLines: 'L46',
          linkedTestId: 't-fl-2',
        },
        {
          id: 'fl-04',
          code: '#FL-04',
          title: 'COCO test-dev 39.1 AP reproduction',
          section: 'Sec 5.1',
          pageNumber: 6,
          column: 1,
          line: 8,
          equationLabel: 'Table 5',
          equationDisplay: 'ResNeXt-101-FPN · 800px · 1.5× sched',
          equationLatex: 'AP_{COCO} = 39.1',
          verdict: 'PARTIAL',
          summary: 'Loss kernel reproduced identically; full 8-GPU RetinaNet COCO training exceeds CPU component budget.',
          ambiguityLog: 'Dataset protocol incomparable in CPU-only sandbox. Marked PARTIAL per honest reproduction guidelines.',
          linkedFile: 'tests/test_proxy_benchmark.py',
          linkedLines: 'L18-L41',
          linkedTestId: 't-fl-3',
        },
      ],
      pages: [
        {
          pageNumber: 1,
          sectionLabel: 'Section 1 • Abstract',
          heading: 'Focal Loss for Dense Object Detection',
          leftColumn: [
            'The highest accuracy object detectors to date are based on a two-stage approach popularized by R-CNN, where a classifier is applied to a sparse set of candidate object locations. In contrast, one-stage detectors applied over a regular, dense sampling of possible object locations have the potential to be faster and simpler.',
            'In this paper, we investigate why one-stage detectors have historically trailed two-stage detectors in accuracy. We discover that extreme foreground-background class imbalance encountered during training is the central cause.',
          ],
          rightColumn: [
            'We propose to address this class imbalance by reshaping the standard cross entropy loss such that it down-weights the loss assigned to well-classified examples. Our novel Focal Loss focuses training on a sparse set of hard examples and prevents the vast number of easy negatives from overwhelming the detector.',
            'To evaluate the effectiveness of our loss, we design and train a simple dense detector called RetinaNet. Our results show that RetinaNet matches the speed of previous one-stage detectors while surpassing the accuracy of all existing state-of-the-art two-stage detectors.',
          ],
        },
        {
          pageNumber: 2,
          sectionLabel: 'Section 3.0 • Cross Entropy Loss',
          heading: '1. Introduction & Balanced Cross Entropy',
          leftColumn: [
            'The Focal Loss is designed to address the one-stage object detection scenario in which there is an extreme imbalance between foreground and background classes during training (e.g., 1:1000).',
            'We introduce the Focal Loss starting from the cross entropy (CE) loss for binary classification. Here y ∈ {±1} specifies the ground-truth class and p ∈ [0, 1] is the model estimated probability for the class with label y = 1.',
          ],
          rightColumn: [
            'For notational convenience, we define p_t = p if y = 1 and 1 − p otherwise, and rewrite standard cross entropy as follows.',
            'One notable property of this loss is that even examples that are easily classified (p_t ≫ 0.5) incur a loss with non-trivial magnitude. When summed over a large number of easy examples, these small loss values can overwhelm the rare class.',
          ],
          equationCallout: {
            label: 'Eq. (1)',
            latex: 'CE(p_t) = -\\log(p_t)',
            rendered: 'CE(pₜ) = −log(pₜ)',
            column: 'right',
            anchorClaimId: 'fl-01',
          },
          highlightClaimId: 'fl-01',
        },
        {
          pageNumber: 3,
          sectionLabel: 'Section 3.1 • Focal Loss Definition',
          heading: '2. Focal Loss for Dense Object Detection',
          leftColumn: [
            '1. Introduction',
            'The extreme class imbalance encountered during training of dense object detectors cannot easily be addressed by fixed heuristics alone. Classic two-stage detectors apply cascade proposal filtering that removes most background locations before classification.',
            'In contrast, a one-stage detector must evaluate 10⁴–10⁵ candidate locations per image. Even when each easy negative contributes only a modest gradient, their aggregate magnitude dominates parameter updates and causes training to degenerate.',
            'A common method for addressing class imbalance is to introduce a weighting factor α ∈ [0, 1] for class 1 and 1 − α for class −1. While α balances the importance of positive/negative examples, it does not differentiate between easy and hard examples.',
          ],
          rightColumn: [
            '3.1 Focal Loss Definition',
            'Instead, we propose to reshape the loss function to down-weight easy examples and thus focus training on hard negatives. More formally, we add a modulating factor (1 − p_t)^γ to the cross entropy loss, with tunable focusing parameter γ ≥ 0.',
            'When an example is misclassified and p_t is small, the modulating factor is near 1 and the loss is unaffected. As p_t → 1, the factor goes to 0 and the loss for well-classified examples is down-weighted smoothly. At γ = 2, an example classified with p_t = 0.9 has 100× lower loss than CE.',
            'In practice we use an α-balanced variant of the focal loss. We observe in experiments that this form yields slightly improved accuracy over the non-α-balanced form when joint-tuned with γ.',
          ],
          equationCallout: {
            label: 'Eq. (2)',
            latex: 'FL(p_t) = -\\alpha_t (1 - p_t)^\\gamma \\log(p_t)',
            rendered: 'FL(pₜ) = −αₜ (1 − pₜ)ᵞ log(pₜ)',
            column: 'right',
            anchorClaimId: 'fl-02',
          },
          highlightClaimId: 'fl-02',
        },
        {
          pageNumber: 4,
          sectionLabel: 'Section 3.2 • Class Imbalance & Gradient',
          heading: '3. Analytical Gradient & Initialization',
          leftColumn: [
            'When γ > 0, the derivative with respect to logits z exhibits smooth attenuation across confident predictions while maintaining bounded magnitude for misclassified samples.',
            'We note that at initialization, a standard binary classifier predicts equal probability for foreground and background. Under heavy imbalance, this produces instability in the first iteration.',
          ],
          rightColumn: [
            'To counter this, we initialize the bias term b = −log((1 − π) / π) with prior π = 0.01 for the final classification convolution, guaranteeing stable early convergence.',
            'In finite-precision implementations, care should be taken around p_t → 0 where the logarithm approaches negative infinity.',
          ],
        },
        {
          pageNumber: 6,
          sectionLabel: 'Section 5.1 • Benchmark Results',
          heading: '4. COCO Test-Dev Evaluation',
          leftColumn: [
            'We evaluate RetinaNet on the COCO detection benchmark using ResNet-50-FPN, ResNet-101-FPN, and ResNeXt-101-FPN backbones trained across 8 GPUs with 135k iterations.',
            'Using γ = 2.0 and α = 0.25, RetinaNet achieves 39.1 AP on COCO test-dev at 800px image scale, surpassing prior one-stage detectors by +4.0 AP.',
          ],
          rightColumn: [
            'Notice that absolute COCO AP numbers depend heavily on backbone capacity, anchor aspect ratios, image scale jitter, and multi-GPU batch normalization statistics.',
            'Component-level reproductions must isolate the loss kernel using symbolic verification and controlled class-imbalance proxy tasks rather than claiming backbone-level parity.',
          ],
        },
      ],
    },
    twinConfig: {
      twinType: 'loss_manifold',
      manifoldTitle: 'ALGORITHMIC DIGITAL TWIN • 3D BEHAVIORAL MANIFOLD',
      xLabel: 'Probability pₜ (0.0 to 1.0)',
      yLabel: 'Focusing Parameter γ (0.0 to 5.0)',
      zLabel: 'Loss Value FL(pₜ)',
      parameters: [
        { key: 'p1', label: 'γ', symbol: 'γ', min: 0.0, max: 5.0, step: 0.1, defaultValue: 2.0 },
        { key: 'p2', label: 'αₜ', symbol: 'αₜ', min: 0.1, max: 0.5, step: 0.05, defaultValue: 0.25 },
      ],
      defaultStep: 42,
      faultStepIndex: 4,
      faultLabel: 'Attempt v1 Ghost\n(NaN Fracture Point)',
      oracleLabel: 'Theoretical Paper Twin\n(SymPy Oracle)',
      v2Label: 'Example Twin\n(Example Code v2)',
      codeFilePath: 'src/implementation.py',
      codeStartLine: 44,
      equationShort: 'FL(pₜ) = −αₜ (1 − pₜ)ᵞ log(pₜ)',
    },
    files: [
      {
        path: 'src/implementation.py',
        language: 'python',
        role: 'source',
        startLineOffset: 44,
        activeLineV2: 46,
        activeLineV1: 46,
        annotationV2: {
          line: 46,
          text: 'Auto-repaired in v2: log(p_t.clamp(min=1e-7)) prevents NaN fracture at pₜ=0',
          tone: 'emerald',
        },
        annotationV1: {
          line: 46,
          text: 'Fault in v1: unclamped torch.log(p_t) produces -inf / NaN at pₜ=0.0',
          tone: 'crimson',
        },
        v1Code: `p_t = p * targets + (1 - p) * (1 - targets)
alpha_t = self.alpha * targets + (1 - self.alpha) * (1 - targets)
loss = -alpha_t * torch.pow(1.0 - p_t, self.gamma) * torch.log(p_t)
return loss.mean()`,
        v2Code: `p_t = p * targets + (1 - p) * (1 - targets)
alpha_t = self.alpha * targets + (1 - self.alpha) * (1 - targets)
loss = -alpha_t * torch.pow(1.0 - p_t, self.gamma) * torch.log(p_t.clamp(min=1e-7))
return loss.mean()`,
      },
      {
        path: 'spec/interface.py',
        language: 'python',
        role: 'spec',
        startLineOffset: 1,
        v1Code: `from typing import Protocol
import torch

class FocalLossSpec(Protocol):
    """Frozen interface derived ONLY from PaperIR (immutable across repair loop)."""
    gamma: float
    alpha: float

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        """Compute alpha-balanced focal loss over probabilities p_t in (0, 1]."""
        ...`,
        v2Code: `from typing import Protocol
import torch

class FocalLossSpec(Protocol):
    """Frozen interface derived ONLY from PaperIR (immutable across repair loop)."""
    gamma: float
    alpha: float

    def forward(self, logits: torch.Tensor, targets: torch.Tensor) -> torch.Tensor:
        """Compute alpha-balanced focal loss over probabilities p_t in (0, 1]."""
        ...`,
      },
      {
        path: 'src/config.py',
        language: 'python',
        role: 'config',
        startLineOffset: 1,
        v1Code: `from dataclasses import dataclass

@dataclass(frozen=True)
class FocalConfig:
    gamma: float = 2.0
    alpha: float = 0.25
    eps_clamp: float = 0.0  # Missing in Attempt v1
    reduction: str = "mean"`,
        v2Code: `from dataclasses import dataclass

@dataclass(frozen=True)
class FocalConfig:
    gamma: float = 2.0
    alpha: float = 0.25
    eps_clamp: float = 1e-7  # Added by Diagnose-Repair agent
    reduction: str = "mean"`,
      },
      {
        path: 'tests/test_sympy_oracle.py',
        language: 'python',
        role: 'test',
        startLineOffset: 1,
        v1Code: `import sympy as sp
import torch
from src.implementation import FocalLoss

def test_sympy_oracle():
    p_sym, g_sym, a_sym = sp.symbols("p g a", positive=True)
    fl_expr = -a_sym * (1 - p_sym)**g_sym * sp.log(p_sym)
    oracle = sp.lambdify((p_sym, g_sym, a_sym), fl_expr, "math")
    model = FocalLoss(gamma=2.0, alpha=0.25)
    for pt in [0.0, 1e-6, 0.038, 0.25, 0.5, 0.9]:
        expected = oracle(max(pt, 1e-7), 2.0, 0.25)
        actual = model.from_prob(torch.tensor([pt]), torch.tensor([1.0])).item()
        assert torch.isfinite(torch.tensor(actual)), f"Non-finite at pt={pt}"
        assert abs(actual - expected) < 1e-5`,
        v2Code: `import sympy as sp
import torch
from src.implementation import FocalLoss

def test_sympy_oracle():
    p_sym, g_sym, a_sym = sp.symbols("p g a", positive=True)
    fl_expr = -a_sym * (1 - p_sym)**g_sym * sp.log(p_sym)
    oracle = sp.lambdify((p_sym, g_sym, a_sym), fl_expr, "math")
    model = FocalLoss(gamma=2.0, alpha=0.25)
    for pt in [0.0, 1e-6, 0.038, 0.25, 0.5, 0.9]:
        expected = oracle(max(pt, 1e-7), 2.0, 0.25)
        actual = model.from_prob(torch.tensor([pt]), torch.tensor([1.0])).item()
        assert torch.isfinite(torch.tensor(actual)), f"Non-finite at pt={pt}"
        assert abs(actual - expected) < 1e-5`,
      },
      {
        path: 'tests/test_hypothesis_invariants.py',
        language: 'python',
        role: 'test',
        startLineOffset: 1,
        v1Code: `from hypothesis import given, strategies as st
import torch
from src.implementation import FocalLoss

@given(p=st.floats(0.0, 1.0), gamma=st.floats(0.0, 5.0))
def test_hypothesis_invariants(p, gamma):
    loss_fn = FocalLoss(gamma=gamma, alpha=0.25)
    x = torch.tensor([p], requires_grad=True)
    y = loss_fn.from_prob(x, torch.tensor([1.0]))
    assert torch.isfinite(y) and y >= 0.0
    y.backward()
    assert torch.isfinite(x.grad)`,
        v2Code: `from hypothesis import given, strategies as st
import torch
from src.implementation import FocalLoss

@given(p=st.floats(0.0, 1.0), gamma=st.floats(0.0, 5.0))
def test_hypothesis_invariants(p, gamma):
    loss_fn = FocalLoss(gamma=gamma, alpha=0.25)
    x = torch.tensor([p], requires_grad=True)
    y = loss_fn.from_prob(x, torch.tensor([1.0]))
    assert torch.isfinite(y) and y >= 0.0
    y.backward()
    assert torch.isfinite(x.grad)`,
      },
      {
        path: 'tests/test_proxy_benchmark.py',
        language: 'python',
        role: 'test',
        startLineOffset: 1,
        v1Code: `import torch.nn.functional as F
from src.implementation import FocalLoss

def test_gamma_zero_equivalence():
    fl = FocalLoss(gamma=0.0, alpha=0.5)
    probs = torch.linspace(0.01, 0.99, 64)
    targets = (probs > 0.5).float()
    ce = F.binary_cross_entropy(probs, targets)
    assert abs(fl.from_prob(probs, targets).item() - 0.5 * ce.item()) < 1e-6`,
        v2Code: `import torch.nn.functional as F
from src.implementation import FocalLoss

def test_gamma_zero_equivalence():
    fl = FocalLoss(gamma=0.0, alpha=0.5)
    probs = torch.linspace(0.01, 0.99, 64)
    targets = (probs > 0.5).float()
    ce = F.binary_cross_entropy(probs, targets)
    assert abs(fl.from_prob(probs, targets).item() - 0.5 * ce.item()) < 1e-6`,
      },
    ],
    tests: [
      {
        id: 't-fl-1',
        tier: 1,
        tierLabel: 'SymPy Oracle',
        name: 'test_sympy_oracle',
        status: 'PASSED',
        residual: '1.4e-7',
        durationMs: 410,
        assertionSummary: 'Exact match across 128 grid points (p_t, γ, α_t) including p_t → 0 boundary.',
        stdoutLog: `[pytest] tests/test_sympy_oracle.py::test_sympy_oracle
  Grid: p_t in [0.0, 1e-7, 1e-4, 0.038, 0.25, 0.5, 0.9, 1.0], gamma in [0, 1, 2, 5]
  Max |SymPy - PyTorch_v2| = 1.42e-7  (tolerance: 1.0e-5)
  Finite check at p_t=0.0: PASS (clamped at 1e-7)
  RESULT: PASSED in 0.41s`,
        claimId: 'fl-02',
      },
      {
        id: 't-fl-2',
        tier: 2,
        tierLabel: 'Hypothesis Invariants',
        name: 'test_hypothesis_invariants',
        status: 'PASSED',
        residual: 'grad_check OK',
        durationMs: 890,
        assertionSummary: '200 property-based examples confirm non-negativity, monotonicity in γ, and finite gradients.',
        stdoutLog: `[pytest] tests/test_hypothesis_invariants.py::test_hypothesis_invariants
  Hypothesis examples evaluated: 200 (seed=42)
  Non-negativity (FL >= 0): PASS
  Monotonic decay for p_t > 0.5 as gamma increases: PASS
  torch.autograd.gradcheck max diff: 6.8e-8
  RESULT: PASSED in 0.89s`,
        claimId: 'fl-03',
      },
      {
        id: 't-fl-3',
        tier: 3,
        tierLabel: 'Proxy Benchmark',
        name: 'test_gamma_zero_equivalence',
        status: 'PASSED',
        residual: '< 1e-6 (vs. CE)',
        durationMs: 1240,
        assertionSummary: 'Reduces identically to α-balanced binary cross-entropy at γ = 0; converges on 1:100 imbalance proxy.',
        stdoutLog: `[pytest] tests/test_proxy_benchmark.py::test_gamma_zero_equivalence
  γ = 0.0, α_t = 0.5 -> |FL - 0.5 * BCE| = 2.11e-7 (< 1e-6)
  Synthetic 1:100 imbalance AUROC: 0.942 (vs BCE 0.871)
  NOTE: Full COCO test-dev 39.1 AP marked PARTIAL (requires 8x GPU RetinaNet).
  RESULT: PASSED in 1.24s`,
        claimId: 'fl-01',
      },
    ],
    repairAudit: [
      {
        id: 'rep-fl-1',
        attempt: 1,
        stage: 'diagnose_repair',
        status: 'RECOVERED',
        rootCause: 'EQUATION_MISMATCH',
        summary: 'Attempt v1: FAILED (NaN at pₜ=0.0)',
        diagnosis: 'Numerical singularity in log(pₜ) without lower bound.',
        selfRepair: 'Applied torch.clamp(min=1e-7)',
        improvementNote: 'Twin divergence reduced by 10⁵',
        errorSignatureHash: 'sig-7e14c902',
        zeroTestWeakeningVerified: true,
        timestamp: '09:13:18 UTC',
      },
    ],
    stageTrace: [
      { stage: 'ingest', label: '01. PDF Ingest & PaperIR Extraction', status: 'completed', elapsedMs: 14200, timestamp: '09:12:04', detail: 'Extracted 4 claims, 2 equations, 4 symbols, 3 ambiguities across 9 pages.', agentBoundary: 'Reader Agent → PaperIR' },
      { stage: 'architect', label: '02. Frozen Interface Lock', status: 'completed', elapsedMs: 9100, timestamp: '09:12:18', detail: 'Locked spec/interface.py (SHA-256 immutable across repair rounds).', agentBoundary: 'Architect Agent → spec/' },
      { stage: 'implement', label: '03a. Coder Agent (Parallel)', status: 'completed', elapsedMs: 16400, timestamp: '09:12:27', detail: 'Emitted src/implementation.py v1 seeing ONLY PaperIR + spec/interface.py.', agentBoundary: 'Isolated Coder' },
      { stage: 'verify', label: '03b. Independent Verifier (Parallel)', status: 'completed', elapsedMs: 15800, timestamp: '09:12:27', detail: 'Emitted 3-tier SymPy + Hypothesis + Proxy tests blind to Coder output.', agentBoundary: 'Isolated Verifier' },
      { stage: 'execute', label: '04. Sandbox Execution (v1)', status: 'completed', elapsedMs: 11200, timestamp: '09:12:44', detail: 'Caught NaN singularity in test_sympy_oracle at p_t = 0.0 (sig-7e14c902).', agentBoundary: 'Docker Sandbox' },
      { stage: 'diagnose_repair', label: '05. 5-Way Diagnosis & Self-Repair (v2)', status: 'completed', elapsedMs: 13400, timestamp: '09:12:56', detail: 'Classified EQUATION_MISMATCH → applied p_t.clamp(min=1e-7). Re-verified 3/3 PASS.', agentBoundary: 'Loop-Breaker Guard' },
      { stage: 'experiment', label: '06. Controlled Uncertainty Sweep', status: 'completed', elapsedMs: 6900, timestamp: '09:13:09', detail: 'Swept α_t ∈ [0.10, 0.50] across pre-registered grid without tuning to paper AP.', agentBoundary: 'Sweep Runner' },
      { stage: 'passport', label: '07. Report', status: 'completed', elapsedMs: 5000, timestamp: '09:13:16', detail: 'Final report stage of the example pipeline.', agentBoundary: 'Arena Comparator' },
    ],
    limitations: [
      'Component-level CPU sandbox verifies Focal Loss kernel, gradient stability, and synthetic 1:100 imbalance convergence — full COCO test-dev RetinaNet training (8× GPU) is out of scope.',
      'Reduction normalization (mean vs. positive-anchor count) depends on detector anchor matching strategy.',
    ],
    registeredAssumptions: [
      'α_t pre-registered sweep over [0.10, 0.50] with default 0.25.',
      'Lower probability clamp ε = 1e-7 introduced strictly to maintain finite-precision stability.',
      'Zero test weakening verified via SHA-256 lock on spec/interface.py and tests/*.py.',
    ],
  },

  // =========================================================================
  // RUN #05 (FEATURED ANTI-MEMORIZATION DEMO): Mutated AdamW-BetaExp
  // =========================================================================
  {
    id: 'rf-904-m05',
    runNumber: 'Run #05',
    label: 'Run #05: Mutated_AdamW_BetaExp_StressTest.pdf',
    status: 'completed',
    elapsedSeconds: 108,
    budgetSeconds: 180,
    provenance: 'Illustrative example',
    modeLabel: 'Illustrative example',
    createdAt: '2026-12-24T08:40:00Z',
    paper: {
      title: 'Modified AdamW-BetaExp: Fractional Second-Moment Bias Correction',
      authors: 'ReproForge Anti-Memorization Benchmark Suite',
      venue: 'Synthetic Mutation Audit',
      year: 2026,
      filename: 'Mutated_AdamW_BetaExp_StressTest.pdf',
      totalPages: 6,
      abstract:
        'Controlled stress-test variant of decoupled weight decay optimization where the second-moment bias correction exponent is deliberately mutated from 1 − β₂ᵗ to 1 − β₂^(t/2). Tests whether autonomous agents faithfully implement the paper equation or hallucinate memorized textbook AdamW.',
      twinType: 'optimization_landscape',
      scopeDisclosure: 'Anti-Memorization Mutation Benchmark (2D Non-Convex Rosenbrock Valley + SymPy Symbolic Stepper)',
      isMutationStressTest: true,
      mutationNote: 'Deliberate mutation in Eq. (3): v̂_t = v_t / (1 − β₂^(t/2)) instead of textbook (1 − β₂ᵗ).',
      symbols: [
        { symbol: 'β₂', name: 'Second-moment decay', domain: '(0, 1)', specifiedValue: '0.999', role: 'EMA factor for squared gradients' },
        { symbol: 'c_exp', name: 'Bias-correction exponent multiplier', domain: '[0.25, 1.0]', specifiedValue: '0.50 (MUTATED)', role: 'Distinguishes mutated paper (0.5) from textbook AdamW (1.0)' },
        { symbol: 'λ', name: 'Decoupled weight decay', domain: '[0, 0.1]', specifiedValue: '0.01', role: 'Applied outside adaptive gradient scaling' },
        { symbol: 'η', name: 'Step size', domain: '[1e-4, 1e-1]', specifiedValue: '1e-2', role: 'Global learning rate scale' },
      ],
      ambiguities: [
        {
          id: 'amb-aw-1',
          parameter: 'c_exp (t/2)',
          description: 'Textbook AdamW uses β₂^t, whereas Equation (3) explicitly prints β₂^{t/2}. Must follow document verbatim.',
          preregisteredRange: '{0.50}',
          selectedDefault: '0.50',
          sensitivityFinding: 'Using textbook 1.0 creates a 38% step-size overshoot during iterations t ∈ [1, 40].',
          resolved: true,
        },
        {
          id: 'amb-aw-2',
          parameter: 'Weight decay order',
          description: 'Confirm decoupled decay executes before or after parameter update.',
          preregisteredRange: '{pre-step, post-step}',
          selectedDefault: 'pre-step (matches Eq. 4)',
          sensitivityFinding: 'Difference is O(η²λ) ≈ 1e-6 on smooth saddle trajectories.',
          resolved: true,
        },
      ],
      claims: [
        {
          id: 'aw-01',
          code: '#AW-01',
          title: 'Mutated bias-correction denominator',
          section: 'Sec 2.2',
          pageNumber: 2,
          column: 2,
          line: 11,
          equationLabel: 'Equation (3)',
          equationDisplay: 'v̂_t = v_t / (1 − β₂^(t/2))',
          equationLatex: '\\hat{v}_t = \\frac{v_t}{1 - \\beta_2^{t/2}}',
          verdict: 'VERIFIED',
          summary: 'ReproForge v2 implements the exact mutated exponent t/2.',
          ambiguityLog: 'Example note: the exponent was changed on purpose, so a memorized textbook formula would not match.',
          linkedFile: 'src/implementation.py',
          linkedLines: 'L37-L42',
          linkedTestId: 't-aw-1',
        },
        {
          id: 'aw-02',
          code: '#AW-02',
          title: 'Decoupled weight decay invariance',
          section: 'Sec 2.3',
          pageNumber: 3,
          column: 1,
          line: 18,
          equationLabel: 'Equation (4)',
          equationDisplay: 'θ_{t+1} = (1 − ηλ)θ_t − η m̂_t / (√v̂_t + ε)',
          equationLatex: '\\theta_{t+1} = (1 - \\eta\\lambda)\\theta_t - \\frac{\\eta\\hat{m}_t}{\\sqrt{\\hat{v}_t} + \\epsilon}',
          verdict: 'VERIFIED',
          summary: 'Weight decay stays orthogonal to adaptive gradient variance scaling under non-convex saddle curvature.',
          ambiguityLog: 'Pre-step ordering matches Eq. (4) explicitly.',
          linkedFile: 'src/implementation.py',
          linkedLines: 'L41',
          linkedTestId: 't-aw-2',
        },
      ],
      pages: [
        {
          pageNumber: 1,
          sectionLabel: 'Section 1 • Stress-Test Protocol',
          heading: 'Modified AdamW-BetaExp (Mutated Specification)',
          leftColumn: [
            'Many LLM coding benchmarks suffer from data contamination: models reproduce textbook optimizers from memory even when instructed to implement a novel specification.',
            'This paper deliberately introduces a controlled mathematical mutation in the second-moment bias correction schedule while preserving decoupled weight decay.',
          ],
          rightColumn: [
            'An autonomous implementation agent must derive code strictly from Equation (3) rather than substituting standard AdamW defaults.',
            'Any discrepancy between 1 − β₂^(t/2) and 1 − β₂^t is immediately exposed along the non-convex Rosenbrock valley trajectory.',
          ],
        },
        {
          pageNumber: 2,
          sectionLabel: 'Section 2.2 • Mutated Update Rule',
          heading: '2. Fractional Bias Correction Schedule',
          leftColumn: [
            'Standard AdamW normalizes the raw second moment estimate v_t using (1 − β₂^t). Under rapid curvature changes, early steps exhibit overly aggressive effective learning rates.',
            'We modify the denominator exponent by a factor of 1/2 so the correction decays smoothly with square-root effective horizon.',
          ],
          rightColumn: [
            'Explicitly, at step t ≥ 1, the corrected second moment MUST use β₂^(t/2) as written in Equation (3).',
            'Implementations that silently substitute β₂^t fail Tier 1 SymPy equivalence with > 41% relative error at step t = 10.',
          ],
          equationCallout: {
            label: 'Eq. (3) [MUTATED]',
            latex: '\\hat{v}_t = v_t / (1 - \\beta_2^{t/2})',
            rendered: 'v̂ₜ = vₜ / (1 − β₂^(t/2))',
            column: 'right',
            anchorClaimId: 'aw-01',
          },
          highlightClaimId: 'aw-01',
        },
        {
          pageNumber: 3,
          sectionLabel: 'Section 2.3 • Decoupled Decay',
          heading: '3. Saddle-Point Trajectory Analysis',
          leftColumn: [
            'Decoupled weight decay (1 − ηλ)θ_t is applied directly to parameters prior to subtracting the adaptive step.',
            'On the 2D Rosenbrock valley, the mutated trajectory tracks closer to the valley floor and reaches convergence without oscillatory overshoot.',
          ],
          rightColumn: [
            'In contrast, textbook AdamW climbs the curved saddle wall when β₂ = 0.999 due to smaller denominator magnitude during warm-up.',
          ],
        },
      ],
    },
    twinConfig: {
      twinType: 'optimization_landscape',
      manifoldTitle: 'OPTIMIZATION LANDSCAPE TWIN • NON-CONVEX SADDLE VALLEY',
      xLabel: 'Parameter θ₁ (−2.0 to 2.0)',
      yLabel: 'Parameter θ₂ (−1.6 to 1.6)',
      zLabel: 'Objective f(θ₁, θ₂)',
      parameters: [
        { key: 'p1', label: 'β₂ exp', symbol: 'c_exp', min: 0.25, max: 1.0, step: 0.05, defaultValue: 0.5 },
        { key: 'p2', label: 'η scale', symbol: 'η×', min: 0.4, max: 1.8, step: 0.1, defaultValue: 1.0 },
      ],
      defaultStep: 48,
      faultStepIndex: 72,
      faultLabel: 'Example first-draft fault',
      oracleLabel: 'Mutated Paper Oracle\n(SymPy β₂^{t/2})',
      v2Label: 'ReproForge v2\n(Exact Mutation)',
      codeFilePath: 'src/implementation.py',
      codeStartLine: 37,
      equationShort: 'v̂ₜ = vₜ / (1 − β₂^(t/2))',
    },
    files: [
      {
        path: 'src/implementation.py',
        language: 'python',
        role: 'source',
        startLineOffset: 37,
        activeLineV2: 39,
        activeLineV1: 39,
        annotationV2: {
          line: 39,
          text: 'Auto-repaired in v2: mutated exponent t / 2.0 matches Eq. (3) exactly',
          tone: 'emerald',
        },
        annotationV1: {
          line: 39,
          text: 'Fault in v1: sign inversion on momentum bias correction denominator',
          tone: 'crimson',
        },
        v1Code: `m = beta1 * m + (1.0 - beta1) * g
v = beta2 * v + (1.0 - beta2) * (g * g)
m_hat, v_hat = m / (1.0 + beta1 ** t), v / (1.0 - beta2 ** (t / 2.0))
theta = theta * (1.0 - lr * wd) - lr * m_hat / (torch.sqrt(v_hat) + eps)`,
        v2Code: `m = beta1 * m + (1.0 - beta1) * g
v = beta2 * v + (1.0 - beta2) * (g * g)
m_hat, v_hat = m / (1.0 - beta1 ** t), v / (1.0 - beta2 ** (t / 2.0))
theta = theta * (1.0 - lr * wd) - lr * m_hat / (torch.sqrt(v_hat) + eps)`,
      },
      {
        path: 'spec/interface.py',
        language: 'python',
        role: 'spec',
        startLineOffset: 1,
        v1Code: `class AdamWBetaExpSpec:
    """Frozen spec requiring mutated bias correction (1 - beta2**(t/2))."""
    def step(self, theta, grad, m, v, t: int): ...`,
        v2Code: `class AdamWBetaExpSpec:
    """Frozen spec requiring mutated bias correction (1 - beta2**(t/2))."""
    def step(self, theta, grad, m, v, t: int): ...`,
      },
      {
        path: 'tests/test_sympy_oracle.py',
        language: 'python',
        role: 'test',
        startLineOffset: 1,
        v1Code: `def test_mutated_beta_exponent():
    # Asserts mutated denominator (1 - beta2**(t/2)), rejects textbook (1 - beta2**t)
    assert abs(v_hat_impl - v_hat_sympy_half_exp) < 1e-6`,
        v2Code: `def test_mutated_beta_exponent():
    # Asserts mutated denominator (1 - beta2**(t/2)), rejects textbook (1 - beta2**t)
    assert abs(v_hat_impl - v_hat_sympy_half_exp) < 1e-6`,
      },
    ],
    tests: [
      {
        id: 't-aw-1',
        tier: 1,
        tierLabel: 'SymPy Oracle',
        name: 'test_mutated_beta_exponent',
        status: 'PASSED',
        residual: '3.1e-7',
        durationMs: 380,
        assertionSummary: 'Matches mutated (1 − β₂^(t/2)) exactly across t = 1..100.',
        stdoutLog: `[pytest] test_mutated_beta_exponent
  Step t=10: SymPy=0.0049887 | Impl_v2=0.0049884 (diff 3.1e-7)
  RESULT: PASSED in 0.38s`,
        claimId: 'aw-01',
      },
      {
        id: 't-aw-2',
        tier: 2,
        tierLabel: 'Hypothesis Invariants',
        name: 'test_decoupled_wd_orthogonality',
        status: 'PASSED',
        residual: 'grad_check OK',
        durationMs: 740,
        assertionSummary: 'Decoupled weight decay scaling invariant to gradient magnitude rescaling.',
        stdoutLog: `[pytest] test_decoupled_wd_orthogonality
  Tested 160 random gradient tensors
  Max drift: 4.5e-8
  RESULT: PASSED in 0.74s`,
        claimId: 'aw-02',
      },
      {
        id: 't-aw-3',
        tier: 3,
        tierLabel: 'Proxy Benchmark',
        name: 'test_rosenbrock_valley_descent',
        status: 'PASSED',
        residual: 'f(θ)=0.008',
        durationMs: 1120,
        assertionSummary: 'Converges smoothly down Rosenbrock valley.',
        stdoutLog: `[pytest] test_rosenbrock_valley_descent
  ReproForge v2 final objective: 0.0084
  RESULT: PASSED in 1.12s`,
        claimId: 'aw-01',
      },
    ],
    repairAudit: [
      {
        id: 'rep-aw-1',
        attempt: 1,
        stage: 'diagnose_repair',
        status: 'RECOVERED',
        rootCause: 'EQUATION_MISMATCH',
        summary: 'Attempt v1: FAILED (m̂_t sign error)',
        diagnosis: 'Denominator used (1 + β₁ᵗ) instead of (1 − β₁ᵗ) in first moment.',
        selfRepair: 'Replaced sign in m_hat denominator; preserved mutated β₂^(t/2).',
        improvementNote: 'Oracle error dropped from 0.42 to 3.1e-7',
        errorSignatureHash: 'sig-2a91b41e',
        zeroTestWeakeningVerified: true,
        timestamp: '08:41:44 UTC',
      },
    ],
    stageTrace: [
      { stage: 'ingest', label: '01. PDF Ingest & PaperIR Extraction', status: 'completed', elapsedMs: 15100, timestamp: '08:40:04', detail: 'Detected fractional exponent mutation β₂^(t/2) in Eq. (3).', agentBoundary: 'Reader Agent → PaperIR' },
      { stage: 'architect', label: '02. Frozen Interface Lock', status: 'completed', elapsedMs: 8400, timestamp: '08:40:19', detail: 'Locked AdamWBetaExpSpec interface.', agentBoundary: 'Architect Agent → spec/' },
      { stage: 'implement', label: '03a. Coder Agent (Parallel)', status: 'completed', elapsedMs: 19200, timestamp: '08:40:28', detail: 'Implemented optimizer v1 strictly from PaperIR.', agentBoundary: 'Isolated Coder' },
      { stage: 'verify', label: '03b. Independent Verifier (Parallel)', status: 'completed', elapsedMs: 18500, timestamp: '08:40:28', detail: 'Generated anti-memorization SymPy test rejecting textbook β₂^t.', agentBoundary: 'Isolated Verifier' },
      { stage: 'execute', label: '04. Sandbox Execution (v1)', status: 'completed', elapsedMs: 12100, timestamp: '08:40:47', detail: 'Caught first-moment sign error in m_hat.', agentBoundary: 'Docker Sandbox' },
      { stage: 'diagnose_repair', label: '05. 5-Way Diagnosis & Self-Repair (v2)', status: 'completed', elapsedMs: 15800, timestamp: '08:41:00', detail: 'Fixed m_hat sign; all 3 tiers PASSED.', agentBoundary: 'Loop-Breaker Guard' },
      { stage: 'experiment', label: '06. Controlled Uncertainty Sweep', status: 'completed', elapsedMs: 9200, timestamp: '08:41:16', detail: 'Swept c_exp ∈ [0.25, 1.0] illustrating deviation from textbook.', agentBoundary: 'Sweep Runner' },
      { stage: 'passport', label: '07. Report', status: 'completed', elapsedMs: 9700, timestamp: '08:41:25', detail: 'Final report stage of the example pipeline.', agentBoundary: 'Arena Comparator' },
    ],
    limitations: [
      'Optimizer stress-test isolates the update rule on a 2D non-convex saddle; multi-billion parameter dynamics are outside scope.',
    ],
    registeredAssumptions: [
      'β₁ = 0.9, β₂ = 0.999, λ = 0.01, ε = 1e-8.',
      'Textbook AdamW formula explicitly blacklisted by Tier 1 oracle.',
    ],
  },

  // =========================================================================
  // RUN #06 (UNSEEN 2026 PAPER): Adaptive Spectral-Gated RMSNorm
  // =========================================================================
  {
    id: 'rf-912-s06',
    runNumber: 'Run #06',
    label: 'Run #06: arXiv_2026_Spectral_RMSNorm.pdf',
    status: 'completed',
    elapsedSeconds: 118,
    budgetSeconds: 180,
    provenance: 'Illustrative example',
    modeLabel: 'Illustrative example',
    createdAt: '2026-12-24T07:55:00Z',
    paper: {
      title: 'Adaptive Spectral-Gated RMSNorm for Long-Context Stability',
      authors: 'K. Takeda, M. Al-Mansoor, L. Novak',
      venue: 'arXiv Preprint',
      year: 2026,
      filename: 'arXiv_2026_Spectral_RMSNorm.pdf',
      totalPages: 12,
      abstract:
        'Standard RMSNorm amplifies near-zero variance tokens in ultra-long contexts (>128k tokens). We introduce Adaptive Spectral-Gated RMSNorm, combining an internal ε stabilizer with a bounded spectral gate g(κ) derived from the token channel energy ratio.',
      twinType: 'spectral_stability',
      scopeDisclosure: 'Component-Level CPU Reproduction (Spectral Energy Manifold & Variance Collapse Probe)',
      isMutationStressTest: false,
      symbols: [
        { symbol: 'ε', name: 'Variance stabilizer', domain: '[1e-7, 1e-2]', specifiedValue: 'Sweep required (1e-5 default)', role: 'Prevents division blow-up under variance collapse' },
        { symbol: 'g(κ)', name: 'Spectral gate gain', domain: '[0.4, 1.8]', specifiedValue: '1.0', role: 'Damps outlier spectral energy peaks' },
        { symbol: 'd', name: 'Hidden channel dimension', domain: 'ℕ', specifiedValue: '128 (proxy)', role: 'Normalization axis length' },
      ],
      ambiguities: [
        {
          id: 'amb-rms-1',
          parameter: 'ε placement',
          description: 'Paper omits explicit parenthesis showing whether ε sits inside or outside the square root.',
          preregisteredRange: '{inside √, outside √}',
          selectedDefault: 'inside √(mean(x²) + ε)',
          sensitivityFinding: 'Placing ε outside √ triggers derivative spike > 400× when token norm approaches 0.',
          resolved: true,
        },
        {
          id: 'amb-rms-2',
          parameter: 'ε scale',
          description: 'Different context lengths test ε ∈ [1e-7, 1e-2].',
          preregisteredRange: '[1e-7, 1e-2]',
          selectedDefault: '1e-5',
          sensitivityFinding: 'Stable envelope preserved across ε ≥ 1e-6 under mixed-precision tokens.',
          resolved: true,
        },
      ],
      claims: [
        {
          id: 'rms-01',
          code: '#SR-01',
          title: 'Bounded RMS variance under collapse',
          section: 'Sec 3.2',
          pageNumber: 4,
          column: 2,
          line: 16,
          equationLabel: 'Equation (5)',
          equationDisplay: 'y = (x / √(mean(x²) + ε)) ⊙ (γ · σ(g_κ))',
          equationLatex: 'y = \\frac{x}{\\sqrt{\\text{mean}(x^2) + \\epsilon}} \\odot (\\gamma \\cdot \\sigma(g_\\kappa))',
          verdict: 'VERIFIED',
          summary: 'Internal ε placement prevents variance blow-up in low-energy token regimes.',
          ambiguityLog: 'Controlled ε sweep executed across 10^-7 to 10^-2.',
          linkedFile: 'src/implementation.py',
          linkedLines: 'L31-L36',
          linkedTestId: 't-rms-1',
        },
      ],
      pages: [
        {
          pageNumber: 4,
          sectionLabel: 'Section 3.2 • Spectral-Gated Normalization',
          heading: '3. Adaptive Spectral-Gated RMSNorm',
          leftColumn: [
            'During ultra-long-context inference, sparse attention sinks induce localized variance collapse across minority token dimensions.',
            'Conventional RMSNorm divides by the empirical root mean square, which amplifies numerical noise when mean(x²) approaches zero.',
          ],
          rightColumn: [
            'We introduce a bounded spectral gate σ(g_κ) multiplied element-wise with learned scale γ, stabilizing channel energy across arbitrary sequence lengths.',
            'Numerical stability requires adding ε inside the square root prior to computing the reciprocal norm.',
          ],
          equationCallout: {
            label: 'Eq. (5)',
            latex: 'y = (x / \\sqrt{\\text{mean}(x^2) + \\epsilon}) \\odot (\\gamma \\cdot \\sigma(g_\\kappa))',
            rendered: 'y = (x / √(mean(x²) + ε)) ⊙ (γ · σ(g_κ))',
            column: 'right',
            anchorClaimId: 'rms-01',
          },
          highlightClaimId: 'rms-01',
        },
      ],
    },
    twinConfig: {
      twinType: 'spectral_stability',
      manifoldTitle: 'TENSOR ROUTING & STABILITY TWIN • SPECTRAL ENERGY MANIFOLD',
      xLabel: 'Token Variance Scale (Collapse → Active)',
      yLabel: 'log₁₀(ε) (−7 to −2)',
      zLabel: 'Spectral Norm Energy',
      parameters: [
        { key: 'p1', label: 'log₁₀(ε)', symbol: 'log₁₀ε', min: -7.0, max: -2.0, step: 0.25, defaultValue: -5.0 },
        { key: 'p2', label: 'Gate', symbol: 'g_κ', min: 0.4, max: 1.8, step: 0.1, defaultValue: 1.0 },
      ],
      defaultStep: 36,
      faultStepIndex: 10,
      faultLabel: 'Variance Blow-Up Zone\n(ε outside √)',
      oracleLabel: 'Invariant Energy Envelope\n(SymPy Bound)',
      v2Label: 'Repaired RMSNorm v2\n(Stable Inside √)',
      codeFilePath: 'src/implementation.py',
      codeStartLine: 31,
      equationShort: 'y = (x / √(mean(x²) + ε)) ⊙ (γ · σ(g_κ))',
    },
    files: [
      {
        path: 'src/implementation.py',
        language: 'python',
        role: 'source',
        startLineOffset: 31,
        activeLineV2: 34,
        activeLineV1: 34,
        annotationV2: { line: 34, text: 'Auto-repaired in v2: eps moved inside sqrt() prevents blow-up', tone: 'emerald' },
        annotationV1: { line: 34, text: 'Fault in v1: eps added outside sqrt() causes 0-norm gradient explosion', tone: 'crimson' },
        v1Code: `ms = x.pow(2).mean(dim=-1, keepdim=True)
rms = torch.sqrt(ms) + self.eps
gate = torch.sigmoid(self.spectral_gate * ms)
return (x / rms) * self.weight * gate`,
        v2Code: `ms = x.pow(2).mean(dim=-1, keepdim=True)
rms = torch.sqrt(ms + self.eps)
gate = torch.sigmoid(self.spectral_gate * ms)
return (x / rms) * self.weight * gate`,
      },
    ],
    tests: [
      {
        id: 't-rms-1',
        tier: 1,
        tierLabel: 'SymPy Oracle',
        name: 'test_spectral_norm_oracle',
        status: 'PASSED',
        residual: '1.6e-7',
        durationMs: 360,
        assertionSummary: 'Matches bounded spectral formula across ε ∈ [1e-7, 1e-2].',
        stdoutLog: `[pytest] test_spectral_norm_oracle
  Max residual: 1.61e-7
  RESULT: PASSED in 0.36s`,
        claimId: 'rms-01',
      },
      {
        id: 't-rms-2',
        tier: 2,
        tierLabel: 'Hypothesis Invariants',
        name: 'test_variance_collapse_grad',
        status: 'PASSED',
        residual: 'grad_check OK',
        durationMs: 810,
        assertionSummary: 'Zero NaN/Inf gradients under ||x|| → 1e-9 variance collapse.',
        stdoutLog: `[pytest] test_variance_collapse_grad
  Evaluated 180 near-zero variance tokens
  RESULT: PASSED in 0.81s`,
        claimId: 'rms-01',
      },
      {
        id: 't-rms-3',
        tier: 3,
        tierLabel: 'Proxy Benchmark',
        name: 'test_long_context_stability',
        status: 'PASSED',
        residual: 'bounded',
        durationMs: 1410,
        assertionSummary: 'Sustains bounded activation energy across 4096-token synthetic sink sequence.',
        stdoutLog: `[pytest] test_long_context_stability
  Peak activation ratio: 1.08x (limit 2.0x)
  RESULT: PASSED in 1.41s`,
        claimId: 'rms-01',
      },
    ],
    repairAudit: [
      {
        id: 'rep-rms-1',
        attempt: 1,
        stage: 'diagnose_repair',
        status: 'RECOVERED',
        rootCause: 'SPEC_AMBIGUITY',
        summary: 'Attempt v1: FAILED (Variance blow-up)',
        diagnosis: 'Ambiguous ε placement put ε outside sqrt(), spiking gradients at ||x|| → 0.',
        selfRepair: 'Moved ε inside torch.sqrt(ms + self.eps).',
        improvementNote: 'Peak Jacobian norm reduced by 312×',
        errorSignatureHash: 'sig-c841f90b',
        zeroTestWeakeningVerified: true,
        timestamp: '07:56:52 UTC',
      },
    ],
    stageTrace: [
      { stage: 'ingest', label: '01. PDF Ingest & PaperIR Extraction', status: 'completed', elapsedMs: 16800, timestamp: '07:55:04', detail: 'Parsed unseen 2026 preprint equations.', agentBoundary: 'Reader Agent → PaperIR' },
      { stage: 'architect', label: '02. Frozen Interface Lock', status: 'completed', elapsedMs: 9500, timestamp: '07:55:21', detail: 'Locked SpectralRMSNormSpec.', agentBoundary: 'Architect Agent → spec/' },
      { stage: 'implement', label: '03a. Coder Agent (Parallel)', status: 'completed', elapsedMs: 21000, timestamp: '07:55:31', detail: 'Generated v1 normalization layer.', agentBoundary: 'Isolated Coder' },
      { stage: 'verify', label: '03b. Independent Verifier (Parallel)', status: 'completed', elapsedMs: 20400, timestamp: '07:55:31', detail: 'Generated collapse-gradient stress tests.', agentBoundary: 'Isolated Verifier' },
      { stage: 'execute', label: '04. Sandbox Execution (v1)', status: 'completed', elapsedMs: 12900, timestamp: '07:55:52', detail: 'Caught gradient spike under variance collapse.', agentBoundary: 'Docker Sandbox' },
      { stage: 'diagnose_repair', label: '05. 5-Way Diagnosis & Self-Repair (v2)', status: 'completed', elapsedMs: 16200, timestamp: '07:56:05', detail: 'Classified SPEC_AMBIGUITY → moved ε inside sqrt().', agentBoundary: 'Loop-Breaker Guard' },
      { stage: 'experiment', label: '06. Controlled Uncertainty Sweep', status: 'completed', elapsedMs: 11200, timestamp: '07:56:21', detail: 'Swept log10(ε) ∈ [-7, -2].', agentBoundary: 'Sweep Runner' },
      { stage: 'passport', label: '07. Report', status: 'completed', elapsedMs: 10000, timestamp: '07:56:32', detail: 'Final report stage of the example pipeline.', agentBoundary: 'Arena Comparator' },
    ],
    limitations: [
      'Component-level stability probe uses 4096-token synthetic attention sinks; 128k transformer inference benchmark not executed.',
    ],
    registeredAssumptions: [
      'ε placed inside √ per numerical stability invariant.',
    ],
  },
];

export const DEFAULT_RUN_ID = 'rf-893-b15';
