import { motion } from 'framer-motion'

/**
 * The animated backdrop every page sits on.
 *
 * Previously each page hand-rolled two or three static radial gradients, which
 * is why several of them ended up the same colour and why Path Memory lost its
 * amber wash entirely. This takes the page's accent from PAGE_THEME and builds
 * the whole backdrop from it: drifting colour fields, a slow conic sweep, and
 * the grid.
 *
 * Everything here is decoration and is marked aria-hidden. It represents no
 * measurement -- the rule on this project is that anything that looks live must
 * either be real data or be obviously ornamental, and a blurred colour field
 * behind the page is the latter.
 *
 * `variant="rich"` adds the extra layers used on the landing page: side rails
 * that occupy the outer gutters (which are otherwise dead space on a wide
 * screen) and a pair of slow orbiting motes.
 */
export default function AmbientBackdrop({ theme, variant = 'default' }) {
  const [a, b, c] = theme.orbs
  const rich = variant === 'rich'
  // Gold and lime carry less perceived luminance than violet or cyan at the
  // same alpha, so those themes ask for a little more.
  const k = theme.boost || 1
  const al = (base) => (base * k).toFixed(3)

  return (
    <div className="pointer-events-none absolute inset-0 -z-10 overflow-hidden" aria-hidden="true">
      <div className="absolute inset-0 bg-[#060912]" />

      {/* Drifting colour fields. Different periods so they never resynchronise. */}
      <motion.div
        className="absolute left-1/2 top-[-18%] h-[720px] w-[1100px] -translate-x-1/2 rounded-full"
        style={{ background: `radial-gradient(ellipse at center, rgba(${a},${al(0.20)}), transparent 65%)` }}
        animate={{ scale: [1, 1.08, 1], opacity: [0.88, 1, 0.88] }}
        transition={{ duration: 14, repeat: Infinity, ease: 'easeInOut' }}
      />
      <motion.div
        className="absolute -left-40 top-1/4 h-[560px] w-[560px] rounded-full"
        style={{ background: `radial-gradient(circle, rgba(${b},${al(0.17)}), transparent 65%)` }}
        animate={{ x: [0, 60, 0], y: [0, -40, 0] }}
        transition={{ duration: 22, repeat: Infinity, ease: 'easeInOut' }}
      />
      <motion.div
        className="absolute -right-32 top-1/2 h-[520px] w-[520px] rounded-full"
        style={{ background: `radial-gradient(circle, rgba(${c},${al(0.13)}), transparent 65%)` }}
        animate={{ x: [0, -50, 0], y: [0, 50, 0] }}
        transition={{ duration: 26, repeat: Infinity, ease: 'easeInOut' }}
      />

      {/* A very slow conic sweep -- the thing that makes the page feel awake
          without ever drawing the eye away from the content. */}
      <motion.div
        className="absolute left-1/2 top-[-52%] h-[1200px] w-[1200px] -translate-x-1/2 rounded-full opacity-[0.22]"
        style={{
          background: `conic-gradient(from 0deg, transparent 0%, transparent 72%, ${theme.sweep} 88%, transparent 100%)`,
          maskImage: 'radial-gradient(closest-side, transparent 55%, black 78%, transparent 100%)',
          WebkitMaskImage: 'radial-gradient(closest-side, transparent 55%, black 78%, transparent 100%)',
        }}
        animate={{ rotate: 360 }}
        transition={{ duration: rich ? 34 : 52, repeat: Infinity, ease: 'linear' }}
      />

      {/* Grid */}
      <div
        className="absolute inset-0 opacity-[0.35]
                   [background-image:linear-gradient(to_right,rgba(255,255,255,0.028)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.028)_1px,transparent_1px)]
                   [background-size:64px_64px]
                   [mask-image:radial-gradient(ellipse_at_50%_0%,black,transparent_72%)]"
      />

      {rich && <SideRails theme={theme} />}
    </div>
  )
}

/**
 * Vertical rails pinned to the outer gutters.
 *
 * On a wide screen the hero is a centred max-w-7xl column, which leaves a wide
 * band of flat background down each side -- most visible to the left of the
 * headline, where there is no hero visual to balance it. These fill that band
 * with something that belongs to the page rather than padding it out with more
 * text: a faint vertical line with a lit segment travelling down it, and a
 * couple of slow motes.
 */
function SideRails({ theme }) {
  return (
    <>
      {[
        { side: 'left-[3.2%]', delay: 0, dur: 9 },
        { side: 'left-[7.5%]', delay: 2.6, dur: 12 },
        { side: 'right-[3.2%]', delay: 1.3, dur: 10.5 },
        { side: 'right-[7.5%]', delay: 3.9, dur: 13.5 },
      ].map((r) => (
        <div key={r.side} className={`absolute ${r.side} top-0 hidden h-full w-px overflow-hidden bg-white/[0.045] xl:block`}>
          <motion.div
            className="absolute inset-x-0 h-32 rounded-full"
            style={{ background: `linear-gradient(to bottom, transparent, ${theme.sweep}, transparent)` }}
            animate={{ top: ['-15%', '110%'] }}
            transition={{ duration: r.dur, repeat: Infinity, ease: 'linear', delay: r.delay }}
          />
        </div>
      ))}

      {[
        { cls: 'left-[5.4%] top-[28%]', dur: 17, dist: 90 },
        { cls: 'right-[5.4%] top-[62%]', dur: 21, dist: -70 },
      ].map((m) => (
        <motion.span
          key={m.cls}
          className={`absolute ${m.cls} hidden h-1.5 w-1.5 rounded-full xl:block`}
          style={{ background: theme.sweep, boxShadow: `0 0 12px 3px ${theme.sweep}` }}
          animate={{ y: [0, m.dist, 0], opacity: [0.25, 0.9, 0.25] }}
          transition={{ duration: m.dur, repeat: Infinity, ease: 'easeInOut' }}
        />
      ))}
    </>
  )
}
