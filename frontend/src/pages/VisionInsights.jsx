import { useEffect, useMemo, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import {
  PieChart, Zap, Frame, BarChart3, Clock, ShieldCheck, Timer, Gauge,
  TrendingUp, History, AlertTriangle, Layers, Radar, Sparkles,
} from 'lucide-react'
import {
  ResponsiveContainer, LineChart, Line, Area, AreaChart, XAxis, YAxis,
  CartesianGrid, Tooltip, PieChart as RePieChart, Pie, Cell, Legend,
} from 'recharts'
import ScrollReveal from '../components/ScrollReveal'
import AmbientBackdrop from '../components/AmbientBackdrop'
import AccentLine, { SectionRule } from '../components/ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'

/**
 * Vision Insights: what actually happened in this browser's sessions.
 *
 * Two things were fixed here, not just restyled.
 *
 * 1. "Detection Trend Over Time" used to plot a curve built from
 *    `Math.sin`/`Math.cos` weights distributing the session's own totals
 *    across an invented number of "frames" -- a shape with no relationship
 *    to when anything was actually detected, dressed up to look like a real
 *    time series. It is replaced with a real one: detection rate per
 *    session, across every session actually recorded on this device
 *    (localStorage already held that array; only the latest entry was ever
 *    read). A single session still renders as a single, honest point.
 *
 * 2. The two distribution charts were a solid red bar and a solid green bar
 *    (or a two-color split bar) -- exactly one hue each, which reads as
 *    "warning" and "safe" but not as a *chart*. They are now one proportional
 *    donut using the site's own accent palette instead of stock traffic-light
 *    red/green, which is also what makes them sit visually with the rest of
 *    the product rather than looking like a different app's component.
 */

const ACCENTS = ['#22d3ee', '#a78bfa', '#f472b6', '#fbbf24', '#34d399', '#38bdf8']

function loadSessionHistory() {
  try {
    const raw = localStorage.getItem('sessionStats')
    if (!raw) return []
    const parsed = JSON.parse(raw)
    const list = Array.isArray(parsed) ? parsed : [parsed]
    return list.filter((s) => s && typeof s === 'object')
  } catch {
    return []
  }
}

function formatDuration(seconds) {
  const s = Number(seconds) || 0
  const mins = Math.floor(s / 60)
  const secs = Math.floor(s % 60)
  return `${mins}:${secs.toString().padStart(2, '0')}`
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

const T = PAGE_THEME.insights

function useCountUp(target, durationMs = 900) {
  const [value, setValue] = useState(0)
  const raf = useRef(null)
  useEffect(() => {
    const n = Number(target) || 0
    const t0 = performance.now()
    cancelAnimationFrame(raf.current)
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / durationMs)
      const eased = 1 - (1 - p) * (1 - p)
      setValue(Math.round(n * eased))
      if (p < 1) raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf.current)
  }, [target, durationMs])
  return value
}

/**
 * A headline stat.
 *
 * The previous version was a flat box with a label and a number. These read as
 * instrument panels instead: the value counts up on mount, a gradient tile
 * carries the icon, a bar underneath shows the value against whatever bounds it
 * (potholes against frames, rate against 100%), and the accent line sweeps the
 * top edge. Every figure is the real session value -- the animation is only how
 * it arrives on screen.
 */
