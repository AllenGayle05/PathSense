import { motion } from 'framer-motion'

/**
 * The sweeping accent line that runs along the top edge of a panel.
 *
 * This started life inside Civic Connect's live report strip and was the one
 * piece of motion on the site that read as "this thing is alive" rather than
 * as decoration. It is pulled out here so every page can carry it in its own
 * accent colour instead of Civic Connect owning the idea alone.
 *
 * Purely presentational: it reports nothing and is driven by a fixed timer,
 * never by data. `tone` is a Tailwind `via-*` class from PAGE_THEME.line.
 */
export default function ScanLine({ tone = 'via-cyan-300', duration = 3, className = '' }) {
  return (
    <motion.div
      aria-hidden="true"
      className={`pointer-events-none absolute inset-x-0 top-0 h-px bg-gradient-to-r from-transparent ${tone} to-transparent ${className}`}
      style={{ backgroundSize: '50% 100%' }}
      animate={{ backgroundPositionX: ['0%', '200%'] }}
      transition={{ duration, repeat: Infinity, ease: 'linear' }}
    />
  )
}

/**
 * A section heading with the same sweeping line above it, for use where there
 * is no panel to hang the line on -- "How Path Memory works" and friends.
 */
export function SectionRule({ tone = 'via-cyan-300', duration = 3.4, className = '' }) {
  return (
    <div className={`relative h-px w-full overflow-hidden bg-white/[0.06] ${className}`} aria-hidden="true">
      <motion.div
        className={`absolute inset-y-0 left-0 w-full bg-gradient-to-r from-transparent ${tone} to-transparent`}
        style={{ backgroundSize: '40% 100%' }}
        animate={{ backgroundPositionX: ['-10%', '210%'] }}
        transition={{ duration, repeat: Infinity, ease: 'linear' }}
      />
    </div>
  )
}
