import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Crosshair, Database, CheckCircle2, XCircle, Loader2,
  Search, AlertTriangle, Camera, ArrowRight,
} from 'lucide-react'
import useGeolocation from '../hooks/useGeolocation'
import { fetchHazards, API_BASE_URL } from '../api/memoryApi'

/**
 * Path Memory live verification.
 *
 * This panel exists to answer one question a screenshot of an empty
 * dashboard cannot: *is the memory pipeline actually working?* It answers
 * "Query this location" itself -- GPS only, hits the real /api/memory/query
 * endpoint against the real database, no camera needed -- and hands off the
 * *recording* step to Live Webcam.
 *
 * An earlier version of this panel carried its own getUserMedia camera and
 * a burst-capture loop, entirely separate from the one on Live Webcam. That
 * was a second, unmirrored, un-boxed camera implementation next to the real
 * one: no bounding-box overlay to aim by, no facing-mode-aware mirroring
 * (Live Webcam flips the preview only for a front camera and tells the
 * backend so guidance is not reversed; this panel always showed the feed
 * raw), and a fixed 12-frame burst rather than the continuous loop a real
 * walk uses. Recording a hazard for Path Memory is exactly what Live
 * Webcam already does with its own Path Memory toggle on, through the same
 * detector, tracker and database as this page reads from -- duplicating
 * that here only doubled the maintenance surface and the ways it could
 * drift out of sync. The link below opens it with Path Memory pre-enabled.
 */

function Row({ label, value, tone = 'text-gray-200', mono = false }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-white/[0.06] py-1 last:border-0">
      <span className="shrink-0 text-[11px] uppercase tracking-wide text-gray-500">{label}</span>
      <span className={`text-right text-sm font-semibold ${tone} ${mono ? 'font-mono text-xs' : ''}`}>
        {value ?? '—'}
      </span>
    </div>
  )
}

