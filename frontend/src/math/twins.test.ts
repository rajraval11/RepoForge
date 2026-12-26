import test from 'node:test';
import assert from 'node:assert/strict';
import {
  buildTrajectories,
  computeErrorSignatureHash,
  escapeHtml,
  evaluateAtStep,
  evaluateSurfaceHeight,
  focalLossOracle,
  focalLossV1Unclamped,
  focalLossV2Clamped,
  formatReportedValue,
  formatSci,
} from './twins.ts';

test('Focal Loss oracle matches finite positive values and v2 stays within tolerance', () => {
  const exact = focalLossOracle(0.038, 2.0, 0.25);
  const live = focalLossV2Clamped(0.038, 2.0, 0.25);
  assert.ok(Number.isFinite(exact));
  assert.ok(exact > 0);
  assert.ok(Math.abs(exact - live) < 1e-5);
});

test('Focal Loss v1 unclamped triggers NaN fracture at p_t -> 0', () => {
  assert.equal(focalLossV1Unclamped(0.0, 2.0, 0.25), null);
  assert.equal(focalLossV1Unclamped(0.005, 2.0, 0.25), null);
  assert.ok(focalLossV1Unclamped(0.5, 2.0, 0.25)! > 0);
});

test('All three twin types generate complete 101-step trajectories', () => {
  const lossTraj = buildTrajectories('loss_manifold', { p1: 2.0, p2: 0.25 });
  const optTraj = buildTrajectories('optimization_landscape', { p1: 0.5, p2: 1.0 });
  const specTraj = buildTrajectories('spectral_stability', { p1: -5, p2: 1.0 });

  assert.equal(lossTraj.length, 101);
  assert.equal(optTraj.length, 101);
  assert.equal(specTraj.length, 101);

  assert.ok(evaluateSurfaceHeight('loss_manifold', 0.2, 0.4, { p1: 2.0, p2: 0.25 }) > 0);
  assert.ok(evaluateSurfaceHeight('optimization_landscape', 0.5, 0.5, { p1: 0.5, p2: 1.0 }) > 0);
  assert.ok(evaluateSurfaceHeight('spectral_stability', 0.3, 0.5, { p1: -5, p2: 1.0 }) > 0);
});

test('evaluateAtStep reports within-tolerance divergence across parameter ranges', () => {
  const focalSample = evaluateAtStep('loss_manifold', 42, { p1: 2.0, p2: 0.25 });
  assert.equal(focalSample.step, 42);
  assert.equal(focalSample.withinTolerance, true);
  assert.ok(focalSample.coherencePct > 99);

  const adamSample = evaluateAtStep('optimization_landscape', 50, { p1: 0.5, p2: 1.0 });
  assert.equal(adamSample.withinTolerance, true);

  const rmsSample = evaluateAtStep('spectral_stability', 15, { p1: -5, p2: 1.0 });
  assert.equal(rmsSample.isV1Fault, true);
});

test('Extreme non-finite and out-of-range inputs remain finite and clamped', () => {
  assert.ok(Number.isFinite(focalLossOracle(NaN, NaN, NaN)));
  assert.ok(Number.isFinite(focalLossOracle(-10, -5, -1)));
  assert.ok(Number.isFinite(focalLossOracle(Infinity, 2, 0.25)));
  assert.ok(Number.isFinite(focalLossV2Clamped(NaN, Infinity, -2)));
  assert.equal(focalLossV1Unclamped(-0.5, 2.0, 0.25), null);
  assert.equal(focalLossV1Unclamped(NaN, 2.0, 0.25), null);

  for (const twinType of ['loss_manifold', 'optimization_landscape', 'spectral_stability'] as const) {
    const low = evaluateAtStep(twinType, -50, { p1: NaN, p2: Infinity });
    const high = evaluateAtStep(twinType, 999, { p1: -999, p2: 999 });
    const nanStep = evaluateAtStep(twinType, NaN, { p1: 1, p2: 0.5 });
    assert.equal(low.step, 0);
    assert.equal(high.step, 100);
    assert.equal(nanStep.step, 0);
    assert.ok(Number.isFinite(low.zOracle) && Number.isFinite(low.zV2));
    assert.ok(Number.isFinite(high.zOracle) && Number.isFinite(high.zV2));
  }
});

test('formatReportedValue enforces strict null-safety and never renders 0 for null or -0', () => {
  assert.equal(formatReportedValue(null), 'Not Reported');
  assert.equal(formatReportedValue(null, 'AP'), 'Not Reported');
  assert.equal(formatReportedValue(NaN, 'AP'), 'Not Reported');
  assert.equal(formatReportedValue(Infinity, 'AP'), 'Not Reported');
  assert.equal(formatReportedValue(0, 'AP'), '0 AP');
  assert.equal(formatReportedValue(-0, 'AP'), '0 AP');
  assert.equal(formatReportedValue(37.8, 'AP'), '37.8 AP');
});

test('formatSci handles zero, -0, NaN, Infinity, and scientific formatting', () => {
  assert.equal(formatSci(0), '0.0e+0');
  assert.equal(formatSci(-0), '0.0e+0');
  assert.equal(formatSci(NaN), 'NaN');
  assert.equal(formatSci(Infinity), 'NaN');
  assert.equal(formatSci(-Infinity), 'NaN');
  assert.equal(formatSci(0.00000021), '2.1e-7');
});

test('computeErrorSignatureHash normalizes line numbers for loop-breaker detection', () => {
  const h1 = computeErrorSignatureHash('EQUATION_MISMATCH', 'NaN at line 42 step 7');
  const h2 = computeErrorSignatureHash('EQUATION_MISMATCH', 'NaN at line 88 step 12');
  const h3 = computeErrorSignatureHash('SYNTAX_OR_IMPORT', 'Missing module sympy');
  assert.equal(h1, h2);
  assert.notEqual(h1, h3);
});

test('escapeHtml neutralizes XSS characters in exported passport HTML', () => {
  assert.equal(
    escapeHtml(`<script>alert("x&y'z")</script><img onerror=1 src=x>`),
    '&lt;script&gt;alert(&quot;x&amp;y&#39;z&quot;)&lt;/script&gt;&lt;img onerror=1 src=x&gt;',
  );
});
