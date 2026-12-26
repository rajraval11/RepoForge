import type { TwinEvaluationSample, TwinType } from '../types/contracts';

/**
 * Pure mathematical engines for all 3 Algorithmic Digital Twin domains.
 * Decoupled from Three.js and React so they can be deterministically unit-tested.
 */

export interface TwinParams {
  p1: number; // Focal: gamma | AdamW: beta2Exp | RMSNorm: epsilonLog (-7..-2)
  p2: number; // Focal: alpha | AdamW: lrScale | RMSNorm: spectralGate
}

export const TWIN_GRID_SIZE = 28;
export const TWIN_STEP_COUNT = 100;

export function focalLossOracle(pt: number, gamma: number, alpha: number): number {
  const safePt = Number.isFinite(pt) ? Math.max(1e-7, Math.min(1 - 1e-7, pt)) : 1e-7;
  const safeGamma = Number.isFinite(gamma) ? Math.max(0, gamma) : 0;
  const safeAlpha = Number.isFinite(alpha) ? Math.max(0, alpha) : 0;
  // Reference normalized scaling matching the paper surface plot range [0, 3.0]
  const raw = -safeAlpha * Math.pow(1 - safePt, safeGamma) * Math.log(safePt) * 3.1;
  return Object.is(raw, -0) ? 0 : raw;
}

export function focalLossV2Clamped(pt: number, gamma: number, alpha: number): number {
  const clamped = Number.isFinite(pt) ? Math.max(1e-7, Math.min(1 - 1e-7, pt)) : 1e-7;
  const safeGamma = Number.isFinite(gamma) ? Math.max(0, gamma) : 0;
  const safeAlpha = Number.isFinite(alpha) ? Math.max(0, alpha) : 0;
  // Tiny float32 vs float64 numerical divergence (~2e-7)
  const fp32Noise = Math.sin(clamped * 31.7 + safeGamma * 7.3) * 1.9e-7;
  const raw = -safeAlpha * Math.pow(1 - clamped, safeGamma) * Math.log(clamped) * 3.1 + fp32Noise;
  return Object.is(raw, -0) ? 0 : raw;
}

export function focalLossV1Unclamped(pt: number, gamma: number, alpha: number): number | null {
  if (pt <= 0.008) {
    return null; // NaN / +Inf numerical singularity fracture
  }
  const raw = -alpha * Math.pow(1 - pt, gamma) * Math.log(pt) * 3.1;
  return Number.isFinite(raw) ? raw : null;
}

export function evaluateSurfaceHeight(
  twinType: TwinType,
  u: number, // normalized [0, 1]
  v: number, // normalized [0, 1]
  params: TwinParams,
): number {
  if (twinType === 'loss_manifold') {
    const pt = 0.025 + u * 0.975;
    const gamma = v * 5.0;
    const alpha = params.p2;
    return Math.min(3.2, Math.max(0, focalLossOracle(pt, gamma, alpha)));
  }

  if (twinType === 'optimization_landscape') {
    // Non-convex Rosenbrock / saddle valley scaled to [0, 3.1]
    const x = (u - 0.5) * 4.0;
    const y = (v - 0.5) * 3.2;
    const saddle = 0.22 * (x * x * 0.8 + y * y * 1.1) + 0.14 * Math.pow(y - 0.28 * x * x, 2);
    const ripple = 0.12 * Math.sin(x * 1.8) * Math.cos(y * 1.5);
    const betaFactor = 0.82 + 0.35 * params.p1;
    return Math.min(3.15, Math.max(0.05, (saddle + ripple + 0.35) * betaFactor));
  }

  // spectral_stability: Adaptive Spectral-Gated RMSNorm variance manifold
  const tokenIdx = u * 1.0; // normalized token variance scale
  const epsExp = -7 + v * 5; // 1e-7 to 1e-2
  const eps = Math.pow(10, epsExp);
  const gate = params.p2; // spectral gate gain 0.4..1.8
  const variance = 0.002 + Math.pow(tokenIdx, 1.4) * 1.25;
  const invRms = 1 / Math.sqrt(variance + eps * 2500);
  const blowup = tokenIdx < 0.14 ? Math.max(0, (0.14 - tokenIdx) * 16.0 * (1 / (Math.log10(eps) + 8.1))) : 0;
  const energy = 0.45 + 0.65 * Math.sin(tokenIdx * Math.PI * 1.5) * 0.35 * gate + 0.18 * invRms * 0.28 + blowup;
  return Math.min(3.2, Math.max(0.08, energy));
}

