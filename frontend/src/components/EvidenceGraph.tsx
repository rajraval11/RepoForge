import {useMemo,useState} from 'react'
import type {Graph} from '../services/backendClient'
import {toneOf} from '../lib/status'

type GNode=Graph['nodes'][number]
const COLUMNS=[
  {type:'equation',title:'Equations'},
  {type:'claim',title:'Claims'},
  {type:'file',title:'Generated code'},
  {type:'test',title:'Independent tests'},
  {type:'experiment',title:'Experiments'},
  {type:'assumption',title:'Assumptions'}
] as const
// Only these relationships are drawn; the rest (page sources, components, verdict nodes) are shown as node details.
const DRAWN=new Set(['claim|equation','claim|file','claim|test','claim|experiment','assumption|experiment'])
const W=150,H=26,GAP=34,STEP=H+8,TOP=34

export const TONE={
  good:{fill:'#dcfce7',stroke:'#15803d'},bad:{fill:'#fee2e2',stroke:'#b91c1c'},warn:{fill:'#fef3c7',stroke:'#b45309'},
  off:{fill:'#f5f5f4',stroke:'#a8a29e'},info:{fill:'#dbeafe',stroke:'#1d4ed8'},plain:{fill:'#ffffff',stroke:'#78716c'}
}
const short=(s:string,n=24)=>s.length>n?s.slice(0,n-1)+'…':s
const words=(s:string)=>s.replaceAll('_',' ')

