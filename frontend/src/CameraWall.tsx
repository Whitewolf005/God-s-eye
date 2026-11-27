import { useState } from 'react'
import { Camera, LockKeyhole, Maximize2, Play, Plus, Power, ShieldAlert, VideoOff, X } from 'lucide-react'
import WhepPlayer from './WhepPlayer'
import type { CameraItem, HealthRecord } from './types'

type PlaybackTicket = {whep_url: string; ticket: string; expires_in: number}
type Props = {
  cameras: CameraItem[]
  health: Record<string, HealthRecord>
  playing: Record<string, boolean>
  onToggleViewing: (cameraId: string) => void
  onToggleCamera: (camera: CameraItem) => void
  onSettings?: (camera: CameraItem) => void
  getTicket: (cameraId: string) => Promise<PlaybackTicket>
  busy: boolean
  maxPlayback?: number
  onAddCamera?: () => void
}

export function labelStatus(status: string | undefined): string {
  return ({online:'Gateway ready',offline:'Source offline',disabled:'Disabled',unpaired:'Unpaired',
    unconfigured:'Not activated',gateway_unavailable:'Gateway unavailable',stale:'Status stale',
    unobserved:'Not yet measured'} as Record<string,string>)[status ?? ''] ?? 'Checking status'
}

function CameraCard({ camera, item, active, onToggleViewing, onToggleCamera, onSettings, getTicket, busy, playbackCapReached, onFocus }:
  { camera:CameraItem; item?:HealthRecord; active:boolean; onToggleViewing:(id:string)=>void;onToggleCamera:(c:CameraItem)=>void;
    onSettings?: (c:CameraItem)=>void;getTicket:(id:string)=>Promise<PlaybackTicket>;busy:boolean;playbackCapReached:boolean;onFocus:()=>void }) {
  const online = item?.status === 'online' && camera.enabled
  return <article className="surveillance-tile">
    <div className="tile-heading">
      <div className="tile-name"><Camera size={16}/><strong>{camera.name}</strong></div>
      <span className={`state-badge state-${item?.status ?? 'unobserved'}`}>{labelStatus(item?.status)}</span>
    </div>
    <div className="video-surface">
      {active && online ? <WhepPlayer cameraId={camera.id} getTicket={getTicket}/> :
       <div className="video-placeholder"><VideoOff size={31}/><strong>{labelStatus(item?.status)}</strong>
         <small>{online?'Authorised playback is off until you select View live':camera.source_type==='rtmp_push' && camera.state!=='paired'?'Pair the existing source in Cameras':'Check camera diagnostics'}</small>
       </div>}
    </div>
    <div className="tile-telemetry">
      <span>{camera.source_type.replaceAll('_',' ').toUpperCase()}</span>
      <span>{item?.codecs || 'Codec unavailable'}</span>
      <span>{item?.sample_age_seconds !== null && item?.sample_age_seconds !== undefined ? `Gateway checked ${item.sample_age_seconds}s ago` : 'No sample'}</span>
    </div>
    {camera.source_type === 'rtmp_push' && <div className="tile-risk"><ShieldAlert size={14}/> Legacy RTMP publishing does not verify camera identity</div>}
    <div className="tile-actions">
      <button className="primary" disabled={busy || (!active && (!online || playbackCapReached))} onClick={()=>onToggleViewing(camera.id)}>
        {active?<><X size={14}/> Stop viewing</>:<><Play size={14}/> View live</>}
      </button>
      <button className="secondary" onClick={onFocus} aria-label={`Focus ${camera.name}`} title="Focus view"><Maximize2 size={15}/></button>
      {onSettings&&<button className="secondary" onClick={()=>onSettings(camera)}>Settings</button>}
      <button className="secondary" disabled={busy} onClick={()=>onToggleCamera(camera)} title={camera.enabled?'Disable camera':'Enable camera'} aria-label={`${camera.enabled?'Disable':'Enable'} ${camera.name}`}><Power size={15}/></button>
    </div>
  </article>
}

export default function CameraWall({cameras,health,playing,onToggleViewing,onToggleCamera,onSettings,getTicket,busy,maxPlayback=2,onAddCamera}:Props) {
  const [focusId,setFocusId]=useState<string | null>(null)
  const activeCount=Object.values(playing).filter(Boolean).length
  const focusCam=cameras.find(c=>c.id===focusId)
  const shown=focusCam?[focusCam]:cameras
  return <section className="wall-section">
    <div className="section-head"><div><h2>Live camera wall</h2><p>Streams are manually activated to limit CPU usage on the development Mac.</p></div>
      <div className="wall-controls">
        {focusCam&&<button className="secondary" onClick={()=>setFocusId(null)}><X size={14}/> Exit focus</button>}
      </div>
    </div>
    <div className={`wall-grid ${focusCam?'wall-focus':'wall-auto'}`}>
      {shown.map(c=><CameraCard key={c.id} camera={c} item={health[c.id]} active={!!playing[c.id]}
        busy={busy} onToggleViewing={onToggleViewing} onToggleCamera={onToggleCamera} onSettings={onSettings}
        getTicket={getTicket} playbackCapReached={activeCount>=maxPlayback} onFocus={()=>{if(focusId!==c.id){Object.entries(playing).forEach(([id,on])=>{if(on&&id!==c.id)onToggleViewing(id)})}setFocusId(v=>v===c.id?null:c.id)}}/>)}
      {!shown.length&&!onAddCamera&&<div className="panel empty">No cameras registered for the selected site.</div>}
      {!focusCam&&onAddCamera&&<button type="button" className="add-camera-tile" onClick={onAddCamera} aria-label="Add a new camera"><Plus size={34}/><strong>Add Camera</strong><span>Register a new source for the selected site</span></button>}
    </div>
    <div className="info-line"><LockKeyhole size={14}/> Each video session requires a camera-scoped playback ticket. {activeCount}/{maxPlayback} players requested in this browser tab (not server-confirmed viewing count). Gateway ready is not proof of fresh decoded frames or verified camera identity.</div>
  </section>
}