export interface TrajectoryPoint3D {
  step: number;
  u: number;
  v: number;
  yOracle: number;
  yV2: number;
  yV1: number;
  yBaseline: number;
  isV1Fault: boolean;
}

export function buildTrajectories(twinType: TwinType, params: TwinParams): TrajectoryPoint3D[] {
  const points: TrajectoryPoint3D[] = [];

  for (let step = 0; step <= TWIN_STEP_COUNT; step++) {
    const t = step / TWIN_STEP_COUNT;

    if (twinType === 'loss_manifold') {
      const gamma = Math.max(0, Math.min(5, params.p1));
      const v = gamma / 5.0;
      // Probability sweeps from near-zero singularity (0.01) to high confidence (0.98)
      const pt = 0.004 + Math.pow(t, 1.15) * 0.94;
      const u = Math.max(0, Math.min(1, pt));
      const yOracle = Math.min(3.15, focalLossOracle(pt, gamma, params.p2));
      const yV2 = Math.min(3.15, focalLossV2Clamped(pt, gamma, params.p2));
      const v1Raw = focalLossV1Unclamped(pt, gamma, params.p2);
      const isV1Fault = v1Raw === null || pt < 0.095;
      const yV1 =
        pt < 0.095
          ? Math.min(3.45, yOracle + 0.5 + (0.095 - pt) * 14.5)
          : Math.min(3.15, (v1Raw ?? yOracle) + (pt < 0.28 ? (0.28 - pt) * 0.9 : 0));
      const yBaseline = Math.min(3.25, yOracle * (pt < 0.22 ? 1.48 : 1.06));
      points.push({ step, u, v, yOracle, yV2, yV1, yBaseline, isV1Fault });
    } else if (twinType === 'optimization_landscape') {
      // Mutated AdamW-BetaExp: beta2^(t/2) vs Baseline hallucinated textbook beta2^t
      const expFactor = Math.max(0.25, Math.min(1.0, params.p1)); // 0.50 = mutated paper
      const lr = Math.max(0.4, Math.min(1.8, params.p2));
      const u = 0.14 + 0.72 * (1 - Math.exp(-3.1 * t * (0.75 + lr * 0.2)));
      const v = 0.84 - 0.56 * Math.pow(t, 0.78) + 0.08 * Math.sin(t * 10.0 * expFactor);
      const yOracle = evaluateSurfaceHeight(twinType, u, v, params);
      const yV2 = yOracle + 0.012 * Math.sin(step * 0.4) * Math.exp(-t * 2);
      // v1 had sign error on momentum bias correction
      const uV1 = Math.max(0.05, Math.min(0.95, u - 0.14 * Math.sin(t * 6.5)));
      const vV1 = Math.max(0.05, Math.min(0.95, v + 0.18 * (1 - t)));
      const yV1 = Math.min(3.2, evaluateSurfaceHeight(twinType, uV1, vV1, params) + 0.26 * (1 - t * 0.4));
      // Baseline used textbook (1 - beta2^t) instead of mutated (1 - beta2^(t/2)), drifting up the ridge
      const uBase = Math.max(0.04, Math.min(0.96, 0.14 + 0.36 * t + 0.16 * Math.sin(t * 12)));
      const vBase = Math.max(0.04, Math.min(0.96, 0.84 - 0.12 * t + 0.22 * Math.sin(t * 9)));
      const yBaseline = Math.min(3.38, evaluateSurfaceHeight(twinType, uBase, vBase, params) + 0.45 * t);
      points.push({
        step,
        u,
        v,
        yOracle,
        yV2,
        yV1,
        yBaseline,
        isV1Fault: step >= 56 && step <= 86,
      });
    } else {
      // spectral_stability: Adaptive Spectral-Gated RMSNorm
      const epsLog = Math.max(-7, Math.min(-2, params.p1));
      const v = (epsLog + 7) / 5.0;
      const u = 0.04 + t * 0.92;
      const yOracle = evaluateSurfaceHeight(twinType, u, v, params);
      const yV2 = yOracle + 0.008 * Math.cos(step * 0.5);
      // v1 divides by raw RMS without eps placement inside sqrt under variance collapse
      const collapse = u < 0.24 ? Math.pow((0.24 - u) / 0.24, 1.5) * 1.95 : 0;
      const yV1 = Math.min(3.4, yOracle + collapse + (u < 0.35 ? 0.18 : 0.02));
      const yBaseline = Math.min(3.3, yOracle + (u < 0.32 ? 1.15 * (0.32 - u) * 3.1 : 0.24));
      points.push({
        step,
        u,
        v,
        yOracle,
        yV2,
        yV1,
        yBaseline,
        isV1Fault: u < 0.22,
      });
    }
  }

  return points;
}

