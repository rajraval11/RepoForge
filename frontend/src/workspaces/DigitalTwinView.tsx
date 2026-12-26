import React, { useEffect, useMemo, useState } from 'react';
import { Check, Pause, Play, ShieldCheck, ExternalLink } from 'lucide-react';
import type {
  CodeVersionMode,
  ReproductionRun,
  TwinViewMode,
  WorkspaceTab,
} from '../types/contracts';
import { evaluateAtStep, formatSci } from '../math/twins';
import { AlgorithmicTwin3D } from '../components/AlgorithmicTwin3D';
import { PdfPageViewer } from '../components/PdfPageViewer';
import { CodeTracePanel } from '../components/CodeTracePanel';
import { CollapsibleSection, InfoTooltip } from '../components/InfoTooltip';

interface DigitalTwinViewProps {
  run: ReproductionRun;
  onNavigate: (tab: WorkspaceTab) => void;
}

export const DigitalTwinView: React.FC<DigitalTwinViewProps> = ({ run, onNavigate }) => {
  const defaultClaim = run.paper.claims.find((c) => c.pageNumber === 3) || run.paper.claims[0];
  const [activeClaimId, setActiveClaimId] = useState(defaultClaim?.id ?? '');
  const [currentPage, setCurrentPage] = useState(defaultClaim?.pageNumber ?? 1);

  const [p1, setP1] = useState(run.twinConfig.parameters[0]?.defaultValue ?? 2.0);
  const [p2, setP2] = useState(run.twinConfig.parameters[1]?.defaultValue ?? 0.25);
  const [step, setStep] = useState(run.twinConfig.defaultStep);
  const [playing, setPlaying] = useState(false);

  const [viewMode, setViewMode] = useState<TwinViewMode>('surface');
  const [codeVersion, setCodeVersion] = useState<CodeVersionMode>('v2');
  const [showOracle, setShowOracle] = useState(true);
  const [showV2, setShowV2] = useState(true);
  const [showV1, setShowV1] = useState(true);
  const [showBaseline, setShowBaseline] = useState(false); // no baseline curves: examples never imply a comparison
  const [expandedTestId, setExpandedTestId] = useState<string | null>(null);

  // Reset local interactive state when switching between runs
  useEffect(() => {
    const nextClaim = run.paper.claims.find((c) => c.pageNumber === 3) || run.paper.claims[0];
    setActiveClaimId(nextClaim?.id ?? '');
    setCurrentPage(nextClaim?.pageNumber ?? 1);
    setP1(run.twinConfig.parameters[0]?.defaultValue ?? 2.0);
    setP2(run.twinConfig.parameters[1]?.defaultValue ?? 0.25);
    setStep(run.twinConfig.defaultStep);
    setPlaying(false);
    setCodeVersion('v2');
    setShowBaseline(false);
    setExpandedTestId(null);
  }, [run.id]);

  // Playback scrubber timer
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => {
      setStep((s) => (s >= 100 ? 0 : s + 1));
    }, 90);
    return () => window.clearInterval(id);
  }, [playing]);

  const activeClaim = run.paper.claims.find((c) => c.id === activeClaimId) || run.paper.claims[0];
  const primaryFile =
    run.files.find((f) => f.path === run.twinConfig.codeFilePath) || run.files[0];

  const sample = useMemo(
    () => evaluateAtStep(run.twinConfig.twinType, step, { p1, p2 }),
    [run.twinConfig.twinType, step, p1, p2],
  );

  const handleSelectClaim = (claimId: string) => {
    setActiveClaimId(claimId);
    const found = run.paper.claims.find((c) => c.id === claimId);
    if (found) setCurrentPage(found.pageNumber);
  };

  const p1Def = run.twinConfig.parameters[0];
  const p2Def = run.twinConfig.parameters[1];
  const repair = run.repairAudit[0];

  const verdictBadgeClass = (verdict: string) => {
    if (verdict === 'VERIFIED' || verdict === 'PASSED') {
      return 'bg-[#DCFCE7] text-[#15803D] border-[#86EFAC]';
    }
    if (verdict === 'PARTIAL') {
      return 'bg-[#FEF3C7] text-[#B45309] border-[#FCD34D]';
    }
    if (verdict === 'CONTRADICTED' || verdict === 'FAILED') {
      return 'bg-[#FEE2E2] text-[#C23B22] border-[#FCA5A5]';
    }
    return 'bg-[#F2EFE9] text-[#57534E] border-[#E5E0D5]';
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[24fr_50fr_26fr] gap-3.5 items-start">
      {/* =================================================================== */}
      {/* COLUMN 01: PAPER CONTEXT & EXTRACTED CLAIMS                         */}
      {/* =================================================================== */}
      <section className="flex flex-col gap-3 min-w-0">
        <div className="px-3 py-1.5 bg-[#F2EFE9] border border-[#E5E0D5] rounded-[3px] text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
          01 | Paper Source
        </div>

        <PdfPageViewer
          paper={run.paper}
          currentPage={currentPage}
          onPageChange={setCurrentPage}
          activeClaimId={activeClaimId}
          onSelectClaim={handleSelectClaim}
        />

        {/* Active Claim Inspector */}
        {activeClaim && (
          <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-3.5 flex flex-col gap-2.5 shadow-[0_1px_2px_rgba(24,24,27,0.04)]">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[10px] font-semibold tracking-[0.08em] uppercase text-[#78716C]">
                Active Claim Inspector
              </span>
              <div className="flex items-center gap-1 flex-wrap">
                {run.paper.claims.map((c) => (
                  <button
                    key={c.id}
                    type="button"
                    onClick={() => handleSelectClaim(c.id)}
                    className={`px-1.5 py-0.5 text-[10px] font-mono font-medium rounded-[2px] border transition-colors ${
                      c.id === activeClaim.id
                        ? 'bg-[#18181B] text-white border-[#18181B]'
                        : 'bg-[#FAF8F4] text-[#57534E] border-[#E5E0D5] hover:border-[#18181B]'
                    }`}
                  >
                    {c.code}
                  </button>
                ))}
              </div>
            </div>

            <div>
              <h3 className="text-[13px] font-semibold text-[#18181B] leading-snug">
                CLAIM {activeClaim.code}: {activeClaim.title}
                {!activeClaim.title.includes(activeClaim.section) && (
                  <span className="font-normal text-[#78716C]"> ({activeClaim.section})</span>
                )}
              </h3>
              <div className="mt-2 px-2.5 py-2 bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] text-[12px] font-editorial text-[#18181B]">
                <span className="text-[#57534E] font-sans text-[11px] mr-1">{activeClaim.equationLabel}:</span>
                <span className="font-medium tracking-tight">{activeClaim.equationDisplay}</span>
              </div>
            </div>

            <div className="flex items-center justify-between gap-2">
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 text-[10.5px] font-semibold border rounded-[3px] ${verdictBadgeClass(activeClaim.verdict)}`}
              >
                {activeClaim.verdict === 'VERIFIED' && <Check className="w-3 h-3" />}
                Example · {activeClaim.verdict}
              </span>
              <span className="text-[11px] font-mono text-[#57534E]">
                Page {activeClaim.pageNumber}, col {activeClaim.column}, line {activeClaim.line}
              </span>
            </div>

            <div className="pt-2 border-t border-[#EFEBE2]">
              <div className="text-[11px] font-semibold text-[#18181B] mb-1 flex items-center gap-1">
                <span>Assumptions &amp; Notes</span>
                <InfoTooltip text="Details the original paper left unspecified and the value range tested instead." />
              </div>
              <p className="text-[11.5px] leading-relaxed text-[#57534E] bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] px-2.5 py-2">
                {activeClaim.ambiguityLog}
              </p>
            </div>
          </div>
        )}
      </section>

      {/* =================================================================== */}
      {/* COLUMN 02: ALGORITHMIC DIGITAL TWIN (3D MANIFOLD & TRAJECTORY)      */}
      {/* =================================================================== */}
      <section className="flex flex-col gap-3 min-w-0">
        <div className="px-3 py-1.5 bg-[#F2EFE9] border border-[#E5E0D5] rounded-[3px] text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
          02 | Interactive 3D View
        </div>

        <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-3 shadow-[0_1px_2px_rgba(24,24,27,0.04)] flex flex-col gap-2.5">
          <div className="flex items-center justify-between gap-2 px-0.5">
            <span className="text-[11px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
              {run.twinConfig.manifoldTitle}
            </span>
            <span className="text-[11px] font-mono text-[#78716C] truncate hidden sm:inline">
              {run.twinConfig.equationShort}
            </span>
          </div>

          <AlgorithmicTwin3D
            config={run.twinConfig}
            params={{ p1, p2 }}
            step={step}
            sample={sample}
            viewMode={viewMode}
            onViewModeChange={setViewMode}
            showOracle={showOracle}
            onToggleOracle={setShowOracle}
            showV2={showV2}
            onToggleV2={setShowV2}
            showV1={showV1}
            onToggleV1={setShowV1}
            showBaseline={showBaseline}
            onToggleBaseline={setShowBaseline}
            onSelectV1Fault={() => setCodeVersion('v1')}
            onSelectV2Curve={() => setCodeVersion('v2')}
          />

          {/* Interactive Hyperparameter & Time-Travel Scrubber Bar */}
          <div className="bg-[#1B1E21] border border-[#2C3136] rounded-[3px] px-3 py-2 flex flex-col gap-2 text-[#E7E5E4]">
            <div className="flex flex-wrap items-center justify-between gap-2 text-[10.5px]">
              <span className="font-medium text-[#A8A29E]">Interactive Parameters</span>
              <span className="font-mono tabular-nums text-[#D6D3D1] whitespace-nowrap inline-flex items-center gap-1">
                <span>Gap:</span>
                <span className="text-[#4ADE80] font-semibold">{formatSci(sample.divergence)}</span>
                <InfoTooltip text="Gap is the difference between the two example curves at this step. It is computed from the illustration's own formulas, not from a measured run." />
              </span>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
              <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
                {p1Def && (
                  <label className="flex items-center gap-2 text-[11px] font-mono whitespace-nowrap shrink-0">
                    <span className="text-[#D6D3D1]">{p1Def.label}</span>
                    <input
                      type="range"
                      aria-label={`Parameter ${p1Def.label}`}
                      className="rf-slider w-20"
                      min={p1Def.min}
                      max={p1Def.max}
                      step={p1Def.step}
                      value={p1}
                      onChange={(e) => setP1(Number(e.target.value))}
                    />
                    <span className="w-8 text-right tabular-nums text-white">
                      {p1.toFixed(p1Def.step < 0.1 ? 2 : 1)}
                    </span>
                  </label>
                )}
                {p2Def && (
                  <label className="flex items-center gap-2 text-[11px] font-mono whitespace-nowrap shrink-0">
                    <span className="text-[#D6D3D1]">{p2Def.label}</span>
                    <input
                      type="range"
                      aria-label={`Parameter ${p2Def.label}`}
                      className="rf-slider w-20"
                      min={p2Def.min}
                      max={p2Def.max}
                      step={p2Def.step}
                      value={p2}
                      onChange={(e) => setP2(Number(e.target.value))}
                    />
                    <span className="w-9 text-right tabular-nums text-white">
                      {p2.toFixed(2)}
                    </span>
                  </label>
                )}
              </div>

              <div className="flex items-center gap-2 text-[11px] font-mono whitespace-nowrap shrink-0">
                <button
                  type="button"
                  aria-label={playing ? 'Pause trajectory playback' : 'Play trajectory playback'}
                  onClick={() => setPlaying((p) => !p)}
                  className="p-1 rounded-[2px] border border-[#3B4046] bg-[#23272B] text-[#E7E5E4] hover:text-white hover:border-[#525860] transition-colors"
                >
                  {playing ? <Pause className="w-3 h-3" /> : <Play className="w-3 h-3" />}
                </button>
                <span className="text-[#D6D3D1]">Step t</span>
                <input
                  type="range"
                  aria-label="Time-travel step t"
                  className="rf-slider rf-slider-emerald w-24"
                  min={0}
                  max={100}
                  step={1}
                  value={step}
                  onChange={(e) => {
                    setPlaying(false);
                    setStep(Number(e.target.value));
                  }}
                />
                <span className="w-[52px] text-right tabular-nums text-[#4ADE80]">{step} / 100</span>
              </div>
            </div>
          </div>
        </div>

        {/* Bottom Code Alignment Trace */}
        {primaryFile && (
          <CodeTracePanel
            file={primaryFile}
            version={codeVersion}
            onVersionChange={setCodeVersion}
            activeStep={step}
            activeLine={codeVersion === 'v1' ? sample.activeCodeLineV1 : sample.activeCodeLineV2}
          />
        )}
      </section>

      {/* =================================================================== */}
      {/* COLUMN 03: VERIFICATION LAB & TWIN DIAGNOSTICS                      */}
      {/* =================================================================== */}
      <section className="flex flex-col gap-3 min-w-0">
        <div className="px-3 py-1.5 bg-[#F2EFE9] border border-[#E5E0D5] rounded-[3px] text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
          03 | Diagnostics &amp; Results
        </div>

        {/* Card 1: Simple Repair Status + Expandable Technical Details */}
        {repair && (
          <div className="space-y-2">
            <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-3.5 shadow-[0_1px_2px_rgba(24,24,27,0.04)] space-y-2">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold text-[#18181B]">Example repair</span>
                <span className="px-2 py-0.5 text-[10px] font-semibold bg-[#DCFCE7] text-[#15803D] rounded-[3px]">
                  Illustration
                </span>
              </div>
              <div className="text-[12px] text-[#44403C] leading-snug">
                This example shows a correction to the first draft using the same tests.
              </div>
            </div>

            <CollapsibleSection
              title="Technical Repair Details"
              badge={repair.rootCause}
              defaultOpen={false}
            >
              <div className="p-3.5 space-y-2 text-[11.5px] leading-snug text-[#18181B]">
                <div>
                  <span className="font-semibold">Attempt v1: </span>
                  <span className="font-semibold text-[#C23B22]">FAILED</span>{' '}
                  <span className="text-[#57534E]">
                    {repair.summary.replace(/^Attempt v1:\s*FAILED\s*/i, '')}
                  </span>
                </div>
                <div>
                  <span className="font-semibold">Diagnosis: </span>
                  <span className="text-[#44403C]">{repair.diagnosis}</span>
                </div>
                <div>
                  <span className="font-semibold">Self-Repair: </span>
                  <span className="font-mono text-[10.5px] bg-[#FAF8F4] border border-[#E5E0D5] px-1.5 py-0.5 rounded-[2px] text-[#18181B]">
                    {repair.selfRepair}
                  </span>
                </div>
                <div>
                  <span className="font-semibold">Attempt v2: </span>
                  <span className="font-semibold text-[#15803D]">✓ PASSED</span>{' '}
                  <span className="text-[#57534E]">({repair.improvementNote})</span>
                </div>

                {repair.zeroTestWeakeningVerified && (
                  <div className="pt-1.5 border-t border-[#EFEBE2] flex items-center justify-between text-[11px] text-[#15803D]">
                    <span className="inline-flex items-center gap-1.5 font-medium">
                      <ShieldCheck className="w-3.5 h-3.5" />
                      Example: tests were not edited
                    </span>
                    
                  </div>
                )}
              </div>
            </CollapsibleSection>
          </div>
        )}

        {/* Card 2: Independent Test Matrix (3 Tiers) */}
        <div className="bg-white border border-[#E5E0D5] rounded-[3px] overflow-hidden shadow-[0_1px_2px_rgba(24,24,27,0.04)]">
          <div className="px-3.5 py-2 bg-[#FAF8F4] border-b border-[#E5E0D5] flex items-center justify-between">
            <span className="text-[11px] font-semibold text-[#18181B]">
              Example test checks (illustrative outcomes, not executed)
            </span>
            <button
              type="button"
              onClick={() => onNavigate('workbench')}
              className="inline-flex items-center gap-1 text-[10.5px] text-[#57534E] hover:text-[#18181B]"
            >
              Example code
              <ExternalLink className="w-3 h-3" />
            </button>
          </div>
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-[11px]">
              <thead>
                <tr className="border-b border-[#E5E0D5] text-[#78716C]">
                  <th className="py-1.5 px-2 font-medium">Tier</th>
                  <th className="py-1.5 px-1.5 font-medium">Test Name</th>
                  <th className="py-1.5 px-1.5 font-medium">Example outcome</th>
                  <th className="py-1.5 px-2 font-medium text-right">Residual</th>
                </tr>
              </thead>
              <tbody>
                {run.tests.map((test) => {
                  const isOpen = expandedTestId === test.id;
                  return (
                    <React.Fragment key={test.id}>
                      <tr
                        onClick={() => setExpandedTestId(isOpen ? null : test.id)}
                        className="border-b border-[#EFEBE2] last:border-b-0 hover:bg-[#FAF8F4] cursor-pointer transition-colors"
                      >
                        <td className="py-2 px-2 font-mono text-[#57534E] tabular-nums">{test.tier}</td>
                        <td className="py-2 px-1.5 font-mono text-[9.5px] text-[#18181B] max-w-[112px] truncate" title={test.name}>
                          {test.name}
                        </td>
                        <td className="py-2 px-1.5 font-semibold text-[10px] text-[#15803D]">
                          <span className={test.status === 'PASSED' ? 'text-[#15803D]' : 'text-[#C23B22]'}>
                            {test.status}
                          </span>
                        </td>
                        <td className="py-2 px-2 font-mono text-[9.5px] text-[#57534E] text-right tabular-nums whitespace-nowrap">
                          {test.residual}
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="bg-[#151719] text-[#E7E5E4]">
                          <td colSpan={4} className="p-2.5 font-mono text-[10px] leading-relaxed whitespace-pre-wrap">
                            {test.stdoutLog}
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

      </section>
    </div>
  );
};
