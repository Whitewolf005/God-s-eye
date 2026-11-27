import { useEffect, useRef, useState } from 'react'

type PlaybackTicket = { whep_url: string; ticket: string; expires_in: number }

type Props = { cameraId: string; getTicket: (cameraId: string) => Promise<PlaybackTicket> }

/** Authenticated WHEP directly into <video>. Never use a raw unauthenticated iframe. */
export default function WhepPlayer({ cameraId, getTicket }: Props) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    let cancelled = false
    let pc: RTCPeerConnection | null = null
    let sessionURL: string | null = null
    let credentials = ''
    let abort: AbortController | null = null
    let playbackWatchdog: number | undefined
    let lastFrames = -1
    let lastFrameChange = Date.now()
    async function start() {
      try {
        setError('')
        const { whep_url, ticket } = await getTicket(cameraId)
        if (cancelled) return
        // Restrict media requests to the local gateway. Never trust arbitrary API URLs.
        const parsed = new URL(whep_url)
        if (parsed.hostname !== '127.0.0.1' || parsed.port !== '8889' || parsed.protocol !== 'http:' || !parsed.pathname.endsWith('/whep')) {
          throw new Error('Unexpected gateway address')
        }
        credentials = `Basic ${btoa('ge_viewer:' + ticket)}`
        pc = new RTCPeerConnection()
        pc.addEventListener('connectionstatechange', () => {
          if (cancelled || !pc) return
          if (pc.connectionState === 'failed') setError('WebRTC connection failed. Stop and restart this camera view.')
          if (pc.connectionState === 'connected') setError('')
        })
        pc.addTransceiver('video', { direction: 'recvonly' })
        pc.addTransceiver('audio', { direction: 'recvonly' })
        pc.ontrack = ev => {
          if (!cancelled && videoRef.current) videoRef.current.srcObject = ev.streams[0]
        }
        const offer = await pc.createOffer()
        await pc.setLocalDescription(offer)
        // Non-trickle ICE: submit the SDP after candidates are gathered.
        if (pc.iceGatheringState !== 'complete') {
          await new Promise<void>((resolve, reject) => {
            if (!pc) return reject(new Error('Player closed'))
            const timer = setTimeout(() => { pc?.removeEventListener('icegatheringstatechange', onChange); reject(new Error('ICE gathering timeout')) }, 8000)
            function onChange() {
              if (pc?.iceGatheringState === 'complete') {
                clearTimeout(timer); pc?.removeEventListener('icegatheringstatechange', onChange); resolve()
              }
            }
            pc.addEventListener('icegatheringstatechange', onChange)
          })
        }
        if (cancelled || !pc) return
        abort = new AbortController()
        const response = await fetch(whep_url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/sdp', Authorization: credentials },
          body: pc.localDescription?.sdp ?? '',
          signal: abort.signal,
          cache: 'no-store',
          referrerPolicy: 'no-referrer',
        })
        if (!response.ok) throw new Error(`WHEP connection rejected (${response.status})`)
        const location = response.headers.get('Location')
        if (location) {
          const resolved = new URL(location, whep_url)
          if (resolved.origin === parsed.origin) sessionURL = resolved.toString()
        }
        const sdp = await response.text()
        if (cancelled) return
        await pc.setRemoteDescription({ type: 'answer', sdp })
        if (videoRef.current) void videoRef.current.play().catch(() => {})
        // Browser-only observation. This is not gateway-wide frame freshness.
        playbackWatchdog = window.setInterval(() => {
          const video = videoRef.current
          if (!video || document.visibilityState !== 'visible' || pc?.connectionState !== 'connected') return
          const quality = video.getVideoPlaybackQuality?.()
          if (!quality) return
          const frames = quality.totalVideoFrames
          if (frames > lastFrames) {
            lastFrames = frames
            lastFrameChange = Date.now()
            setError(old => old.startsWith('No new video frames') ? '' : old)
          } else if (Date.now() - lastFrameChange > 15000) {
            setError('No new video frames decoded in this browser for 15 seconds; verify the camera.')
          }
        }, 3000)
      } catch (err) {
        if (!cancelled) setError(err instanceof Error ? err.message : 'Video playback failed')
      }
    }
    void start()
    return () => {
      cancelled = true
      if (playbackWatchdog !== undefined) window.clearInterval(playbackWatchdog)
      abort?.abort()
      const conn = pc as RTCPeerConnection | null
      pc = null
      conn?.close()
      if (videoRef.current) videoRef.current.srcObject = null
      if (sessionURL) {
        // Cleanup is best effort. The live session also expires when WebRTC closes.
        void fetch(sessionURL, { method: 'DELETE', headers: { Authorization: credentials }, keepalive: true, cache: 'no-store' }).catch(() => {})
      }
    }
  }, [cameraId, getTicket])
  return <div className="protected-player"><video ref={videoRef} autoPlay muted playsInline controls />{error && <div role="alert" className="playback-error">{error}</div>}</div>
}
