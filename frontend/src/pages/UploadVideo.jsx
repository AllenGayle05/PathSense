import { useEffect, useRef, useState } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import {
  Upload, Play, AlertCircle, CheckCircle, FileVideo, Cpu, Volume2,
  FileCheck2, Sparkles, History, X,
} from 'lucide-react'
import ScrollReveal from '../components/ScrollReveal'
import AmbientBackdrop from '../components/AmbientBackdrop'
import AccentLine, { SectionRule } from '../components/ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'

/**
 * Upload Video.
 *
 * Same three real steps as before -- pick a file, POST it to /detect-video,
 * show whatever the server actually returned -- restyled to the visual
 * language the rest of the product now uses (Home's glass cards and
 * radial-glow background) instead of the plain dashed drop-box and flat
 * gradient banner this page had. Nothing about the request/response
 * handling changed; the loading state still shows an indeterminate pulse
 * rather than a fake percentage, because the backend does not report
 * progress and a bar that moves without real data would be exactly the
 * kind of fabricated readout this project has otherwise avoided everywhere.
 */

const STEPS = [
  { icon: FileVideo, step: 'Upload', title: 'Choose a clip', body: 'Any video of a walking path or road — the backend accepts standard formats directly.', accent: 'from-rose-400 to-orange-500' },
  { icon: Cpu, step: 'Process', title: 'Frame-by-frame detection', body: 'Both models run on the clip: the fine-tuned pothole detector and the general obstacle model, tracked for stability.', accent: 'from-violet-400 to-fuchsia-500' },
  { icon: Volume2, step: 'Alert', title: 'Voice guidance', body: 'Hazard announcements are synthesised the same way as the live pipeline, keyed to what was actually found.', accent: 'from-emerald-400 to-teal-500' },
  { icon: FileCheck2, step: 'Result', title: 'Annotated output', body: 'The processed clip comes back with detections drawn on it, playable right on this page.', accent: 'from-amber-400 to-orange-500' },
]

function loadVideoSessions() {
  try {
    const raw = localStorage.getItem('sessionStats')
    if (!raw) return []
    const parsed = JSON.parse(raw)
    const list = Array.isArray(parsed) ? parsed : [parsed]
    return list.filter((s) => s && typeof s === 'object' && String(s.mode).toLowerCase() === 'video')
  } catch {
    return []
  }
}

const T = PAGE_THEME.upload

