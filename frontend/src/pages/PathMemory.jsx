import { useCallback, useEffect, useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Brain, MapPin, XCircle, BadgeCheck,
  Search, RotateCw, Download, Trash2, Crosshair, Info,
  HelpCircle, Play, X, Camera, Repeat, Eye, FlaskConical,
} from 'lucide-react'
import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
} from 'recharts'
import ScrollReveal from '../components/ScrollReveal'
import HazardMap from '../components/HazardMap'
import MemoryVerification from '../components/MemoryVerification'
import useGeolocation from '../hooks/useGeolocation'
import {
  fetchHazards, fetchHazardDetail, fetchMemoryStats, fetchMemoryConfig,
  confirmHazard, dismissHazard, deleteHazard, exportUrl, runMaintenance,
  fetchMemoryEvents, fetchProofInfo, mediaUrl } from '../api/memoryApi'
import AmbientBackdrop from '../components/AmbientBackdrop'
import AccentLine, { SectionRule } from '../components/ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'

/**
 * Path Memory: the persistent, located hazard database.
 *
 * Deliberately styled and iconed apart from Vision Insights -- that page is
 * about *this session's* frame-by-frame detection performance; this one is
 * about hazards remembered *across* sessions, at real coordinates, decaying
 * on a schedule. They answer different questions and should not look like
 * the same page with different numbers.
 *
 * Every status label a stat card shows has its plain-English meaning printed
 * directly under it, and the fuller definition sits in the glossary strip
 * immediately below the cards rather than behind an extra click -- a reader
 * who has never seen the page should not have to guess what "aging" means.
 */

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

const GLOSSARY = [
  {
    stat: 'Remembered', title: 'Remembered', accent: 'from-amber-400 to-orange-500',
    body: 'Every hazard currently in the database, in any status below. Not a count of detections -- one hazard seen fifty times is still one record.',
  },
  {
    stat: 'Active', title: 'Active (confirmed)', accent: 'from-rose-400 to-red-500',
    body: 'Seen on two or more separate visits and still believed present. These are the only hazards that produce a spoken warning.',
  },
  {
    stat: 'Aging', title: 'Aging', accent: 'from-amber-400 to-yellow-500',
    body: 'Confirmed before, but not re-observed recently. Belief is decaying toward "unknown" on a half-life set by the hazard type -- a pothole ages slower than a parked car.',
  },
  {
    stat: 'Expired', title: 'Expired', accent: 'from-slate-400 to-slate-500',
    body: 'Evidence no longer supports it -- decayed away, or the system passed the spot and saw nothing. Kept for history, never announced again.',
  },
  {
    stat: 'High severity', title: 'High severity', accent: 'from-fuchsia-400 to-pink-500',
    body: 'Severity ≥ 0.70 on the hazard-type scale (a pothole and a moving vehicle are not equally dangerous even at identical confidence). Independent of status.',
  },
  {
    stat: 'Recently confirmed', title: 'Recently confirmed', accent: 'from-emerald-400 to-green-500',
    body: 'Re-observed and confirmed present within the last 7 days -- the hazards with the freshest real-world evidence behind them.',
  },
]

/**
 * The database's status breakdown as a live radial gauge instead of a row
 * of stat boxes -- Vision Insights already owns that pattern (session
 * counters in a card grid) and Civic Connect used to share it too, so all
 * three read as one page with different labels. This is deliberately a
 * different shape: one ring, four proportional arcs (active / aging /
 * provisional / expired, out of the real total at its centre), with high
 * severity and recently-confirmed as their own live-pulsing badges rather
 * than two more boxes in the same grid.
 *
 * The ring's arithmetic is exactly the status breakdown `stats` already
 * carries -- nothing is invented to make the visual work, and a hazard
 * with zero records draws an empty ring rather than a fabricated one.
 */
function LiveMemoryGauge({ stats }) {
  const total = stats?.total_hazards || 0
  const segments = [
    { key: 'active', label: 'Active', value: stats?.active || 0, color: '#fb7185' },
    { key: 'aging', label: 'Aging', value: stats?.aging || 0, color: '#fbbf24' },
    { key: 'provisional', label: 'Provisional', value: stats?.provisional || 0, color: '#38bdf8' },
    { key: 'expired', label: 'Expired', value: stats?.expired || 0, color: '#64748b' },
  ]

  const R = 78
  const CIRC = 2 * Math.PI * R
  const GAP = total > 0 ? 3 : 0 // px of breathing room between arcs, in the same stroke units as CIRC
  let cursor = 0
  const arcs = segments.map((s) => {
    const frac = total > 0 ? s.value / total : 0
    const length = Math.max(0, frac * CIRC - GAP)
    const arc = { ...s, offset: -cursor, length }
    cursor += frac * CIRC
    return arc
  })

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-[auto_1fr] lg:items-center">
      {/* Ring */}
      <div className="relative mx-auto h-[220px] w-[220px] shrink-0">
        <svg viewBox="0 0 200 200" className="h-full w-full -rotate-90">
          <circle cx="100" cy="100" r={R} fill="none" stroke="rgba(255,255,255,0.06)" strokeWidth="14" />
          {arcs.map((a) => (
            <motion.circle
              key={a.key}
              cx="100" cy="100" r={R} fill="none" stroke={a.color} strokeWidth="14"
              strokeLinecap="round"
              strokeDasharray={`${a.length} ${CIRC - a.length}`}
              initial={{ strokeDashoffset: 0 }}
              animate={{ strokeDashoffset: a.offset }}
              transition={{ duration: 1, ease: 'easeOut' }}
              style={{ filter: a.value > 0 ? `drop-shadow(0 0 5px ${a.color}90)` : 'none' }}
            />
          ))}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center">
          <span className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.14em] text-amber-300/80">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-amber-400 opacity-75" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-amber-400" />
            </span>
            Live
          </span>
          <span className="mt-1 text-4xl font-bold text-gray-50">{total}</span>
          <span className="text-[11px] text-gray-500">remembered</span>
        </div>
      </div>

      {/* Legend + the two live badges */}
      <div className="space-y-4">
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
          {segments.map((s) => (
            <div key={s.key} className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2.5">
              <div className="flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full" style={{ background: s.color }} />
                <span className="text-[10px] uppercase tracking-wide text-gray-500">{s.label}</span>
              </div>
              <p className="mt-1 text-xl font-bold text-gray-100">{s.value}</p>
            </div>
          ))}
        </div>
        <div className="flex flex-wrap gap-3">
          <div className="flex items-center gap-2.5 rounded-xl border border-fuchsia-400/25 bg-fuchsia-500/[0.06] px-4 py-2.5">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-fuchsia-400 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-fuchsia-400" />
            </span>
            <span className="text-2xl font-bold text-fuchsia-300">{stats?.high_severity ?? '—'}</span>
            <span className="text-[11px] leading-tight text-gray-400">high<br />severity</span>
          </div>
          <div className="flex items-center gap-2.5 rounded-xl border border-emerald-400/25 bg-emerald-500/[0.06] px-4 py-2.5">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
            </span>
            <span className="text-2xl font-bold text-emerald-300">{stats?.recently_confirmed ?? '—'}</span>
            <span className="text-[11px] leading-tight text-gray-400">confirmed<br />last 7 days</span>
          </div>
          <div className="flex items-center gap-2 rounded-xl border border-white/[0.06] bg-white/[0.02] px-4 py-2.5 text-[11px] text-gray-500">
            {stats?.observations_total ?? 0} observations absorbed in total
          </div>
        </div>
      </div>
    </div>
  )
}

