import { BrowserRouter as Router, Routes, Route } from 'react-router-dom'
import Navbar from './components/Navbar'
import Footer from './components/Footer'
import PageTransition from './components/PageTransition'
import Home from './pages/Home'
import UploadVideo from './pages/UploadVideo'
import LiveWebcam from './pages/LiveWebcam'
import Status from './pages/Status'
import VisionInsights from './pages/VisionInsights'
import PathMemory from './pages/PathMemory'
import CivicConnect from './pages/CivicConnect'
import NotFound from './pages/NotFound'

export default function App() {
  return (
    <Router>
      <div className="flex flex-col min-h-screen">
        <Navbar />

        <main className="flex-1">
          <Routes>
            {/* HOME / DASHBOARD (enhanced animation only here) */}
            {/* Home brings its own background treatment, so the decorative
                ring overlay is no longer applied over it -- two competing
                background layers read as visual noise on a landing page. The
                route itself is unchanged. */}
            <Route
              path="/"
              element={
                <PageTransition>
                  <Home />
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
              path="/path-memory"
              element={
                <PageTransition>
                  <PathMemory />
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

            {/* Catch-all. Without this an unknown URL rendered the navbar and
                footer with an empty band between them, which reads as a broken
                build rather than a wrong address. */}
            <Route
              path="*"
              element={
                <PageTransition>
                  <NotFound />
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
