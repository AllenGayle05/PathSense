import { useEffect, useMemo, useState } from 'react'
import { motion } from 'framer-motion'
import {
  PieChart, Zap, Frame, BarChart3, Clock, ShieldCheck, Timer, Gauge,
  TrendingUp, History,
} from 'lucide-react'
import {
  ResponsiveContainer, LineChart, Line, Area, AreaChart, XAxis, YAxis,
  CartesianGrid, Tooltip, PieChart as RePieChart, Pie, Cell, Legend,
} from 'recharts'
import ScrollReveal from '../components/ScrollReveal'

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
      {accent && <div className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${accent} opacity-60`} />}
      {children}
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

  const getRoadStatus = (rate) => {
    if (rate < 10) return { label: 'SAFE', badgeClass: 'text-emerald-300', glowClass: 'from-emerald-500/25 via-emerald-400/10 to-transparent', borderClass: 'border-emerald-500/40' }
    if (rate <= 30) return { label: 'MODERATE', badgeClass: 'text-yellow-300', glowClass: 'from-yellow-500/25 via-amber-400/10 to-transparent', borderClass: 'border-yellow-500/40' }
    return { label: 'UNSAFE', badgeClass: 'text-red-300', glowClass: 'from-red-500/25 via-rose-400/10 to-transparent', borderClass: 'border-red-500/40' }
  }
  const roadStatus = getRoadStatus(detectionRatePercent)

  const getInsightMessage = (rate) => {
    if (rate < 10) return 'Safe walking conditions detected.'
    if (rate <= 30) return 'Moderate pothole presence. Proceed with caution.'
    return 'High risk path detected. Immediate caution required.'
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
    { label: 'Potholes Detected', value: potholes, icon: Zap, color: 'from-blue-500 to-cyan-400' },
    { label: 'Frames Processed', value: frames, icon: Frame, color: 'from-purple-500 to-pink-400' },
    { label: 'Detection Rate', value: `${detectionRatePercent}%`, icon: BarChart3, color: 'from-green-500 to-emerald-400' },
    { label: 'Session Duration', value: formatDuration(duration), icon: Clock, color: 'from-orange-500 to-red-400' },
  ]

  return (
    <div className="relative min-h-screen overflow-hidden">
      <div className="absolute inset-0 -z-10 bg-[#060912]" />
      <div className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute left-1/2 top-[-16%] h-[640px] w-[1000px] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(168,85,247,0.12),transparent_65%)]" />
        <div className="absolute -right-40 top-1/3 h-[500px] w-[500px] rounded-full bg-[radial-gradient(circle,rgba(56,189,248,0.10),transparent_65%)]" />
      </div>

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
            <p className="text-gray-400">Smart analytics for road safety, drawn from sessions actually run on this device.</p>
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
              <div className="mb-6 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-5">
                {cards.map((card, idx) => {
                  const Icon = card.icon
                  return (
                    <div key={idx} className="relative min-h-[136px] overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] p-6 transition hover:border-white/15 hover:bg-white/[0.045]">
                      <div className="flex h-full items-center justify-between gap-6">
                        <div>
                          <p className="text-sm font-medium text-gray-400">{card.label}</p>
                          <h3 className={`mt-2 bg-gradient-to-r ${card.color} bg-clip-text text-3xl font-bold text-transparent`}>{card.value}</h3>
                        </div>
                        <div className={`rounded-lg bg-gradient-to-br ${card.color} p-3`}>
                          <Icon className="h-6 w-6 text-white" />
                        </div>
                      </div>
                    </div>
                  )
                })}
                <div className={`relative min-h-[136px] overflow-hidden rounded-2xl border ${roadStatus.borderClass} bg-white/[0.025] p-6`}>
                  <div className={`pointer-events-none absolute inset-0 bg-gradient-to-br ${roadStatus.glowClass}`} />
                  <div className="relative z-10">
                    <div className="mb-4 flex items-center justify-between">
                      <p className="text-sm font-medium text-gray-300">Road Status</p>
                      <ShieldCheck className={`h-5 w-5 ${roadStatus.badgeClass}`} />
                    </div>
                    <h3 className={`text-3xl font-bold tracking-wide ${roadStatus.badgeClass}`}>{roadStatus.label}</h3>
                    <p className="mt-2 text-xs text-gray-400">Based on this session's detection rate</p>
                  </div>
                </div>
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
              <GlassCard className="p-6 text-center" accent="from-cyan-400 to-violet-500">
                <p className="text-lg font-semibold text-gray-200 md:text-xl">{getInsightMessage(detectionRatePercent)}</p>
              </GlassCard>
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
