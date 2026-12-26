import React, { useRef, useState } from 'react';
import {ArrowRight,ChevronDown,Play,SlidersHorizontal,FileText,FileUp,Info,LoaderCircle,FileCheck2} from 'lucide-react'
import {Surface, Preview} from '../components/ScientificArt'
import {PRESET_RUNS} from '../data/presets'
import type {Submission} from '../services/backendClient'

declare const __SAMPLE_PAPERS__: {id:string; bytes:string}[]
const samples=__SAMPLE_PAPERS__
const sampleNames:Record<string,string> = {adam:'Adam optimizer',focal_loss:'Focal loss',attention:'Scaled dot-product attention'}

interface Props {
  blocked:string; busy:string; error:string; demoId:string
  onLaunch:(input:Submission)=>void; explore:(id:string)=>void; history:React.ReactNode
}
export function Launchpad({blocked,busy,error,demoId,onLaunch,explore,history}:Props) {
 const fileInputRef=useRef<HTMLInputElement>(null)
 const datasetInputRef=useRef<HTMLInputElement>(null)
 const [pdfFile,setPdfFile]=useState<File|null>(null)
 const [datasetFile,setDatasetFile]=useState<File|null>(null)
 const [budgetSeconds,setBudgetSeconds]=useState(600)
 const [maxTokens,setMaxTokens]=useState(50000)
 const [maxRepairs,setMaxRepairs]=useState(3)
 const [maxExperiments,setMaxExperiments]=useState(5)
 const clamp=(v:number,lo:number,hi:number)=>Math.min(hi,Math.max(lo,Math.round(Number.isFinite(v)?v:lo)))
 const [paperNotes,setPaperNotes]=useState('')
 const [advancedOpen,setAdvancedOpen]=useState(false)
 const [dragActive,setDragActive]=useState(false)
 const [validation,fileError]=useState('')
 function handlePdfSelected(file?:File){
   if(!file)return
   const problem=!/\.pdf$/i.test(file.name)?'Choose a PDF file.':
     !file.size?'This PDF is empty. Choose another file.':
     file.size>25*1024*1024?'Choose a PDF no larger than 25 MiB.':''
   fileError(problem)
   setPdfFile(problem?null:file)
 }
 function chooseSample(id:string){
   const sample=samples.find(p=>p.id===id)
   if(!sample)return
   const bytes=Uint8Array.from(atob(sample.bytes),c=>c.charCodeAt(0))
   handlePdfSelected(new File([bytes],id+'.pdf',{type:'application/pdf'}))
 }
 function start(){
   if(pdfFile&&!blocked&&!busy)onLaunch({paper:pdfFile,dataset:datasetFile,objective:paperNotes,
    budget:{max_runtime_seconds:budgetSeconds,max_tokens:clamp(maxTokens,1000,2000000),
      max_repair_iterations:clamp(maxRepairs,0,10),max_experiments:clamp(maxExperiments,0,20)}})
 }
  return (
    <div className="projects">
      <section className="cover">
        <Surface/>
        <div>
          <h1>Turn Research Papers into Working Code</h1>
          <p>Extract claims, generate Python and verify results in a secure sandbox.</p>
        </div>
      </section>
      <div className="project-grid">
        <section className="panel upload-panel">
          <div className="panel-title"><FileText size={19}/><h2>New reproduction</h2>
            {!pdfFile&&samples.length>0&&
              <select aria-label="Try a sample" className="sample-picker" value="" disabled={!!busy} onChange={e=>chooseSample(e.target.value)}>
                <option disabled value="">Try a sample</option>
                {samples.map(p=><option key={p.id} value={p.id}>{sampleNames[p.id]}</option>)}
              </select>}
          </div>
          <div className={'drop-area'+(dragActive?' dragging':'')+(pdfFile?' selected':'')}
            onDragOver={e=>{e.preventDefault();setDragActive(true)}}
            onDragLeave={e=>{if(!e.currentTarget.contains(e.relatedTarget as Node|null))setDragActive(false)}}
            onDrop={e=>{e.preventDefault();setDragActive(false);handlePdfSelected(e.dataTransfer.files[0])}}>
            <input type="file" ref={fileInputRef} aria-label="Research paper PDF" accept="application/pdf,.pdf" className="hidden"
              onChange={e=>{handlePdfSelected(e.target.files?.[0]);e.target.value=''}}/>
            {pdfFile?<div className="chosen-file">
              <FileCheck2 size={32}/><strong>{pdfFile.name}</strong>
              <span>{Math.ceil(pdfFile.size/1024).toLocaleString()} KiB · PDF selected</span>
              <button className="text-link" onClick={()=>{setPdfFile(null);fileError('')}}>Remove File</button>
            </div>:<button className="browse" type="button" onClick={()=>fileInputRef.current?.click()}>
              <span className="file-art"><FileUp size={28} strokeWidth={1.7}/></span>
              <strong>{dragActive?'Release to upload':'Drop your research paper here'}</strong>
              <span>or <b>browse files</b> · PDF up to 25 MiB</span>
            </button>}
          </div>
          {validation&&<p role="alert" className="notice">{validation}</p>}
          <div className="row upload-actions">
            <button type="button" aria-expanded={advancedOpen} className="advanced-toggle" onClick={()=>setAdvancedOpen(!advancedOpen)}>
              <SlidersHorizontal size={16}/>Advanced Settings<ChevronDown size={14}/>
            </button>
            <button className="action primary start-run" onClick={start} disabled={!!blocked||!!busy||!pdfFile}>
              {busy?<LoaderCircle size={16} className="animate-spin"/>:<Play size={14} fill="currentColor"/>}{busy||'Start Run'}
            </button>
          </div>
          {(error||blocked)&&<div role={error?'alert':'status'} className={error?'notice':'run-hint'}><Info size={15}/>{error||blocked}</div>}
          {advancedOpen && (
            <div className="advanced pt-4 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div className="flex flex-col gap-1">
                  <label className="text-[11.5px] font-medium text-[#57534E]" htmlFor="rf-dataset-btn">
                    Optional dataset (CSV, JSON, NPY, NPZ up to 4 MiB)
                  </label>
                  <button
                    id="rf-dataset-btn"
                    type="button"
                    onClick={() => datasetInputRef.current?.click()}
                    className="px-3 py-2 text-left text-[12px] bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] text-[#57534E] hover:border-[#18181B] truncate"
                  >
                    {datasetFile?.name || 'Attach benchmark data (optional)'}
                  </button>
                   {datasetFile&&<button className="text-xs underline" onClick={()=>setDatasetFile(null)}>Remove dataset</button>}
                  <input
                    ref={datasetInputRef}
                    type="file"
                    accept=".csv,.json,.npy,.npz"
                    className="hidden"
                    onChange={(e) => {setDatasetFile(e.target.files?.[0] || null);e.target.value=''}}
                  />
                </div>

                <div className="flex flex-col gap-1">
                  <label className="text-[11.5px] font-medium text-[#57534E]" htmlFor="rf-budget-select">
                    Time Budget
                  </label>
                  <select
                    id="rf-budget-select"
                    value={budgetSeconds}
                    onChange={(e) => setBudgetSeconds(Number(e.target.value))}
                    className="px-3 py-2 text-[12px] bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] text-[#18181B]"
                  >
                    <option value={60}>1 minute</option>
                    <option value={120}>2 minutes</option>
                    <option value={300}>5 minutes</option>
                    <option value={600}>10 minutes (default)</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-col gap-1">
                <label className="text-[11.5px] font-medium text-[#57534E]" htmlFor="rf-paper-notes">
                  Research objective (optional)
                </label>
                <textarea
                  id="rf-paper-notes"
                  rows={2} maxLength={4000}
                  value={paperNotes}
                  onChange={(e) => setPaperNotes(e.target.value)}
                  placeholder="What should the agents focus on?"
                  className="px-3 py-2 text-[12px] font-mono bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] text-[#18181B] focus:outline-none focus:border-[#18181B]"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3.5">
                {([['rf-max-tokens','Token budget (1,000 to 2,000,000)',maxTokens,setMaxTokens,1000,2000000,1000],
                   ['rf-max-repairs','Repair attempts (0 to 10)',maxRepairs,setMaxRepairs,0,10,1],
                   ['rf-max-experiments','Experiments (0 to 20)',maxExperiments,setMaxExperiments,0,20,1]] as const).map(([id,label,value,set,lo,hi,step])=>
                  <div className="flex flex-col gap-1" key={id}>
                    <label className="text-[11.5px] font-medium text-[#57534E]" htmlFor={id}>{label}</label>
                    <input id={id} type="number" min={lo} max={hi} step={step} value={value}
                      onChange={e=>set(Number(e.target.value))} onBlur={()=>set(clamp(value,lo,hi))}
                      className="px-3 py-2 text-[12px] bg-[#FAF8F4] border border-[#E5E0D5] rounded-[3px] text-[#18181B]"/>
                  </div>)}
              </div>
              <p className="muted">The server enforces these limits and stops the run when one is reached. Tokens only matter when a Gemini backend is connected; the offline reference provider uses none.</p>
            </div>
          )}
        </section>
        {history}
      </div>
      <section className="examples">
        <div className="row"><h2>Interactive examples</h2><span className="muted"><Info size={14}/>Illustrative demo data only</span></div>
        <div className="example-grid">
          {PRESET_RUNS.map((preset,i)=>
            <button type="button" key={preset.id} onClick={()=>explore(preset.id)}
              className={'example-card style-'+i+(preset.id===demoId?' current':'')}
              title={preset.paper.title} aria-label={'Explore '+preset.paper.title}>
              <div className="example-art"><Preview kind={i}/></div>
              <div className="example-copy">
                <strong>{['Focal Loss','Modified AdamW','Spectral RMSNorm'][i]||preset.paper.title}</strong>
                <span>{['Object detection','Bias correction · Mutation test','Feature normalization'][i]}</span>
                <b>Explore <ArrowRight size={14}/></b>
              </div>
            </button>)}
        </div>
      </section>
    </div>
  )
}
