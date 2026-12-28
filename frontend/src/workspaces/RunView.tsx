import {useState} from 'react'
import {
 Activity,BookOpenCheck,ChartNoAxesCombined,ChevronDown,ClipboardList,Clock3,CodeXml,Coins,
 Database,Download,Files,FileSearch,FileText,FlaskConical,LoaderCircle,Play,RefreshCw,ShieldCheck,Square,TestTubes
} from 'lucide-react'
import {Surface} from '../components/ScientificArt'
import {outcomes,phaseStates} from '../lib/runSummary'
import {finished,type Client,type Evidence,type Run,type TimelineEvent} from '../services/backendClient'
import './run.css'
import type {WorkspaceTab} from '../types/contracts'
import {useRun} from '../services/useRun'
import {PaperAndCode,VisualExplorer,ValidationLab,Results,Status} from './Evidence'

const icons=[FileSearch,ClipboardList,CodeXml,TestTubes,FlaskConical,ShieldCheck,ChartNoAxesCombined]
function Workflow({run,events}:{run:Run;events:TimelineEvent[]}){
 return <div className="workflow" aria-label="Reproduction stages" role="list">
   {phaseStates(run,events).map(({label,state},i)=>{
     const Icon=state==='current'?LoaderCircle:icons[i]
     return <div key={label} role="listitem" className={state} aria-current={state==='current'?'step':undefined}>
       <span><Icon size={16} className={state==='current'?'animate-spin':''}/></span>
       <span>{label}</span>{state==='visited'&&<span className="sr-only">Stage reached</span>}
     </div>
   })}
 </div>
}
function Summary({data}:{data:Evidence}){
 const {supported,passed,executed,skipped,errors,completed}=outcomes(data)
 return <div className="run-summary">
   <div><BookOpenCheck/><div><strong>{data.claims.length?supported+' / '+data.claims.length:'—'}</strong>Claims supported</div></div>
   <div><TestTubes/><div><strong>{executed?passed+' / '+executed:'—'}</strong>Executed tests passed
    {(skipped>0||errors>0)&&<small>{[skipped?skipped+' skipped':'',errors?errors+' errors':''].filter(Boolean).join(' · ')}</small>}</div></div>
   <div><FlaskConical/><div><strong>{data.experiments.length?completed+' / '+data.experiments.length:'—'}</strong>Experiments complete</div></div>
   <div><Files/><div><strong>{data.files.length}</strong>Generated files</div></div>
 </div>
}
interface Props {paperName?:string;api:Client; id:string;tab:WorkspaceTab;navigate:(t:WorkspaceTab)=>void;blocked:string}
export function RunView({paperName,api,id,tab,navigate,blocked}:Props){
 const [refresh,reload]=useState(0)
 const {run,data,events,error}=useRun(api,id,refresh)
 const [busy,setBusy]=useState('')
 const [message,notify]=useState('')
 async function action(name:'cancel'|'resume'|'download'){
   if(busy)return
   if(name==='resume'){
     if(blocked){notify(blocked);return}
     if(!confirm('Resume from the last checkpoint? A Gemini run can consume more quota.'))return
   }
   setBusy(name);notify('')
   try{
     if(name==='download'){
       const blob=await api.download(id)
       const link=document.createElement('a')
       link.href=URL.createObjectURL(blob);link.download='reproduction_'+id+'.zip'
       link.click()
       setTimeout(()=>URL.revokeObjectURL(link.href),30000)
     }else{
       await api.control(id,name)
       reload(n=>n+1)
     }
   }catch(e){notify(String(e))}
   finally{setBusy('')}
 }
 const terminal=run&&finished(run.status)
 const canResume=run&&['cancelled','failed'].includes(run.status)
 return <>
   <section className="run-header">
     <div className="row run-heading">
       <Surface/>
       <div><small className="muted">{id} · {run?.usage.model||run?.provider||'Waiting for worker'}</small>
         <h1>{data?.report?.title||paperName||'Research run'} {run&&<Status value={run.status}/>}</h1></div>
       <div className="flex flex-wrap gap-2">
         <button className="action" onClick={()=>reload(x=>x+1)} aria-label="Refresh run" title="Refresh run"><RefreshCw size={14}/></button>
         {run&&!terminal&&<button disabled={!!busy} className="action" onClick={()=>action('cancel')}><Square size={13}/> Cancel</button>}
         {canResume&&<button disabled={!!busy||!!blocked} title={blocked} className="action primary" onClick={()=>action('resume')}><Play size={14}/> Resume</button>}
         {terminal&&data?.report&&<a className="action" target="_blank" rel="noreferrer" href={api.reportUrl(id)}><FileText size={14}/> HTML report</a>}
         {terminal&&<button className="action primary" disabled={!!busy} onClick={()=>action('download')}><Download size={14}/> Download ZIP</button>}
       </div>
     </div>
     {run&&<>
       {terminal?(data&&<Summary data={data}/>):<Workflow run={run} events={events}/>}
       <progress className="w-full" aria-label="Run progress" max={1} value={run.progress}/>
       <div className="run-stats" aria-live="polite">
         <strong>{(terminal?'Run progress':run.stage||run.status).replaceAll('_',' ')} · {Math.round(run.progress*100)}%</strong>
         <span><Clock3 size={14}/>{run.usage.elapsed_seconds?.toFixed(1)??'—'} / {run.config.max_runtime_seconds}s</span>
         <span><Coins size={14}/>{run.usage.tokens?.toLocaleString()??'—'} / {run.config.max_tokens.toLocaleString()} tokens</span>
         <span><Database size={14}/>{run.usage.cache_hits??'—'} cache hits</span>
       </div>
       {run.error&&<p className="notice">{run.error.code} · {run.error.message}</p>}</>}
     {canResume&&blocked&&<p className="notice">{blocked}</p>}
     {(error||message)&&<p className="notice" role="alert">{message||error}</p>}
     <details className="activity-log">
       <summary><Activity size={16}/><strong>Activity · {events.length} events</strong>
         <span>{events.at(-1)?.message||(error?'Stream unavailable':'Connecting…')}</span><ChevronDown size={16}/></summary>
       <ol aria-label="Most recent events first" className="rf-scroll">
         {events.slice().reverse().map(e=><li key={e.id}>
           <time dateTime={e.timestamp}>{new Date(e.timestamp).toLocaleTimeString()}</time>
           <b>{(e.stage||e.type).replaceAll('_',' ')}</b><span>{e.message}</span>
         </li>)}
       </ol>
     </details>
     <div className="run-tabs">
       {([['workbench','Paper & Code'],['digital-twin','Visual Explorer'],['lab-bench','Validation Lab'],['passport-arena','Results & Reports']] as const).map(([key,label])=>
         <button className={'action '+(tab===key?'primary':'')} aria-current={tab===key?"page":undefined} key={key} onClick={()=>navigate(key)}>{label}</button>)}
     </div>
   </section>
   {run&&data?(tab==='workbench'?<PaperAndCode api={api} run={run} data={data}/>:
     tab==='digital-twin'?<VisualExplorer data={data}/>:tab==='lab-bench'?<ValidationLab data={data}/>:<Results data={data}/>)
     :!error&&<div role="status" className="panel waiting"><LoaderCircle size={22} className="animate-spin"/>Loading evidence…</div>}
 </>
}
