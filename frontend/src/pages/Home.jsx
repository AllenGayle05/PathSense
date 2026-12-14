import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { motion } from 'framer-motion'
import {
  Video, Camera, BarChart3, Volume2, MapPin, Brain, ShieldCheck,
  Activity, ArrowRight, ScanLine, Waves, Footprints, Sparkles,
} from 'lucide-react'
import ScrollReveal from '../components/ScrollReveal'
import AmbientBackdrop from '../components/AmbientBackdrop'
import AccentLine, { SectionRule } from '../components/ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'

/**
 * Home / landing page.
 *
 * The hero visual is a stylised depiction of the pipeline -- camera, hazard
 * understanding, audio guidance, memory -- and is presented as an illustration
 * rather than as live output. It is explicitly *not* a fake detection readout:
 * an earlier version drew a bounding box captioned "POTHOLE DETECTED" on a
 * blank panel, which asserts a result the page has not produced. Real numbers
 * live on the pages that actually measure them (System Status, Vision Insights,
 * Path Memory), and the CTA points there.
 */

const PIPELINE = [
  {
    icon: ScanLine,
    step: 'Capture',
    title: 'Camera sees the path',
    body: 'A phone camera streams the road ahead. Frames are analysed continuously, not on demand.',
    accent: 'from-cyan-400 to-blue-500',
    ring: 'shadow-[0_0_0_1px_rgba(34,211,238,0.25)]',
  },
  {
    icon: Sparkles,
    step: 'Understand',
    title: 'Hazards are identified',
    body: 'Potholes, people, animals, cycles and vehicles are classified and tracked, so each hazard keeps its identity between frames.',
    accent: 'from-violet-400 to-fuchsia-500',
    ring: 'shadow-[0_0_0_1px_rgba(192,132,252,0.25)]',
  },
  {
    icon: Waves,
    step: 'Speak',
    title: 'Guidance names it',
    body: '"Dog on the left. Move right." Short, specific, and scheduled so instructions are not cut off by the next one.',
    accent: 'from-emerald-400 to-teal-500',
    ring: 'shadow-[0_0_0_1px_rgba(52,211,153,0.25)]',
  },
  {
    icon: Footprints,
    step: 'Remember',
    title: 'The road is learned',
    body: 'Each hazard is located and stored with its confidence, so a known pothole can be announced before the camera can see it.',
    accent: 'from-amber-400 to-orange-500',
    ring: 'shadow-[0_0_0_1px_rgba(251,191,36,0.25)]',
  },
]

const DESTINATIONS = [
  { to: '/webcam', icon: Camera, title: 'Live Camera', blurb: 'Real-time detection and voice guidance' },
  { to: '/upload', icon: Video, title: 'Upload Video', blurb: 'Analyse a clip with stable tracking' },
  { to: '/vision-insights', icon: BarChart3, title: 'Vision Insights', blurb: 'Session analytics and safety summaries' },
  { to: '/path-memory', icon: Brain, title: 'Path Memory', blurb: 'Remembered hazards, map and verification' },
  { to: '/civic-connect', icon: MapPin, title: 'Civic Connect', blurb: 'Road reports for local authorities' },
  { to: '/status', icon: Activity, title: 'System Status', blurb: 'Model, camera and service health' },
]

/** Stylised hero visual: the four pipeline stages as a connected flow. */
/**
 * A continuously rotating radar-style ring behind the pipeline card.
 *
 * Purely decorative -- it does not represent a live measurement, unlike
 * everything the rest of this project renders -- so it is scoped to the
 * one place on the site that is explicitly an illustration already (see
 * the module comment below on PipelineVisual). Three independent layers
 * moving at different speeds is what reads as "live" rather than as a
 * single static spinner: a dashed outer ring, a bright conic sweep, and a
 * small satellite dot orbiting opposite the sweep.
 */
