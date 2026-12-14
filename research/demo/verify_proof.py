"""Verify the recorded Path Memory proof.

Independent of the builder: this re-reads the SQLite database, re-hashes the
model, re-runs git, decodes the video and compares its frames against the
reference stills. It does not trust the evidence JSON - it checks it.

Usage:
    python research/demo/verify_proof.py
"""

import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
import PIL.Image

REPO = Path(__file__).resolve().parents[2]
DEMO = REPO / "research" / "demo"
VIDEO = DEMO / "pathmemory_proof_demo.mp4"
EVJSON = DEMO / "pathmemory_proof_evidence.json"
REPORT = DEMO / "pathmemory_proof_report.md"
CHAPTERS = DEMO / "artifacts" / "chapters.json"
DB = REPO / "backend" / "data" / "path_memory.db"
MODEL = REPO / "backend" / "models" / "best.pt"

# Recorded in research/OVERNIGHT_COMPLETION_REPORT.md before any of this work.
EXPECTED_BEST_PT_SHA_PREFIX = "ad678b86fcb41d15"

CORE_FILES = [
    "backend/pathmemory/evidence.py",
    "backend/pathmemory/association.py",
    "backend/pathmemory/alignment.py",
    "backend/pathmemory/taxonomy.py",
    "backend/pathmemory/tracker.py",
    "backend/pathmemory/localise.py",
    "backend/pathmemory/relevance.py",
    "backend/pathmemory/session.py",
]

CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append((name, bool(ok), detail))
    print("  %-46s %s  %s" % (name, "PASS" if ok else "FAIL", detail))
    return ok


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as fh:
        for c in iter(lambda: fh.read(1 << 20), b""):
            h.update(c)
    return h.hexdigest()


def git(*a):
    return subprocess.run(["git"] + list(a), cwd=str(REPO), capture_output=True,
                          text=True, timeout=60).stdout.strip()


