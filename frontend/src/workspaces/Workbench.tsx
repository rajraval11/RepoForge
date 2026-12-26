import React, { useState } from 'react';
import { FileCode2, GitBranch, Check, Clock, AlertTriangle } from 'lucide-react';
import type { CodeVersionMode, ReproductionRun } from '../types/contracts';
import { ClaimGraphSVG } from '../components/ClaimGraphSVG';
import { CodeTracePanel } from '../components/CodeTracePanel';
import { CollapsibleSection } from '../components/InfoTooltip';

interface WorkbenchProps {
  run: ReproductionRun;
}

export const Workbench: React.FC<WorkbenchProps> = ({ run }) => {
  const [centerTab, setCenterTab] = useState<'graph' | 'files'>('graph');
  const [selectedClaimId, setSelectedClaimId] = useState(run.paper.claims[0]?.id ?? '');
  const [selectedFilePath, setSelectedFilePath] = useState(run.files[0]?.path ?? 'src/implementation.py');
  const [codeVersion, setCodeVersion] = useState<CodeVersionMode>('diff');

  const activeFile = run.files.find((f) => f.path === selectedFilePath) || run.files[0];
  const activeClaim = run.paper.claims.find((c) => c.id === selectedClaimId) || run.paper.claims[0];

  const handleJumpToFile = (filePath: string) => {
    const exists = run.files.find((f) => f.path === filePath);
    if (exists) {
      setSelectedFilePath(exists.path);
      setCenterTab('files');
    }
  };

  return (
    <div className="grid grid-cols-1 lg:grid-cols-[24fr_50fr_26fr] gap-3.5 items-start">
      {/* Left: Paper Explorer & Symbol/Ambiguity Table */}
      <section className="flex flex-col gap-3 min-w-0">
        <div className="px-3 py-1.5 bg-[#F2EFE9] border border-[#E5E0D5] rounded-[3px] text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
          01 | Paper &amp; Claims
        </div>

        <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-3.5 space-y-2.5">
          <div className="font-editorial text-[14px] font-semibold leading-snug text-[#18181B]">
            {run.paper.title}
          </div>
          <div className="text-[11px] text-[#78716C]">
            {run.paper.authors} · {run.paper.venue} {run.paper.year}
          </div>

          <div className="pt-2 border-t border-[#EFEBE2] space-y-1.5">
            <div className="text-[10.5px] font-semibold tracking-[0.07em] uppercase text-[#78716C]">
              Extracted Claims ({run.paper.claims.length})
            </div>
            {run.paper.claims.map((c) => (
              <button
                key={c.id}
                type="button"
                onClick={() => setSelectedClaimId(c.id)}
                className={`w-full text-left p-2 rounded-[3px] border transition-colors ${
                  c.id === selectedClaimId
                    ? 'bg-[#FAF8F4] border-[#18181B]'
                    : 'bg-white border-[#EFEBE2] hover:border-[#D4CEC1]'
                }`}
              >
                <div className="flex items-center justify-between text-[11px]">
                  <span className="font-mono font-semibold text-[#18181B]">{c.code}</span>
                  <span
                    className={`font-semibold text-[10px] ${
                      c.verdict === 'VERIFIED'
                        ? 'text-[#15803D]'
                        : c.verdict === 'PARTIAL'
                          ? 'text-[#B45309]'
                          : 'text-[#C23B22]'
                    }`}
                  >
                    {c.verdict}
                  </span>
                </div>
                <div className="text-[11.5px] text-[#44403C] mt-0.5 leading-snug">{c.title}</div>
                <div className="text-[10px] font-mono text-[#78716C] mt-1 truncate">{c.equationDisplay}</div>
              </button>
            ))}
          </div>

        </div>

        <CollapsibleSection
          title="Variable Symbols"
          badge={`${run.paper.symbols.length}`}
          defaultOpen={false}
        >
          <div className="px-3.5 py-2 divide-y divide-[#EFEBE2] text-[11px]">
            {run.paper.symbols.map((sym) => (
              <div key={sym.symbol} className="py-1.5 flex items-start justify-between gap-2">
                <span className="font-mono font-semibold text-[#18181B] shrink-0">{sym.symbol}</span>
                <div className="text-right min-w-0">
                  <div className="text-[#44403C] truncate">{sym.name}</div>
                  <div className="text-[10px] font-mono text-[#78716C]">{sym.domain}</div>
                </div>
              </div>
            ))}
          </div>
        </CollapsibleSection>

        <CollapsibleSection
          title="Assumptions &amp; Gaps"
          badge={`${run.paper.ambiguities.length}`}
          defaultOpen={false}
        >
          <div className="p-3 space-y-2">
            {run.paper.ambiguities.map((amb) => (
              <div key={amb.id} className="p-2 bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] text-[11px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono font-semibold text-[#18181B]">{amb.parameter}</span>
                  {amb.resolved ? (
                    <span className="text-[10px] font-semibold text-[#15803D] inline-flex items-center gap-0.5">
                      <Check className="w-3 h-3" /> Resolved
                    </span>
                  ) : (
                    <span className="text-[10px] font-semibold text-[#B45309] inline-flex items-center gap-0.5">
                      <AlertTriangle className="w-3 h-3" /> Disclosed
                    </span>
                  )}
                </div>
                <div className="text-[#57534E] mt-1 leading-snug">{amb.sensitivityFinding}</div>
              </div>
            ))}
          </div>
        </CollapsibleSection>
      </section>

      {/* Center: Tabbed SVG Claim Graph / Full File Tree & Diff Editor */}
      <section className="flex flex-col gap-3 min-w-0">
        <div className="px-3 py-1.5 bg-[#F2EFE9] border border-[#E5E0D5] rounded-[3px] flex items-center justify-between gap-2">
          <span className="text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
            02 | Claim Map &amp; Code
          </span>
          <div className="flex items-center gap-1">
            <button
              type="button"
              onClick={() => setCenterTab('graph')}
              className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-[2px] ${
                centerTab === 'graph' ? 'bg-white text-[#18181B] border border-[#D4CEC1]' : 'text-[#57534E] hover:text-[#18181B]'
              }`}
            >
              <GitBranch className="w-3 h-3" />
              Claim Map
            </button>
            <button
              type="button"
              onClick={() => setCenterTab('files')}
              className={`inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-[2px] ${
                centerTab === 'files' ? 'bg-white text-[#18181B] border border-[#D4CEC1]' : 'text-[#57534E] hover:text-[#18181B]'
              }`}
            >
              <FileCode2 className="w-3 h-3" />
              View Code
            </button>
          </div>
        </div>

        {centerTab === 'graph' ? (
          <ClaimGraphSVG
            run={run}
            selectedClaimId={selectedClaimId}
            onSelectClaim={setSelectedClaimId}
            onJumpToFile={handleJumpToFile}
          />
        ) : (
          <div className="flex flex-col gap-3">
            <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-2.5 flex flex-wrap gap-1.5">
              {run.files.map((f) => (
                <button
                  key={f.path}
                  type="button"
                  onClick={() => setSelectedFilePath(f.path)}
                  className={`px-2.5 py-1 text-[11px] font-mono rounded-[3px] border transition-colors ${
                    f.path === selectedFilePath
                      ? 'bg-[#18181B] text-white border-[#18181B]'
                      : 'bg-[#FAF8F4] text-[#44403C] border-[#E5E0D5] hover:border-[#18181B]'
                  }`}
                >
                  {f.path}
                </button>
              ))}
            </div>
            {activeFile && (
              <CodeTracePanel
                file={activeFile}
                version={codeVersion}
                onVersionChange={setCodeVersion}
                activeStep={run.twinConfig.defaultStep}
                activeLine={
                  codeVersion === 'v1' ? activeFile.activeLineV1 ?? -1 : activeFile.activeLineV2 ?? -1
                }
                title={`FILE: ${activeFile.path} (${activeFile.role.toUpperCase()})`}
              />
            )}
          </div>
        )}

        {/* Selected Claim Evidence Inspector */}
        {activeClaim && (
          <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-4 space-y-2">
            <div className="flex items-center justify-between gap-2">
              <span className="text-[11px] font-semibold uppercase tracking-[0.07em] text-[#78716C]">
                Evidence Inspector — {activeClaim.code}
              </span>
              <span className="text-[11px] font-mono text-[#57534E]">
                {activeClaim.linkedFile} ({activeClaim.linkedLines})
              </span>
            </div>
            <p className="text-[12.5px] text-[#18181B] leading-relaxed">{activeClaim.summary}</p>
            <div className="text-[11.5px] font-mono text-[#57534E] bg-[#FAF8F4] border border-[#E5E0D5] px-3 py-2 rounded-[3px]">
              {activeClaim.ambiguityLog}
            </div>
          </div>
        )}
      </section>

      {/* Right: 7-Stage Agent Orchestrator Live Trace */}
      <section className="flex flex-col gap-3 min-w-0">
        <div className="px-3 py-1.5 bg-[#F2EFE9] border border-[#E5E0D5] rounded-[3px] text-[10.5px] font-semibold tracking-[0.06em] uppercase text-[#18181B]">
          03 | Example pipeline
        </div>

        <div className="bg-white border border-[#E5E0D5] rounded-[3px] p-3.5 space-y-3">
          {/* Budget Meter */}
          <div className="space-y-1">
            <div className="flex items-center justify-between text-[11px]">
              <span className="font-semibold text-[#18181B]">Compute Budget</span>
              <span className="font-mono text-[#57534E] tabular-nums">
                {run.elapsedSeconds}s / {run.budgetSeconds}s
              </span>
            </div>
            <div className="h-2 bg-[#EFEBE2] rounded-[2px] overflow-hidden">
              <div
                className="h-full bg-[#15803D] rounded-[2px]"
                style={{ width: `${Math.min(100, (run.elapsedSeconds / run.budgetSeconds) * 100)}%` }}
              />
            </div>
          </div>

          <div className="divide-y divide-[#EFEBE2]">
            {run.stageTrace.map((st) => (
              <div key={st.stage} className="py-2.5 space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11.5px] font-semibold text-[#18181B]">{st.label}</span>
                  <span className="text-[10px] font-mono text-[#78716C] tabular-nums inline-flex items-center gap-1 shrink-0">
                    <Clock className="w-2.5 h-2.5" />
                    {(st.elapsedMs / 1000).toFixed(1)}s
                  </span>
                </div>
                <div className="text-[10.5px] text-[#57534E] leading-snug">{st.detail}</div>
                <div className="flex items-center justify-between text-[10px] font-mono text-[#78716C]">
                  <span>{st.agentBoundary}</span>
                  <span className={st.status === 'completed' ? 'text-[#15803D] font-semibold' : 'text-[#B45309]'}>
                    {st.status.toUpperCase()}
                  </span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
};
