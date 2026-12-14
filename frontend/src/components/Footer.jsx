export default function Footer() {
  return (
    <footer className="bg-gray-900 text-gray-300 py-8 mt-12">
      <div className="max-w-7xl mx-auto px-4">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-8 mb-8">
          {/* About */}
          <div>
            <h3 className="text-white font-bold text-lg mb-4">PathSense</h3>
            <p className="text-sm">
              A research prototype: live visual hazard detection combined with
              route-aware persistent hazard memory for repeated pedestrian
              traversals. Not a certified mobility aid.
            </p>
          </div>

          {/* Quick Links */}
          <div>
            <h4 className="text-white font-bold mb-4">Quick Links</h4>
            <ul className="text-sm space-y-2">
              <li><a href="#" className="hover:text-white transition">Home</a></li>
              <li><a href="#" className="hover:text-white transition">Upload Video</a></li>
              <li><a href="#" className="hover:text-white transition">Live Webcam</a></li>
              <li><a href="#" className="hover:text-white transition">System Status</a></li>
            </ul>
          </div>

          {/* Info */}
          <div>
            <h4 className="text-white font-bold mb-4">Technology</h4>
            <ul className="text-sm space-y-2">
              <li>React + Vite</li>
              <li>Tailwind CSS</li>
              <li>FastAPI Backend</li>
              <li>YOLOv8 Detection</li>
            </ul>
          </div>
        </div>

        <div className="border-t border-gray-700 pt-4 text-center text-sm">
          <p>&copy; 2025 PathSense. Research prototype — not a certified mobility aid.</p>
        </div>
      </div>
    </footer>
  )
}