function LiveRing() {
  return (
    <div className="pointer-events-none absolute -inset-16 -z-10 sm:-inset-24" aria-hidden="true">
      <motion.div
        className="absolute inset-0 rounded-full border border-dashed border-white/[0.08]"
        animate={{ rotate: 360 }}
        transition={{ duration: 40, repeat: Infinity, ease: 'linear' }}
      />
      <motion.div
        className="absolute inset-6 rounded-full opacity-70 sm:inset-10"
        style={{
          background:
            'conic-gradient(from 0deg, transparent 0%, transparent 78%, rgba(34,211,238,0.9) 92%, rgba(168,85,247,0.7) 98%, transparent 100%)',
          maskImage: 'radial-gradient(closest-side, transparent calc(100% - 3px), black calc(100% - 2px), black 100%, transparent 100%)',
          WebkitMaskImage: 'radial-gradient(closest-side, transparent calc(100% - 3px), black calc(100% - 2px), black 100%, transparent 100%)',
        }}
        animate={{ rotate: 360 }}
        transition={{ duration: 6, repeat: Infinity, ease: 'linear' }}
      />
      <motion.div
        className="absolute inset-6 sm:inset-10"
        animate={{ rotate: -360 }}
        transition={{ duration: 14, repeat: Infinity, ease: 'linear' }}
      >
        <span className="absolute left-1/2 top-0 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-cyan-300 shadow-[0_0_10px_3px_rgba(34,211,238,0.6)]" />
      </motion.div>
    </div>
  )
}