export function EvidenceGraph({graph}:{graph:Graph}){
  const {nodes,edges}=graph
  const model=useMemo(()=>{
    const byId=new Map(nodes.map(n=>[n.id,n]))
    const verdictOf=new Map<string,GNode>()
    for(const e of edges)if(e.relationship==='concluded_as'){const v=byId.get(e.target);if(v)verdictOf.set(e.source,v)}
    const pos=new Map<string,{x:number;y:number}>()
    const cols=COLUMNS.map((c,ci)=>{
      const list=nodes.filter(n=>n.type===c.type)
      list.forEach((n,i)=>pos.set(n.id,{x:ci*(W+GAP)+8,y:TOP+i*STEP}))
      return {...c,list}
    })
    const links=edges.filter(e=>{
      const a=byId.get(e.source),b=byId.get(e.target)
      return a&&b&&(DRAWN.has(a.type+'|'+b.type)||DRAWN.has(b.type+'|'+a.type))&&pos.has(a.id)&&pos.has(b.id)
    })
    const rows=Math.max(1,...cols.map(c=>c.list.length))
    return {byId,verdictOf,pos,cols,links,height:TOP+rows*STEP+8,width:COLUMNS.length*(W+GAP)-GAP+16}
  },[nodes,edges])
  const first=nodes.find(n=>n.type==='claim')||nodes[0]
  const [selectedId,select]=useState(first?.id||'')
  const selected=model.byId.get(selectedId)||first
  if(!nodes.length)return <p className="muted">The graph is built when the run finishes. Nothing to show yet.</p>

  const neighbours=new Set<string>()
  const around=edges.filter(e=>e.source===selected?.id||e.target===selected?.id)
  for(const e of around){neighbours.add(e.source);neighbours.add(e.target)}
  const active=(id:string)=>!selected||id===selected.id||neighbours.has(id)
  const colourOf=(n:GNode)=>{
    const d=(n.data||{}) as Record<string,unknown>
    if(n.type==='claim')return TONE[toneOf(String((model.verdictOf.get(n.id)?.data as Record<string,unknown>|undefined)?.verdict||''))]
    if(n.type==='test'||n.type==='experiment')return TONE[toneOf(String(d.status||''))]
    if(n.type==='assumption')return TONE[d.risk==='high'?'bad':d.risk==='medium'?'warn':'plain']
    return TONE.plain
  }
  const detail=selected&&(()=>{
    const d=(selected.data||{}) as Record<string,unknown>
    const verdict=model.verdictOf.get(selected.id)
    const linked=around.map(e=>{
      const other=model.byId.get(e.source===selected.id?e.target:e.source)
      return other&&{rel:e.relationship,node:other}
    }).filter(Boolean) as {rel:string;node:GNode}[]
    return {d,verdict,linked}
  })()
  return <div className="space-y-3">
    <div className="overflow-x-auto" role="group" aria-label="Evidence graph. Select a node to highlight its links.">
      <svg width={model.width} height={model.height} viewBox={`0 0 ${model.width} ${model.height}`} className="block mx-auto" style={{minWidth:model.width}}>
        {model.cols.map((c,ci)=><text key={c.type} x={ci*(W+GAP)+8} y={16} className="fill-stone-500" fontSize={11} fontWeight={600}>{c.title} · {c.list.length}</text>)}
        {model.links.map((e,i)=>{
          let a=model.byId.get(e.source)!,b=model.byId.get(e.target)!
          let pa=model.pos.get(a.id)!,pb=model.pos.get(b.id)!
          if(pa.x>pb.x){[a,b]=[b,a];[pa,pb]=[pb,pa]}
          const x1=pa.x+W,y1=pa.y+H/2,x2=pb.x,y2=pb.y+H/2,mx=(x1+x2)/2
          const on=selected&&(e.source===selected.id||e.target===selected.id)
          return <path key={i} d={`M${x1},${y1} C${mx},${y1} ${mx},${y2} ${x2},${y2}`} fill="none"
            stroke={on?'#0f766e':'#a8a29e'} strokeWidth={on?2:1} opacity={on?1:selected?0.18:0.45}/>
        })}
        {model.cols.flatMap(c=>c.list).map(n=>{
          const p=model.pos.get(n.id)!,col=colourOf(n),on=n.id===selected?.id
          return <g key={n.id} role="button" tabIndex={0} aria-label={`${n.type}: ${n.label}`} aria-pressed={on} style={{cursor:'pointer'}}
            opacity={active(n.id)?1:0.3} onClick={()=>select(n.id)} onKeyDown={e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();select(n.id)}}}>
            <title>{n.label}</title>
            <rect x={p.x} y={p.y} width={W} height={H} rx={4} fill={col.fill} stroke={on?'#18181b':col.stroke} strokeWidth={on?2.5:1}/>
            <text x={p.x+8} y={p.y+H/2+4} fontSize={11} className="fill-zinc-900">{short(n.type==='file'?n.label.replace('reproduction/',''):n.label,n.type==='claim'?24:23)}</text>
          </g>
        })}
      </svg>
    </div>
    <div className="flex flex-wrap gap-3 muted" aria-label="Colour legend">
      {([['good','supported / passed'],['warn','partial / inconclusive / medium risk'],['bad','contradicted / failed / high risk'],['off','not tested / skipped']] as const).map(([k,l])=>
        <span key={k} className="inline-flex items-center gap-1"><span style={{background:TONE[k].fill,border:'1px solid '+TONE[k].stroke}} className="inline-block w-3 h-3 rounded-sm"/>{l}</span>)}
    </div>
    {selected&&detail&&<div className="record space-y-2" aria-live="polite">
      <small className="muted">{selected.type} · {selected.id}</small>
      <p><strong>{selected.label}</strong></p>
      {detail.verdict&&<p>Verdict: <strong>{words(String((detail.verdict.data as Record<string,unknown>)?.verdict||detail.verdict.label))}</strong>
        <span className="muted"> — {String((detail.verdict.data as Record<string,unknown>)?.explanation||'')}</span></p>}
      {typeof detail.d.excerpt==='string'&&<blockquote className="border-l-2 border-amber-500 pl-3 italic">{detail.d.excerpt}</blockquote>}
      {typeof detail.d.status==='string'&&<p className="muted">Status: {words(detail.d.status)}{typeof detail.d.category==='string'?' · '+detail.d.category:''}</p>}
      {typeof detail.d.description==='string'&&<p className="muted">{detail.d.description}</p>}
      {detail.linked.length>0&&<div>
        <p className="muted">Linked evidence ({detail.linked.length}) — select to follow</p>
        <div className="flex flex-wrap gap-1.5 mt-1">{detail.linked.map(({rel,node},i)=>
          <button key={i} className="action" style={{padding:'3px 8px',fontSize:12}} onClick={()=>select(node.id)} title={node.label}>
            {words(rel)} · {node.type}: {short(node.label,34)}</button>)}</div>
      </div>}
    </div>}
  </div>
}
