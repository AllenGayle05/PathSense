import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { PieChart, Zap, Frame, BarChart3, Clock, ShieldCheck, Timer, Gauge, Activity, RefreshCw } from 'lucide-react'
import { ResponsiveContainer, LineChart, Line, Area, XAxis, YAxis, CartesianGrid, Tooltip, BarChart, Bar, Cell } from 'recharts'
import DashboardOrb from '../components/DashboardOrb'

export default function VisionInsights() {
  const [sessionStats, setSessionStats] = useState(null)
  const [error, setError] = useState(false)

  useEffect(() => {
    try {
      // Safely read from localStorage
      const stats = localStorage.getItem('sessionStats')
      if (stats) {
        const parsed = JSON.parse(stats)
        // Handle both array of sessions and single session object for backward compatibility
        const latestSession = Array.isArray(parsed) ? parsed[parsed.length - 1] : parsed
        setSessionStats(latestSession)
      }
    } catch (e) {
      // If parsing fails, just show empty state
      console.warn('Could not parse sessionStats from localStorage')
      setError(false) // Don't show error, just empty state
    }
  }, [])

  // Safe data extraction with fallbacks
  const potholes = sessionStats?.potholes_detected || 0
  const frames = sessionStats?.frames_processed || 0
  const detectionRate = sessionStats?.detection_rate || 0
  const duration = sessionStats?.session_duration || 0
  const timestamp = sessionStats?.timestamp || null
  const mode = String(sessionStats?.mode || 'session').toLowerCase()

  // Calculate detection rate safely
  const detectionRatePercent = frames > 0 ? Math.round((potholes / frames) * 100) : 0
  const detectionRateValue = Number.isFinite(Number(detectionRate)) ? Number(detectionRate) : detectionRatePercent
  const safeFrames = Math.max(0, frames - potholes)
  const avgTimePerDetection = potholes > 0 ? (duration / potholes).toFixed(1) : '0.0'
  const efficiencyScore = Math.max(0, Math.min(100, Math.round((1 - detectionRateValue / 100) * 100)))

  const getRoadStatus = (rate) => {
    if (rate < 10) {
      return {
        label: 'SAFE',
        subtitle: 'Based on detection rate',
        badgeClass: 'text-emerald-300',
        glowClass: 'from-emerald-500/25 via-emerald-400/10 to-transparent',
        borderClass: 'border-emerald-500/40',
      }
    }
    if (rate <= 30) {
      return {
        label: 'MODERATE',
        subtitle: 'Based on detection rate',
        badgeClass: 'text-yellow-300',
        glowClass: 'from-yellow-500/25 via-amber-400/10 to-transparent',
        borderClass: 'border-yellow-500/40',
      }
    }
    return {
      label: 'UNSAFE',
      subtitle: 'Based on detection rate',
      badgeClass: 'text-red-300',
      glowClass: 'from-red-500/25 via-rose-400/10 to-transparent',
      borderClass: 'border-red-500/40',
    }
  }

  const roadStatus = getRoadStatus(detectionRateValue)

  const getInsightMessage = (rate) => {
    if (rate < 10) return 'Safe walking conditions detected.'
    if (rate <= 30) return 'Moderate pothole presence. Proceed with caution.'
    return 'High risk path detected. Immediate caution required.'
  }

  const formatLastUpdated = (value) => {
    try {
      if (!value) return 'Just now'
      const date = new Date(value)
      if (Number.isNaN(date.getTime())) return 'Just now'
      return date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
    } catch (e) {
      return 'Just now'
    }
  }

  const modeLabel = mode === 'live' ? 'Live' : mode === 'video' ? 'Video' : 'Session'

  const buildTrendData = (totalFrames, totalPotholes) => {
    const points = Math.max(12, Math.min(200, totalFrames || 40))

    // Generate lightweight weighted frame counts and smooth with rolling average.
    const weights = Array.from({ length: points }, (_, idx) => {
      const waveA = Math.sin(idx / 8) + 1.25
      const waveB = Math.cos(idx / 13) + 1.1
      return Math.max(0.2, waveA + waveB)
    })
    const weightSum = weights.reduce((acc, val) => acc + val, 0)

    const perFrame = weights.map((w) => (weightSum > 0 ? (totalPotholes * w) / weightSum : 0))

    let cumulative = 0
    const cumulativeSeries = perFrame.map((v) => {
      cumulative += v
      return cumulative
    })

    const smoothed = cumulativeSeries.map((_, idx, arr) => {
      const start = Math.max(0, idx - 2)
      const slice = arr.slice(start, idx + 1)
      const avg = slice.reduce((acc, val) => acc + val, 0) / slice.length
      return Number(avg.toFixed(2))
    })

    return smoothed.map((trend, idx) => ({
      frame: idx + 1,
      trend,
    }))
  }

  const trendChartData = buildTrendData(frames, potholes)
  const trendMax = Math.max(1, ...trendChartData.map((item) => item.trend || 0))

  // Format duration
  const formatDuration = (seconds) => {
    if (!seconds) return '0:00'
    const mins = Math.floor(seconds / 60)
    const secs = Math.floor(seconds % 60)
    return `${mins}:${secs.toString().padStart(2, '0')}`
  }

  const cards = [
    {
      label: 'Potholes Detected',
      value: potholes,
      icon: Zap,
      color: 'from-blue-500 to-cyan-400',
    },
    {
      label: 'Frames Processed',
      value: frames,
      icon: Frame,
      color: 'from-purple-500 to-pink-400',
    },
    {
      label: 'Detection Rate',
      value: `${detectionRatePercent}%`,
      icon: BarChart3,
      color: 'from-green-500 to-emerald-400',
    },
    {
      label: 'Session Duration',
      value: formatDuration(duration),
      icon: Clock,
      color: 'from-orange-500 to-red-400',
    },
  ]

  return (
    <div className="pt-16 min-h-screen">
      <div className="max-w-6xl mx-auto px-4 py-12 relative">
        <DashboardOrb />

        <div className="relative z-10">
          {/* Header */}
          <motion.div
            className="text-center mb-12"
            initial={{ opacity: 0, y: -20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: 'easeOut' }}
          >
            <h1 className="mb-4">Vision Insights</h1>
            <motion.p
              className="text-lg"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.2, duration: 0.6 }}
            >
              Smart Analytics for Road Safety
            </motion.p>
          </motion.div>

          {/* Empty State */}
          {!sessionStats ? (
            <motion.div
              className="card p-12 text-center mb-12 border border-gray-600"
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.6 }}
            >
              <div className="text-gray-400 mb-4">
                <PieChart className="w-16 h-16 mx-auto opacity-50" />
              </div>
              <h3 className="text-xl font-semibold text-gray-300 mb-2">No Session Data Available</h3>
              <p className="text-gray-400">
                Run video detection to collect session analytics. Data will appear here automatically.
              </p>
            </motion.div>
          ) : (
            <>
              {/* Stats Grid */}
              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-5 gap-6 mb-8">
                {cards.map((card, idx) => {
                  const Icon = card.icon
                  return (
                    <motion.div
                      key={idx}
                      className="card p-6 min-h-[136px] border border-gray-600 hover:border-cyan-500/50 transition-colors"
                      initial={{ opacity: 0, y: 20 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: idx * 0.1, duration: 0.6 }}
                    >
                      <div className="flex items-center justify-between h-full gap-6">
                        <div>
                          <p className="text-gray-400 text-sm font-medium">{card.label}</p>
                          <h3 className={`text-3xl font-bold mt-2 bg-gradient-to-r ${card.color} bg-clip-text text-transparent`}>
                            {card.value}
                          </h3>
                        </div>
                        <div className={`p-3 bg-gradient-to-br ${card.color} rounded-lg`}>
                          <Icon className="w-6 h-6 text-white" />
                        </div>
                      </div>
                    </motion.div>
                  )
                })}

                <motion.div
                  className={`card p-6 min-h-[136px] border ${roadStatus.borderClass} overflow-hidden xl:col-span-1 relative`}
                  initial={{ opacity: 0, y: 20 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.45, duration: 0.6 }}
                >
                  <div className={`absolute inset-0 bg-gradient-to-br ${roadStatus.glowClass} pointer-events-none`} />
                  <div className="relative z-10">
                    <div className="flex items-center justify-between mb-4">
                      <p className="text-gray-300 text-sm font-medium">Road Status</p>
                      <ShieldCheck className={`w-5 h-5 ${roadStatus.badgeClass}`} />
                    </div>
                    <h3 className={`text-3xl font-bold tracking-wide ${roadStatus.badgeClass}`}>{roadStatus.label}</h3>
                    <p className="text-xs text-gray-400 mt-2">{roadStatus.subtitle}</p>
                  </div>
                </motion.div>
              </div>

              <motion.div
                className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4 mb-8"
                initial={{ opacity: 0, y: 12 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.35, duration: 0.5 }}
              >
                <div className="card p-4 border border-gray-700">
                  <div className="flex items-center gap-2 text-gray-400 text-xs uppercase tracking-wide mb-2">
                    <Timer className="w-4 h-4" />
                    Avg Time per Detection
                  </div>
                  <p className="text-lg font-semibold text-cyan-300">{avgTimePerDetection}s</p>
                </div>
                <div className="card p-4 border border-gray-700">
                  <div className="flex items-center gap-2 text-gray-400 text-xs uppercase tracking-wide mb-2">
                    <Gauge className="w-4 h-4" />
                    Efficiency Score
                  </div>
                  <p className="text-lg font-semibold text-emerald-300">{efficiencyScore}%</p>
                </div>
                <div className="card p-4 border border-gray-700">
                  <div className="flex items-center gap-2 text-gray-400 text-xs uppercase tracking-wide mb-2">
                    <Activity className="w-4 h-4" />
                    Detection Mode
                  </div>
                  <p className="text-lg font-semibold text-violet-300">{modeLabel}</p>
                </div>
                <div className="card p-4 border border-gray-700">
                  <div className="flex items-center gap-2 text-gray-400 text-xs uppercase tracking-wide mb-2">
                    <RefreshCw className="w-4 h-4" />
                    Last Updated
                  </div>
                  <p className="text-lg font-semibold text-amber-300">{formatLastUpdated(timestamp)}</p>
                </div>
              </motion.div>

              {/* Chart Section (Fallback Design) */}
              <motion.div
                className="card p-8 border border-gray-600"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.4, duration: 0.6 }}
              >
                <h2 className="text-xl font-semibold mb-6 flex items-center gap-2">
                  <PieChart className="w-5 h-5 text-cyan-400" />
                  Detection Overview
                </h2>

                <div className="flex flex-col md:flex-row items-center gap-8">
                  {/* Simple Pie Chart Representation */}
                  <div className="flex-1 flex justify-center">
                    {(() => {
                      try {
                        return (
                          <div className="relative w-52 h-52">
                            <motion.div
                              className="absolute inset-2 rounded-full bg-cyan-400/10 blur-2xl"
                              animate={{ opacity: [0.35, 0.7, 0.35] }}
                              transition={{ duration: 2.2, repeat: Infinity, ease: 'easeInOut' }}
                            />
                            <svg viewBox="0 0 100 100" className="w-full h-full">
                              <circle cx="50" cy="50" r="40" fill="none" stroke="#1f2937" strokeWidth="8" />
                              <motion.circle
                                cx="50"
                                cy="50"
                                r="40"
                                fill="none"
                                stroke="#06b6d4"
                                strokeWidth="8"
                                strokeDasharray={251.2}
                                strokeDashoffset={251.2 - Math.max(0, Math.min(251.2, (detectionRatePercent / 100) * 251.2))}
                                strokeLinecap="round"
                                transform="rotate(-90 50 50)"
                                initial={{ strokeDashoffset: 251.2 }}
                                animate={{ strokeDashoffset: 251.2 - Math.max(0, Math.min(251.2, (detectionRatePercent / 100) * 251.2)) }}
                                transition={{ duration: 1.2, ease: 'easeOut' }}
                              />
                            </svg>
                            <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                              <div className="text-4xl font-extrabold text-cyan-300 leading-none">{detectionRatePercent}%</div>
                              <div className={`text-sm font-bold tracking-wide mt-1 ${roadStatus.badgeClass}`}>{roadStatus.label}</div>
                            </div>
                          </div>
                        )
                      } catch (e) {
                        return (
                          <div className="text-sm text-gray-300 bg-slate-900/40 border border-gray-700 rounded-lg px-4 py-3">
                            Detection rate: {detectionRatePercent}%
                          </div>
                        )
                      }
                    })()}
                  </div>

                  {/* Stats Summary */}
                  <div className="flex-1">
                    <div className="space-y-4">
                      <div className="flex justify-between items-center pb-3 border-b border-gray-700">
                        <span className="text-gray-400">Total Potholes</span>
                        <span className="text-lg font-semibold text-cyan-400">{potholes}</span>
                      </div>
                      <div className="flex justify-between items-center pb-3 border-b border-gray-700">
                        <span className="text-gray-400">Frames Analyzed</span>
                        <span className="text-lg font-semibold text-purple-400">{frames}</span>
                      </div>
                      <div className="flex justify-between items-center pb-3 border-b border-gray-700">
                        <span className="text-gray-400">Session Time</span>
                        <span className="text-lg font-semibold text-green-400">{formatDuration(duration)}</span>
                      </div>
                      <div className="flex justify-between items-center pt-3">
                        <span className="text-gray-400">Avg. Time per Detection</span>
                        <span className="text-lg font-semibold text-orange-400">
                          {potholes > 0 ? (duration / potholes).toFixed(1) : '0.0'}s
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </motion.div>

              <motion.div
                className="card p-8 border border-gray-600 mt-8"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.48, duration: 0.6 }}
              >
                <h2 className="text-xl font-semibold mb-6">Potholes vs Safe Frames</h2>
                {(() => {
                  try {
                    const maxValue = Math.max(1, potholes, safeFrames)
                    const potholeWidth = `${Math.max(6, Math.round((potholes / maxValue) * 100))}%`
                    const safeWidth = `${Math.max(6, Math.round((safeFrames / maxValue) * 100))}%`
                    return (
                      <div className="space-y-5">
                        <div>
                          <div className="flex justify-between text-sm text-gray-300 mb-2">
                            <span>Potholes</span>
                            <span>{potholes}</span>
                          </div>
                          <div className="h-3 rounded-full bg-slate-800 overflow-hidden">
                            <div className="h-full rounded-full bg-gradient-to-r from-rose-500 to-red-400" style={{ width: potholeWidth }} />
                          </div>
                        </div>
                        <div>
                          <div className="flex justify-between text-sm text-gray-300 mb-2">
                            <span>Safe Frames</span>
                            <span>{safeFrames}</span>
                          </div>
                          <div className="h-3 rounded-full bg-slate-800 overflow-hidden">
                            <div className="h-full rounded-full bg-gradient-to-r from-emerald-500 to-green-400" style={{ width: safeWidth }} />
                          </div>
                        </div>
                      </div>
                    )
                  } catch (e) {
                    return (
                      <div className="text-sm text-gray-300 space-y-1">
                        <p>Potholes: {potholes}</p>
                        <p>Safe Frames: {safeFrames}</p>
                      </div>
                    )
                  }
                })()}
              </motion.div>

              <motion.div
                className="card p-8 border border-gray-600 mt-8"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.52, duration: 0.6 }}
              >
                <h2 className="text-xl font-semibold mb-6">Detection Trend Over Time</h2>
                {(() => {
                  try {
                    const distributionData = [
                      { name: 'Potholes', value: potholes, color: '#ef4444' },
                      { name: 'Safe Frames', value: safeFrames, color: '#22c55e' },
                    ]
                    return (
                      <div className="w-full overflow-hidden rounded-xl border border-cyan-500/20 bg-slate-900/30 p-4">
                        <div className="h-[260px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <LineChart data={trendChartData} margin={{ top: 8, right: 10, left: 0, bottom: 6 }}>
                              <defs>
                                <linearGradient id="multiColorGradient" x1="0" y1="0" x2="1" y2="0">
                                  <stop offset="0%" stopColor="#22d3ee" />
                                  <stop offset="25%" stopColor="#3b82f6" />
                                  <stop offset="50%" stopColor="#8b5cf6" />
                                  <stop offset="75%" stopColor="#ec4899" />
                                  <stop offset="100%" stopColor="#f97316" />
                                </linearGradient>
                                <linearGradient id="areaGradient" x1="0" y1="0" x2="0" y2="1">
                                  <stop offset="5%" stopColor="#22d3ee" stopOpacity={0.8} />
                                  <stop offset="95%" stopColor="#0f172a" stopOpacity={0} />
                                </linearGradient>
                              </defs>

                              <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" />
                              <XAxis
                                dataKey="frame"
                                tickLine={false}
                                axisLine={false}
                                tick={{ fill: '#94a3b8', fontSize: 11 }}
                                minTickGap={36}
                              />
                              <YAxis
                                tickLine={false}
                                axisLine={false}
                                tick={{ fill: '#94a3b8', fontSize: 11 }}
                                width={36}
                                domain={[0, 'auto']}
                              />
                              <Tooltip
                                cursor={{ stroke: '#22d3ee', strokeOpacity: 0.25 }}
                                contentStyle={{
                                  background: '#0f172a',
                                  border: '1px solid #334155',
                                  borderRadius: '10px',
                                  color: '#e2e8f0',
                                }}
                                formatter={(value) => [Number(value).toFixed(2), 'Trend']}
                                labelFormatter={(label) => `Frame ${label}`}
                              />
                              <Area type="monotone" dataKey="trend" stroke="none" fill="url(#areaGradient)" />
                              <Line
                                type="monotone"
                                dataKey="trend"
                                stroke="url(#multiColorGradient)"
                                strokeWidth={3}
                                dot={false}
                                activeDot={{ r: 6, stroke: '#fff', strokeWidth: 2 }}
                                style={{
                                  filter: 'drop-shadow(0 0 10px #22d3ee) drop-shadow(0 0 20px #8b5cf6)',
                                }}
                              />
                            </LineChart>
                          </ResponsiveContainer>
                        </div>
                        <div className="mt-3 flex items-center justify-between text-xs text-gray-400">
                          <span>Frame 1</span>
                          <span>Max trend value: {trendMax.toFixed(2)}</span>
                          <span>Frame {trendChartData.length}</span>
                        </div>

                        <div className="mt-6">
                          <h3 className="text-sm font-semibold text-gray-200 mb-3">Detection Distribution</h3>
                          <div className="h-[160px] w-full">
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart data={distributionData} margin={{ top: 8, right: 10, left: 0, bottom: 6 }}>
                                <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
                                <XAxis dataKey="name" tickLine={false} axisLine={false} tick={{ fill: '#94a3b8', fontSize: 12 }} />
                                <YAxis tickLine={false} axisLine={false} tick={{ fill: '#94a3b8', fontSize: 11 }} width={34} />
                                <Tooltip
                                  cursor={{ fill: 'rgba(30,41,59,0.25)' }}
                                  contentStyle={{
                                    background: '#0f172a',
                                    border: '1px solid #334155',
                                    borderRadius: '10px',
                                    color: '#e2e8f0',
                                  }}
                                />
                                <Bar dataKey="value" radius={[8, 8, 0, 0]}>
                                  {distributionData.map((entry) => (
                                    <Cell
                                      key={entry.name}
                                      fill={entry.color}
                                      style={{ color: entry.color, filter: 'drop-shadow(0 0 8px currentColor)' }}
                                    />
                                  ))}
                                </Bar>
                              </BarChart>
                            </ResponsiveContainer>
                          </div>
                        </div>
                      </div>
                    )
                  } catch (e) {
                    return (
                      <div className="text-sm text-gray-300">
                        Trend data unavailable. Estimated frames: {trendChartData.length}, Max trend value: {trendMax.toFixed(2)}
                      </div>
                    )
                  }
                })()}
              </motion.div>

              <motion.div
                className="card p-8 border border-gray-600 mt-8"
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.56, duration: 0.6 }}
              >
                <h2 className="text-xl font-semibold mb-6">Frame Safety Distribution</h2>
                {(() => {
                  try {
                    const total = Math.max(1, frames)
                    const safePct = Math.max(0, Math.min(100, Math.round((safeFrames / total) * 100)))
                    const potholePct = Math.max(0, Math.min(100, 100 - safePct))
                    return (
                      <div>
                        <div className="h-6 rounded-full overflow-hidden bg-slate-800 border border-gray-700 flex">
                          <div className="h-full bg-gradient-to-r from-emerald-500 to-green-400" style={{ width: `${safePct}%` }} />
                          <div className="h-full bg-gradient-to-r from-rose-500 to-red-400" style={{ width: `${potholePct}%` }} />
                        </div>
                        <div className="mt-4 grid grid-cols-1 sm:grid-cols-2 gap-3 text-sm">
                          <div className="flex items-center justify-between bg-slate-900/35 border border-gray-700 rounded-lg px-3 py-2">
                            <span className="text-gray-300">Safe Frames</span>
                            <span className="text-emerald-300 font-semibold">{safeFrames} ({safePct}%)</span>
                          </div>
                          <div className="flex items-center justify-between bg-slate-900/35 border border-gray-700 rounded-lg px-3 py-2">
                            <span className="text-gray-300">Pothole Frames</span>
                            <span className="text-rose-300 font-semibold">{potholes} ({potholePct}%)</span>
                          </div>
                        </div>
                      </div>
                    )
                  } catch (e) {
                    return (
                      <div className="text-sm text-gray-300">
                        Safe Frames: {safeFrames} | Pothole Frames: {potholes}
                      </div>
                    )
                  }
                })()}
              </motion.div>

              <motion.div
                className="card p-6 border border-gray-700 mt-8 text-center"
                initial={{ opacity: 0, y: 16 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.55, duration: 0.6 }}
              >
                <p className="text-lg md:text-xl font-semibold text-gray-200">{getInsightMessage(detectionRateValue)}</p>
              </motion.div>

              {/* Footer Info */}
              <motion.p
                className="text-center text-gray-400 text-sm mt-8"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                transition={{ delay: 0.5, duration: 0.6 }}
              >
                Analytics data from last session • Auto-updates when new detection runs
              </motion.p>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
