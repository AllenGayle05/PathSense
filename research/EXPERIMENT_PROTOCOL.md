# EXPERIMENT_PROTOCOL.md — the five-traversal field experiment

Everything below has been executed end-to-end tonight against the real system.
Follow it in order. Nothing here requires you to debug anything.

**Research question:** does route-aware persistent hazard memory recognise
persistent potholes across independent traversals, and can it provide
anticipatory warnings that current-frame detection alone cannot?

**Report whatever happens.** A negative result is a result. Do not repeat a
pass because you did not like its numbers.

---

## Before you leave the house

### 0. Choose the route

* 150–250 m of poorly maintained road you can walk **five times**.
* **6–10 potholes** you can identify individually and stand next to safely.
* Walk it in the **same direction** every pass.
* Pick somewhere safe to walk repeatedly at whatever hour you are doing this.

### 1. Stop any running backend

The reset cannot move the database while the backend holds it open.

```powershell
taskkill /IM python.exe /F
```

### 2. Reset to a clean experimental database

```powershell
cd C:\DOW\PathSense
python research/experiments/reset_experiment.py --reset
```

This **moves the old database aside** into `backend\data\backups\` — it is not
deleted, and `--restore <name>` puts it back. Existing traversal logs are
archived into a timestamped folder.

Confirm it is clean:

```powershell
python research/experiments/reset_experiment.py --status
```

You want `(no database file - the backend will create one on start)` and
`0 traversal log(s)`.

### 3. Start the backend with traversal logging on

**One PowerShell window, left open for the whole experiment:**

```powershell
cd C:\DOW\PathSense
$env:PATHSENSE_TRAVERSAL_LOG = "1"
$env:PATHSENSE_TRAVERSAL_LOG_DIR = "C:\DOW\PathSense_research\traversals"
.\.venv\Scripts\python.exe -m uvicorn backend.app:app --host 0.0.0.0 --port 8000
```

`--host 0.0.0.0` matters: it lets your phone reach the laptop.

### 4. Start the frontend

**A second PowerShell window:**

```powershell
cd C:\DOW\PathSense\frontend
npm run dev -- --host
```

Note the network URL it prints, e.g. `http://192.168.1.7:5173`. Use that on the
phone. Keep the laptop and phone on the same WiFi.

### 5. Confirm the system is alive

```powershell
curl http://127.0.0.1:8000/status
```

Expect `"pothole_loaded": true` and `"path_memory": {"available": true`.

---

## On the route

### 6. Survey walk — record the ground truth

Walk the route once **with the camera off**. Stand next to each pothole, wait
for the GPS to settle, and record its position. This is the reference the
analysis scores against; it is entered by hand precisely so it is independent
of the detector.

For each pothole, from the laptop (or any device that can reach it):

```powershell
curl -X POST http://127.0.0.1:8000/api/ground-truth `
  -F "lat=<LATITUDE>" -F "lon=<LONGITUDE>" `
  -F "hazard_type=pothole" -F "accuracy_m=<GPS ACCURACY>" -F "note=<optional>"
```

The response reports a running `count`. It writes to
`C:\DOW\PathSense_research\traversals\ground_truth.json`.

Also **photograph each pothole** — you will want them in the paper.

> If posting from the field is awkward, note the coordinates on paper and post
> them all when you get back. The survey only needs to exist before the
> **analysis**, not before the passes.

### 7. The five passes

On the **phone**, open:

```
http://<LAPTOP-IP>:5173/webcam?memory=1&pass=pass1
```

The `pass=` parameter is what labels the traversal — the log is written to
`pass1.jsonl`. Without it the session gets a random id and the passes cannot be
told apart.

For each pass:

1. Open the URL with the right `pass=` value
2. Allow camera **and** location when prompted
3. Confirm the Path Memory panel shows a GPS fix (not "waiting for a location fix")
4. Press **Start Camera**
5. Walk the route at a normal pace, phone at **chest height**, camera forward
6. Press **Stop Camera** at the end
7. Walk back to the start **with the camera off**

