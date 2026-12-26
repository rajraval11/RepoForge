import {memo} from 'react'

const {sin, cos, PI, exp}=Math
const sequence=(n:number)=>Array.from({length:n},(_,i)=>i/(n-1))
const point=(x:number,y:number)=>x.toFixed(1)+','+y.toFixed(1)

// A projected, rippled surface for the cover. Pure SVG, independent of WebGL and run data.
export const Surface=memo(function Surface(){
  const rows=sequence(45), cols=sequence(96)
  function vertex(u:number,v:number){
    const x=740*u+140*v-80
    const y=99+109*v+51*sin(7*u+1.7*v-0.4)-101*exp(-((u-.58+.19*v)**2)*52)
      +32*cos(10*u-3.7*v)+15*sin(4*v+14*u)
    return point(x,y)
  }
  return <svg className="surface" aria-hidden="true" viewBox="0 0 750 220" preserveAspectRatio="none">
    <defs>
      <linearGradient id="wave"><stop stopColor="#4564ef"/><stop offset=".43" stopColor="#678fff"/>
        <stop offset=".68" stopColor="#74ecff"/><stop offset="1" stopColor="#7b78ff"/></linearGradient>
      <pattern id="stars" width="23" height="23" patternUnits="userSpaceOnUse">
        <circle cx="2" cy="2" r=".95" fill="#c3e6ff" opacity=".34"/>
      </pattern>
    </defs>
    <rect width="100%" height="100%" fill="url(#stars)"/>
    <g fill="none" stroke="url(#wave)">
      {rows.map(v=><polyline key={v} points={cols.map(u=>vertex(u,v)).join(' ')} opacity={.45+.42*cos(v*3)} strokeWidth=".95"/>)}
      {cols.map(u=><polyline key={u} points={rows.map(v=>vertex(u,v)).join(' ')} opacity=".4" strokeWidth=".7"/>)}
    </g>
    {[[.37,.18],[.535,.1],[.59,.63],[.68,.28],[.78,.94],[.824,.04],[.28,.42],[.91,.51]].map(([u,v])=>
      <g key={u} transform={'translate('+vertex(u,v)+')'}>
        <circle r="10" fill="#87d6ff" opacity=".13"/><circle r="3.6" fill="#adf4ff"/><circle r="2" fill="white"/>
      </g>)}
  </svg>
})

export const Preview=memo(function Preview({kind}:{kind:number}){
  const curves=sequence(27)
  return <svg className="preview" viewBox="-60 -52 120 104" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth=".9">
    {curves.map(v=>{
      if(kind===1) return <ellipse key={v} rx="42" ry="21" transform={'rotate('+(v*155-60)+') translate(6 0)'} />
      const points=sequence(65).map(u=>{
        const x=78*(u-.5)+34*(v-.5)
        const y=kind===0?27*(v-.5)-11*(u-.5)-26*cos(PI*(u-.15))*cos(PI*v)+7*sin(u*7)
          :26*(v-.5)+13*(u-.5)+17*cos(10*u-3*v)+8*sin(6*u+6*v)
        return point(x,y)
      })
      return <polyline key={v} points={points.join(' ')}/>
    })}
  </svg>
})