import { useCallback, useEffect, useRef, useState } from 'react'
import {
  Crosshair, Camera, Database, CheckCircle2, XCircle, Loader2, Play,
  Search, AlertTriangle, RefreshCw, Trash2,
} from 'lucide-react'
import useGeolocation from '../hooks/useGeolocation'
import { fetchHazards, endSession, API_BASE_URL } from '../api/memoryApi'

/**
 * Path Memory live verification.
 *
 * This panel exists to answer one question that a screenshot of an empty
 * dashboard cannot: *is the memory pipeline actually working?* It answers it by
 * running the real thing. Every step below goes through the same endpoints,
 * the same detector, the same tracker, the same association and the same
 * database that a real walk uses. Nothing here writes a synthetic record and
 * nothing here fabricates a statistic.
 *
 * The one concession to being indoors is the `memory_source` field, set to
 * `stationary_test`. It raises the GPS-accuracy ceiling that would otherwise
 * refuse to store an observation taken on a 90 m indoor fix, and it stamps the
 * resulting records with that source so they remain distinguishable from field
 * data. The accuracy actually reported by the device is stored unchanged and
 * shown on screen.
 */

const BURST_FRAMES = 12
const BURST_INTERVAL_MS = 160

function Row({ label, value, tone = 'text-gray-200', mono = false }) {
  return (
    <div className="flex items-baseline justify-between gap-3 py-1 border-b border-gray-800 last:border-0">
      <span className="text-[11px] uppercase tracking-wide text-gray-500 shrink-0">{label}</span>
      <span className={`text-sm font-semibold text-right ${tone} ${mono ? 'font-mono text-xs' : ''}`}>
        {value ?? '—'}
      </span>
    </div>
  )
}

