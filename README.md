# PathSense

An AI assistive navigation system that helps blind and visually impaired people
walk more safely: a phone camera detects road hazards, and spoken guidance tells
the user what to do about them.

## Features

- **Pothole detection** from uploaded video and from the live camera
- **Directional guidance** — move left / move right / stop
- **Road analysis**, graphs and safety summaries
- **Civic Connect** — hazard reports for authorities
- **Path Memory** — persistent spatial memory of hazards, so the system can warn
  about a hazard *before the camera can see it*. See
  [PATH_MEMORY.md](PATH_MEMORY.md).

## Project Structure

```
PathSense/
├─ backend/
│  ├─ app.py                 FastAPI app: /detect, /detect-video, /status, …
│  ├─ requirements.txt
│  ├─ models/
│  │  ├─ best.pt             fine-tuned YOLOv8n pothole specialist (nc=1)
│  │  └─ yolo11n.pt          YOLO11n COCO weights, for the wider taxonomy
│  ├─ utils/
│  │  ├─ audio.py            TTS helpers
│  │  ├─ decision.py         guidance decision helpers
│  │  ├─ detector.py         dual-model detection stack
│  │  ├─ encodings.py        sentence / word / earcon output encodings
│  │  ├─ governor.py         adaptive speech-rate governor
│  │  ├─ urgency.py          proximity-weighted hazard selection
│  │  └─ video.py            uploaded-video processing
│  ├─ pathmemory/            Path Memory (see PATH_MEMORY.md)
│  │  ├─ geo.py              geodesy + geohash spatial index
│  │  ├─ taxonomy.py         hazard types; static vs recurrent
│  │  ├─ localise.py         box + GPS fix → position with covariance
│  │  ├─ tracker.py          SORT tracker; frames → tracks
│  │  ├─ alignment.py        pass-level GNSS bias removal
│  │  ├─ association.py      cross-visit hazard re-identification
│  │  ├─ evidence.py         log-odds belief, decay, negative evidence
│  │  ├─ relevance.py        corridor geometry, time to encounter
│  │  ├─ store.py            SQLite persistence + consolidation
│  │  ├─ session.py          per-walk state (in memory only)
│  │  ├─ service.py          the pipeline
│  │  └─ api.py              routes under /api/memory
│  ├─ eval/                  evaluation + acceptance tests
│  ├─ data/                  path_memory.db (created on first run)
│  └─ uploads/
│
├─ frontend/
│  ├─ src/
│  │  ├─ pages/              Home, UploadVideo, LiveWebcam, VisionInsights,
│  │  │                      PathMemory, CivicConnect, Status
│  │  ├─ components/         Navbar, HazardMap, …
│  │  ├─ hooks/              useGeolocation
│  │  └─ api/                statusApi, memoryApi
│  └─ (React + Vite + Tailwind)
│
├─ paper/                    IEEE submission materials
├─ PATH_MEMORY.md            Path Memory design, algorithms and results
└─ README.md
```

## Getting Started

### Backend

Install dependencies once:

```powershell
cd C:\DOW\PathSense
& .venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
```

Then start the server with the single entry point, which works from **any**
directory:

```powershell
python run.py --reload
```

Options: `--host` (default `127.0.0.1`), `--port` (default `8000`), `--reload`.

`python backend/app.py` and, from inside `backend/`, `python app.py` are
equivalent -- they hand off to the same launcher.

**About the bare `uvicorn` commands.** `uvicorn app:app` and
`uvicorn backend.app:app` both work, but only from the matching directory,
because a module name is resolved against `sys.path` and `sys.path[0]` is
wherever you are standing:

| working directory | `uvicorn app:app` | `uvicorn backend.app:app` |
| --- | --- | --- |
| `C:\DOW\PathSense` | ModuleNotFoundError | works |
| `C:\DOW\PathSense\backend` | works | `ModuleNotFoundError: No module named 'backend'` |

That is standard Python behaviour rather than a fault in the project, and no
package layout makes both spellings valid in both places. `run.py` removes the
question by putting both the repository root and `backend/` on the path (and
exporting them through `PYTHONPATH`, so `--reload`'s child process agrees)
before starting uvicorn.

### Frontend
- Install dependencies: `npm install`
- Start development server: `npm start`

### Path Memory

Path Memory is on by default in the backend and opt-in in the browser.

1. Open **Live Webcam**
2. Tick **Path Memory (uses location)** and allow location access
3. Optionally tick **All hazard types** to enable the wider taxonomy
4. Enable the camera and walk
5. Open the **Path Memory** page to see what was remembered

The hazard database is created automatically at `backend/data/path_memory.db`
(override with the `PATHSENSE_MEMORY_DB` environment variable).

> Browser geolocation requires HTTPS or `localhost`. With location unavailable,
> detection, guidance and every other feature continue to work unchanged — the
> page says so rather than failing silently.

### Evaluation and tests

```powershell
# full suite + consolidated results table (server must be running)
python backend/eval/run_all.py --base http://127.0.0.1:8000

# the three acceptance suites individually
python backend/eval/test_end_to_end.py     --base http://127.0.0.1:8000   # 61 checks
python backend/eval/test_guidance_matrix.py --base http://127.0.0.1:8000  # 32 checks
python backend/eval/test_memory_demo.py    --base http://127.0.0.1:8000   # 14 checks
```

`test_guidance_matrix.py` covers detection, class-aware guidance, left/right/
centre geometry, mirroring, box and confidence stability, speech debouncing and
backward compatibility. `test_memory_demo.py` is the scripted form of the Live
Verification panel: repeated observation, revisit matching, location separation
and durability.

## License

MIT
