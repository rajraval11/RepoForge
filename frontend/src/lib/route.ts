export const TABS=['launchpad','workbench','digital-twin','lab-bench','passport-arena'] as const
export type Tab=typeof TABS[number]
/** The screen and the selected run live in the URL hash (#/workbench/run-abc), so a refresh or the back button returns to the same place. */
export function parseRoute(hash:string):{tab:Tab;id:string}|null{
  const [,tab,id]=hash.match(/^#\/([a-z-]+)(?:\/(.+))?$/)||[]
  if(!(TABS as readonly string[]).includes(tab))return null
  try{return {tab:tab as Tab,id:id?decodeURIComponent(id):''}}catch{return null}
}
export const routeOf=(tab:Tab,id:string)=>'#/'+tab+(id?'/'+encodeURIComponent(id):'')
