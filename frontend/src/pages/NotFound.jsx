import { Link } from 'react-router-dom'

/**
 * Shown for any unmatched route.
 *
 * The layout deliberately mirrors the other pages -- full-height dark ground,
 * `pt-28` to clear the fixed 4rem navbar -- so an unknown address looks like a
 * page of this application rather than a rendering failure.
 */
export default function NotFound() {
  return (
    <div className="relative min-h-screen overflow-hidden">
      <div className="absolute inset-0 -z-10 bg-[#060912]" />
      <div className="pointer-events-none absolute inset-0 -z-10">
        <div className="absolute left-1/2 top-[-16%] h-[560px] w-[900px] -translate-x-1/2 rounded-full bg-[radial-gradient(ellipse_at_center,rgba(56,189,248,0.10),transparent_65%)]" />
      </div>

      <div className="mx-auto max-w-3xl px-6 pb-24 pt-28">
        <p className="text-sm font-medium uppercase tracking-[0.2em] text-sky-300/80">
          404
        </p>
        <h1 className="mt-3 text-3xl font-semibold text-white sm:text-4xl">
          That page isn&apos;t part of PathSense
        </h1>
        <p className="mt-4 text-white/60">
          The address you followed doesn&apos;t match any route in this build.
          Everything the system offers is reachable from the navigation bar
          above.
        </p>

        <div className="mt-8 flex flex-wrap gap-3">
          <Link
            to="/"
            className="rounded-lg bg-sky-500/90 px-5 py-2.5 font-medium text-white transition hover:bg-sky-400"
          >
            Back to Home
          </Link>
          <Link
            to="/path-memory"
            className="rounded-lg border border-white/10 bg-white/[0.03] px-5 py-2.5 font-medium text-white/80 transition hover:bg-white/[0.07]"
          >
            Path Memory
          </Link>
        </div>
      </div>
    </div>
  )
}
