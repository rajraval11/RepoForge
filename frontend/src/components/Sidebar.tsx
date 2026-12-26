import {useEffect, useRef} from 'react'
import {Box, FileBarChart2, FileCode2, FlaskConical, FolderOpen, PanelLeftClose, PanelLeftOpen, X, BookOpen} from 'lucide-react'
import type {WorkspaceTab} from '../types/contracts'

export interface NavItem {id:WorkspaceTab; label:string; description:string}
const icons = {
  launchpad:FolderOpen, workbench:FileCode2, 'digital-twin':Box,
  'lab-bench':FlaskConical, 'passport-arena':FileBarChart2,
}

interface SidebarProps {
  items: NavItem[]
  activeTab: WorkspaceTab
  onSelectTab: (tab: WorkspaceTab) => void
  collapsed: boolean
  onToggleCollapse: () => void
  mobileOpen: boolean
  onCloseMobile: () => void
  onGuide: () => void
}

export function Sidebar({items,activeTab,onSelectTab,collapsed,onToggleCollapse,mobileOpen,onCloseMobile,onGuide}:SidebarProps){
  const mobile=useRef<HTMLDialogElement>(null)
  useEffect(()=>{
    if (mobileOpen) mobile.current?.showModal()
    else mobile.current?.close()
  },[mobileOpen])

  const content=(drawer:boolean)=>{
    const small=collapsed&&!drawer
    function go(fn:()=>void){ onCloseMobile(); fn() }
    return <div className={'rail'+(small?' mini':'')}>
      <div className="brand-row">
        <button className="brand" aria-label="ReproForge AI home" onClick={()=>go(()=>onSelectTab('launchpad'))}>
          <img width="33" height="33" alt="" src="/favicon.svg"/>
          {!small&&<span>ReproForge <b>AI</b></span>}
        </button>
        {drawer&&<button className="icon-btn" aria-label="Close navigation menu" onClick={onCloseMobile}><X size={20}/></button>}
      </div>
      <nav aria-label="Primary navigation">
        {items.map(({id,label,description},i)=>{
          const Icon=icons[id]
          return <div key={id}>
            {i<2&&<div className="rail-label">{!small&&(i===0?'Workspace':'Run analysis')}</div>}
            <button className="rail-link" aria-label={label} title={small?label:description}
              aria-current={id===activeTab?'page':undefined} onClick={()=>go(()=>onSelectTab(id))}>
              <Icon size={18}/>{!small&&label}
            </button>
          </div>
        })}
      </nav>
      <div className="rail-bottom">
        <button onClick={()=>go(onGuide)} className="rail-link" title="Quick guide" aria-label="Quick guide"><BookOpen size={18}/>{!small&&'Quick guide'}</button>
        {!drawer&&<button className="rail-link fold" aria-label={small?'Expand sidebar':'Collapse sidebar'} title={small?'Expand sidebar':'Collapse sidebar'} onClick={onToggleCollapse}>
          {small?<PanelLeftOpen size={18}/>:<><PanelLeftClose size={18}/>Collapse sidebar</>}
        </button>}
      </div>
    </div>
  }
  return <>
    <aside className={'desktop-nav no-print'+(collapsed?' compact':'')}>{content(false)}</aside>
    <dialog className="mobile-nav no-print" ref={mobile} aria-label="Navigation menu" onCancel={onCloseMobile}
      onClick={e=>{if(e.target===e.currentTarget)onCloseMobile()}}>
      {mobileOpen&&content(true)}
    </dialog>
  </>
}
