import React from 'react';
import {
  Box,
  FileBarChart2,
  FileCode2,
  FlaskConical,
  FolderKanban,
  PanelLeftClose,
  PanelLeftOpen,
  Settings,
  X,
} from 'lucide-react';
import type { WorkspaceTab } from '../types/contracts';

export interface NavItem {
  id: WorkspaceTab;
  label: string;
  description: string;
}

const TAB_ICONS: Record<WorkspaceTab, React.ComponentType<{ className?: string }>> = {
  launchpad: FolderKanban,
  workbench: FileCode2,
  'digital-twin': Box,
  'lab-bench': FlaskConical,
  'passport-arena': FileBarChart2,
};

interface SidebarProps {
  items: NavItem[];
  activeTab: WorkspaceTab;
  onSelectTab: (tab: WorkspaceTab) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onOpenSettings: () => void;
}

export const Sidebar: React.FC<SidebarProps> = ({
  items,
  activeTab,
  onSelectTab,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onOpenSettings,
}) => {
  const handleSelect = (tab: WorkspaceTab) => {
    onSelectTab(tab);
    onCloseMobile();
  };

  const renderContent = (isDrawer: boolean) => {
    const isCollapsed = isDrawer ? false : collapsed;

    return (
      <div className="flex flex-col h-full bg-white border-r border-[#E5E0D5] select-none">
        {/* Brand Header */}
        <div
          className={`h-14 border-b border-[#E5E0D5] flex items-center shrink-0 ${
            isCollapsed ? 'justify-center px-2' : 'justify-between px-4'
          }`}
        >
          <div className="flex items-center gap-2.5 min-w-0">
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              fill="none"
              aria-hidden="true"
              className="shrink-0"
            >
              <path
                d="M3 8.5h15.5L21 6.5v3.5c0 1.4-1.1 2.5-2.5 2.5H15l1.2 4.5H7.8L9 12.5H5.5L3 8.5Z"
                fill="#57534E"
              />
              <path d="M5 17.5h14v2H5v-2Z" fill="#18181B" />
              <path d="M3 8.5h12.5" stroke="#D99B26" strokeWidth="1.4" />
            </svg>
            {!isCollapsed && (
              <div className="min-w-0 leading-tight">
                <div className="text-[14.5px] font-bold tracking-tight text-[#18181B] whitespace-nowrap">
                  ReproForge AI v2
                </div>
                <div className="text-[9.5px] font-mono uppercase tracking-[0.06em] text-[#78716C] whitespace-nowrap">
                  Paper-to-Code Lab
                </div>
              </div>
            )}
          </div>

          {isDrawer && (
            <button
              type="button"
              aria-label="Close navigation menu"
              onClick={onCloseMobile}
              className="p-1.5 rounded-[3px] text-[#57534E] hover:text-[#18181B] hover:bg-[#F2EFE9]"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        {/* Navigation Links */}
        <nav aria-label="Primary navigation" className="flex-1 py-3 px-2 space-y-1 overflow-y-auto">
          {!isCollapsed && (
            <div className="px-2.5 pb-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#78716C]">
              Workspaces
            </div>
          )}
          {items.map((item) => {
            const Icon = TAB_ICONS[item.id];
            const isActive = activeTab === item.id;
            return (
              <div key={item.id} className="relative group">
                <button
                  type="button"
                  onClick={() => handleSelect(item.id)}
                  aria-current={isActive ? 'page' : undefined}
                  aria-label={item.label}
                  className={`relative w-full flex items-center rounded-[3px] transition-colors ${
                    isCollapsed ? 'justify-center p-2.5' : 'gap-2.5 px-2.5 py-2'
                  } ${
                    isActive
                      ? 'bg-[#FAF8F4] text-[#18181B] font-semibold border border-[#E5E0D5] shadow-[0_1px_2px_rgba(24,24,27,0.03)]'
                      : 'text-[#57534E] hover:text-[#18181B] hover:bg-[#F6F4EF] border border-transparent font-medium'
                  }`}
                >
                  {isActive && (
                    <span
                      aria-hidden="true"
                      className="absolute left-0 top-1.5 bottom-1.5 w-[2.5px] rounded-r bg-[#15803D]"
                    />
                  )}
                  <Icon
                    className={`w-4 h-4 shrink-0 ${
                      isActive ? 'text-[#15803D]' : 'text-[#57534E]'
                    }`}
                  />
                  {!isCollapsed && (
                    <span className="text-[13px] truncate">{item.label}</span>
                  )}
                </button>

                {/* Tooltip shown only when collapsed on desktop */}
                {isCollapsed && (
                  <span
                    role="tooltip"
                    className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 px-2.5 py-1 rounded-[3px] bg-[#151719] text-[#F6F4EF] text-[11.5px] font-medium whitespace-nowrap shadow-lg border border-[#2C3136]"
                  >
                    {item.label}
                  </span>
                )}
              </div>
            );
          })}
          <div className="pt-2 mt-2 border-t border-[#EFEBE2] space-y-1">
            <div className="relative group">
              <button
                type="button"
                onClick={() => {
                  onOpenSettings();
                  if (isDrawer) onCloseMobile();
                }}
                aria-label="Engine Settings"
                className={`w-full flex items-center rounded-[3px] text-[#57534E] hover:text-[#18181B] hover:bg-[#F6F4EF] border border-transparent font-medium transition-colors ${
                  isCollapsed ? 'justify-center p-2.5' : 'gap-2.5 px-2.5 py-2'
                }`}
              >
                <Settings className="w-4 h-4 shrink-0 text-[#57534E]" />
                {!isCollapsed && (
                  <span className="text-[13px] truncate">Settings</span>
                )}
              </button>
              {isCollapsed && (
                <span
                  role="tooltip"
                  className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 px-2.5 py-1 rounded-[3px] bg-[#151719] text-[#F6F4EF] text-[11.5px] font-medium whitespace-nowrap shadow-lg border border-[#2C3136]"
                >
                  Settings
                </span>
              )}
            </div>

            {!isDrawer && (
              <div className="relative group">
                <button
                  type="button"
                  onClick={onToggleCollapse}
                  aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
                  className={`w-full flex items-center rounded-[3px] text-[#57534E] hover:text-[#18181B] hover:bg-[#F6F4EF] border border-transparent font-medium transition-colors ${
                    isCollapsed ? 'justify-center p-2.5' : 'gap-2.5 px-2.5 py-2'
                  }`}
                >
                  {isCollapsed ? (
                    <PanelLeftOpen className="w-4 h-4 shrink-0 text-[#57534E]" />
                  ) : (
                    <>
                      <PanelLeftClose className="w-4 h-4 shrink-0 text-[#57534E]" />
                      <span className="text-[13px] truncate">Collapse</span>
                    </>
                  )}
                </button>
                {isCollapsed && (
                  <span
                    role="tooltip"
                    className="pointer-events-none opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity absolute left-full top-1/2 -translate-y-1/2 ml-2.5 z-50 px-2.5 py-1 rounded-[3px] bg-[#151719] text-[#F6F4EF] text-[11.5px] font-medium whitespace-nowrap shadow-lg border border-[#2C3136]"
                  >
                    Expand sidebar
                  </span>
                )}
              </div>
            )}
          </div>
        </nav>
      </div>
    );
  };

  return (
    <>
      {/* Desktop Persistent Collapsible Sidebar */}
      <aside
        className={`hidden lg:flex flex-col shrink-0 sticky top-0 h-screen z-30 transition-[width] duration-200 ease-out no-print ${
          collapsed ? 'w-[64px]' : 'w-[228px]'
        }`}
      >
        {renderContent(false)}
      </aside>

      {/* Mobile Slide-Out Drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden flex no-print"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-black/35"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <aside className="relative w-[264px] max-w-[82vw] h-full shadow-2xl z-10">
            {renderContent(true)}
          </aside>
        </div>
      )}
    </>
  );
};
