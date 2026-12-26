import React, { useRef, useState } from 'react';
import {
  AlertCircle,
  ArrowRight,
  ChevronDown,
  ChevronRight,
  Play,
  SlidersHorizontal,


  Upload,
} from 'lucide-react';

import {PRESET_RUNS} from '../data/presets'
import type {Submission} from '../services/backendClient'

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
 function handlePdfSelected(file?:File){if(file)setPdfFile(file)}
 function start(){
   if(pdfFile&&!blocked&&!busy)onLaunch({paper:pdfFile,dataset:datasetFile,objective:paperNotes,
    budget:{max_runtime_seconds:budgetSeconds,max_tokens:clamp(maxTokens,1000,2000000),
      max_repair_iterations:clamp(maxRepairs,0,10),max_experiments:clamp(maxExperiments,0,20)}})
 }
  return (
    <div className="space-y-6 max-w-6xl mx-auto">
      {/* Hero Heading */}
      <section className="pt-1">
        <div className="text-[11px] font-mono uppercase tracking-[0.08em] text-[#78716C]">
          ReproForge AI v2 · Projects
        </div>
        <h1 className="font-editorial text-[28px] sm:text-[34px] font-semibold tracking-tight text-[#18181B] mt-1 leading-tight">
          Turn Research Papers into Working Code
        </h1>
        <p className="text-[14px] text-[#57534E] mt-1.5 max-w-2xl leading-relaxed">
          Upload a paper to extract its claims, generate Python, and inspect the tests and experiments run in Docker.
        </p>
      </section>

      {/* Prominent Upload Research Paper Card */}
      <section className="bg-white border border-[#E5E0D5] rounded-[3px] shadow-[0_1px_3px_rgba(24,24,27,0.05)] overflow-hidden">
        <div className="px-5 py-3 bg-[#F2EFE9] border-b border-[#E5E0D5] flex items-center justify-between gap-2">
          <h2 className="text-[12px] font-semibold text-[#18181B]">
            Upload Research Paper
          </h2>
          <span className="text-[11px] text-[#78716C]">PDF up to 25 MiB</span>
        </div>

        <div className="p-5 space-y-4">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragActive(false);
              handlePdfSelected(e.dataTransfer.files?.[0]);
            }}
            className={`border border-dashed rounded-[3px] px-6 py-8 text-center transition-colors ${
              dragActive
                ? 'border-[#18181B] bg-[#F2EFE9]'
                : pdfFile
                  ? 'border-[#15803D] bg-[#DCFCE7]/25'
                  : 'border-[#D4CEC1] bg-[#FAF8F4]'
            }`}
          >
            <Upload className="w-6 h-6 mx-auto text-[#57534E] mb-2.5" />
            {pdfFile ? (
              <div>
                <div className="text-[14px] font-semibold text-[#18181B]">{pdfFile.name}</div>
                <div className="text-[11.5px] text-[#57534E] font-mono mt-0.5 tabular-nums">
                  {Math.ceil(pdfFile.size / 1024)} KB · Ready to analyze
                </div>
                <button
                  type="button"
                  onClick={() => setPdfFile(null)}
                  className="mt-2.5 text-[11.5px] font-medium text-[#C23B22] hover:underline"
                >
                  Remove File
                </button>
              </div>
            ) : (
              <div>
                <div className="text-[14px] font-semibold text-[#18181B]">
                  Drop your PDF here, or choose a file
                </div>
                <p className="text-[12px] text-[#78716C] mt-1">
                  Works best with papers that contain core equations or algorithm steps.
                </p>
                <button
                  type="button"
                  onClick={() => fileInputRef.current?.click()}
                  className="mt-3.5 px-4 py-1.5 text-[12px] font-medium bg-white border border-[#D4CEC1] rounded-[3px] text-[#18181B] hover:border-[#18181B] transition-colors"
                >
                  Upload Paper
                </button>
              </div>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept="application/pdf,.pdf"
              className="hidden"
              onChange={(e) => {handlePdfSelected(e.target.files?.[0]);e.target.value=''}}
            />
          </div>

          {/* Primary Action Row */}
          <div className="flex flex-wrap items-center justify-between gap-3">
            <button
              type="button"
              aria-expanded={advancedOpen}
              onClick={() => setAdvancedOpen((prev) => !prev)}
              className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#57534E] hover:text-[#18181B] transition-colors"
            >
              {advancedOpen ? (
                <ChevronDown className="w-3.5 h-3.5" />
              ) : (
                <ChevronRight className="w-3.5 h-3.5" />
              )}
              <SlidersHorizontal className="w-3.5 h-3.5" />
              <span>Advanced Settings</span>
            </button>


            <button className="action primary" onClick={start} disabled={!!blocked||!!busy||!pdfFile}>
              <Play size={14}/>{busy||'Start Run'}
            </button>
          </div>
          {(error||blocked)&&<div role="alert" className="notice"><AlertCircle size={16}/>{error||blocked}</div>}
          {advancedOpen && (
            <div className="pt-4 border-t border-[#E5E0D5] space-y-4">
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
        </div>
      </section>
      {history}
      <section className="space-y-3">
        <div className="flex items-baseline justify-between gap-2">
          <h2 className="text-[14px] font-semibold text-[#18181B]">Interactive examples</h2>
          <span className="text-[12px] text-[#78716C]">Illustrative demo data only</span>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {PRESET_RUNS.map((preset) => {
            const isSelected = preset.id === demoId;
            return (
              <div
                key={preset.id}
                className={`p-4 bg-white border rounded-[3px] shadow-[0_1px_2px_rgba(24,24,27,0.04)] flex flex-col justify-between gap-3 transition-colors ${
                  isSelected ? 'border-[#18181B]' : 'border-[#E5E0D5] hover:border-[#D4CEC1]'
                }`}
              >
                <div>
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[10.5px] font-mono text-[#78716C]">{preset.runNumber}</span>
                    {preset.paper.isMutationStressTest && (
                      <span className="px-1.5 py-0.5 text-[10px] font-semibold bg-[#FEF3C7] text-[#B45309] border border-[#FCD34D] rounded-[2px]">
                        Mutation Test
                      </span>
                    )}
                  </div>
                  <h3 className="text-[14px] font-semibold text-[#18181B] mt-1.5 leading-snug">
                    {preset.paper.title}
                  </h3>
                  <p className="text-[12px] text-[#57534E] mt-1.5 leading-relaxed">
                    {preset.paper.abstract}
                  </p>
                </div>

                <div className="flex items-center gap-2 pt-2 border-t border-[#EFEBE2]">
                  <button
                    type="button"
                    onClick={() => explore(preset.id)}
                    className="flex-1 inline-flex items-center justify-center gap-1 px-3 py-1.5 text-[11.5px] font-semibold bg-[#18181B] text-white rounded-[3px] hover:bg-[#2E3339] transition-colors"
                  >
                    <span>Explore</span>
                    <ArrowRight className="w-3 h-3" />
                  </button>

                </div>
              </div>
            )
          })}
        </div>
      </section>
    </div>
  )
}