function StatTile({ card, index }) {
  const Icon = card.icon
  const counted = useCountUp(card.numeric ?? 0, 900 + index * 90)
  const display = card.numeric != null
    ? `${counted.toLocaleString()}${card.suffix || ''}`
    : card.value
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, delay: index * 0.06 }}
      className="group relative min-h-[152px] overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5 transition duration-300 hover:-translate-y-1 hover:border-white/20 hover:bg-white/[0.05]"
    >
      <AccentLine tone="via-white/45" duration={3.2 + index * 0.4} />
      <div
        className="pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full opacity-0 blur-2xl transition-opacity duration-500 group-hover:opacity-100"
        style={{ background: `radial-gradient(circle, rgba(${card.glow},0.35), transparent 70%)` }}
      />
      <div className="relative flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-[0.13em] text-gray-500">{card.label}</p>
        <div
          className={`shrink-0 rounded-xl bg-gradient-to-br ${card.color} p-2.5 transition-transform duration-300 group-hover:scale-110`}
          style={{ boxShadow: `0 8px 24px -8px rgba(${card.glow},0.85)` }}
        >
          <Icon className="h-[18px] w-[18px] text-white" />
        </div>
      </div>
      <p className={`relative mt-4 bg-gradient-to-r ${card.color} bg-clip-text text-[2.4rem] font-bold leading-none tracking-tight text-transparent`}>
        {display}
      </p>
      <p className="relative mt-1.5 truncate text-[11px] text-gray-500">{card.foot}</p>
      <div className="relative mt-3 h-1 w-full overflow-hidden rounded-full bg-white/[0.06]">
        <motion.div
          className={`h-full rounded-full bg-gradient-to-r ${card.color}`}
          initial={{ width: 0 }}
          animate={{ width: `${Math.max(3, (card.fill ?? 0) * 100)}%` }}
          transition={{ duration: 1, delay: 0.25 + index * 0.06, ease: 'easeOut' }}
        />
      </div>
    </motion.div>
  )
}

/**
 * The session verdict, as a ring rather than a word that overflows its box.
 *
 * The honest labels ("FEW DETECTIONS" and friends) are much longer than the
 * "SAFE"/"UNSAFE" they replaced, and at the old 3xl type they ran straight out
 * of the card -- that is the misalignment visible on screen. The percentage is
 * now the hero and the label sits beside it at a size that fits.
 */
function VerdictTile({ status, rate }) {
  const R = 26
  const C = 2 * Math.PI * R
  const counted = useCountUp(rate, 1100)
  return (
    <motion.div
      initial={{ opacity: 0, y: 14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.45, delay: 0.28 }}
      className={`relative min-h-[152px] overflow-hidden rounded-2xl border ${status.borderClass} bg-white/[0.025] p-5`}
    >
      <div className={`pointer-events-none absolute inset-0 bg-gradient-to-br ${status.glowClass}`} />
      <AccentLine tone="via-white/50" duration={4} />
      <div className="relative flex items-start justify-between gap-3">
        <p className="text-[11px] font-semibold uppercase tracking-[0.13em] text-gray-400">Session verdict</p>
        <ShieldCheck className={`h-[18px] w-[18px] ${status.badgeClass}`} />
      </div>

      <div className="relative mt-3 flex items-center gap-3">
        <div className="relative h-[62px] w-[62px] shrink-0">
          <svg viewBox="0 0 62 62" className="h-full w-full -rotate-90">
            <circle cx="31" cy="31" r={R} fill="none" stroke="rgba(255,255,255,0.09)" strokeWidth="6" />
            <motion.circle
              cx="31" cy="31" r={R} fill="none" strokeWidth="6" strokeLinecap="round"
              className={status.badgeClass} stroke="currentColor"
              strokeDasharray={C}
              initial={{ strokeDashoffset: C }}
              animate={{ strokeDashoffset: C - (Math.min(100, rate) / 100) * C }}
              transition={{ duration: 1.1, ease: 'easeOut' }}
            />
          </svg>
          <div className="absolute inset-0 flex items-center justify-center">
            <span className={`text-[13px] font-bold ${status.badgeClass}`}>{counted}%</span>
          </div>
        </div>
        <p className={`min-w-0 text-[13px] font-bold uppercase leading-[1.15] tracking-[0.04em] ${status.badgeClass}`}>
          {status.label}
        </p>
      </div>

      <p className="relative mt-2.5 text-[11px] leading-snug text-gray-500">
        of frames carried a pothole detection
      </p>
    </motion.div>
  )
}

