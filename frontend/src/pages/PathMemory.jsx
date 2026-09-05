import { useCallback, useEffect, useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Brain, MapPin, Activity, AlertTriangle, Clock, CheckCircle2, XCircle,
  Search, RefreshCw, Download, Trash2, Crosshair, Info, Database, Layers,
} from 'lucide-react'
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  BarChart, Bar, Cell,
} from 'recharts'
import HazardMap from '../components/HazardMap'
import MemoryVerification from '../components/MemoryVerification'
import useGeolocation from '../hooks/useGeolocation'
import {
  fetchHazards, fetchHazardDetail, fetchMemoryStats, fetchMemoryConfig,
  confirmHazard, dismissHazard, deleteHazard, exportUrl, runMaintenance,
} from '../api/memoryApi'

const STATUS_META = {
  active: { label: 'Active', cls: 'text-rose-300 bg-rose-500/15 border-rose-500/30' },
  aging: { label: 'Aging', cls: 'text-amber-300 bg-amber-500/15 border-amber-500/30' },
  provisional: { label: 'Provisional', cls: 'text-sky-300 bg-sky-500/15 border-sky-500/30' },
  expired: { label: 'Expired', cls: 'text-slate-400 bg-slate-500/15 border-slate-500/30' },
}

const SEVERITY_META = {
  high: 'text-rose-300',
  medium: 'text-amber-300',
  low: 'text-emerald-300',
}

function StatCard({ icon: Icon, label, value, sub, tone = 'from-blue-500 to-cyan-400' }) {
  return (
    <div className="card p-5 border border-gray-700 hover:border-cyan-500/40 transition-colors">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <p className="text-gray-400 text-xs font-medium uppercase tracking-wide">{label}</p>
          <h3 className={`text-3xl font-bold mt-1.5 bg-gradient-to-r ${tone} bg-clip-text text-transparent`}>
            {value}
          </h3>
          {sub && <p className="text-[11px] text-gray-500 mt-1">{sub}</p>}
        </div>
        <div className={`p-2.5 bg-gradient-to-br ${tone} rounded-lg shrink-0`}>
          <Icon className="w-5 h-5 text-white" />
        </div>
      </div>
    </div>
  )
}

function relativeTime(iso) {
  if (!iso) return '—'
  const then = new Date(iso).getTime()
  if (Number.isNaN(then)) return '—'
  const secs = Math.max(0, (Date.now() - then) / 1000)
  if (secs < 90) return `${Math.round(secs)}s ago`
  if (secs < 5400) return `${Math.round(secs / 60)} min ago`
  if (secs < 172800) return `${Math.round(secs / 3600)} h ago`
  return `${Math.round(secs / 86400)} d ago`
}

