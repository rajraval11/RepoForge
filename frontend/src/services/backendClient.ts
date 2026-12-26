export type Status='queued'|'running'|'failed'|'cancelled'|'partial'|'completed'
export interface Health { llm_provider:string; gemini_configured:boolean; orchestration_available:boolean; sandbox:{available:boolean;image?:string;reason?:string}; archive_preview?:boolean }
export interface Project {id:string;name:string;latest_run_id:string|null;paper_filename:string|null;updated_at:string;status:string}
export interface Run {
 id:string;project_id:string;status:Status;stage:string|null;progress:number;created_at:string;provider:string|null
 error:{code:string;message:string}|null
 usage:{tokens?:number;elapsed_seconds?:number;model?:string;cache_hits?:number}
 config:{max_tokens:number;max_runtime_seconds:number;max_experiments:number;max_repair_iterations:number}
}
export interface TimelineEvent {id:string;run_id:string;type:string;stage:string|null;message:string;timestamp:string}
export interface Submission {paper:File;dataset:File|null;objective:string;budget:Run['config']}
export interface Claim {id:string;statement:string;source_page:number;source_excerpt:string;explanation:string|null;verdict:string;test_ids:string[];implementation_paths:string[];equation_ids:string[];experiment_ids:string[]}
export interface Graph {nodes:{id:string;label:string;type:string;data?:Record<string,unknown>}[];edges:{source:string;target:string;relationship:string}[]}
export interface Version {path:string;version:number;author:string;role:string;sha256:string;reason?:string;frozen:boolean}
export interface TestRow {id:string;name:string;status:string;duration_ms:number|null;error:string|null;expected:string|null;actual:string|null;claim_ids:string[]}
export interface Experiment {
 id:string;status:string;hypothesis:string;dataset:string|null;conclusion:string|null;comparison_valid:boolean|null
 configuration:{primary_metric?:string;seeds?:number[];varied?:Record<string,unknown>}
 metrics:{primary_metric?:string;overall_mean?:number;per_value?:Record<string,{mean:number;std:number;n:number}>}|null
 reported_metrics:Record<string,unknown>|null
}
export interface Assumption {id:string;status:string;description:string;risk_level:string;chosen_interpretation:string;observed_impact:string|null;uncertainty:string|null}
interface Extraction {run_id:string;equations:{id:string;text:string;source_page:number}[];warnings:string[];requirements:string[]}
export interface Report {
 run_status:Status;title:string|null;scope:string;provider?:{name:string;model:string}|null;limitations:string[];repairs:unknown[];diagnoses:unknown[];test_amendments:unknown[];test_runs:unknown[]
 summary:{mutation_score:number|null;repair_iterations_used:number;tokens_used:number;comparisons?:Record<string,number>}
}
const EXTRACTION_PROGRESS=0.18
export const finished=(s:Status)=>s!=='queued'&&s!=='running'
export function passRate(tests:{status:string}[]){
 const ran=tests.filter(t=>['passed','failed'].includes(t.status))
 return ran.length?ran.filter(t=>t.status==='passed').length/ran.length:null
}
export function readiness(h:Health|null){
 if(!h)return 'Connect to the local backend to start a run.'
 if(h.archive_preview)return 'Read-only archive. Start the native backend for new runs.'
 if(!h.orchestration_available)return 'Workflow unavailable. Check checkpoint storage.'
 if(!h.sandbox.available)return 'Docker sandbox unavailable. Check Docker Desktop and the sandbox image.'
 if(h.llm_provider==='gemini'&&!h.gemini_configured)return 'Gemini is not configured on the backend.'
 return ''
}
export function normalizeUrl(raw:string){
 const u=new URL(raw.trim())
 if(!['http:','https:'].includes(u.protocol)||!['localhost','127.0.0.1','[::1]'].includes(u.hostname)
   ||u.username||u.password||u.search||u.hash||!['','/api/v1'].includes(u.pathname.replace(/\/+$/,'')))
   throw Error('Enter a local URL such as http://localhost:8000/api/v1')
 return u.origin+'/api/v1'
}
async function check(res:Response){
 if(res.ok)return
 const e=(await res.json().catch(()=>null))?.error
 throw Object.assign(Error([e?.message||'HTTP '+res.status,e?.details?.reason].filter(Boolean).join(' · ')),{code:e?.code})
}
const enc=encodeURIComponent
const project=(id:string)=>'/projects/'+enc(id)
const run=(id:string)=>'/runs/'+enc(id)
export function apiClient(raw:string){
 const base=normalizeUrl(raw)
 async function get<T>(path:string,init:RequestInit={}):Promise<T>{
   const res=await fetch(base+path,{signal:AbortSignal.timeout(30000),...init})
   await check(res)
   return res.json()
 }
 const post=<T>(path:string,data?:unknown)=>get<T>(path,{method:'POST',...(data?{headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}:{})})
 async function upload(id:string,kind:string,file:File){
   const form=new FormData()
   const ext=file.name.split('.').pop()?.toLowerCase()
   const mime=kind==='paper'?'application/pdf':ext==='json'?'application/json':ext==='csv'?'text/csv':'application/octet-stream'
   form.append('file',file.slice(0,file.size,mime),file.name)
   return get<Project>(project(id)+'/'+kind,{method:'POST',body:form})
 }
 return {
   base,
   health:()=>get<Health>('/health',{signal:AbortSignal.timeout(8000)}),
   projects:()=>get<Project[]>('/projects'),
   runs:(id:string)=>get<Run[]>(project(id)+'/runs'),
   run:(id:string)=>get<Run>(run(id)),
   control:(id:string,action:'cancel'|'resume')=>post<Run>(run(id)+'/'+action),
   paperUrl:(id:string)=>base+project(id)+'/paper?format=pdf',
   paper:(id:string)=>get<{pages:{page:number;text:string}[];dataset_filename:string|null}>(project(id)+'/paper'),
   reportUrl:(id:string)=>base+run(id)+'/report?format=html',
   file:(id:string,path:string,version:number)=>get<{content:string}>(run(id)+'/file?path='+enc(path)+'&version='+version),
   async launch({paper,dataset,budget,objective}:Submission,step:(s:string)=>void){
     if(!/\.pdf$/i.test(paper.name)||!paper.size||paper.size>25*1024**2)throw Error('Choose a PDF up to 25 MiB.')
     if(dataset&&(!/\.(csv|json|npy|npz)$/i.test(dataset.name)||!dataset.size||dataset.size>4*1024**2))throw Error('Choose a CSV, JSON, NPY or NPZ up to 4 MiB.')
     step('Creating project')
     const p=await post<Project>('/projects',{name:paper.name.slice(0,-4).trim().slice(0,200)||'Paper',objective:objective.trim()||null})
     step('Uploading paper')
     await upload(p.id,'paper',paper)
     if(dataset){step('Uploading dataset');await upload(p.id,'dataset',dataset)}
     step('Starting run')
     return post<Run>(project(p.id)+'/runs',budget)
   },
   async download(id:string){
     const r=await fetch(base+run(id)+'/download')
     await check(r)
     if(!r.headers.get('content-type')?.includes('application/zip'))throw Error('Expected a ZIP package.')
     return r.blob()
   },
   async evidence(r:Run){
     const path=run(r.id)
     const [claims,graph,files,versions,tests,experiments,assumptions,extraction,report]=await Promise.all([
       get<Claim[]>(path+'/claims'),get<Graph>(path+'/graph'),get<Version[]>(path+'/files'),get<Version[]>(path+'/versions'),
       get<TestRow[]>(path+'/tests'),get<Experiment[]>(path+'/experiments'),get<Assumption[]>(path+'/assumptions'),
       // Requirements are stored once the extraction stage completes (progress 0.18). Asking earlier only produces a 404.
       r.progress>=EXTRACTION_PROGRESS?get<Extraction>(project(r.project_id)+'/extraction').catch(e=>{if(e.code==='EXTRACTION_NOT_AVAILABLE')return null;throw e}):Promise.resolve(null),
       finished(r.status)?get<Report>(path+'/report').catch(e=>{if(e.code==='REPORT_NOT_READY')return null;throw e}):null
     ])
     return {claims,graph,files,versions,tests,experiments,assumptions,extraction:extraction?.run_id===r.id?extraction:null,report}
   },
   events(id:string,after:string,receive:(e:TimelineEvent)=>void,onDisconnect:()=>void){
     const stream=new EventSource(base+run(id)+'/events'+(after?'?after='+enc(after):''))
     stream.onmessage=message=>{
       let event:TimelineEvent
       try{event=JSON.parse(message.data)}catch{return}
       if(event.id&&event.run_id===id)receive(event)
     }
     stream.onerror=onDisconnect
     return ()=>stream.close()
   }
 }
}
export type Client=ReturnType<typeof apiClient>
export type Evidence=Awaited<ReturnType<Client['evidence']>>