def main():
    print("\n== 1. artefacts exist ==")
    check("video file exists", VIDEO.exists(), str(VIDEO))
    check("evidence json exists", EVJSON.exists())
    check("report exists", REPORT.exists())
    if not VIDEO.exists() or not EVJSON.exists():
        return 1
    size_mb = os.path.getsize(VIDEO) / 1e6
    check("video is non-trivial", size_mb > 0.2, "%.1f MB" % size_mb)

    ev = json.loads(EVJSON.read_text(encoding="utf-8"))
    x = ev["exemplar_hazard"]
    c = ev["frozen_constants_reported_by_running_system"]

    print("\n== 2. video decodes ==")
    cap = cv2.VideoCapture(str(VIDEO))
    check("video opens", cap.isOpened())
    fps = cap.get(cv2.CAP_PROP_FPS)
    declared = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fourcc = int(cap.get(cv2.CAP_PROP_FOURCC))
    cc = "".join(chr((fourcc >> 8 * i) & 0xFF) for i in range(4))
    decoded, blank = 0, 0
    while True:
        ok, fr = cap.read()
        if not ok:
            break
        decoded += 1
        if decoded % 25 == 1 and float(fr.mean()) < 4.0:
            blank += 1
    cap.release()
    check("codec", cc.lower() in ("h264", "avc1"), cc)
    check("every declared frame decodes", decoded >= declared * 0.99,
          "%d decoded / %d declared" % (decoded, declared))
    check("no blank sampled frames", blank == 0, "%d blank" % blank)
    dur = decoded / (fps or 25.0)
    check("duration in presentation range", 90 <= dur <= 420,
          "%.1f s (%d:%02d)" % (dur, int(dur // 60), int(dur % 60)))

    print("\n== 3. video contains the expected proof stages ==")
    if not CHAPTERS.exists():
        check("chapters manifest exists", False)
    else:
        ch = json.loads(CHAPTERS.read_text(encoding="utf-8"))
        chapters = ch["chapters"]
        wanted = ["Stage 1 - Clean start", "Stage 2 - First traversal",
                  "Stage 3 - Repeated traversal", "Stage 4 - Anticipatory memory",
                  "Stage 5 - Transient obstacle", "Stage 6 - Evidence"]
        labels = [c_["label"] for c_ in chapters]
        for w in wanted:
            check("chapter present: %s" % w, w in labels)
        # Sequential decode, not seeking: CAP_PROP_POS_FRAMES on H.264 lands on
        # the nearest keyframe, which can be a different scene entirely.
        want = {c_["frame"] + 2: c_ for c_ in chapters}
        grabbed = {}
        cap = cv2.VideoCapture(str(VIDEO))
        i = 0
        while grabbed.keys() != want.keys():
            ok, fr = cap.read()
            if not ok:
                break
            if i in want:
                grabbed[i] = fr
            i += 1
        cap.release()
        worst, matched = 0.0, 0
        for idx, c_ in want.items():
            ref_p = DEMO / "artifacts" / "frames" / c_["reference"]
            if not ref_p.exists() or idx not in grabbed:
                check("frame available for %s" % c_["label"], False)
                continue
            ref = cv2.cvtColor(
                np.asarray(PIL.Image.open(ref_p).convert("RGB")),
                cv2.COLOR_RGB2BGR)
            diff = float(np.abs(grabbed[idx].astype(np.int16)
                                - ref.astype(np.int16)).mean())
            worst = max(worst, diff)
            if diff < 12.0:
                matched += 1
        check("chapter frames match their reference stills",
              matched == len(chapters),
              "%d/%d matched, worst mean|diff| %.2f" % (matched, len(chapters), worst))

    print("\n== 4. evidence agrees with the real database ==")
    con = sqlite3.connect("file:%s?mode=ro" % DB.as_posix(), uri=True)
    con.row_factory = sqlite3.Row
    row = con.execute(
        "SELECT id, status, visits, source, lat, lon, log_odds, hazard_type "
        "FROM hazards WHERE id=?", (x["hazard_id"],)).fetchone()
    check("exemplar hazard exists in database", row is not None, x["hazard_id"])
    if row:
        check("status matches database", row["status"] == x["status"],
              "db=%s json=%s" % (row["status"], x["status"]))
        check("visits matches database", row["visits"] == x["visits"],
              "db=%s json=%s" % (row["visits"], x["visits"]))
        check("source matches database", row["source"] == x["source"],
              "db=%s" % row["source"])
        check("status is active", row["status"] == "active")
        check("visits >= CONFIRM_VISITS", row["visits"] >= c["confirm_visits"],
              "%s >= %s" % (row["visits"], c["confirm_visits"]))

    ts = [r[0] for r in con.execute(
        "SELECT ts FROM observations WHERE hazard_id=? AND kind='positive' "
        "ORDER BY ts", (x["hazard_id"],))]
    gaps = [b - a for a, b in zip(ts, ts[1:])]
    biggest = max(gaps) if gaps else 0.0
    check("a real gap >= REVISIT_GAP_S exists in the observations",
          biggest >= c["revisit_gap_s"],
          "largest observed gap %.1f s vs %.0f s required"
          % (biggest, c["revisit_gap_s"]))
    check("reported gap matches the database",
          abs(biggest - x["gap_seconds"]) < 1.5,
          "db=%.1f json=%.1f" % (biggest, x["gap_seconds"]))

    srcs = {r[0] for r in con.execute("SELECT DISTINCT source FROM hazards")}
    check("every record tagged as controlled test data",
          srcs <= {"stationary_test", "verification"}, str(sorted(srcs)))
    total = con.execute("SELECT COUNT(*) FROM hazards").fetchone()[0]
    con.close()

    if REPORT.exists():
        txt = REPORT.read_text(encoding="utf-8")
        check("report names the same hazard", x["hazard_id"] in txt)
        check("report states the same visit count",
              ("| visits | %s |" % x["visits"]) in txt)
        check("report states the same status", x["status"] in txt)
        check("report states the measured gap",
              ("%.0f s" % x["gap_seconds"]) in txt)
        check("report carries the not-field-validation disclaimer",
              "not field validation" in txt.lower())

    print("\n== 5. nothing frozen was touched ==")
    changed = [f for f in CORE_FILES if git("diff", "--stat", f)]
    check("core research files have zero diffs", not changed, str(changed))
    h = sha256(MODEL)
    check("best.pt hash unchanged", h.startswith(EXPECTED_BEST_PT_SHA_PREFIX),
          h[:24])
    check("best.pt not modified in git", not git("status", "--short", str(MODEL)))
    for f, expect in (("backend/pathmemory/evidence.py", "REVISIT_GAP_S = 600.0"),
                      ("backend/pathmemory/evidence.py", "CONFIRM_VISITS = 2"),
                      ("backend/pathmemory/service.py",
                       "MAX_GPS_ACCURACY_FOR_WRITE_M = 35.0")):
        src = (REPO / f).read_text(encoding="utf-8")
        check("%s still declares %s" % (Path(f).name, expect.split("=")[0].strip()),
              expect in src)
    check("running system reports REVISIT_GAP_S = 600",
          float(c["revisit_gap_s"]) == 600.0, str(c["revisit_gap_s"]))
    check("running system reports CONFIRM_VISITS = 2",
          int(c["confirm_visits"]) == 2, str(c["confirm_visits"]))

    passed = sum(1 for _, ok, _ in CHECKS if ok)
    print("\n%d checks, %d passed, %d failed  (database holds %d hazards)"
          % (len(CHECKS), passed, len(CHECKS) - passed, total))
    return 0 if passed == len(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