| Pass | URL | What is different |
|---|---|---|
| 1 | `...?memory=1&pass=pass1` | memory is empty; everything is discovery |
| 2 | `...?memory=1&pass=pass2` | potholes should start matching |
| 3 | `...?memory=1&pass=pass3` | **a person stands in the path** (see below) |
| 4 | `...?memory=1&pass=pass4` | anticipatory warnings expected |
| 5 | `...?memory=1&pass=pass5` | anticipatory warnings expected |

**Leave at least 10 minutes between passes.** This is not optional. A hazard
only counts a new *visit* when observations are more than `REVISIT_GAP_S = 600`
seconds apart. Passes closer together than that will be treated as one visit
and **no hazard will ever be promoted** — the experiment would produce a null
result for a purely procedural reason. Walking back with the camera off, plus a
short rest, is roughly the right gap; check a clock.

**The transient control (pass 3 only):** have someone stand still in the middle
of the path, somewhere with no pothole, for the ~10 seconds it takes you to
approach and pass them. This tests that a person produces a live warning but
never becomes a permanent route hazard. Do this once, on pass 3 only.

### 8. Quick check between passes

After each pass, on the laptop:

```powershell
curl "http://127.0.0.1:8000/api/memory/stats"
```

Hazard count should grow on pass 1–2, then largely stabilise. If it is still
0 after pass 1, **stop and check the GPS fix** — memory cannot write without one.

---

## Back at the laptop

### 9. Run the analysis

```powershell
cd C:\DOW\PathSense
python research/experiments/traversal_analysis.py `
  --logs "C:\DOW\PathSense_research\traversals" `
  --order pass1,pass2,pass3,pass4,pass5 `
  --ground-truth "C:\DOW\PathSense_research\traversals\ground_truth.json" `
  --out "research/results/traversal_experiment"
```

### 10. Where the results are

| File | Contents |
|---|---|
| `research/results/traversal_experiment.json` | full per-pass metrics |
| `research/results/traversal_experiment.csv` | the same, spreadsheet-ready |
| `C:\DOW\PathSense_research\traversals\pass1..5.jsonl` | raw per-frame evidence |
| `C:\DOW\PathSense_research\traversals\ground_truth.json` | your survey |

### 11. How to tell whether it worked

The console prints a table. Read it like this:

| Signal | Where | Meaning |
|---|---|---|
| `NEW` high on pass 1, low after | `events_new` | discovery happened, then stopped — correct |
| `MATCH` rising from pass 2 | `events_matched` | hazards are being re-recognised |
| `promo` > 0 by pass 2–3 | `promotions_to_active` | **the core claim** — hazards earned persistence |
| `mem` > 0 by pass 3–5 | `warnings_memory` | anticipatory warnings are firing |
| `cum` rising | `cumulative_anticipatable_hazards` | route knowledge accumulating |
| transient rejection = 1.000 | printed at the end | the person never became a route hazard |

**The experiment succeeded procedurally** if all five logs exist, each has
hundreds of rows, and `memory_active` is true on most frames.

**The hypothesis is supported** if promotions occur and memory warnings appear
on later passes. **If they do not, that is the finding** — record it and we
write it up honestly.

---

## If something goes wrong in the field

| Symptom | Cause | Do this |
|---|---|---|
| "waiting for a location fix" | no GPS permission, or indoors | allow location; stand outside for ~30 s before starting |
| Hazard count stays 0 | GPS accuracy worse than 35 m | check the accuracy in the panel; move to open sky |
| No promotions by pass 3 | passes were less than 10 min apart | leave longer gaps; note it and continue |
| Phone cannot reach the laptop | not same WiFi, or firewall | use the printed network URL; allow Python through the firewall |
| A log file is missing | `pass=` was omitted from the URL | the walk is still logged under a random id — find it in the log folder and pass that name to `--order` |

**Do not reset the database mid-experiment.** That destroys the accumulation
you are trying to measure.

---

## Limits of this experiment — state these in the paper

* One route, one operator, one day, one camera.
* **No blind or visually impaired participants.** No claim about usefulness to
  them is supported.
* Ground truth is hand-surveyed by GPS at consumer accuracy (typically 5–10 m),
  so coverage matching uses a 15 m radius.
* This is a **systems measurement**, not a user study.
* The detector is unchanged and its cross-road performance on new roads is
  unmeasured; memory is an additional knowledge source, **not** a fix for
  detector recall.
