// Pure helpers for displaying source code. No React and no DOM, so they run under the Node test runner.
const KEYWORDS=new Set(['False','None','True','and','as','assert','async','await','break','class','continue','def','del','elif','else',
  'except','finally','for','from','global','if','import','in','is','lambda','nonlocal','not','or','pass','raise','return','try','while','with','yield'])
const BUILTINS=new Set(['abs','all','any','dict','enumerate','float','int','isinstance','len','list','max','min','print','range','set','sorted','str','sum','tuple','zip','self'])
const TOKEN=/(#[^\n]*)|("""[\s\S]*?"""|'''[\s\S]*?''')|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')|(\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)|([A-Za-z_]\w*)|(\n)|([^\w\n"'#]+)/g

export type TokenKind='comment'|'string'|'number'|'keyword'|'builtin'|'def'
export interface Tok{text:string;kind?:TokenKind}

/** Split Python source into lines of tokens. Concatenating every token of every line (joined by newlines) reproduces the input. */
export function tokenize(code:string):Tok[][]{
  const lines:Tok[][]=[[]]
  const push=(t:Tok)=>{
    t.text.split('\n').forEach((p,i)=>{if(i>0)lines.push([]);if(p)lines[lines.length-1].push({text:p,kind:t.kind})})
  }
  let prevWord=''
  for(const m of code.matchAll(TOKEN)){
    const [text,comment,triple,str,num,word]=m
    if(comment)push({text,kind:'comment'})
    else if(triple||str)push({text,kind:'string'})
    else if(num)push({text,kind:'number'})
    else if(word){
      const kind=KEYWORDS.has(word)?'keyword':prevWord==='def'||prevWord==='class'?'def':BUILTINS.has(word)?'builtin':undefined
      push({text,kind});prevWord=word;continue
    }else push({text})
    if(text.trim())prevWord=''
  }
  return lines
}

export interface DiffRow{kind:'same'|'add'|'del';text:string;a?:number;b?:number}
/** LCS line diff. Very large inputs fall back to "everything changed" instead of freezing the browser tab. */
export function diffLines(before:string,after:string,cap=1500):DiffRow[]{
  const A=before.split('\n'),B=after.split('\n')
  if(A.length*B.length>cap*cap/2)return [...A.map((text,i)=>({kind:'del' as const,text,a:i+1})),...B.map((text,i)=>({kind:'add' as const,text,b:i+1}))]
  const dp:number[][]=Array.from({length:A.length+1},()=>new Array(B.length+1).fill(0))
  for(let i=A.length-1;i>=0;i--)for(let j=B.length-1;j>=0;j--)
    dp[i][j]=A[i]===B[j]?dp[i+1][j+1]+1:Math.max(dp[i+1][j],dp[i][j+1])
  const out:DiffRow[]=[]
  let i=0,j=0
  while(i<A.length&&j<B.length){
    if(A[i]===B[j]){out.push({kind:'same',text:A[i],a:i+1,b:j+1});i++;j++}
    else if(dp[i+1][j]>=dp[i][j+1]){out.push({kind:'del',text:A[i],a:i+1});i++}
    else{out.push({kind:'add',text:B[j],b:j+1});j++}
  }
  while(i<A.length){out.push({kind:'del',text:A[i],a:i+1});i++}
  while(j<B.length){out.push({kind:'add',text:B[j],b:j+1});j++}
  return out
}
