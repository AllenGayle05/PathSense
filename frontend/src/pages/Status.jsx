import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import {
  Server, Database, Cpu, Brain, Globe, Wrench,
  CheckCircle2, XCircle, AlertCircle, Activity,
} from 'lucide-react'
import ScrollReveal from '../components/ScrollReveal'

/**
 * System Status.
 *
 * Restyled to the same glass-card/radial-glow language as Home, Upload
 * Video and Vision Insights -- this page and Live Webcam were the two left
 * behind on an older look. The content changed along with it: "React 19",
 * "Model: YOLOv8 / Detects: Potholes, Hazards" and a "Future: POST
 * /stream-frames (Phase 2)" endpoint that was never built were all
 * hardcoded strings, not read from anywhere. They are replaced with the
 * real /status payload -- which model files are actually loaded, how many
 * COCO classes are active, whether Path Memory's database opened -- and
 * with the endpoints this backend actually exposes.
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

const ENDPOINTS = [
  { method: 'POST', path: '/detect', desc: 'Single-frame detection for Live Webcam -- both models, guidance, optional Path Memory write.', accent: 'from-cyan-400 to-blue-500' },
  { method: 'POST', path: '/detect-video', desc: 'Frame-by-frame detection over an uploaded clip, returns an annotated video.', accent: 'from-violet-400 to-fuchsia-500' },
  { method: 'GET', path: '/api/memory/hazards', desc: 'Remembered hazards, filtered or near a GPS fix.', accent: 'from-amber-400 to-orange-500' },
  { method: 'GET', path: '/docs', desc: 'Interactive Swagger UI for every route on this server.', accent: 'from-emerald-400 to-teal-500' },
]

function GlassCard({ children, className = '', accent }) {
  return (
    <div className={`relative overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] ${className}`}>
      {accent && <div className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${accent} opacity-60`} />}
      {children}
    </div>
  )
}

function PulseDot({ ok }) {
  return (
    <span className="relative flex h-2 w-2">
      {ok && <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />}
      <span className={`relative inline-flex h-2 w-2 rounded-full ${ok ? 'bg-emerald-400' : 'bg-rose-400'}`} />
    </span>
  )
}

export default function Status() {
  const [payload, setPayload] = useState(null)
  const [reachable, setReachable] = useState(false)
  const [loading, setLoading] = useState(true)
  const [lastChecked, setLastChecked] = useState(null)

  useEffect(() => {
    let cancelled = false
    const poll = async () => {
      try {
        const res = await fetch(`${API_BASE_URL}/status`)
        const data = await res.json()
        if (cancelled) return
        setPayload(data)
        setReachable(true)
      } catch {
        if (cancelled) return
        setPayload(null)
        setReachable(false)
      }
      if (!cancelled) {
        setLoading(false)
        setLastChecked(new Date())
      }
    }
    poll()
    const interval = setInterval(poll, 3000)
    return () => { cancelled = true; clearInterval(interval) }
  }, [])

  const detector = payload?.detector
  const memory = payload?.path_memory

  const cards = [
    {
      label: 'Backend', icon: Server, accent: 'from-cyan-400 to-blue-500',
      value: reachable ? 'Online' : 'Unreachable', ok: reachable,
      sub: reachable ? API_BASE_URL : 'Waiting for a response…',
    },
    {
      label: 'Pothole Model', icon: Cpu, accent: 'from-rose-400 to-red-500',
      value: detector?.pothole_loaded ? detector.pothole_model : 'Not loaded',
      ok: !!detector?.pothole_loaded,
      sub: detector?.pothole_loaded ? 'best.pt, fine-tuned, nc=1' : 'best.pt failed to load',
    },
    {
      label: 'General Model', icon: Brain, accent: 'from-violet-400 to-fuchsia-500',
      value: detector?.coco_loaded ? detector.coco_model : 'Not loaded',
      ok: !!detector?.coco_loaded,
      sub: detector?.coco_loaded ? `${detector.coco_class_count} classes active` : 'Loads on first request',
    },
    {
      label: 'Path Memory', icon: Database, accent: 'from-amber-400 to-orange-500',
      value: memory?.available ? 'Available' : 'Unavailable', ok: !!memory?.available,
      sub: memory?.available ? `${memory.hazards} remembered · ${memory.active_sessions} sessions` : (memory?.error || 'Database did not open'),
    },
  ]

  return (
    <div className="relative min-h-screen overflow-hidden">
      <div className="absolute inset-0 -z-10 bg-[#060912]" />
      <div className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute left-1/2 top-[-16%] h-[640px] w-[1000px] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(56,189,248,0.12),transparent_65%)]" />
        <div className="absolute -right-40 top-1/3 h-[500px] w-[500px] rounded-full bg-[radial-gradient(circle,rgba(99,102,241,0.09),transparent_65%)]" />
      </div>

      <div className="mx-auto max-w-6xl px-6 pb-24 pt-28">
        <ScrollReveal>
          <div className="mx-auto mb-10 max-w-2xl text-center">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-cyan-400/25 bg-cyan-500/10 px-3.5 py-1.5">
              <PulseDot ok={reachable} />
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-cyan-200">
                {loading ? 'Checking…' : reachable ? 'All systems reachable' : 'Backend unreachable'}
              </span>
            </div>
            <h1 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">System Status</h1>
            <p className="text-gray-400">
              What is actually loaded and running, read straight from the backend every
              3 seconds — nothing here is a placeholder.
            </p>
          </div>
        </ScrollReveal>

        <ScrollReveal delay={0.05}>
          <div className="mb-6 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {cards.map((c) => {
              const Icon = c.icon
              return (
                <div key={c.label} className="relative overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5 transition hover:border-white/15 hover:bg-white/[0.045]">
                  <div className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${c.accent} opacity-60`} />
                  <div className="mb-3 flex items-center justify-between">
                    <div className={`rounded-xl bg-gradient-to-br ${c.accent} p-2.5 shadow-lg`}>
                      <Icon className="h-5 w-5 text-white" />
                    </div>
                    {c.ok ? <CheckCircle2 className="h-5 w-5 text-emerald-400" /> : <XCircle className="h-5 w-5 text-rose-400" />}
                  </div>
                  <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gray-500">{c.label}</p>
                  <p className="mt-1 truncate text-lg font-bold text-gray-100">{c.value}</p>
                  <p className="mt-1 truncate text-[11px] text-gray-500">{c.sub}</p>
                </div>
              )
            })}
          </div>
        </ScrollReveal>

        {!reachable && !loading && (
          <ScrollReveal delay={0.08}>
            <GlassCard className="mb-6 border-rose-400/25 p-5" accent="from-rose-400 to-red-500">
              <div className="flex items-start gap-3">
                <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-400" />
                <div>
                  <p className="font-semibold text-rose-200">Backend not reachable at {API_BASE_URL}</p>
                  <p className="mt-1 text-sm text-gray-400">
                    Start it from the project root: <code className="rounded bg-white/[0.06] px-1.5 py-0.5 text-rose-300">python run.py</code>
                  </p>
                </div>
              </div>
            </GlassCard>
          </ScrollReveal>
        )}

        {detector && (
          <ScrollReveal delay={0.1}>
            <GlassCard className="mb-6 p-5" accent="from-cyan-400 to-violet-500">
              <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-gray-100">
                <Activity className="h-4 w-4 text-cyan-300" />
                Detection stack
              </h2>
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <p className="mb-2 text-[11px] uppercase tracking-wide text-gray-500">Hazard types recognised</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(detector.hazard_types || []).map((t) => (
                      <span key={t} className="rounded-full border border-white/[0.08] bg-white/[0.03] px-2.5 py-1 text-[11px] text-gray-300">
                        {t}
                      </span>
                    ))}
                  </div>
                </div>
                <div className="space-y-2 text-sm">
                  <div className="flex justify-between border-b border-white/[0.05] py-1">
                    <span className="text-gray-500">Pothole model on disk</span>
                    <span className="font-medium text-gray-200">{detector.pothole_model}</span>
                  </div>
                  <div className="flex justify-between border-b border-white/[0.05] py-1">
                    <span className="text-gray-500">General model on disk</span>
                    <span className="font-medium text-gray-200">
                      {detector.coco_present_on_disk ? detector.coco_model : 'missing'}
                    </span>
                  </div>
                  <div className="flex justify-between border-b border-white/[0.05] py-1">
                    <span className="text-gray-500">General model error</span>
                    <span className="font-medium text-gray-200">{detector.coco_error || 'none'}</span>
                  </div>
                  <div className="flex justify-between py-1">
                    <span className="text-gray-500">Server state</span>
                    <span className="font-medium text-gray-200">{payload?.state ?? '—'}</span>
                  </div>
                </div>
              </div>
            </GlassCard>
          </ScrollReveal>
        )}

        <div className="mb-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
          <ScrollReveal delay={0.14}>
            <GlassCard className="h-full p-5" accent="from-violet-400 to-fuchsia-500">
              <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-gray-100">
                <Globe className="h-4 w-4 text-violet-300" />
                Stack
              </h2>
              <div className="space-y-2 text-sm">
                {[
                  ['Frontend', 'React 18 + Vite'],
                  ['Styling', 'Tailwind CSS'],
                  ['Backend', 'FastAPI'],
                  ['Detection', 'Ultralytics YOLO (best.pt + yolo11n.pt)'],
                  ['Persistent memory', 'SQLite (Path Memory)'],
                ].map(([k, v]) => (
                  <div key={k} className="flex justify-between border-b border-white/[0.05] py-1.5 last:border-0">
                    <span className="text-gray-500">{k}</span>
                    <span className="font-medium text-gray-200">{v}</span>
                  </div>
                ))}
              </div>
            </GlassCard>
          </ScrollReveal>

          <ScrollReveal delay={0.18}>
            <GlassCard className="h-full p-5" accent="from-emerald-400 to-teal-500">
              <h2 className="mb-4 flex items-center gap-2 text-base font-semibold text-gray-100">
                <Wrench className="h-4 w-4 text-emerald-300" />
                Endpoints that actually exist
              </h2>
              <div className="space-y-3">
                {ENDPOINTS.map((e) => (
                  <motion.div key={e.path} whileHover={{ x: 4 }} className="relative overflow-hidden rounded-xl border border-white/[0.06] bg-white/[0.02] p-3">
                    <div className={`absolute inset-y-0 left-0 w-0.5 bg-gradient-to-b ${e.accent}`} />
                    <div className="flex items-center gap-2 pl-2">
                      <span className="rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] font-bold text-gray-300">{e.method}</span>
                      <span className="font-mono text-[12px] text-cyan-300">{e.path}</span>
                    </div>
                    <p className="mt-1 pl-2 text-[11px] text-gray-500">{e.desc}</p>
                  </motion.div>
                ))}
              </div>
              <a href={`${API_BASE_URL}/docs`} target="_blank" rel="noopener noreferrer"
                className="mt-3 inline-flex items-center gap-1.5 text-[12px] font-medium text-cyan-300 hover:text-cyan-200">
                Full API reference in Swagger →
              </a>
            </GlassCard>
          </ScrollReveal>
        </div>

        <ScrollReveal delay={0.22}>
          <p className="text-center text-[11px] text-gray-600">
            {lastChecked ? `Last checked ${lastChecked.toLocaleTimeString()}` : 'Checking…'} · polls every 3 seconds
          </p>
        </ScrollReveal>
      </div>
    </div>
  )
}
