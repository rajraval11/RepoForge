import {useEffect,useRef,useState} from 'react'
import {Activity,ArrowUpRight,Box,Pause,Play,RotateCcw,SlidersHorizontal} from 'lucide-react'
import type {CodeVersionMode,PaperClaim,ReproductionRun,TwinViewMode,WorkspaceTab} from '../types/contracts'
import {evaluateAtStep,formatSci,TWIN_STEP_COUNT} from '../math/twins'
import {AlgorithmicTwin3D} from '../components/AlgorithmicTwin3D'
import {CodeTracePanel} from '../components/CodeTracePanel'
import {PdfPageViewer} from '../components/PdfPageViewer'
import {TrajectoryChart} from '../components/TrajectoryChart'
import {Claims} from './Workbench'
import {Checks,Repairs} from './ExampleWorkspace'

type Props={
  run:ReproductionRun; claim:PaperClaim; select:(id:string)=>void
  step:number; seek:(s:number)=>void; params:number[]; adjust:(p:number[])=>void
  navigate:(tab:WorkspaceTab)=>void
}

const guides={
  loss_manifold:{title:'Focal loss surface',labels:['Focusing power','Class weight'],hint:'Raise γ to see how quickly the loss falls for easy predictions.'},
  optimization_landscape:{title:'Optimizer path',labels:['Bias exponent','Learning rate'],hint:'Vary the learning rate and compare how the two paths move through the valley.'},
  spectral_stability:{title:'Spectral energy',labels:['Stability term','Gate strength'],hint:'Lower ε and watch the draft near the low-variance edge of the surface.'}
}

export function DigitalTwinView({run,claim,select,step,seek,params,adjust,navigate}:Props){
  const config=run.twinConfig
  const guide=guides[config.twinType]
  const [page,browse]=useState(claim.pageNumber)
  const [playing,play]=useState(false)
  const [hasGL]=useState(()=>{
    const gl=document.createElement('canvas').getContext('webgl2')
    gl?.getExtension('WEBGL_lose_context')?.loseContext()
    return Boolean(gl)
  })
  const [viewMode,view]=useState<TwinViewMode|'chart'>(hasGL?'surface':'chart')
  const [version,change]=useState<CodeVersionMode>('v2')
  const [oracle,setOracle]=useState(true)
  const [v1,setV1]=useState(true)
  const [v2,setV2]=useState(true)
  const code=useRef<HTMLDivElement>(null)
  const inputs={p1:params[0],p2:params[1]}
  const sample=evaluateAtStep(config.twinType,step,inputs)
  const file=run.files.find(f=>f.path===config.codeFilePath)??run.files[0]
  useEffect(()=>{
    if(!playing)return
    const id=window.setTimeout(()=>seek((step+1)%(TWIN_STEP_COUNT+1)),90)
    return ()=>window.clearTimeout(id)
  },[playing,step,seek])
  function inspect(v:CodeVersionMode){
    play(false)
    change(v)
    code.current?.scrollIntoView({block:'nearest'})
  }
  function reset(){
    play(false)
    seek(config.defaultStep)
    adjust(config.parameters.map(p=>p.defaultValue))
    setOracle(true);setV1(true);setV2(true)
    view(hasGL?'surface':'chart')
    change('v2')
  }
  function choose(id:string){
    const c=run.paper.claims.find(c=>c.id===id)
    if(c){select(id);browse(c.pageNumber)}
  }
  return <>
    <div className="demo-grid">
      <section className="demo-plot">
        <div className="row"><h2><Box/>{guide.title}</h2>
          {hasGL?<div className="demo-segment">
            {([['surface','3D Surface'],['isoline','Isoline'],['phase','Phase space'],['chart','2D']] as const).map(([mode,name])=>
              <button key={mode} aria-pressed={mode===viewMode} onClick={()=>view(mode)}>{name}</button>)}
          </div>:<small>2D view · WebGL unavailable</small>}
        </div>
        {viewMode==='chart'?<TrajectoryChart config={config} params={inputs} step={step} seek={s=>{play(false);seek(s)}} oracle={oracle} v1={v1} v2={v2}/>:
        <AlgorithmicTwin3D config={config} params={inputs} step={step} viewMode={viewMode}
          showOracle={oracle} showV1={v1} showV2={v2}
          onSelectV1Fault={()=>inspect('v1')} onSelectV2Curve={()=>inspect('v2')}/>}
        <div className="demo-legend">
          <label><input type="checkbox" checked={oracle} onChange={e=>setOracle(e.target.checked)}/>Reference</label>
          <label><input type="checkbox" checked={v1} onChange={e=>setV1(e.target.checked)}/>Draft v1</label>
          <label><input type="checkbox" checked={v2} onChange={e=>setV2(e.target.checked)}/>Repaired v2</label>
        </div>
        <div className="demo-play">
          <button onClick={()=>play(!playing)} aria-label={playing?'Pause trajectory playback':'Play trajectory playback'}>
            {playing?<Pause size={16} fill="currentColor"/>:<Play size={16} fill="currentColor"/>}
          </button>
          <span>Step</span>
          <input type="range" min={0} max={TWIN_STEP_COUNT} value={step} aria-label="Time-travel step t"
            onChange={e=>{play(false);seek(+e.target.value)}}/>
          <output>{step} / {TWIN_STEP_COUNT}</output>
        </div>
      </section>
      <aside className="demo-stack demo-controls">
        <section className="panel">
          <div className="row"><h2><SlidersHorizontal/>Parameters</h2>
            <button className="text-link" onClick={reset}><RotateCcw size={14}/>Reset</button>
          </div>
          <p className="muted">{guide.hint}</p>
          {config.parameters.map((p,i)=><label className="demo-range" key={p.key}>
            <span>{guide.labels[i]} <small>{p.label}</small></span>
            <output>{params[i].toFixed(String(p.step).split('.')[1]?.length??0)}</output>
            <input type="range" min={p.min} max={p.max} step={p.step} value={params[i]} aria-label={'Parameter '+p.label}
              onChange={e=>adjust(params.map((value,j)=>i===j?+e.target.value:value))}/>
          </label>)}
        </section>
        <section className="panel demo-reading">
          <div className="row"><h2><Activity/>Step {step}</h2>
            <span className={'pill '+(sample.withinTolerance?'good':'warn')}>{sample.withinTolerance?'Within tolerance':'Check gap'}</span>
          </div>
          <dl>
            <div><dt>Reference</dt><dd>{sample.zOracle.toFixed(7)}</dd></div>
            <div><dt>Repaired v2</dt><dd>{sample.zV2.toFixed(7)}</dd></div>
            <div><dt>Absolute gap</dt><dd>{formatSci(sample.divergence)}</dd></div>
          </dl>
          <button className="text-link" onClick={()=>inspect('diff')}>Compare code versions <ArrowUpRight size={15}/></button>
        </section>
      </aside>
    </div>
    <div className="demo-grid">
      <div className="demo-stack">
        <div ref={code}><CodeTracePanel file={file} version={version} onVersionChange={change} activeStep={step}
          activeLine={version==='v1'?sample.activeCodeLineV1:sample.activeCodeLineV2}/></div>
        <PdfPageViewer paper={run.paper} currentPage={page} onPageChange={browse} activeClaimId={claim.id} onSelectClaim={choose}/>
        <button className="text-link" onClick={()=>navigate('workbench')}>See claim map and files <ArrowUpRight size={15}/></button>
      </div>
      <div className="demo-stack">
        <Claims run={run} claim={claim} select={choose}/>
        <Repairs run={run}/>
      </div>
    </div>
    <Checks run={run}/>
  </>
}
