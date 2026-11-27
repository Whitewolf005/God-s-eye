export type EventStatus = 'pending' | 'confirmed' | 'false_positive' | 'authorized' | 'needs_investigation'
export type Page = 'overview' | 'cameras' | 'events' | 'coverage'
export type CameraItem = {
  id: string
  name: string
  site_id: string
  state: string
  source_type: 'rtmp_push' | 'rtsp' | 'test_stream'
  enabled: boolean
  has_credentials: boolean
  publisher_identity: string; gateway_cleanup_pending?: boolean
  last_test_status?: string | null
  last_test_at?: string | null
}
export type HealthRecord = {
  camera_id: string
  status: string
  enabled: boolean
  codecs: string | null
  readers: number
  last_online_at: string | null
  last_checked_at: string | null
  status_since: string | null
  sample_age_seconds: number | null
}
export type CoverageResponse = {
  sample_method: string
  sample_interval_seconds: number
  online: number
  total_enabled: number
  cameras: HealthRecord[]
  transitions: {camera_id: string; previous_status: string | null; status: string; changed_at: string}[]
}
export type SiteItem = {id: string; name: string; timezone: string; description: string | null; location_label: string | null; camera_count: number; archived: boolean}
export type Detection = {id: string; camera_id: string; event_type: string; confidence: number; status: EventStatus; model_identifier: string | null; note: string | null; created_at: string}
export type Overview = {tenant_name: string; cameras: number; events: number; pending_reviews: number; data_mode: string}
