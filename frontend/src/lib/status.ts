export type Tone='good'|'bad'|'warn'|'info'|'off'|'plain'
/** One colour language for every status. Green: the evidence agrees. Amber: partial or unresolved. Red: the evidence disagrees or the step failed.
 *  Blue: in progress. Grey: nothing was evaluated (not tested, skipped, cancelled). */
export function toneOf(value:string):Tone{
  if(['passed','supported','completed'].includes(value))return 'good'
  if(['failed','error','contradicted_under_tested_conditions'].includes(value))return 'bad'
  if(['partial','partially_supported','inconclusive'].includes(value))return 'warn'
  if(['running','queued'].includes(value))return 'info'
  if(['skipped','cancelled','not_tested','not_investigated'].includes(value))return 'off'
  return 'plain'
}
