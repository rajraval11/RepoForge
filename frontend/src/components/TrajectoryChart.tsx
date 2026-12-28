import {useMemo} from 'react'
import type {TwinTelemetryConfig} from '../types/contracts'
import {buildTrajectories,TWIN_STEP_COUNT,type TwinParams} from '../math/twins'

interface Props {
  config:TwinTelemetryConfig
  params:TwinParams
  step:number
  seek:(step:number)=>void
  oracle:boolean
  v1:boolean
  v2:boolean
}

export function TrajectoryChart({config,params,step,seek,oracle,v1,v2}:Props){
  const points=useMemo(()=>buildTrajectories(config.twinType,params),[config.twinType,params.p1,params.p2])
  const max=Math.max(1,Math.ceil(Math.max(...points.flatMap(p=>[p.yOracle,p.yV1,p.yV2]))))
  const x=(s:number)=>44+s/TWIN_STEP_COUNT*510
  const y=(value:number)=>238-202*value/max
  const lines=[
    {key:'yOracle',color:'#86bfff',show:oracle,label:'Reference'},
    {key:'yV1',color:'#ff798d',show:v1,label:'Draft v1'},
    {key:'yV2',color:'#4aebc7',show:v2,label:'Repaired v2'}
  ] as const
  return <div className="demo-view demo-chart">
    <div className="row"><span>{config.zLabel}</span><span>Select a point or use the step slider</span></div>
    <svg viewBox="0 0 580 280" role="img" aria-label={config.zLabel+' by step'} onClick={e=>{
      const svg=e.currentTarget
      const transform=svg.getScreenCTM()
      if(!transform)return
      const pos=new DOMPoint(e.clientX,e.clientY).matrixTransform(transform.inverse())
      seek(Math.max(0,Math.min(TWIN_STEP_COUNT,Math.round((pos.x-44)/510*TWIN_STEP_COUNT))))
    }}>
      {[0,.25,.5,.75,1].map(t=><g key={t}>
        <path d={'M44 '+y(t*max)+'h510 M'+x(t*TWIN_STEP_COUNT)+' 36v202'} stroke="#293c60"/>
        <text x="35" y={y(t*max)+5} textAnchor="end">{t*max}</text>
        <text x={x(t*TWIN_STEP_COUNT)} y="262" textAnchor="middle">{t*TWIN_STEP_COUNT}</text>
      </g>)}
      <path stroke="#bfd6ff" strokeDasharray="4 5" d={'M'+x(step)+' 20v218'}/>
      {lines.filter(l=>l.show).map(({key,color,label})=><g key={key}>
        <title>{label}</title>
        <polyline points={points.map(p=>x(p.step)+','+y(p[key])).join(' ')}
          stroke={color} strokeWidth={key==='yOracle'?5:2.5} strokeDasharray={key==='yV1'?'6 4':undefined} fill="none"/>
        <circle cx={x(step)} cy={y(points[step][key])} r={key==='yOracle'?7:4} fill={color}/>
      </g>)}
    </svg>
  </div>
}