/**
 * The five steps of the mechanism, and the two things people most often
 * conflate: what the camera sees now, and what the route has taught the
 * system. This sits near the top because a reader who does not have this
 * cannot interpret any number further down the page.
 */
const STEPS = [
  { key: 'DETECT', icon: Camera, tone: 'text-sky-300 border-sky-400/30 bg-sky-500/10',
    body: 'The camera detects a possible road hazard in the current frame.' },
  { key: 'REMEMBER', icon: MapPin, tone: 'text-violet-300 border-violet-400/30 bg-violet-500/10',
    body: 'A stable detection is associated with a location on the route and stored as a provisional record.' },
  { key: 'REVISIT', icon: Repeat, tone: 'text-amber-300 border-amber-400/30 bg-amber-500/10',
    body: 'It must be observed again on an independent traversal — not just in more frames of the same walk.' },
  { key: 'CONFIRM', icon: BadgeCheck, tone: 'text-emerald-300 border-emerald-400/30 bg-emerald-500/10',
    body: 'Repeated evidence raises confidence and can promote the record from provisional to active.' },
  { key: 'ANTICIPATE', icon: Brain, tone: 'text-rose-300 border-rose-400/30 bg-rose-500/10',
    body: 'A confirmed persistent hazard can be announced from memory even when the current view does not detect it.' },
]

function HowItWorks({ config }) {
  const gap = config?.evidence?.revisit_gap_s
  const visits = config?.evidence?.confirm_visits
  return (
    <GlassCard className="mb-6 p-6" accent="from-amber-400 to-orange-500">
      <div className="mb-1 flex items-center gap-2">
        <Info className="h-4 w-4 text-amber-300" />
        <h2 className="text-base font-semibold text-gray-100">How Path Memory works</h2>
      </div>
      <p className="mb-5 text-[12.5px] leading-relaxed text-gray-400">
        Conventional obstacle detection reacts to whatever the camera sees at this instant.
        Path Memory adds a second knowledge source: hazards learned from repeated traversals
        of the same route, so a warning can be prepared before the camera can see the hazard.
      </p>

      <div className="mb-5 grid gap-2.5 lg:grid-cols-5">
        {STEPS.map((s, i) => {
          const Icon = s.icon
          return (
            <div key={s.key} className="relative rounded-xl border border-white/[0.06] bg-white/[0.02] p-3.5">
              <div className={`mb-2 inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 ${s.tone}`}>
                <Icon className="h-3.5 w-3.5" />
                <span className="text-[11px] font-bold tracking-wide">{s.key}</span>
              </div>
              <p className="text-[11.5px] leading-relaxed text-gray-400">{s.body}</p>
              {i < STEPS.length - 1 && (
                <span className="pointer-events-none absolute -right-[7px] top-1/2 hidden -translate-y-1/2 text-gray-600 lg:block">→</span>
              )}
            </div>
          )
        })}
      </div>

      <div className="mb-4 grid gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-orange-400/20 bg-orange-500/[0.06] p-3.5">
          <div className="mb-1 flex items-center gap-2">
            <Eye className="h-3.5 w-3.5 text-orange-300" />
            <p className="text-[12px] font-bold text-orange-200">LIVE VISION</p>
          </div>
          <p className="text-[11.5px] leading-relaxed text-gray-400">
            What the camera sees right now. Immediate, and limited to what is
            currently visible and detectable.
          </p>
        </div>
        <div className="rounded-xl border border-cyan-400/20 bg-cyan-500/[0.06] p-3.5">
          <div className="mb-1 flex items-center gap-2">
            <Brain className="h-3.5 w-3.5 text-cyan-300" />
            <p className="text-[12px] font-bold text-cyan-200">PATH MEMORY</p>
          </div>
          <p className="text-[11.5px] leading-relaxed text-gray-400">
            Persistent hazard knowledge earned from repeated observations of the
            same place across separate visits.
          </p>
        </div>
      </div>

      <p className="mb-5 rounded-xl border border-white/[0.07] bg-white/[0.03] px-4 py-3 text-[13px] font-medium leading-relaxed text-gray-200">
        Live warnings come from the camera; anticipatory warnings come only from
        hazards that earned persistent memory across visits.
      </p>

      <div className="grid gap-3 md:grid-cols-2">
        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3.5">
          <p className="mb-1.5 text-[12px] font-bold text-emerald-300">Persistent road hazards</p>
          <p className="mb-2 text-[11.5px] text-gray-400">potholes · debris · barriers</p>
          <p className="text-[11.5px] leading-relaxed text-gray-500">
            Fixed to the road surface, so they can become route memory after
            repeated independent observations.
          </p>
        </div>
        <div className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3.5">
          <p className="mb-1.5 text-[12px] font-bold text-rose-300">Transient / recurrent obstacles</p>
          <p className="mb-2 text-[11.5px] text-gray-400">people · animals · vehicles · bicycles</p>
          <p className="text-[11.5px] leading-relaxed text-gray-500">
            They move, so memory records them as a property of the <em>place</em>
            rather than an object waiting there. They are announced as a rate —
            &ldquo;large vehicles often here&rdquo; — never as presence.
          </p>
        </div>
      </div>

      {gap != null && visits != null && (
        <p className="mt-4 border-t border-white/[0.06] pt-3 font-mono text-[11px] text-gray-500">
          Read live from the running system: a new visit requires observations more than{' '}
          <span className="text-amber-300">{gap} s</span> apart, and promotion requires{' '}
          <span className="text-amber-300">{visits}</span> independent visits.
        </p>
      )}
    </GlassCard>
  )
}

