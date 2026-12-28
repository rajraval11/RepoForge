import {ChevronLeft,ChevronRight,BookOpen} from 'lucide-react'
import type {PaperIR} from '../types/contracts'

interface Props {
  paper:PaperIR
  currentPage:number
  onPageChange:(page:number)=>void
  activeClaimId:string
  onSelectClaim:(id:string)=>void
}

export function PdfPageViewer({paper,currentPage,onPageChange,activeClaimId,onSelectClaim}:Props){
  // Only offer pages that have an actual excerpt in the example.
  const index=Math.max(0,paper.pages.findIndex(p=>p.pageNumber===currentPage))
  const page=paper.pages[index]
  const eq=page.equationCallout
  return <section className="panel">
    <div className="row"><h2><BookOpen/>Paper preview</h2>
      <div className="demo-pager">
        <button className="icon-btn" aria-label="Previous excerpt" disabled={index===0} onClick={()=>onPageChange(paper.pages[index-1].pageNumber)}><ChevronLeft size={17}/></button>
        Page {page.pageNumber} of {paper.totalPages}
        <button className="icon-btn" aria-label="Next excerpt" disabled={index===paper.pages.length-1} onClick={()=>onPageChange(paper.pages[index+1].pageNumber)}><ChevronRight size={17}/></button>
      </div>
    </div>
    <small>Illustrative excerpt · {paper.authors} · {paper.venue} {paper.year}</small>
    <article className="demo-paper"><h3>{page.heading}</h3>
      {[page.leftColumn,page.rightColumn].map((col,i)=><div key={i}>
        {col.map((line,j)=><p key={j}>{line}</p>)}
        {eq&&eq.column===(i?'right':'left')&&<button className="demo-eq" aria-pressed={activeClaimId===eq.anchorClaimId}
          onClick={()=>onSelectClaim(eq.anchorClaimId)}>{eq.label} · {eq.rendered}</button>}
      </div>)}
    </article>
  </section>
}
