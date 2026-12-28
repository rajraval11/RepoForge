import {useState} from 'react'
import {ChevronDown,FileText,FolderOpen} from 'lucide-react'
import type {CodeVersionMode,PaperClaim,ReproductionRun} from '../types/contracts'
import {ClaimGraphSVG} from '../components/ClaimGraphSVG'
import {CodeTracePanel} from '../components/CodeTracePanel'
import {PdfPageViewer} from '../components/PdfPageViewer'

type Props={run:ReproductionRun;claim:PaperClaim;select:(id:string)=>void}

export function Claims({run,claim,select}:Props){
  return <section className="panel">
    <div className="row"><h2><FileText/>Paper claims</h2>
      <div className="demo-segment">{run.paper.claims.map(c=><button key={c.id} title={c.title}
        aria-pressed={claim.id===c.id} onClick={()=>select(c.id)}>{c.code}</button>)}</div>
    </div>
    <h3>{claim.title}</h3>
    <div className="demo-eq">{claim.equationDisplay}</div>
    <p>{claim.summary}</p>
    <div className="row"><small>Page {claim.pageNumber} · Column {claim.column} · Line {claim.line}</small>
      <span className={'pill '+(claim.verdict==='VERIFIED'?'good':'warn')}>{claim.verdict.toLowerCase()}</span></div>
    <details className="demo-fold"><summary><ChevronDown/>Assumptions and notes</summary><p>{claim.ambiguityLog}</p>
      {run.paper.ambiguities.map(a=><p key={a.id}><strong>{a.parameter} · {a.resolved?'Resolved':'Disclosed'}</strong> {a.sensitivityFinding}</p>)}
    </details>
    <details className="demo-fold"><summary><ChevronDown/>Variable symbols ({run.paper.symbols.length})</summary>
      {run.paper.symbols.map(s=><p key={s.symbol}><strong>{s.symbol}</strong> · {s.name} <small>{s.domain}</small></p>)}
    </details>
  </section>
}

export function Workbench({run,claim,select}:Props){
  const [page,browse]=useState(claim.pageNumber)
  const [path,open]=useState(claim.linkedFile)
  const [version,change]=useState<CodeVersionMode>('diff')
  const file=run.files.find(f=>f.path===path)??run.files[0]
  function choose(id:string){
    const next=run.paper.claims.find(c=>c.id===id)
    if(next){select(id);browse(next.pageNumber);open(next.linkedFile)}
  }
  function jump(path:string){
    open(path)
    document.getElementById('demo-files')?.scrollIntoView({block:'start'})
  }
  return <>
    <ClaimGraphSVG run={run} selectedClaimId={claim.id} onSelectClaim={choose} onJumpToFile={jump}/>
    <div className="demo-grid">
      <div className="demo-stack" id="demo-files">
        <div className="panel demo-files"><h2><FolderOpen/>Example files</h2>
          <select className="control" aria-label="Example file" value={file.path} onChange={e=>open(e.target.value)}>
            {run.files.map(f=><option key={f.path}>{f.path}</option>)}
          </select>
        </div>
        <CodeTracePanel file={file} version={version} onVersionChange={change}/>
        <PdfPageViewer paper={run.paper} currentPage={page} onPageChange={browse} activeClaimId={claim.id} onSelectClaim={choose}/>
      </div>
      <Claims run={run} claim={claim} select={choose}/>
    </div>
  </>
}
