import {test} from 'node:test'
import assert from 'node:assert/strict'
import {apiClient,finished,normalizeUrl,passRate,readiness,type Health} from './backendClient.ts'

const api=apiClient('http://localhost:8000')
const budget={max_tokens:50000,max_runtime_seconds:120,max_repair_iterations:3,max_experiments:2}
const paper=new File(['%PDF-1.4'],'Example.pdf')
const objective='Test a claim'
const health:Health={llm_provider:'offline',orchestration_available:true,gemini_configured:false,sandbox:{available:true}}

test('production requests, downloads and evidence links stay on the website origin',async t=>{
 const deployed=apiClient('/api/v1')
 const seen:string[]=[]
 t.mock.method(globalThis,'fetch',async(url:string)=>{
   seen.push(url)
   return url.endsWith('/download')?new Response('PK',{headers:{'content-type':'application/zip'}}):Response.json(health)
 })
 await deployed.health()
 await deployed.download('r')
 assert.deepEqual(seen,['/api/v1/health','/api/v1/runs/r/download'])
 assert.equal(deployed.paperUrl('p'),'/api/v1/projects/p/paper?format=pdf')
 assert.equal(deployed.reportUrl('r'),'/api/v1/runs/r/report?format=html')
 for(const path of ['//evil.test/api/v1','/api/v1?redirect=x','/api/v1/../other'])assert.throws(()=>apiClient(path))
})
test('absolute development URLs only accept local FastAPI roots or versioned API paths',()=>{
 assert.equal(normalizeUrl(api.base+'/'),api.base)
 assert.equal(normalizeUrl('http://127.0.0.1:8000/'),'http://127.0.0.1:8000/api/v1')
 for(const url of ['https://example.org','http://localhost:8000/docs','file:///x','http://localhost@evil.test','http://localhost/?key=123'])assert.throws(()=>normalizeUrl(url))
})
test('unavailable or read-only engines cannot launch',()=>{
 assert.equal(readiness(health),'')
 for(const h of [null,{...health,archive_preview:true},{...health,llm_provider:'gemini'},{...health,sandbox:{available:false}},{...health,orchestration_available:false}])assert.ok(readiness(h))
})
test('skips and inconclusive tests never count as passes or contradictions',()=>{
 const score=(...values:string[])=>passRate(values.map(status=>({status})))
 assert.equal(score('skipped','inconclusive'),null)
 assert.equal(score('passed','failed','skipped'),0.5)
 assert.equal(score('failed'),0)
 assert.equal(finished('partial'),true)
 assert.equal(finished('running'),false)
})
test('PDF, optional dataset and budget reach their own API endpoints',async t=>{
 const seen:Request[]=[]
 t.mock.method(globalThis,'fetch',async(url:string,init:RequestInit)=>{
   seen.push(new Request(url,init))
   return Response.json({id:seen.length===1?'p':'r'})
 })
 for(const ext of ['csv','json','npy','npz','']){
   seen.length=0
   const dataset=ext?new File(['1'],'data.'+ext):null
   const result=await api.launch({paper,dataset,budget,objective},()=>{})
   assert.equal(result.id,'r')
   assert.deepEqual(seen.map(r=>r.url.slice(api.base.length)),['/projects','/projects/p/paper',...(ext?['/projects/p/dataset']:[]),'/projects/p/runs'])
   assert.ok(seen.every(r=>r.method==='POST'))
   assert.deepEqual(await seen[0].json(),{name:'Example',objective})
   assert.equal(((await seen[1].formData()).get('file') as File).type,'application/pdf')
   if(dataset)assert.equal(((await seen[2].formData()).get('file') as File).name,dataset.name)
   assert.deepEqual(await seen.at(-1)!.json(),budget)
 }
})
test('invalid selections are rejected before creating projects',async t=>{
 const network=t.mock.method(globalThis,'fetch',async()=>Response.error())
 for(const dataset of [new File(['x'],'a.exe'),new File([],'empty.csv')])
   await assert.rejects(api.launch({paper,dataset,budget,objective},()=>{}),/CSV/)
 await assert.rejects(api.launch({paper:new File([], 'a.pdf'),dataset:null,budget,objective},()=>{}),/PDF/)
 assert.equal(network.mock.callCount(),0)
})
test('cancel, resume, version query and API errors',async t=>{
 const seen:string[]=[]
 t.mock.method(globalThis,'fetch',async(url:string,init:RequestInit)=>{
   seen.push((init?.method||'GET')+' '+url.slice(api.base.length))
   return url.endsWith('download')?Response.json({error:{message:'No package',code:'NOT_READY'}},{status:409}):Response.json({})
 })
 await api.control('r','cancel')
 await api.control('r','resume')
 await api.file('r','a/b.py',2)
 await assert.rejects(api.download('r'),{message:'No package',code:'NOT_READY'})
 assert.deepEqual(seen,['POST /runs/r/cancel','POST /runs/r/resume','GET /runs/r/file?path=a%2Fb.py&version=2','GET /runs/r/download'])
})
test('accepts ZIP files and rejects other responses',async t=>{
 let mime='application/zip'
 t.mock.method(globalThis,'fetch',async()=>new Response('PK',{headers:{'Content-Type':mime}}))
 assert.equal(await (await api.download('r')).text(),'PK')
 mime='text/html'
 await assert.rejects(api.download('r'),/ZIP/)
})
test('SSE uses the cursor, filters other runs and closes when leaving',()=>{
 const orig=Object.getOwnPropertyDescriptor(globalThis,'EventSource')
 let closed=false, instance!:Stream
 class Stream {
   onmessage!:(m:{data:string})=>void
   constructor(url:string){instance=this;assert.equal(url,api.base+'/runs/r/events?after=e1')}
   close(){closed=true}
 }
 Object.defineProperty(globalThis,'EventSource',{value:Stream,configurable:true})
 try{
   const seen:string[]=[]
   const close=api.events('r','e1',e=>seen.push(e.id),()=>{})
   for(const run_id of ['other','r'])instance.onmessage({data:JSON.stringify({run_id,id:'e2'})})
   close()
   assert.deepEqual(seen,['e2'])
   assert.equal(closed,true)
 }finally{
   if(orig)Object.defineProperty(globalThis,'EventSource',orig)
   else Reflect.deleteProperty(globalThis,'EventSource')
 }
})
