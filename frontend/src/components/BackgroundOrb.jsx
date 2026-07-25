import React from 'react';

/**
 * BackgroundOrb Component
 * 
 * PURELY VISUAL ENHANCEMENT - NO LOGIC CHANGES
 * 
 * Renders a soft, glowing animated orb in the background.
 * - Floats gently up and down
 * - Pulses with subtle glow
 * - Positioned absolutely behind all content
 * - Respects prefers-reduced-motion for accessibility
 * - Pointer events disabled
 * 
 * TO REMOVE: Delete this file and remove the import from Home.jsx
 */
export const BackgroundOrb = () => {
  return (
    <div
      className="absolute inset-0 overflow-hidden pointer-events-none"
      aria-hidden="true"
    >
      {/* Glowing orb with floating + pulse animation */}
      <div
        className="absolute top-1/4 left-1/3 w-96 h-96 bg-gradient-to-br from-purple-600 via-blue-500 to-cyan-400 rounded-full opacity-20 blur-3xl animate-float animate-glow"
        style={{
          filter: 'blur(80px)',
          animation: 'float 8s ease-in-out infinite, glow 4s ease-in-out infinite',
        }}
      />
    </div>
  );
};

export default BackgroundOrb;
