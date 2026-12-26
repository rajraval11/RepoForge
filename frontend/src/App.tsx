import {toneOf} from './lib/status'
import {Component,type ReactNode,lazy,Suspense,useEffect,useRef,useMemo,useState} from 'react'
import {Menu,RefreshCw,Settings,X,FolderOpen,ArrowUpRight,ChevronDown,Container,Search} from 'lucide-react'
import {Sidebar,type NavItem} from './components/Sidebar'
import {Launchpad} from './workspaces/Launchpad'
import {Workbench} from './workspaces/Workbench'
import {RunView} from './workspaces/RunView'
import type {WorkspaceTab} from './types/contracts'
import {PRESET_RUNS} from './data/presets'
import {parseRoute as parseHash,routeOf} from './lib/route'
import {apiClient,normalizeUrl,readiness,type Client,type Run,type Health,type Project,type Submission} from './services/backendClient'

const Explorer=lazy(()=>import('./workspaces/DigitalTwinView').then(m=>({default:m.DigitalTwinView})))
class ExampleBoundary extends Component<{children:ReactNode}>{
 state={unavailable:false}
 static getDerivedStateFromError(){return {unavailable:true}}
 render(){
   return this.state.unavailable
     ?<section className="panel">The 3D example could not load. Check WebGL 2 support or choose Paper &amp; Code to inspect the example.</section>
     :this.props.children
 }
}
// A render error inside a run view shows a message and a retry button instead of a blank page. It is keyed by RUN only:
// switching screens must keep RunView (its evidence, timers and SSE stream) mounted. A screen switch clears a shown error
// through `resetOn` instead of remounting.
class ViewBoundary extends Component<{children:ReactNode;resetOn:string},{error:string}>{
 state={error:''}
 static getDerivedStateFromError(e:unknown){return {error:e instanceof Error?e.message:String(e)}}
 componentDidUpdate(prev:{resetOn:string}){if(prev.resetOn!==this.props.resetOn&&this.state.error)this.setState({error:''})}
 render(){
   return this.state.error
     ?<section className="panel" role="alert"><h2>This view could not be displayed</h2><p className="muted">{this.state.error}</p>
       <button className="action" onClick={()=>this.setState({error:''})}>Try again</button></section>
     :this.props.children
 }
}
const tabs:NavItem[]=[
 {id:'launchpad',label:'Projects',description:'Upload a PDF or open a saved run.'},
 {id:'workbench',label:'Paper & Code',description:'Inspect source claims, generated files and revision history.'},
 {id:'digital-twin',label:'Visual Explorer',description:'Explore the scientific evidence behind a claim.'},
 {id:'lab-bench',label:'Validation Lab',description:'Review independent tests, experiments and uncertainty.'},
 {id:'passport-arena',label:'Results & Reports',description:'Read the final report and download the reproduction package.'}
]
function History({api,open,configure}:{api:Client;open:(id:string)=>void;configure:()=>void}){
 const [projects,setProjects]=useState<Project[]>([])
 const [runs,setRuns]=useState<Run[]>([])
 const [project,select]=useState('')
 const [error,fail]=useState('')
 const [loading,setLoading]=useState(true)
 const [filter,setFilter]=useState('')
 const [runsPending,setRunsPending]=useState(false)
 const [runsError,setRunsError]=useState('')
 const [reload,refresh]=useState(0)
 useEffect(()=>{
   let stop=false
   fail('');setLoading(true)
   api.projects().then(p=>{if(!stop)setProjects(p)}).catch(e=>{if(!stop)fail(String(e))})
      .finally(()=>{if(!stop)setLoading(false)})
   return ()=>{stop=true}
 },[api,reload])
 useEffect(()=>{
   let stop=false
   setRuns([]);setRunsError('')
   if(project){
     setRunsPending(true)
     api.runs(project).then(rows=>{if(!stop)setRuns(rows)}).catch(e=>{if(!stop)setRunsError(String(e))})
       .finally(()=>{if(!stop)setRunsPending(false)})
   }
   return ()=>{stop=true}
 },[api,project,reload])
 const query=projects.length>3?filter.trim().toLowerCase():''
 const matches=projects.filter(p=>[p.name,p.paper_filename,p.latest_run_id,p.status].some(v=>v?.toLowerCase().includes(query)))
 return <section className="panel history">
   <div className="panel-title"><FolderOpen size={19}/><h2>Saved projects</h2>
     {!loading&&!error&&projects.length>0&&<span className="project-count">{projects.length}</span>}
     <button className="icon-btn" aria-label="Refresh saved projects" title="Refresh saved projects" disabled={loading} onClick={()=>refresh(x=>x+1)}>
       <RefreshCw size={16} className={loading?'animate-spin':''}/>
     </button>
   </div>
   {loading||error||!projects.length?<div className="history-empty">
     <div className="empty-art"><FolderOpen size={34}/></div>
     <strong>{loading?'Loading projects…':error?'Projects unavailable':'No saved projects yet'}</strong>
     {!loading&&(error?<><p>Check your server connection to load saved projects.</p>
       <button className="text-link" onClick={configure}>Connection settings <ArrowUpRight size={15}/></button></>:
       <p>Your projects and run history will appear here after you start a run.</p>)}
   </div>:<>
     {projects.length>3&&<label className="project-filter"><Search size={15}/>
       <input type="search" aria-label="Search saved projects" placeholder="Search projects or status" value={filter} onChange={e=>setFilter(e.target.value)}/>
     </label>}
     <div className="saved-list rf-scroll">
     {!matches.length&&<div className="history-empty"><p>No matching projects</p><button className="text-link" onClick={()=>setFilter('')}>Clear search</button></div>}
     {matches.map(p=><article key={p.id}>
       <div className="project-heading"><strong title={p.name}>{p.name}</strong><span className={'pill '+toneOf(p.status)}>{p.status}</span></div>
       <p className="muted">{new Date(p.updated_at).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'})}</p>
       {p.latest_run_id?<div className="row">
         <button className="text-link" onClick={()=>open(p.latest_run_id!)}>Open latest<ArrowUpRight size={14}/></button>
         <button className="text-link subtle" aria-expanded={project===p.id} onClick={()=>select(project===p.id?'':p.id)}>
           {project===p.id?'Hide history':'All runs'}<ChevronDown size={13}/></button>
       </div>:<span className="muted">No runs</span>}
       {project===p.id&&<div className="saved-runs">
         {runsPending?'Loading runs…':runsError?'Could not load runs. Refresh to retry.':!runs.length?'No runs available.':
           runs.map(r=><button key={r.id} onClick={()=>open(r.id)}>{r.id} · {r.status}<br/>{new Date(r.created_at).toLocaleString()}</button>)}
       </div>}
     </article>)}
   </div></>}
 </section>
}

function Dialog({name,close,children}:{name:string;close:()=>void;children:ReactNode}){
 const ref=useRef<HTMLDialogElement>(null)
 useEffect(()=>{const d=ref.current!; d.showModal();return ()=>d.close()},[])
 return <dialog ref={ref} className="sheet" aria-label={name} onCancel={close}
   onClick={e=>{if(e.target===e.currentTarget)close()}}>
   <section><div className="row"><h1>{name}</h1><button className="icon-btn" aria-label="Close" onClick={close}><X size={20}/></button></div>
   {children}</section>
 </dialog>
}
const defaultBase='http://localhost:8000/api/v1'
function initialBase(){
 try{return normalizeUrl(localStorage.getItem('rf.api')||defaultBase)}catch{return defaultBase}
}
export default function App(){
 const [base,setBase]=useState(initialBase)
 const [draft,setDraft]=useState(base)
 const [guide,setGuide]=useState(false)
 const [checked,setChecked]=useState(false)
 const [settings,show]=useState(false)
 const [notice,notify]=useState('')
 const api=useMemo(()=>apiClient(base),[base])
 const [health,setHealth]=useState<Health|null>(null)
 const [failure,setFailure]=useState('')
 const [busy,step]=useState('')
 const [version,refresh]=useState(0)
 const [collapsed,collapse]=useState(false)
 const [mobile,drawer]=useState(false)
 const [start]=useState(()=>parseHash(typeof location==='undefined'?'':location.hash))
 const [tab,navigate]=useState<WorkspaceTab>(start?.tab||'launchpad')
 const [selected,select]=useState(()=>{try{return start?start.id:sessionStorage.getItem('rf.selected:'+base)||''}catch{return ''}})
 // Keep the URL hash in step with the screen so a refresh or the back button returns to the same place.
 useEffect(()=>{
   const want=routeOf(tab,selected)
   if(location.hash!==want)location.hash=want
 },[tab,selected])
 useEffect(()=>{
   const sync=()=>{const r=parseHash(location.hash);if(r){navigate(r.tab);select(r.id)}}
   window.addEventListener('hashchange',sync)
   return ()=>window.removeEventListener('hashchange',sync)
 },[])
 const demo=PRESET_RUNS.find(r=>r.id===selected)
 const page=tabs.find(t=>t.id===tab)!
 useEffect(()=>{
   let stopped=false
   const check=()=>api.health().then(h=>{if(!stopped)setHealth(h)}).catch(()=>{if(!stopped)setHealth(null)}).finally(()=>{if(!stopped)setChecked(true)})
   void check()
   const timer=window.setInterval(check,15000)
   return ()=>{stopped=true;clearInterval(timer)}
 },[api,version])
 function open(id:string){
   select(id)
   try{sessionStorage.setItem('rf.selected:'+base,id)}catch{/* private session */}
   navigate(PRESET_RUNS.some(r=>r.id===id)?'digital-twin':'workbench')
 }
 function choose(t:WorkspaceTab){navigate(t);setFailure('')}
 async function launch(input:Submission){
   if(busy)return
   step('Checking server')
   setFailure('')
   try{
     const h=await api.health()
     setHealth(h)
     const block=readiness(h)
     if(block)throw Error(block)
     if(h.llm_provider==='gemini'&&!window.confirm('This server uses Gemini. Send this paper for analysis and consume model quota?'))return
     const r=await api.launch(input,step)
     open(r.id)
   }catch(e){setFailure(String(e))}
   finally{step('');refresh(n=>n+1)}
 }
 function configure(){setDraft(base);notify('');show(true)}
 function connect(){
   try{
     const next=normalizeUrl(draft)
     if(next!==base){
       localStorage.setItem('rf.api',next);setBase(next);setHealth(null);setChecked(false)
       select('');choose('launchpad')
     }
     refresh(n=>n+1);show(false)
   }catch(e){notify(String(e))}
 }
 return <div className="flex min-h-screen text-zinc-900">
   <Sidebar items={tabs} activeTab={tab} onSelectTab={choose} collapsed={collapsed}
     onToggleCollapse={()=>collapse(!collapsed)} mobileOpen={mobile} onCloseMobile={()=>drawer(false)} onGuide={()=>setGuide(true)}/>
   <div className="min-w-0 flex-1">
     <header className="appbar">
       <div className="crumb">
         <button aria-label="Menu" className="icon-btn menu" onClick={()=>drawer(true)}><Menu size={19}/></button>
         <strong>{page.label}</strong>
       </div>
       <div className="connection-bar">
         <span className={'server-state '+(!checked?'checking':health?'online':'offline')}>
           {!checked?'Connecting…':!health?'Disconnected':health.archive_preview?'Read-only archive':health.llm_provider==='offline'?'Offline reference':health.llm_provider}
         </span>
         {health&&<span className="docker"><Container size={15}/> Docker {health.sandbox.available?'ready':'unavailable'}</span>}
         <button className="icon-btn" disabled={!!busy} onClick={configure} aria-label="Connection settings" title="Connection settings"><Settings size={18}/></button>
       </div>
     </header>
     <main className="page-shell">
       {tab==='launchpad'?<Launchpad blocked={checked?readiness(health):"Checking connection…"} busy={busy} error={failure} demoId={demo?.id||''}
         onLaunch={launch} explore={open} history={<History configure={configure} key={base+version+Boolean(health)} api={api} open={open}/>}/>:
       !selected?<section className="panel empty-screen"><img src="/favicon.svg" alt="" width={42}/><h1>{page.label}</h1><p>{page.description}</p><button className="action primary" onClick={()=>choose('launchpad')}>Choose a project</button></section>:
       demo?<div className="illustration space-y-4">
          <div className="notice"><strong>Illustrative demo · {demo.paper.title}</strong> All figures, paper previews, code, tests and repairs here are examples. No Docker or model run was performed.
          <button className="underline" onClick={()=>choose('launchpad')}>Back to projects</button></div>
          {tab==='digital-twin'?<ExampleBoundary key={demo.id}><Suspense fallback={<p>Loading explorer…</p>}><Explorer run={demo} onNavigate={choose}/></Suspense></ExampleBoundary>:
          tab==='workbench'?<Workbench run={demo}/>:
          <div className="panel">Open a backend run to see independent validation and downloadable evidence.</div>}
       </div>:<ViewBoundary key={base+selected} resetOn={tab}><RunView key={base+selected} id={selected} api={api} tab={tab} navigate={choose} blocked={readiness(health)}/></ViewBoundary>}
     </main>
   </div>
   {guide&&<Dialog name="Quick guide" close={()=>setGuide(false)}>
     <ol className="steps">
       <li><strong>Choose a paper</strong>Upload a PDF with the equations or algorithm you want to reproduce. Add a dataset or set limits in Advanced Settings.</li>
       <li><strong>Start a run</strong>Check your provider and Docker status. Offline reference uses scripted examples. Gemini requests consume model quota.</li>
       <li><strong>Trace the evidence</strong>Open Paper &amp; Code for files and revisions, then follow each claim through Visual Explorer and Validation Lab.</li>
       <li><strong>Review the result</strong>Read the limitations and download the report or ZIP in Results &amp; Reports.</li>
     </ol>
     <button className="action primary" onClick={()=>{setGuide(false);choose('launchpad')}}>Go to projects <ArrowUpRight size={16}/></button>
   </Dialog>}
   {settings&&<Dialog name="Connection settings" close={()=>show(false)}>
       <details onToggle={e=>{if(!e.currentTarget.open){setDraft(base);notify('')}}}>
         <summary>Change server</summary>
         <label className="block">Local server address<input className="control w-full mt-2" value={draft} onChange={e=>{setDraft(e.target.value);notify('')}}/></label>
       </details>
       <div className="row"><button className="action" onClick={async()=>{try{const h=await apiClient(draft).health();notify(readiness(h)||'Ready · '+h.llm_provider+' · '+h.sandbox.image)}catch(e){notify(String(e))}}}>Test connection</button>
       <button className="action primary" disabled={!!busy} onClick={connect}>Apply</button></div>
       {notice&&<p role="status" className={notice.startsWith('Ready')?'notice success':'notice'}>{notice}</p>}
   </Dialog>}
 </div>
}
