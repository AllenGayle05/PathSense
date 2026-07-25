import { Link } from 'react-router-dom'
import { Video, Camera, BarChart3, Volume2, MapPin } from 'lucide-react'
import ScrollReveal from '../components/ScrollReveal'

export default function Home() {
  const features = [
    {
      icon: BarChart3,
      title: 'Real-Time Hazard Detection',
      description: 'Advanced AI instantly identifies potholes and obstacles on your path',
      color: 'from-cyan-400 to-blue-500',
    },
    {
      icon: Volume2,
      title: 'Voice Guidance',
      description: 'Audio alerts guide you safely around detected hazards',
      color: 'from-emerald-400 to-green-500',
    },
    {
      icon: MapPin,
      title: 'Rural Road Support',
      description: 'Works on uneven paths, rural roads, and challenging terrain',
      color: 'from-purple-400 to-pink-500',
    },
  ]

  return (
    <div className="relative min-h-screen overflow-hidden">

      {/* ===== GLOBAL BACKGROUND ===== */}
      <div className="absolute inset-0 -z-10 bg-gradient-to-br from-[#070b1d] via-[#0b1635] to-[#120a2e]" />

      {/* ===== HERO SECTION ===== */}
      <section className="relative min-h-screen flex items-center overflow-hidden">
        {/* Diagonal neon lines (static) */}
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute -left-40 top-0 w-[2px] h-[140%] bg-cyan-400/40 rotate-12" />
          <div className="absolute right-20 -top-40 w-[2px] h-[140%] bg-pink-400/40 -rotate-12" />
        </div>

        <div className="max-w-7xl mx-auto px-6 w-full">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-16 items-center">

            {/* LEFT CONTENT */}
            <div>
              <h1 className="mb-6 text-5xl md:text-6xl font-bold
                             bg-gradient-to-r from-cyan-400 via-purple-400 to-pink-500
                             bg-clip-text text-transparent">
                Safe Walking <br /> With AI Assistance
              </h1>

              <p className="text-lg text-gray-400 max-w-xl mb-10">
                AI-powered assistive system for safe walking on uneven paths.
                Real-time hazard detection and voice guidance.
              </p>

              <div className="flex gap-4">
                <Link to="/upload" className="btn-primary hover-glow flex items-center gap-2">
                  <Video size={18} />
                  Upload Video
                </Link>
                <Link to="/webcam" className="btn-secondary hover-glow flex items-center gap-2">
                  <Camera size={18} />
                  Start Live Camera
                </Link>
              </div>
            </div>

            {/* RIGHT VISUAL – AI VISION PREVIEW */}
            <div className="relative h-[420px] w-full max-w-md
                            rounded-2xl border border-cyan-400/20
                            bg-gradient-to-br from-[#0b1220] to-[#05080f]
                            shadow-xl overflow-hidden">

              {/* Fake camera feed background */}
              <div className="absolute inset-0
                              bg-[linear-gradient(180deg,rgba(255,255,255,0.04)_1px,transparent_1px)]
                              bg-[size:100%_40px]" />

              {/* Scan line */}
              <div className="absolute inset-x-0 top-0 h-[2px]
                              bg-cyan-400/40
                              animate-softPulse" />

              {/* Ground / path area */}
              <div className="absolute bottom-0 left-0 right-0 h-1/2
                              bg-gradient-to-t from-black/60 to-transparent" />

              {/* Bounding box */}
              <div className="absolute bottom-24 left-20
                              w-40 h-24
                              border-2 border-emerald-400
                              rounded-md
                              animate-softPulse">
                <span className="absolute -top-6 left-0
                                 bg-emerald-500 text-black text-xs
                                 px-2 py-[2px] rounded">
                  POTHOLE
                </span>
              </div>

              {/* Status text */}
              <div className="absolute top-4 left-4 text-xs text-cyan-300 space-y-1">
                <p>● Camera Active</p>
                <p>● Hazard Detection: ON</p>
                <p className="text-emerald-400">● Pothole Detected</p>
              </div>

            </div>

          </div>
        </div>
      </section>

      {/* ===== FEATURES ===== */}
      <section className="max-w-6xl mx-auto px-6 pb-28">
        <ScrollReveal>
          <h2 className="text-center mb-14 bg-gradient-to-r from-cyan-400 to-purple-400
                         bg-clip-text text-transparent">
            Why PathSense?
          </h2>
        </ScrollReveal>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
          {features.map((feature, idx) => {
            const Icon = feature.icon
            return (
              <ScrollReveal key={idx} delay={idx * 0.15}>
                <div className="card p-8 hover-lift relative overflow-hidden group">
                  <div className={`absolute inset-0 opacity-0 group-hover:opacity-20
                                  transition duration-500 bg-gradient-to-br ${feature.color}`} />
                  <Icon size={42}
                        className={`mx-auto mb-4 bg-gradient-to-br ${feature.color}
                                    bg-clip-text text-transparent`} />
                  <h3 className="mb-2">{feature.title}</h3>
                  <p className="text-gray-600">{feature.description}</p>
                </div>
              </ScrollReveal>
            )
          })}
        </div>
      </section>

      {/* ===== HOW IT WORKS ===== */}
      <section className="max-w-6xl mx-auto px-6 pb-32">
        <ScrollReveal>
          <h2 className="text-center mb-16 bg-gradient-to-r from-emerald-400 to-cyan-400
                         bg-clip-text text-transparent">
            How It Works
          </h2>
        </ScrollReveal>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-10">
          {[
            { num: '1', title: 'Upload or Stream', desc: 'Provide a video or use your webcam' },
            { num: '2', title: 'AI Detection', desc: 'YOLO model detects hazards frame-by-frame' },
            { num: '3', title: 'Audio Alerts', desc: 'Voice guidance helps avoid obstacles' },
          ].map((step, idx) => (
            <ScrollReveal key={idx} delay={idx * 0.15}>
              <div className="text-center">
                <div className="inline-flex items-center justify-center w-16 h-16
                                rounded-full bg-gradient-to-br from-cyan-500 via-purple-500 to-pink-500
                                text-white font-bold text-xl mb-4">
                  {step.num}
                </div>
                <h3 className="mb-2">{step.title}</h3>
                <p className="text-gray-600">{step.desc}</p>
              </div>
            </ScrollReveal>
          ))}
        </div>
      </section>

      {/* ===== FINAL CTA ===== */}
      <section className="text-center pb-24">
        <ScrollReveal>
          <h2 className="mb-6 bg-gradient-to-r from-pink-400 to-purple-400
                         bg-clip-text text-transparent">
            Ready to Get Started?
          </h2>

          <p className="text-gray-600 mb-8">
            Experience AI-powered path safety today.
          </p>

          <div className="flex flex-wrap gap-6 justify-center">
            <Link to="/upload" className="btn-primary hover-glow">
              Upload Video
            </Link>
            <Link to="/status" className="btn-secondary hover-glow">
              Check System Status
            </Link>
          </div>
        </ScrollReveal>
      </section>
    </div>
  )
}
