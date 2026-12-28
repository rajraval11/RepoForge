import {useEffect,useState,useRef} from 'react'
import {FileText,ExternalLink,FileCode2,ChevronDown,BookOpen,Check,Copy,FileSearch,Braces,ShieldCheck,FlaskConical,ClipboardCheck,Network,ChartColumn,NotebookPen,ScrollText,GitBranch} from 'lucide-react'
import {finished,passRate,type Client,type Evidence,type Run,type Version,type Experiment} from '../services/backendClient'
import {CodeView} from '../components/CodeView'
import {EvidenceGraph} from '../components/EvidenceGraph'
import {toneOf} from '../lib/status'
import {RepairHistory} from '../components/RepairHistory'

const words=(s:string)=>s.replaceAll('_',' ')
const percent=(n:number|null)=>n==null?'—':(n*100).toFixed(1)+'%'
const num=(x:unknown)=>typeof x==='number'&&Number.isFinite(x)?String(Number(x.toPrecision(6))):'—'
/** One colour language for every status in the app: green = evidence agrees, amber = partial or unresolved, red = evidence disagrees or failed,
 *  blue = in progress, grey = nothing was evaluated. */
export function Status({value}:{value:string}){
 return <span className={'pill '+toneOf(value)}>{words(value)}</span>
}
function useFile(api:Client,id:string,v?:Version){
 const [content,set]=useState<{code:string}|{error:string}|null>(null)
 useEffect(()=>{
   let stop=false
   set(null)
   if(v)api.file(id,v.path,v.version).then(f=>{if(!stop)set({code:f.content})}).catch(e=>{if(!stop)set({error:String(e)})})
   return ()=>{stop=true}
 },[api,id,v?.path,v?.version])
 return content
}
function FileContent({api,id,v,prev}:{api:Client;id:string;v:Version;prev?:Version}){
 const code=useFile(api,id,v)
 const before=useFile(api,id,prev)
 const [copied,notify]=useState('')
 if(code&&'error' in code)return <p role="alert" className="notice">{code.error}</p>
 if(before&&'error' in before)return <p role="alert" className="notice">{before.error}</p>
 if(!code||(prev&&!before))return <p role="status" className="waiting">Loading file…</p>
 const source=code.code
 async function copy(){
   try{await navigator.clipboard.writeText(source);notify('Copied')}
   catch{notify('Copy unavailable')}
 }
 return <div className="source-file">
   <div className="source-bar">
     <span><GitBranch size={14}/> v{v.version} · {words(v.author)}{v.frozen?' · Frozen':''}</span>
     <button onClick={copy} aria-live="polite" title="Copy current file">{copied==='Copied'?<Check size={14}/>:<Copy size={14}/>}{copied||'Copy file'}</button>
   </div>
   <CodeView code={source} previous={before?.code} label={prev?`v${prev.version} → v${v.version}`:v.path}/>
   <div className="source-footer"><span title={v.sha256}>{v.sha256.slice(0,12)}</span>{v.reason&&<span>{v.reason}</span>}</div>
 </div>
}
export function PaperAndCode({api,run,data}:{api:Client;run:Run;data:Evidence}){
 const [paper,setPaper]=useState<Awaited<ReturnType<Client['paper']>>|null>(null)
 const [error,setError]=useState('')
 const [section,change]=useState<'claims'|'equations'|'text'>('claims')
 const [pageNumber,goTo]=useState(1)
 const editor=useRef<HTMLElement>(null)
 const [path,choose]=useState('')
 const [version,setVersion]=useState(0)
 const [compare,toggle]=useState(false)
 useEffect(()=>{
   let dead=false
   api.paper(run.project_id).then(p=>{if(!dead)setPaper(p)}).catch(e=>{if(!dead)setError(String(e))})
   return ()=>{dead=true}
 },[api,run.project_id])
 const file=data.files.find(f=>f.path===path)||data.files.find(f=>f.role==='source'&&!f.path.endsWith('__init__.py'))||data.files[0]
 const versions=data.versions.filter(v=>v.path===file?.path)
 const current=versions.find(v=>v.version===version)??versions.at(-1)??file
 const previous=versions.find(v=>v.version===current?.version-1)
 function select(name:string){choose(name);setVersion(0);toggle(false)}
 const equations=data.extraction?.equations??[]
 const page=paper?.pages.find(p=>p.page===pageNumber)??paper?.pages[0]
 function readPage(n:number){goTo(n);change('text')}
 function openCode(p:string){
   select(p)
   if(editor.current&&editor.current.getBoundingClientRect().top>window.innerHeight*.6)editor.current.scrollIntoView({block:'start'})
   editor.current?.focus({preventScroll:true})
 }
 const done=finished(run.status)
 return <div className="paper-workspace">
   <section className="panel paper-pane">
     <div className="pane-title"><BookOpen size={19}/><h2>{section==='claims'?'Scientific claims · '+data.claims.length:section==='equations'?'Equations · '+equations.length:'Paper text'}</h2>
       <a className="text-link" href={api.paperUrl(run.project_id)} target="_blank" rel="noreferrer">Original PDF <ExternalLink size={13}/></a>
     </div>
     {error&&<p className="notice">{error}</p>}
     {paper?.dataset_filename&&<p className="muted">Dataset · {paper.dataset_filename}</p>}
     <div className="paper-switch" role="group" aria-label="Paper evidence">
       {([['claims','Claims',data.claims.length],['equations','Equations',equations.length],['text','Pages',paper?.pages.length]] as const).map(([id,label,count])=>
         <button key={id} aria-pressed={section===id} onClick={()=>change(id)}>{label} <span>{count??'–'}</span></button>)}
     </div>
     {!!data.extraction?.warnings?.length&&<details className="notice"><summary>Extraction warnings · {data.extraction.warnings.length}</summary>
       {data.extraction.warnings.map((w,i)=><p key={i}>{w}</p>)}</details>}
     <div key={section} className="paper-scroll rf-scroll">
       {section==='claims'&&<>
         {!data.claims.length&&<div className="waiting"><FileSearch size={28}/><strong>{done?'No claims extracted':'Reading the paper'}</strong>
           {!done&&<p>Claims and their source passages will appear here.</p>}</div>}
         {data.claims.map((c,i)=><article key={c.id} className="claim">
           <div className="row"><span className="claim-label" title={c.id}>Claim {String(i+1).padStart(2,'0')}
             {paper?.pages.some(p=>p.page===c.source_page)?<button onClick={()=>readPage(c.source_page)}>Page {c.source_page}</button>:<span>Page {c.source_page}</span>}</span>
             <Status value={c.verdict}/></div>
           <h3>{c.statement}</h3>
           {c.source_excerpt&&<blockquote>{c.source_excerpt}</blockquote>}
           <div className="claim-links">
             {c.implementation_paths.map(p=>data.files.some(f=>f.path===p)?
               <button key={p} onClick={()=>openCode(p)}><FileCode2 size={13}/>{p}</button>:<span key={p}>{p}</span>)}
             <span>{c.test_ids.length} linked {c.test_ids.length===1?'test':'tests'} · {c.experiment_ids.length} {c.experiment_ids.length===1?'experiment':'experiments'}</span>
           </div>
           {c.explanation&&<details><summary>Why this verdict <ChevronDown size={14}/></summary><p>{c.explanation}</p></details>}
         </article>)}
       </>}
       {section==='equations'&&<>
         {!equations.length&&<div className="waiting"><Braces size={26}/>{done||data.extraction?'No equations extracted.':'Waiting for extraction.'}</div>}
         {equations.map(eq=><article key={eq.id} className="formula">
           <div className="claim-label">{eq.id}<button onClick={()=>readPage(eq.source_page)} disabled={!paper?.pages.some(p=>p.page===eq.source_page)}>Page {eq.source_page}</button></div>
           <code>{eq.text}</code>
         </article>)}
       </>}
       {section==='text'&&(page?<div className="page-reader">
         <div className="row"><label htmlFor="paper-page"><FileText size={15}/>Extracted text</label>
           <select className="control" id="paper-page" value={page.page} onChange={e=>goTo(Number(e.target.value))}>
             {paper?.pages.map(p=><option key={p.page} value={p.page}>Page {p.page}</option>)}
           </select>
         </div>
         <p className="rf-scroll" key={page.page}>{page.text||'No text on this page.'}</p>
       </div>:<p className="waiting">{paper||error?'No pages available.':'Loading pages…'}</p>)}
     </div>
   </section>
   <section className="panel editor-pane" ref={editor} tabIndex={-1} aria-label="Code and versions">
     <div className="pane-title"><FileCode2 size={19}/><h2>Code & revision history</h2><small>{data.files.length} {data.files.length===1?'file':'files'}</small></div>
     {!file?<div className="waiting"><Braces size={28}/><strong>{done?'No files generated':'Waiting for generated files'}</strong>
       {!done&&<p>Independent tests are written before the implementation.</p>}</div>:<>
       <div className="file-choices">
        <select className="control" aria-label="Generated file" value={file.path} onChange={e=>select(e.target.value)}>
          {data.files.map(f=><option key={f.path} value={f.path}>{f.path}</option>)}
        </select>
        <select className="control" aria-label="Version" value={current.version} onChange={e=>setVersion(Number(e.target.value))}>
          {(versions.length?versions:[current]).map(v=><option key={v.version} value={v.version}>v{v.version}</option>)}
        </select>
       </div>
       {previous&&<label className="compare"><input type="checkbox" checked={compare} onChange={e=>toggle(e.target.checked)}/> Show changes from v{previous.version}</label>}
       <FileContent key={current.path+':'+current.version+(compare?'d':'')} api={api} id={run.id} v={current} prev={compare?previous:undefined}/>
       <p className="safe-note"><ShieldCheck size={15}/>Read-only source. Run generated code only in the restricted Docker sandbox.</p>
     </>}
   </section>
 </div>
}

