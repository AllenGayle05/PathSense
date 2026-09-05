import { useEffect, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'

/**
 * Leaflet map of remembered hazards.
 *
 * Every marker is a real row from the Path Memory database. There is no sample
 * data and no placeholder layer: with an empty memory the map shows an empty
 * map, which is the honest rendering of an empty memory.
 *
 * Two things are drawn per hazard rather than one. The marker is the estimated
 * position; the faint circle around it is the positional uncertainty of that
 * estimate, taken from the stored covariance. Drawing only the marker would
 * imply a survey-grade fix that monocular localisation through a phone camera
 * does not provide, and the uncertainty is exactly what the association
 * machinery reasons about, so it belongs on screen.
 *
 * Colour encodes status, and size encodes severity, so the map answers "what
 * is still believed" and "what would hurt" without a legend lookup.
 */

const STATUS_STYLE = {
  active: { color: '#f43f5e', fill: '#f43f5e', label: 'Active' },
  aging: { color: '#f59e0b', fill: '#f59e0b', label: 'Aging' },
  provisional: { color: '#38bdf8', fill: '#38bdf8', label: 'Provisional' },
  expired: { color: '#64748b', fill: '#64748b', label: 'Expired' },
}

function styleFor(hazard) {
  return STATUS_STYLE[hazard.status] || STATUS_STYLE.provisional
}

function radiusFor(hazard) {
  const severity = Number(hazard.severity || 0)
  return 6 + severity * 8
}

function popupHtml(h) {
  const esc = (v) =>
    String(v ?? '—').replace(/[&<>"']/g, (c) =>
      ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
  return `
    <div style="min-width:220px;font-family:system-ui,sans-serif">
      <div style="font-weight:700;font-size:14px;margin-bottom:2px">${esc(h.label)}</div>
      <div style="font-size:11px;color:#64748b;margin-bottom:8px">
        ${esc(h.status)} · ${esc(h.persistence)} · ±${esc(h.position_uncertainty_m)} m
      </div>
      <table style="font-size:12px;width:100%;border-collapse:collapse">
        <tr><td style="color:#64748b;padding:1px 0">Confidence</td><td style="text-align:right;font-weight:600">${esc(h.confidence_pct)}%</td></tr>
        <tr><td style="color:#64748b;padding:1px 0">Severity</td><td style="text-align:right;font-weight:600">${esc(h.severity_band)} (${esc(h.severity)})</td></tr>
        <tr><td style="color:#64748b;padding:1px 0">Observations</td><td style="text-align:right;font-weight:600">${esc(h.observations)}</td></tr>
        <tr><td style="color:#64748b;padding:1px 0">Visits</td><td style="text-align:right;font-weight:600">${esc(h.visits)}</td></tr>
        <tr><td style="color:#64748b;padding:1px 0">Misses</td><td style="text-align:right;font-weight:600">${esc(h.misses)}</td></tr>
        <tr><td style="color:#64748b;padding:1px 0">First seen</td><td style="text-align:right">${esc(h.first_seen_iso)}</td></tr>
        <tr><td style="color:#64748b;padding:1px 0">Last seen</td><td style="text-align:right">${esc(h.last_seen_iso)}</td></tr>
      </table>
    </div>`
}

export default function HazardMap({
  hazards = [],
  userPosition = null,
  selectedId = null,
  onSelect = () => {},
  height = 460,
}) {
  const containerRef = useRef(null)
  const mapRef = useRef(null)
  const layerRef = useRef(null)
  const userLayerRef = useRef(null)
  const markersRef = useRef({})
  const fittedRef = useRef(false)

  // Create the map once.
  useEffect(() => {
    if (mapRef.current || !containerRef.current) return undefined

    const map = L.map(containerRef.current, {
      zoomControl: true,
      attributionControl: true,
      // Default view is a whole-world view. It is replaced as soon as there is
      // either a hazard or a fix; until then, showing the world is more honest
      // than centring on an arbitrary city.
      center: [20, 0],
      zoom: 2,
    })

    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
      maxZoom: 19,
      attribution: '&copy; OpenStreetMap contributors',
    }).addTo(map)

    layerRef.current = L.layerGroup().addTo(map)
    userLayerRef.current = L.layerGroup().addTo(map)
    mapRef.current = map

    // Leaflet mis-measures its container when it is created inside a element
    // that is still laying out. One deferred invalidate avoids a grey map.
    setTimeout(() => map.invalidateSize(), 120)

    return () => {
      map.remove()
      mapRef.current = null
    }
  }, [])

  // Redraw hazard markers whenever the data changes.
  useEffect(() => {
    const map = mapRef.current
    const layer = layerRef.current
    if (!map || !layer) return

    layer.clearLayers()
    markersRef.current = {}

    hazards.forEach((h) => {
      if (typeof h.lat !== 'number' || typeof h.lon !== 'number') return
      const s = styleFor(h)

      // Positional uncertainty, drawn first so markers sit on top.
      const uncertainty = Number(h.position_uncertainty_m || 0)
      if (uncertainty > 0) {
        L.circle([h.lat, h.lon], {
          radius: uncertainty,
          color: s.color,
          weight: 1,
          opacity: 0.25,
          fillColor: s.fill,
          fillOpacity: 0.06,
          interactive: false,
        }).addTo(layer)
      }

      const marker = L.circleMarker([h.lat, h.lon], {
        radius: radiusFor(h),
        color: s.color,
        weight: h.id === selectedId ? 4 : 2,
        opacity: h.status === 'expired' ? 0.5 : 1,
        fillColor: s.fill,
        fillOpacity: h.status === 'expired' ? 0.15 : 0.55,
      })
      marker.bindPopup(popupHtml(h))
      marker.on('click', () => onSelect(h.id))
      marker.addTo(layer)
      markersRef.current[h.id] = marker
    })

    // Fit to the data once, then leave the viewport under user control.
    if (!fittedRef.current && hazards.length > 0) {
      const bounds = L.latLngBounds(
        hazards
          .filter((h) => typeof h.lat === 'number')
          .map((h) => [h.lat, h.lon])
      )
      if (bounds.isValid()) {
        map.fitBounds(bounds, { padding: [40, 40], maxZoom: 18 })
        fittedRef.current = true
      }
    }
  }, [hazards, selectedId, onSelect])

  // The current fix, with its own accuracy circle.
  useEffect(() => {
    const map = mapRef.current
    const layer = userLayerRef.current
    if (!map || !layer) return

    layer.clearLayers()
    if (!userPosition) return

    const { lat, lon, accuracy, heading } = userPosition
    if (typeof lat !== 'number' || typeof lon !== 'number') return

    if (accuracy) {
      L.circle([lat, lon], {
        radius: accuracy,
        color: '#22d3ee',
        weight: 1,
        opacity: 0.4,
        fillColor: '#22d3ee',
        fillOpacity: 0.08,
        interactive: false,
      }).addTo(layer)
    }

    L.circleMarker([lat, lon], {
      radius: 7,
      color: '#ffffff',
      weight: 2,
      fillColor: '#22d3ee',
      fillOpacity: 1,
    })
      .bindTooltip('You are here')
      .addTo(layer)

    // A short line showing the direction of travel, drawn only when a heading
    // is actually known. An arbitrary default would be a lie about direction.
    if (heading !== null && heading !== undefined) {
      const R = 6371008.8
      const d = 25
      const theta = (heading * Math.PI) / 180
      const dLat = ((d * Math.cos(theta)) / R) * (180 / Math.PI)
      const dLon =
        ((d * Math.sin(theta)) / (R * Math.cos((lat * Math.PI) / 180))) *
        (180 / Math.PI)
      L.polyline(
        [
          [lat, lon],
          [lat + dLat, lon + dLon],
        ],
        { color: '#22d3ee', weight: 3, opacity: 0.8 }
      ).addTo(layer)
    }

    if (!fittedRef.current) {
      map.setView([lat, lon], 17)
      fittedRef.current = true
    }
  }, [userPosition])

  // Centre on a hazard selected from the list.
  useEffect(() => {
    const map = mapRef.current
    if (!map || !selectedId) return
    const marker = markersRef.current[selectedId]
    if (marker) {
      map.setView(marker.getLatLng(), Math.max(map.getZoom(), 17))
      marker.openPopup()
    }
  }, [selectedId])

  return (
    <div className="relative">
      <div
        ref={containerRef}
        style={{ height, borderRadius: '0.75rem' }}
        className="w-full overflow-hidden border border-cyan-400/20 bg-slate-900"
      />
      <div className="absolute bottom-3 left-3 z-[400] flex flex-wrap gap-2 rounded-lg bg-slate-900/85 px-3 py-2 text-[11px] backdrop-blur">
        {Object.entries(STATUS_STYLE).map(([key, s]) => (
          <span key={key} className="flex items-center gap-1.5 text-slate-300">
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: s.fill }}
            />
            {s.label}
          </span>
        ))}
        <span className="text-slate-500">· ring = position uncertainty</span>
      </div>
    </div>
  )
}
