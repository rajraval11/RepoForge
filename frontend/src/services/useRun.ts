import {useEffect, useState} from 'react'
import {finished,type Client,type Run,type TimelineEvent,type Evidence} from './backendClient'

// Reopen the persisted stream from the beginning on a fresh page. EventSource
// resumes with Last-Event-ID during network interruptions within this view.
export function useRun(api:Client,id:string,refresh:number) {
  const [run,setRun]=useState<Run|null>(null)
  const [events,setEvents]=useState<TimelineEvent[]>([])
  const [data,setData]=useState<Evidence|null>(null)
  const [error,setError]=useState('')
  useEffect(()=>{
    let dead=false, busy=false, dirty=false, last='', ended=false, closing=false
    let timer:number, followup:number
    const seen=new Set<string>()
    setRun(null);setData(null);setEvents([]);setError('')
    let stop=()=>{}
    async function sync() {
      if(dead)return
      if(busy){dirty=true;return}
      busy=true
      try{
        const r=await api.run(id)
        if(dead)return
        setRun(r)
        const terminal=finished(r.status)
        // A finished run whose evidence and report are already loaded never needs another fetch.
        if(terminal?!ended:(last!==r.stage||dirty)) {
          const next=await api.evidence(r)
          if(dead)return
          setData(next)
          last=r.stage||''
          ended=terminal&&!!next.report
        }
        setError('')
      } catch(e) {
        if(!dead)setError(String(e))
      } finally {
        busy=false
        if(!dead){
          clearTimeout(timer)
          if(dirty||!ended) timer=window.setTimeout(sync,dirty?150:2500)
          dirty=false
        }
      }
    }
    function changed() {
      if(dead)return
      dirty=true
      clearTimeout(followup)
      followup=window.setTimeout(sync,180)
    }
    stop=api.events(id,'',event=>{
      if(dead||seen.has(event.id))return
      seen.add(event.id)
      setEvents(prev=>[...prev,event])
      // The server ends the stream after a terminal event, so a later disconnect is expected and must not trigger a refetch loop.
      closing=['run_completed','run_failed','run_cancelled'].includes(event.type)
      if(event.type!=='log')changed()
    },()=>{
      if(ended||closing)stop()
      else changed()
    })
    void sync()
    return ()=>{dead=true;clearTimeout(timer);clearTimeout(followup);stop()}
  },[api,id,refresh])
  return {run,data,events,error}
}