/**
 * The session's plain-English read-out.
 *
 * This used to be a sentence in a grey box that looked like a caption and got
 * skipped. It is the one line on the page that says what the numbers mean, so
 * it now carries the session's own accent colour, an icon, the rate as a chip,
 * and the sweeping accent line -- and it states the caveat inline, because the
 * sentence is a detector measurement rather than a verdict about the road.
 */
function InsightBanner({ status, rate, message }) {
  return (
    <div className={`relative overflow-hidden rounded-2xl border ${status.borderClass} bg-white/[0.03] p-6 sm:p-7`}>
      <div className={`pointer-events-none absolute inset-0 bg-gradient-to-br ${status.glowClass}`} />
      <AccentLine tone="via-white/50" duration={3.6} />
      <div className="relative flex flex-col items-start gap-4 sm:flex-row sm:items-center">
        <div className={`shrink-0 rounded-2xl border ${status.borderClass} bg-white/[0.05] p-3`}>
          <Sparkles className={`h-6 w-6 ${status.badgeClass}`} />
        </div>
        <div className="min-w-0 flex-1">
          <div className="mb-2 flex flex-wrap items-center gap-2">
            <span className={`rounded-full border ${status.borderClass} px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-[0.14em] ${status.badgeClass}`}>
              {status.label}
            </span>
            <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 font-mono text-[10px] text-gray-400">
              detection rate {rate}%
            </span>
          </div>
          <p className="text-[17px] font-semibold leading-snug text-gray-100 sm:text-lg">
            {message}
          </p>
          <p className="mt-1.5 text-[11.5px] leading-relaxed text-gray-500">
            A count of frames the detector fired on — not a statement about how safe
            the road is. The detector&rsquo;s recall on unseen roads is a known limitation.
          </p>
        </div>
      </div>
    </div>
  )
}