export default function MemoryVerification() {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [verify, setVerify] = useState(null)

  const { position, error: geoError, permission } = useGeolocation({ enabled: true })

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
      const near = await fetchHazards({ lat: position.lat, lon: position.lon, radius: 250, limit: 50 })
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
    <div className="relative overflow-hidden rounded-2xl border border-violet-400/25 bg-white/[0.025]">
      <div className="border-b border-white/[0.06] bg-violet-500/[0.06] px-5 py-3.5">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-gray-100">
          <Database className="h-5 w-5 text-violet-300" />
          Path Memory live verification
        </h2>
        <p className="mt-1 text-xs text-gray-400">
          "Query this location" runs the real pipeline right here — GPS, the association
          logic, the real database. Recording a new observation happens on Live Webcam,
          which already does this with the same detector and database.
        </p>
      </div>

      <div className="grid gap-5 p-5 lg:grid-cols-2">
        {/* ---- left: GPS + record hand-off ---- */}
        <div className="space-y-4">
          <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
            <div className="mb-2 flex items-center gap-2">
              <Crosshair className="h-4 w-4 text-cyan-400" />
              <span className="text-sm font-semibold text-gray-200">GPS</span>
              <span className={`ml-auto rounded-full px-2 py-0.5 text-xs ${
                position ? 'bg-emerald-500/20 text-emerald-300' : 'bg-amber-500/20 text-amber-300'
              }`}>
                {position ? 'Connected' : `Not connected (${permission})`}
              </span>
            </div>
            <Row label="Latitude" value={position ? position.lat.toFixed(6) : null} mono />
            <Row label="Longitude" value={position ? position.lon.toFixed(6) : null} mono />
            <Row label="Accuracy" value={accuracy != null ? `± ${accuracy.toFixed(0)} m` : null} tone={accuracyTone} />
            <Row label="Heading" value={position?.heading != null
              ? `${position.heading.toFixed(0)}° (${position.headingSource})`
              : 'unavailable — not moving'} />
            {geoError && <p className="mt-2 text-[11px] text-amber-300">{geoError}</p>}
            {accuracy != null && accuracy > 40 && (
              <p className="mt-2 text-[11px] leading-relaxed text-gray-400">
                <AlertTriangle className="mr-1 inline h-3 w-3 text-amber-400" />
                A fix this coarse means the device has no satellite lock and is using WiFi
                or IP positioning — normal indoors. The real value is shown and stored;
                association widens its gate accordingly.
              </p>
            )}
          </div>

          <div className="rounded-xl border border-cyan-400/20 bg-cyan-500/[0.04] p-4">
            <div className="mb-2 flex items-center gap-2">
              <Camera className="h-4 w-4 text-cyan-300" />
              <span className="text-sm font-semibold text-gray-200">Record a new observation</span>
            </div>
            <p className="mb-3 text-xs text-gray-400">
              Recording goes through Live Webcam's own camera and detector — the same
              pipeline this panel would otherwise be duplicating. Opening it here turns
              Path Memory on for you automatically.
            </p>
            <Link to="/webcam?memory=1"
              className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-500 px-4 py-2 text-sm font-semibold text-white hover:opacity-90">
              Open Live Webcam with Path Memory on
              <ArrowRight className="h-4 w-4" />
            </Link>
          </div>

          <button onClick={runVerification} disabled={busy || !position}
            className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-500 to-fuchsia-500 px-4 py-2 text-sm font-semibold text-white disabled:opacity-40">
            {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Search className="h-4 w-4" />}
            Query this location
          </button>
          {error && <p className="text-xs text-rose-300">{error}</p>}
          <p className="text-[11px] text-gray-500">
            Record an observation once on Live Webcam, then query this location — it
            should report a record you just created, not an empty result.
          </p>
        </div>

        {/* ---- right: retrieval result ---- */}
        <div className="space-y-4">
          <div className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
            <p className="mb-2 text-sm font-semibold text-gray-200">Retrieval at this location</p>
            {!verify ? (
              <p className="text-xs text-gray-500">No query yet — press "Query this location".</p>
            ) : (
              <>
                <Row label="Hazards within 250 m" value={verify.nearby} />
                <Row label="Relevant to current heading" value={verify.relevant} />
                <Row label="Rejected"
                  value={Object.keys(verify.rejected).length
                    ? Object.entries(verify.rejected).map(([k, v]) => `${k}:${v}`).join(', ')
                    : 'none'} mono />
                <Row label="Result"
                  value={verify.hazards.length > 0 ? 'MATCHED — records retrieved' : 'NOT MATCHED — none stored here'}
                  tone={verify.hazards.length > 0 ? 'text-emerald-300' : 'text-amber-300'} />
                {verify.hazards.length > 0 && (
                  <ul className="mt-2 max-h-40 space-y-1 overflow-y-auto">
                    {verify.hazards.slice(0, 6).map((h) => (
                      <li key={h.id} className="flex justify-between gap-2 text-[11px] text-gray-400">
                        <span className="truncate">{h.label} · {h.status}</span>
                        <span className="shrink-0 text-gray-500">{h.observations} obs · {h.distance_m ?? '—'} m</span>
                      </li>
                    ))}
                  </ul>
                )}
              </>
            )}
          </div>
          {verify?.hazards?.length > 0 ? (
            <div className="flex items-center gap-2 rounded-xl border border-emerald-400/25 bg-emerald-500/[0.06] p-3 text-xs text-emerald-200">
              <CheckCircle2 className="h-4 w-4 shrink-0" />
              Memory is returning real records for this position.
            </div>
          ) : verify ? (
            <div className="flex items-center gap-2 rounded-xl border border-amber-400/25 bg-amber-500/[0.06] p-3 text-xs text-amber-200">
              <XCircle className="h-4 w-4 shrink-0" />
              Nothing stored here yet — record an observation on Live Webcam first.
            </div>
          ) : null}
        </div>
      </div>
    </div>
  )
}
