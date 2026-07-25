import { useEffect, useRef, useState } from 'react'

export default function LiveWebcam() {
  const videoRef = useRef(null)
  const captureCanvasRef = useRef(null)
  const overlayCanvasRef = useRef(null)
  const streamRef = useRef(null)
  const intervalRef = useRef(null)
  const inFlightRef = useRef(false)
  const cameraReadyRef = useRef(false)
  const cameraReadyTimerRef = useRef(null)
  const isFirstFrameRef = useRef(true)
  const lastDetectionTimeRef = useRef(0)
  const lastStableDetectionsRef = useRef([])
  const lastStableGuidanceRef = useRef('Path clear')
  const consecutiveMissesRef = useRef(0)
  const lastSpokenRef = useRef('')
  const pathClearSpokenRef = useRef(false)
  const sessionStartTimeRef = useRef(null)
  const frameCountRef = useRef(0)
  const potholeCountRef = useRef(0)
  const detectionHoldMs = 900
  const detectionMissFrameLimit = 7
  const [isCameraOn, setIsCameraOn] = useState(false)
  const [error, setError] = useState('')
  const [backendState, setBackendState] = useState('idle')
  const [guidance, setGuidance] = useState('Path clear')
  const [detections, setDetections] = useState([])

  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

  const speakGuidance = (text) => {
    try {
      if (!window.speechSynthesis) return

      // Clear any pending/partial utterances before attempting new speech.
      window.speechSynthesis.cancel()

      if (!text || text.trim() === '') return

      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      utterance.pitch = 1
      window.speechSynthesis.speak(utterance)
      console.log('Speaking:', text)
    } catch (speechError) {
      console.error('[LiveWebcam] speech synthesis failed:', speechError)
    }
  }

  const normalizeGuidance = (rawGuidance) => {
    const normalized = String(rawGuidance || 'path clear').toLowerCase()
    // Video preview is mirrored, so left/right spoken guidance must be mirrored too.
    if (normalized === 'move left') return 'Move right'
    if (normalized === 'move right') return 'Move left'
    if (normalized === 'pothole ahead') return 'Pothole ahead'
    if (normalized === 'pothole detected') return 'Pothole detected'
    return 'Path clear'
  }

  const maybeSpeakGuidance = (nextGuidance) => {
    if (!cameraReadyRef.current) {
      return
    }

    if (!nextGuidance || nextGuidance.trim() === '') {
      return
    }

    const isPathClear = nextGuidance.toLowerCase() === 'path clear'

    if (nextGuidance !== lastSpokenRef.current && !isPathClear) {
      speakGuidance(nextGuidance)
      lastSpokenRef.current = nextGuidance
      pathClearSpokenRef.current = false
      return
    }

    if (isPathClear && !pathClearSpokenRef.current) {
      speakGuidance('Path clear')
      lastSpokenRef.current = 'Path clear'
      pathClearSpokenRef.current = true
    }
  }

  const drawDetections = (incomingDetections) => {
    const video = videoRef.current
    const overlay = overlayCanvasRef.current
    if (!video || !overlay) return

    const sourceWidth = video.videoWidth || 640
    const sourceHeight = video.videoHeight || 480
    overlay.width = sourceWidth
    overlay.height = sourceHeight
    overlay.style.width = `${video.clientWidth}px`
    overlay.style.height = `${video.clientHeight}px`

    const ctx = overlay.getContext('2d')
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, overlay.width, overlay.height)

    if (!Array.isArray(incomingDetections) || incomingDetections.length === 0) {
      return
    }

    ctx.strokeStyle = 'red'
    ctx.lineWidth = 4
    ctx.font = 'bold 16px Arial'

    incomingDetections.forEach((det) => {
      const box = det?.box
      if (!Array.isArray(box) || box.length !== 4) return
      const [x1, y1, x2, y2] = box
      const mirroredX1 = sourceWidth - x2
      const mirroredX2 = sourceWidth - x1
      const w = mirroredX2 - mirroredX1
      const h = y2 - y1

      const confidence = Number(det?.confidence || 0)
      const labelText = `Pothole ${confidence.toFixed(2)}`

      // Keep label fully visible even when box is near canvas edges.
      const paddingX = 6
      const labelHeight = 20
      const textWidth = ctx.measureText(labelText).width
      const labelWidth = Math.ceil(textWidth + paddingX * 2)
      const labelX = Math.max(0, Math.min(mirroredX1, sourceWidth - labelWidth))
      const labelY = Math.max(0, y1 - labelHeight)

      ctx.strokeRect(mirroredX1, y1, w, h)

      ctx.fillStyle = 'red'
      ctx.fillRect(labelX, labelY, labelWidth, labelHeight)

      ctx.fillStyle = 'white'
      ctx.fillText(labelText, labelX + paddingX, labelY + 15)
    })
  }

  const processFrame = async () => {
    const video = videoRef.current
    const canvas = captureCanvasRef.current

    if (!video || !canvas || !streamRef.current) {
      return
    }

    if (video.readyState < 2) {
      return
    }

    if (inFlightRef.current) {
      return
    }

    try {
      inFlightRef.current = true
      setBackendState('processing')

      canvas.width = video.videoWidth || 640
      canvas.height = video.videoHeight || 480

      const ctx = canvas.getContext('2d')
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height)

      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.75))
      if (!blob) {
        throw new Error('Failed to create frame blob')
      }

      const formData = new FormData()
      formData.append('file', blob, 'webcam-frame.jpg')

      console.log('[LiveWebcam] Sending frame to backend /detect')
      const response = await fetch(`${API_BASE_URL}/detect`, {
        method: 'POST',
        body: formData,
      })
      console.log('[LiveWebcam] Backend /detect status:', response.status)

      if (!response.ok) {
        const errText = await response.text()
        throw new Error(`Backend detect failed (${response.status}): ${errText}`)
      }

      const data = await response.json()
      console.log('[LiveWebcam] /detect response:', data)

      const nextDetections = Array.isArray(data?.detections) ? data.detections : []
      const nextGuidance = normalizeGuidance(data?.guidance)
      const hasDetections = nextDetections.length > 0
      const now = Date.now()

      if (hasDetections) {
        lastDetectionTimeRef.current = now
        consecutiveMissesRef.current = 0
        lastStableDetectionsRef.current = nextDetections
        lastStableGuidanceRef.current = nextGuidance
      } else {
        consecutiveMissesRef.current += 1
      }

      const shouldHoldDetection =
        lastStableDetectionsRef.current.length > 0 &&
        (now - lastDetectionTimeRef.current <= detectionHoldMs || consecutiveMissesRef.current <= detectionMissFrameLimit)

      const displayDetections = hasDetections
        ? nextDetections
        : shouldHoldDetection
        ? lastStableDetectionsRef.current
        : []

      const displayGuidance = hasDetections
        ? nextGuidance
        : shouldHoldDetection
        ? lastStableGuidanceRef.current
        : 'Path clear'

      if (!shouldHoldDetection && !hasDetections) {
        lastStableDetectionsRef.current = []
        lastStableGuidanceRef.current = 'Path clear'
      }

      console.log('[LiveWebcam] detections:', nextDetections)
      console.log('[LiveWebcam] guidance:', nextGuidance)

      drawDetections(displayDetections)
      setDetections(displayDetections)
      setGuidance(displayGuidance)
      frameCountRef.current += 1
      potholeCountRef.current += nextDetections.length

      if (isFirstFrameRef.current) {
        isFirstFrameRef.current = false
        setBackendState('active')
        return
      }

      maybeSpeakGuidance(displayGuidance)
      setBackendState('active')
    } catch (apiError) {
      console.error('[LiveWebcam] processFrame failed:', apiError)
      setBackendState('error')
      setError('Backend processing failed. Check backend logs and API URL.')
    } finally {
      inFlightRef.current = false
    }
  }

  const startCamera = async () => {
    try {
      setError('')
      setBackendState('idle')
      setGuidance('Path clear')
      setDetections([])
      cameraReadyRef.current = false
      if (cameraReadyTimerRef.current) {
        clearTimeout(cameraReadyTimerRef.current)
        cameraReadyTimerRef.current = null
      }
      isFirstFrameRef.current = true
      lastDetectionTimeRef.current = 0
      lastStableDetectionsRef.current = []
      lastStableGuidanceRef.current = 'Path clear'
      consecutiveMissesRef.current = 0
      lastSpokenRef.current = ''
      pathClearSpokenRef.current = false
      sessionStartTimeRef.current = Date.now()
      frameCountRef.current = 0
      potholeCountRef.current = 0
      const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      streamRef.current = stream

      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }

      setIsCameraOn(true)

      // Delay speech until camera stream/frame loop settles.
      cameraReadyTimerRef.current = setTimeout(() => {
        cameraReadyRef.current = true
      }, 800)

      if (intervalRef.current) {
        clearInterval(intervalRef.current)
      }
      intervalRef.current = setInterval(processFrame, 110)
      processFrame()
    } catch (err) {
      console.error('[LiveWebcam] startCamera failed:', err)
      setIsCameraOn(false)
      if (err && err.name === 'NotAllowedError') {
        setError('Camera permission denied. Please allow access and try again.')
      } else {
        setError('Unable to access the camera.')
      }
    }
  }

  const stopCamera = () => {
    cameraReadyRef.current = false
    isFirstFrameRef.current = true
    lastDetectionTimeRef.current = 0
    lastStableDetectionsRef.current = []
    lastStableGuidanceRef.current = 'Path clear'
    consecutiveMissesRef.current = 0
    if (cameraReadyTimerRef.current) {
      clearTimeout(cameraReadyTimerRef.current)
      cameraReadyTimerRef.current = null
    }

    if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }

    if (videoRef.current) {
      videoRef.current.srcObject = null
    }

    if (overlayCanvasRef.current) {
      const ctx = overlayCanvasRef.current.getContext('2d')
      ctx.clearRect(0, 0, overlayCanvasRef.current.width, overlayCanvasRef.current.height)
    }

    setIsCameraOn(false)
    setBackendState('idle')
    setGuidance('Path clear')
    setDetections([])

    // Save session stats to localStorage
    if (sessionStartTimeRef.current && (frameCountRef.current > 0 || potholeCountRef.current > 0)) {
      try {
        const duration = Math.round((Date.now() - sessionStartTimeRef.current) / 1000)
        const sessionData = {
          potholes_detected: potholeCountRef.current,
          frames_processed: frameCountRef.current,
          detection_rate: frameCountRef.current > 0 ? Math.round((potholeCountRef.current / frameCountRef.current) * 100) : 0,
          session_duration: duration,
          timestamp: new Date().toISOString(),
          mode: 'live',
        }
        const existing = JSON.parse(localStorage.getItem('sessionStats')) || []
        existing.push(sessionData)
        localStorage.setItem('sessionStats', JSON.stringify(existing))
        console.log('[LiveWebcam] Session stats saved:', sessionData)
      } catch (err) {
        console.error('[LiveWebcam] Failed to save session stats:', err)
      }
    }
  }

  useEffect(() => {
    return () => {
      stopCamera()
      try {
        window.speechSynthesis.cancel()
      } catch (e) {
        console.error('[LiveWebcam] cleanup speech cancel failed:', e)
      }
    }
  }, [])

  return (
    <div className="pt-16 min-h-screen bg-gradient-to-br from-[#070b1d] via-[#0b1635] to-[#120a2e] text-white">
      <div className="max-w-4xl mx-auto px-4 py-12">
        <div className="text-center mb-10">
          <h1 className="text-4xl font-bold mb-3">Live Webcam</h1>
          <p className="text-gray-300">Enable your camera to preview the live feed locally.</p>
        </div>

        <div className="mb-4 flex items-center justify-center gap-3">
          <span
            className={`px-3 py-1 rounded-full text-sm font-semibold ${
              isCameraOn ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-500/20 text-slate-300'
            }`}
          >
            {isCameraOn ? 'Camera ON' : 'Camera OFF'}
          </span>
          <span
            className={`px-3 py-1 rounded-full text-sm font-semibold ${
              backendState === 'active'
                ? 'bg-cyan-500/20 text-cyan-300'
                : backendState === 'processing'
                ? 'bg-blue-500/20 text-blue-300'
                : backendState === 'error'
                ? 'bg-red-500/20 text-red-300'
                : 'bg-slate-500/20 text-slate-300'
            }`}
          >
            {backendState === 'active'
              ? 'Backend processing active'
              : backendState === 'processing'
              ? 'Sending frames to backend'
              : backendState === 'error'
              ? 'Backend processing error'
              : 'Backend idle'}
          </span>
        </div>

        <div className="mb-5 rounded-lg border border-cyan-400/20 bg-cyan-500/5 px-4 py-3 text-center">
          <p className="text-sm text-cyan-200">
            Guidance: <span className="font-semibold">{guidance}</span>
          </p>
          <p className="text-xs text-cyan-300/90 mt-1">Detections: {detections.length}</p>
        </div>

        {error && (
          <div className="mb-6 rounded-lg border border-red-400/30 bg-red-500/10 px-4 py-3 text-red-200 text-center">
            {error}
          </div>
        )}

        <div className="rounded-2xl border border-cyan-400/20 bg-black/40 p-4 shadow-[0_0_40px_rgba(8,145,178,0.18)]">
          <div className="relative overflow-hidden rounded-xl bg-black aspect-video flex items-center justify-center">
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              className="h-full w-full object-cover"
              style={{ transform: 'scaleX(-1)' }}
            />
            <canvas
              ref={overlayCanvasRef}
              className="absolute inset-0 w-full h-full pointer-events-none"
            />
            {!isCameraOn && (
              <div className="absolute inset-0 flex items-center justify-center text-center px-6">
                <div>
                  <p className="text-lg font-semibold text-cyan-300 mb-2">Camera preview is inactive</p>
                  <p className="text-sm text-gray-400">Start the camera to show the live feed here.</p>
                </div>
              </div>
            )}
          </div>
        </div>
        <canvas ref={captureCanvasRef} className="hidden" />

        <div className="mt-6 flex gap-4">
          {!isCameraOn ? (
            <button
              onClick={startCamera}
              className="flex-1 rounded-xl bg-gradient-to-r from-blue-500 to-cyan-400 px-6 py-3 font-semibold text-white shadow-lg transition hover:scale-[1.01]"
            >
              Enable Camera
            </button>
          ) : (
            <button
              onClick={stopCamera}
              className="flex-1 rounded-xl bg-gradient-to-r from-slate-700 to-slate-900 px-6 py-3 font-semibold text-white shadow-lg transition hover:scale-[1.01]"
            >
              Disable Camera
            </button>
          )}
        </div>

        <div className="mt-10 grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-white/10 bg-white/5 p-5">
            <h2 className="text-lg font-semibold mb-2">How It Works</h2>
            <p className="text-sm text-gray-300">Frames are captured and sent to backend /detect once per second for pothole guidance.</p>
          </div>
          <div className="rounded-xl border border-white/10 bg-white/5 p-5">
            <h2 className="text-lg font-semibold mb-2">Tip</h2>
            <p className="text-sm text-gray-300">If your browser blocks the camera, allow permission and try again.</p>
          </div>
        </div>
      </div>
    </div>
  )
}
