import { useEffect, useState, useCallback } from 'react'
import { RefreshCw } from 'lucide-react'
import type { CameraItem, SiteItem } from './types'

type Transition = {id:string;camera_id:string;camera_name:string;previous_status:string | null;status:string;changed_at:string}
type Result = {total:number;limit:number;offset:number;sample_method:string;items:Transition[]}
type Props = {
  sites:SiteItem[]
  cameras:CameraItem[]
  selectedSite:string
  fetchTransitions:(params:string)=>Promise<Result>
}

export default function TransitionHistory({sites,cameras,selectedSite,fetchTransitions}:Props) {
  const [site,setSite]=useState(selectedSite)
  const [camera,setCamera]=useState('')
  const [perPage,setPerPage]=useState(10)
  const [page,setPage]=useState(0)
  const [result,setResult]=useState<Result|null>(null)
  const [loading,setLoading]=useState(false)
  const [error,setError]=useState('')
  const [nonce,setNonce]=useState(0)
  useEffect(()=>{setSite(selectedSite);setCamera('');setPage(0)},[selectedSite])
  const refresh=useCallback(()=>setNonce(n=>n+1),[])
  useEffect(()=>{
    let cancelled=false
    const params=new URLSearchParams({limit:String(perPage),offset:String(page*perPage)})
    if(site!=='all')params.set('site_id',site)
    if(camera)params.set('camera_id',camera)
    setLoading(true)
    void fetchTransitions(params.toString())
      .then(data=>{if(!cancelled){setResult(data);setError('')}})
      .catch(err=>{if(!cancelled){setError(err instanceof Error?err.message:'Unable to load history');setResult(null)}})
      .finally(()=>{if(!cancelled)setLoading(false)})
    return ()=>{cancelled=true}
  },[site,camera,perPage,page,nonce,fetchTransitions])
  const options=cameras.filter(c=>site==='all'||c.site_id===site)
  const maxPage=Math.max(1,Math.ceil((result?.total??0)/perPage))
  return <section className="panel" aria-label="Paginated source status history">
    <div className="section-head"><div><h2>Recent status changes</h2><p>Actual gateway-state transitions. These do not prove decoded-frame freshness.</p></div>
      <button className="secondary" onClick={refresh} disabled={loading}><RefreshCw size={15}/> Refresh history</button></div>
    <div className="history-controls">
      <label>Site<select value={site} onChange={e=>{setSite(e.target.value);setCamera('');setPage(0)}}><option value="all">All sites</option>{sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
      <label>Camera<select value={camera} onChange={e=>{setCamera(e.target.value);setPage(0)}}><option value="">All cameras</option>{options.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
      <label>Rows<select value={perPage} onChange={e=>{setPerPage(Number(e.target.value));setPage(0)}}><option value={10}>10</option><option value={25}>25</option><option value={50}>50</option></select></label>
    </div>
    {error&&<div className="error" role="alert">{error}</div>}
    <div className="table-wrap"><table><thead><tr><th>Observed at</th><th>Camera</th><th>Previous</th><th>Current</th></tr></thead>
      <tbody>{result?.items.map(event=><tr key={event.id}><td>{new Date(event.changed_at).toLocaleString()}</td><td>{event.camera_name}</td><td>{event.previous_status??'Unobserved'}</td><td>{event.status}</td></tr>)}
      {!loading&&!result?.items.length&&<tr><td colSpan={4} className="empty">No recorded source transitions for this selection.</td></tr>}
      {loading&&<tr><td colSpan={4} className="empty">Loading recorded transitions…</td></tr>}
      </tbody></table></div>
    <div className="history-footer"><span>{result?`${result.total} recorded transition${result.total===1?'':'s'}`:'History unavailable'}</span>
      <div className="inventory-actions"><button className="secondary" disabled={loading||page===0} onClick={()=>setPage(p=>p-1)}>Previous</button>
      <span>Page {page+1} of {maxPage}</span>
      <button className="secondary" disabled={loading||page+1>=maxPage} onClick={()=>setPage(p=>p+1)}>Next</button></div></div>
  </section>
}
