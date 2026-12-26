import React, { useState } from 'react';
import { ChevronDown, ChevronRight, Info } from 'lucide-react';

interface InfoTooltipProps {
  text: string;
  label?: string;
}

/**
 * Compact inline info icon that explains technical terms on hover or focus
 * without cluttering the main interface with long paragraphs.
 */
export const InfoTooltip: React.FC<InfoTooltipProps> = ({ text, label = 'More info' }) => {
  const [open, setOpen] = useState(false);

  return (
    <span
      className="relative inline-flex items-center align-middle"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        aria-label={label}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="inline-flex items-center justify-center p-0.5 rounded-full text-[#78716C] hover:text-[#18181B] focus:outline-none focus:ring-1 focus:ring-[#18181B]/30"
      >
        <Info className="w-3.5 h-3.5" />
      </button>
      {open && (
        <span
          role="tooltip"
          className="absolute bottom-full left-1/2 -translate-x-1/2 mb-1.5 z-50 w-56 rounded-[3px] bg-[#151719] border border-[#2C3136] px-2.5 py-2 text-[11px] font-normal normal-case tracking-normal leading-snug text-[#E7E5E4] shadow-lg pointer-events-none"
        >
          {text}
        </span>
      )}
    </span>
  );
};

interface CollapsibleSectionProps {
  title: string;
  subtitle?: string;
  badge?: string;
  defaultOpen?: boolean;
  children: React.ReactNode;
  className?: string;
  printAlwaysOpen?: boolean;
}

/**
 * Progressive-disclosure panel that keeps technical details one click away
 * for researchers and reviewers while keeping the default view calm and readable.
 */
export const CollapsibleSection: React.FC<CollapsibleSectionProps> = ({
  title,
  subtitle,
  badge,
  defaultOpen = false,
  children,
  className = '',
  printAlwaysOpen = false,
}) => {
  const [open, setOpen] = useState(defaultOpen);

  return (
    <div
      className={`bg-white border border-[#E5E0D5] rounded-[3px] shadow-[0_1px_2px_rgba(24,24,27,0.04)] overflow-hidden ${className}`}
    >
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((prev) => !prev)}
        className="w-full px-3.5 py-2.5 bg-[#FAF8F4] hover:bg-[#F2EFE9] border-b border-transparent aria-expanded:border-[#E5E0D5] flex items-center justify-between gap-2 text-left transition-colors"
      >
        <div className="flex items-center gap-2 min-w-0">
          {open ? (
            <ChevronDown className="w-3.5 h-3.5 text-[#57534E] shrink-0" />
          ) : (
            <ChevronRight className="w-3.5 h-3.5 text-[#57534E] shrink-0" />
          )}
          <div className="min-w-0">
            <span className="text-[11.5px] font-semibold text-[#18181B]">{title}</span>
            {subtitle && (
              <span className="hidden sm:inline text-[11px] text-[#78716C] ml-2">{subtitle}</span>
            )}
          </div>
        </div>
        {badge && (
          <span className="shrink-0 px-2 py-0.5 text-[10px] font-mono text-[#57534E] bg-white border border-[#E5E0D5] rounded-[2px]">
            {badge}
          </span>
        )}
      </button>

      <div className={`${open ? 'block' : 'hidden'} ${printAlwaysOpen ? 'print:block' : ''}`}>
        {children}
      </div>
    </div>
  );
};