function PipelineVisual() {
  const [active, setActive] = useState(0)
  useEffect(() => {
    const t = setInterval(() => setActive((a) => (a + 1) % PIPELINE.length), 2600)
    return () => clearInterval(t)
  }, [])

  return (
    <div className="relative">
      {/* soft aura */}
      <div className="pointer-events-none absolute -inset-8 rounded-[2rem] bg-gradient-to-br from-cyan-500/10 via-violet-500/10 to-amber-500/10 blur-3xl" />
      <LiveRing />

      <div className="relative rounded-[1.75rem] border border-white/10 bg-gradient-to-br from-white/[0.07] to-white/[0.02] p-2 backdrop-blur-xl">
        <div className="rounded-[1.4rem] border border-white/[0.06] bg-[#070b18]/80 p-6 sm:p-7">
          <div className="mb-6 flex items-center justify-between">
            <span className="text-[11px] font-semibold uppercase tracking-[0.18em] text-gray-500">
              How PathSense thinks
            </span>
            <span className="flex gap-1.5">
              {PIPELINE.map((_, i) => (
                <span
                  key={i}
                  className={`h-1 rounded-full transition-all duration-500 ${
                    i === active ? 'w-6 bg-cyan-300' : 'w-1.5 bg-white/15'
                  }`}
                />
              ))}
            </span>
          </div>

          <div className="space-y-2.5">
            {PIPELINE.map((s, i) => {
              const Icon = s.icon
              const on = i === active
              return (
                <div
                  key={s.step}
                  className={`relative flex items-start gap-4 rounded-2xl border p-4 transition-all duration-500 ${
                    on
                      ? `border-white/15 bg-white/[0.06] ${s.ring}`
                      : 'border-white/[0.05] bg-white/[0.015]'
                  }`}
                >
                  {/* connector */}
                  {i < PIPELINE.length - 1 && (
                    <span className="absolute left-[2.15rem] top-[3.4rem] h-[calc(100%-2.2rem)] w-px bg-gradient-to-b from-white/15 to-transparent" />
                  )}

                  <div
                    className={`relative z-10 shrink-0 rounded-xl bg-gradient-to-br ${s.accent} p-2.5 transition-transform duration-500 ${
                      on ? 'scale-105' : 'scale-100 opacity-60'
                    }`}
                  >
                    <Icon className="h-[18px] w-[18px] text-white" />
                  </div>

                  <div className="min-w-0 pt-0.5">
                    <p
                      className={`text-[10px] font-bold uppercase tracking-[0.16em] transition-colors ${
                        on ? 'text-cyan-300' : 'text-gray-600'
                      }`}
                    >
                      {s.step}
                    </p>
                    <p
                      className={`text-sm font-semibold transition-colors ${
                        on ? 'text-gray-50' : 'text-gray-400'
                      }`}
                    >
                      {s.title}
                    </p>
                    <p
                      className={`mt-1 text-[12px] leading-relaxed transition-all duration-500 ${
                        on ? 'max-h-24 text-gray-400 opacity-100' : 'max-h-0 overflow-hidden opacity-0'
                      }`}
                    >
                      {s.body}
                    </p>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      <p className="mt-3 text-center text-[11px] text-gray-600">
        Illustration of the processing pipeline
      </p>
    </div>
  )
}

const T = PAGE_THEME.home

/**
 * The left gutter of the hero.
 *
 * On a wide screen the hero is a centred max-w-7xl column, so everything to the
 * left of the headline is flat background -- a dead band roughly 340px wide at
 * 1920, and the first thing the eye lands on. Rather than padding the column out
 * with more text, the gutter gets a deliberate edge treatment: a measured rail
 * with a light travelling down it, tick marks, and the contribution set
 * vertically as a running head. It fills the space with something that belongs
 * to the page and says what the project is.
 *
 * Hidden below xl, where there is no gutter to fill.
 */
function HeroGutter() {
  return (
    <div className="pointer-events-none absolute inset-y-0 left-0 hidden w-[19%] xl:block" aria-hidden="true">
      {/* measured rail */}
      <div className="absolute left-[38%] top-[12%] h-[76%] w-px overflow-hidden bg-gradient-to-b from-transparent via-white/12 to-transparent">
        <motion.div
          className="absolute inset-x-0 h-24 bg-gradient-to-b from-transparent via-cyan-300 to-transparent"
          animate={{ top: ['-12%', '104%'] }}
          transition={{ duration: 7.5, repeat: Infinity, ease: 'linear' }}
        />
      </div>

      {/* tick marks along the rail */}
      {Array.from({ length: 13 }).map((_, i) => (
        <motion.span
          key={i}
          className="absolute left-[38%] h-px bg-white/15"
          style={{ top: `${13 + i * 6}%`, width: i % 4 === 0 ? 18 : 9 }}
          animate={{ opacity: [0.25, 0.7, 0.25] }}
          transition={{ duration: 4, repeat: Infinity, delay: i * 0.22, ease: 'easeInOut' }}
        />
      ))}

      {/* running head, set vertically */}
      <div className="absolute left-[38%] top-1/2 -translate-y-1/2 translate-x-6">
        <p
          className="whitespace-nowrap text-[10px] font-semibold uppercase tracking-[0.42em] text-white/25"
          style={{ writingMode: 'vertical-rl' }}
        >
          Route-aware persistent hazard memory
        </p>
      </div>

      {/* two slow motes */}
      {[{ top: '24%', d: 13, dist: 120 }, { top: '68%', d: 17, dist: -90 }].map((m) => (
        <motion.span
          key={m.top}
          className="absolute left-[38%] h-1.5 w-1.5 -translate-x-[3px] rounded-full bg-cyan-300 shadow-[0_0_12px_3px_rgba(34,211,238,0.55)]"
          style={{ top: m.top }}
          animate={{ y: [0, m.dist, 0], opacity: [0.2, 0.85, 0.2] }}
          transition={{ duration: m.d, repeat: Infinity, ease: 'easeInOut' }}
        />
      ))}
    </div>
  )
}

export default function Home() {
  return (
    <div className="relative min-h-screen overflow-hidden">
      {/* ===== BACKGROUND ===== */}
      <AmbientBackdrop theme={T} variant="rich" />

      {/* ===== HERO ===== */}
      <section className="relative flex min-h-[86vh] items-center pt-24 pb-10">
        <HeroGutter />
        <div className="mx-auto w-full max-w-7xl px-6">
          <div className="grid grid-cols-1 items-center gap-16 lg:grid-cols-[1.02fr_0.98fr]">
            <div>
              <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/[0.04] px-3.5 py-1.5 backdrop-blur">
                <span className="relative flex h-1.5 w-1.5">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-400 opacity-75" />
                  <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-cyan-400" />
                </span>
                <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-gray-300">
                  AI assistive navigation
                </span>
              </div>

              <h1 className="mb-7 text-[2.9rem] font-bold leading-[1.06] tracking-[-0.02em] sm:text-6xl lg:text-[4.1rem]">
                <span className="text-white">See the road</span>
                <br />
                <span className="bg-gradient-to-r from-cyan-300 via-violet-300 to-fuchsia-400 bg-clip-text text-transparent">
                  before you reach it
                </span>
              </h1>

              <p className="mb-5 max-w-xl text-[1.05rem] leading-relaxed text-gray-400">
                PathSense combines live visual hazard detection with{' '}
                <span className="text-gray-200">route-aware persistent hazard memory</span>{' '}
                for repeated pedestrian traversals. It recognises what is ahead, says
                which way to move, and remembers road hazards confirmed across separate
                visits so a warning can be prepared before the camera sees them again.
              </p>
              <p className="mb-10 max-w-xl text-[13px] leading-relaxed text-gray-500">
                A research prototype. Evaluated by controlled indoor replay of recorded
                road video — not a field study, and not a certified mobility aid.
              </p>

              <div className="mb-11 flex flex-wrap items-center gap-4">
                <Link
                  to="/webcam"
                  className="group relative inline-flex items-center gap-2.5 overflow-hidden rounded-xl bg-gradient-to-r from-cyan-500 to-violet-600 px-6 py-3.5 font-semibold text-white shadow-lg shadow-cyan-500/20 transition hover:shadow-xl hover:shadow-cyan-500/30"
                >
                  <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/25 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
                  <Camera size={18} className="relative" />
                  <span className="relative">Start Live Camera</span>
                </Link>
                <Link
                  to="/upload"
                  className="inline-flex items-center gap-2.5 rounded-xl border border-white/12 bg-white/[0.04] px-6 py-3.5 font-semibold text-gray-200 backdrop-blur transition hover:border-white/25 hover:bg-white/[0.08]"
                >
                  <Video size={18} />
                  Upload a Video
                </Link>
              </div>

              <div className="flex flex-wrap items-center gap-x-7 gap-y-3 text-[13px] text-gray-500">
                {[
                  [ShieldCheck, 'Pothole + obstacle detection'],
                  [Volume2, 'Spoken directional guidance'],
                  [Brain, 'Remembers hazards by location'],
                ].map(([Icon, text]) => (
                  <span key={text} className="inline-flex items-center gap-2">
                    <Icon className="h-4 w-4 text-cyan-400/70" />
                    {text}
                  </span>
                ))}
              </div>
            </div>

            <PipelineVisual />
          </div>
        </div>
      </section>

      {/* ===== CAPABILITIES ===== */}
      <section className="relative mx-auto max-w-7xl px-6 pb-28 pt-4">
        <ScrollReveal>
          <div className="mb-14 max-w-2xl">
            <p className="mb-3 text-[11px] font-bold uppercase tracking-[0.18em] text-cyan-400/80">
              Capabilities
            </p>
            <h2 className="mb-4 text-4xl font-bold tracking-tight text-white">
              Built for the road, not the lab
            </h2>
            <p className="text-gray-400">
              Each stage exists because the one before it is not enough on its own.
            </p>
          </div>
        </ScrollReveal>

        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 xl:grid-cols-4">
          {PIPELINE.map((f, idx) => {
            const Icon = f.icon
            return (
              <ScrollReveal key={f.step} delay={idx * 0.1}>
                <div className="group relative h-full overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] p-7 transition duration-300 hover:-translate-y-1 hover:border-white/15 hover:bg-white/[0.05]">
                  <div
                    className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${f.accent} opacity-50 transition group-hover:opacity-100`}
                  />
                  <div
                    className={`mb-5 inline-flex rounded-xl bg-gradient-to-br ${f.accent} p-3 shadow-lg`}
                  >
                    <Icon className="h-5 w-5 text-white" />
                  </div>
                  <p className="mb-1.5 text-[10px] font-bold uppercase tracking-[0.16em] text-gray-600">
                    {f.step}
                  </p>
                  <h3 className="mb-3 text-lg font-semibold text-gray-50">{f.title}</h3>
                  <p className="text-[13px] leading-relaxed text-gray-400">{f.body}</p>
                </div>
              </ScrollReveal>
            )
          })}
        </div>
      </section>

      {/* ===== EXPLORE ===== */}
      <section className="relative mx-auto max-w-7xl px-6 pb-28">
        <ScrollReveal>
          <div className="mb-12 flex flex-wrap items-end justify-between gap-4">
            <div>
              <p className="mb-3 text-[11px] font-bold uppercase tracking-[0.18em] text-violet-400/80">
                Workspace
              </p>
              <h2 className="text-4xl font-bold tracking-tight text-white">
                Explore PathSense
              </h2>
            </div>
            <p className="max-w-sm text-sm text-gray-500">
              Every part of the system, one click away.
            </p>
          </div>
        </ScrollReveal>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {DESTINATIONS.map((d, idx) => {
            const Icon = d.icon
            return (
              <ScrollReveal key={d.to} delay={idx * 0.06}>
                <Link
                  to={d.to}
                  className="group flex h-full items-center gap-4 rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5 transition duration-300 hover:-translate-y-0.5 hover:border-cyan-400/30 hover:bg-white/[0.055]"
                >
                  <div className="shrink-0 rounded-xl border border-white/10 bg-white/[0.04] p-3 transition group-hover:border-cyan-400/30 group-hover:bg-cyan-500/10">
                    <Icon className="h-5 w-5 text-cyan-300" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <h3 className="text-[15px] font-semibold text-gray-100">{d.title}</h3>
                    <p className="mt-0.5 truncate text-[12px] text-gray-500">{d.blurb}</p>
                  </div>
                  <ArrowRight className="h-4 w-4 shrink-0 text-gray-700 transition group-hover:translate-x-1 group-hover:text-cyan-300" />
                </Link>
              </ScrollReveal>
            )
          })}
        </div>
      </section>

      {/* ===== CTA ===== */}
      <section className="relative mx-auto max-w-5xl px-6 pb-32">
        <ScrollReveal>
          <div className="relative overflow-hidden rounded-3xl border border-white/10 bg-gradient-to-br from-white/[0.07] to-white/[0.02] p-12 text-center backdrop-blur-xl sm:p-16">
            <div className="pointer-events-none absolute -top-24 left-1/2 h-64 w-[520px] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(56,189,248,0.18),transparent_70%)]" />
            <div className="relative">
              <h2 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-[2.75rem]">
                Ready to walk with it?
              </h2>
              <p className="mx-auto mb-10 max-w-lg text-gray-400">
                Open the live camera, allow location, and PathSense starts building
                your own Path Memory from the first hazard it sees.
              </p>
              <div className="flex flex-wrap justify-center gap-4">
                <Link
                  to="/webcam"
                  className="group relative inline-flex items-center gap-2.5 overflow-hidden rounded-xl bg-gradient-to-r from-cyan-500 to-violet-600 px-7 py-3.5 font-semibold text-white shadow-lg shadow-cyan-500/20 transition hover:shadow-xl hover:shadow-cyan-500/30"
                >
                  <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/25 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
                  <Camera size={18} className="relative" />
                  <span className="relative">Start Live Camera</span>
                </Link>
                <Link
                  to="/path-memory"
                  className="inline-flex items-center gap-2.5 rounded-xl border border-white/12 bg-white/[0.04] px-7 py-3.5 font-semibold text-gray-200 backdrop-blur transition hover:border-white/25 hover:bg-white/[0.08]"
                >
                  <Brain size={18} />
                  Open Path Memory
                </Link>
              </div>
            </div>
          </div>
        </ScrollReveal>
      </section>
    </div>
  )
}
