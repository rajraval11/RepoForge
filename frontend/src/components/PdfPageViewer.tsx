import React from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import type { PaperIR } from '../types/contracts';

interface PdfPageViewerProps {
  paper: PaperIR;
  currentPage: number;
  onPageChange: (page: number) => void;
  activeClaimId: string;
  onSelectClaim: (claimId: string) => void;
}

export const PdfPageViewer: React.FC<PdfPageViewerProps> = ({
  paper,
  currentPage,
  onPageChange,
  activeClaimId,
  onSelectClaim,
}) => {
  // Find exact page content or closest authored page preview
  const pageContent =
    paper.pages.find((p) => p.pageNumber === currentPage) ||
    paper.pages.reduce((best, p) =>
      Math.abs(p.pageNumber - currentPage) < Math.abs(best.pageNumber - currentPage) ? p : best,
    );

  const isHighlighted = (column: 'left' | 'right') => {
    if (!pageContent?.equationCallout) return false;
    return (
      pageContent.equationCallout.column === column &&
      (pageContent.equationCallout.anchorClaimId === activeClaimId ||
        pageContent.highlightClaimId === activeClaimId)
    );
  };

  return (
    <div className="flex flex-col bg-white border border-[#E5E0D5] rounded-[3px] overflow-hidden">
      <div className="flex items-center justify-between gap-2 px-3 py-2 bg-[#FAF8F4] border-b border-[#E5E0D5]">
        <div className="text-[11px] font-semibold tracking-wide text-[#18181B] truncate">
          PDF SOURCE <span className="text-[#78716C] font-normal">• {paper.filename}</span>
        </div>
        <span className="text-[10px] font-mono text-[#78716C] whitespace-nowrap shrink-0">
          Page {currentPage} of {paper.totalPages}
        </span>
      </div>

      {/* Page stepper */}
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-[#EFEBE2] bg-white">
        <button
          type="button"
          aria-label="Previous page"
          disabled={currentPage <= 1}
          onClick={() => onPageChange(Math.max(1, currentPage - 1))}
          className="p-1 text-[#57534E] hover:text-[#18181B] disabled:opacity-35 rounded hover:bg-[#F2EFE9] transition-colors"
        >
          <ChevronLeft className="w-3.5 h-3.5" />
        </button>
        <span className="text-[11px] font-medium text-[#57534E] tabular-nums">
          Page {currentPage} of {paper.totalPages}
        </span>
        <button
          type="button"
          aria-label="Next page"
          disabled={currentPage >= paper.totalPages}
          onClick={() => onPageChange(Math.min(paper.totalPages, currentPage + 1))}
          className="p-1 text-[#57534E] hover:text-[#18181B] disabled:opacity-35 rounded hover:bg-[#F2EFE9] transition-colors"
        >
          <ChevronRight className="w-3.5 h-3.5" />
        </button>
      </div>

      {/* Paper Sheet Preview */}
      <div className="p-3 bg-[#FAF8F4]">
        <div className="bg-white border border-[#E5E0D5] shadow-[0_1px_4px_rgba(24,24,27,0.06)] p-3.5 font-editorial text-[#18181B]">
          <div className="text-center border-b border-[#EFEBE2] pb-2 mb-2.5">
            <div className="text-[10.5px] font-semibold leading-snug">{pageContent?.heading || paper.title}</div>
            <div className="text-[8px] text-[#78716C] mt-0.5 truncate">
              {paper.authors} · {paper.venue} {paper.year}
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2.5 text-[7.8px] leading-[1.45] text-[#44403C]">
            {/* Left Academic Column */}
            <div className="space-y-1.5">
              {(pageContent?.leftColumn || [paper.abstract]).map((para, idx) => (
                <p
                  key={idx}
                  className={idx === 0 && para.length < 32 ? 'font-semibold text-[#18181B] text-[8.5px]' : ''}
                >
                  {para}
                </p>
              ))}
            </div>

            {/* Right Academic Column */}
            <div className="space-y-1.5">
              {(pageContent?.rightColumn || []).map((para, idx) => {
                const isFirstHeading = idx === 0 && para.length < 32;
                const highlightBox = idx === 1 && isHighlighted('right');
                return (
                  <p
                    key={idx}
                    className={
                      isFirstHeading
                        ? 'font-semibold text-[#18181B] text-[8.5px]'
                        : highlightBox
                          ? 'bg-[#FEF3C7]/75 border border-[#D99B26]/55 px-1.5 py-1 rounded-[2px] text-[#18181B]'
                          : ''
                    }
                  >
                    {para}
                  </p>
                );
              })}

              {pageContent?.equationCallout && pageContent.equationCallout.column === 'right' && (
                <button
                  type="button"
                  onClick={() => onSelectClaim(pageContent.equationCallout!.anchorClaimId)}
                  className={`w-full text-left mt-1 px-1.5 py-1.5 rounded-[2px] border transition-colors cursor-pointer ${
                    isHighlighted('right')
                      ? 'bg-[#FEF3C7] border-[#D99B26] text-[#18181B]'
                      : 'bg-[#FAF8F4] border-[#E5E0D5] hover:border-[#D99B26]'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-1 font-mono text-[6.8px] leading-tight font-medium">
                    <span>{pageContent.equationCallout.rendered}</span>
                    <span className="text-[#B45309] shrink-0">({pageContent.equationCallout.label})</span>
                  </div>
                </button>
              )}
            </div>
          </div>

          <div className="mt-2.5 pt-1.5 border-t border-[#EFEBE2] flex items-center justify-between text-[7.5px] font-sans text-[#78716C]">
            <span>{pageContent?.sectionLabel || 'Section Preview'}</span>
            <span>p. {currentPage}</span>
          </div>
        </div>
      </div>
    </div>
  );
};
