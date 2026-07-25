import { useEffect, useState } from 'react'
import { motion } from 'framer-motion'
import { Server, Database, Volume2, Camera } from 'lucide-react'
import StatusCard from '../components/StatusCard'
import DashboardOrb from '../components/DashboardOrb'

export default function Status() {
  const [backendReachable, setBackendReachable] = useState(false)
  const [systemState, setSystemState] = useState('unknown')
  const [audioStatus, setAudioStatus] = useState('Standby')
  const [detectionEngine, setDetectionEngine] = useState('Ready')
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const res = await fetch('http://127.0.0.1:8000/status')
        const data = await res.json()
        
        // If fetch succeeds, backend is reachable
        setBackendReachable(true)
        const state = data.state || 'idle'
        setSystemState(state)
        
        // Map state to audio/detection statuses
        if (state === 'idle') {
          setAudioStatus('Standby')
          setDetectionEngine('Ready')
        } else if (state === 'processing') {
          setAudioStatus('Audio Active')
          setDetectionEngine('Active')
        } else if (state === 'completed') {
          setAudioStatus('Standby')
          setDetectionEngine('Ready')
        } else if (state === 'error') {
          setAudioStatus('Disabled')
          setDetectionEngine('Error')
        }
      } catch (e) {
        // Only mark as unreachable if fetch actually fails
        setBackendReachable(false)
        setSystemState('unknown')
        setAudioStatus('Unknown')
        setDetectionEngine('Unknown')
      }
      setLoading(false)
    }

    fetchStatus()
    const interval = setInterval(fetchStatus, 3000)
    return () => clearInterval(interval)
  }, [])

  const stats = [
    {
      label: 'System State',
      value: backendReachable 
        ? (systemState === 'idle' ? 'Backend Online' : systemState === 'processing' ? 'Processing' : systemState === 'completed' ? 'Completed' : systemState === 'error' ? 'Error' : 'Backend Online')
        : 'Backend not reachable',
      icon: Server,
    },
    {
      label: 'Audio Alerts',
      value: backendReachable ? audioStatus : 'Unknown',
      icon: Volume2,
    },
    {
      label: 'Detection Engine',
      value: backendReachable ? detectionEngine : 'Unknown',
      icon: Database,
    },
    {
      label: 'Video Upload',
      value: 'Available',
      icon: Camera,
    },
  ]

  return (
    <div className="pt-16 min-h-screen">
      <div className="max-w-6xl mx-auto px-4 py-12 relative">
        {/* UNDO: remove <DashboardOrb /> to disable dashboard animation */}
        <DashboardOrb />
        
        <div className="relative z-10">
          {/* Header */}
          <motion.div 
            className="text-center mb-12"
            initial={{ opacity: 0, y: -20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.6, ease: "easeOut" }}
          >
            <h1 className="mb-4">System Status Dashboard</h1>
            <motion.p 
              className="text-lg"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.2, duration: 0.6 }}
            >
              Real-time status of PathSense components
            </motion.p>
            <motion.p 
              className="text-sm text-gray-400 mt-2"
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ delay: 0.3, duration: 0.6 }}
            >
              Status updates automatically from backend
            </motion.p>
          </motion.div>

          {/* Status Grid */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mb-12">
          {stats.map((stat, idx) => (
            <StatusCard
              key={idx}
              title={stat.label}
              status={stat.value}
              icon={stat.icon}
              delay={idx * 0.1}
            />
          ))}
        </div>

        {/* Processing Indicator */}
        {systemState === 'processing' && (
          <motion.div
            className="card p-6 mb-8 border-l-4 border-yellow-400 bg-yellow-500/10"
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
          >
            <div className="flex items-center gap-4">
              <div className="animate-spin">
                <div className="w-8 h-8 border-2 border-yellow-400 border-t-yellow-200 rounded-full"></div>
              </div>
              <div>
                <h3 className="font-bold text-yellow-300">Video Processing Active</h3>
                <p className="text-sm text-yellow-200">Analyzing frames for pothole detection • Audio alerts enabled</p>
              </div>
            </div>
          </motion.div>
        )}

        {/* Details Section */}
        <motion.div 
          className="card p-8 mb-8"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5, duration: 0.6 }}
        >
          <h2 className="text-2xl font-bold text-gray-900 mb-6">System Information</h2>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            {/* Backend Info */}
            <div>
              <h3 className="font-bold text-lg mb-4">Backend Service</h3>
              <div className="space-y-3">
                <div className="flex justify-between">
                  <span className="text-muted">Server:</span>
                  <span className="font-semibold">http://127.0.0.1:8000</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Framework:</span>
                  <span className="font-semibold">FastAPI</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Status:</span>
                  <span className={`font-semibold ${backendReachable ? 'text-green-400' : 'text-red-400'}`}>
                    {loading ? 'Checking...' : (backendReachable ? 'Running' : 'Stopped')}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Swagger Docs:</span>
                  <a href="http://127.0.0.1:8000/docs" target="_blank" rel="noopener noreferrer" className="font-semibold text-cyan-400 hover:text-cyan-300">
                    /docs
                  </a>
                </div>
              </div>
            </div>

            {/* Model Info */}
            <div>
              <h3 className="font-bold text-lg mb-4">AI Model</h3>
              <div className="space-y-3">
                <div className="flex justify-between">
                  <span className="text-muted">Model:</span>
                  <span className="font-semibold">YOLOv8</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Purpose:</span>
                  <span className="font-semibold">Object Detection</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Status:</span>
                  <span className="font-semibold text-green-400">Loaded</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Detects:</span>
                  <span className="font-semibold">Potholes, Hazards</span>
                </div>
              </div>
            </div>

            {/* Audio Info */}
            <div>
              <h3 className="font-bold text-lg mb-4">Audio System</h3>
              <div className="space-y-3">
                <div className="flex justify-between">
                  <span className="text-muted">Voice Alerts:</span>
                  <span className="font-semibold text-green-400">Enabled</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Processing:</span>
                  <span className="font-semibold">Backend</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Languages:</span>
                  <span className="font-semibold">Multiple</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Accessibility:</span>
                  <span className="font-semibold">High Priority</span>
                </div>
              </div>
            </div>

            {/* Frontend Info */}
            <div>
              <h3 className="font-bold text-lg mb-4">Frontend</h3>
              <div className="space-y-3">
                <div className="flex justify-between">
                  <span className="text-muted">Framework:</span>
                  <span className="font-semibold">React 19</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Build Tool:</span>
                  <span className="font-semibold">Vite</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Styling:</span>
                  <span className="font-semibold">Tailwind CSS</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted">Status:</span>
                  <span className="font-semibold text-green-400">Running</span>
                </div>
              </div>
            </div>
          </div>
        </motion.div>

        {/* Available Endpoints */}
        <motion.div 
          className="card p-8 mb-8"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.6, duration: 0.6 }}
        >
          <h2 className="text-2xl font-bold mb-6">Available Endpoints</h2>
          
          <div className="space-y-4">
            <motion.div 
              className="border-l-4 border-blue-500 pl-4 py-2"
              whileHover={{ x: 5 }}
              transition={{ type: "spring", stiffness: 300 }}
            >
              <p className="font-mono text-sm bg-blue-500/10 text-blue-300 p-2 rounded mb-2">POST /start-video</p>
              <p className="text-gray-200">Initiates video processing for hazard detection</p>
            </motion.div>

            <motion.div 
              className="border-l-4 border-purple-600 pl-4 py-2"
              whileHover={{ x: 5 }}
              transition={{ type: "spring", stiffness: 300 }}
            >
              <p className="font-mono text-sm bg-purple-600/10 text-purple-300 p-2 rounded mb-2">GET /docs</p>
              <p className="text-gray-200">Interactive API documentation (Swagger UI)</p>
            </motion.div>

            <motion.div 
              className="border-l-4 border-pink-600 pl-4 py-2"
              whileHover={{ x: 5 }}
              transition={{ type: "spring", stiffness: 300 }}
            >
              <p className="font-mono text-sm bg-pink-600/10 text-pink-300 p-2 rounded mb-2">Future: POST /stream-frames</p>
              <p className="text-gray-200">Stream webcam frames for real-time detection (Phase 2)</p>
            </motion.div>
          </div>
        </motion.div>

        {/* Troubleshooting */}
        <motion.div 
          className="bg-yellow-400/10 border-l-4 border-yellow-400 p-8 rounded-xl"
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.7, duration: 0.6 }}
        >
          <h3 className="font-bold text-lg text-yellow-400 mb-4">💡 Troubleshooting</h3>
          
          <div className="space-y-4 text-gray-200">
            <div>
              <p className="font-semibold mb-1 text-red-400">❌ Backend Status: Stopped</p>
              <p className="text-sm">Make sure the FastAPI backend is running at http://127.0.0.1:8000. Start it with: <code className="bg-red-500/20 text-red-300 px-2 py-1 rounded">python backend/app.py</code></p>
            </div>

            <div>
              <p className="font-semibold mb-1 text-yellow-400">🎤 No Audio Alerts</p>
              <p className="text-sm">Check your system volume and speaker settings. Ensure the backend is processing files.</p>
            </div>

            <div>
              <p className="font-semibold mb-1 text-blue-400">📹 Camera Not Working</p>
              <p className="text-sm">Check browser permissions for camera access. Try a different browser if issues persist.</p>
            </div>

            <div>
              <p className="font-semibold mb-1 text-green-400">📤 Upload Fails</p>
              <p className="text-sm">Verify the backend is running and the video file is in a supported format (MP4, WebM, etc).</p>
            </div>
          </div>
        </motion.div>

        {/* Auto-refresh Info */}
        <motion.div 
          className="mt-8 text-center text-gray-400"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.9, duration: 0.6 }}
        >
          <p className="text-sm">Status updates automatically every 2 seconds</p>
        </motion.div>
        </div>
      </div>
    </div>
  )
}