/**
 * Where the coordinates on this page came from. The map draws real OpenStreetMap
 * tiles, so without this a scripted demo coordinate looks exactly like a
 * field-collected one. Derived from the `source` column of the loaded records,
 * never asserted.
 */
function useProvenance(hazards) {
  return useMemo(() => {
    const sources = [...new Set((hazards || []).map((h) => h.source).filter(Boolean))]
    if (sources.length === 0) return null
    const controlled = sources.every((s) => s === 'stationary_test' || s === 'verification')
    return { sources, controlled }
  }, [hazards])
}

function ProvenanceBadge({ provenance, className = '' }) {
  if (!provenance) return null
  const { sources, controlled } = provenance
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wide ${
        controlled
          ? 'border-violet-400/30 bg-violet-500/10 text-violet-200'
          : 'border-emerald-400/30 bg-emerald-500/10 text-emerald-200'
      } ${className}`}
      title={`source = ${sources.join(', ')}`}
    >
      <FlaskConical className="h-3 w-3" />
      {controlled ? 'Controlled demo' : `source: ${sources.join(', ')}`}
    </span>
  )
}

/** Full-screen player for the recorded proof. Native controls, so seeking,
 *  volume and fullscreen all come from the browser rather than being faked. */
function ProofVideoModal({ proof, onClose }) {
  useEffect(() => {
    const onKey = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [onClose])

  const url = mediaUrl(proof.narrated_url || proof.silent_url)
  return (
    <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/85 p-4 backdrop-blur-sm"
      onClick={onClose}>
      <div className="w-full max-w-5xl" onClick={(e) => e.stopPropagation()}>
        <div className="mb-2 flex items-center justify-between gap-3">
          <div>
            <h3 className="text-base font-semibold text-white">Path Memory — recorded proof</h3>
            <p className="text-[11.5px] text-gray-400">
              Controlled indoor replay of the real pipeline · not field validation
            </p>
          </div>
          <button onClick={onClose}
            className="rounded-lg border border-white/15 bg-white/5 p-2 text-gray-300 hover:bg-white/10"
            aria-label="Close">
            <X className="h-4 w-4" />
          </button>
        </div>
        <video
          src={url}
          controls
          autoPlay
          playsInline
          controlsList="nodownload"
          className="w-full rounded-xl border border-white/10 bg-black shadow-2xl"
        >
          Your browser cannot play this video.{' '}
          <a href={url} className="underline">Open it directly</a>.
        </video>
        {proof.narrated_url && proof.silent_url && (
          <p className="mt-2 text-right text-[11px] text-gray-500">
            <a href={mediaUrl(proof.silent_url)} target="_blank" rel="noreferrer"
              className="underline underline-offset-2 hover:text-gray-300">
              silent version
            </a>
          </p>
        )}
      </div>
    </div>
  )
}

function ProofVideoCard({ proof, onOpen }) {
  if (!proof?.available) return null
  const e = proof.evidence || {}
  const mins = proof.duration_s ? Math.round(proof.duration_s / 60) : null
  return (
    <GlassCard className="mb-6 p-5" accent="from-violet-400 to-fuchsia-500">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-[260px] flex-1">
          <div className="mb-1 flex items-center gap-2">
            <Play className="h-4 w-4 text-violet-300" />
            <h2 className="text-base font-semibold text-gray-100">Watch the Path Memory proof</h2>
          </div>
          <p className="text-[12px] leading-relaxed text-gray-400">
            A narrated recording of the full mechanism running against the real
            detector, the real backend and the real database — clean start, first
            traversal, a genuine revisit interval, promotion, anticipatory
            retrieval and transient rejection.
          </p>
          {e.gap_seconds != null && (
            <p className="mt-2 font-mono text-[11px] text-gray-500">
              hazard {String(e.hazard_id).slice(0, 12)} · gap {Math.round(e.gap_seconds)} s ≥{' '}
              {e.revisit_gap_s} s · visits {e.visits} · {e.status} · {e.confidence_pct}%
            </p>
          )}
        </div>
        <button onClick={onOpen}
          className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-2.5 text-sm font-semibold text-white hover:opacity-90">
          <Play className="h-4 w-4" />
          {mins ? `View ${mins}-minute proof demo` : 'View proof demo'}
        </button>
      </div>
    </GlassCard>
  )
}

function GlassCard({ children, className = '', accent }) {
  return (
    <div className={`relative overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] ${className}`}>
      {accent && (
        <>
          <div className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${accent} opacity-50`} />
          <AccentLine tone={T.line} duration={3.4} />
        </>
      )}
      {children}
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


