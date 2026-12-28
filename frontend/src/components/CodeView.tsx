import {useMemo,type ReactNode} from 'react'
import {diffLines,tokenize,type Tok,type TokenKind} from '../lib/code'

// Source returned by the API is rendered only as React text nodes (never HTML strings), so it cannot inject markup.
const COLOUR:Record<TokenKind,string>={comment:'#8b949e',string:'#a5d6a7',number:'#f2c879',keyword:'#d2a8ff',builtin:'#79c0ff',def:'#82aaff'}
const render=(toks:Tok[]):ReactNode=>toks.map((t,i)=>t.kind?<span key={i} style={{color:COLOUR[t.kind]}}>{t.text}</span>:<span key={i}>{t.text}</span>)

export function CodeView({code,previous,label,start=1,activeLine}:{code:string;previous?:string;label?:string;start?:number;activeLine?:number}){
  const lines=useMemo(()=>tokenize(code),[code])
  const diff=useMemo(()=>previous===undefined?null:diffLines(previous,code),[previous,code])
  if(diff){
    const added=diff.filter(r=>r.kind==='add').length,removed=diff.filter(r=>r.kind==='del').length
    const tok=diff.map(r=>tokenize(r.text)[0]||[])
    return <div className="space-y-1">
      <p className="muted" role="status">{label?label+' · ':''}<span style={{color:'#166534'}}>+{added}</span> <span style={{color:'#991b1b'}}>−{removed}</span> lines changed</p>
      <div className="code" style={{padding:0}} role="region" aria-label="Code differences" tabIndex={0}>
        {diff.map((r,i)=><div key={i} style={{display:'flex',background:r.kind==='add'?'#12261a':r.kind==='del'?'#2d1618':undefined}}>
          <span aria-hidden style={{width:52,flex:'none',textAlign:'right',paddingRight:8,color:'#6e7681',userSelect:'none'}}>{(r.kind==='add'?r.b:r.a)!+start-1}</span>
          <span aria-hidden style={{width:14,flex:'none',color:r.kind==='add'?'#3fb950':r.kind==='del'?'#f85149':'#6e7681'}}>{r.kind==='add'?'+':r.kind==='del'?'−':' '}</span>
          <span style={{whiteSpace:'pre'}}>{render(tok[i])}{'\n'}</span>
        </div>)}
      </div>
    </div>
  }
  return <div className="code" style={{padding:0}} role="region" aria-label={label||'Source code'} tabIndex={0}>
    {lines.map((l,i)=><div key={i} className={i+start===activeLine?'trace-line':undefined} style={{display:'flex'}}>
      <span aria-hidden style={{width:52,flex:'none',textAlign:'right',paddingRight:12,color:'#6e7681',userSelect:'none'}}>{i+start}</span>
      <span style={{whiteSpace:'pre'}}>{render(l)}{'\n'}</span>
    </div>)}
  </div>
}
