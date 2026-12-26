import React, { useState } from 'react';
import type { ReproductionRun } from '../types/contracts';
import { ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';

interface ClaimGraphSVGProps {
  run: ReproductionRun;
  selectedClaimId: string;
  onSelectClaim: (claimId: string) => void;
  onJumpToFile: (filePath: string) => void;
}

export const ClaimGraphSVG: React.FC<ClaimGraphSVGProps> = ({
  run,
  selectedClaimId,
  onSelectClaim,
  onJumpToFile,
}) => {
  const [zoom, setZoom] = useState(1);

  const claims = run.paper.claims.slice(0, 4);
  const rowHeight = 98;
  const height = Math.max(260, 76 + claims.length * rowHeight);
  const width = 940;

  return (
    <div className="flex flex-col bg-white border border-[#E5E0D5] rounded-[3px] overflow-hidden">
      <div className="flex items-center justify-between px-3.5 py-2 bg-[#FAF8F4] border-b border-[#E5E0D5]">
        <div className="text-[11px] font-semibold tracking-wider uppercase text-[#18181B]">
          Scientific Claim Graph (SVG DAG)
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            aria-label="Zoom out graph"
            onClick={() => setZoom((z) => Math.max(0.75, Number((z - 0.1).toFixed(2))))}
            className="p-1 text-[#57534E] hover:text-[#18181B] border border-[#E5E0D5] bg-white rounded-[2px]"
          >
            <ZoomOut className="w-3.5 h-3.5" />
          </button>
          <span className="px-2 text-[11px] font-mono text-[#57534E] tabular-nums">{Math.round(zoom * 100)}%</span>
          <button
            type="button"
            aria-label="Zoom in graph"
            onClick={() => setZoom((z) => Math.min(1.4, Number((z + 0.1).toFixed(2))))}
            className="p-1 text-[#57534E] hover:text-[#18181B] border border-[#E5E0D5] bg-white rounded-[2px]"
          >
            <ZoomIn className="w-3.5 h-3.5" />
          </button>
          <button
            type="button"
            aria-label="Reset graph zoom"
            onClick={() => setZoom(1)}
            className="p-1 text-[#57534E] hover:text-[#18181B] border border-[#E5E0D5] bg-white rounded-[2px]"
          >
            <RotateCcw className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>

      <div className="overflow-auto p-3 bg-[#FAF8F4]/50 rf-scroll">
        <div
          style={{ width: zoom === 1 ? '100%' : `${Math.round(width * zoom)}px` }}
          className="transition-all duration-150"
        >
          <svg
            viewBox={`0 0 ${width} ${height}`}
            className="w-full h-auto block"
            role="img"
            aria-label="Interactive Scientific Claim Verification Graph"
          >
            {/* Column Headers */}
            {[
              { x: 14, label: 'PAPER CLAIM' },
              { x: 178, label: 'EQUATION' },
              { x: 358, label: 'FROZEN INTERFACE' },
              { x: 528, label: 'CODE LOCATION' },
              { x: 690, label: '3-TIER TEST' },
              { x: 834, label: 'VERDICT' },
            ].map((col) => (
              <text
                key={col.label}
                x={col.x}
                y={22}
                fontSize="10"
                fontWeight="600"
                letterSpacing="0.08em"
                fill="#78716C"
                fontFamily="DM Sans, sans-serif"
              >
                {col.label}
              </text>
            ))}

            {claims.map((claim, idx) => {
              const y = 44 + idx * rowHeight;
              const midY = y + 32;
              const selected = claim.id === selectedClaimId;
              const test = run.tests.find((t) => t.id === claim.linkedTestId) || run.tests[0];
              const verdictColors =
                claim.verdict === 'VERIFIED'
                  ? { bg: '#DCFCE7', stroke: '#15803D', text: '#15803D' }
                  : claim.verdict === 'PARTIAL'
                    ? { bg: '#FEF3C7', stroke: '#B45309', text: '#B45309' }
                    : claim.verdict === 'CONTRADICTED'
                      ? { bg: '#FEE2E2', stroke: '#C23B22', text: '#C23B22' }
                      : { bg: '#F2EFE9', stroke: '#78716C', text: '#57534E' };

              const edgeColor = selected ? '#18181B' : '#C9C2B3';
              const edgeWidth = selected ? 1.8 : 1.2;

              return (
                <g key={claim.id}>
                  {/* Connectors */}
                  <line x1="158" y1={midY} x2="176" y2={midY} stroke={edgeColor} strokeWidth={edgeWidth} />
                  <line x1="336" y1={midY} x2="354" y2={midY} stroke={edgeColor} strokeWidth={edgeWidth} />
                  <line x1="506" y1={midY} x2="524" y2={midY} stroke={edgeColor} strokeWidth={edgeWidth} />
                  <line x1="668" y1={midY} x2="686" y2={midY} stroke={edgeColor} strokeWidth={edgeWidth} />
                  <line x1="812" y1={midY} x2="830" y2={midY} stroke={edgeColor} strokeWidth={edgeWidth} />

                  {/* Node 1: Paper Claim */}
                  <g onClick={() => onSelectClaim(claim.id)} style={{ cursor: 'pointer' }}>
                    <rect
                      x="12"
                      y={y}
                      width="146"
                      height="64"
                      rx="3"
                      fill={selected ? '#FEF3C7' : '#FFFFFF'}
                      stroke={selected ? '#D99B26' : '#E5E0D5'}
                      strokeWidth={selected ? 1.6 : 1}
                    />
                    <text x="22" y={y + 20} fontSize="10.5" fontWeight="700" fill="#18181B" fontFamily="JetBrains Mono, monospace">
                      {claim.code}
                    </text>
                    <text x="22" y={y + 36} fontSize="10" fill="#57534E" fontFamily="DM Sans, sans-serif">
                      {claim.title.length > 20 ? claim.title.slice(0, 20) + '…' : claim.title}
                    </text>
                    <text x="22" y={y + 52} fontSize="9.5" fill="#78716C" fontFamily="JetBrains Mono, monospace">
                      p.{claim.pageNumber}, col {claim.column}
                    </text>
                  </g>

                  {/* Node 2: Equation */}
                  <g onClick={() => onSelectClaim(claim.id)} style={{ cursor: 'pointer' }}>
                    <rect x="176" y={y} width="160" height="64" rx="3" fill="#FFFFFF" stroke="#E5E0D5" />
                    <text x="186" y={y + 20} fontSize="9.5" fontWeight="600" fill="#B45309" fontFamily="DM Sans, sans-serif">
                      {claim.equationLabel}
                    </text>
                    <text x="186" y={y + 42} fontSize="9.5" fill="#18181B" fontFamily="JetBrains Mono, monospace">
                      {claim.equationDisplay.length > 22
                        ? claim.equationDisplay.slice(0, 22) + '…'
                        : claim.equationDisplay}
                    </text>
                  </g>

                  {/* Node 3: Frozen Interface */}
                  <g onClick={() => onJumpToFile('spec/interface.py')} style={{ cursor: 'pointer' }}>
                    <rect x="354" y={y} width="152" height="64" rx="3" fill="#FAF8F4" stroke="#D4CEC1" />
                    <text x="364" y={y + 24} fontSize="9.5" fontWeight="600" fill="#18181B" fontFamily="JetBrains Mono, monospace">
                      spec/interface.py
                    </text>
                    <text x="364" y={y + 44} fontSize="9" fill="#78716C" fontFamily="DM Sans, sans-serif">
                      SHA-256 Frozen Contract
                    </text>
                  </g>

                  {/* Node 4: Code Location */}
                  <g onClick={() => onJumpToFile(claim.linkedFile)} style={{ cursor: 'pointer' }}>
                    <rect x="524" y={y} width="144" height="64" rx="3" fill="#1B1E21" stroke="#2C3136" />
                    <text x="534" y={y + 25} fontSize="9.5" fill="#E7E5E4" fontFamily="JetBrains Mono, monospace">
                      {claim.linkedFile.replace('src/', '').replace('tests/', '')}
                    </text>
                    <text x="534" y={y + 44} fontSize="9" fill="#4ADE80" fontFamily="JetBrains Mono, monospace">
                      Lines {claim.linkedLines}
                    </text>
                  </g>

                  {/* Node 5: 3-Tier Test */}
                  <g onClick={() => onSelectClaim(claim.id)} style={{ cursor: 'pointer' }}>
                    <rect x="686" y={y} width="126" height="64" rx="3" fill="#FFFFFF" stroke="#E5E0D5" />
                    <text x="696" y={y + 22} fontSize="9.5" fontWeight="600" fill="#57534E" fontFamily="DM Sans, sans-serif">
                      Tier {test?.tier || 1} Oracle
                    </text>
                    <text x="696" y={y + 40} fontSize="8.8" fill="#18181B" fontFamily="JetBrains Mono, monospace">
                      {(test?.name || 'test_oracle').slice(0, 17)}
                    </text>
                    <text x="696" y={y + 54} fontSize="8.8" fill="#78716C" fontFamily="JetBrains Mono, monospace">
                      {test?.residual || 'OK'}
                    </text>
                  </g>

                  {/* Node 6: Verdict Pill */}
                  <g>
                    <rect
                      x="830"
                      y={y + 18}
                      width="94"
                      height="28"
                      rx="3"
                      fill={verdictColors.bg}
                      stroke={verdictColors.stroke}
                      strokeWidth="0.9"
                    />
                    <text
                      x="877"
                      y={y + 36}
                      textAnchor="middle"
                      fontSize="9.5"
                      fontWeight="700"
                      fill={verdictColors.text}
                      fontFamily="DM Sans, sans-serif"
                    >
                      {claim.verdict}
                    </text>
                  </g>
                </g>
              );
            })}
          </svg>
        </div>
      </div>
    </div>
  );
};