/**
 * Lifecycle feed.
 *
 * The stat cards say how many hazards exist in each state; they cannot show a
 * hazard CHANGING state, and the change is what this system is claiming. Each
 * row here is one observation: whether it opened a new record or reinforced a
 * known one, what class it is, whether that class may ever be anticipated, and
 * the status the record now holds.
 */
function LifecycleFeed({ events }) {
  if (!events || events.length === 0) {
    return (
      <GlassCard className="p-5">
        <h3 className="text-sm font-semibold text-white">Lifecycle feed</h3>
        <p className="mt-2 text-sm text-white/50">
          No observations yet. Walk a route with Live Webcam and Path Memory
          enabled, and every hazard this system learns will appear here.
        </p>
      </GlassCard>
    )
  }
  return (
    <GlassCard className="p-5">
      <div className="flex items-baseline justify-between">
        <h3 className="text-sm font-semibold text-white">Lifecycle feed</h3>
        <span className="text-[11px] text-white/40">most recent first</span>
      </div>
      <p className="mt-1 text-[11px] text-white/45">
        NEW opens a record. MATCHED reinforces one. Only a static hazard
        confirmed across separate visits becomes anticipatable.
      </p>
      <div className="mt-3 max-h-[420px] space-y-1.5 overflow-y-auto pr-1">
        {events.map((e) => (
          <div
            key={e.obs_id}
            className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2"
          >
            <span
              className={
                'rounded px-1.5 py-0.5 text-[10px] font-bold tracking-wide ' +
                (e.outcome === 'NEW'
                  ? 'bg-sky-500/20 text-sky-200'
                  : 'bg-emerald-500/15 text-emerald-200')
              }
            >
              {e.outcome}
            </span>
            <span className="text-sm text-white/85">{e.hazard_type}</span>
            <span
              className={
                'rounded px-1.5 py-0.5 text-[10px] uppercase ' +
                (e.persistence === 'static'
                  ? 'bg-amber-500/15 text-amber-200'
                  : 'bg-fuchsia-500/15 text-fuchsia-200')
              }
            >
              {e.persistence}
            </span>
            <span className="text-[11px] text-white/45">
              visits {e.visits} &middot; p {(e.p_after ?? 0).toFixed(2)}
            </span>
            <span className="ml-auto flex items-center gap-2">
              {e.anticipatable && (
                <span className="rounded bg-violet-500/20 px-1.5 py-0.5 text-[10px] font-semibold text-violet-200">
                  ANTICIPATABLE
                </span>
              )}
              <span className="text-[11px] text-white/40">{e.status}</span>
              <span className="text-[10px] text-white/30">
                {e.ts ? new Date(e.ts * 1000).toLocaleTimeString() : ''}
              </span>
            </span>
          </div>
        ))}
      </div>
    </GlassCard>
  )
}

