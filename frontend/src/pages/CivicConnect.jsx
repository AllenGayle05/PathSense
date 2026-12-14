import { useEffect, useMemo, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  Download, Mail, FileText, MapPin, ShieldAlert, History, Building2,
  ArrowRight, Layers, ClipboardList, AlertTriangle,
} from 'lucide-react'
import ScrollReveal from '../components/ScrollReveal'
import { fetchMemoryStats, fetchHazards, exportUrl } from '../api/memoryApi'
import AmbientBackdrop from '../components/AmbientBackdrop'
import AccentLine, { SectionRule } from '../components/ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'

/**
 * Civic Connect: turns what PathSense has actually recorded into something a
 * road authority could be handed.
 *
 * Two real sources feed it, and nothing here is synthesised:
 *
 *   session history   every Live Webcam / Upload Video run this browser has
 *                     completed, read verbatim from localStorage. Earlier
 *                     versions of this page took only the latest run and then
 *                     generated four more rows around it with made-up offsets
 *                     -- entries for sessions that never happened. That has
 *                     been removed; every row shown or exported is a session
 *                     that actually ran.
 *
 *   Path Memory       the real, located hazard database (backend/pathmemory),
 *                     the same one Path Memory itself reads. A civic report is
 *                     naturally about *where* hazards are, which session
 *                     counters alone cannot say -- this is what makes the page
 *                     more than a restatement of Vision Insights.
 */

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

function csvCell(value) {
  const s = String(value ?? '')
  return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s
}

