/**
 * Client for the Path Memory API (/api/memory/*).
 *
 * Every call returns plain data or throws. No component is expected to know
 * the wire format, and no call here mutates anything the rest of PathSense
 * depends on.
 */

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: options.body ? { 'Content-Type': 'application/json' } : undefined,
    ...options,
  })
  if (!response.ok) {
    let detail = ''
    try {
      const body = await response.json()
      detail = body?.error || body?.detail || ''
    } catch (e) {
      detail = await response.text().catch(() => '')
    }
    throw new Error(detail || `Request failed (${response.status})`)
  }
  return response.json()
}

function qs(params) {
  const search = new URLSearchParams()
  Object.entries(params || {}).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    search.append(key, String(value))
  })
  const s = search.toString()
  return s ? `?${s}` : ''
}

/** Remembered hazards, filtered or near a fix. */
export const fetchHazards = (params) =>
  request(`/api/memory/hazards${qs(params)}`)

/** One hazard with its full observation history and belief timeline. */
export const fetchHazardDetail = (id, history = 50) =>
  request(`/api/memory/hazards/${encodeURIComponent(id)}${qs({ history })}`)

/** Aggregate statistics, computed from the database on every call. */
export const fetchMemoryStats = () => request('/api/memory/stats')

/** Lifecycle feed: recent observations joined to their hazard record.
 *  This is what makes the memory mechanism legible -- NEW vs MATCHED,
 *  the status the record now holds, and whether it may be anticipated. */
export const fetchMemoryEvents = (limit = 40) =>
  request(`/api/memory/events?limit=${encodeURIComponent(limit)}`)

/** The hazard taxonomy, so the UI does not hard-code type names. */
export const fetchTaxonomy = () => request('/api/memory/taxonomy')

/** Every tunable parameter of the algorithms, for the methods panel. */
export const fetchMemoryConfig = () => request('/api/memory/config')

/** Which remembered hazards are relevant to a position and heading. */
export const queryRelevant = (payload) =>
  request('/api/memory/query', { method: 'POST', body: JSON.stringify(payload) })

/** User states the hazard is still present. */
export const confirmHazard = (id) =>
  request(`/api/memory/hazards/${encodeURIComponent(id)}/confirm`, { method: 'POST' })

/** User states the hazard is gone; recorded as strong negative evidence. */
export const dismissHazard = (id) =>
  request(`/api/memory/hazards/${encodeURIComponent(id)}/dismiss`, { method: 'POST' })

/** Permanently delete a hazard and its history. */
export const deleteHazard = (id) =>
  request(`/api/memory/hazards/${encodeURIComponent(id)}`, { method: 'DELETE' })

/** Close a walking session, committing tracks still in flight. */
export const endSession = (sessionId, payload = {}) =>
  request(`/api/memory/session/${encodeURIComponent(sessionId)}/end`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })

/** Run decay, consolidation and optional garbage collection. */
export const runMaintenance = (params) =>
  request(`/api/memory/maintenance${qs(params)}`, { method: 'POST' })

/** URL for the CSV/JSON export, used by Civic Connect and the export button. */
export const exportUrl = (params) =>
  `${API_BASE_URL}/api/memory/export${qs(params)}`

/**
 * What recorded proof material exists on disk, plus the headline facts read
 * out of the evidence file. Asked before offering a "watch the proof" control
 * so the UI never links to a video that is not there.
 */
export const fetchProofInfo = () => request('/api/demo/proof')

/** Absolute URL for a path the backend serves (e.g. the proof video). */
export const mediaUrl = (path) => `${API_BASE_URL}${path}`

export { API_BASE_URL }
