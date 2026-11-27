import { useEffect, useRef, useState, useCallback, type FormEvent } from 'react'
import {
  Activity, Camera, ShieldCheck, RefreshCw, Plus, Radar,
  LayoutDashboard, ScrollText, LockKeyhole, AlertTriangle, CheckCircle2, Settings2,
} from 'lucide-react'
import CameraWall, { labelStatus } from './CameraWall'
import SiteManager from './SiteManager'
import TransitionHistory from './TransitionHistory'
import CoverageView from './CoverageView'
import type { CameraItem, CoverageResponse, Detection, EventStatus, Overview, Page, SiteItem } from './types'

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const token = sessionStorage.getItem('ge_token')
  const headers = new Headers(init?.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const response = await fetch(url, { ...init, headers, cache: 'no-store', referrerPolicy:'no-referrer' })
  if (response.status === 401 && url !== '/api/auth/login') {
    sessionStorage.removeItem('ge_token')
    window.dispatchEvent(new Event('ge-auth-expired'))
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as {detail?:unknown}
    throw new Error(`${response.status}: ${typeof body.detail === 'string' ? body.detail : 'Request rejected'}`)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

const outcomes: {label:string; value:Exclude<EventStatus,'pending'>}[] = [
  {label:'Confirmed',value:'confirmed'},{label:'False positive',value:'false_positive'},
  {label:'Authorised',value:'authorized'},{label:'Needs investigation',value:'needs_investigation'},
]
const cameraSourceTitle = (c: CameraItem) => c.source_type==='rtmp_push'?'RTMP push':c.source_type==='rtsp'?'RTSP pull':'Development test'

export default function App() {
  const [loggedIn,setLoggedIn] = useState(!!sessionStorage.getItem('ge_token'))
  const [loginUser,setLoginUser] = useState('admin')
  const [loginPassword,setLoginPassword] = useState('')
  const [loginError,setLoginError] = useState('')
  const [page,setPage] = useState<Page>('overview')
  const [overview,setOverview] = useState<Overview | null>(null)
  const [cameras,setCameras] = useState<CameraItem[]>([])
  const [events,setEvents] = useState<Detection[]>([])
  const [coverage,setCoverage] = useState<CoverageResponse | null>(null)
  const [sites,setSites] = useState<SiteItem[]>([])
  const [archivedSites,setArchivedSites] = useState<SiteItem[]>([])
  const [siteFilter,setSiteFilter] = useState('all')
  const [siteManagerOpen,setSiteManagerOpen] = useState(false)
  const [cameraDrawerOpen,setCameraDrawerOpen] = useState(false)
  const [lastRefresh,setLastRefresh] = useState<string | null>(null)
  const [playing,setPlaying] = useState<Record<string,boolean>>({})
  const [error,setError] = useState('')
  const [message,setMessage] = useState('')
  const [busy,setBusy] = useState(false)
  const [refreshing,setRefreshing] = useState(false)
  const refreshSequence = useRef(0)

  const [sourceType,setSourceType] = useState<'test_stream'|'rtsp'|'rtmp_push'>('rtmp_push')
  const [cameraName,setCameraName] = useState('')
  const [selectedSite,setSelectedSite] = useState('')
  const [streamPath,setStreamPath] = useState('')
  const [rtmpPath,setRtmpPath] = useState('')
  const [rtmpConfirmation,setRtmpConfirmation] = useState('')
  const [pairInputs,setPairInputs] = useState<Record<string,string>>({})
  const [cameraHost,setCameraHost] = useState('')
  const [cameraPort,setCameraPort] = useState('554')
  const [cameraPath,setCameraPath] = useState('')
  const [cameraUsername,setCameraUsername] = useState('')
  const [cameraPassword,setCameraPassword] = useState('')
  const [cameraFilter,setCameraFilter] = useState('')
  const [selectedCamera,setSelectedCamera] = useState('')
  const [editingName,setEditingName] = useState('')
  const [editHost,setEditHost] = useState('')
  const [editPort,setEditPort] = useState('')
  const [editPath,setEditPath] = useState('')
  const [editUsername,setEditUsername] = useState('')
  const [editPassword,setEditPassword] = useState('')

  const refresh = useCallback(async () => {
    // Every user-triggered refresh fetches new data. Older requests cannot
    // overwrite a newer successful observation after a mutation.
    const sequence = ++refreshSequence.current
    setRefreshing(true)
    try {
      const [o,c,e,h,s,allSites] = await Promise.all([
        request<Overview>('/api/overview'),request<CameraItem[]>('/api/cameras'),
        request<Detection[]>('/api/events'),request<CoverageResponse>('/api/coverage'),
        request<SiteItem[]>('/api/sites'), request<SiteItem[]>('/api/sites?include_archived=true'),
      ])
      if (sequence === refreshSequence.current) {
        setOverview(o);setCameras(c);setEvents(e);setCoverage(h);setSites(s);setArchivedSites(allSites.filter(site=>site.archived));setError('')
        setLastRefresh(new Date().toISOString())
      }
    } catch (err) {if(sequence === refreshSequence.current)setError(err instanceof Error?err.message:'Unable to load operator data')}
    finally {if(sequence === refreshSequence.current)setRefreshing(false)}
  }, [])

  useEffect(()=>{
    if(!loggedIn)return
    void refresh()
    const timer=window.setInterval(()=>{if(document.visibilityState==='visible')void refresh()},5000)
    return ()=>window.clearInterval(timer)
  },[loggedIn,refresh])
  useEffect(()=>{
    const expired=()=>{setLoggedIn(false);setPlaying({})}
    window.addEventListener('ge-auth-expired',expired)
    return ()=>window.removeEventListener('ge-auth-expired',expired)
  },[])

  const fetchTransitions=useCallback((params:string)=>request<{total:number;limit:number;offset:number;sample_method:string;items:{id:string;camera_id:string;camera_name:string;previous_status:string|null;status:string;changed_at:string}[]}>(`/api/health/transitions?${params}`),[])
  const fetchTicket=useCallback((cameraId:string)=>request<{whep_url:string;ticket:string;expires_in:number}>(
    `/api/cameras/${encodeURIComponent(cameraId)}/playback-ticket`,{method:'POST'}),[])
  const health = Object.fromEntries((coverage?.cameras??[]).map(h=>[h.camera_id,h]))
  const visibleCameras = cameras.filter(c=>siteFilter==='all'||c.site_id===siteFilter)
  const cameraById = new Map(cameras.map(c=>[c.id,c]))
  const visibleIds = new Set(visibleCameras.map(c=>c.id))
  const offline = (coverage?.cameras??[]).filter(h=>visibleIds.has(h.camera_id) && h.enabled && h.status!=='online')
  const ready = (coverage?.cameras??[]).filter(h=>visibleIds.has(h.camera_id) && h.enabled && h.status==='online').length
  const selectedEnabled = visibleCameras.filter(c=>c.enabled).length
  const filtered = visibleCameras.filter(c=>c.name.toLowerCase().includes(cameraFilter.trim().toLowerCase()))

  function openPage(next:Page) {
    // Unmount WHEP and release session slots when leaving a monitoring page.
    setPlaying({});setPage(next)
  }

  function toggleViewing(id:string) {
    setPlaying(current=> {
      if(current[id])return {...current,[id]:false}
      if(Object.values(current).filter(Boolean).length>=2){setMessage('Two live browser sessions maximum for this 8 GB development Mac. Stop one before opening another.');return current}
      return {...current,[id]:true}
    })
  }
  async function toggleCamera(c:CameraItem) {
    setBusy(true);setMessage('')
    try {
      await request(`/api/cameras/${c.id}`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:!c.enabled})})
      if(c.enabled)setPlaying(v=>({...v,[c.id]:false}))
      await refresh()
      setMessage(c.enabled?'Viewing disabled in God’s Eye; this does not turn off the physical camera.':'Camera re-enabled for monitoring.')
    } catch(err){setMessage(err instanceof Error?err.message:'Unable to update camera')}
    finally{setBusy(false)}
  }
  async function loginOperator(event:FormEvent) {
    event.preventDefault();setBusy(true)
    try {
      const r=await request<{access_token:string}>('/api/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({username:loginUser,password:loginPassword})})
      sessionStorage.setItem('ge_token',r.access_token);setLoggedIn(true);setLoginPassword('');setLoginError('')
    } catch(err){setLoginError(err instanceof Error?err.message:'Login failed')}
    finally{setBusy(false)}
  }
  async function logout() {
    setPlaying({})
    setBusy(true)
    try {
      // Server-side logout revokes the operator session and future media tickets.
      const result = await request<{operator_session_revoked:boolean;gateway_session_cleanup:string}>(
        '/api/auth/logout', {method:'POST'})
      sessionStorage.removeItem('ge_token')
      setLoggedIn(false)
      setCameras([]);setCoverage(null);setEvents([]);setOverview(null)
      setMessage('')
      setLoginError(result.gateway_session_cleanup === 'pending'
        ? 'Operator token revoked; gateway could not confirm closing existing video sessions. Check MediaMTX before leaving the site unattended.'
        : '')
    } catch (err) {
      setError('Server-side logout could not be confirmed. Close active viewing sessions, and retry after checking the backend.')
    } finally { setBusy(false) }
  }

  async function createSite(value:{name:string;timezone:string;description:string}) {
    const site=await request<SiteItem>('/api/sites', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)})
    await refresh();setSiteFilter(site.id);setSelectedSite(site.id);setMessage(`Site ${site.name} created. No cameras were added automatically.`)
  }
  async function editSite(id:string,value:{name:string;timezone:string;description:string}) {
    await request(`/api/sites/${encodeURIComponent(id)}`, {method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)})
    await refresh();setMessage('Site updated.')
  }
  async function archiveSite(id:string) {
    await request(`/api/sites/${encodeURIComponent(id)}/archive`,{method:'POST'})
    await refresh();if(siteFilter===id)setSiteFilter('all');setMessage('Site archived. History is retained.')
  }
  async function restoreSite(id:string) {
    await request(`/api/sites/${encodeURIComponent(id)}/restore`,{method:'POST'})
    await refresh();setMessage('Site restored; cameras remain disabled until explicitly re-enabled.')
  }

  async function addCamera(event:FormEvent) {
    event.preventDefault();setMessage('');setError('')
    if(!selectedSite||!cameraName.trim()){setMessage('Camera name and site are required.');return}
    if(sourceType==='rtmp_push' && (!rtmpPath.trim()||rtmpConfirmation!==`PAIR ${rtmpPath.trim()}`)) {
      setMessage('Enter the RTMP stream path and its exact PAIR confirmation.');return
    }
    setBusy(true)
    try {
      const payload={site_id:selectedSite,name:cameraName.trim(),source_type:sourceType,
        ...(sourceType==='rtmp_push'?{media_path:rtmpPath.trim(),pairing_confirmation:rtmpConfirmation}:
            sourceType==='test_stream'?{media_path:streamPath}:
              {host:cameraHost,port:Number(cameraPort),stream_path:cameraPath,username:cameraUsername,password:cameraPassword || undefined})}
      await request('/api/cameras',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)})
      setCameraName('');setCameraPassword('');setRtmpPath('');setRtmpConfirmation('');setCameraHost('');setCameraPath('')
      setMessage('Camera registered. Verify status in the camera inventory.');setCameraDrawerOpen(false);await refresh()
    } catch(err){setMessage(err instanceof Error?err.message:'Registration failed')}
    finally{setBusy(false)}
  }
  async function pairExisting(id:string) {
    setBusy(true);setMessage('')
    try {
      await request(`/api/cameras/${id}/pair`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({confirmation:pairInputs[id]??''})})
      setPairInputs(v=>({...v,[id]:''}));setMessage('RTMP path paired to this camera record. Publisher identity remains unverified.');await refresh()
    } catch(err){setMessage(err instanceof Error?err.message:'Pairing failed')}
    finally{setBusy(false)}
  }
  async function testConnection(id:string) {
    setBusy(true);setMessage('Checking gateway source...')
    try {
      const r=await request<{status:string;detail:string}>(`/api/cameras/${id}/test-connection`,{method:'POST'})
      setMessage(`${r.status}: ${r.detail}`);await refresh()
    } catch(err){setMessage(err instanceof Error?err.message:'Connection test failed')}
    finally{setBusy(false)}
  }
  async function activateCamera(id:string) {
    setBusy(true)
    try {const r=await request<{message:string}>(`/api/cameras/${id}/activate`,{method:'POST'});setMessage(r.message);await refresh()}
    catch(err){setMessage(err instanceof Error?err.message:'RTSP activation failed')}
    finally{setBusy(false)}
  }
  function openSettings(camera:CameraItem) {
    openPage('cameras');setSelectedCamera(camera.id);setEditingName(camera.name)
    setEditHost('');setEditPort('');setEditPath('');setEditUsername('');setEditPassword('')
    setMessage('Edit existing camera metadata; saved connection secrets will remain hidden.')
  }
  async function saveSettings(event:FormEvent) {
    event.preventDefault();setBusy(true)
    try {
      await request(`/api/cameras/${selectedCamera}`,{method:'PATCH',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({name:editingName,host:editHost||undefined,port:editPort?Number(editPort):undefined,
          stream_path:editPath||undefined,username:editUsername||undefined,password:editPassword||undefined})})
      setEditPassword('');setSelectedCamera('');setMessage('Settings saved. RTSP connection changes require a new connection test.');await refresh()
    } catch(err){setMessage(err instanceof Error?err.message:'Update failed')}
    finally{setBusy(false)}
  }
  async function simulate() {
    setBusy(true)
    try {await request('/api/dev/simulate',{method:'POST'});await refresh();setMessage('Simulated event created; no AI detection was performed.')}
    catch(err){setMessage(err instanceof Error?err.message:'Unable to simulate event')}
    finally{setBusy(false)}
  }
  async function review(id:string,status:EventStatus) {
    setBusy(true)
    try {await request(`/api/events/${id}/review`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({status,note:'Reviewed in development dashboard'})});await refresh()}
    catch(err){setMessage(err instanceof Error?err.message:'Review failed')}
    finally{setBusy(false)}
  }

  if(!loggedIn) return <div className="login-shell"><form className="login-panel" onSubmit={e=>void loginOperator(e)}>
    <div className="brand"><div className="brand-icon"><Radar size={25}/></div><div>GOD'S<span> EYE</span><small>LOCAL OPERATOR · V0.5 ALPHA</small></div></div>
    <h1>Control room access</h1><p>Local development operator access. Viewing real cameras requires short-lived scoped tickets; legacy RTMP publishers remain an explicitly restricted exception.</p>
    <label>Username<input autoComplete="username" value={loginUser} onChange={e=>setLoginUser(e.target.value)} required /></label>
    <label>Password<input type="password" autoComplete="current-password" value={loginPassword} onChange={e=>setLoginPassword(e.target.value)} required /></label>
    {loginError&&<div className="error" role="alert">{loginError}</div>}
    <button className="primary" disabled={busy}>Sign in</button>
  </form></div>

  return <div className="app">
    <aside className="sidebar"><div className="brand"><div className="brand-icon"><Radar size={21}/></div><div>GOD'S<span> EYE</span><small>OPERATOR CONSOLE · V0.5 ALPHA</small></div></div>
      <nav><div className="nav-label">OPERATIONS</div>
        <button className={page==='overview'?'selected':''} onClick={()=>openPage('overview')}><LayoutDashboard size={17}/> Control Room</button>
        <button className={page==='cameras'?'selected':''} onClick={()=>openPage('cameras')}><Camera size={17}/> Cameras</button>
        <button className={page==='coverage'?'selected':''} onClick={()=>openPage('coverage')}><Activity size={17}/> Coverage & Diagnostics</button>
      </nav><div className="side-bottom"><span className="live-dot"/> LOCAL DEVELOPMENT<small>Authenticated viewing · AI not yet enabled</small></div>
    </aside>
    <main className="content"><header className="control-header"><div><div className="eyebrow">GOD'S EYE / {page.toUpperCase()}</div>
      <h1>{page==='overview'?'Control Room':page==='cameras'?'Camera Management':page==='events'?'Detection Queue':'Coverage & Diagnostics'}</h1>
      <p>{page==='overview'?'Live camera wall, monitoring status and operator attention':page==='cameras'?'Secure onboarding, source management and connection checks':page==='events'?'Simulation-only detections awaiting review':'Recorded gateway status changes; no decoded-frame proof yet'}</p></div>
      <div className="header-actions"><span className="tag">LOCAL PILOT · NOT PRODUCTION</span><button className="secondary" disabled={busy} onClick={()=>void refresh()}><RefreshCw size={15}/> {refreshing?'Refreshing…':'Refresh'}</button><button className="secondary" disabled={busy} onClick={()=>void logout()}>Sign out</button></div>
    </header>
    <div className="workspace-toolbar"><label>Site <select value={siteFilter} onChange={e=>{setSiteFilter(e.target.value);setPlaying({})}}><option value="all">All sites</option>{sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label><button className="secondary" onClick={()=>setSiteManagerOpen(v=>!v)}>Manage sites</button><span className="session-notice"><LockKeyhole size={15}/> {overview?.tenant_name ?? "Local pilot"} · Camera access is ticket-protected</span></div>
    {error&&<div className="error" role="alert">{error} — Verify the API and database are running.</div>}
    {message&&<div className="diagnostic" role="status">{message}</div>}
    <div className="refresh-info">{lastRefresh?`Last successful refresh: ${new Date(lastRefresh).toLocaleTimeString()}`:'No successful data refresh yet'} · Gateway readiness is not decoded-frame verification</div>
    {siteManagerOpen&&<SiteManager sites={sites} archivedSites={archivedSites} selectedSite={siteFilter} onSelect={id=>{setSiteFilter(id);setPlaying({});setSiteManagerOpen(false)}} onCreate={createSite} onEdit={editSite} onArchive={archiveSite} onRestore={restoreSite} busy={busy}/>}

    {page==='overview'&&<>
      <section className="metrics metrics-v04">
        <article className="metric"><div className="metric-caption"><Camera size={18}/> Registered</div><strong>{visibleCameras.length}</strong><span>Sources in selected site</span></article>
        <article className="metric"><div className="metric-caption"><CheckCircle2 size={18}/> Gateway ready</div><strong>{ready}</strong><span>Publisher status, not decoded frames</span></article>
        <article className="metric"><div className="metric-caption"><AlertTriangle size={18}/> Needs attention</div><strong>{offline.length}</strong><span>Offline, unpaired or unknown</span></article>
        <article className="metric"><div className="metric-caption"><LockKeyhole size={18}/> Server viewers</div><strong>—</strong><span>Not measured server-side in this milestone</span></article>
      </section>
      <div className="operations-grid">
        <CameraWall cameras={visibleCameras} health={health} playing={playing} onToggleViewing={toggleViewing} onToggleCamera={c=>void toggleCamera(c)} onSettings={openSettings} getTicket={fetchTicket} busy={busy} onAddCamera={()=>{openPage('cameras');setCameraDrawerOpen(true);if(siteFilter!=='all')setSelectedSite(siteFilter)}}/>
        <aside className="operations-queue"><div className="section-head"><div><h2>Operator attention</h2><p>Measured gateway availability only; no AI incident monitoring</p></div></div>
          <div className="action-list">
            {offline.filter(h=>visibleCameras.some(c=>c.id===h.camera_id)).slice(0,5).map(h=><div className="action-item" key={'health-'+h.camera_id}><AlertTriangle size={17}/><div><strong>{cameraById.get(h.camera_id)?.name??'Camera'} · {labelStatus(h.status)}</strong><small>Source check · {h.sample_age_seconds??'No'} seconds old</small></div></div>)}
            {!offline.length&&<div className="empty">No measured gateway warnings. Decoded-frame health and remote gateway checks are not yet connected.</div>}
          </div><button className="secondary" onClick={()=>openPage('coverage')}>Open diagnostics</button>
        </aside>
      </div>
      <div className="info-line"><ShieldCheck size={15}/> Current gateway-ready {ready}/{selectedEnabled} enabled cameras. This is a point-in-time status sample, not measured coverage percentage or fresh-frame verification. RTMP publisher identity remains unverified.</div>
    </>}

    {page==='cameras'&&<>
      <div className="camera-page-intro"><h2>Camera overview</h2><p>Only registered sources appear here. Choose Add Camera to connect another source.</p></div>
      <CameraWall cameras={visibleCameras} health={health} playing={playing} onToggleViewing={toggleViewing} onToggleCamera={c=>void toggleCamera(c)} getTicket={fetchTicket} busy={busy} onAddCamera={()=>{setCameraDrawerOpen(true);if(siteFilter!=='all')setSelectedSite(siteFilter)}}/>
      <div className="camera-workspace">
        {cameraDrawerOpen&&<div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)setCameraDrawerOpen(false)}}><form className="panel camera-dialog" role="dialog" aria-modal="true" aria-label="Register a camera" onSubmit={e=>void addCamera(e)}>
          <div className="panel-title"><Plus size={18}/><h2>Register a camera</h2><button type="button" className="secondary" onClick={()=>setCameraDrawerOpen(false)} aria-label="Close add camera">Close</button></div><p>For two CP Plus publishers, configure distinct camera paths (for example <code>x</code> and <code>y</code>) using the gateway's approved path list. A path is not proof of camera identity.</p>
          <div className="form-grid">
            <label>Camera label<input required minLength={2} value={cameraName} onChange={e=>setCameraName(e.target.value)} placeholder="Camera location / purpose"/></label>
            <label>Site<select required value={selectedSite} onChange={e=>setSelectedSite(e.target.value)}><option value="">Choose site…</option>{sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>
            <label>Source type<select value={sourceType} onChange={e=>setSourceType(e.target.value as typeof sourceType)}><option value="rtmp_push">RTMP push (CP Plus)</option><option value="rtsp">RTSP pull (IP camera)</option><option value="test_stream">FFmpeg demo source</option></select></label>
            {sourceType==='rtmp_push'?<div className="pairing-box"><label>Incoming RTMP path<input required value={rtmpPath} onChange={e=>setRtmpPath(e.target.value)} placeholder="x or y"/></label><label>Confirm path association<input required autoComplete="off" value={rtmpConfirmation} onChange={e=>setRtmpConfirmation(e.target.value)} placeholder={rtmpPath?`PAIR ${rtmpPath.trim()}`:'PAIR [camera-path]'}/></label><small>You must confirm a currently active source. Pairing only confirms operator intent; it does not authenticate the physical publisher.</small></div>:
              sourceType==='test_stream'?<label>Demo path<select required value={streamPath} onChange={e=>setStreamPath(e.target.value)}><option value="">Choose demo source…</option><option value="demo-entrance">demo-entrance</option><option value="demo-loading">demo-loading</option></select></label>:<>
                <label>Approved private LAN IPv4<input required value={cameraHost} onChange={e=>setCameraHost(e.target.value)} placeholder="10.0.0.10"/></label>
                <label>RTSP port<input type="number" min={1} max={65535} required value={cameraPort} onChange={e=>setCameraPort(e.target.value)}/></label>
                <label>RTSP stream path<input required value={cameraPath} onChange={e=>setCameraPath(e.target.value)} placeholder="cam/realmonitor?channel=1"/></label>
                <label>RTSP username<input autoComplete="off" value={cameraUsername} onChange={e=>setCameraUsername(e.target.value)}/></label>
                <label>Camera password<input type="password" autoComplete="new-password" value={cameraPassword} onChange={e=>setCameraPassword(e.target.value)}/></label>
              </>}
          </div>
          <button className="primary" disabled={busy||!sites.length||!cameraName.trim()||!selectedSite||(sourceType==='rtmp_push'&&(!rtmpPath.trim()||rtmpConfirmation!==`PAIR ${rtmpPath.trim()}`))}><Plus size={16}/> Register source</button>
          <p className="fine-print">The server rejects unapproved RTMP paths and duplicate path assignments. Camera credentials are encrypted at rest and hidden from inventory responses. No source is automatically trusted.</p>
        </form></div>}
        <div className="panel"><div className="panel-title"><Settings2 size={18}/><h2>Camera inventory and diagnostics</h2></div>
          <input className="filter" value={cameraFilter} onChange={e=>setCameraFilter(e.target.value)} placeholder="Search camera names" aria-label="Search cameras"/>
          {filtered.map(c=><div className="inventory-row" key={c.id}><div><strong>{c.name}</strong><small>{cameraSourceTitle(c)} · {labelStatus(health[c.id]?.status)} · Password: {c.has_credentials?'encrypted, hidden':'none stored'}</small>{c.source_type==='rtmp_push'&&<small className="security-warning">Publisher identity not cryptographically verified</small>}{c.gateway_cleanup_pending&&<small className="security-warning">Gateway cleanup pending — existing sessions may remain until gateway responds</small>}</div>
          <div className="inventory-actions"><button className="secondary" onClick={()=>openSettings(c)}>Settings</button>{c.source_type!=='test_stream'&&<button disabled={busy} className="secondary" onClick={()=>void testConnection(c.id)}>Test source</button>}{c.source_type==='rtsp'&&<button className="primary" disabled={busy||c.last_test_status!=='online'} onClick={()=>void activateCamera(c.id)}>Activate RTSP</button>}</div>
          {c.source_type==='rtmp_push'&&c.state!=='paired'&&<div className="pairing-box pairing-inline"><small>This previously registered camera is unpaired. Type <code>PAIR</code> followed by its configured source path (for example <code>PAIR x</code>).</small><input value={pairInputs[c.id]??''} onChange={e=>setPairInputs(v=>({...v,[c.id]:e.target.value}))} placeholder="PAIR [known-path]" aria-label={`Pair ${c.name}`}/><button className="primary" disabled={busy||!/^PAIR [a-z][a-z0-9_-]{0,15}$/.test(pairInputs[c.id]??'')} onClick={()=>void pairExisting(c.id)}>Verify & pair</button></div>}
          </div>)}
          {!filtered.length&&<div className="empty">No cameras match this site or filter.</div>}
        </div>
        {selectedCamera&&<form className="panel" onSubmit={e=>void saveSettings(e)}><div className="panel-title"><Settings2 size={18}/><h2>Edit camera settings</h2></div><p>Saved private addresses, paths and usernames stay masked. Blank connection fields preserve previous values. RTSP edits require retesting.</p>
          <div className="form-grid"><label>Camera name<input required minLength={2} value={editingName} onChange={e=>setEditingName(e.target.value)}/></label>
          {cameraById.get(selectedCamera)?.source_type==='rtsp'&&<><label>Replace LAN IP (optional)<input value={editHost} onChange={e=>setEditHost(e.target.value)}/></label><label>Replace RTSP port (optional)<input type="number" min={1} max={65535} value={editPort} onChange={e=>setEditPort(e.target.value)}/></label><label>Replace RTSP path (optional)<input value={editPath} onChange={e=>setEditPath(e.target.value)}/></label><label>Replace camera username (optional)<input value={editUsername} onChange={e=>setEditUsername(e.target.value)}/></label><label>Replace password (optional)<input type="password" autoComplete="new-password" value={editPassword} onChange={e=>setEditPassword(e.target.value)}/></label></>}</div>
          <div className="inventory-actions"><button className="primary" disabled={busy}>Save changes</button><button type="button" className="secondary" onClick={()=>setSelectedCamera('')}>Cancel</button></div>
        </form>}
      </div>
    </>}

    {page==='events'&&<section className="section"><div className="section-head"><div><h2>Simulated detection review queue</h2><p>All current detection records are synthetic tests; no live AI detection is connected.</p></div><button className="primary" disabled={busy} onClick={()=>void simulate()}><Plus size={16}/> Generate test event</button></div>
      <div className="table-wrap"><table><thead><tr><th>Event (test only)</th><th>Camera</th><th>Simulated confidence</th><th>Created</th><th>Review</th></tr></thead><tbody>
        {events.filter(e=>siteFilter==='all'||visibleCameras.some(c=>c.id===e.camera_id)).map(e=><tr key={e.id}><td><span className="event-kind"><ScrollText size={16}/>{e.event_type.replaceAll('_',' ')} <span className="sim-badge">SIMULATED</span></span></td><td>{cameraById.get(e.camera_id)?.name??'Unknown'}</td><td>{Math.round(e.confidence*100)}%</td><td>{new Date(e.created_at).toLocaleString()}</td><td>{e.status==='pending'?<select aria-label={`Review ${e.id}`} defaultValue="" disabled={busy} onChange={ev=>{if(ev.target.value)void review(e.id,ev.target.value as EventStatus)}}><option value="">Select outcome…</option>{outcomes.map(o=><option key={o.value} value={o.value}>{o.label}</option>)}</select>:<span className={'status '+e.status}>{e.status.replaceAll('_',' ')}</span>}</td></tr>)}
        {!events.length&&<tr><td colSpan={5} className="empty">No test events yet.</td></tr>}
      </tbody></table></div></section>}
    {page==='coverage'&&<div className="coverage-stack"><CoverageView cameras={visibleCameras} coverage={coverage?{...coverage,cameras:coverage.cameras.filter(h=>visibleCameras.some(c=>c.id===h.camera_id)),transitions:[]}:null}/><TransitionHistory sites={sites} cameras={cameras} selectedSite={siteFilter} fetchTransitions={fetchTransitions}/></div>}
    <footer>GOD'S EYE v0.5.0 ALPHA 1 · SITE MANAGEMENT FOUNDATION · RTMP legacy publishers are unverified · Stream readiness does not imply decoded frame freshness · No AI detection or customer-ready monitoring promise.</footer>
    </main>
  </div>
}