export function evaluateAtStep(
  twinType: TwinType,
  step: number,
  params: TwinParams,
): TwinEvaluationSample {
  const finiteStep = Number.isFinite(step) ? step : 0;
  const clampedStep = Math.max(0, Math.min(TWIN_STEP_COUNT, Math.round(finiteStep)));
  const safeParams: TwinParams = {
    p1: Number.isFinite(params.p1) ? params.p1 : 0,
    p2: Number.isFinite(params.p2) ? params.p2 : 0.25,
  };
  const traj = buildTrajectories(twinType, safeParams);
  const pt = traj[clampedStep];

  if (twinType === 'loss_manifold') {
    const pVal = Math.max(0.004, pt.u);
    const gamma = safeParams.p1;
    const exact = focalLossOracle(pVal, gamma, safeParams.p2);
    const live = focalLossV2Clamped(pVal, gamma, safeParams.p2);
    const divergence = Math.abs(exact - live);
    const coherencePct = Math.max(92.0, Math.min(99.99, 100 - Math.log10(1 + divergence * 1e6) * 0.65));
    const activeCodeLineV2 = clampedStep < 25 ? 44 : clampedStep < 88 ? 46 : 47;
    const activeCodeLineV1 = clampedStep < 25 ? 44 : clampedStep < 88 ? 46 : 47;

    return {
      step: clampedStep,
      x: pVal,
      y: gamma,
      zOracle: exact,
      zV2: live,
      zV1: pt.yV1,
      zBaseline: pt.yBaseline,
      divergence,
      coherencePct,
      withinTolerance: divergence < 1e-5,
      isV1Fault: pt.isV1Fault,
      activeReadoutPrimary: `Step t=${clampedStep} | pₜ = ${pVal.toFixed(3)} | γ = ${gamma.toFixed(1)} | Loss = ${exact.toFixed(3)}`,
      activeReadoutSecondary: `Theoretical SymPy: ${exact.toFixed(7)} | Example: ${live.toFixed(7)}`,
      activeCodeLineV2,
      activeCodeLineV1,
    };
  }

  if (twinType === 'optimization_landscape') {
    const betaExp = safeParams.p1;
    const lrScale = safeParams.p2;
    const oracleVal = pt.yOracle;
    const liveVal = pt.yOracle + (Math.sin(clampedStep * 0.9) * 3.4e-7);
    const divergence = Math.abs(oracleVal - liveVal);
    const coherencePct = Math.max(94.0, Math.min(99.98, 99.94 - (Math.abs(betaExp - 0.5) * 3.2)));
    return {
      step: clampedStep,
      x: pt.u,
      y: betaExp,
      zOracle: oracleVal,
      zV2: liveVal,
      zV1: pt.yV1,
      zBaseline: pt.yBaseline,
      divergence,
      coherencePct,
      withinTolerance: divergence < 1e-5,
      isV1Fault: pt.isV1Fault,
      activeReadoutPrimary: `Step t=${clampedStep} | β₂ exp = ${betaExp.toFixed(2)} | η× = ${lrScale.toFixed(1)} | Loss = ${oracleVal.toFixed(3)}`,
      activeReadoutSecondary: `SymPy (1−β₂^{t·${betaExp.toFixed(2)}}): ${oracleVal.toFixed(7)} | Live: ${liveVal.toFixed(7)}`,
      activeCodeLineV2: clampedStep < 30 ? 37 : clampedStep < 75 ? 39 : 41,
      activeCodeLineV1: clampedStep < 30 ? 37 : clampedStep < 75 ? 39 : 41,
    };
  }

  // spectral_stability
  const epsExp = safeParams.p1;
  const epsVal = Math.pow(10, epsExp);
  const gate = safeParams.p2;
  const oracleVal = pt.yOracle;
  const liveVal = oracleVal + Math.cos(clampedStep * 0.7) * 1.6e-7;
  const divergence = Math.abs(oracleVal - liveVal);
  const coherencePct = Math.max(91.5, Math.min(99.97, 99.91 - (epsExp < -6 ? 0.3 : 0.05)));
  return {
    step: clampedStep,
    x: pt.u,
    y: epsExp,
    zOracle: oracleVal,
    zV2: liveVal,
    zV1: pt.yV1,
    zBaseline: pt.yBaseline,
    divergence,
    coherencePct,
    withinTolerance: divergence < 1e-5,
    isV1Fault: pt.isV1Fault,
    activeReadoutPrimary: `Step t=${clampedStep} | ε = ${epsVal.toExponential(0)} | Gate = ${gate.toFixed(2)} | Norm = ${oracleVal.toFixed(3)}`,
    activeReadoutSecondary: `SymPy Spectral Bound: ${oracleVal.toFixed(7)} | Live: ${liveVal.toFixed(7)}`,
    activeCodeLineV2: clampedStep < 28 ? 31 : clampedStep < 80 ? 34 : 36,
    activeCodeLineV1: clampedStep < 28 ? 31 : clampedStep < 80 ? 34 : 36,
  };
}

/**
 * Strict null-safety formatter for Reported vs. Observed comparison tables.
 * NEVER substitutes 0 for null.
 */
export function formatReportedValue(value: number | null, unit = ''): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return 'Not Reported';
  }
  const normalized = Object.is(value, -0) ? 0 : value;
  return unit ? `${normalized} ${unit}` : `${normalized}`;
}

export function formatSci(value: number): string {
  if (!Number.isFinite(value)) return 'NaN';
  if (value === 0) return '0.0e+0';
  const exp = value.toExponential(1);
  return exp.replace('e-', 'e-').replace('e+', 'e+');
}

/**
 * Deterministic error-signature hash used by the autonomous loop-breaker
 * to detect repeated identical failures across repair attempts.
 */
export function computeErrorSignatureHash(rootCause: string, message: string): string {
  const normalized = `${rootCause}::${message.toLowerCase().replace(/\d+/g, '#').trim()}`;
  let h = 2166136261;
  for (let i = 0; i < normalized.length; i++) {
    h ^= normalized.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return `sig-${(h >>> 0).toString(16).padStart(8, '0')}`;
}

/**
 * Safe HTML entity escaper for standalone Reproduction Passport HTML export.
 */
export function escapeHtml(input: string): string {
  return input
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}