export default function UploadVideo() {
  const [selectedFile, setSelectedFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [status, setStatus] = useState('')
  const [fileName, setFileName] = useState('')
  const [outputVideoUrl, setOutputVideoUrl] = useState('')
  // Reported by the backend so the page can say something useful if the
  // host had no browser-playable codec, instead of showing a black frame.
  const [outputPlayable, setOutputPlayable] = useState(true)
  const [outputCodec, setOutputCodec] = useState(null)
  const [framesProcessed, setFramesProcessed] = useState(0)
  const [dragOver, setDragOver] = useState(false)
  const [recentUploads, setRecentUploads] = useState([])
  const fileInputRef = useRef(null)
  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

  useEffect(() => { setRecentUploads(loadVideoSessions()) }, [])

  const resetUIState = () => {
    setLoading(false)
    setMessage('')
    setStatus('')
    setOutputVideoUrl('')
    setFramesProcessed(0)
  }

  const applyFile = (file) => {
    resetUIState()
    if (file && file.type.startsWith('video/')) {
      setSelectedFile(file)
      setFileName(file.name)
    } else {
      setMessage('Please select a valid video file')
      setStatus('error')
      setSelectedFile(null)
      setFileName('')
    }
  }

  const handleFileChange = (e) => applyFile(e.target.files[0])

  const handleDrop = (e) => {
    e.preventDefault()
    setDragOver(false)
    if (loading) return
    const file = e.dataTransfer.files?.[0]
    if (file) applyFile(file)
  }

  const handleStartDetection = async () => {
    if (!selectedFile) {
      setMessage('Please select a video file first')
      setStatus('error')
      return
    }

    setLoading(true)
    setStatus('')
    setMessage('Processing video...')
    setOutputVideoUrl('')

    const detectionStartTime = Date.now()

    try {
      const formData = new FormData()
      formData.append('video', selectedFile)

      const controller = new AbortController()
      const timeoutId = setTimeout(() => controller.abort(), 180000)

      const response = await fetch(`${API_BASE_URL}/detect-video`, {
        method: 'POST',
        body: formData,
        signal: controller.signal,
      })

      clearTimeout(timeoutId)

      if (!response.ok) {
        const errText = await response.text()
        throw new Error(errText || 'Video detection failed')
      }
      const data = await response.json()
      const serverMessage = data?.message || 'Detection completed'
      const outputPath = data?.output_video
      const frames = data?.frames_processed || 0

      setMessage(serverMessage)
      setStatus(serverMessage.toLowerCase().includes('no pothole') ? 'success' : 'error')
      setFramesProcessed(frames)

      // Use the path the server actually wrote. The file extension depends on
      // which codec worked on the host machine, so hardcoding "output.mp4"
      // silently pointed at a stale file whenever the server chose otherwise.
      // The cache-buster stays: the name is reused between runs.
      if (outputPath) {
        const rel = String(data?.output_url || `/${outputPath}`).replace(/^\/+/, '')
        setOutputVideoUrl(`${API_BASE_URL}/${rel}?t=${Date.now()}`)
        setOutputPlayable(data?.browser_playable !== false)
        setOutputCodec(data?.output_codec || null)
      }

      try {
        const duration = Math.round((Date.now() - detectionStartTime) / 1000)
        const potholeDetected = serverMessage.toLowerCase().includes('pothole detected')
        const sessionData = {
          potholes_detected: potholeDetected ? 1 : 0,
          frames_processed: frames,
          detection_rate: frames > 0 ? (potholeDetected ? 100 : 0) : 0,
          session_duration: duration,
          timestamp: new Date().toISOString(),
          mode: 'video',
          file_name: selectedFile.name,
        }
        const existing = JSON.parse(localStorage.getItem('sessionStats')) || []
        existing.push(sessionData)
        localStorage.setItem('sessionStats', JSON.stringify(existing))
        setRecentUploads(loadVideoSessions())
      } catch (err) {
        console.error('[UploadVideo] Failed to save session stats:', err)
      }
    } catch (error) {
      console.error('[UploadVideo] detect-video failed:', error)
      setStatus('error')
      setMessage(error?.name === 'AbortError'
        ? 'Processing timed out. Please try a shorter video.'
        : `Error: ${error.message}`)
    } finally {
      setLoading(false)
    }
  }

  const clearFile = () => {
    resetUIState()
    setSelectedFile(null)
    setFileName('')
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  return (
    <div className="relative min-h-screen overflow-hidden">
      <AmbientBackdrop theme={T} />

      <div className="mx-auto max-w-5xl px-6 pb-24 pt-28">
        <ScrollReveal>
          <div className="mx-auto mb-12 max-w-2xl text-center">
            <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-rose-400/25 bg-rose-500/10 px-3.5 py-1.5">
              <Sparkles className="h-3.5 w-3.5 text-rose-300" />
              <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-rose-200">
                Offline analysis
              </span>
            </div>
            <h1 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">
              Upload a video, see every hazard on it
            </h1>
            <p className="text-gray-400">
              Run the exact same detection stack Live Webcam uses on a clip you already
              have — the full frame history is available to look through, not just one
              live pass.
            </p>
          </div>
        </ScrollReveal>

        {/* Upload zone */}
        <ScrollReveal delay={0.08}>
          <div className="relative overflow-hidden rounded-[1.75rem] border border-white/10 bg-gradient-to-br from-white/[0.07] to-white/[0.02] p-2 backdrop-blur-xl">
            <div className="rounded-[1.4rem] border border-white/[0.06] bg-[#070b18]/80 p-6 sm:p-8">
              <label
                onDragOver={(e) => { e.preventDefault(); if (!loading) setDragOver(true) }}
                onDragLeave={() => setDragOver(false)}
                onDrop={handleDrop}
                className={`group relative block cursor-pointer overflow-hidden rounded-2xl border-2 border-dashed p-10 text-center transition-all duration-300 ${
                  dragOver ? 'scale-[1.01] border-rose-400/70 bg-rose-500/10'
                  : 'border-white/15 hover:border-rose-400/40 hover:bg-white/[0.03]'
                } ${loading ? 'pointer-events-none opacity-60' : ''}`}
              >
                <input
                  ref={fileInputRef}
                  type="file"
                  accept="video/*"
                  onChange={handleFileChange}
                  className="hidden"
                  disabled={loading}
                />
                <motion.div
                  animate={dragOver ? { scale: 1.1, y: -4 } : { scale: 1, y: 0 }}
                  transition={{ type: 'spring', stiffness: 300, damping: 20 }}
                  className="mx-auto mb-4 inline-flex rounded-2xl bg-gradient-to-br from-rose-400 to-orange-500 p-4 shadow-lg shadow-rose-500/20"
                >
                  <Upload className="h-8 w-8 text-white" />
                </motion.div>
                <p className="mb-1 text-lg font-semibold text-gray-100">
                  {dragOver ? 'Drop it here' : 'Click to select or drag and drop'}
                </p>
                <p className="text-sm text-gray-500">MP4, WebM, MOV — any standard video format</p>
              </label>

              <AnimatePresence>
                {fileName && (
                  <motion.div
                    initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
                    className="mt-4 flex items-center justify-between gap-3 rounded-xl border border-white/10 bg-white/[0.03] px-4 py-3"
                  >
                    <div className="flex min-w-0 items-center gap-3">
                      <FileVideo className="h-5 w-5 shrink-0 text-rose-400" />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-gray-200">{fileName}</p>
                        {selectedFile && (
                          <p className="text-xs text-gray-500">{(selectedFile.size / 1024 / 1024).toFixed(2)} MB</p>
                        )}
                      </div>
                    </div>
                    {!loading && (
                      <button onClick={clearFile} className="shrink-0 rounded-lg p-1.5 text-gray-500 hover:bg-white/[0.06] hover:text-gray-300">
                        <X className="h-4 w-4" />
                      </button>
                    )}
                  </motion.div>
                )}
              </AnimatePresence>

              <AnimatePresence>
                {message && (
                  <motion.div
                    initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
                    className={`mt-4 flex items-start gap-3 rounded-xl border-l-4 p-4 ${
                      status === 'success' ? 'border-emerald-500/60 bg-emerald-500/10'
                      : loading ? 'border-rose-500/60 bg-rose-500/10'
                      : 'border-rose-500/60 bg-rose-500/10'
                    }`}
                  >
                    {status === 'success' ? <CheckCircle size={20} className="mt-0.5 shrink-0 text-emerald-400" />
                      : loading ? <div className="mt-0.5 h-5 w-5 shrink-0 animate-spin rounded-full border-2 border-rose-400 border-t-transparent" />
                      : <AlertCircle size={20} className="mt-0.5 shrink-0 text-rose-400" />}
                    <div className="flex-1">
                      <p className="text-sm text-gray-200">{message}</p>
                      {loading && (
                        <div className="mt-3 h-1 w-full overflow-hidden rounded-full bg-rose-900/40">
                          <motion.div
                            className="h-full w-1/3 rounded-full bg-gradient-to-r from-rose-400 to-orange-400"
                            animate={{ x: ['-100%', '250%'] }}
                            transition={{ repeat: Infinity, duration: 1.4, ease: 'easeInOut' }}
                          />
                        </div>
                      )}
                      {!loading && framesProcessed > 0 && (
                        <p className="mt-1 text-xs text-gray-500">{framesProcessed} frames analysed</p>
                      )}
                    </div>
                  </motion.div>
                )}
              </AnimatePresence>

              <button
                onClick={handleStartDetection}
                disabled={!selectedFile || loading}
                className={`group relative mt-5 flex w-full items-center justify-center gap-2 overflow-hidden rounded-xl px-6 py-3.5 font-semibold text-white transition-all duration-300 ${
                  !selectedFile || loading
                    ? 'cursor-not-allowed bg-white/[0.04] text-gray-600'
                    : 'bg-gradient-to-r from-rose-500 to-orange-600 shadow-lg shadow-rose-500/20 hover:shadow-xl hover:shadow-rose-500/30'
                }`}
              >
                {!(!selectedFile || loading) && (
                  <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/25 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
                )}
                {loading ? (
                  <>
                    <div className="relative h-4 w-4 animate-spin rounded-full border-2 border-white/40 border-t-white" />
                    <span className="relative">Processing…</span>
                  </>
                ) : (
                  <>
                    <Play size={18} className="relative" />
                    <span className="relative">Start Detection</span>
                  </>
                )}
              </button>
            </div>
          </div>
        </ScrollReveal>

        {/* Result */}
        <AnimatePresence>
          {outputVideoUrl && (
            <motion.div
              initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}
              className="mt-8 overflow-hidden rounded-2xl border border-white/[0.08] bg-white/[0.025]"
            >
              <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3.5">
                <h2 className="flex items-center gap-2 text-sm font-semibold text-gray-100">
                  <FileCheck2 className="h-4 w-4 text-amber-300" />
                  Annotated result
                </h2>
                <span className="text-[11px] text-gray-500">{framesProcessed} frames</span>
              </div>
              <video src={outputVideoUrl} controls playsInline preload="metadata"
                     className="w-full bg-black" style={{ maxHeight: 480 }} />
              {!outputPlayable && (
                <p className="mt-2 text-xs text-amber-300">
                  The server produced this file with the {outputCodec || "fallback"} codec,
                  which browsers cannot decode. The file is valid and downloadable, but it
                  will not play here.
                </p>
              )}
            </motion.div>
          )}
        </AnimatePresence>

        {/* Recent uploads on this device */}
        {recentUploads.length > 0 && (
          <ScrollReveal delay={0.1}>
            <div className="mt-8 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.02]">
              <div className="flex items-center gap-2 border-b border-white/[0.06] px-5 py-3">
                <History className="h-4 w-4 text-gray-500" />
                <h3 className="text-sm font-semibold text-gray-300">Recent uploads on this device</h3>
              </div>
              <ul className="divide-y divide-white/[0.05]">
                {recentUploads.slice(-5).reverse().map((s, i) => (
                  <li key={i} className="flex items-center justify-between px-5 py-2.5 text-sm">
                    <span className="truncate text-gray-400">{s.file_name || 'video'}</span>
                    <span className="shrink-0 text-xs text-gray-600">
                      {s.frames_processed || 0} frames · {s.timestamp ? new Date(s.timestamp).toLocaleString() : '—'}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </ScrollReveal>
        )}

        {/* How it works, matching Home's pipeline card language */}
        <ScrollReveal delay={0.15}>
          <div className="mt-16">
            <p className="mb-3 text-center text-[11px] font-bold uppercase tracking-[0.18em] text-rose-400/80">
              How it works
            </p>
            <h2 className="mb-10 text-center text-3xl font-bold tracking-tight text-white">
              From clip to spoken hazard
            </h2>
            <div className="grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {STEPS.map((s, idx) => {
                const Icon = s.icon
                return (
                  <ScrollReveal key={s.step} delay={0.05 * idx}>
                    <div className="group relative h-full overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] p-6 transition duration-300 hover:-translate-y-1 hover:border-white/15 hover:bg-white/[0.05]">
                      <div className={`absolute inset-x-0 top-0 h-px bg-gradient-to-r ${s.accent} opacity-50 transition group-hover:opacity-100`} />
                      <div className={`mb-4 inline-flex rounded-xl bg-gradient-to-br ${s.accent} p-2.5 shadow-lg`}>
                        <Icon className="h-5 w-5 text-white" />
                      </div>
                      <p className="mb-1.5 text-[10px] font-bold uppercase tracking-[0.16em] text-gray-600">{s.step}</p>
                      <h3 className="mb-2 text-base font-semibold text-gray-50">{s.title}</h3>
                      <p className="text-[13px] leading-relaxed text-gray-400">{s.body}</p>
                    </div>
                  </ScrollReveal>
                )
              })}
            </div>
          </div>
        </ScrollReveal>

        <ScrollReveal delay={0.2}>
          <div className="mt-8 rounded-2xl border border-amber-400/20 bg-amber-500/[0.05] p-4 text-sm text-amber-100/90">
            <span className="font-semibold">Tip:</span> spoken alerts play through the
            backend process while a clip is analysed — keep your system volume on to
            hear them during processing.
          </div>
        </ScrollReveal>
      </div>
    </div>
  )
}
