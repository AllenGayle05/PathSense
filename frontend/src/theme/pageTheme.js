/**
 * One accent identity per page.
 *
 * Every page previously reached for the same cyan/blue, so Upload Video, Live
 * Webcam and System Status read as the same screen with different words on it.
 * Each route now owns a distinct hue, and the ambient backdrop, the sweeping
 * accent line and the section headers all read from the same entry here, so a
 * page cannot drift half-recoloured.
 *
 * Hues are deliberately spread around the wheel:
 *   rose 350°  ·  gold 48°  ·  lime 90°  ·  emerald 155°  ·  cyan 190°  ·  violet 270°
 */
export const PAGE_THEME = {
  home: {
    name: 'home',
    grad: 'from-cyan-400 to-violet-500',
    line: 'via-cyan-300',
    dot: 'bg-cyan-400',
    text: 'text-cyan-300',
    ring: 'border-cyan-400/25',
    orbs: ['56,189,248', '168,85,247', '16,185,129'],
    sweep: 'rgba(56,189,248,0.55)',
  },
  upload: {
    name: 'upload',
    grad: 'from-rose-400 to-orange-400',
    line: 'via-rose-300',
    dot: 'bg-rose-400',
    text: 'text-rose-300',
    ring: 'border-rose-400/25',
    orbs: ['244,63,94', '251,146,60', '236,72,153'],
    sweep: 'rgba(244,63,94,0.5)',
  },
  webcam: {
    name: 'webcam',
    grad: 'from-cyan-400 to-blue-500',
    line: 'via-cyan-300',
    dot: 'bg-cyan-400',
    text: 'text-cyan-300',
    ring: 'border-cyan-400/25',
    orbs: ['34,211,238', '59,130,246', '14,165,233'],
    sweep: 'rgba(34,211,238,0.5)',
  },
  insights: {
    name: 'insights',
    grad: 'from-violet-400 to-fuchsia-500',
    line: 'via-violet-300',
    dot: 'bg-violet-400',
    text: 'text-violet-300',
    ring: 'border-violet-400/25',
    orbs: ['168,85,247', '232,121,249', '99,102,241'],
    sweep: 'rgba(168,85,247,0.5)',
  },
  memory: {
    name: 'memory',
    grad: 'from-amber-300 to-yellow-500',
    line: 'via-amber-300',
    dot: 'bg-amber-400',
    text: 'text-amber-300',
    ring: 'border-amber-400/25',
    orbs: ['251,191,36', '234,179,8', '249,115,22'],
    sweep: 'rgba(251,191,36,0.55)',
    boost: 1.45,
  },
  civic: {
    name: 'civic',
    grad: 'from-emerald-400 to-teal-500',
    line: 'via-emerald-400',
    dot: 'bg-emerald-400',
    text: 'text-emerald-300',
    ring: 'border-emerald-400/25',
    orbs: ['16,185,129', '45,212,191', '52,211,153'],
    sweep: 'rgba(16,185,129,0.5)',
  },
  status: {
    name: 'status',
    grad: 'from-lime-300 to-teal-400',
    line: 'via-lime-300',
    dot: 'bg-lime-400',
    text: 'text-lime-300',
    ring: 'border-lime-400/25',
    // Steel wash, lime instruments. A full lime/green backdrop sat too close
    // to Civic Connect's emerald; desaturating the wash while keeping the lime
    // accents separates the two and suits a status page -- it reads as an
    // instrument panel rather than another coloured marketing page.
    orbs: ['148,163,184', '163,230,53', '100,116,139'],
    sweep: 'rgba(203,213,225,0.34)',
    boost: 1.15,
  },
}

export default PAGE_THEME
