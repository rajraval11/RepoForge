import type {Evidence,Run} from '../services/backendClient'

export const phases=[
  {label:'Read paper', stages:['extracting']},
  {label:'Design tests', stages:['planning']},
  {label:'Write code', stages:['implementing']},
  {label:'Test & repair', stages:['testing','debugging']},
  {label:'Experiment', stages:['experimenting']},
  {label:'Verify', stages:['verifying']},
  {label:'Report', stages:['reporting']}
]

// An event proves that a stage was reached, never that its tests passed.
// The workflow may skip experiments or loop back to debugging.
export function phaseStates(run:Pick<Run,'stage'|'status'>,events:{stage:string|null}[]){
  const seen=new Set(events.map(e=>e.stage))
  return phases.map(p=>({
    label:p.label,
    state:run.status==='running'&&p.stages.includes(run.stage??'')?'current':
      p.stages.some(s=>seen.has(s))?'visited':'pending'
  }))
}

export function outcomes(data:Pick<Evidence,'claims'|'tests'|'experiments'>){
  const count=(s:string)=>data.tests.filter(t=>t.status===s).length
  const passed=count('passed')
  return {
    supported:data.claims.filter(c=>c.verdict==='supported').length,
    passed,executed:passed+count('failed'),skipped:count('skipped'),errors:count('error'),
    completed:data.experiments.filter(e=>e.status==='completed').length
  }
}
