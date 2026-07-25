import { useState } from 'react'
import { Upload, Play, AlertCircle, CheckCircle } from 'lucide-react'

export default function UploadVideo() {
  const [selectedFile, setSelectedFile] = useState(null)
  const [loading, setLoading] = useState(false)
  const [message, setMessage] = useState('')
  const [status, setStatus] = useState('') // 'success', 'error', ''
  const [fileName, setFileName] = useState('')
  const [outputVideoUrl, setOutputVideoUrl] = useState('')
  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

  const resetUIState = () => {
    setLoading(false)
    setMessage('')
    setStatus('')
    setOutputVideoUrl('')
  }

  const handleFileChange = (e) => {
    const file = e.target.files[0]
    resetUIState()
    if (file && file.type.startsWith('video/')) {
      setSelectedFile(file)
      setFileName(file.name)
      setStatus('')
      setMessage('')
    } else {
      setMessage('Please select a valid video file')
      setStatus('error')
      setSelectedFile(null)
      setFileName('')
    }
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
      const framesProcessed = data?.frames_processed || 0

      setMessage(serverMessage)
      setStatus(serverMessage.toLowerCase().includes('no pothole') ? 'success' : 'error')

      if (outputPath) {
        setOutputVideoUrl(`http://localhost:8000/output/output.mp4?t=${Date.now()}`)
      }

      // Save session stats to localStorage
      if (detectionStartTime) {
        try {
          const duration = Math.round((Date.now() - detectionStartTime) / 1000)
          const potholeDetected = serverMessage.toLowerCase().includes('pothole detected')
          const sessionData = {
            potholes_detected: potholeDetected ? 1 : 0,
            frames_processed: framesProcessed,
            detection_rate: framesProcessed > 0 ? (potholeDetected ? 100 : 0) : 0,
            session_duration: duration,
            timestamp: new Date().toISOString(),
            mode: 'video',
          }
          const existing = JSON.parse(localStorage.getItem('sessionStats')) || []
          existing.push(sessionData)
          localStorage.setItem('sessionStats', JSON.stringify(existing))
          console.log('[UploadVideo] Session stats saved:', sessionData)
        } catch (err) {
          console.error('[UploadVideo] Failed to save session stats:', err)
        }
      }
    } catch (error) {
      console.error('[UploadVideo] detect-video failed:', error)
      setStatus('error')
      if (error?.name === 'AbortError') {
        setMessage('⚠ Processing timed out. Please try a shorter video.')
      } else {
        setMessage(`Error: ${error.message}`)
      }
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="pt-16 min-h-screen">
      <div className="max-w-4xl mx-auto px-4 py-12">
        {/* Header */}
        <div className="text-center mb-12">
          <h1 className="mb-4">Upload Video for Detection</h1>
          <p className="text-lg">
            Upload a video file and let our AI detect hazards and potholes
          </p>
        </div>

        {/* Upload Card */}
        <div className="card overflow-hidden mb-8">
          <div className="bg-gradient-to-r from-blue-600 to-purple-600 p-8">
            <div className="text-center text-white">
              <Upload size={48} className="mx-auto mb-4" />
              <h2 className="text-2xl font-bold mb-2">Upload Your Video</h2>
              <p className="text-blue-100">Select a video file (MP4, WebM, etc.)</p>
            </div>
          </div>

          <div className="p-8">
            {/* File Input */}
            <div className="mb-6">
              <label className="block mb-4">
                <div className="border-2 border-dashed border-cyan-500/40 rounded-lg p-8 text-center cursor-pointer hover:border-cyan-500/60 hover:bg-cyan-500/5 transition">
                  <input
                    type="file"
                    accept="video/*"
                    onChange={handleFileChange}
                    className="hidden"
                    disabled={loading}
                  />
                  <Upload size={32} className="mx-auto mb-2 text-cyan-400" />
                  <p className="font-semibold">Click to select or drag and drop</p>
                  <p className="text-muted text-sm mt-1">Video formats: MP4, WebM, MOV, etc.</p>
                </div>
              </label>
            </div>

            {/* File Info */}
            {fileName && (
              <div className="card p-4 mb-6">
                <p>
                  <span className="font-semibold">Selected file:</span> {fileName}
                </p>
                <p className="text-muted text-sm mt-1">
                  Size: {(selectedFile.size / 1024 / 1024).toFixed(2)} MB
                </p>
              </div>
            )}

            {/* Messages */}
            {message && (
              <div
                className={`border-l-4 rounded-lg p-4 mb-6 flex items-start gap-3 ${
                  status === 'success'
                    ? 'bg-green-500/10 border-green-500/40'
                    : loading
                    ? 'bg-blue-500/10 border-blue-500/40'
                    : 'bg-red-500/10 border-red-500/40'
                }`}
              >
                {status === 'success' ? (
                  <CheckCircle size={20} className="flex-shrink-0 mt-0.5 text-green-400" />
                ) : loading ? (
                  <div className="flex items-center gap-2 flex-shrink-0 mt-0.5">
                    <div className="animate-spin">
                      <div className="w-5 h-5 border-2 border-blue-400 border-t-blue-200 rounded-full"></div>
                    </div>
                  </div>
                ) : (
                  <AlertCircle size={20} className="flex-shrink-0 mt-0.5 text-red-400" />
                )}
                <div className="flex-1">
                  <p className="text-sm">{message}</p>
                  {loading && (
                    <div className="mt-3 space-y-2">
                      <p className="text-xs text-blue-300">🎯 Frame Analysis: In Progress</p>
                      <div className="w-full h-1 bg-blue-900/40 rounded-full overflow-hidden">
                        <div className="h-full bg-gradient-to-r from-blue-400 to-cyan-300 rounded-full animate-pulse"></div>
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}

            {/* Start Button */}
            <div className="mb-6">
              <button
                onClick={handleStartDetection}
                disabled={!selectedFile || loading}
                className={`w-full py-3 px-6 rounded-xl font-semibold text-white flex items-center justify-center gap-2 transform transition-all duration-300 ${
                  !selectedFile || loading
                    ? 'bg-gray-500/40 cursor-not-allowed'
                    : 'bg-gradient-to-r from-blue-500 to-cyan-400 hover:scale-105 hover:shadow-[0_0_30px_rgba(6,182,212,0.4)] active:scale-95 focus:outline-none focus-visible:ring-4 focus-visible:ring-cyan-400/40'
                }`}
              >
                {loading ? (
                  <>
                    <div className="animate-spin">⏳</div>
                    Processing...
                  </>
                ) : (
                  <>
                    <Play size={20} />
                    Start Detection
                  </>
                )}
              </button>
              {loading && (
                <div className="mt-3 flex flex-col items-center gap-2 text-center">
                  <p className="text-sm text-blue-200 font-medium">Processing video...</p>
                  <div className="w-6 h-6 rounded-full border-2 border-cyan-300 border-t-transparent animate-spin"></div>
                  <p className="text-xs text-center text-muted">Processing video • running analysis</p>
                </div>
              )}
            </div>
          </div>
        </div>

        {/* Info Section */}
        <div className="card p-8">
          <h3 className="text-2xl font-bold mb-6">How It Works</h3>
          
          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            <div>
              <h4 className="font-bold text-lg mb-3 flex items-center gap-2">
                <span className="bg-cyan-500/30 border border-cyan-500/50 text-cyan-300 rounded-full w-8 h-8 flex items-center justify-center text-sm font-bold">1</span>
                Upload Your Video
              </h4>
              <p className="text-muted">
                Select any video file from your computer containing a walking path or road.
              </p>
            </div>

            <div>
              <h4 className="font-bold text-lg mb-3 flex items-center gap-2">
                <span className="bg-cyan-500/30 border border-cyan-500/50 text-cyan-300 rounded-full w-8 h-8 flex items-center justify-center text-sm font-bold">2</span>
                Processing & Detection
              </h4>
              <p className="text-muted">
                Our AI model analyzes the video frame-by-frame to identify hazards.
              </p>
            </div>

            <div>
              <h4 className="font-bold text-lg mb-3 flex items-center gap-2">
                <span className="bg-cyan-500/30 border border-cyan-500/50 text-cyan-300 rounded-full w-8 h-8 flex items-center justify-center text-sm font-bold">3</span>
                Audio Alerts
              </h4>
              <p className="text-muted">
                The backend plays voice alerts when hazards are detected (no frontend audio handling).
              </p>
            </div>

            <div>
              <h4 className="font-bold text-lg mb-3 flex items-center gap-2">
                <span className="bg-cyan-500/30 border border-cyan-500/50 text-cyan-300 rounded-full w-8 h-8 flex items-center justify-center text-sm font-bold">4</span>
                Results Ready
              </h4>
              <p className="text-muted">
                View the processed video with hazard annotations and detailed detection report.
              </p>
            </div>
          </div>
        </div>

        {/* Note */}
        <div className="mt-8 card border-l-4 border-amber-500/40 p-4">
          <p className="text-sm">
            <span className="font-semibold">💡 Tip:</span> Audio alerts are handled by the backend. Make sure your system volume is on and speakers are ready to listen for alerts during processing.
          </p>
        </div>
      </div>
    </div>
  )
}
