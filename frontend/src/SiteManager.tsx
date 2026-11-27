import { useState, type FormEvent } from 'react'
import { Archive, Pencil, Plus, RotateCcw, X } from 'lucide-react'
import type { SiteItem } from './types'

type Props = {
  sites: SiteItem[]
  archivedSites: SiteItem[]
  selectedSite: string
  onSelect: (id: string) => void
  onCreate: (value: {name: string; timezone: string; description: string}) => Promise<void>
  onEdit: (id: string, value: {name: string; timezone: string; description: string}) => Promise<void>
  onArchive: (id: string) => Promise<void>
  onRestore: (id: string) => Promise<void>
  busy: boolean
}

export default function SiteManager({sites,archivedSites,selectedSite,onSelect,onCreate,onEdit,onArchive,onRestore,busy}:Props) {
  const [editing,setEditing] = useState<string | null>(null)
  const [name,setName] = useState('')
  const [timezone,setTimezone] = useState('Asia/Kolkata')
  const [description,setDescription] = useState('')
  const [error,setError] = useState('')
  function start(site?:SiteItem) {
    setEditing(site?.id ?? 'new');setName(site?.name ?? '');setTimezone(site?.timezone ?? 'Asia/Kolkata')
    setDescription(site?.description ?? '');setError('')
  }
  async function submit(e:FormEvent) {
    e.preventDefault();setError('')
    try {
      const payload={name:name.trim(),timezone,description:description.trim()}
      if(editing==='new') await onCreate(payload)
      else if(editing) await onEdit(editing,payload)
      setEditing(null)
    } catch (err) {setError(err instanceof Error?err.message:'Unable to save site')}
  }
  async function archive(site:SiteItem) {
    if(!window.confirm(`Archive ${site.name}? Camera history is retained. Any enabled cameras must be disabled first.`))return
    try {await onArchive(site.id);setError('')}
    catch (err){setError(err instanceof Error?err.message:'Unable to archive site')}
  }
  async function restore(site:SiteItem) {
    try {await onRestore(site.id);setError('')}
    catch (err){setError(err instanceof Error?err.message:'Unable to restore site')}
  }
  return <section className="panel site-manager" aria-label="Site management">
    <div className="section-head"><div><h2>Sites & Gateways</h2><p>Manage real sites. Gateway enrollment follows in the next remote-connectivity milestone.</p></div>
      <button className="primary" type="button" onClick={()=>start()} disabled={busy}><Plus size={16}/> Add site</button></div>
    {error&&<div className="error" role="alert">{error}</div>}
    {sites.length===0&&<div className="empty">No sites registered. Create a site before adding a camera.</div>}
    {sites.map(site=><div className="inventory-row" key={site.id}>
      <div><strong>{site.name}</strong><small>{site.timezone} · {site.camera_count} registered camera{site.camera_count===1?'':'s'}</small>{site.description&&<small>{site.description}</small>}</div>
      <div className="inventory-actions"><button className="secondary" onClick={()=>onSelect(site.id)}>Select</button><button className="secondary" onClick={()=>start(site)} disabled={busy}><Pencil size={14}/> Edit</button><button className="secondary" disabled={busy} onClick={()=>void archive(site)}><Archive size={14}/> Archive</button></div>
    </div>)}
    {!!archivedSites.length&&<div className="site-archived" aria-label="Archived sites">
      <h3>Archived sites</h3>
      <p className="fine-print">Camera records and monitoring history are retained. Restore a site to manage its disabled cameras.</p>
      {archivedSites.map(site=><div className="inventory-row" key={site.id}>
        <div><strong>{site.name}</strong><small>{site.timezone} · {site.camera_count} retained cameras</small></div>
        <button className="secondary" disabled={busy} onClick={()=>void restore(site)}><RotateCcw size={14}/> Restore site</button>
      </div>)}
    </div>}
    {editing&&<div className="modal-backdrop" onMouseDown={e=>{if(e.target===e.currentTarget)setEditing(null)}}>
      <form className="panel camera-dialog" role="dialog" aria-modal="true" aria-label={editing==='new'?'Create site':'Edit site'} onSubmit={e=>void submit(e)}>
        <div className="section-head"><h2>{editing==='new'?'Create site':'Edit site'}</h2><button type="button" className="secondary" onClick={()=>setEditing(null)} aria-label="Close"><X size={16}/></button></div>
        <label>Site name<input minLength={2} maxLength={120} value={name} onChange={e=>setName(e.target.value)} required autoFocus/></label>
        <label>Timezone (IANA)<input value={timezone} onChange={e=>setTimezone(e.target.value)} placeholder="Asia/Kolkata" required/></label>
        <label>Description (optional)<textarea maxLength={500} value={description} onChange={e=>setDescription(e.target.value)}/></label>
        {error&&<div className="error" role="alert">{error}</div>}
        <div className="inventory-actions"><button className="primary" disabled={busy||!name.trim()}>{editing==='new'?'Create site':'Save site'}</button><button type="button" className="secondary" onClick={()=>setEditing(null)}>Cancel</button></div>
      </form>
    </div>}
    {selectedSite!=='all'&&<p className="fine-print">Selected site is shown in the Cameras and Control Room filters.</p>}
  </section>
}
