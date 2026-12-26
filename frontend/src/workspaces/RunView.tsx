import {useState} from 'react'
import {Download,FileText,RefreshCw,Square,Play,Clock3,Database,Coins} from 'lucide-react'
import type {WorkspaceTab} from '../types/contracts'
import {finished, type Client} from '../services/backendClient'
import {useRun} from '../services/useRun'
import {PaperAndCode,VisualExplorer,ValidationLab,Results,Status} from './Evidence'

interface Props {api:Client; id:string;tab:WorkspaceTab;navigate:(t:WorkspaceTab)=>void;blocked:string}
export function RunView({api,id,tab,navigate,blocked}:Props){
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
   <section className="panel run-header">
     <div className="row run-heading">
       <div><small className="muted">{id} · {run?.usage.model||run?.provider||'Waiting for worker'}</small>
         <h1>{data?.report?.title||'Research run'} {run&&<Status value={run.status}/>}</h1></div>
       <div className="flex flex-wrap gap-2">
         <button className="action" onClick={()=>reload(x=>x+1)} aria-label="Refresh run"><RefreshCw size={14}/></button>
         {run&&!terminal&&<button disabled={!!busy} className="action" onClick={()=>action('cancel')}><Square size={13}/> Cancel</button>}
         {canResume&&<button disabled={!!busy||!!blocked} title={blocked} className="action primary" onClick={()=>action('resume')}><Play size={14}/> Resume</button>}
         {terminal&&data?.report&&<a className="action" target="_blank" rel="noreferrer" href={api.reportUrl(id)}><FileText size={14}/> HTML report</a>}
         {terminal&&<button className="action primary" disabled={!!busy} onClick={()=>action('download')}><Download size={14}/> Download ZIP</button>}
       </div>
     </div>
     {run&&<><progress className="h-1.5 w-full" aria-label="Run progress" max={1} value={run.progress}/>
       <div className="run-stats">
         <strong>{(terminal?run.status:run.stage||run.status).replaceAll('_',' ')} · {Math.round(run.progress*100)}%</strong>
         <span><Clock3 size={14}/>{run.usage.elapsed_seconds?.toFixed(1)??'—'} / {run.config.max_runtime_seconds}s</span>
         <span><Coins size={14}/>{run.usage.tokens?.toLocaleString()??'—'} / {run.config.max_tokens.toLocaleString()} tokens</span>
         <span><Database size={14}/>{run.usage.cache_hits??0} cache hits</span>
       </div>
       {run.error&&<p className="notice">{run.error.code} · {run.error.message}</p>}</>}
     {canResume&&blocked&&<p className="notice">{blocked}</p>}
     {(error||message)&&<p className="notice" role="alert">{message||error}</p>}
     <details className="record" open={!terminal}>
       <summary>Activity · {events.length} events · {events.at(-1)?.message||'Connecting…'}</summary>
       <ol className="mt-3 overflow-auto max-h-56 font-mono text-xs">
         {events.slice().reverse().map(e=><li key={e.id} className="py-1"><span className="muted">{new Date(e.timestamp).toLocaleTimeString()} · {e.stage||e.type} </span>{e.message}</li>)}
       </ol>
     </details>
     <div className="run-tabs">
       {([['workbench','Paper & Code'],['digital-twin','Visual Explorer'],['lab-bench','Validation Lab'],['passport-arena','Results & Reports']] as const).map(([key,label])=>
         <button className={'action '+(tab===key?'primary':'')} aria-current={tab===key?"page":undefined} key={key} onClick={()=>navigate(key)}>{label}</button>)}
     </div>
   </section>
   {run&&data?(tab==='workbench'?<PaperAndCode api={api} run={run} data={data}/>:
     tab==='digital-twin'?<VisualExplorer data={data}/>:tab==='lab-bench'?<ValidationLab data={data}/>:<Results data={data}/>)
     :!error&&<p className="muted">Loading evidence…</p>}
 </>
}
