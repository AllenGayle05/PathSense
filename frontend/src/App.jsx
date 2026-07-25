import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import Navbar from './components/Navbar'
import Footer from './components/Footer'
import PageTransition from './components/PageTransition'
import Home from './pages/Home'
import UploadVideo from './pages/UploadVideo'
import LiveWebcam from './pages/LiveWebcam'
import Status from './pages/Status'
import VisionInsights from './pages/VisionInsights'
import CivicConnect from './pages/CivicConnect'

/**
 * Dashboard animation wrapper
 * (Only affects Home page)
 */
function AnimatedDashboard({ children }) {
  return (
    <div className="relative overflow-hidden">
      {/* Soft animated background ring */}
      <div className="absolute inset-0 flex items-center justify-center pointer-events-none">
        <div className="w-[420px] h-[420px] rounded-full border-4 border-cyan-400/30 animate-pulse"></div>
        <div className="absolute w-[520px] h-[520px] rounded-full border border-purple-400/20 animate-spin-slow"></div>
      </div>

      {/* Actual dashboard content */}
      <div className="relative z-10">
        {children}
      </div>
    </div>
  )
}

export default function App() {
  return (
    <Router>
      <div className="flex flex-col min-h-screen">
        <Navbar />

        <main className="flex-1">
          <Routes>
            {/* HOME / DASHBOARD (enhanced animation only here) */}
            <Route
              path="/"
              element={
                <PageTransition>
                  <AnimatedDashboard>
                    <Home />
                  </AnimatedDashboard>
                </PageTransition>
              }
            />

            {/* OTHER PAGES – UNCHANGED */}
            <Route
              path="/upload"
              element={
                <PageTransition>
                  <UploadVideo />
                </PageTransition>
              }
            />
            <Route
              path="/webcam"
              element={
                <PageTransition>
                  <LiveWebcam />
                </PageTransition>
              }
            />
            <Route
              path="/status"
              element={
                <PageTransition>
                  <Status />
                </PageTransition>
              }
            />
            <Route
              path="/vision-insights"
              element={
                <PageTransition>
                  <VisionInsights />
                </PageTransition>
              }
            />
            <Route
              path="/civic-connect"
              element={
                <PageTransition>
                  <CivicConnect />
                </PageTransition>
              }
            />
          </Routes>
        </main>

        <Footer />
      </div>
    </Router>
  )
}
