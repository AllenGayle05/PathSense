import * as React from 'react'
import { NavLink } from 'react-router-dom'
import { Menu, X } from 'lucide-react'
import AccentLine from './ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'
import { useLocation } from 'react-router-dom'


/**
 * The navbar wears the accent of the page below it, and carries the same
 * travelling accent line every page uses on its cards. It is the one element
 * present on every route, so it is where the per-page identity is easiest to
 * read: the underline changes colour as you move between sections.
 */
const ROUTE_THEME = {
  '/': PAGE_THEME.home,
  '/upload': PAGE_THEME.upload,
  '/webcam': PAGE_THEME.webcam,
  '/vision-insights': PAGE_THEME.insights,
  '/path-memory': PAGE_THEME.memory,
  '/civic-connect': PAGE_THEME.civic,
  '/status': PAGE_THEME.status,
}

export default function Navbar() {
  const { pathname } = useLocation()
  const theme = ROUTE_THEME[pathname] || PAGE_THEME.home
  const [isOpen, setIsOpen] = React.useState(false)

  const toggleMenu = () => setIsOpen(!isOpen)

  const menuItems = [
    { name: 'Home', path: '/' },
    { name: 'Upload Video', path: '/upload' },
    { name: 'Live Webcam', path: '/webcam' },
    { name: 'Vision Insights', path: '/vision-insights' },
    { name: 'Path Memory', path: '/path-memory' },
    { name: 'Civic Connect', path: '/civic-connect' },
    { name: 'System Status', path: '/status' },
  ]

  return (
    <nav className="fixed w-full top-0 z-50 gradient-bg shadow-lg">
      <div className="pointer-events-none absolute inset-x-0 bottom-0 h-px bg-white/[0.07]" />
      <AccentLine tone={theme.line} duration={4.5} className="!top-auto bottom-0" />
      <div className="max-w-7xl mx-auto px-4">
        <div className="flex justify-between items-center h-16">
          {/* Logo */}
          <NavLink to="/" className="flex items-center gap-2 text-white font-bold text-2xl hover:opacity-80 transition">
            <div className="bg-white text-blue-600 rounded-lg p-2 font-bold">PS</div>
            <span>PathSense</span>
          </NavLink>

          {/* Desktop Menu */}
          <div className="hidden md:flex items-center gap-8">
            {menuItems.map((item) => (
              <NavLink
                key={item.name}
                to={item.path}
                className={({ isActive }) =>
                  `text-white hover:text-cyan-300 transition-all duration-300 font-medium relative pb-1 nav-link ${
                    isActive ? 'text-cyan-300 font-semibold' : ''
                  }`
                }
              >
                {item.name}
              </NavLink>
            ))}
          </div>

          {/* Mobile Menu Button */}
          <button onClick={toggleMenu} className="md:hidden text-white hover:text-blue-100 transition" aria-label="Toggle menu">
            {isOpen ? <X size={28} /> : <Menu size={28} />}
          </button>
        </div>

        {/* Mobile Menu */}
        {isOpen && (
          <div className="md:hidden bg-[#0f1724] border-t" style={{ borderColor: 'rgba(255,255,255,0.04)' }}>
            <div className="flex flex-col gap-4 py-4 px-4">
              {menuItems.map((item) => (
                <NavLink
                  key={item.name}
                  to={item.path}
                  className={({ isActive }) => `text-white hover:text-cyan-300 transition-all duration-300 font-medium ${isActive ? 'text-cyan-300 font-semibold' : ''}`}
                  onClick={() => setIsOpen(false)}
                >
                  {item.name}
                </NavLink>
              ))}
            </div>
          </div>
        )}
      </div>
    </nav>
  )
}
