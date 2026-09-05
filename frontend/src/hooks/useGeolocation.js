import { useCallback, useEffect, useRef, useState } from 'react'

/**
 * Live position, heading and speed from the browser Geolocation API.
 *
 * Three things here are not just plumbing.
 *
 * **Heading is derived when the device will not supply it.** Most desktop
 * browsers and many phones report `coords.heading` as null unless the device is
 * moving and has a compass. Rather than give up on direction -- which would
 * disable the corridor test that makes warnings context-aware -- the hook
 * computes a bearing from consecutive fixes, but only across a displacement
 * large enough to be real. Below that threshold the displacement is inside GPS
 * noise and the bearing would be arbitrary.
 *
 * **Heading is dropped when it goes stale.** A person who stops walking is not
 * still facing the direction they last walked. Reporting a stale heading would
 * produce confidently wrong left/right guidance, so it is discarded and the
 * backend falls back to undirected warnings.
 *
 * **Failure is a supported state, not an error.** Permission denied, no
 * hardware, insecure origin: each resolves to `available: false` with a
 * readable reason, and the rest of PathSense carries on without location.
 */

const MIN_DISPLACEMENT_M = 3.0
const HEADING_MAX_AGE_MS = 12000
const EARTH_RADIUS_M = 6371008.8

function haversine(lat1, lon1, lat2, lon2) {
  const toRad = (d) => (d * Math.PI) / 180
  const p1 = toRad(lat1)
  const p2 = toRad(lat2)
  const dp = p2 - p1
  const dl = toRad(lon2 - lon1)
  const a =
    Math.sin(dp / 2) ** 2 + Math.cos(p1) * Math.cos(p2) * Math.sin(dl / 2) ** 2
  return 2 * EARTH_RADIUS_M * Math.asin(Math.min(1, Math.sqrt(a)))
}

function bearing(lat1, lon1, lat2, lon2) {
  const toRad = (d) => (d * Math.PI) / 180
  const p1 = toRad(lat1)
  const p2 = toRad(lat2)
  const dl = toRad(lon2 - lon1)
  const y = Math.sin(dl) * Math.cos(p2)
  const x = Math.cos(p1) * Math.sin(p2) - Math.sin(p1) * Math.cos(p2) * Math.cos(dl)
  return (((Math.atan2(y, x) * 180) / Math.PI) + 360) % 360
}

export default function useGeolocation({ enabled = false, highAccuracy = true } = {}) {
  const [position, setPosition] = useState(null)
  const [error, setError] = useState('')
  const [permission, setPermission] = useState('unknown')
  const watchIdRef = useRef(null)
  const lastFixRef = useRef(null)
  const headingRef = useRef({ value: null, ts: 0, source: null })

  const clear = useCallback(() => {
    if (watchIdRef.current !== null && navigator.geolocation) {
      navigator.geolocation.clearWatch(watchIdRef.current)
    }
    watchIdRef.current = null
    lastFixRef.current = null
    headingRef.current = { value: null, ts: 0, source: null }
  }, [])

  useEffect(() => {
    if (!enabled) {
      clear()
      setPosition(null)
      setError('')
      return undefined
    }

    if (!('geolocation' in navigator)) {
      setError('This browser does not provide location services.')
      setPermission('unavailable')
      return undefined
    }

    // Geolocation requires a secure context. Saying so plainly beats a silent
    // permission failure the user cannot diagnose.
    if (!window.isSecureContext && window.location.hostname !== 'localhost') {
      setError('Location needs HTTPS (or localhost). Path Memory will stay read-only.')
      setPermission('insecure-context')
      return undefined
    }

    const onSuccess = (pos) => {
      const { latitude, longitude, accuracy, heading, speed } = pos.coords
      const now = Date.now()
      setPermission('granted')
      setError('')

      let nextHeading = null
      let headingSource = null

      if (heading !== null && heading !== undefined && !Number.isNaN(heading)) {
        nextHeading = heading
        headingSource = 'device'
      } else {
        const prev = lastFixRef.current
        if (prev) {
          const d = haversine(prev.lat, prev.lon, latitude, longitude)
          if (d >= MIN_DISPLACEMENT_M) {
            nextHeading = bearing(prev.lat, prev.lon, latitude, longitude)
            headingSource = 'derived'
          }
        }
      }

      if (nextHeading !== null) {
        headingRef.current = { value: nextHeading, ts: now, source: headingSource }
      } else if (now - headingRef.current.ts > HEADING_MAX_AGE_MS) {
        headingRef.current = { value: null, ts: 0, source: null }
      }

      let derivedSpeed = speed
      const prev = lastFixRef.current
      if ((derivedSpeed === null || derivedSpeed === undefined || Number.isNaN(derivedSpeed)) && prev) {
        const dt = (now - prev.ts) / 1000
        if (dt > 0 && dt < 30) {
          derivedSpeed = haversine(prev.lat, prev.lon, latitude, longitude) / dt
        }
      }

      lastFixRef.current = { lat: latitude, lon: longitude, ts: now }

      setPosition({
        lat: latitude,
        lon: longitude,
        accuracy: accuracy ?? null,
        heading: headingRef.current.value,
        headingSource: headingRef.current.source,
        speed:
          derivedSpeed !== null && derivedSpeed !== undefined && !Number.isNaN(derivedSpeed)
            ? derivedSpeed
            : null,
        timestamp: now,
      })
    }

    const onError = (err) => {
      if (err.code === 1) {
        setPermission('denied')
        setError('Location permission denied. Detection and guidance still work.')
      } else if (err.code === 2) {
        setPermission('unavailable')
        setError('Position unavailable. Detection and guidance still work.')
      } else {
        setPermission('timeout')
        setError('Location timed out. Detection and guidance still work.')
      }
    }

    watchIdRef.current = navigator.geolocation.watchPosition(onSuccess, onError, {
      enableHighAccuracy: highAccuracy,
      maximumAge: 2000,
      timeout: 15000,
    })

    return clear
  }, [enabled, highAccuracy, clear])

  return {
    position,
    error,
    permission,
    available: Boolean(position),
  }
}
