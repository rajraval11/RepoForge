import React, { useState } from 'react';
import type { ReproductionRun } from '../types/contracts';
import { Network, ZoomIn, ZoomOut, RotateCcw } from 'lucide-react';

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

  const claims = run.paper.claims;
  const spec = run.files.find(f=>f.role==='spec')?.path;
  const rowHeight = 85;
  const height = 40 + claims.length * rowHeight;
  const width = 940;

  return (
    <section className="panel demo-map">
      <div className="row">
        <h2><Network/>Claim map</h2>
        <div className="demo-pager">
          <button className="icon-btn" aria-label="Zoom out graph" disabled={zoom<=0.75} onClick={()=>setZoom(z=>Math.max(.75,z-.125))}><ZoomOut size={16}/></button>
          <span>{Math.round(zoom*100)}%</span>
          <button className="icon-btn" aria-label="Zoom in graph" disabled={zoom>=1.5} onClick={()=>setZoom(z=>Math.min(1.5,z+.125))}><ZoomIn size={16}/></button>
          <button className="icon-btn" aria-label="Reset zoom" onClick={()=>setZoom(1)}><RotateCcw size={15}/></button>
        </div>
      </div>
      <p className="muted">Select a claim to follow its evidence. Select a file to inspect the code below.</p>
      <div className="compact-claims">
        {claims.map(c=><article key={c.id}>
          <button aria-pressed={c.id===selectedClaimId} onClick={()=>onSelectClaim(c.id)}>
            <small>{c.code} · Page {c.pageNumber} · {c.verdict.toLowerCase()}</small>
            <strong>{c.title}</strong>
            <span>{c.equationDisplay}</span>
          </button>
          {c.id===selectedClaimId&&<div>
            <button className="text-link" onClick={()=>onJumpToFile(c.linkedFile)}>{c.linkedFile} · {c.linkedLines}</button>
            <small>{run.tests.find(t=>t.id===c.linkedTestId)?.name}</small>
          </div>}
        </article>)}
      </div>
      <div className="overflow-auto rf-scroll">
        <div
          style={{ minWidth:width*zoom, width: zoom===1 ? '100%' : `${Math.round(width * zoom)}px` }}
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
                fill="#627490"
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
                      : { bg: '#F2EFE9', stroke: '#627490', text: '#415a7e' };

              const edgeColor = selected ? '#182b4b' : '#b1c4dc';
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
                      rx="9"
                      fill={selected ? '#eaf1ff' : '#FFFFFF'}
                      stroke={selected ? '#315bea' : '#d6e1f1'}
                      strokeWidth={selected ? 1.6 : 1}
                    />
                    <text x="22" y={y + 20} fontSize="10.5" fontWeight="700" fill="#182b4b" fontFamily="JetBrains Mono, monospace">
                      {claim.code}
                    </text>
                    <text x="22" y={y + 36} fontSize="10" fill="#415a7e" fontFamily="DM Sans, sans-serif">
                      {claim.title.length > 20 ? claim.title.slice(0, 20) + '…' : claim.title}
                    </text>
                    <text x="22" y={y + 52} fontSize="9.5" fill="#627490" fontFamily="JetBrains Mono, monospace">
                      p.{claim.pageNumber}, col {claim.column}
                    </text>
                  </g>

                  {/* Node 2: Equation */}
                  <g onClick={() => onSelectClaim(claim.id)} style={{ cursor: 'pointer' }}>
                    <rect x="176" y={y} width="160" height="64" rx="9" fill="#FFFFFF" stroke="#d6e1f1" />
                    <text x="186" y={y + 20} fontSize="9.5" fontWeight="600" fill="#315bea" fontFamily="DM Sans, sans-serif">
                      {claim.equationLabel}
                    </text>
                    <text x="186" y={y + 42} fontSize="9.5" fill="#182b4b" fontFamily="JetBrains Mono, monospace">
                      {claim.equationDisplay.length > 22
                        ? claim.equationDisplay.slice(0, 22) + '…'
                        : claim.equationDisplay}
                    </text>
                  </g>

                  {/* Node 3: Frozen Interface */}
                  <g onClick={() => {onSelectClaim(claim.id);onJumpToFile(spec??claim.linkedFile)}} style={{ cursor: 'pointer' }}>
                    <rect x="354" y={y} width="152" height="64" rx="9" fill="#eef3ff" stroke="#d4e2ff" />
                    <text x="364" y={y + 24} fontSize="9.5" fontWeight="600" fill="#182b4b" fontFamily="JetBrains Mono, monospace">
                      {spec??'Inline interface'}
                    </text>
                    <text x="364" y={y + 44} fontSize="9" fill="#627490" fontFamily="DM Sans, sans-serif">
                      {spec?'Fixed interface':'Included in code'}
                    </text>
                  </g>

                  {/* Node 4: Code Location */}
                  <g onClick={() => {onSelectClaim(claim.id);onJumpToFile(claim.linkedFile)}} style={{ cursor: 'pointer' }}>
                    <rect x="524" y={y} width="144" height="64" rx="9" fill="#152b54" stroke="#193263" />
                    <text x="534" y={y + 25} fontSize="9.5" fill="#f4f8ff" fontFamily="JetBrains Mono, monospace">
                      {claim.linkedFile.replace('src/', '').replace('tests/', '')}
                    </text>
                    <text x="534" y={y + 44} fontSize="9" fill="#88ffdd" fontFamily="JetBrains Mono, monospace">
                      Lines {claim.linkedLines}
                    </text>
                  </g>

                  {/* Node 5: 3-Tier Test */}
                  <g onClick={() => onSelectClaim(claim.id)} style={{ cursor: 'pointer' }}>
                    <rect x="686" y={y} width="126" height="64" rx="9" fill="#FFFFFF" stroke="#d6e1f1" />
                    <text x="696" y={y + 22} fontSize="9.5" fontWeight="600" fill="#415a7e" fontFamily="DM Sans, sans-serif">
                      Tier {test?.tier} check
                    </text>
                    <text x="696" y={y + 40} fontSize="8.8" fill="#182b4b" fontFamily="JetBrains Mono, monospace">
                      {(test?.name || 'test_oracle').slice(0, 17)}
                    </text>
                    <text x="696" y={y + 54} fontSize="8.8" fill="#627490" fontFamily="JetBrains Mono, monospace">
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
                      rx="9"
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
    </section>
  );
};
