import {Component,lazy,Suspense,useState,type ReactNode} from 'react'
import {ArrowLeft,ChevronDown,FlaskConical,GitPullRequest,GraduationCap,Layers3,FileCheck2,ArrowRight,Timer} from 'lucide-react'
import {Surface} from '../components/ScientificArt'
import {PRESET_RUNS} from '../data/presets'
import {Workbench} from './Workbench'
import type {ReproductionRun,WorkspaceTab} from '../types/contracts'
import './examples.css'

const Explorer=lazy(()=>import('./DigitalTwinView').then(m=>({default:m.DigitalTwinView})))
const screens=[['workbench','Paper & Code'],['digital-twin','Visual Explorer'],['lab-bench','Validation Lab'],['passport-arena','Results & Reports']] as const
type Props={run:ReproductionRun;tab:WorkspaceTab;navigate:(tab:WorkspaceTab)=>void;switchExample:(id:string)=>void}

class ExampleBoundary extends Component<{children:ReactNode}>{
  state={unavailable:false}
  static getDerivedStateFromError(){return {unavailable:true}}
  render(){
    return this.state.unavailable
      ? <section role="alert" className="panel"><h2>3D view unavailable</h2><p>Check WebGL 2 support, or use Paper &amp; Code to explore the example.</p>
        <button className="action" onClick={()=>this.setState({unavailable:false})}>Try again</button></section>
      : this.props.children
  }
}

export function ExampleWorkspace({run,tab,navigate,switchExample}:Props){
  const [claimId,select]=useState(()=>run.paper.claims.find(c=>c.pageNumber===3)?.id??run.paper.claims[0].id)
  const claim=run.paper.claims.find(c=>c.id===claimId)!
  const [step,seek]=useState(run.twinConfig.defaultStep)
  const [params,adjust]=useState(()=>run.twinConfig.parameters.map(p=>p.defaultValue))
  return <div className="demo">
    <header className="run-header">
      <div className="run-heading row">
        <Surface/>
        <div>
          <div className="demo-meta"><GraduationCap size={17}/> Illustrative demo <span>·</span> No model or Docker run</div>
          <h1>{run.paper.title}</h1>
        </div>
        <div className="demo-tools">
          <button className="action" onClick={()=>navigate('launchpad')}><ArrowLeft size={15}/> Projects</button>
          <label><select aria-label="Switch example" value={run.id} onChange={e=>switchExample(e.target.value)}>
            {PRESET_RUNS.map((r,i)=><option key={r.id} value={r.id}>{['Focal Loss','Modified AdamW','Spectral RMSNorm'][i]}</option>)}
          </select><ChevronDown size={15}/></label>
        </div>
      </div>
      <div className="run-tabs">
        {screens.map(([id,label])=><button className={'action '+(tab===id?'primary':'')} aria-current={tab===id?'page':undefined} key={id} onClick={()=>navigate(id)}>{label}</button>)}
      </div>
    </header>
    {tab==='digital-twin'?<ExampleBoundary><Suspense fallback={<div className="panel" role="status">Loading interactive plot…</div>}>
      <Explorer {...{run,step,seek,params,adjust,claim,select,navigate}}/>
    </Suspense></ExampleBoundary>:
      tab==='workbench'?<Workbench {...{run,claim,select}}/>:
      tab==='lab-bench'?<Validation run={run}/>:<Results run={run} navigate={navigate}/>}
  </div>
}

export function Checks({run}:{run:ReproductionRun}){
  return <section className="panel">
    <h2><FlaskConical/>Example tests</h2>
    <p className="muted">Open a check to see the sample assertion and log. These tests have not been executed.</p>
    {run.tests.map(test=><details className="demo-fold" key={test.id}>
      <summary><ChevronDown/><span>{test.name}<small>Tier {test.tier} · {test.tierLabel}</small></span>
        <span className={'pill '+(test.status==='PASSED'?'good':test.status==='SKIPPED'?'off':'bad')}>{test.status.toLowerCase()}</span></summary>
      <p>{test.assertionSummary}</p>
      <p className="muted">Residual {test.residual} · {test.durationMs} ms</p>
      <pre className="code">{test.stdoutLog}</pre>
    </details>)}
  </section>
}

export function Repairs({run}:{run:ReproductionRun}){
  return <section className="panel">
    <h2><GitPullRequest/>Example repair</h2>
    {run.repairAudit.map(item=><div key={item.id} className="repair-steps">
      <div><strong>First draft</strong><p>{item.summary.replace(/^Attempt v1:\s*/i,'')}</p></div>
      <div><strong>Diagnosis</strong><p>{item.diagnosis}</p></div>
      <div><strong>Revised code</strong><p>{item.selfRepair}</p><p>{item.improvementNote}</p></div>
      {item.zeroTestWeakeningVerified&&<small>The same checks apply to both versions.</small>}
    </div>)}
  </section>
}

function Validation({run}:{run:ReproductionRun}){
  return <div className="demo-grid">
    <div className="demo-stack">
      <Checks run={run}/>
      <section className="panel"><h2><Layers3/>Assumptions</h2>
        {run.registeredAssumptions.map(note=><p key={note}>{note}</p>)}
        {run.paper.ambiguities.map(a=><details key={a.id} className="demo-fold">
          <summary><ChevronDown/>{a.parameter}</summary><p>{a.description}</p>
          <p>{a.preregisteredRange} · Default {a.selectedDefault}</p><p>{a.sensitivityFinding}</p>
        </details>)}
      </section>
    </div>
    <Repairs run={run}/>
  </div>
}

function Results({run,navigate}:Pick<Props,'run'|'navigate'>){
  return <div className="demo-grid">
    <div className="demo-stack">
      <section className="panel"><h2><FileCheck2/>Example report</h2>
        <p className="muted">These sample findings illustrate the report format. Moving the plot controls does not change them.</p>
        {run.paper.claims.map(c=><article key={c.id} className="demo-result">
          <div className="row"><strong>{c.title}</strong><span className={'pill '+(c.verdict==='VERIFIED'?'good':'warn')}>{c.verdict.toLowerCase()}</span></div>
          <p>{c.summary}</p></article>)}
        <h3>Limitations</h3>{run.limitations.map(l=><p key={l}>{l}</p>)}
      </section>
      <section className="panel"><h2>Reproduce your own paper</h2><p>Upload a PDF and run the analysis to generate a downloadable report and code package.</p>
        <button className="action primary" onClick={()=>navigate('launchpad')}>Go to projects <ArrowRight size={15}/></button></section>
    </div>
    <section className="panel"><h2><Timer/>Example pipeline</h2>
      <p className="muted">Illustrative timing · {run.elapsedSeconds}s of {run.budgetSeconds}s</p>
      {run.stageTrace.map(st=><details key={st.stage} className="demo-fold">
        <summary><ChevronDown/><span>{st.label}<small>{st.status} · {(st.elapsedMs/1000).toFixed(1)}s</small></span></summary>
        <p>{st.detail}</p><small>{st.agentBoundary}</small>
      </details>)}
    </section>
  </div>
}
