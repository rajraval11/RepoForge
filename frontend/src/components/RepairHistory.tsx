import type {Report} from '../services/backendClient'

const words=(s:string)=>s.replaceAll('_',' ')
type Rec=Record<string,unknown>
const arr=(v:unknown):Rec[]=>Array.isArray(v)?v as Rec[]:[]
const list=(v:unknown):string[]=>Array.isArray(v)?v.map(String):[]

/** Debugging and repair timeline built only from recorded attempts, diagnoses, repairs and test amendments. */
export function RepairHistory({report}:{report:Report}){
  const runs=arr(report.test_runs),diags=arr(report.diagnoses),repairs=arr(report.repairs),amendments=arr(report.test_amendments)
  if(!runs.length&&!diags.length&&!repairs.length&&!amendments.length)
    return <p className="muted">No test execution is recorded for this run.</p>
  const clean=runs.length>0&&diags.length===0&&repairs.length===0&&amendments.length===0&&Number(runs[runs.length-1].failed)===0
  return <div className="space-y-3">
    {clean&&<p>The first execution of the frozen tests passed every executed assertion, so no diagnosis, repair or test amendment was needed.</p>}
    <ol className="space-y-3">
      {runs.map((r,i)=>{
        const n=Number(r.attempt)||i+1
        const diag=diags.find(d=>String(d.id)===`diag-${n}`)||diags[i]
        const repair=repairs.find(x=>Number(x.iteration)===n)
        const failing=list(r.failing_tests)
        return <li key={n} className="record space-y-1.5">
          <div className="row"><strong>Execution {n}</strong>
            <span className="muted">{String(r.passed)} passed · {String(r.failed)} failed or errored · {String(r.skipped)} skipped · {Number(r.duration_s).toFixed(1)}s</span></div>
          {failing.length>0&&<p className="muted">Failing: {failing.join(', ')}</p>}
          {diag&&<div className="notice">
            <strong>Diagnosis · {words(String(diag.category))}</strong> → {words(String(diag.recommendation))}
            <p>{String(diag.summary)}</p>
            {list(diag.evidence).slice(0,3).map((e,k)=><code key={k} className="block text-xs">{e.slice(0,200)}</code>)}
          </div>}
          {repair&&<div className="record">
            <strong>Repair {String(repair.iteration)}{repair.rejected?' · rejected by the test-tuning guard':''}</strong>
            <p>{String(repair.root_cause)}</p>
            {arr(repair.files).length>0?<p className="muted">Changed {arr(repair.files).map(f=>`${f.path} v${f.version}`).join(', ')}</p>
              :<p className="muted">No code change was made.{repair.notes?' '+String(repair.notes).slice(0,240):''}</p>}
          </div>}
        </li>
      })}
    </ol>
    {amendments.length>0&&<div className="space-y-2">
      <h3 className="font-semibold">Frozen tests amended · {amendments.length}</h3>
      <p className="muted">Tests are frozen before any code exists. Each amendment is recorded with a justification and should be reviewed by a person.</p>
      {amendments.map((a,i)=><div className="record" key={i}>
        <code>{String(a.path)} v{String(a.from_version)} → v{String(a.to_version)}</code> <span className="muted">by {String(a.author)}</span>
        <p>{String(a.justification)}</p>
      </div>)}
    </div>}
  </div>
}
