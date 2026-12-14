import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import useGeolocation from '../hooks/useGeolocation'
import { endSession } from '../api/memoryApi'
import AmbientBackdrop from '../components/AmbientBackdrop'
import AccentLine, { SectionRule } from '../components/ScanLine'
import { PAGE_THEME } from '../theme/pageTheme'

const T = PAGE_THEME.webcam

export default function LiveWebcam() {
  const videoRef = useRef(null)
  const captureCanvasRef = useRef(null)
  const overlayCanvasRef = useRef(null)
  const streamRef = useRef(null)
  const intervalRef = useRef(null)
  const inFlightRef = useRef(false)
  // Bumped every time a frame is sent, and stamped on that request's own
  // closure. When the response comes back, only the request carrying the
  // *current* value is allowed to draw or speak. Without this, a request that
  // happens to take longer than the ones after it -- a GC pause, a slow
  // encode, or simply the camera being stopped while it was in flight -- lands
  // late and repaints a box, or speaks a sentence, for a scene that is no
  // longer on screen. That is the frozen "Person" box seen behind the
  // "Camera preview is inactive" message, and part of what read as a pothole
  // box lingering after the camera had already moved on.
  const requestSeqRef = useRef(0)
  const cameraReadyRef = useRef(false)
  const cameraReadyTimerRef = useRef(null)
  const isFirstFrameRef = useRef(true)
  const lastSpokenRef = useRef('')
  const pathClearSpokenRef = useRef(false)
  // How many consecutive frames have reported "path clear". "Path clear" is
  // only spoken once this reaches CLEAR_STREAK_TO_SPEAK -- see the constant
  // below for why: announcing it on the very first clear frame meant it was
  // usually still mid-word when the next frame (a moment later, once the
  // camera actually settled on something) interrupted it with a different
  // announcement, which is what read as "coming really fast... not
  // understandable". A real hazard is never held back this way -- only the
  // all-clear message, which is the one it is safe to delay briefly.
  const clearStreakRef = useRef(0)
  const sessionStartTimeRef = useRef(null)
  const frameCountRef = useRef(0)
  const potholeCountRef = useRef(0)
  // Output encoding and scheduler. 'sentence' + 'fixed' is the configuration the
  // paper measures as deployed; the other options are the mechanisms it proposes.
  // See backend/utils/encodings.py and backend/utils/governor.py.
  const earconCacheRef = useRef({})
  const [isCameraOn, setIsCameraOn] = useState(false)
  const [error, setError] = useState('')
  const [backendState, setBackendState] = useState('idle')
  const [guidance, setGuidance] = useState('Path clear')
  const [detections, setDetections] = useState([])
  const [outputEncoding, setOutputEncoding] = useState('sentence')
  const [useGovernor, setUseGovernor] = useState(false)
  const outputEncodingRef = useRef('sentence')
  const useGovernorRef = useRef(false)

  // ---- Path Memory ----------------------------------------------------
  // All of this is opt-in and additive. With `memoryEnabled` false the frame
  // request carries exactly the fields it carried before Path Memory existed,
  // and the backend takes the identical code path.
  const [isFrontCamera, setIsFrontCamera] = useState(true)
  const [cameraInfo, setCameraInfo] = useState('')
  // Aspect ratio of the actual camera stream, used to size the preview box.
  //
  // This is not cosmetic. The preview used to be a fixed 16:9 panel with the
  // video set to `object-cover`, while the overlay canvas -- which carries the
  // detection boxes -- was stretched edge to edge over that same panel. A 4:3
  // stream (which is what this page asks the camera for) is therefore cropped
  // top and bottom by `cover` while the overlay is not, so the two use
  // different mappings from image pixels to screen pixels and every box is
  // drawn at the wrong height and the wrong vertical position. On a 1280x960
  // stream the overlay's vertical scale is 0.75 of the video's, which is why a
  // box could enclose the person's head and a band of wall instead of the
  // person. Sizing the panel to the stream makes the two mappings identical by
  // construction, so a box lands exactly where the detector put it.
  const [videoAspect, setVideoAspect] = useState(4 / 3)
  const [guidanceDetail, setGuidanceDetail] = useState(null)
  const isFrontCameraRef = useRef(true)
  // Path Memory's own verification panel links here as /webcam?memory=1
  // rather than duplicating a camera of its own -- see MemoryVerification.jsx
  // for why. This only changes the default of a checkbox already on this
  // page; nothing about the page itself changes.
  const [searchParams] = useSearchParams()
  const [memoryEnabled, setMemoryEnabled] = useState(searchParams.get('memory') === '1')
  // Two independent detection models, each with its own toggle.
  const [potholeModel, setPotholeModel] = useState(true)
  const [objectModel, setObjectModel] = useState(true)
  const potholeModelRef = useRef(true)
  const objectModelRef = useRef(true)
  const [memoryState, setMemoryState] = useState(null)
  const [lastMemoryWarning, setLastMemoryWarning] = useState(null)
  // The channel that produced the most recent spoken warning. Shown as a
  // badge so a demo audience can see, at a glance, whether the system is
  // reacting to what the camera sees now or recalling an earlier walk.
  const [warningSource, setWarningSource] = useState(null)
  const memoryEnabledRef = useRef(false)
  const positionRef = useRef(null)
  const sessionIdRef = useRef(null)
  const memorySpokenRef = useRef({ text: '', ts: 0 })

  const { position, error: geoError, permission: geoPermission } =
    useGeolocation({ enabled: memoryEnabled })

  const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000'

  useEffect(() => { memoryEnabledRef.current = memoryEnabled }, [memoryEnabled])
  useEffect(() => { positionRef.current = position }, [position])
  useEffect(() => { potholeModelRef.current = potholeModel }, [potholeModel])
  useEffect(() => { objectModelRef.current = objectModel }, [objectModel])

  useEffect(() => {
    outputEncodingRef.current = outputEncoding
  }, [outputEncoding])

  useEffect(() => {
    useGovernorRef.current = useGovernor
  }, [useGovernor])

  // Consecutive "path clear" frames required before it is actually spoken.
  // At the live loop's own cadence (~150-300ms per frame) this is well under
  // a second, so it does not read as a delay -- it exists only to stop the
  // announcement from starting on a frame that turns out, one poll later, to
  // already be stale.
  const CLEAR_STREAK_TO_SPEAK = 3

  // Single-word form of each command. Same instruction, one lexical item.
  const WORD_FORM = {
    'move left': 'Left',
    'move right': 'Right',
    'pothole ahead': 'Stop',
    'pothole detected': 'Hazard',
    'path clear': 'Clear',
  }

  // Non-speech earcon served by the backend. Measured at 167 ms against 1631 ms
  // for the rendered sentence, which is the whole point of offering it.
  const playEarcon = (command) => {
    try {
      const key = String(command || '').toLowerCase()
      let audio = earconCacheRef.current[key]
      if (!audio) {
        audio = new Audio(`${API_BASE_URL}/earcon/${encodeURIComponent(key.replace(/ /g, '_'))}`)
        audio.preload = 'auto'
        earconCacheRef.current[key] = audio
      }
      audio.currentTime = 0
      const played = audio.play()
      if (played && typeof played.catch === 'function') {
        played.catch((err) => console.warn('[LiveWebcam] earcon blocked:', err))
      }
    } catch (earconError) {
      console.error('[LiveWebcam] earcon playback failed:', earconError)
    }
  }

  const speakGuidance = (text) => {
    try {
      if (!window.speechSynthesis) return

      // Clear any pending/partial utterances before attempting new speech.
      window.speechSynthesis.cancel()

      if (!text || text.trim() === '') return

      const utterance = new SpeechSynthesisUtterance(text)
      utterance.rate = 1
      utterance.pitch = 1
      window.speechSynthesis.speak(utterance)
      console.log('Speaking:', text)
    } catch (speechError) {
      console.error('[LiveWebcam] speech synthesis failed:', speechError)
    }
  }

  // Display form of the legacy command. Left/right are NOT flipped here any
  // more: the backend knows whether the preview is mirrored (it is told on
  // every frame) and returns the command already correct for what the user is
  // looking at. Flipping again here would reverse it back.
  const normalizeGuidance = (rawGuidance) => {
    const normalized = String(rawGuidance || 'path clear').toLowerCase()
    if (normalized === 'move left') return 'Move left'
    if (normalized === 'move right') return 'Move right'
    if (normalized === 'pothole ahead') return 'Hazard ahead'
    if (normalized === 'pothole detected') return 'Hazard detected'
    return 'Path clear'
  }

  // Deliver one decision in whichever encoding is selected.
  //
  //   sentence  the class-aware sentence from the backend, e.g.
  //             "Dog detected on the left. Move right."
  //   word      one lexical item for the same instruction
  //   earcon    a non-speech tone carrying the same instruction
  //
  // The earcon and single-word alphabets are keyed on the five legacy
  // commands, which is why the legacy command is still carried alongside the
  // sentence rather than replaced by it.
  const emitGuidance = (legacyCommand, richText) => {
    const key = String(legacyCommand || '').toLowerCase()
    const encoding = outputEncodingRef.current
    if (encoding === 'earcon') {
      playEarcon(key)
    } else if (encoding === 'word') {
      speakGuidance(WORD_FORM[key] || richText || legacyCommand)
    } else {
      speakGuidance(richText || legacyCommand)
    }
  }

  // `serverAdmits` is the governor decision returned by /detect. The governor
  // is keyed on the *meaning* of the decision (action + hazard type + side),
  // so it re-announces when a dog replaces a pothole in the same place but
  // stays quiet while nothing has changed.
  const maybeSpeakGuidance = (legacyCommand, richText, serverAdmits) => {
    if (!cameraReadyRef.current) return
    if (!legacyCommand) return

    if (useGovernorRef.current) {
      if (serverAdmits) {
        emitGuidance(legacyCommand, richText)
        lastSpokenRef.current = richText || legacyCommand
      }
      return
    }

    // Edge-triggered fallback when the governor is off. Deduplication is on
    // the sentence, so a change of hazard class or of side is re-announced
    // while an unchanged situation is not repeated every frame.
    const spokenKey = richText || legacyCommand
    const isPathClear = String(legacyCommand).toLowerCase() === 'path clear'

    if (!isPathClear) {
      clearStreakRef.current = 0
      if (spokenKey !== lastSpokenRef.current) {
        emitGuidance(legacyCommand, richText)
        lastSpokenRef.current = spokenKey
        pathClearSpokenRef.current = false
      }
      return
    }

    // "Path clear" is not spoken on the first clear frame. It used to be, and
    // that utterance was routinely still mid-word when the very next poll --
    // 150-300ms later, once the camera had actually settled on whatever the
    // user was aiming at -- reported something else and cut it off via the
    // cancel() in speakGuidance. Waiting for a short run of clear frames means
    // the announcement is only started once the scene has actually held still
    // long enough to be worth announcing, so it plays out in full.
    clearStreakRef.current += 1
    if (clearStreakRef.current >= CLEAR_STREAK_TO_SPEAK && !pathClearSpokenRef.current) {
      emitGuidance('path clear', 'Path clear')
      lastSpokenRef.current = 'Path clear'
      pathClearSpokenRef.current = true
    }
  }

  // A memory warning is spoken only when the backend has admitted it, which it
  // does only when the live guidance rule has nothing to say. Sight outranks
  // memory: a hazard in view is evidence, a hazard in memory is a prior. The
  // opportunity memory exploits is precisely the silence in between, which is
  // when the audio channel is free and an utterance can finish before it is
  // needed. See the arbitration block in backend/app.py.
  const speakMemoryWarning = (warning) => {
    if (!warning || !warning.text) return
    if (!cameraReadyRef.current) return

    // Client-side duplicate guard. The backend already enforces a per-hazard
    // cooldown and a minimum gap between memory alerts; this only protects
    // against the same payload arriving twice on overlapping requests.
    const now = Date.now()
    const prev = memorySpokenRef.current
    if (prev.text === warning.text && now - prev.ts < 4000) return
    memorySpokenRef.current = { text: warning.text, ts: now }

    // Memory warnings are always spoken as words, never as an earcon: the
    // earcon alphabet encodes the five live guidance commands only, and there
    // is no learned tone that means "known pothole ahead".
    speakGuidance(warning.text)
    setLastMemoryWarning({ ...warning, spokenAt: now })
  }

  const drawDetections = (incomingDetections) => {
    const video = videoRef.current
    const overlay = overlayCanvasRef.current
    if (!video || !overlay) return

    const sourceWidth = video.videoWidth || 640
    const sourceHeight = video.videoHeight || 480
    // The canvas backing store is the camera's own pixel grid and the element
    // is stretched over the whole preview box by CSS. Because the box is given
    // the stream's aspect ratio and the video is `object-contain`, the video
    // content fills exactly that box too -- so canvas pixel (x, y) and video
    // pixel (x, y) are the same point on screen, with no offset or scale to
    // correct for. Setting an explicit element size here would reintroduce the
    // mismatch it used to have, so it is deliberately not set.
    overlay.width = sourceWidth
    overlay.height = sourceHeight

    const ctx = overlay.getContext('2d')
    ctx.setTransform(1, 0, 0, 1, 0, 0)
    ctx.clearRect(0, 0, overlay.width, overlay.height)

    if (!Array.isArray(incomingDetections) || incomingDetections.length === 0) {
      return
    }

    // Colour by hazard family so a person and a pothole are distinguishable at
    // a glance. Boxes being held through a detection gap are drawn dashed, so
    // the overlay never implies the detector fired on a frame where it did not.
    const COLOURS = {
      pothole: '#ef4444',
      person: '#38bdf8',
      animal: '#f59e0b',
      vehicle: '#a855f7',
      heavy_vehicle: '#a855f7',
      cycle: '#22d3ee',
      barrier: '#fb7185',
      pole: '#94a3b8',
      street_furniture: '#94a3b8',
      vegetation: '#4ade80',
      debris: '#fbbf24',
    }

    ctx.lineWidth = 4
    ctx.font = 'bold 16px Arial'

    incomingDetections.forEach((det) => {
      const box = det?.box
      if (!Array.isArray(box) || box.length !== 4) return
      const [x1, y1, x2, y2] = box

      // The capture canvas is unmirrored, so detection coordinates are in
      // unmirrored image space. The preview is only flipped for a front
      // camera, so the overlay is only flipped in that case too.
      const flip = isFrontCameraRef.current
      const dx1 = flip ? sourceWidth - x2 : x1
      const dx2 = flip ? sourceWidth - x1 : x2
      const w = dx2 - dx1
      const h = y2 - y1

      const confidence = Number(det?.confidence || 0)
      const rawLabel = String(det?.label || 'pothole')
      const prettyLabel = rawLabel.charAt(0).toUpperCase() + rawLabel.slice(1)
      const labelText = `${prettyLabel} ${confidence.toFixed(2)}`
      const colour = COLOURS[det?.hazard_type] || COLOURS.pothole

      ctx.strokeStyle = colour
      ctx.setLineDash(det?.coasting ? [8, 6] : [])
      ctx.strokeRect(dx1, y1, w, h)
      ctx.setLineDash([])

      // Keep label fully visible even when box is near canvas edges.
      const paddingX = 6
      const labelHeight = 20
      const textWidth = ctx.measureText(labelText).width
      const labelWidth = Math.ceil(textWidth + paddingX * 2)
      const labelX = Math.max(0, Math.min(dx1, sourceWidth - labelWidth))
      const labelY = Math.max(0, y1 - labelHeight)

      ctx.fillStyle = colour
      ctx.fillRect(labelX, labelY, labelWidth, labelHeight)

      ctx.fillStyle = '#ffffff'
      ctx.fillText(labelText, labelX + paddingX, labelY + 15)
    })
  }

  const processFrame = async () => {
    const video = videoRef.current
    const canvas = captureCanvasRef.current

    if (!video || !canvas || !streamRef.current) {
      return
    }

    if (video.readyState < 2) {
      return
    }

    if (inFlightRef.current) {
      return
    }

    // Claim this frame. A response is only allowed to reach the screen or the
    // speaker if it is still the most recent one requested by the time it
    // comes back -- see requestSeqRef above.
    const mySeq = ++requestSeqRef.current

    try {
      inFlightRef.current = true
      setBackendState('processing')

      canvas.width = video.videoWidth || 640
      canvas.height = video.videoHeight || 480

      const ctx = canvas.getContext('2d')
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height)

      const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.85))
      if (!blob) {
        throw new Error('Failed to create frame blob')
      }

      const formData = new FormData()
      formData.append('file', blob, 'webcam-frame.jpg')

      // The session id is always sent. It is what lets the backend keep one
      // tracker per client, which is what makes the boxes and the spoken
      // guidance temporally stable. It is a random per-run id and identifies
      // nobody.
      if (sessionIdRef.current) {
        formData.append('session_id', sessionIdRef.current)
      }
      formData.append('mirrored', isFrontCameraRef.current ? 'true' : 'false')

      // Path Memory fields are appended only when the feature is on.
      if (memoryEnabledRef.current) {
        formData.append('memory', 'true')
        const fix = positionRef.current
        if (fix) {
          formData.append('lat', String(fix.lat))
          formData.append('lon', String(fix.lon))
          if (fix.accuracy != null) formData.append('gps_accuracy', String(fix.accuracy))
          if (fix.heading != null) formData.append('heading', String(fix.heading))
          if (fix.speed != null) formData.append('speed', String(fix.speed))
        }
      }
      // Each model is selected explicitly and independently. best.pt is the
      // only source of pothole boxes; yolo11n.pt is the only source of the
      // general classes.
      formData.append('detect_potholes', potholeModelRef.current ? 'true' : 'false')
      formData.append('detect_objects', objectModelRef.current ? 'true' : 'false')

      console.log('[LiveWebcam] Sending frame to backend /detect')
      const response = await fetch(`${API_BASE_URL}/detect`, {
        method: 'POST',
        body: formData,
      })
      console.log('[LiveWebcam] Backend /detect status:', response.status)

      if (!response.ok) {
        const errText = await response.text()
        throw new Error(`Backend detect failed (${response.status}): ${errText}`)
      }

      const data = await response.json()
      console.log('[LiveWebcam] /detect response:', data)

      // Stale or out-of-order arrival: either the camera was stopped while
      // this request was in flight, or a frame sent after this one already
      // landed and drew first. Either way, this response describes a scene
      // that is no longer the current one, so it must not draw a box, change
      // the guidance text, or speak -- doing so is exactly the frozen box
      // reported after disabling the camera.
      if (!streamRef.current || mySeq !== requestSeqRef.current) {
        return
      }

      // The backend is the single source of truth for what is on screen.
      //
      // This page used to keep a second hold of its own on top of the server's:
      // when a frame came back with nothing, it re-drew the previous
      // detections for up to 900 ms *or* seven consecutive misses. At the
      // current frame time that is well over a second of frozen boxes drawn at
      // stale coordinates, and it is what made the system appear to label a
      // hand or an arm as a pothole -- move the pothole out of view, put your
      // hand there, and the old box was still being painted on top of it.
      //
      // The server already applies proper hysteresis in
      // backend/utils/stabiliser.py, where the held box is carried by a Kalman
      // filter and therefore follows the object instead of freezing. Holding
      // again here duplicated that badly, so the client now draws exactly what
      // the server reports.
      const displayDetections = Array.isArray(data?.detections) ? data.detections : []
      const displayGuidance = normalizeGuidance(data?.guidance)

      drawDetections(displayDetections)
      setDetections(displayDetections)
      setGuidance(displayGuidance)
      frameCountRef.current += 1
      potholeCountRef.current += displayDetections.length

      if (isFirstFrameRef.current) {
        isFirstFrameRef.current = false
        setBackendState('active')
        return
      }

      // The class-aware sentence comes from the backend guidance engine. It is
      // what identifies the actual hazard ("Dog detected on the left. Move
      // right."), while `guidance` stays inside the legacy command alphabet
      // that the earcons and the governor are keyed on.
      const detail = data?.guidance_detail || null
      setGuidanceDetail(detail)
      const richText = detail?.speech_text || data?.speak_text || displayGuidance
      maybeSpeakGuidance(data?.guidance, richText, Boolean(data?.speak))

      // Path Memory is read after the live guidance decision, never before it.
      if (data?.path_memory) {
        setMemoryState(data.path_memory)
        if (data.memory_speak && data.memory_speak_text) {
          speakMemoryWarning(data.memory_warning || { text: data.memory_speak_text })
        }
      }

      // Which channel produced the warning the user just heard. Read from the
      // response rather than inferred, because the arbitration happens on the
      // server and reconstructing it here would be a second, divergent copy of
      // the rule. VISION = seen right now. MEMORY = learned on an earlier walk.
      if (data?.speak) {
        setWarningSource({ source: 'vision', text: richText, at: Date.now() })
      } else if (data?.memory_speak) {
        setWarningSource({
          source: 'memory',
          text: data.memory_speak_text,
          hazard: data.memory_warning || null,
          at: Date.now(),
        })
      }

      setBackendState('active')
    } catch (apiError) {
      console.error('[LiveWebcam] processFrame failed:', apiError)
      setBackendState('error')
      setError('Backend processing failed. Check backend logs and API URL.')
    } finally {
      inFlightRef.current = false
    }
  }

  const startCamera = async () => {
    try {
      setError('')
      setBackendState('idle')
      setGuidance('Path clear')
      setDetections([])
      cameraReadyRef.current = false
      if (cameraReadyTimerRef.current) {
        clearTimeout(cameraReadyTimerRef.current)
        cameraReadyTimerRef.current = null
      }
      isFirstFrameRef.current = true
      lastSpokenRef.current = ''
      pathClearSpokenRef.current = false
      clearStreakRef.current = 0
      sessionStartTimeRef.current = Date.now()
      frameCountRef.current = 0
      potholeCountRef.current = 0

      // A walking session is scoped to one camera run. The id is random and
      // carries no identity: it exists so the backend can keep one tracker and
      // one alert ledger per walk, and it is discarded when the walk ends. It
      // is created unconditionally, because detection stabilisation needs it
      // whether or not Path Memory is on.
      // A repeated-traversal experiment needs each walk to carry a stable,
      // human-chosen label so the passes can be told apart afterwards -- the
      // traversal log is written to <session_id>.jsonl. `?pass=pass1` supplies
      // that. Without it the id stays a random per-walk UUID, which is the
      // right default for ordinary use.
      const passLabel = (searchParams.get('pass') || '').trim()
      sessionIdRef.current =
        passLabel ||
        (window.crypto?.randomUUID?.() ||
          `s-${Date.now()}-${Math.random().toString(36).slice(2)}`)
      memorySpokenRef.current = { text: '', ts: 0 }
      setMemoryState(null)
      setLastMemoryWarning(null)

      // Ask for the rear camera in 4:3.
      //
      // The aspect ratio matters more than the pixel count, and not for the
      // reason one would guess. Requesting 16:9 makes many webcams switch to a
      // *wider* field of view — measured on this hardware, the 640x480 view
      // occupies only 75 % of the 1280x720 view — so the same object in front
      // of the camera covers a smaller fraction of the frame, and it is that
      // fraction, not the resolution, that decides whether the detector
      // resolves it. 4:3 keeps the tighter field of view the detector is tuned
      // for. The backend centre-crops anything wider anyway, so this is a
      // preference rather than a requirement.
      //
      // Every constraint is `ideal`, so a laptop with only a front camera and
      // one fixed mode still works.
      let stream
      try {
        stream = await navigator.mediaDevices.getUserMedia({
          video: {
            facingMode: { ideal: 'environment' },
            aspectRatio: { ideal: 4 / 3 },
            width: { ideal: 1280 },
            height: { ideal: 960 },
          },
          audio: false,
        })
      } catch (constraintError) {
        console.warn('[LiveWebcam] preferred constraints rejected, falling back:', constraintError)
        stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false })
      }

      // Whether the preview is mirrored depends on which camera we actually
      // got. A front/laptop camera is shown mirrored (that is what users
      // expect of a selfie view), and in that case image-left is the user's
      // right -- so the server has to be told, or every left/right instruction
      // is reversed.
      try {
        const track = stream.getVideoTracks()[0]
        const settings = track?.getSettings?.() || {}
        const facing = settings.facingMode
        const isFront = facing ? facing === 'user' : true
        setIsFrontCamera(isFront)
        isFrontCameraRef.current = isFront
        setCameraInfo(
          `${settings.width || '?'}x${settings.height || '?'}` +
            (facing ? ` · ${facing}` : ' · unknown facing')
        )
      } catch (e) {
        setIsFrontCamera(true)
        isFrontCameraRef.current = true
      }
      streamRef.current = stream

      if (videoRef.current) {
        videoRef.current.srcObject = stream
        await videoRef.current.play()
      }

      setIsCameraOn(true)

      // Delay speech until camera stream/frame loop settles.
      cameraReadyTimerRef.current = setTimeout(() => {
        cameraReadyRef.current = true
      }, 800)

      if (intervalRef.current) {
        clearInterval(intervalRef.current)
      }
      intervalRef.current = setInterval(processFrame, 110)
      processFrame()
    } catch (err) {
      console.error('[LiveWebcam] startCamera failed:', err)
      setIsCameraOn(false)
      if (err && err.name === 'NotAllowedError') {
        setError('Camera permission denied. Please allow access and try again.')
      } else {
        setError('Unable to access the camera.')
      }
    }
  }

  const stopCamera = () => {
    // Invalidate any request already in flight so a late response cannot
    // draw or speak even if the camera is restarted before it arrives.
    requestSeqRef.current += 1

    // Close the walking session first. Tracks still in flight when the camera
    // stops are usually the most recently seen hazards, and without this flush
    // they would never age out of the tracker and never reach memory.
    const sid = sessionIdRef.current
    if (sid && memoryEnabledRef.current) {
      const video = videoRef.current
      endSession(sid, {
        frame_width: video?.videoWidth || 640,
        frame_height: video?.videoHeight || 480,
        source: 'live',
      })
        .then((r) => console.log('[LiveWebcam] Path Memory session closed:', r))
        .catch((e) => console.warn('[LiveWebcam] session close failed:', e))
    }
    sessionIdRef.current = null

    cameraReadyRef.current = false
    isFirstFrameRef.current = true
    if (cameraReadyTimerRef.current) {
      clearTimeout(cameraReadyTimerRef.current)
      cameraReadyTimerRef.current = null
    }

    if (intervalRef.current) {
      clearInterval(intervalRef.current)
      intervalRef.current = null
    }

    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop())
      streamRef.current = null
    }

    if (videoRef.current) {
      videoRef.current.srcObject = null
    }

    if (overlayCanvasRef.current) {
      const ctx = overlayCanvasRef.current.getContext('2d')
      ctx.clearRect(0, 0, overlayCanvasRef.current.width, overlayCanvasRef.current.height)
    }

    setIsCameraOn(false)
    setBackendState('idle')
    setGuidance('Path clear')
    setDetections([])

    // Save session stats to localStorage
    if (sessionStartTimeRef.current && (frameCountRef.current > 0 || potholeCountRef.current > 0)) {
      try {
        const duration = Math.round((Date.now() - sessionStartTimeRef.current) / 1000)
        const sessionData = {
          potholes_detected: potholeCountRef.current,
          frames_processed: frameCountRef.current,
          detection_rate: frameCountRef.current > 0 ? Math.round((potholeCountRef.current / frameCountRef.current) * 100) : 0,
          session_duration: duration,
          timestamp: new Date().toISOString(),
          mode: 'live',
        }
        const existing = JSON.parse(localStorage.getItem('sessionStats')) || []
        existing.push(sessionData)
        localStorage.setItem('sessionStats', JSON.stringify(existing))
        console.log('[LiveWebcam] Session stats saved:', sessionData)
      } catch (err) {
        console.error('[LiveWebcam] Failed to save session stats:', err)
      }
    }
  }

  useEffect(() => {
    return () => {
      stopCamera()
      try {
        window.speechSynthesis.cancel()
      } catch (e) {
        console.error('[LiveWebcam] cleanup speech cancel failed:', e)
      }
    }
  }, [])

  return (
    <div className="relative min-h-screen overflow-hidden text-white">
      <AmbientBackdrop theme={T} />

      <div className="mx-auto max-w-4xl px-6 pb-24 pt-28">
        <div className="mx-auto mb-10 max-w-2xl text-center">
          <div className="mb-5 inline-flex items-center gap-2 rounded-full border border-cyan-400/25 bg-cyan-500/10 px-3.5 py-1.5">
            <span className="relative flex h-1.5 w-1.5">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyan-400 opacity-75" />
              <span className="relative inline-flex h-1.5 w-1.5 rounded-full bg-cyan-400" />
            </span>
            <span className="text-[11px] font-semibold uppercase tracking-[0.14em] text-cyan-200">
              Real-time detection
            </span>
          </div>
          <h1 className="mb-4 text-4xl font-bold tracking-tight text-white sm:text-5xl">Live Webcam</h1>
          <p className="text-gray-400">Enable your camera to preview the live feed and hear guidance as it's found.</p>
        </div>

        <div className="mb-4 flex items-center justify-center gap-3">
          <span
            className={`px-3 py-1 rounded-full text-sm font-semibold ${
              isCameraOn ? 'bg-emerald-500/20 text-emerald-300' : 'bg-slate-500/20 text-slate-300'
            }`}
          >
            {isCameraOn ? 'Camera ON' : 'Camera OFF'}
          </span>
          <span
            className={`px-3 py-1 rounded-full text-sm font-semibold ${
              backendState === 'active'
                ? 'bg-cyan-500/20 text-cyan-300'
                : backendState === 'processing'
                ? 'bg-blue-500/20 text-blue-300'
                : backendState === 'error'
                ? 'bg-red-500/20 text-red-300'
                : 'bg-slate-500/20 text-slate-300'
            }`}
          >
            {backendState === 'active'
              ? 'Backend processing active'
              : backendState === 'processing'
              ? 'Sending frames to backend'
              : backendState === 'error'
              ? 'Backend processing error'
              : 'Backend idle'}
          </span>
        </div>

        <div className="relative mb-5 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3 text-center">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-cyan-400 to-blue-500 opacity-60" />
          <AccentLine tone={T.line} duration={3.4} />
          <p className="text-lg font-semibold text-cyan-100">
            {guidanceDetail?.speech_text || guidance}
          </p>

          {warningSource && (
            <div className="mt-2 flex items-center justify-center gap-2">
              <span
                className={
                  'rounded-full border px-2.5 py-0.5 text-[11px] font-bold uppercase tracking-wider ' +
                  (warningSource.source === 'memory'
                    ? 'border-violet-400/40 bg-violet-500/15 text-violet-200'
                    : 'border-cyan-400/40 bg-cyan-500/15 text-cyan-200')
                }
              >
                {warningSource.source === 'memory' ? 'MEMORY' : 'VISION'}
              </span>
              <span className="text-[11px] text-gray-400">
                {warningSource.source === 'memory'
                  ? 'known from an earlier traversal'
                  : 'seen by the camera now'}
                {warningSource.source === 'memory' &&
                  warningSource.hazard?.distance_m != null &&
                  ` · ${Math.round(warningSource.hazard.distance_m)} m ahead`}
              </span>
            </div>
          )}
          <div className="mt-1 flex flex-wrap items-center justify-center gap-x-3 gap-y-1 text-xs text-cyan-300/90">
            <span>Detections: {detections.length}</span>
            {guidanceDetail?.hazard && (
              <>
                <span>
                  Top hazard: <span className="font-semibold text-cyan-200">
                    {guidanceDetail.hazard.spoken_name}
                  </span>{' '}
                  {(guidanceDetail.hazard.confidence * 100).toFixed(0)}%
                </span>
                <span>
                  Zone: <span className="font-semibold">{guidanceDetail.zone}</span>
                </span>
                <span>
                  Severity: {guidanceDetail.hazard.severity}
                </span>
              </>
            )}
            {guidanceDetail && guidanceDetail.corridor_coverage > 0 && (
              <span>Corridor blocked: {(guidanceDetail.corridor_coverage * 100).toFixed(0)}%</span>
            )}
            {cameraInfo && <span className="text-cyan-400/70">{cameraInfo}</span>}
          </div>

          {/* One row per box actually on screen, attributed to the model that
              produced it. This is the merged output: two models in, one list
              out, and no box can be listed under the wrong model because the
              attribution is carried from the detector rather than inferred
              from the class. */}
          {detections.length > 0 && (
            <div className="mt-2 flex flex-wrap items-center justify-center gap-1.5">
              {detections.map((d, i) => (
                <span
                  key={d.track_id != null ? `t${d.track_id}` : `d${i}`}
                  className={`rounded-full border px-2 py-0.5 text-[11px] ${
                    d.hazard_type === 'pothole' || !d.hazard_type
                      ? 'border-rose-400/30 bg-rose-500/10 text-rose-200'
                      : 'border-sky-400/30 bg-sky-500/10 text-sky-200'
                  }`}
                >
                  {String(d.label || 'hazard')} {Number(d.confidence || 0).toFixed(2)}
                  {d.model && <span className="text-gray-500"> · {d.model}</span>}
                </span>
              ))}
            </div>
          )}
        </div>

        {/* Output encoding and scheduler. 'Sentence' + governor off is the
            configuration measured as deployed; the others are the mechanisms
            evaluated in the paper. Switching these changes only how a decision is
            delivered, never what the guidance rule decided. */}
        <div className="relative mb-5 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-cyan-400 to-blue-500 opacity-60" />
          <AccentLine tone={T.line} duration={3.4} />
          <div className="flex flex-wrap items-center justify-center gap-3">
            <label className="text-xs text-cyan-200">
              Output:{' '}
              <select
                value={outputEncoding}
                onChange={(e) => setOutputEncoding(e.target.value)}
                className="rounded bg-slate-800 px-2 py-1 text-cyan-100 border border-cyan-400/30"
              >
                <option value="sentence">Sentence (~1631 ms)</option>
                <option value="word">Single word (~1302 ms)</option>
                <option value="earcon">Earcon (~167 ms)</option>
              </select>
            </label>
            <label className="text-xs text-cyan-200 flex items-center gap-2">
              <input
                type="checkbox"
                checked={useGovernor}
                onChange={(e) => setUseGovernor(e.target.checked)}
              />
              Adaptive speech governor
            </label>
          </div>
        </div>

        {/* Path Memory. Off by default: with the toggle off this page behaves
            exactly as it did before Path Memory existed, and no location is
            requested. */}
        {/* Detection models.
            Both run by default and their output is merged into one stream of
            detections feeding one guidance system, which is what a walking
            user needs: nobody should have to choose between "potholes" and
            "people" before crossing a road. The two switches remain because
            they are the only way to attribute a box to a model when
            diagnosing it, but they are presented as a testing control, not as
            a decision the user is expected to make. */}
        <div className="relative mb-3 flex flex-wrap items-center justify-between gap-2 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-2.5">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-cyan-400 to-blue-500 opacity-60" />
          <AccentLine tone={T.line} duration={3.4} />
          <span className="text-xs font-semibold uppercase tracking-wide text-cyan-200">
            Detection
          </span>
          <span
            className={`rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
              potholeModel && objectModel
                ? 'bg-emerald-500/20 text-emerald-300'
                : potholeModel || objectModel
                ? 'bg-amber-500/20 text-amber-200'
                : 'bg-red-500/20 text-red-300'
            }`}
          >
            {potholeModel && objectModel
              ? 'Unified detection · best.pt + YOLO11'
              : potholeModel
              ? 'Potholes only · best.pt'
              : objectModel
              ? 'General obstacles only · YOLO11'
              : 'Detection disabled'}
          </span>
          <span className="text-[11px] text-gray-500">
            Both models run together and are merged into one output. The
            switches below are for testing.
          </span>
        </div>

        <div className="mb-5 grid gap-3 sm:grid-cols-2">
          {[
            {
              on: potholeModel,
              set: setPotholeModel,
              title: 'Pothole Detection',
              file: 'best.pt',
              blurb: 'trained pothole model',
              accent: 'rose',
            },
            {
              on: objectModel,
              set: setObjectModel,
              title: 'General Obstacles',
              file: 'yolo11n.pt',
              blurb: 'people, animals, vehicles',
              accent: 'sky',
            },
          ].map((mdl) => {
            const active = mdl.on
            const tone =
              mdl.accent === 'rose'
                ? active
                  ? 'border-rose-400/40 bg-rose-500/10'
                  : 'border-white/10 bg-white/[0.02]'
                : active
                ? 'border-sky-400/40 bg-sky-500/10'
                : 'border-white/10 bg-white/[0.02]'
            const dot =
              mdl.accent === 'rose'
                ? active ? 'bg-rose-400' : 'bg-gray-600'
                : active ? 'bg-sky-400' : 'bg-gray-600'
            return (
              <label
                key={mdl.title}
                className={`flex cursor-pointer items-start gap-3 rounded-xl border px-4 py-3 transition ${tone}`}
              >
                <input
                  type="checkbox"
                  className="mt-0.5 h-4 w-4 shrink-0 accent-cyan-400"
                  checked={mdl.on}
                  onChange={(e) => mdl.set(e.target.checked)}
                />
                <span className="min-w-0">
                  <span className="flex items-center gap-2">
                    <span className={`h-1.5 w-1.5 rounded-full ${dot}`} />
                    <span className={`text-sm font-semibold ${active ? 'text-gray-100' : 'text-gray-400'}`}>
                      {mdl.title}
                    </span>
                  </span>
                  <span className="mt-0.5 block text-[11px] text-gray-500">
                    <code className={active ? 'text-cyan-300' : 'text-gray-500'}>{mdl.file}</code>
                    {' • '}{mdl.blurb}
                  </span>
                </span>
              </label>
            )
          })}
        </div>

        {!potholeModel && !objectModel && (
          <div className="mb-5 rounded-lg border border-amber-400/30 bg-amber-500/10 px-4 py-2.5 text-center text-xs text-amber-200">
            Both detection models are off — no hazards will be detected.
          </div>
        )}

        <div className="relative mb-5 overflow-hidden rounded-2xl border border-white/[0.07] bg-white/[0.025] px-4 py-3">
          <div className="absolute inset-x-0 top-0 h-px bg-gradient-to-r from-violet-400 to-fuchsia-500 opacity-60" />
          <AccentLine tone={T.line} duration={3.4} />
          <div className="flex flex-wrap items-center justify-center gap-4">
            <label className="text-xs text-violet-200 flex items-center gap-2">
              <input
                type="checkbox"
                checked={memoryEnabled}
                onChange={(e) => setMemoryEnabled(e.target.checked)}
              />
              Path Memory (uses location)
            </label>
            {memoryEnabled && (
              <span
                className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                  position
                    ? 'bg-emerald-500/20 text-emerald-300'
                    : 'bg-amber-500/20 text-amber-300'
                }`}
              >
                {position
                  ? `GPS ±${Math.round(position.accuracy || 0)} m${
                      position.heading != null
                        ? ` · ${Math.round(position.heading)}°`
                        : ' · no heading'
                    }`
                  : `GPS ${geoPermission}`}
              </span>
            )}
          </div>

          {memoryEnabled && geoError && (
            <p className="mt-2 text-center text-[11px] text-amber-300/90">{geoError}</p>
          )}

          {memoryEnabled && memoryState && (
            <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-2 text-center">
              <div className="rounded bg-slate-900/50 px-2 py-1.5">
                <p className="text-[10px] uppercase tracking-wide text-gray-500">Nearby</p>
                <p className="text-sm font-semibold text-violet-300">{memoryState.nearby ?? 0}</p>
              </div>
              <div className="rounded bg-slate-900/50 px-2 py-1.5">
                <p className="text-[10px] uppercase tracking-wide text-gray-500">On your path</p>
                <p className="text-sm font-semibold text-cyan-300">
                  {(memoryState.relevant || []).length}
                </p>
              </div>
              <div className="rounded bg-slate-900/50 px-2 py-1.5">
                <p className="text-[10px] uppercase tracking-wide text-gray-500">Remembered</p>
                <p className="text-sm font-semibold text-emerald-300">
                  {memoryState.hazards_created ?? 0} new / {memoryState.hazards_matched ?? 0} matched
                </p>
              </div>
              <div className="rounded bg-slate-900/50 px-2 py-1.5">
                <p className="text-[10px] uppercase tracking-wide text-gray-500">Tracks</p>
                <p className="text-sm font-semibold text-amber-300">
                  {memoryState.active_tracks ?? 0}
                </p>
              </div>
            </div>
          )}

          {memoryEnabled && !memoryState?.memory_active && memoryState?.reason && (
            <p className="mt-2 text-center text-[11px] text-gray-500">
              Memory idle: {memoryState.reason === 'no_gps_fix'
                ? 'waiting for a location fix — detection and guidance are unaffected'
                : memoryState.reason}
            </p>
          )}

          {/* A fix can exist and still be too coarse to write against -- the
              usual case indoors, where accuracy is tens of metres. Without
              this the panel just shows "0 new / 0 matched" and looks broken
              rather than deliberately refusing to record a bad position. */}
          {memoryEnabled && memoryState?.write_blocked_reason && (
            <p className="mt-2 text-center text-[11px] text-amber-300/90">
              {String(memoryState.write_blocked_reason).startsWith('gps_accuracy')
                ? `Not recording to memory: the location fix is too coarse to place a hazard${
                    memoryState.accuracy_ceiling_m != null
                      ? ` (needs ≤ ${Math.round(memoryState.accuracy_ceiling_m)} m)`
                      : ''
                  }. Reading remembered hazards still works.`
                : `Not recording to memory: ${memoryState.write_blocked_reason}`}
            </p>
          )}

          {lastMemoryWarning && (
            <div className="mt-3 rounded-lg border border-violet-400/30 bg-violet-500/10 px-3 py-2 text-center">
              <p className="text-sm font-semibold text-violet-200">
                &ldquo;{lastMemoryWarning.text}&rdquo;
              </p>
              <p className="text-[11px] text-violet-300/80 mt-0.5">
                from memory
                {lastMemoryWarning.distance_m != null && ` · ${lastMemoryWarning.distance_m} m away`}
                {lastMemoryWarning.tte_s != null && ` · ${lastMemoryWarning.tte_s}s ahead`}
                {lastMemoryWarning.p_exists != null &&
                  ` · ${Math.round(lastMemoryWarning.p_exists * 100)}% confident`}
              </p>
            </div>
          )}

          {memoryEnabled && (memoryState?.relevant || []).length > 0 && (
            <ul className="mt-3 space-y-1">
              {memoryState.relevant.slice(0, 3).map((r) => (
                <li
                  key={r.id}
                  className="flex items-center justify-between rounded bg-slate-900/40 px-3 py-1.5 text-[11px]"
                >
                  <span className="text-gray-300">{r.label}</span>
                  <span className="text-gray-500">
                    {r.along_m != null ? `${r.along_m} m ahead` : `${r.distance_m} m`}
                    {r.cross_m != null && ` · ${Math.abs(r.cross_m)} m ${r.cross_m > 0 ? 'right' : 'left'}`}
                    {r.tte_s != null && ` · ${r.tte_s}s`}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {error && (
          <div className="mb-6 rounded-lg border border-red-400/30 bg-red-500/10 px-4 py-3 text-red-200 text-center">
            {error}
          </div>
        )}

        <div className="rounded-2xl border border-cyan-400/20 bg-black/40 p-4 shadow-[0_0_40px_rgba(8,145,178,0.18)]">
          <div
            className="relative overflow-hidden rounded-xl bg-black flex items-center justify-center"
            style={{ aspectRatio: String(videoAspect) }}
          >
            <video
              ref={videoRef}
              autoPlay
              playsInline
              muted
              onLoadedMetadata={(e) => {
                const v = e.currentTarget
                if (v.videoWidth && v.videoHeight) {
                  setVideoAspect(v.videoWidth / v.videoHeight)
                }
              }}
              className="h-full w-full object-contain"
              style={{ transform: isFrontCamera ? 'scaleX(-1)' : 'none' }}
            />
            <canvas
              ref={overlayCanvasRef}
              className="absolute inset-0 w-full h-full pointer-events-none"
            />
            {!isCameraOn && (
              <div className="absolute inset-0 flex items-center justify-center text-center px-6">
                <div>
                  <p className="text-lg font-semibold text-cyan-300 mb-2">Camera preview is inactive</p>
                  <p className="text-sm text-gray-400">Start the camera to show the live feed here.</p>
                </div>
              </div>
            )}
          </div>
        </div>
        <canvas ref={captureCanvasRef} className="hidden" />

        <div className="mt-6 flex gap-4">
          {!isCameraOn ? (
            <button
              onClick={startCamera}
              className="flex-1 rounded-xl bg-gradient-to-r from-blue-500 to-cyan-400 px-6 py-3 font-semibold text-white shadow-lg transition hover:scale-[1.01]"
            >
              Enable Camera
            </button>
          ) : (
            <button
              onClick={stopCamera}
              className="flex-1 rounded-xl bg-gradient-to-r from-slate-700 to-slate-900 px-6 py-3 font-semibold text-white shadow-lg transition hover:scale-[1.01]"
            >
              Disable Camera
            </button>
          )}
        </div>

        <div className="mt-10 grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5">
            <h2 className="text-lg font-semibold mb-2">How It Works</h2>
            <p className="text-sm text-gray-300">Frames are captured and sent to backend /detect once per second for pothole guidance.</p>
          </div>
          <div className="rounded-2xl border border-white/[0.07] bg-white/[0.025] p-5">
            <h2 className="text-lg font-semibold mb-2">Tip</h2>
            <p className="text-sm text-gray-300">If your browser blocks the camera, allow permission and try again.</p>
          </div>
        </div>
      </div>
    </div>
  )
}