export default function MemoryVerification({ onChanged = () => {} }) {
  const videoRef = useRef(null)
  const canvasRef = useRef(null)
  const streamRef = useRef(null)
  const sessionRef = useRef(null)

  const [cameraOn, setCameraOn] = useState(false)
  const [busy, setBusy] = useState(false)
  const [phase, setPhase] = useState('')
  const [error, setError] = useState('')
  const [liveDetections, setLiveDetections] = useState([])
  const [result, setResult] = useState(null)
  const [runs, setRuns] = useState([])
  const [verify, setVerify] = useState(null)

  const { position, error: geoError, permission } = useGeolocation({ enabled: true })

  const stopCamera = useCallback(() => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((t) => t.stop())
      streamRef.current = null
    }
    if (videoRef.current) videoRef.current.srcObject = null
    setCameraOn(false)
  }, [])

  useEffect(() => () => stopCamera(), [stopCamera])

  const startCamera = async () => {
    setError('')
    try {
      let stream
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
          audio: false,
        })
      } catch (e) {
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      }
      streamRef.current = stream
      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }
      setCameraOn(true)
    } catch (e) {
      setError(e?.name === 'NotAllowedError'
        ? 'Camera permission denied.'
        : 'Could not open the camera.')
    }
  }

  const grabFrame = async () => {
    const video = videoRef.current
    const canvas = canvasRef.current
    if (!video || !canvas || video.readyState < 2) return null
    canvas.width = video.videoWidth || 640
    canvas.height = video.videoHeight || 480
    canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height)
    return new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85))
  }

  const postFrame = async (blob, sessionId) => {
    const fd = new FormData()
    fd.append('file', blob, 'frame.jpg')
    fd.append('session_id', sessionId)
    fd.append('memory', 'true')
    fd.append('memory_source', 'stationary_test')
    fd.append('hazard_classes', 'all')
    fd.append('lat', String(position.lat))
    fd.append('lon', String(position.lon))
    if (position.accuracy != null) fd.append('gps_accuracy', String(position.accuracy))
    if (position.heading != null) fd.append('heading', String(position.heading))
    const r = await fetch(`${API_BASE_URL}/detect`, { method: 'POST', body: fd })
    if (!r.ok) throw new Error(`detect failed (${r.status})`)
    return r.json()
  }

  /**
   * One complete observation cycle, exactly as a walk performs it:
   * capture frames -> detect -> track -> localise -> associate -> store.
   */
  const recordObservation = async () => {
    if (!position) { setError('Waiting for a location fix.'); return }
    if (!cameraOn) { setError('Start the camera first.'); return }
    setBusy(true); setError(''); setResult(null)

    const sessionId = `verify-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
    sessionRef.current = sessionId
    let lastDetections = []
    let blocked = null

    try {
      setPhase(`Capturing ${BURST_FRAMES} frames…`)
      for (let i = 0; i < BURST_FRAMES; i += 1) {
        const blob = await grabFrame()
        if (!blob) continue
        const data = await postFrame(blob, sessionId)
        lastDetections = data?.detections || []
        setLiveDetections(lastDetections)
        if (data?.path_memory?.write_blocked_reason) {
          blocked = data.path_memory.write_blocked_reason
        }
        await new Promise((r) => setTimeout(r, BURST_INTERVAL_MS))
      }

      // Closing the session flushes tracks still in flight. This is the step
      // that actually commits observations to the database, and it is the same
      // call the Live Webcam page makes when the camera is switched off.
      setPhase('Committing observations…')
      const closed = await endSession(sessionId, {
        frame_width: canvasRef.current?.width || 640,
        frame_height: canvasRef.current?.height || 480,
        source: 'stationary_test',
      })

      setPhase('Reading back from the database…')
      const near = await fetchHazards({
        lat: position.lat, lon: position.lon, radius: 250, limit: 50,
      })

      const created = closed?.hazards_created || 0
      const matched = closed?.hazards_matched || 0
      const outcome = created > 0 ? 'NEW' : matched > 0 ? 'MATCHED' : 'NO WRITE'

      // The record this run touched: nearest to the fix, most recently seen.
      const hazard = (near.hazards || [])
        .slice()
        .sort((a, b) => (b.last_seen || 0) - (a.last_seen || 0))[0] || null

      const run = {
        at: new Date().toISOString(),
        outcome,
        created,
        matched,
        observations_written: closed?.observations_written || 0,
        tracks_pending: closed?.tracks_pending_at_close ?? null,
        blocked: blocked || closed?.write_blocked_reason || null,
        accuracy: position.accuracy,
        detections: lastDetections.length,
        hazard,
        nearby: (near.hazards || []).length,
      }
      setResult(run)
      setRuns((prev) => [run, ...prev].slice(0, 8))
      onChanged()
    } catch (e) {
      setError(e.message || 'Verification run failed.')
    } finally {
      setPhase('')
      setBusy(false)
    }
  }

  /** Read-only retrieval: what does memory hold at this position right now? */
  const runVerification = async () => {
    if (!position) { setError('Waiting for a location fix.'); return }
    setBusy(true); setError('')
    try {
      const r = await fetch(`${API_BASE_URL}/api/memory/query`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          lat: position.lat, lon: position.lon,
          heading: position.heading, speed: position.speed,
          accuracy: position.accuracy, radius: 250,
        }),
      })
      const q = await r.json()
      const near = await fetchHazards({
        lat: position.lat, lon: position.lon, radius: 250, limit: 50,
      })
      setVerify({
        nearby: q.nearby ?? 0,
        relevant: (q.relevant || []).length,
        rejected: q.rejected_by_reason || {},
        hazards: near.hazards || [],
        at: new Date().toISOString(),
      })
    } catch (e) {
      setError(e.message || 'Query failed.')
    } finally {
      setBusy(false)
    }
  }

  const accuracy = position?.accuracy
  const accuracyTone = accuracy == null ? 'text-gray-400'
    : accuracy <= 15 ? 'text-emerald-300'
    : accuracy <= 40 ? 'text-amber-300' : 'text-rose-300'

  return (
    <div className="card border border-violet-500/30 overflow-hidden">
      <div className="px-5 py-3 border-b border-gray-700 bg-violet-500/5">
        <h2 className="text-lg font-semibold flex items-center gap-2">
          <Database className="w-5 h-5 text-violet-300" />
          Path Memory live verification
        </h2>
        <p className="text-xs text-gray-400 mt-1">
          Runs the real pipeline — detector, tracker, localiser, association and
          database. Records created here are stamped <code className="text-violet-300">stationary_test</code> so
          they stay distinguishable from field data.
        </p>
      </div>

      <div className="p-5 grid lg:grid-cols-2 gap-5">
        {/* ---- left: inputs ---- */}
        <div className="space-y-4">
          <div className="rounded-lg border border-gray-700 p-3">
            <div className="flex items-center gap-2 mb-2">
              <Crosshair className="w-4 h-4 text-cyan-400" />
              <span className="text-sm font-semibold">GPS</span>
              <span className={`ml-auto text-xs px-2 py-0.5 rounded-full ${
                position ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'
              }`}>
                {position ? 'Connected' : `Not connected (${permission})`}
              </span>
            </div>
            <Row label="Latitude" value={position ? position.lat.toFixed(6) : null} mono />
            <Row label="Longitude" value={position ? position.lon.toFixed(6) : null} mono />
            <Row label="Accuracy"
              value={accuracy != null ? `± ${accuracy.toFixed(0)} m` : null}
              tone={accuracyTone} />
            <Row label="Heading"
              value={position?.heading != null
                ? `${position.heading.toFixed(0)}° (${position.headingSource})`
                : 'unavailable — not moving'} />
            {geoError && <p className="text-[11px] text-amber-300 mt-2">{geoError}</p>}
            {accuracy != null && accuracy > 40 && (
              <p className="text-[11px] text-gray-400 mt-2 leading-relaxed">
                <AlertTriangle className="w-3 h-3 inline mr-1 text-amber-400" />
                A fix this coarse means the device has no satellite lock and is
                using WiFi or IP positioning — normal indoors. The real value is
                shown and stored; association widens its gate accordingly.
              </p>
            )}
          </div>

          <div className="rounded-lg border border-gray-700 p-3">
            <div className="flex items-center gap-2 mb-2">
              <Camera className="w-4 h-4 text-cyan-400" />
              <span className="text-sm font-semibold">Camera</span>
              <button
                onClick={cameraOn ? stopCamera : startCamera}
                className="ml-auto text-xs px-2.5 py-1 rounded-md bg-slate-800 border border-gray-700 hover:border-cyan-500/50"
              >
                {cameraOn ? 'Stop' : 'Start'}
              </button>
            </div>
            <div className="relative rounded-md overflow-hidden bg-black aspect-video">
              <video ref={videoRef} autoPlay playsInline muted className="w-full h-full object-cover" />
              {!cameraOn && (
                <div className="absolute inset-0 grid place-items-center text-xs text-gray-500">
                  Camera off
                </div>
              )}
            </div>
            <canvas ref={canvasRef} className="hidden" />
            <p className="text-[11px] text-gray-500 mt-2">
              Show a real hazard to the camera — a pothole photo on a screen, or
              a person or object in view.
            </p>
          </div>

          <div className="flex flex-wrap gap-2">
            <button
              onClick={recordObservation}
              disabled={busy || !cameraOn || !position}
              className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-500 to-fuchsia-500 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40"
            >
              {busy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
              Record observation
            </button>
            <button
              onClick={runVerification}
              disabled={busy || !position}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-800 border border-gray-700 px-4 py-2 text-sm font-semibold text-gray-200 hover:border-cyan-500/50 disabled:opacity-40"
            >
              <Search className="w-4 h-4" />
              Query this location
            </button>
          </div>
          {phase && <p className="text-xs text-violet-300">{phase}</p>}
          {error && <p className="text-xs text-rose-300">{error}</p>}
          <p className="text-[11px] text-gray-500">
            Run <span className="text-gray-300">Record observation</span> once to create a
            hazard, then again without moving. The second run should report
            <span className="text-emerald-300"> MATCHED</span>, not a second record.
          </p>
        </div>

        {/* ---- right: results ---- */}
        <div className="space-y-4">
          <div className="rounded-lg border border-gray-700 p-3">
            <p className="text-sm font-semibold mb-2">Memory result</p>
            {!result ? (
              <p className="text-xs text-gray-500">No run yet.</p>
            ) : (
              <>
                <div className="flex items-center gap-2 mb-2">
                  <span className={`px-2.5 py-1 rounded-md text-sm font-bold ${
                    result.outcome === 'NEW' ? 'bg-sky-500/20 text-sky-300'
                      : result.outcome === 'MATCHED' ? 'bg-emerald-500/20 text-emerald-300'
                      : 'bg-amber-500/20 text-amber-300'
                  }`}>
                    {result.outcome}
                  </span>
                  {result.outcome === 'MATCHED' && (
                    <span className="text-[11px] text-emerald-300 flex items-center gap-1">
                      <CheckCircle2 className="w-3.5 h-3.5" /> same hazard recognised, no duplicate
                    </span>
                  )}
                  {result.outcome === 'NO WRITE' && (
                    <span className="text-[11px] text-amber-300 flex items-center gap-1">
                      <XCircle className="w-3.5 h-3.5" /> nothing committed
                    </span>
                  )}
                </div>
                <Row label="Detections in last frame" value={result.detections} />
                <Row label="Observations written" value={result.observations_written} />
                <Row label="Records created" value={result.created} />
                <Row label="Records matched" value={result.matched} />
                <Row label="Tracks at close" value={result.tracks_pending} />
                <Row label="GPS accuracy used" value={result.accuracy != null ? `± ${result.accuracy.toFixed(0)} m` : null} />
                {result.blocked && (
                  <Row label="Write blocked" value={result.blocked} tone="text-rose-300" mono />
                )}
                {result.hazard && (
                  <>
                    <div className="mt-3 pt-2 border-t border-gray-800">
                      <p className="text-[11px] uppercase tracking-wide text-gray-500 mb-1">
                        Hazard record
                      </p>
                      <Row label="Hazard ID" value={result.hazard.id} mono />
                      <Row label="Type" value={result.hazard.label} />
                      <Row label="Status" value={result.hazard.status} />
                      <Row label="Observations" value={result.hazard.observations} />
                      <Row label="Visits" value={result.hazard.visits} />
                      <Row label="Memory confidence" value={`${result.hazard.confidence_pct}%`} />
                      <Row label="Severity" value={result.hazard.severity_band} />
                      <Row label="First observed" value={result.hazard.first_seen_iso} mono />
                      <Row label="Last observed" value={result.hazard.last_seen_iso} mono />
                      <Row label="Position ±" value={`${result.hazard.position_uncertainty_m} m`} />
                    </div>
                  </>
                )}
              </>
            )}
          </div>

          {verify && (
            <div className="rounded-lg border border-gray-700 p-3">
              <p className="text-sm font-semibold mb-2">Retrieval at this location</p>
              <Row label="Hazards within 250 m" value={verify.nearby} />
              <Row label="Relevant to current heading" value={verify.relevant} />
              <Row label="Rejected"
                value={Object.keys(verify.rejected).length
                  ? Object.entries(verify.rejected).map(([k, v]) => `${k}:${v}`).join(', ')
                  : 'none'} mono />
              <Row label="Verification"
                value={verify.hazards.length > 0 ? 'MATCHED — records retrieved' : 'NOT MATCHED — none stored here'}
                tone={verify.hazards.length > 0 ? 'text-emerald-300' : 'text-amber-300'} />
              {verify.hazards.length > 0 && (
                <ul className="mt-2 space-y-1 max-h-40 overflow-y-auto">
                  {verify.hazards.slice(0, 6).map((h) => (
                    <li key={h.id} className="text-[11px] text-gray-400 flex justify-between gap-2">
                      <span className="truncate">{h.label} · {h.status}</span>
                      <span className="shrink-0 text-gray-500">
                        {h.observations} obs · {h.distance_m ?? '—'} m
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {runs.length > 1 && (
            <div className="rounded-lg border border-gray-700 p-3">
              <p className="text-sm font-semibold mb-2">Run history</p>
              <ul className="space-y-1">
                {runs.map((r, i) => (
                  <li key={r.at} className="text-[11px] flex items-center justify-between gap-2">
                    <span className="text-gray-500">#{runs.length - i}</span>
                    <span className={
                      r.outcome === 'NEW' ? 'text-sky-300'
                        : r.outcome === 'MATCHED' ? 'text-emerald-300' : 'text-amber-300'
                    }>{r.outcome}</span>
                    <span className="text-gray-500 truncate flex-1 text-right">
                      {r.hazard ? `${r.hazard.observations} obs` : 'no record'}
                    </span>
                  </li>
                ))}
              </ul>
              <p className="text-[11px] text-gray-500 mt-2">
                A working memory shows NEW once, then MATCHED with a rising
                observation count — not NEW every time.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
