/**
 * DashboardOrb Component
 * Enhanced animated gradient orb for System Status Dashboard background
 * 
 * UNDO INSTRUCTIONS:
 * 1. Delete this file (DashboardOrb.jsx)
 * 2. Remove the import from Status.jsx
 * 3. Remove the <DashboardOrb /> element from Status.jsx
 * 4. Remove CSS keyframes (rotate-slow-dash, float-orb) from index.css if not used elsewhere
 * 
 * VISUAL ONLY - No logic, no functionality changes
 */

import { motion } from 'framer-motion'

export default function DashboardOrb() {
  return (
    <div
      className="absolute inset-0 overflow-hidden pointer-events-none"
      style={{ zIndex: 0 }}
      aria-hidden="true"
    >
      {/* Main rotating orb */}
      <motion.div
        className="absolute"
        animate={{
          rotate: 360,
        }}
        transition={{
          duration: 20,
          ease: "linear",
          repeat: Infinity,
        }}
        style={{
          width: '700px',
          height: '700px',
          borderRadius: '50%',
          background: 'conic-gradient(from 0deg, rgba(6, 182, 212, 0.18) 0deg, rgba(59, 130, 246, 0.15) 90deg, rgba(139, 92, 246, 0.18) 180deg, rgba(236, 72, 153, 0.12) 270deg, rgba(6, 182, 212, 0.18) 360deg)',
          filter: 'blur(100px)',
          top: '50%',
          left: '50%',
          transform: 'translate(-50%, -50%)',
        }}
      />

      {/* Floating accent glow 1 */}
      <motion.div
        animate={{
          y: [0, 30, 0],
          opacity: [0.1, 0.15, 0.1],
        }}
        transition={{
          duration: 8,
          ease: "easeInOut",
          repeat: Infinity,
        }}
        style={{
          position: 'absolute',
          width: '450px',
          height: '450px',
          borderRadius: '50%',
          background: 'radial-gradient(circle at 35% 35%, rgba(6, 182, 212, 0.12), transparent)',
          filter: 'blur(90px)',
          top: '20%',
          left: '25%',
        }}
      />

      {/* Floating accent glow 2 */}
      <motion.div
        animate={{
          y: [0, -25, 0],
          opacity: [0.08, 0.13, 0.08],
        }}
        transition={{
          duration: 10,
          ease: "easeInOut",
          repeat: Infinity,
          delay: 1,
        }}
        style={{
          position: 'absolute',
          width: '380px',
          height: '380px',
          borderRadius: '50%',
          background: 'radial-gradient(circle at 65% 65%, rgba(139, 92, 246, 0.1), transparent)',
          filter: 'blur(85px)',
          top: '55%',
          right: '20%',
        }}
      />

      {/* Pulsing center glow */}
      <motion.div
        animate={{
          scale: [1, 1.15, 1],
          opacity: [0.05, 0.1, 0.05],
        }}
        transition={{
          duration: 6,
          ease: "easeInOut",
          repeat: Infinity,
        }}
        style={{
          position: 'absolute',
          width: '500px',
          height: '500px',
          borderRadius: '50%',
          background: 'radial-gradient(circle, rgba(59, 130, 246, 0.08), transparent 70%)',
          filter: 'blur(70px)',
          top: '50%',
          left: '50%',
          transform: 'translate(-50%, -50%)',
        }}
      />
    </div>
  );
}
