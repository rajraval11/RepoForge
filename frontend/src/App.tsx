import {Component,type ReactNode,lazy,Suspense,useEffect,useMemo,useState} from 'react'
import {Menu,RefreshCw,Settings,X} from 'lucide-react'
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
function History({api,open}:{api:Client;open:(id:string)=>void}){
 const [projects,setProjects]=useState<Project[]>([])
 const [runs,setRuns]=useState<Run[]>([])
 const [project,select]=useState('')
 const [error,fail]=useState('')
 const [reload,refresh]=useState(0)
 useEffect(()=>{
   let stop=false
   fail('')
   api.projects().then(p=>{if(!stop)setProjects(p)}).catch(e=>{if(!stop)fail(String(e))})
   return ()=>{stop=true}
 },[api,reload])
 useEffect(()=>{
   let stop=false
   setRuns([])
   if(project)api.runs(project).then(rows=>{if(!stop)setRuns(rows)}).catch(e=>{if(!stop)fail(String(e))})
   return ()=>{stop=true}
 },[api,project,reload])
 return <section className="panel">
   <div className="row"><h2>Saved projects</h2><button className="action" onClick={()=>refresh(x=>x+1)}><RefreshCw size={13}/> Refresh</button></div>
   {error&&<p className="notice">{error}</p>}
   {!projects.length&&!error&&<p className="muted">Runs saved by FastAPI will appear here.</p>}
   {projects.map(p=><div className="record" key={p.id}>
     <div className="row"><div><strong>{p.name}</strong><p className="muted">{p.status} · {new Date(p.updated_at).toLocaleString()}</p></div>
       {p.latest_run_id?<div className="flex gap-2">
         <button className="action" onClick={()=>select(project===p.id?'':p.id)}>{project===p.id?'Hide history':'All runs'}</button>
         <button className="action" onClick={()=>open(p.latest_run_id!)}>Open latest</button></div>:<span className="muted">No runs</span>}</div>
     {project===p.id&&runs.map(r=><button key={r.id} className="block underline py-1 text-left" onClick={()=>open(r.id)}>{r.id} · {r.status} · {new Date(r.created_at).toLocaleString()}</button>)}
   </div>)}
 </section>
}
const defaultBase='http://localhost:8000/api/v1'
function initialBase(){
 try{return normalizeUrl(localStorage.getItem('rf.api')||defaultBase)}catch{return defaultBase}
}
export default function App(){
 const [base,setBase]=useState(initialBase)
 const [draft,setDraft]=useState(base)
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
   const check=()=>api.health().then(h=>{if(!stopped)setHealth(h)}).catch(()=>{if(!stopped)setHealth(null)})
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
       localStorage.setItem('rf.api',next);setBase(next);setHealth(null)
       select('');choose('launchpad')
     }
     refresh(n=>n+1);show(false)
   }catch(e){notify(String(e))}
 }
 return <div className="flex min-h-screen text-zinc-900">
   <Sidebar items={tabs} activeTab={tab} onSelectTab={choose} collapsed={collapsed}
     onToggleCollapse={()=>collapse(!collapsed)} mobileOpen={mobile} onCloseMobile={()=>drawer(false)} onOpenSettings={configure}/>
   <div className="min-w-0 flex-1">
     <header className="row sticky top-0 z-20 min-h-14 bg-white border-b border-stone-200 px-4 py-2">
       <div className="flex gap-3 items-center"><button aria-label="Menu" className="lg:hidden" onClick={()=>drawer(true)}><Menu size={18}/></button>
       <strong>{page.label}</strong>
       <span className="pill">{!health?'Disconnected':health.archive_preview?'Read-only archive':health.llm_provider==='offline'?'Offline reference':health.llm_provider}</span>
       {health&&<span className="muted hidden sm:inline">Docker {health.sandbox.available?'ready':'unavailable'}</span>}</div>
       <button className="action" disabled={!!busy} onClick={configure}><Settings size={15}/> Connection</button>
     </header>
     <main className="mx-auto max-w-[1800px] p-4 md:p-6 space-y-4">
       {tab==='launchpad'?<Launchpad blocked={readiness(health)} busy={busy} error={failure} demoId={demo?.id||''}
         onLaunch={launch} explore={open} history={<History key={base+version} api={api} open={open}/>}/>:
       !selected?<section className="panel"><h1>{page.label}</h1><p>{page.description}</p><button className="action primary" onClick={()=>choose('launchpad')}>Choose a project</button></section>:
       demo?<div className="space-y-4">
          <div className="notice"><strong>Illustrative demo · {demo.paper.title}</strong> All figures, paper previews, code, tests and repairs here are examples. No Docker or model run was performed.
          <button className="underline" onClick={()=>choose('launchpad')}>Back to projects</button></div>
          {tab==='digital-twin'?<ExampleBoundary key={demo.id}><Suspense fallback={<p>Loading explorer…</p>}><Explorer run={demo} onNavigate={choose}/></Suspense></ExampleBoundary>:
          tab==='workbench'?<Workbench run={demo}/>:
          <div className="panel">Open a backend run to see independent validation and downloadable evidence.</div>}
       </div>:<ViewBoundary key={base+selected} resetOn={tab}><RunView key={base+selected} id={selected} api={api} tab={tab} navigate={choose} blocked={readiness(health)}/></ViewBoundary>}
     </main>
   </div>
   {settings&&<div className="fixed inset-0 z-50 flex justify-end bg-black/30" onClick={()=>show(false)}>
     <section role="dialog" aria-label="Connection settings" className="bg-white p-6 w-full max-w-md space-y-5" onClick={e=>e.stopPropagation()}>
       <div className="row"><h1>Backend connection</h1><button aria-label="Close" onClick={()=>show(false)}><X/></button></div>
       <label className="block">Local FastAPI URL<input autoFocus className="control w-full mt-2" value={draft} onChange={e=>setDraft(e.target.value)}/></label>
       <p className="muted">Start the Windows server first. Model selection and credentials stay on the backend.</p>
       <div className="row"><button className="action" onClick={async()=>{try{const h=await apiClient(draft).health();notify(readiness(h)||'Ready · '+h.llm_provider+' · '+h.sandbox.image)}catch(e){notify(String(e))}}}>Test connection</button>
       <button className="action primary" disabled={!!busy} onClick={connect}>Apply</button></div>
       {notice&&<p role="status" className="notice">{notice}</p>}
       <a className="underline" href={new URL(base).origin+'/docs'} target="_blank" rel="noreferrer">API documentation</a>
     </section>
   </div>}
 </div>
}