function downloadText(filename, text, mime) {
  const blob = new Blob([text], { type: mime })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

function GlassCard({ children, className = '', accent }) {
  return (
    <div className={`relative overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] p-6 ${className}`}>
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

/** Counts up from 0 to `target` once, on mount or whenever target changes. */
function useCountUp(target, durationMs = 900) {
  const [value, setValue] = useState(0)
  const raf = useRef(null)
  useEffect(() => {
    const n = Number(target) || 0
    const t0 = performance.now()
    const from = 0
    cancelAnimationFrame(raf.current)
    const tick = (now) => {
      const p = Math.min(1, (now - t0) / durationMs)
      const eased = 1 - (1 - p) * (1 - p) // ease-out
      setValue(Math.round(from + (n - from) * eased))
      if (p < 1) raf.current = requestAnimationFrame(tick)
    }
    raf.current = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf.current)
  }, [target, durationMs])
  return value
}

/**
 * A live-report strip in place of a row of stat boxes -- Path Memory now
 * owns "boxes" as a radial gauge and Vision Insights owns them as a card
 * grid, so this reads as a ticker instead: one bar, a live pulse, numbers
 * that count up to the real total on load rather than four separate tiles.
 * The counted-up figure is always the real value from `totals` / `memStats`
 * -- the animation is purely how it arrives on screen, not a different
 * number from what the rest of the page reports.
 */
function LiveReportStrip({ items }) {
  return (
    <div className="relative overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025]">
      <motion.div
        className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent via-emerald-400 to-transparent"
        animate={{ backgroundPositionX: ['0%', '200%'] }}
        transition={{ duration: 3, repeat: Infinity, ease: 'linear' }}
        style={{ backgroundSize: '50% 100%' }}
      />
      <div className="flex flex-wrap items-stretch divide-y divide-white/[0.06] sm:divide-y-0 sm:divide-x">
        <div className="flex items-center gap-2 px-5 py-4">
          <span className="relative flex h-2 w-2">
            <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
            <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
          </span>
          <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-emerald-300">Live</span>
        </div>
        {items.map((it) => <LiveReportStat key={it.label} item={it} />)}
      </div>
    </div>
  )
}

/**
 * One ticker slot. Split out from LiveReportStrip so useCountUp is called
 * from a component with a stable identity per item (via the `key` on the
 * caller) rather than inside a .map() callback in the parent -- calling a
 * hook from within an array callback works only by coincidence of a fixed
 * array length, and breaks the moment that stops being true.
 */
function LiveReportStat({ item }) {
  const Icon = item.icon
  const animated = useCountUp(typeof item.value === 'number' ? item.value : 0)
  const display = typeof item.value === 'number' ? animated : item.value
  return (
    <div className="flex flex-1 items-center gap-3 px-5 py-4">
      <div className={`shrink-0 rounded-lg bg-gradient-to-br ${item.accent} p-2 shadow-lg`}>
        <Icon className="h-4 w-4 text-white" />
      </div>
      <div className="min-w-0">
        <p className={`bg-gradient-to-r ${item.accent} bg-clip-text text-2xl font-bold leading-none text-transparent`}>
          {display}
        </p>
        <p className="mt-1 truncate text-[11px] text-gray-500">{item.label}</p>
      </div>
    </div>
  )
}

const T = PAGE_THEME.civic

export default function CivicConnect() {
  const [sessions, setSessions] = useState([])
  const [memStats, setMemStats] = useState(null)
  const [topHazards, setTopHazards] = useState([])
  const [memError, setMemError] = useState('')
  // What the last "save report" click actually did, so the button can never
  // look like it did nothing.
  const [reportNote, setReportNote] = useState(null)

  // Whether everything Path Memory currently holds is controlled test data.
  // Read off the records' own `source`, never assumed.
  const controlledDemo = useMemo(() => {
    if (!topHazards.length) return false
    return topHazards.every(
      (h) => h.source === 'stationary_test' || h.source === 'verification')
  }, [topHazards])

  useEffect(() => {
    setSessions(loadSessionHistory())
  }, [])

  useEffect(() => {
    fetchMemoryStats().then(setMemStats).catch(() => setMemStats(null))
    fetchHazards({ order: 'severity', limit: 8, status: 'active' })
      .then((r) => setTopHazards(r.hazards || []))
      .catch(() => setMemError('Path Memory is unreachable right now.'))
  }, [])

  const totals = useMemo(() => {
    const potholes = sessions.reduce((a, s) => a + Number(s.potholes_detected || 0), 0)
    const frames = sessions.reduce((a, s) => a + Number(s.frames_processed || 0), 0)
    const duration = sessions.reduce((a, s) => a + Number(s.session_duration || 0), 0)
    const rate = frames > 0 ? Math.round((potholes / frames) * 100) : 0
    return { potholes, frames, duration, rate, count: sessions.length }
  }, [sessions])

  const rows = useMemo(
    () =>
      sessions
        .map((s, idx) => {
          const frames = Number(s.frames_processed || 0)
          const potholes = Number(s.potholes_detected || 0)
          const rate = frames > 0 ? Math.round((potholes / frames) * 100) : 0
          return {
            idx,
            id: `PS-${String(idx + 1).padStart(3, '0')}`,
            when: s.timestamp ? new Date(s.timestamp) : null,
            mode: String(s.mode || 'session').toLowerCase() === 'live' ? 'Live' : 'Upload',
            potholes,
            frames,
            rate,
            duration: Number(s.session_duration || 0),
          }
        })
        .sort((a, b) => (b.when?.getTime() || 0) - (a.when?.getTime() || 0)),
    [sessions]
  )

  const handleDownloadSessionsCsv = () => {
    if (rows.length === 0) return
    const headers = ['Report ID', 'Recorded at', 'Mode', 'Potholes detected', 'Frames processed', 'Detection rate (%)', 'Duration (s)']
    const lines = [headers.join(',')].concat(
      rows.map((r) =>
        [r.id, r.when ? r.when.toISOString() : '', r.mode, r.potholes, r.frames, r.rate, r.duration]
          .map(csvCell).join(',')
      )
    )
    downloadText('pathsense_session_history.csv', lines.join('\n'), 'text/csv;charset=utf-8;')
  }

  /** The report body, from the same real totals the page displays. */
  const buildReportText = () => {
    const lines = [
      'PathSense — Road Condition Summary',
      `Generated ${new Date().toISOString()}`,
      '',
      `Sessions recorded on this device: ${totals.count}`,
      `Total potholes detected: ${totals.potholes}`,
      `Total frames analysed: ${totals.frames}`,
      `Combined detection rate: ${totals.rate}%`,
    ]
    if (memStats) {
      lines.push(
        '',
        'Path Memory (located hazards):',
        `  Remembered hazards: ${memStats.total_hazards ?? 0}`,
        `  Currently active: ${memStats.active ?? 0}`,
        `  High severity: ${memStats.high_severity ?? 0}`
      )
    }
    if (topHazards.length) {
      lines.push('', 'Highest-severity active hazards:')
      topHazards.slice(0, 5).forEach((h) => {
        lines.push(`  - ${h.label} · ${h.severity_band} severity · lat ${h.lat?.toFixed(5)}, lon ${h.lon?.toFixed(5)}`)
      })
    }
    if (controlledDemo) {
      lines.push(
        '',
        'NOTE: the hazard records in this report are controlled demonstration',
        'data (source = stationary_test), not field observations.'
      )
    }
    lines.push(
      '',
      'Produced by PathSense, a research prototype. PathSense does not transmit',
      'anything: this file was written on the device that generated it.'
    )
    return lines.join('\n')
  }

  /**
   * Save the report, and offer a pre-filled draft as a convenience.
   *
   * This used to be `window.location.href = 'mailto:…'` alone. When the
   * operating system has no registered mail handler -- common on a machine
   * without a desktop mail client -- that navigation is dropped silently: no
   * draft, no error, no feedback, which is why the button read as dead. A long
   * report can also exceed a handler's URL length limit and be truncated
   * without warning.
   *
   * The file is now written first, through the same `downloadText` helper the
   * CSV export already uses, so the action always produces something real. The
   * mail draft is then attempted as an extra, and the UI states plainly what
   * happened. Nothing is sent by PathSense.
   */
  const handleSendEmail = () => {
    const text = buildReportText()
    const filename = 'pathsense_road_condition_report.txt'
    downloadText(filename, text, 'text/plain;charset=utf-8;')

    let draftOpened = false
    try {
      const mailto = `mailto:?subject=${encodeURIComponent('PathSense road condition report')}`
        + `&body=${encodeURIComponent(text.slice(0, 1500))}`
      draftOpened = Boolean(window.open(mailto, '_blank'))
    } catch {
      draftOpened = false
    }
    setReportNote({
      filename,
      draftOpened,
      at: new Date(),
    })
  }

  const isEmpty = rows.length === 0

  return (
    <div className="relative min-h-screen overflow-hidden">
      <AmbientBackdrop theme={T} />

      <div className="mx-auto max-w-6xl px-6 pb-24 pt-28">
        <ScrollReveal>
          <div className="mx-auto mb-12 max-w-2xl text-center">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-emerald-400/25 bg-emerald-500/10 px-3.5 py-1.5">
              <Building2 className="h-3.5 w-3.5 text-emerald-300" />
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-emerald-200">
                Civic reporting
              </span>
            </div>
            <h1 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">
              Civic Connect
            </h1>
            <p className="text-gray-400">
              Everything PathSense has actually recorded on this device — session history
              and located hazards from Path Memory — packaged as something a road
              authority could act on. Export is the whole feature: PathSense transmits
              nothing on its own, and no report here has been submitted to anyone.
            </p>
          </div>
        </ScrollReveal>

        {/* Totals across real sessions, as a live ticker rather than four boxes */}
        <ScrollReveal delay={0.05}>
          <div className="mb-6">
            <LiveReportStrip items={[
              { icon: History, label: 'Sessions recorded', value: totals.count, accent: 'from-emerald-400 to-teal-500' },
              { icon: ShieldAlert, label: 'Potholes detected', value: totals.potholes, accent: 'from-cyan-400 to-blue-500' },
              { icon: Layers, label: 'Frames analysed', value: totals.frames, accent: 'from-violet-400 to-fuchsia-500' },
              { icon: MapPin, label: 'Remembered hazards', value: memStats?.total_hazards ?? 0, accent: 'from-amber-400 to-orange-500' },
            ]} />
            <p className="mt-2 text-center text-[11px] text-gray-600">
              {totals.rate}% combined detection rate
              {memStats ? ` · ${memStats.active ?? 0} hazards currently active` : ''}
            </p>
          </div>
        </ScrollReveal>

        {isEmpty ? (
          <ScrollReveal delay={0.1}>
            <GlassCard className="py-16 text-center">
              <FileText className="mx-auto mb-4 h-12 w-12 text-gray-600" />
              <h3 className="mb-2 text-xl font-semibold text-gray-200">No sessions recorded yet</h3>
              <p className="mx-auto mb-6 max-w-md text-sm text-gray-400">
                Run a Live Webcam session or process an uploaded video first — this page
                reports on real runs only, never placeholder data.
              </p>
              <div className="flex flex-wrap justify-center gap-3">
                <Link to="/webcam" className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-violet-600 px-5 py-2.5 text-sm font-semibold text-white">
                  Start Live Camera <ArrowRight className="h-4 w-4" />
                </Link>
                <Link to="/upload" className="inline-flex items-center gap-2 rounded-xl border border-white/12 bg-white/[0.04] px-5 py-2.5 text-sm font-semibold text-gray-200">
                  Upload a Video
                </Link>
              </div>
            </GlassCard>
          </ScrollReveal>
        ) : (
          <>
            {/* Actions */}
            <ScrollReveal delay={0.1}>
              <GlassCard className="mb-6" accent="from-emerald-400 to-teal-500">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div>
                    <h2 className="flex items-center gap-2 text-base font-semibold text-gray-100">
                      <ClipboardList className="h-4 w-4 text-emerald-300" />
                      Send this to an authority
                    </h2>
                    <p className="mt-1 text-[12px] text-gray-500">
                      The report is composed from the real totals above and the highest-severity
                      hazards Path Memory currently holds. Saving writes a text file to your
                      device and, if a mail client is registered, opens a draft with no recipient
                      set. <span className="text-gray-400">PathSense sends nothing itself and has
                      not contacted any authority.</span>
                    </p>
                    {controlledDemo && (
                      <p className="mt-1.5 text-[12px] text-violet-300">
                        The hazard records currently in the database are controlled
                        demonstration data (source = stationary_test), not field
                        observations. Do not send them to a real authority.
                      </p>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-3">
                    <button onClick={handleDownloadSessionsCsv}
                      className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-500 px-4 py-2.5 text-sm font-semibold text-white hover:opacity-90">
                      <Download className="h-4 w-4" /> Session history CSV
                    </button>
                    <a href={exportUrl({ fmt: 'csv' })}
                      className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 px-4 py-2.5 text-sm font-semibold text-white hover:opacity-90">
                      <MapPin className="h-4 w-4" /> Hazard locations CSV
                    </a>
                    <button onClick={handleSendEmail}
                      className="inline-flex items-center gap-2 rounded-xl border border-white/12 bg-white/[0.04] px-4 py-2.5 text-sm font-semibold text-gray-200 hover:bg-white/[0.08]">
                      <Mail className="h-4 w-4" /> Save report &amp; open draft
                    </button>
                  </div>
                </div>

                {reportNote && (
                  <div className="mt-4 rounded-xl border border-emerald-400/25 bg-emerald-500/[0.07] px-4 py-3">
                    <p className="text-[12.5px] font-semibold text-emerald-200">
                      Report saved as <span className="font-mono">{reportNote.filename}</span>
                    </p>
                    <p className="mt-1 text-[11.5px] leading-relaxed text-gray-400">
                      {reportNote.draftOpened
                        ? 'A pre-filled draft was opened in your mail client with no recipient set. Add the address yourself and attach the saved file if you want the full report.'
                        : 'No mail client is registered on this device, so no draft could be opened. Attach the saved file to an email yourself.'}{' '}
                      <span className="text-gray-300">
                        PathSense does not transmit anything and has not contacted any authority.
                      </span>
                    </p>
                  </div>
                )}
              </GlassCard>
            </ScrollReveal>

            <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
              {/* Session history */}
              <ScrollReveal delay={0.15} className="xl:col-span-3">
                <GlassCard className="p-0" accent="from-cyan-400 to-blue-500">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
                    <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-100">
                      <History className="h-4 w-4 text-cyan-300" />
                      Session history
                    </h2>
                    <span className="text-[11px] text-gray-500">{rows.length} recorded</span>
                  </div>
                  <div className="max-h-[420px] overflow-y-auto">
                    <table className="w-full text-sm">
                      <thead className="sticky top-0 bg-[#0a0e1c] text-[11px] uppercase tracking-wide text-gray-500">
                        <tr>
                          <th className="px-4 py-2 text-left font-medium">ID</th>
                          <th className="px-4 py-2 text-left font-medium">When</th>
                          <th className="px-4 py-2 text-left font-medium">Mode</th>
                          <th className="px-4 py-2 text-right font-medium">Potholes</th>
                          <th className="px-4 py-2 text-right font-medium">Rate</th>
                          <th className="px-4 py-2 text-right font-medium">Duration</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.05]">
                        {rows.map((r) => (
                          <tr key={r.id} className="hover:bg-white/[0.02]">
                            <td className="px-4 py-2.5 font-mono text-[12px] text-cyan-300">{r.id}</td>
                            <td className="px-4 py-2.5 text-[12px] text-gray-400">
                              {r.when ? r.when.toLocaleString() : '—'}
                            </td>
                            <td className="px-4 py-2.5">
                              <span className={`rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                                r.mode === 'Live' ? 'bg-cyan-500/15 text-cyan-300' : 'bg-violet-500/15 text-violet-300'
                              }`}>
                                {r.mode}
                              </span>
                            </td>
                            <td className="px-4 py-2.5 text-right text-gray-200">{r.potholes}</td>
                            <td className="px-4 py-2.5 text-right text-gray-400">{r.rate}%</td>
                            <td className="px-4 py-2.5 text-right text-gray-400">{formatDuration(r.duration)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </GlassCard>
              </ScrollReveal>

              {/* Real hazard shortlist from Path Memory */}
              <ScrollReveal delay={0.2} className="xl:col-span-2">
                <GlassCard className="p-0" accent="from-amber-400 to-orange-500">
                  <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
                    <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-100">
                      <AlertTriangle className="h-4 w-4 text-amber-300" />
                      Worth flagging to an authority
                    </h2>
                    <Link to="/path-memory" className="text-[11px] text-amber-300 hover:text-amber-200">
                      Full map →
                    </Link>
                  </div>
                  <div className="max-h-[420px] overflow-y-auto p-3">
                    {memError && <p className="px-2 py-4 text-center text-xs text-gray-500">{memError}</p>}
                    {!memError && topHazards.length === 0 && (
                      <p className="px-2 py-8 text-center text-xs text-gray-500">
                        No active high-severity hazards in Path Memory yet.
                      </p>
                    )}
                    <div className="space-y-2">
                      {topHazards.map((h) => (
                        <div key={h.id} className="rounded-xl border border-white/[0.06] bg-white/[0.02] px-3 py-2.5">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-medium text-gray-200">{h.label}</span>
                            <span className={`shrink-0 text-[10px] font-semibold uppercase ${
                              h.severity_band === 'high' ? 'text-rose-300' : h.severity_band === 'medium' ? 'text-amber-300' : 'text-emerald-300'
                            }`}>
                              {h.severity_band}
                            </span>
                          </div>
                          <p className="mt-0.5 font-mono text-[11px] text-gray-500">
                            {h.lat?.toFixed(5)}, {h.lon?.toFixed(5)} · ±{h.position_uncertainty_m} m
                          </p>
                          <p className="mt-0.5 text-[11px] text-gray-500">
                            {h.confidence_pct}% confident · {h.observations} observations
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                </GlassCard>
              </ScrollReveal>
            </div>

            <ScrollReveal delay={0.25}>
              <p className="mt-6 text-center text-[11px] text-gray-600">
                Every figure above comes from this browser's session history and the live
                Path Memory database — nothing is generated to fill the report.
              </p>
            </ScrollReveal>
          </>
        )}
      </div>
    </div>
  )
}
