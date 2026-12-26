// Read-only verification. Only calls GET endpoints on a loopback FastAPI server.
import assert from 'node:assert/strict'
import {createServer} from 'vite'
import {createElement} from 'react'
import {renderToStaticMarkup} from 'react-dom/server'
import {apiClient, finished} from './src/services/backendClient.ts'

const api=apiClient(process.argv[2]||'http://localhost:8000')
const health=await api.health()
console.log('Provider',health.llm_provider,'Docker',health.sandbox.available)
const cors=await fetch(api.base+'/health',{headers:{Origin:'http://localhost:5173'}})
assert.equal(cors.headers.get('access-control-allow-origin'),'http://localhost:5173')
const projects=(await api.projects()).filter(p=>p.latest_run_id)
const vite=await createServer({server:{middlewareMode:true,hmr:false,watch:null},optimizeDeps:{noDiscovery:true}})
try{
 const views=await vite.ssrLoadModule('/src/workspaces/Evidence.tsx')
 const {default:App}=await vite.ssrLoadModule('/src/App.tsx')
 assert.match(renderToStaticMarkup(createElement(App)),/Upload Paper/)
 let checked=0
 for(const project of projects.slice(0,10)){
   const run=await api.run(project.latest_run_id)
   if(!finished(run.status))continue
   const data=await api.evidence(run)
   assert.ok(data.report,'Missing report for '+run.id)
   for(const [name,heading] of Object.entries({PaperAndCode:'Scientific claims',VisualExplorer:'Evidence graph',ValidationLab:'Independent tests',Results:'Reproduction report'})){
     const html=renderToStaticMarkup(createElement(views[name],{api,run,data}))
     assert.ok(html.includes(heading),name)
     assert.doesNotMatch(html,/NaN%|undefined%|Invalid Date/)
   }
   console.log('Rendered four views',run.id,run.status,data.claims.length,'claims',data.tests.length,'test entries')
   checked++
 }
 assert.ok(checked>0,'No saved terminal runs available to verify')
}finally{
 await vite.close()
}