function Measurements({e}:{e:Experiment}){
 const metric=e.metrics?.primary_metric||e.configuration.primary_metric
 const rows=Object.entries(e.metrics?.per_value||{}).filter(([,v])=>Number.isFinite(v?.mean))
 const largest=Math.max(...rows.map(([,v])=>Math.abs(v.mean)),1e-12)
 const measured=e.metrics?.overall_mean
 const target=metric?e.reported_metrics?.[metric]:null
 const comparable=e.status==='completed'&&e.comparison_valid===true&&Number.isFinite(measured)&&Number.isFinite(target)
 return <article className="record space-y-2">
   <div className="row"><strong>{e.hypothesis}</strong><Status value={e.status}/></div>
   <p className="muted">{e.dataset} · {metric||'No primary metric'} · {Object.keys(e.configuration.varied||{}).join(', ')}</p>
   {rows.map(([k,v])=><div className="grid grid-cols-[1fr_2fr_1fr] gap-2 items-center text-xs" key={k}>
     <code>{k}</code><div className="h-2 bg-blue-50 rounded-full"><div className="h-full bg-blue-600 rounded-full" style={{width:100*Math.abs(v.mean)/largest+'%'}}/></div>
     <span>{num(v.mean)} (n={v.n})</span>
   </div>)}
   {rows.length>0&&<p className="muted">Bar length shows absolute mean. Labels retain the sign.</p>}
   <p>Measured mean {num(measured)} · Reported {num(target)} · {comparable?'Comparable protocol':'No valid comparison'}</p>
   <p>{e.conclusion}</p>
 </article>
}
export function VisualExplorer({data}:{data:Evidence}){
 return <div className="grid lg:grid-cols-2 gap-4 items-start">
   <section className="panel lg:col-span-2">
     <h2 className="evidence-heading"><Network/>Scientific claim graph</h2>
     <p className="muted">{data.graph.nodes.length} nodes · {data.graph.edges.length} links built from this run's equations, claims, code, executed tests, experiments and assumptions. Select a node to follow its evidence.</p>
     <EvidenceGraph key={data.graph.nodes.length} graph={data.graph}/>
   </section>
   <section className="panel lg:col-span-2">
     <h2 className="evidence-heading"><ChartColumn/>Measured parameter sweeps</h2>
     <p className="muted">Only values measured by this run's experiments are shown. The 3D simulations live separately in Interactive examples.</p>
     {data.experiments.length?<div className="grid lg:grid-cols-2 gap-x-6">{data.experiments.map(e=><Measurements key={e.id} e={e}/>)}</div>:<p>No experiments recorded.</p>}
   </section>
 </div>
}
export function ValidationLab({data}:{data:Evidence}){
 const [filter,setFilter]=useState('all')
 const rows=data.tests.filter(t=>filter==='all'||filter===t.status)
 const count=(s:string)=>data.tests.filter(t=>t.status===s).length
 return <div className="validation-panels grid gap-4 lg:grid-cols-2 items-start">
   <section className="panel">
     <div className="row"><h2 className="evidence-heading"><ClipboardCheck/>Independent tests</h2><strong>{percent(passRate(data.tests))} of executed passed</strong></div>
     <p className="muted">{count('passed')} passed · {count('failed')} failed · {count('error')} errors · {count('skipped')} skipped. Skipped tests and errors never count as passes or as scientific failures.</p>
     <div className="test-filters flex gap-1 flex-wrap">{['all','passed','failed','skipped','error'].map(s=>
       <button key={s} aria-pressed={filter===s} className={'action '+(filter===s?'primary':'')} onClick={()=>setFilter(s)}>{s} ({data.tests.filter(t=>s==='all'||t.status===s).length})</button>)}</div>
     {!rows.length&&<p>No results in this selection.</p>}
     {rows.map((t,i)=><details key={t.id+i} className="record">
       <summary><Status value={t.status}/> {t.name}</summary>
       <p>Claims · {t.claim_ids.join(', ')||'None'} · {num(t.duration_ms)} ms</p>
       <p>Expected · {t.expected??'—'}</p><p>Actual · {t.actual??'—'}</p>
       {t.error&&<pre className="code">{t.error}</pre>}
     </details>)}
   </section>
   <div className="space-y-4">
     <section className="panel"><h2 className="evidence-heading"><FlaskConical/>Experiments · {data.experiments.length}</h2>
     {!data.experiments.length&&<p className="muted">No experiments were run.</p>}
     {data.experiments.map(e=><Measurements key={e.id} e={e}/>)}</section>
     <section className="panel"><h2 className="evidence-heading"><NotebookPen/>Assumption registry · {data.assumptions.length}</h2>
     {data.assumptions.map(a=><article className="record" key={a.id}><Status value={a.status}/> {a.risk_level} risk
       <p><strong>{a.description}</strong></p><p>{a.chosen_interpretation}</p><p>{a.observed_impact}</p><p className="muted">{a.uncertainty}</p>
     </article>)}</section>
   </div>
 </div>
}
export function Results({data}:{data:Evidence}){
 const report=data.report
 if(!report)return <section className="panel waiting"><ScrollText/>No report available for this run yet.</section>
 const scope=report.scope==='component_level'?'Component-level reproduction. It does not reproduce the complete paper.':words(report.scope)
 return <section className="panel">
   <div className="row"><h2 className="evidence-heading"><ScrollText/>Reproduction report</h2><Status value={report.run_status}/></div>
   <p>{scope}{report.provider?<span className="muted"> · generated by {words(report.provider.name)} ({report.provider.model})</span>:null}</p>
   <div className="report-metrics grid grid-cols-2 md:grid-cols-4 gap-3">
     {[['Executed tests passed',percent(passRate(data.tests))],['Repair iterations',report.summary.repair_iterations_used],
       ['Mutation score (sampled)',percent(report.summary.mutation_score)],['Tokens',report.summary.tokens_used]].map(([label,value])=>
       <div className="metric-cell" key={label}><p className="muted">{label}</p><strong className="text-2xl">{typeof value==='number'?value.toLocaleString():value}</strong></div>)}
   </div>
   <h2>Evidence by claim</h2>
   {data.claims.length===0&&<p>No claims verified.</p>}
   {data.claims.map(c=><div className="record" key={c.id}><Status value={c.verdict}/> {c.statement}<p className="muted">{c.explanation}</p></div>)}
   <h2>Debugging and repair history</h2>
   <RepairHistory report={report}/>
   <h2>Scope and limitations</h2>
   <ul className="list-disc pl-6">{report.limitations.map((l,i)=><li key={i}>{l}</li>)}</ul>
   <p className="muted">A dash means no measurement. The API does not supply a separate baseline run.</p>
   <details className="record"><summary>Raw records (JSON)</summary>
     {Object.entries({Diagnoses:report.diagnoses,Repairs:report.repairs,'Test amendments':report.test_amendments,'Test executions':report.test_runs}).map(([k,v])=>
       <details className="record" key={k}><summary>{k} · {v?.length??0}</summary><pre className="code">{JSON.stringify(v,null,2)}</pre></details>)}
   </details>
 </section>
}