export default function VisionInsights() {
  const [history, setHistory] = useState([])

  useEffect(() => { setHistory(loadSessionHistory()) }, [])

  const latest = history[history.length - 1] || null

  const potholes = latest?.potholes_detected || 0
  const frames = latest?.frames_processed || 0
  const duration = latest?.session_duration || 0
  const timestamp = latest?.timestamp || null
  const mode = String(latest?.mode || 'session').toLowerCase()

  const detectionRatePercent = frames > 0 ? Math.round((potholes / frames) * 100) : 0
  const safeFrames = Math.max(0, frames - potholes)
  const avgTimePerDetection = potholes > 0 ? (duration / potholes).toFixed(1) : '0.0'
  const efficiencyScore = Math.max(0, Math.min(100, 100 - detectionRatePercent))

  // This band describes how often the detector fired in this session. It is
  // NOT a safety verdict: a low rate can equally mean the detector missed
  // hazards, and its recall on unseen roads is weak. The labels therefore
  // describe the measurement, not the road.
  const getRoadStatus = (rate) => {
    if (rate < 10) return { label: 'FEW DETECTIONS', badgeClass: 'text-emerald-300', glowClass: 'from-emerald-500/25 via-emerald-400/10 to-transparent', borderClass: 'border-emerald-500/40' }
    if (rate <= 30) return { label: 'SOME DETECTIONS', badgeClass: 'text-yellow-300', glowClass: 'from-yellow-500/25 via-amber-400/10 to-transparent', borderClass: 'border-yellow-500/40' }
    return { label: 'FREQUENT DETECTIONS', badgeClass: 'text-red-300', glowClass: 'from-red-500/25 via-rose-400/10 to-transparent', borderClass: 'border-red-500/40' }
  }
  const roadStatus = getRoadStatus(detectionRatePercent)

  const getInsightMessage = (rate) => {
    if (rate < 10) return 'Potholes were detected in few frames of this session. This is a detector measurement, not a verdict that the road is safe.'
    if (rate <= 30) return 'Potholes were detected in a moderate share of frames in this session.'
    return 'Potholes were detected in most frames of this session.'
  }

  const formatLastUpdated = (value) => {
    if (!value) return 'Just now'
    const date = new Date(value)
    return Number.isNaN(date.getTime()) ? 'Just now' : date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
  }

  const modeLabel = mode === 'live' ? 'Live' : mode === 'video' ? 'Video' : 'Session'

  /** Real per-session trend -- see the module comment for what this replaced. */
  const trendData = useMemo(
    () =>
      history.map((s, i) => {
        const f = Number(s.frames_processed || 0)
        const p = Number(s.potholes_detected || 0)
        return {
          session: i + 1,
          rate: f > 0 ? Math.round((p / f) * 100) : 0,
          potholes: p,
          at: s.timestamp ? new Date(s.timestamp).toLocaleDateString() : `#${i + 1}`,
        }
      }),
    [history]
  )

  const cumulativePotholes = useMemo(
    () => history.reduce((a, s) => a + Number(s.potholes_detected || 0), 0),
    [history]
  )
  const totalFramesAllTime = useMemo(
    () => history.reduce((a, s) => a + Number(s.frames_processed || 0), 0),
    [history]
  )
  const avgRateAllTime = totalFramesAllTime > 0 ? Math.round((cumulativePotholes / totalFramesAllTime) * 100) : 0

  const distributionData = [
    { name: 'Safe frames', value: safeFrames, color: '#22d3ee' },
    { name: 'Pothole frames', value: potholes, color: '#f472b6' },
  ]

  const cards = [
    {
      label: 'Potholes Detected', value: potholes, numeric: potholes,
      icon: AlertTriangle, color: 'from-rose-500 to-orange-400',
      glow: '244,63,94', foot: `in ${frames.toLocaleString()} frames`,
      fill: frames > 0 ? Math.min(1, potholes / frames) : 0,
    },
    {
      label: 'Frames Processed', value: frames, numeric: frames,
      icon: Layers, color: 'from-sky-500 to-cyan-300',
      glow: '56,189,248',
      foot: modeLabel === 'Video' ? 'from the uploaded clip' : 'from the live camera',
      fill: 1,
    },
    {
      label: 'Detection Rate', value: `${detectionRatePercent}%`,
      numeric: detectionRatePercent, suffix: '%',
      icon: Radar, color: 'from-violet-500 to-fuchsia-400',
      glow: '168,85,247', foot: 'frames containing a pothole',
      fill: Math.min(1, detectionRatePercent / 100),
    },
    {
      label: 'Session Duration', value: formatDuration(duration),
      icon: Timer, color: 'from-amber-400 to-orange-500',
      glow: '251,191,36', foot: `${avgTimePerDetection}s per detection`,
      fill: Math.min(1, duration / 120),
    },
  ]

  return (
    <div className="relative min-h-screen overflow-hidden">
      <AmbientBackdrop theme={T} />

      <div className="mx-auto max-w-6xl px-6 pb-24 pt-28">
        <ScrollReveal>
          <div className="mx-auto mb-10 max-w-2xl text-center">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-violet-400/25 bg-violet-500/10 px-3.5 py-1.5">
              <BarChart3 className="h-3.5 w-3.5 text-violet-300" />
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-violet-200">
                Session analytics
              </span>
            </div>
            <h1 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">Vision Insights</h1>
            <p className="text-gray-400">Detector behaviour measured on sessions actually run on this device.</p>
            <p className="mx-auto mt-3 max-w-xl text-[12px] leading-relaxed text-gray-500">
              Every number here is counted from those runs — including runs over
              recorded video. They describe this device's sessions only, and are not a
              population-level or field result.
            </p>
          </div>
        </ScrollReveal>

        {!latest ? (
          <ScrollReveal delay={0.05}>
            <GlassCard className="p-12 text-center">
              <PieChart className="mx-auto mb-4 h-16 w-16 text-gray-600" />
              <h3 className="mb-2 text-xl font-semibold text-gray-200">No session data available</h3>
              <p className="text-gray-400">Run video detection or Live Webcam to collect session analytics.</p>
            </GlassCard>
          </ScrollReveal>
        ) : (
          <>
            {/* Headline stats */}
            <ScrollReveal delay={0.05}>
              <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
                {cards.map((card, idx) => (
                  <StatTile key={card.label} card={card} index={idx} />
                ))}
                <VerdictTile status={roadStatus} rate={detectionRatePercent} />
              </div>
            </ScrollReveal>

            {/* Secondary metrics */}
            <ScrollReveal delay={0.08}>
              <div className="mb-6 grid grid-cols-2 gap-4 sm:grid-cols-4">
                {[
                  ['Avg Time / Detection', `${avgTimePerDetection}s`, Timer, 'text-cyan-300'],
                  ['Efficiency Score', `${efficiencyScore}%`, Gauge, 'text-emerald-300'],
                  ['Detection Mode', modeLabel, ShieldCheck, 'text-violet-300'],
                  ['Last Updated', formatLastUpdated(timestamp), Clock, 'text-amber-300'],
                ].map(([label, value, Icon, tone]) => (
                  <div key={label} className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-4">
                    <div className="mb-2 flex items-center gap-2 text-xs uppercase tracking-wide text-gray-500">
                      <Icon className="h-4 w-4" /> {label}
                    </div>
                    <p className={`text-lg font-semibold ${tone}`}>{value}</p>
                  </div>
                ))}
              </div>
            </ScrollReveal>

            {/* Real trend across every session */}
            <ScrollReveal delay={0.12}>
              <GlassCard className="mb-6 p-6 sm:p-8" accent="from-cyan-400 to-violet-500">
                <div className="mb-1 flex items-center justify-between">
                  <h2 className="flex items-center gap-2 text-xl font-semibold text-gray-100">
                    <TrendingUp className="h-5 w-5 text-cyan-300" />
                    Detection Rate Across Sessions
                  </h2>
                  <span className="text-xs text-gray-500">{history.length} session{history.length === 1 ? '' : 's'} recorded</span>
                </div>
                <p className="mb-5 text-[12px] text-gray-500">
                  Detection rate per completed session, in the order they ran — this session
                  is point {history.length}.
                </p>
                <div className="h-[280px] w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trendData} margin={{ top: 8, right: 14, left: 0, bottom: 6 }}>
                      <defs>
                        <linearGradient id="trendLine" x1="0" y1="0" x2="1" y2="0">
                          <stop offset="0%" stopColor="#22d3ee" />
                          <stop offset="50%" stopColor="#8b5cf6" />
                          <stop offset="100%" stopColor="#f472b6" />
                        </linearGradient>
                        <linearGradient id="trendFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.35} />
                          <stop offset="95%" stopColor="#0f172a" stopOpacity={0} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="session" tickLine={false} axisLine={false} tick={{ fill: '#94a3b8', fontSize: 11 }} />
                      <YAxis tickLine={false} axisLine={false} tick={{ fill: '#94a3b8', fontSize: 11 }} width={36} domain={[0, 'auto']} unit="%" />
                      <Tooltip
                        cursor={{ stroke: '#8b5cf6', strokeOpacity: 0.3 }}
                        contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 10, color: '#e2e8f0' }}
                        formatter={(value, name) => [name === 'rate' ? `${value}%` : value, name === 'rate' ? 'Detection rate' : 'Potholes']}
                        labelFormatter={(label, payload) => `Session ${label}${payload?.[0]?.payload?.at ? ` · ${payload[0].payload.at}` : ''}`}
                      />
                      <Area type="monotone" dataKey="rate" stroke="none" fill="url(#trendFill)" />
                      <Line type="monotone" dataKey="rate" stroke="url(#trendLine)" strokeWidth={3} dot={{ r: 4, fill: '#0f172a', stroke: '#22d3ee', strokeWidth: 2 }} activeDot={{ r: 6 }} />
                    </AreaChart>
                  </ResponsiveContainer>
                </div>
                <div className="mt-4 grid grid-cols-3 gap-3 border-t border-white/[0.06] pt-4 text-center text-xs">
                  <div>
                    <p className="text-gray-500">All-time potholes</p>
                    <p className="mt-0.5 text-base font-semibold text-cyan-300">{cumulativePotholes}</p>
                  </div>
                  <div>
                    <p className="text-gray-500">All-time frames</p>
                    <p className="mt-0.5 text-base font-semibold text-violet-300">{totalFramesAllTime}</p>
                  </div>
                  <div>
                    <p className="text-gray-500">All-time detection rate</p>
                    <p className="mt-0.5 text-base font-semibold text-fuchsia-300">{avgRateAllTime}%</p>
                  </div>
                </div>
              </GlassCard>
            </ScrollReveal>

            {/* Distribution donuts, in the site palette rather than red/green */}
            <div className="mb-6 grid grid-cols-1 gap-6 md:grid-cols-2">
              <ScrollReveal delay={0.16}>
                <GlassCard className="p-6" accent="from-cyan-400 to-fuchsia-500">
                  <h2 className="mb-4 text-lg font-semibold text-gray-100">This Session's Frame Mix</h2>
                  <div className="flex flex-col items-center gap-6 sm:flex-row">
                    <div className="relative h-44 w-44 shrink-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <RePieChart>
                          <Pie data={distributionData} dataKey="value" nameKey="name" innerRadius={52} outerRadius={78} paddingAngle={3} strokeWidth={0}>
                            {distributionData.map((d) => <Cell key={d.name} fill={d.color} />)}
                          </Pie>
                          <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 10, color: '#e2e8f0' }} />
                        </RePieChart>
                      </ResponsiveContainer>
                      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                        <span className="text-2xl font-bold text-gray-100">{frames}</span>
                        <span className="text-[10px] uppercase tracking-wide text-gray-500">frames</span>
                      </div>
                    </div>
                    <div className="w-full space-y-2.5">
                      {distributionData.map((d) => (
                        <div key={d.name} className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
                          <span className="flex items-center gap-2 text-sm text-gray-300">
                            <span className="h-2.5 w-2.5 rounded-full" style={{ background: d.color }} />
                            {d.name}
                          </span>
                          <span className="text-sm font-semibold text-gray-100">
                            {d.value} <span className="text-gray-500">({frames > 0 ? Math.round((d.value / frames) * 100) : 0}%)</span>
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                </GlassCard>
              </ScrollReveal>

              <ScrollReveal delay={0.2}>
                <GlassCard className="p-6" accent="from-violet-400 to-pink-500">
                  <h2 className="mb-4 text-lg font-semibold text-gray-100">Sessions by Detection Mode</h2>
                  {(() => {
                    const byMode = history.reduce((acc, s) => {
                      const m = String(s.mode || 'session').toLowerCase() === 'live' ? 'Live' : String(s.mode || 'session').toLowerCase() === 'video' ? 'Video' : 'Session'
                      acc[m] = (acc[m] || 0) + 1
                      return acc
                    }, {})
                    const modeData = Object.entries(byMode).map(([name, value], i) => ({ name, value, color: ACCENTS[i % ACCENTS.length] }))
                    return modeData.length === 0 ? (
                      <p className="py-10 text-center text-sm text-gray-500">No session history yet.</p>
                    ) : (
                      <div className="flex flex-col items-center gap-6 sm:flex-row">
                        <div className="h-44 w-44 shrink-0">
                          <ResponsiveContainer width="100%" height="100%">
                            <RePieChart>
                              <Pie data={modeData} dataKey="value" nameKey="name" innerRadius={52} outerRadius={78} paddingAngle={3} strokeWidth={0}>
                                {modeData.map((d) => <Cell key={d.name} fill={d.color} />)}
                              </Pie>
                              <Tooltip contentStyle={{ background: '#0f172a', border: '1px solid #334155', borderRadius: 10, color: '#e2e8f0' }} />
                              <Legend verticalAlign="bottom" height={0} iconType="circle" wrapperStyle={{ fontSize: 11, color: '#94a3b8' }} />
                            </RePieChart>
                          </ResponsiveContainer>
                        </div>
                        <div className="w-full space-y-2.5">
                          {modeData.map((d) => (
                            <div key={d.name} className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-white/[0.02] px-3 py-2">
                              <span className="flex items-center gap-2 text-sm text-gray-300">
                                <span className="h-2.5 w-2.5 rounded-full" style={{ background: d.color }} />
                                {d.name}
                              </span>
                              <span className="text-sm font-semibold text-gray-100">{d.value}</span>
                            </div>
                          ))}
                        </div>
                      </div>
                    )
                  })()}
                </GlassCard>
              </ScrollReveal>
            </div>

            {/* Full session history table -- real rows, not the latest padded out */}
            {history.length > 1 && (
              <ScrollReveal delay={0.24}>
                <GlassCard className="mb-6 overflow-hidden" accent="from-amber-400 to-orange-500">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
                    <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-100">
                      <History className="h-4 w-4 text-amber-300" />
                      Every session on this device
                    </h2>
                    <span className="text-[11px] text-gray-500">{history.length} total</span>
                  </div>
                  <div className="max-h-[320px] overflow-y-auto">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0 bg-[#0a0e1c] text-[11px] uppercase tracking-wide text-gray-500">
                        <tr>
                          <th className="px-4 py-2 text-left font-medium">#</th>
                          <th className="px-4 py-2 text-left font-medium">When</th>
                          <th className="px-4 py-2 text-left font-medium">Mode</th>
                          <th className="px-4 py-2 text-right font-medium">Potholes</th>
                          <th className="px-4 py-2 text-right font-medium">Frames</th>
                          <th className="px-4 py-2 text-right font-medium">Rate</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.05]">
                        {history.slice().reverse().map((s, i) => {
                          const f = Number(s.frames_processed || 0)
                          const p = Number(s.potholes_detected || 0)
                          const rate = f > 0 ? Math.round((p / f) * 100) : 0
                          return (
                            <tr key={i} className="hover:bg-white/[0.02]">
                              <td className="px-4 py-2.5 text-gray-500">{history.length - i}</td>
                              <td className="px-4 py-2.5 text-[12px] text-gray-400">{s.timestamp ? new Date(s.timestamp).toLocaleString() : '—'}</td>
                              <td className="px-4 py-2.5">
                                <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${String(s.mode).toLowerCase() === 'live' ? 'bg-cyan-500/15 text-cyan-300' : 'bg-violet-500/15 text-violet-300'}`}>
                                  {String(s.mode || 'session').toLowerCase() === 'live' ? 'Live' : 'Video'}
                                </span>
                              </td>
                              <td className="px-4 py-2.5 text-right text-gray-200">{p}</td>
                              <td className="px-4 py-2.5 text-right text-gray-400">{f}</td>
                              <td className="px-4 py-2.5 text-right text-gray-400">{rate}%</td>
                            </tr>
                          )
                        })}
                      </tbody>
                    </table>
                  </div>
                </GlassCard>
              </ScrollReveal>
            )}

            <ScrollReveal delay={0.28}>
              <InsightBanner status={roadStatus} rate={detectionRatePercent}
                message={getInsightMessage(detectionRatePercent)} />
            </ScrollReveal>

            <motion.p initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ delay: 0.3 }}
              className="mt-8 text-center text-sm text-gray-500">
              Analytics from sessions run on this device — auto-updates when a new run completes.
            </motion.p>
          </>
        )}
      </div>
    </div>
  )
}