const T = PAGE_THEME.memory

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
  const [maintResult, setMaintResult] = useState(null)
  const [events, setEvents] = useState([])
  const [proof, setProof] = useState(null)
  const [showProof, setShowProof] = useState(false)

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
      const [h, s, ev] = await Promise.all([
        fetchHazards(params), fetchMemoryStats(), fetchMemoryEvents(40),
      ])
      setHazards(h.hazards || [])
      setStats(s)
      setEvents(ev.events || [])
    } catch (e) {
      setError(e.message || 'Could not reach Path Memory.')
    } finally {
      setLoading(false)
    }
  }, [statusFilter, typeFilter, search, order, nearMe, position])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    fetchMemoryConfig().then(setConfig).catch(() => setConfig(null))
    // If the recording has not been produced, the card simply never appears.
    fetchProofInfo().then(setProof).catch(() => setProof(null))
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
        try { setDetail(await fetchHazardDetail(id)) } catch { setDetail(null) }
      }
    } catch (e) {
      setError(e.message || 'Action failed.')
    } finally {
      setBusy(false)
    }
  }

  /**
   * Applies decay (belief moves toward "unknown" for anything not recently
   * re-observed) and, near a fix, consolidates records that should be one
   * hazard. Real maintenance on the real database -- this was previously
   * plumbed on the backend but never reachable from the UI.
   */
  const onMaintain = async () => {
    setBusy(true)
    setMaintResult(null)
    const t0 = Date.now()
    try {
      const params = nearMe && position ? { lat: position.lat, lon: position.lon } : {}
      const r = await runMaintenance(params)
      // The request against an empty or already-decayed database can return
      // in well under 100ms, and the spinner disappearing that fast reads as
      // "nothing happened" rather than "it finished instantly" -- a real,
      // fast result and a broken button look identical at that speed. A
      // short floor on the busy state makes the run visible without
      // fabricating any of the numbers themselves.
      const elapsed = Date.now() - t0
      if (elapsed < 500) await new Promise((res) => setTimeout(res, 500 - elapsed))
      setMaintResult({ ...r, ranAt: new Date() })
      await load()
    } catch (e) {
      setError(e.message || 'Maintenance failed.')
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
    return (stats?.by_type || []).map((t) => ({ value: t.hazard_type, label: `${t.label} (${t.count})` }))
  }, [stats])

  const provenance = useProvenance(hazards)

  const isEmpty = !loading && hazards.length === 0 && (stats?.total_hazards || 0) === 0

  return (
    <div className="relative min-h-screen overflow-hidden">
      <AmbientBackdrop theme={T} />

      <div className="mx-auto max-w-7xl px-6 pb-24 pt-28">
        <ScrollReveal>
          <div className="mx-auto mb-10 max-w-2xl text-center">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-amber-400/25 bg-amber-500/10 px-3.5 py-1.5">
              <Brain className="h-3.5 w-3.5 text-amber-300" />
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-amber-200">
                Persistent spatial memory
              </span>
            </div>
            <h1 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">Path Memory</h1>
            <p className="text-gray-400">
              Hazards PathSense has detected, located and remembered — and how much it
              still believes each one is there. A remembered hazard is known before the
              camera can see it, so a warning can be spoken while the audio channel is
              still free.
            </p>
            {provenance && (
              <div className="mt-4 flex justify-center">
                <ProvenanceBadge provenance={provenance} />
              </div>
            )}
          </div>
        </ScrollReveal>

        {error && (
          <div className="mb-6 rounded-xl border border-red-400/25 bg-red-500/10 px-4 py-3 text-sm text-red-200">
            {error}
          </div>
        )}
        {geoError && nearMe && (
          <div className="mb-6 rounded-xl border border-amber-400/25 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
            {geoError}
          </div>
        )}

        {/* What the feature is, before any number that assumes you know. */}
        <ScrollReveal delay={0.03}>
          <HowItWorks config={config} />
        </ScrollReveal>

        {/* The recorded proof of everything described above. */}
        <ScrollReveal delay={0.04}>
          <ProofVideoCard proof={proof} onOpen={() => setShowProof(true)} />
        </ScrollReveal>

        {/* Live radial gauge, in place of a row of stat boxes */}
        <ScrollReveal delay={0.05}>
          <GlassCard className="mb-4 p-6" accent="from-amber-400 to-orange-500">
            <LiveMemoryGauge stats={stats} />
          </GlassCard>
        </ScrollReveal>

        {/* Lifecycle feed. Placed directly under the counts because it is what
            explains them: the counts are a snapshot, this is the mechanism. */}
        <ScrollReveal delay={0.06}>
          <div className="mb-4">
            <LifecycleFeed events={events} />
          </div>
        </ScrollReveal>

        {/* Glossary strip -- always visible, directly under the numbers it explains */}
        <ScrollReveal delay={0.08}>
          <GlassCard className="mb-6 p-5" accent="from-amber-400 to-orange-500">
            <div className="mb-3 flex items-center gap-2">
              <HelpCircle className="h-4 w-4 text-amber-300" />
              <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gray-400">
                What each number above means
              </p>
            </div>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {GLOSSARY.map((g) => (
                <div key={g.stat} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                  <p className={`mb-1 bg-gradient-to-r ${g.accent} bg-clip-text text-[12px] font-bold text-transparent`}>
                    {g.title}
                  </p>
                  <p className="text-[12px] leading-relaxed text-gray-400">{g.body}</p>
                </div>
              ))}
            </div>
            <p className="mt-3 text-[11px] text-gray-500">
              Underneath all of this is one number: <span className="text-gray-300">confidence</span> — a
              probability, held internally in log-odds, that the hazard is still physically
              present. It rises when re-observed, falls when the system passes the spot and
              sees nothing, and decays with time toward 50%, which means "unknown", not "gone".
            </p>
          </GlassCard>
        </ScrollReveal>

        {/* Secondary metrics */}
        {stats && (
          <ScrollReveal delay={0.1}>
            <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
              {[
                ['Observations per hazard', stats.observations_per_hazard_ratio, 'raw sightings absorbed per record', 'text-cyan-300'],
                ['Multi-visit hazards', stats.multi_visit_hazards, 're-observed on a separate visit', 'text-violet-300'],
                ['Static / recurrent', `${stats.static_hazards} / ${stats.recurrent_hazards}`, 'individual defect vs place-level pattern', 'text-amber-300'],
                ['Memory size', `${((stats.db_size_bytes || 0) / 1024).toFixed(1)} KB`, 'no frames or video ever stored', 'text-emerald-300'],
              ].map(([label, value, sub, tone]) => (
                <div key={label} className="rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                  <p className="text-[10px] uppercase tracking-wide text-gray-500">{label}</p>
                  <p className={`text-lg font-semibold ${tone}`}>{value}</p>
                  <p className="text-[10px] text-gray-600">{sub}</p>
                </div>
              ))}
            </div>
          </ScrollReveal>
        )}

        {/* Controls */}
        <ScrollReveal delay={0.12}>
          <GlassCard className="mb-6 p-4">
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative min-w-[200px] flex-1">
                <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-500" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search by type, id or map cell…"
                  className="w-full rounded-lg border border-white/10 bg-white/[0.03] py-2 pl-9 pr-3 text-sm text-gray-200 focus:border-amber-400/50 focus:outline-none"
                />
              </div>
              <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}
                className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm text-gray-200">
                <option value="">All statuses</option>
                <option value="active">Active</option>
                <option value="aging">Aging</option>
                <option value="provisional">Provisional</option>
                <option value="expired">Expired</option>
              </select>
              <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}
                className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm text-gray-200">
                <option value="">All types</option>
                {typeOptions.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
              </select>
              <select value={order} onChange={(e) => setOrder(e.target.value)}
                className="rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm text-gray-200">
                <option value="last_seen">Newest first</option>
                <option value="first_seen">First discovered</option>
                <option value="observations">Most observed</option>
                <option value="severity">Most severe</option>
                <option value="confidence">Most confident</option>
              </select>
              <button onClick={() => setNearMe((v) => !v)}
                className={`inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  nearMe ? 'border border-amber-400/40 bg-amber-500/20 text-amber-200'
                         : 'border border-white/10 bg-white/[0.03] text-gray-300 hover:border-amber-400/30'
                }`}>
                <Crosshair className="h-4 w-4" />
                {nearMe ? 'Near me: on' : 'Near me'}
              </button>
              <button onClick={load} disabled={busy}
                className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.03] px-3 py-2 text-sm text-gray-300 hover:border-amber-400/30 disabled:opacity-50">
                <RotateCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
                Refresh
              </button>
              <a href={exportUrl({ fmt: 'csv' })}
                className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-amber-500 to-orange-500 px-3 py-2 text-sm font-semibold text-white hover:opacity-90">
                <Download className="h-4 w-4" />
                Export CSV
              </a>
            </div>
          </GlassCard>
        </ScrollReveal>

        {/* Verification panel */}
        <ScrollReveal delay={0.14}>
          <div className="mb-6">
            <button onClick={() => setShowVerify((v) => !v)}
              className="flex w-full items-center justify-between gap-3 rounded-2xl border border-violet-400/25 bg-violet-500/[0.06] px-5 py-3.5 transition hover:bg-violet-500/10">
              <span className="flex items-center gap-2 text-sm font-semibold text-violet-200">
                <Crosshair className="h-4 w-4" />
                {showVerify ? 'Hide' : 'Open'} live verification
              </span>
              <span className="hidden text-[11px] text-gray-500 sm:inline">
                Prove the pipeline works from where you are — real GPS, the real database, no fabricated data
              </span>
            </button>
            {showVerify && (
              <div className="mt-4">
                <MemoryVerification onChanged={load} />
              </div>
            )}
          </div>
        </ScrollReveal>

        {isEmpty ? (
          <ScrollReveal delay={0.16}>
            <GlassCard className="p-12 text-center">
              <MapPin className="mx-auto mb-4 h-14 w-14 text-gray-600" />
              <h3 className="mb-2 text-xl font-semibold text-gray-200">
                No persistent hazards remembered yet
              </h3>
              <p className="mx-auto mb-5 max-w-xl text-sm text-gray-400">
                Path Memory becomes active after hazards are observed and confirmed
                across independent traversals. This is a real empty database, not a
                loading state — no sample markers are ever inserted.
              </p>
              <div className="mx-auto mb-5 max-w-xl space-y-2 text-left text-sm text-gray-300">
                <p className="font-semibold text-gray-200">Two ways to create the first real observation:</p>
                <p>
                  <span className="font-semibold text-cyan-300">1. Live Webcam.</span>{' '}
                  Open <a href="/webcam?memory=1" className="text-cyan-300 underline underline-offset-2">Live Webcam</a>,
                  enable Path Memory, and walk past a hazard with location on.
                </p>
                <p>
                  <span className="font-semibold text-violet-300">2. Right here.</span>{' '}
                  Open the verification panel above and press <em>Query this location</em> to
                  see what memory already holds near you, once a record exists.
                </p>
              </div>
              <button onClick={() => setShowVerify(true)}
                className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-violet-500 to-fuchsia-500 px-5 py-2.5 text-sm font-semibold text-white">
                <Crosshair className="h-4 w-4" />
                Open verification panel
              </button>
            </GlassCard>
          </ScrollReveal>
        ) : (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <div className="space-y-6 xl:col-span-2">
              <ScrollReveal delay={0.18}>
                <GlassCard className="p-4" accent="from-amber-400 to-orange-500">
                  <div className="mb-1 flex flex-wrap items-center gap-2">
                    <h2 className="flex items-center gap-2 text-lg font-semibold text-gray-100">
                      <MapPin className="h-5 w-5 text-amber-300" />
                      Remembered hazard locations
                    </h2>
                    <span className="text-xs font-normal text-gray-500">({hazards.length} shown)</span>
                    <ProvenanceBadge provenance={provenance} className="ml-auto" />
                  </div>
                  <p className="mb-3 text-[11.5px] leading-relaxed text-gray-500">
                    Path Memory is spatial: a record only means something at a place.
                    This shows where each remembered hazard is stored, so you can see
                    that repeat observations land on the same location rather than
                    scattering into separate records.
                    {provenance?.controlled && (
                      <>
                        {' '}
                        <span className="text-violet-300">
                          These are scripted demonstration coordinates
                          (source&nbsp;=&nbsp;{provenance.sources.join(', ')}), not field-collected
                          positions. The street map underneath is only a backdrop.
                        </span>
                      </>
                    )}
                  </p>
                  <HazardMap hazards={hazards} userPosition={nearMe ? position : null}
                    selectedId={selectedId} onSelect={setSelectedId} height={440} />
                </GlassCard>
              </ScrollReveal>

            </div>

            <div className="space-y-6">
              <ScrollReveal delay={0.2}>
                <GlassCard className="overflow-hidden" accent="from-amber-400 to-orange-500">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-4 py-3">
                    <h2 className="text-base font-semibold text-gray-100">Hazard history</h2>
                    <span className="text-xs text-gray-500">{hazards.length}</span>
                  </div>
                  <div className="max-h-[420px] divide-y divide-white/[0.05] overflow-y-auto">
                    {hazards.length === 0 && (
                      <p className="px-4 py-8 text-center text-sm text-gray-500">No hazards match these filters.</p>
                    )}
                    {hazards.map((h) => {
                      const meta = STATUS_META[h.status] || STATUS_META.provisional
                      return (
                        <button key={h.id} onClick={() => setSelectedId(h.id)}
                          className={`w-full px-4 py-3 text-left transition hover:bg-white/[0.03] ${selectedId === h.id ? 'bg-white/[0.05]' : ''}`}>
                          <div className="mb-1 flex items-center justify-between gap-2">
                            <span className="truncate text-sm font-medium text-gray-200">{h.label}</span>
                            <span className={`shrink-0 rounded border px-1.5 py-0.5 text-[10px] ${meta.cls}`}>{meta.label}</span>
                          </div>
                          <div className="flex items-center gap-3 text-[11px] text-gray-500">
                            <span className={SEVERITY_META[h.severity_band]}>{h.severity_band}</span>
                            <span>{h.confidence_pct}% confident</span>
                            <span>{h.observations} obs</span>
                            {h.distance_m != null && <span className="text-amber-300">{h.distance_m} m</span>}
                          </div>
                          <div className="mt-0.5 text-[10px] text-gray-600">
                            last seen {relativeTime(h.last_seen_iso)} · ±{h.position_uncertainty_m} m
                          </div>
                        </button>
                      )
                    })}
                  </div>
                </GlassCard>
              </ScrollReveal>

              {detail && (
                <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                  <GlassCard className="overflow-hidden" accent="from-cyan-400 to-blue-500">
                    <div className="border-b border-white/[0.06] px-4 py-3">
                      <h2 className="text-base font-semibold text-gray-100">{detail.label}</h2>
                      <p className="font-mono text-[11px] text-gray-500">{detail.id}</p>
                    </div>
                    <div className="space-y-3 p-4">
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
                            <dd className="font-medium text-gray-200">{v ?? '—'}</dd>
                          </div>
                        ))}
                        <div className="col-span-2">
                          <dt className="text-gray-500">First detected</dt>
                          <dd className="font-medium text-gray-200">
                            {detail.first_seen_iso || '—'} <span className="text-gray-500">({relativeTime(detail.first_seen_iso)})</span>
                          </dd>
                        </div>
                        <div className="col-span-2">
                          <dt className="text-gray-500">Last detected</dt>
                          <dd className="font-medium text-gray-200">
                            {detail.last_seen_iso || '—'} <span className="text-gray-500">({relativeTime(detail.last_seen_iso)})</span>
                          </dd>
                        </div>
                      </dl>

                      {detail.timeline && detail.timeline.length > 1 && (
                        <div>
                          <p className="mb-2 text-[11px] uppercase tracking-wide text-gray-500">Belief over time</p>
                          <div className="h-[130px] w-full">
                            <ResponsiveContainer width="100%" height="100%">
                              <LineChart data={detail.timeline.map((p, i) => ({ i, confidence: Math.round(p.confidence * 100), kind: p.kind }))}>
                                <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                                <XAxis dataKey="i" tick={{ fill: '#64748b', fontSize: 10 }} tickLine={false} axisLine={false} />
                                <YAxis domain={[0, 100]} tick={{ fill: '#64748b', fontSize: 10 }} tickLine={false} axisLine={false} width={28} />
                                <Tooltip
                                  contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 8, color: '#e2e8f0', fontSize: 12 }}
                                  formatter={(v, n, p) => [`${v}%`, p?.payload?.kind || 'confidence']}
                                  labelFormatter={(l) => `Observation ${Number(l) + 1}`} />
                                <Line type="monotone" dataKey="confidence" stroke="#fbbf24" strokeWidth={2} dot={{ r: 2.5 }} />
                              </LineChart>
                            </ResponsiveContainer>
                          </div>
                        </div>
                      )}

                      <div className="flex flex-wrap gap-2 pt-1">
                        <button onClick={() => act(confirmHazard, detail.id)} disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/30 bg-emerald-500/15 px-3 py-1.5 text-xs font-medium text-emerald-300 hover:bg-emerald-500/25 disabled:opacity-50">
                          <BadgeCheck className="h-3.5 w-3.5" /> Still there
                        </button>
                        <button onClick={() => act(dismissHazard, detail.id)} disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-amber-500/30 bg-amber-500/15 px-3 py-1.5 text-xs font-medium text-amber-300 hover:bg-amber-500/25 disabled:opacity-50">
                          <XCircle className="h-3.5 w-3.5" /> It is gone
                        </button>
                        <button onClick={() => onDelete(detail.id)} disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/30 bg-rose-500/15 px-3 py-1.5 text-xs font-medium text-rose-300 hover:bg-rose-500/25 disabled:opacity-50">
                          <Trash2 className="h-3.5 w-3.5" /> Delete
                        </button>
                      </div>
                      <p className="text-[10px] text-gray-500">
                        "It is gone" records strong negative evidence rather than deleting, so
                        the record can recover if the hazard is seen again.
                      </p>
                    </div>
                  </GlassCard>
                </motion.div>
              )}
            </div>
          </div>
        )}

        {/* Maintenance */}
        <ScrollReveal delay={0.05}>
          <GlassCard className="mb-6 p-4" accent="from-amber-400 to-orange-500">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-100">
                  <RotateCw className="h-4 w-4 text-amber-300" />
                  Run maintenance
                </h2>
                <p className="mt-1 text-[11px] text-gray-500">
                  Applies decay to every hazard's belief and, with "Near me" on, consolidates
                  records around your position that should be one hazard. Runs on the real
                  database — this is not a preview.
                </p>
              </div>
              <button onClick={onMaintain} disabled={busy}
                className="inline-flex items-center gap-2 rounded-lg bg-gradient-to-r from-amber-500 to-orange-500 px-4 py-2 text-sm font-semibold text-white hover:opacity-90 disabled:opacity-50">
                <RotateCw className={`h-4 w-4 ${busy ? 'animate-spin' : ''}`} />
                Run now
              </button>
            </div>
            {maintResult && (
              <motion.div
                initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }}
                className="mt-3 border-t border-white/[0.06] pt-3"
              >
                <div className="mb-2 flex items-center gap-2 text-emerald-300">
                  <BadgeCheck className="h-4 w-4" />
                  <span className="text-[12px] font-semibold">
                    Maintenance ran at {maintResult.ranAt.toLocaleTimeString()}
                  </span>
                </div>
                <div className="grid grid-cols-3 gap-3">
                  {[
                    ['Decayed', maintResult.decayed ?? 0, 'text-amber-300'],
                    ['Consolidated', maintResult.consolidated ?? 0, 'text-cyan-300'],
                    ['Garbage-collected', maintResult.garbage_collected ?? 0, 'text-gray-300'],
                  ].map(([label, value, tone]) => (
                    <div key={label} className="rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2 text-center">
                      <p className={`text-lg font-bold ${tone}`}>{value}</p>
                      <p className="text-[10px] uppercase tracking-wide text-gray-500">{label}</p>
                    </div>
                  ))}
                </div>
                {maintResult.decayed === 0 && maintResult.consolidated === 0 && maintResult.garbage_collected === 0 && (
                  <p className="mt-2 text-[11px] text-gray-500">
                    Zero everywhere is a real result, not a stuck button — it means every
                    record was already up to date (or there are none yet). Run it again
                    after some time has passed, or once hazards exist, to see it act.
                  </p>
                )}
              </motion.div>
            )}
          </GlassCard>
        </ScrollReveal>

        {/* Methods panel */}
        {config && (
          <ScrollReveal delay={0.05}>
            <div className="mt-8">
              <button onClick={() => setShowMethods((v) => !v)}
                className="inline-flex items-center gap-2 text-sm text-amber-300 hover:text-amber-200">
                <Info className="h-4 w-4" />
                {showMethods ? 'Hide' : 'Show'} how Path Memory decides
              </button>
              {showMethods && (
                <motion.div initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }}>
                  <GlassCard className="mt-3 p-5 text-sm" accent="from-amber-400 to-orange-500">
                    <div className="grid gap-6 text-gray-300 md:grid-cols-2">
                      <div>
                        <h4 className="mb-2 font-semibold text-gray-200">Deciding it is the same hazard</h4>
                        <p className="mb-2 text-xs text-gray-400">
                          A sighting is matched to a memory by Mahalanobis distance against the
                          combined positional covariance, scored as a likelihood ratio against a
                          new-hazard hypothesis, and assigned by Hungarian matching. Ambiguous
                          matches are refused rather than guessed.
                        </p>
                        <ul className="space-y-0.5 font-mono text-[11px] text-gray-500">
                          <li>gate χ²(2) = {config.association?.chi2_gate_2dof}</li>
                          <li>margin over runner-up = {config.association?.min_margin_over_runner_up}</li>
                          <li>alignment prior σ = {config.alignment?.offset_prior_sigma_m} m</li>
                        </ul>
                      </div>
                      <div>
                        <h4 className="mb-2 font-semibold text-gray-200">Deciding it is still there</h4>
                        <p className="mb-2 text-xs text-gray-400">
                          Belief is held in log-odds. Seeing a hazard adds evidence; walking past
                          where it should be and not seeing it subtracts evidence; time decays
                          belief towards "unknown" on a half-life set by hazard type.
                        </p>
                        <ul className="space-y-0.5 font-mono text-[11px] text-gray-500">
                          <li>active ≥ {config.evidence?.p_active} · aging ≥ {config.evidence?.p_aging}</li>
                          <li>confirm after {config.evidence?.confirm_visits} visits</li>
                          <li>assumed detector recall = {config.evidence?.detector_recall}</li>
                        </ul>
                      </div>
                      <div>
                        <h4 className="mb-2 font-semibold text-gray-200">Deciding it is worth saying</h4>
                        <p className="mb-2 text-xs text-gray-400">
                          A hazard is relevant when it falls inside a walking corridor whose width
                          comes from positional uncertainty, and is reachable within a bounded time.
                          Nearby is not the same as on your path.
                        </p>
                        <ul className="space-y-0.5 font-mono text-[11px] text-gray-500">
                          <li>corridor = {config.relevance?.body_half_width_m} m + {config.relevance?.sigma_k}σ (max {config.relevance?.max_corridor_m} m)</li>
                          <li>horizon = {config.relevance?.horizon_m} m · TTE ≤ {config.relevance?.max_tte_s} s</li>
                          <li>utterance budget τ = {config.relevance?.default_tau_ms} ms</li>
                        </ul>
                      </div>
                      <div>
                        <h4 className="mb-2 font-semibold text-gray-200">Where it is</h4>
                        <p className="mb-2 text-xs text-gray-400">
                          Range comes from the contact row of the detection box and carries large,
                          explicit uncertainty — this is not depth estimation. The association
                          machinery is built to work with vague positions.
                        </p>
                        <ul className="space-y-0.5 font-mono text-[11px] text-gray-500">
                          <li>range {config.localisation?.min_range_m}–{config.localisation?.max_range_m} m, σ = {config.localisation?.range_sigma_frac} × range</li>
                          <li>bearing σ = {config.localisation?.bearing_sigma_deg}°, HFOV {config.localisation?.hfov_deg}°</li>
                          <li>min track length = {config.service?.min_track_len_for_memory} frames</li>
                        </ul>
                      </div>
                    </div>
                    <p className="mt-4 border-t border-white/[0.06] pt-3 text-[11px] text-gray-500">
                      Privacy: Path Memory stores hazards, not journeys. There is no user
                      identifier and no trajectory table in the database — only hazard
                      positions, their evidence counters, and a capped observation history
                      per hazard.
                    </p>
                  </GlassCard>
                </motion.div>
              )}
            </div>
          </ScrollReveal>
        )}
      </div>

      {showProof && proof?.available && (
        <ProofVideoModal proof={proof} onClose={() => setShowProof(false)} />
      )}
    </div>
  )
}
