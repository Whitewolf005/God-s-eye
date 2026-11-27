import { Activity } from 'lucide-react'
import { labelStatus } from './CameraWall'
import type { CameraItem, CoverageResponse } from './types'

type Props = {cameras:CameraItem[];coverage:CoverageResponse | null}
export default function CoverageView({cameras,coverage}:Props) {
  const byId=new Map(cameras.map(c=>[c.id,c]))
  return <div className="coverage-stack">
    <div className="panel"><div className="panel-title"><Activity size={18}/><h2>Source monitoring and reliability</h2></div>
      <p>Measured from MediaMTX gateway readiness every {coverage?.sample_interval_seconds ?? '—'} seconds. This is NOT decoded-frame freshness or historical availability percentage. Missing samples are shown as unobserved.</p>
      <div className="health-cards"><div className="health-stat"><strong>{coverage?.online ?? '—'}</strong><span>Gateway-ready cameras</span></div><div className="health-stat"><strong>{coverage?.total_enabled ?? '—'}</strong><span>Enabled cameras</span></div><div className="health-stat"><strong>{coverage?.transitions.length ?? '—'}</strong><span>Recent status transitions</span></div></div>
      <div className="table-wrap"><table><thead><tr><th>Camera</th><th>Gateway status</th><th>Codecs reported</th><th>Last checked</th><th>Last online</th></tr></thead><tbody>
        {coverage?.cameras.map(c=><tr key={c.camera_id}><td>{byId.get(c.camera_id)?.name??'Deleted source'}</td><td><span className={`state-badge state-${c.status}`}>{labelStatus(c.status)}</span></td><td>{c.codecs||'Not reported'}</td><td>{c.sample_age_seconds===null?'No sample':`${c.sample_age_seconds}s ago`}</td><td>{c.last_online_at?new Date(c.last_online_at).toLocaleString():'Not observed'}</td></tr>)}
        {!coverage?.cameras.length&&<tr><td colSpan={5} className="empty">Camera health checks have not completed yet.</td></tr>}
      </tbody></table></div>
    </div>
  </div>
}
