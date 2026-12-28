import {FileCode2} from 'lucide-react'
import type {CodeFileEntry,CodeVersionMode} from '../types/contracts'
import {CodeView} from './CodeView'

interface Props {
  file:CodeFileEntry
  version:CodeVersionMode
  onVersionChange:(version:CodeVersionMode)=>void
  activeStep?:number
  activeLine?:number
}

export function CodeTracePanel({file,version,onVersionChange,activeStep,activeLine}:Props){
  const first=version==='v1'
  const note=first?file.annotationV1:file.annotationV2
  const code=first?file.v1Code:file.v2Code
  const start=file.startLineOffset??1
  const line=activeLine??(first?file.activeLineV1:file.activeLineV2)
  return <section className="panel demo-code">
    <div className="row">
      <h2><FileCode2/>{activeStep===undefined?'Source code':'Code at step '+activeStep}</h2>
      <div className="demo-segment">
        {([['v1','v1 Draft'],['v2','v2 Repaired'],['diff','Diff']] as const).map(([id,label])=>
          <button key={id} aria-pressed={version===id} onClick={()=>onVersionChange(id)}>{label}</button>)}
      </div>
    </div>
    <div className="row"><code>{file.path}</code><small>{file.language}</small></div>
    <CodeView code={code} previous={version==='diff'?file.v1Code:undefined} start={start} label={file.path}
      activeLine={line===undefined?undefined:Math.min(line,start+code.split('\n').length-1)}/>
    {note&&<p className="muted">{note.text}</p>}
  </section>
}