export default function PathMemory() {
  const [hazards, setHazards] = useState([])
  const [stats, setStats] = useState(null)
  const [config, setConfig] = useState(null)
  const [detail, setDetail] = useState(null)
  const [selectedId, setSelectedId] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  const [statusFilter, setStatusFilter] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [search, setSearch] = useState('')
  const [order, setOrder] = useState('last_seen')
  const [nearMe, setNearMe] = useState(false)
  const [showMethods, setShowMethods] = useState(false)
  const [showVerify, setShowVerify] = useState(false)

  const { position, error: geoError } = useGeolocation({ enabled: nearMe })

  const load = useCallback(async () => {
    setError('')
    try {
      const params = {
        status: statusFilter || undefined,
        hazard_type: typeFilter || undefined,
        q: search || undefined,
        order,
        limit: 500,
      }
      if (nearMe && position) {
        params.lat = position.lat
        params.lon = position.lon
        params.radius = 500
      }
      const [h, s] = await Promise.all([fetchHazards(params), fetchMemoryStats()])
      setHazards(h.hazards || [])
      setStats(s)
    } catch (e) {
      setError(e.message || 'Could not reach Path Memory.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, typeFilter, search, order, nearMe, position])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    fetchMemoryConfig().then(setConfig).catch(() => setConfig(null))
  }, [])

  useEffect(() => {
    if (!selectedId) { setDetail(null); return }
    let cancelled = false
    fetchHazardDetail(selectedId)
      .then((d) => { if (!cancelled) setDetail(d) })
      .catch(() => { if (!cancelled) setDetail(null) })
    return () => { cancelled = true }
  }, [selectedId])

  const act = async (fn, id) => {
    setBusy(true)
    try {
      await fn(id)
      await load()
      if (selectedId === id) {
        try { setDetail(await fetchHazardDetail(id)) } catch (e) { setDetail(null) }
      }
    } catch (e) {
      setError(e.message || 'Action failed.')
    } finally {
      setBusy(false)
    }
  }

  const onDelete = async (id) => {
    setBusy(true)
    try {
      await deleteHazard(id)
      setSelectedId(null)
      setDetail(null)
      await load()
    } catch (e) {
      setError(e.message || 'Delete failed.')
    } finally {
      setBusy(false)
    }
  }

  const typeOptions = useMemo(() => {
    const fromStats = (stats?.by_type || []).map((t) => ({
      value: t.hazard_type, label: `${t.label} (${t.count})`,
    }))
    return fromStats
  }, [stats])

  const typeChart = useMemo(
    () => (stats?.by_type || []).slice(0, 8).map((t) => ({
      name: t.label, count: t.count,
    })),
    [stats]
  )

  const isEmpty = !loading && hazards.length === 0 && (stats?.total_hazards || 0) === 0

  return (
    <div className="pt-16 min-h-screen">
      <div className="max-w-7xl mx-auto px-4 py-10">
        {/* Header */}
        <motion.div
          className="text-center mb-8"
          initial={{ opacity: 0, y: -16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.5 }}
        >
          <div className="inline-flex items-center gap-2 mb-3 px-3 py-1 rounded-full border border-cyan-400/25 bg-cyan-500/10">
            <Brain className="w-4 h-4 text-cyan-300" />
            <span className="text-xs font-semibold text-cyan-200 tracking-wide uppercase">
              Persistent spatial memory
            </span>
          </div>
          <h1 className="mb-3">Path Memory</h1>
          <p className="text-gray-300 max-w-3xl mx-auto">
            Hazards PathSense has detected, located and remembered — and how much it still
            believes each one is there. A remembered hazard is known before the camera can
            see it, so a warning can be spoken while the audio channel is still free.
          </p>
        </motion.div>

        {error && (
          <div className="mb-6 rounded-lg border border-red-400/30 bg-red-500/10 px-4 py-3 text-red-200 text-sm">
            {error}
          </div>
        )}
        {geoError && nearMe && (
          <div className="mb-6 rounded-lg border border-amber-400/30 bg-amber-500/10 px-4 py-3 text-amber-200 text-sm">
            {geoError}
          </div>
        )}

        {/* Statistics */}
        <div className="grid grid-cols-2 lg:grid-cols-4 xl:grid-cols-6 gap-4 mb-6">
          <StatCard icon={Database} label="Remembered" value={stats?.total_hazards ?? '—'}
            sub={`${stats?.observations_total ?? 0} observations`} tone="from-blue-500 to-cyan-400" />
          <StatCard icon={Activity} label="Active" value={stats?.active ?? '—'}
            sub="confirmed and believed" tone="from-rose-500 to-red-400" />
          <StatCard icon={Clock} label="Aging" value={stats?.aging ?? '—'}
            sub="belief decaying" tone="from-amber-500 to-orange-400" />
          <StatCard icon={XCircle} label="Expired" value={stats?.expired ?? '—'}
            sub="evidence says gone" tone="from-slate-500 to-slate-400" />
          <StatCard icon={AlertTriangle} label="High severity" value={stats?.high_severity ?? '—'}
            sub="severity ≥ 0.70" tone="from-fuchsia-500 to-pink-400" />
          <StatCard icon={CheckCircle2} label="Recently confirmed" value={stats?.recently_confirmed ?? '—'}
            sub="last 7 days" tone="from-emerald-500 to-green-400" />
        </div>

        {/* Secondary metrics */}
        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
            <div className="card p-3 border border-gray-700">
              <p className="text-[11px] uppercase tracking-wide text-gray-500">Observations per hazard</p>
              <p className="text-lg font-semibold text-cyan-300">{stats.observations_per_hazard_ratio}</p>
              <p className="text-[10px] text-gray-500">raw sightings absorbed per record</p>
            </div>
            <div className="card p-3 border border-gray-700">
              <p className="text-[11px] uppercase tracking-wide text-gray-500">Multi-visit hazards</p>
              <p className="text-lg font-semibold text-violet-300">{stats.multi_visit_hazards}</p>
              <p className="text-[10px] text-gray-500">re-identified on a later walk</p>
            </div>
            <div className="card p-3 border border-gray-700">
              <p className="text-[11px] uppercase tracking-wide text-gray-500">Static / recurrent</p>
              <p className="text-lg font-semibold text-amber-300">
                {stats.static_hazards} / {stats.recurrent_hazards}
              </p>
              <p className="text-[10px] text-gray-500">individual vs place-level</p>
            </div>
            <div className="card p-3 border border-gray-700">
              <p className="text-[11px] uppercase tracking-wide text-gray-500">Memory size</p>
              <p className="text-lg font-semibold text-emerald-300">
                {((stats.db_size_bytes || 0) / 1024).toFixed(1)} KB
              </p>
              <p className="text-[10px] text-gray-500">no frames or video stored</p>
            </div>
          </div>
        )}

        {/* Controls */}
        <div className="card p-4 border border-gray-700 mb-6">
          <div className="flex flex-wrap items-center gap-3">
            <div className="relative flex-1 min-w-[200px]">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search by type, id or map cell…"
                className="w-full rounded-lg bg-slate-900/70 border border-gray-700 pl-9 pr-3 py-2 text-sm text-gray-200 focus:border-cyan-500/60 focus:outline-none"
              />
            </div>
            <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}
              className="rounded-lg bg-slate-900/70 border border-gray-700 px-3 py-2 text-sm text-gray-200">
              <option value="">All statuses</option>
              <option value="active">Active</option>
              <option value="aging">Aging</option>
              <option value="provisional">Provisional</option>
              <option value="expired">Expired</option>
            </select>
            <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}
              className="rounded-lg bg-slate-900/70 border border-gray-700 px-3 py-2 text-sm text-gray-200">
              <option value="">All types</option>
              {typeOptions.map((t) => (
                <option key={t.value} value={t.value}>{t.label}</option>
              ))}
            </select>
            <select value={order} onChange={(e) => setOrder(e.target.value)}
              className="rounded-lg bg-slate-900/70 border border-gray-700 px-3 py-2 text-sm text-gray-200">
              <option value="last_seen">Newest first</option>
              <option value="first_seen">First discovered</option>
              <option value="observations">Most observed</option>
              <option value="severity">Most severe</option>
              <option value="confidence">Most confident</option>
            </select>
            <button
              onClick={() => setNearMe((v) => !v)}
              className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                nearMe ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-500/40'
                       : 'bg-slate-900/70 text-gray-300 border border-gray-700 hover:border-cyan-500/40'
              }`}
            >
              <Crosshair className="w-4 h-4" />
              {nearMe ? 'Near me: on' : 'Near me'}
            </button>
            <button onClick={load} disabled={busy}
              className="inline-flex items-center gap-2 rounded-lg bg-slate-900/70 border border-gray-700 px-3 py-2 text-sm text-gray-300 hover:border-cyan-500/40 disabled:opacity-50">
              <RefreshCw className={`w-4 h-4 ${busy ? 'animate-spin' : ''}`} />
              Refresh
            </button>
            <a href={exportUrl({ fmt: 'csv' })}
              className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-cyan-500 to-blue-500 px-3 py-2 text-sm font-semibold text-white hover:opacity-90">
              <Download className="w-4 h-4" />
              Export CSV
            </a>
          </div>
        </div>

        {/* What the statuses mean. Shown always, because the words are the
            technically meaningful ones and a reader should not have to guess. */}
        <div className="card p-4 border border-gray-700 mb-6">
          <p className="text-xs uppercase tracking-wide text-gray-500 mb-3">
            How a remembered hazard is classified
          </p>
          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            {[
              {
                title: 'NEW / PROVISIONAL',
                box: 'border-sky-500/25 bg-sky-500/5',
                text: 'text-sky-300',
                body: 'Seen on one visit only. Stored, but never announced — a single detection is not enough to interrupt someone.',
              },
              {
                title: 'ACTIVE (confirmed)',
                box: 'border-rose-500/25 bg-rose-500/5',
                text: 'text-rose-300',
                body: 'Seen on two or more separate visits and still believed present. These are the hazards that produce warnings.',
              },
              {
                title: 'AGING',
                box: 'border-amber-500/25 bg-amber-500/5',
                text: 'text-amber-300',
                body: 'Previously confirmed, but not re-observed recently. Belief is decaying towards "unknown" on a half-life set by the hazard type.',
              },
              {
                title: 'EXPIRED',
                box: 'border-slate-500/25 bg-slate-500/5',
                text: 'text-slate-300',
                body: 'Evidence no longer supports it — either it decayed away, or the system passed the spot and did not see it. Kept for history, never announced.',
              },
            ].map((s) => (
              <div key={s.title} className={`rounded-lg border p-3 ${s.box}`}>
                <p className={`font-semibold mb-1 ${s.text}`}>{s.title}</p>
                <p className="text-gray-400 leading-relaxed">{s.body}</p>
              </div>
            ))}
          </div>
          <p className="text-[11px] text-gray-500 mt-3">
            Confidence is a probability that the hazard is still physically
            present, held internally in log-odds. It rises on re-observation,
            falls when the system passes the spot and sees nothing, and decays
            with time towards 50 % — which means "unknown", not "gone".
          </p>
        </div>

        {/* Verification panel: the demonstrable, real-pipeline workflow. */}
        <div className="mb-6">
          <button onClick={() => setShowVerify((v) => !v)}
            className="w-full flex items-center justify-between gap-3 rounded-xl border border-violet-500/30 bg-violet-500/5 px-5 py-3 hover:bg-violet-500/10 transition">
            <span className="flex items-center gap-2 text-sm font-semibold text-violet-200">
              <Crosshair className="w-4 h-4" />
              {showVerify ? 'Hide' : 'Open'} Path Memory live verification
            </span>
            <span className="text-[11px] text-gray-400">
              Prove the pipeline works from where you are sitting — real GPS, real camera, real database
            </span>
          </button>
          {showVerify && (
            <div className="mt-4">
              <MemoryVerification onChanged={load} />
            </div>
          )}
        </div>

        {isEmpty ? (
          <motion.div className="card p-12 text-center border border-gray-700"
            initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }}>
            <MapPin className="w-14 h-14 mx-auto text-gray-600 mb-4" />
            <h3 className="text-xl font-semibold text-gray-300 mb-2">No hazards recorded yet</h3>
            <p className="text-gray-400 max-w-xl mx-auto text-sm mb-5">
              This is a real empty database, not a loading state. Path Memory
              shows nothing until something real has been detected at a real
              location — no sample markers are ever inserted.
            </p>
            <div className="max-w-xl mx-auto text-left text-sm text-gray-300 space-y-2 mb-5">
              <p className="font-semibold text-gray-200">Two ways to create the first real observation:</p>
              <p>
                <span className="text-violet-300 font-semibold">1. Right here.</span>{' '}
                Open the verification panel above, allow location and camera, show a
                hazard to the camera and press <em>Record observation</em>.
              </p>
              <p>
                <span className="text-cyan-300 font-semibold">2. On a walk.</span>{' '}
                Open <span className="text-cyan-300">Live Webcam</span>, enable
                Path Memory, and walk past a hazard with location on.
              </p>
            </div>
            <button onClick={() => setShowVerify(true)}
              className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-2.5 text-sm font-semibold text-white">
              <Crosshair className="w-4 h-4" />
              Open verification panel
            </button>
          </motion.div>
        ) : (
          <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
            {/* Map + charts */}
            <div className="xl:col-span-2 space-y-6">
              <div className="card p-4 border border-gray-700">
                <h2 className="text-lg font-semibold mb-3 flex items-center gap-2">
                  <MapPin className="w-5 h-5 text-cyan-400" />
                  Hazard map
                  <span className="text-xs font-normal text-gray-500">
                    ({hazards.length} shown)
                  </span>
                </h2>
                <HazardMap
                  hazards={hazards}
                  userPosition={nearMe ? position : null}
                  selectedId={selectedId}
                  onSelect={setSelectedId}
                  height={440}
                />
              </div>

              {typeChart.length > 0 && (
                <div className="card p-5 border border-gray-700">
                  <h2 className="text-base font-semibold mb-4 flex items-center gap-2">
                    <Layers className="w-4 h-4 text-cyan-400" />
                    Most frequently remembered hazard types
                  </h2>
                  <div className="h-[200px] w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={typeChart} margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
                        <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="name" tick={{ fill: '#94a3b8', fontSize: 11 }}
                          tickLine={false} axisLine={false} interval={0} angle={-12} textAnchor="end" height={50} />
                        <YAxis tick={{ fill: '#94a3b8', fontSize: 11 }} tickLine={false} axisLine={false} width={32} allowDecimals={false} />
                        <Tooltip cursor={{ fill: 'rgba(30,41,59,0.3)' }}
                          contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 10, color: '#e2e8f0' }} />
                        <Bar dataKey="count" radius={[6, 6, 0, 0]}>
                          {typeChart.map((e, i) => (
                            <Cell key={e.name} fill={['#22d3ee', '#818cf8', '#f472b6', '#fbbf24', '#34d399', '#f87171', '#a78bfa', '#38bdf8'][i % 8]} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              )}
            </div>

            {/* List + detail */}
            <div className="space-y-6">
              <div className="card border border-gray-700 overflow-hidden">
                <div className="px-4 py-3 border-b border-gray-700 flex items-center justify-between">
                  <h2 className="text-base font-semibold">Hazard history</h2>
                  <span className="text-xs text-gray-500">{hazards.length}</span>
                </div>
                <div className="max-h-[420px] overflow-y-auto divide-y divide-gray-800">
                  {hazards.length === 0 && (
                    <p className="px-4 py-8 text-center text-sm text-gray-500">
                      No hazards match these filters.
                    </p>
                  )}
                  {hazards.map((h) => {
                    const meta = STATUS_META[h.status] || STATUS_META.provisional
                    return (
                      <button
                        key={h.id}
                        onClick={() => setSelectedId(h.id)}
                        className={`w-full text-left px-4 py-3 transition hover:bg-slate-800/50 ${
                          selectedId === h.id ? 'bg-slate-800/70' : ''
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <span className="font-medium text-sm text-gray-200 truncate">{h.label}</span>
                          <span className={`text-[10px] px-1.5 py-0.5 rounded border shrink-0 ${meta.cls}`}>
                            {meta.label}
                          </span>
                        </div>
                        <div className="flex items-center gap-3 text-[11px] text-gray-500">
                          <span className={SEVERITY_META[h.severity_band]}>{h.severity_band}</span>
                          <span>{h.confidence_pct}% confident</span>
                          <span>{h.observations} obs</span>
                          {h.distance_m !== null && h.distance_m !== undefined && (
                            <span className="text-cyan-400">{h.distance_m} m</span>
                          )}
                        </div>
                        <div className="text-[10px] text-gray-600 mt-0.5">
                          last seen {relativeTime(h.last_seen_iso)} · ±{h.position_uncertainty_m} m
                        </div>
                      </button>
                    )
                  })}
                </div>
              </div>

              {detail && (
                <motion.div className="card border border-cyan-500/25 overflow-hidden"
                  initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                  <div className="px-4 py-3 border-b border-gray-700">
                    <h2 className="text-base font-semibold">{detail.label}</h2>
                    <p className="text-[11px] text-gray-500 font-mono">{detail.id}</p>
                  </div>
                  <div className="p-4 space-y-3">
                    <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-xs">
                      {[
                        ['Status', (STATUS_META[detail.status] || {}).label],
                        ['Confidence', `${detail.confidence_pct}%`],
                        ['Severity', `${detail.severity_band} (${detail.severity})`],
                        ['Observations', detail.observations],
                        ['Distinct visits', detail.visits],
                        ['Confirmations', detail.confirmations],
                        ['Misses', detail.misses],
                        ['Announcements', detail.announcements],
                        ['Position ±', `${detail.position_uncertainty_m} m`],
                        ['Half-life', `${detail.half_life_days} d`],
                        ['Persistence', detail.persistence],
                        ['Source', detail.source],
                      ].map(([k, v]) => (
                        <div key={k}>
                          <dt className="text-gray-500">{k}</dt>
                          <dd className="text-gray-200 font-medium">{v ?? '—'}</dd>
                        </div>
                      ))}
                      <div className="col-span-2">
                        <dt className="text-gray-500">First detected</dt>
                        <dd className="text-gray-200 font-medium">
                          {detail.first_seen_iso || '—'} <span className="text-gray-500">({relativeTime(detail.first_seen_iso)})</span>
                        </dd>
                      </div>
                      <div className="col-span-2">
                        <dt className="text-gray-500">Last detected</dt>
                        <dd className="text-gray-200 font-medium">
                          {detail.last_seen_iso || '—'} <span className="text-gray-500">({relativeTime(detail.last_seen_iso)})</span>
                        </dd>
                      </div>
                    </dl>

                    {detail.timeline && detail.timeline.length > 1 && (
                      <div>
                        <p className="text-[11px] uppercase tracking-wide text-gray-500 mb-2">
                          Belief over time
                        </p>
                        <div className="h-[130px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={detail.timeline.map((p, i) => ({
                              i, confidence: Math.round(p.confidence * 100), kind: p.kind,
                            }))}>
                              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                              <XAxis dataKey="i" tick={{ fill: '#64748b', fontSize: 10 }} tickLine={false} axisLine={false} />
                              <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 10 }} tickLine={false} axisLine={false} width={28} />
                              <Tooltip
                                contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8, color: '#e2e8f0', fontSize: 12 }}
                                formatter={(v, n, p) => [`${v}%`, p?.payload?.kind || 'confidence']}
                                labelFormatter={(l) => `Observation ${Number(l) + 1}`}
                              />
                              <Line type="monotone" dataKey="confidence" stroke="#22d3ee" strokeWidth={2} dot={{ r: 2.5 }} />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-2 pt-1">
                      <button onClick={() => act(confirmHazard, detail.id)} disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-500/15 border border-emerald-500/30 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50">
                        <CheckCircle2 className="w-3.5 h-3.5" /> Still there
                      </button>
                      <button onClick={() => act(dismissHazard, detail.id)} disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-amber-500/15 border border-amber-500/30 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/25 disabled:opacity-50">
                        <XCircle className="w-3.5 h-3.5" /> It is gone
                      </button>
                      <button onClick={() => onDelete(detail.id)} disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-rose-500/15 border border-rose-500/30 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/25 disabled:opacity-50">
                        <Trash2 className="w-3.5 h-3.5" /> Delete
                      </button>
                    </div>
                    <p className="text-[10px] text-gray-500">
                      &ldquo;It is gone&rdquo; records strong negative evidence rather than deleting,
                      so the record can recover if the hazard is seen again.
                    </p>
                  </div>
                </motion.div>
              )}
            </div>
          </div>
        )}

        {/* Methods panel */}
        {config && (
          <div className="mt-8">
            <button onClick={() => setShowMethods((v) => !v)}
              className="inline-flex items-center gap-2 text-sm text-cyan-300 hover:text-cyan-200">
              <Info className="w-4 h-4" />
              {showMethods ? 'Hide' : 'Show'} how Path Memory decides
            </button>
            {showMethods && (
              <motion.div className="card p-5 border border-gray-700 mt-3 text-sm"
                initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }}>
                <div className="grid md:grid-cols-2 gap-6 text-gray-300">
                  <div>
                    <h4 className="font-semibold text-gray-200 mb-2">Deciding it is the same hazard</h4>
                    <p className="text-xs text-gray-400 mb-2">
                      A sighting is matched to a memory by Mahalanobis distance against the
                      combined positional covariance, scored as a likelihood ratio against a
                      new-hazard hypothesis, and assigned by Hungarian matching. Ambiguous
                      matches are refused rather than guessed.
                    </p>
                    <ul className="text-[11px] text-gray-500 space-y-0.5 font-mono">
                      <li>gate χ²(2) = {config.association?.chi2_gate_2dof}</li>
                      <li>margin over runner-up = {config.association?.min_margin_over_runner_up}</li>
                      <li>alignment prior σ = {config.alignment?.offset_prior_sigma_m} m</li>
                    </ul>
                  </div>
                  <div>
                    <h4 className="font-semibold text-gray-200 mb-2">Deciding it is still there</h4>
                    <p className="text-xs text-gray-400 mb-2">
                      Belief is held in log-odds. Seeing a hazard adds evidence; walking past
                      where it should be and not seeing it subtracts evidence; time decays
                      belief towards &ldquo;unknown&rdquo; on a half-life set by hazard type.
                    </p>
                    <ul className="text-[11px] text-gray-500 space-y-0.5 font-mono">
                      <li>active ≥ {config.evidence?.p_active} · aging ≥ {config.evidence?.p_aging}</li>
                      <li>confirm after {config.evidence?.confirm_visits} visits</li>
                      <li>assumed detector recall = {config.evidence?.detector_recall}</li>
                    </ul>
                  </div>
                  <div>
                    <h4 className="font-semibold text-gray-200 mb-2">Deciding it is worth saying</h4>
                    <p className="text-xs text-gray-400 mb-2">
                      A hazard is relevant when it falls inside a walking corridor whose width
                      comes from positional uncertainty, and is reachable within a bounded time.
                      Nearby is not the same as on your path.
                    </p>
                    <ul className="text-[11px] text-gray-500 space-y-0.5 font-mono">
                      <li>corridor = {config.relevance?.body_half_width_m} m + {config.relevance?.sigma_k}σ (max {config.relevance?.max_corridor_m} m)</li>
                      <li>horizon = {config.relevance?.horizon_m} m · TTE ≤ {config.relevance?.max_tte_s} s</li>
                      <li>utterance budget τ = {config.relevance?.default_tau_ms} ms</li>
                    </ul>
                  </div>
                  <div>
                    <h4 className="font-semibold text-gray-200 mb-2">Where it is</h4>
                    <p className="text-xs text-gray-400 mb-2">
                      Range comes from the contact row of the detection box and carries large,
                      explicit uncertainty — this is not depth estimation. The association
                      machinery is built to work with vague positions.
                    </p>
                    <ul className="text-[11px] text-gray-500 space-y-0.5 font-mono">
                      <li>range {config.localisation?.min_range_m}–{config.localisation?.max_range_m} m, σ = {config.localisation?.range_sigma_frac} × range</li>
                      <li>bearing σ = {config.localisation?.bearing_sigma_deg}°, HFOV {config.localisation?.hfov_deg}°</li>
                      <li>min track length = {config.service?.min_track_len_for_memory} frames</li>
                    </ul>
                  </div>
                </div>
                <p className="text-[11px] text-gray-500 mt-4 pt-3 border-t border-gray-800">
                  Privacy: Path Memory stores hazards, not journeys. There is no user
                  identifier and no trajectory table in the database — only hazard positions,
                  their evidence counters, and a capped observation history per hazard.
                </p>
              </motion.div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}
