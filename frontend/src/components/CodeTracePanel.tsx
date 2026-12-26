import React from 'react';
import type { CodeFileEntry, CodeVersionMode } from '../types/contracts';

interface CodeTracePanelProps {
  file: CodeFileEntry;
  version: CodeVersionMode;
  onVersionChange: (v: CodeVersionMode) => void;
  activeStep: number;
  activeLine: number;
  title?: string;
}

function renderPythonLine(text: string): React.ReactNode {
  // Lightweight safe token coloring without dangerouslySetInnerHTML
  const parts = text.split(/(\b(?:def|return|from|import|class|assert|for|in|if|else|self|True|False|None|and|or)\b|#.*$)/g);
  return parts.map((part, idx) => {
    if (!part) return null;
    if (part.startsWith('#')) {
      return (
        <span key={idx} className="text-[#78716C] italic">
          {part}
        </span>
      );
    }
    if (/^(def|return|from|import|class|assert|for|in|if|else)$/.test(part)) {
      return (
        <span key={idx} className="text-[#EAB949]">
          {part}
        </span>
      );
    }
    if (/^(self|True|False|None)$/.test(part)) {
      return (
        <span key={idx} className="text-[#93C5FD]">
          {part}
        </span>
      );
    }
    return <span key={idx}>{part}</span>;
  });
}

export const CodeTracePanel: React.FC<CodeTracePanelProps> = ({
  file,
  version,
  onVersionChange,
  activeStep,
  activeLine,
  title,
}) => {
  const startOffset = file.startLineOffset ?? 1;
  const v1Lines = file.v1Code.split('\n');
  const v2Lines = file.v2Code.split('\n');

  const note = version === 'v1' ? file.annotationV1 : file.annotationV2;
  const heading = title ?? `CODE ALIGNMENT TRACE — LINKED TO STEP t=${activeStep}`;

  return (
    <div className="bg-white border border-[#E5E0D5] rounded-[3px] overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 bg-[#FAF8F4] border-b border-[#E5E0D5]">
        <div className="text-[11px] font-semibold tracking-wider uppercase text-[#18181B]">
          {heading}
        </div>
        <div className="flex items-center gap-1 bg-[#F2EFE9] p-0.5 rounded-[3px] border border-[#E5E0D5]">
          {(
            [
              { id: 'v2', label: 'v2 Repaired' },
              { id: 'v1', label: 'v1 Buggy' },
              { id: 'diff', label: 'Unified Diff' },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => onVersionChange(tab.id)}
              className={`px-2 py-0.5 text-[10.5px] font-medium rounded-[2px] transition-colors whitespace-nowrap shrink-0 ${
                version === tab.id
                  ? tab.id === 'v1'
                    ? 'bg-[#FEE2E2] text-[#C23B22]'
                    : 'bg-white text-[#18181B] shadow-[0_1px_1px_rgba(0,0,0,0.06)]'
                  : 'text-[#57534E] hover:text-[#18181B]'
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>
      </div>

      {/* Dark matte charcoal code surface */}
      <div className="bg-[#151719] font-mono text-[11.5px] leading-[1.65] overflow-x-auto rf-scroll-dark">
        {version === 'diff' ? (
          <div className="py-2">
            {Array.from({ length: Math.max(v1Lines.length, v2Lines.length) }).map((_, i) => {
              const lineNo = startOffset + i;
              const l1 = v1Lines[i];
              const l2 = v2Lines[i];
              if (l1 === l2) {
                return (
                  <div key={i} className="flex px-3 text-[#D6D3D1]">
                    <span className="w-8 shrink-0 text-[#57534E] select-none tabular-nums">{lineNo}</span>
                    <span className="w-4 shrink-0 text-[#57534E] select-none"> </span>
                    <span className="whitespace-pre">{renderPythonLine(l2 ?? '')}</span>
                  </div>
                );
              }
              return (
                <React.Fragment key={i}>
                  {l1 !== undefined && (
                    <div className="flex px-3 bg-[#C23B22]/20 text-[#FCA5A5]">
                      <span className="w-8 shrink-0 text-[#C23B22] select-none tabular-nums">{lineNo}</span>
                      <span className="w-4 shrink-0 text-[#EF4444] select-none">-</span>
                      <span className="whitespace-pre">{l1}</span>
                    </div>
                  )}
                  {l2 !== undefined && (
                    <div className="flex px-3 bg-[#15803D]/25 text-[#86EFAC]">
                      <span className="w-8 shrink-0 text-[#22C55E] select-none tabular-nums">{lineNo}</span>
                      <span className="w-4 shrink-0 text-[#22C55E] select-none">+</span>
                      <span className="whitespace-pre">{l2}</span>
                    </div>
                  )}
                </React.Fragment>
              );
            })}
          </div>
        ) : (
          <div className="py-2">
            {(version === 'v1' ? v1Lines : v2Lines).map((line, i) => {
              const lineNo = startOffset + i;
              const isActive = lineNo === activeLine;
              const showNote = note && note.line === lineNo;
              const activeBg =
                version === 'v1' ? 'bg-[#C23B22]/22 border-y border-[#EF4444]/35' : 'bg-[#15803D]/24 border-y border-[#22C55E]/35';

              return (
                <div
                  key={i}
                  className={`px-3 py-0.5 ${isActive ? activeBg : 'text-[#E5E0D5]'}`}
                >
                  <div className="flex items-start min-w-0">
                    <span
                      className={`w-8 shrink-0 select-none tabular-nums ${
                        isActive ? (version === 'v1' ? 'text-[#F87171]' : 'text-[#4ADE80]') : 'text-[#57534E]'
                      }`}
                    >
                      {lineNo}
                    </span>
                    <span className="whitespace-pre text-[#E7E5E4]">{renderPythonLine(line)}</span>
                  </div>
                  {showNote && (
                    <div className="ml-8 mt-1 mb-0.5">
                      <span
                        className={`inline-block px-2 py-0.5 rounded-[2px] text-[10px] font-sans font-medium ${
                          note.tone === 'crimson'
                            ? 'bg-[#C23B22]/30 text-[#FCA5A5] border border-[#EF4444]/40'
                            : 'bg-[#15803D]/30 text-[#86EFAC] border border-[#22C55E]/40'
                        }`}
                      >
                        {note.text}
                      </span>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
};
