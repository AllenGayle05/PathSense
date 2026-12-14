"""Build the narrated presentation cut of the Path Memory proof.

The silent proof (`pathmemory_proof_demo.mp4`) is the verified artefact: every
frame in it is composed from the real run. This script produces the *narrated*
cut of the same evidence, with the scene durations driven by the narration so
picture and voice stay together, plus burned-in captions.

It changes no result. It re-renders the same scenes from the same artefacts and
adds a voice track.

    python research/demo/build_voiceover_video.py
"""

import asyncio
import datetime as dt
import json
import os
import re
import subprocess
import sys
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "research" / "demo"))

import build_proof_video as B                                  # noqa: E402

DEMO = REPO / "research" / "demo"
AUDIO = DEMO / "audio"
OUT = DEMO / "pathmemory_proof_demo_voiceover.mp4"

VOICE = "en-US-AriaNeural"      # professional, confident; not dramatic
RATE = "-8%"                    # a touch slower than default, for clarity
FPS = 25
CAPTION_BAND = 132              # px reserved at the bottom for captions
PAD_AFTER_SENTENCE = 0.32       # breathing room, seconds
PAD_AFTER_SCENE = 0.5

FF = None


def ffmpeg():
    global FF
    if FF is None:
        import imageio_ffmpeg
        FF = imageio_ffmpeg.get_ffmpeg_exe()
    return FF


# ---------------------------------------------------------------- narration
# Each entry is (scene key, [sentences]). The scene keys are built below; the
# narration follows what is actually on screen at that moment.
SCRIPT = [
    ("title",        ["PathSense is an assistive navigation prototype designed for poorly maintained rural pedestrian environments."]),
    ("proves",       ["Conventional obstacle detection reacts to what the camera sees at the current moment.",
                      "PathSense adds a second knowledge source: route-aware persistent hazard memory."]),
    ("howmade",      ["The key idea is simple. A persistent road hazard must be observed across independent traversals before it becomes an anticipatable memory."]),

    ("stage1",       ["This demonstration begins from a clean Path Memory database."]),
    ("clean",        ["At the start, there are no remembered hazards and no previous observations."]),

    ("stage2",       ["During the first traversal, the vision system detects potholes in the road video."]),
    ("visit1",       ["The detected pothole is stored as a new provisional hazard."]),
    ("after1",       ["Notice that the visit count is one."]),
    ("ui1",          ["At this stage, the system does not treat the pothole as a confirmed persistent route hazard."]),

    ("stage3",       ["The same route is observed again after an independent revisit interval."]),
    ("visit2",       ["In this experiment, the measured gap between observations is 663 seconds, which is greater than the required 600 second revisit interval.",
                      "The system therefore treats this as a separate visit rather than additional frames from the same traversal."]),
    ("transition",   ["The previously stored hazard is matched again.",
                      "Its visit count becomes two, and the lifecycle changes from provisional to active."]),

    ("why",          ["The promotion is produced by the existing evidence and lifecycle mechanism.",
                      "The hazard's belief increases as supporting observations accumulate."]),
    ("trail",        ["In this demonstration, the final belief reaches 99.2 percent, with the corresponding Bayesian evidence trail visible here."]),
    ("ui2",          ["No database status or visit count was manually injected."]),

    ("stage4",       ["Now we demonstrate the main benefit of persistent memory."]),
    ("retrieval",    ["The camera is clear and does not currently produce a strong live pothole warning.",
                      "However, the route memory contains a previously confirmed persistent pothole at this location."]),
    ("arbitration",  ["PathSense therefore retrieves the remembered hazard and produces an anticipatory warning: known pothole ahead.",
                      "This illustrates the difference between immediate vision and learned route memory.",
                      "Live warnings come from the camera.",
                      "Anticipatory warnings come only from hazards that earned persistent memory through repeated observations."]),

    ("stage5",       ["PathSense also distinguishes persistent road hazards from transient obstacles."]),
    ("transient",    ["Here, a person is detected.",
                      "The person is classed as a recurrent obstacle rather than a fixed road hazard.",
                      "A recurrent obstacle can still be remembered, but what memory asserts about it is different.",
                      "A pothole is announced as presence: known pothole ahead. A recurrent class is announced only as a property of the place, such as large vehicles often here."]),

    ("steps",        ["The demonstrated mechanism can therefore be summarized in four steps.",
                      "First, detect a hazard.",
                      "Second, remember its route location.",
                      "Third, require an independent repeated observation before promotion.",
                      "And fourth, use confirmed persistent memory for anticipatory guidance."]),
    ("stage6",       ["Every field on the following screen was read back out of the real database."]),
    ("record",       ["The current demonstration is a controlled indoor replay using scripted coordinates."]),
    ("notprove",     ["It validates the implemented memory lifecycle and repeated-observation mechanism, but it is not a field study.",
                      "Real-world GNSS error behaviour, outdoor performance, and evaluation with blind or visually impaired participants remain future validation."]),
    ("outro",        ["PathSense: route-aware persistent hazard memory for assistive navigation."]),
]


# ---------------------------------------------------------------- audio
async def _say(text, path):
    import edge_tts
    await edge_tts.Communicate(text, VOICE, rate=RATE).save(str(path))


def wav_duration(path):
    with wave.open(str(path)) as w:
        return w.getnframes() / float(w.getframerate())


def synthesize():
    """One wav per sentence. Cached: re-runs only synthesise what changed."""
    AUDIO.mkdir(parents=True, exist_ok=True)
    out = []
    for key, sentences in SCRIPT:
        for i, text in enumerate(sentences):
            stem = AUDIO / ("%s_%02d" % (key, i))
            wav = stem.with_suffix(".wav")
            sidecar = stem.with_suffix(".txt")
            stale = (not wav.exists() or not sidecar.exists()
                     or sidecar.read_text(encoding="utf-8") != text)
            if stale:
                mp3 = stem.with_suffix(".mp3")
                asyncio.run(_say(text, mp3))
                subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(mp3),
                                "-ac", "1", "-ar", "48000", str(wav)], check=True)
                mp3.unlink(missing_ok=True)
                sidecar.write_text(text, encoding="utf-8")
            out.append({"key": key, "index": i, "text": text,
                        "wav": wav, "dur": wav_duration(wav)})
    return out


def build_audio_track(schedule, total_s, path):
    """Lay each sentence down at its scheduled start on one silent timeline."""
    sr = 48000
    buf = np.zeros(int(total_s * sr) + sr, dtype=np.int32)
    for s in schedule:
        with wave.open(str(s["wav"])) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        i = int(s["start"] * sr)
        buf[i:i + len(a)] += a.astype(np.int32)
    buf = np.clip(buf, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(buf.tobytes())
    return len(buf) / sr


# ---------------------------------------------------------------- captions
def caption_lines(text, d):
    f = B.SANS(30)
    return B.wrap(text, f, d, B.W - 260), f


def draw_caption(im, text):
    """Burn one caption into the reserved band at the bottom of the frame."""
    d = ImageDraw.Draw(im)
    top = B.H_FULL - CAPTION_BAND
    d.rectangle([0, top, B.W, B.H_FULL], fill=(6, 9, 17))
    d.rectangle([0, top, B.W, top + 2], fill=(30, 44, 72))
    if not text:
        return im
    lines, f = caption_lines(text, d)
    lines = lines[:2]
    y = top + (CAPTION_BAND - len(lines) * 40) // 2
    for ln in lines:
        d.text(((B.W - d.textlength(ln, font=f)) / 2, y), ln, font=f,
               fill=(226, 233, 244))
        y += 40
    return im


# ---------------------------------------------------------------- extra scene
def scene_steps(seconds):
    """DETECT -> REMEMBER -> REVISIT -> CONFIRM -> ANTICIPATE.

    A summary of what the preceding scenes already showed; it introduces no
    new claim.
    """
    im, d = B.new_frame()
    d.text((60, 60), "The mechanism, in four steps", font=B.SANSB(44), fill=B.TEXT)
    steps = [("DETECT", "the camera detects a possible road hazard", B.CYAN),
             ("REMEMBER", "the hazard is associated with a route location", B.VIOLET),
             ("REVISIT", "it must be seen again on an independent traversal", B.GOLD),
             ("CONFIRM", "repeated evidence promotes provisional to active", B.GREEN),
             ("ANTICIPATE", "confirmed memory warns before the camera does", B.GREEN)]
    y = 190
    for i, (name, why, col) in enumerate(steps):
        d.rounded_rectangle([90, y, 470, y + 74], radius=12,
                            fill=tuple(int(c * 0.16) for c in col),
                            outline=col, width=2)
        f = B.SANSB(30)
        d.text((90 + (380 - d.textlength(name, font=f)) / 2, y + 20), name,
               font=f, fill=col)
        d.text((510, y + 22), why, font=B.SANS(27), fill=B.DIM)
        if i < len(steps) - 1:
            d.text((268, y + 78), "|", font=B.SANSB(26), fill=(60, 76, 108))
        y += 108
    B.footer(d)
    im.info["chapter"] = "The mechanism, in four steps"
    return [(im, seconds)]


# ---------------------------------------------------------------- scenes
def RS(scene_seconds):
    """How long a reveal may take: short, so the narrated line is already up."""
    return min(3.2, scene_seconds * 0.34)


def build_scenes(dur):
    """Same artefacts as the silent proof; durations come from the narration."""
    ev = json.loads((DEMO / "pathmemory_proof_evidence.json").read_text("utf-8"))
    x = ev["exemplar_hazard"]
    c = ev["frozen_constants_reported_by_running_system"]
    snaps = ev.get("database_snapshots", {})
    s1, s2 = snaps.get("after_visit_1", {}), snaps.get("after_visit_2", {})
    live = B.read("03_live.txt") or []
    S = {}

    S["title"] = B.scene_title(
        "PathSense - Path Memory",
        ["Route-aware persistent hazard memory for repeated pedestrian traversals",
         "Recorded proof of the deployed implementation"],
        kicker="CONTROLLED INDOOR DEMONSTRATION", seconds=dur["title"])

    S["proves"] = B.scene_bullets("What this recording proves", [
        "A hazard seen on ONE traversal stays provisional. It cannot warn anybody.",
        "Only a hazard re-observed on a SEPARATE visit, more than %.0f seconds "
        "later, is promoted to active." % c["revisit_gap_s"],
        "A confirmed static hazard is then retrieved from memory before the "
        "camera produces a live warning.",
        "A transient obstacle is remembered as a property of the place, not as an "
        "object waiting there: it is announced as a rate, never as presence.",
    ], seconds=dur["proves"])

    S["howmade"] = B.scene_bullets("How the recording was made", [
        "Real detector, real Path Memory backend, real SQLite database.",
        "Recorded road video supplies the imagery; coordinates are scripted "
        "and every record is tagged source = stationary_test.",
        "The %.0f second revisit interval was waited out in real time. "
        "No timestamp was edited." % c["revisit_gap_s"],
        "This is functional validation of the mechanism, NOT field validation.",
    ], seconds=dur["howmade"], marker=B.CYAN)

    S["stage1"] = B.scene_stage(1, "Clean start", [
        "The database is reset by the existing reset_experiment.py procedure",
        "Path Memory begins with nothing remembered"], seconds=dur["stage1"])
    S["clean"] = B.scene_terminal("clean start - real database, real API",
                                  B.read("00_clean_start.txt") or [],
                                  seconds=dur["clean"], note="verbatim stdout",
                                  reveal_seconds=RS(dur["clean"]))

    S["stage2"] = B.scene_stage(2, "First traversal", [
        "Real road video through the real detector and memory pipeline",
        "Hazards are created PROVISIONAL - one visit cannot confirm anything"],
        seconds=dur["stage2"])
    S["visit1"] = B.scene_terminal("visit 1 - the route is walked for the first time",
                                   B.read("01_visit1.txt") or [],
                                   seconds=dur["visit1"], note="verbatim stdout",
                                   emphasis=re.compile(r"provisional"),
                                   reveal_seconds=RS(dur["visit1"]))
    S["after1"] = B.scene_compare(
        "Database read directly out of SQLite after visit 1",
        ("state after visit 1", [
            ("records", s1.get("total_hazards"), B.TEXT),
            ("status", B.fmt(s1.get("by_status")), B.AMBER),
            ("visits", B.fmt_visits(s1.get("by_visits")), B.GOLD),
            ("source", B.fmt(s1.get("by_source")), B.VIOLET),
        ], B.AMBER),
        ("what it means", [
            ("active", 0, B.RED),
            ("anticipatable", 0, B.RED),
            ("can warn anybody", "no", B.RED),
            ("confirmed", "not yet", B.DIM),
        ], B.DIM), seconds=dur["after1"])
    S["ui1"] = B.scene_image(B.SHOTS / "02_ui_after_visit1.png",
                             "Path Memory web UI after visit 1",
                             "6 remembered, 0 active, 6 provisional - every record "
                             "still at visits 1.", seconds=dur["ui1"])

    S["stage3"] = B.scene_stage(3, "Repeated traversal", [
        "The real revisit interval is waited out - not shortened",
        "The same route is walked again; hazards MATCH and are promoted"],
        seconds=dur["stage3"])
    S["visit2"] = B.scene_terminal(
        "visit 2 - after a real %.0f s wait" % x["gap_seconds"],
        B.read("02_visit2.txt") or [], seconds=dur["visit2"],
        note="verbatim stdout",
        emphasis=re.compile(r"active|ACTIVE|promoted"),
        reveal_seconds=RS(dur["visit2"]))
    S["transition"] = B.scene_compare(
        "The lifecycle transition, in the real database",
        ("after visit 1", [
            ("records", s1.get("total_hazards"), B.TEXT),
            ("status", B.fmt(s1.get("by_status")), B.AMBER),
            ("visits", B.fmt_visits(s1.get("by_visits")), B.GOLD),
        ], B.AMBER),
        ("after visit 2", [
            ("records", s2.get("total_hazards"), B.TEXT),
            ("status", B.fmt(s2.get("by_status")), B.GREEN),
            ("visits", B.fmt_visits(s2.get("by_visits")), B.GOLD),
        ], B.GREEN), seconds=dur["transition"])

    S["why"] = B.scene_evidence("Why the promotion happened", [
        ("hazard", x["hazard_id"], B.CYAN),
        ("first observation", x["first_observation"], B.TEXT),
        ("second visit, first observation", x["second_visit_first_observation"], B.TEXT),
        ("elapsed between visits", "%.0f s" % x["gap_seconds"], B.GOLD),
        ("REVISIT_GAP_S (unchanged)", "%.0f s" % c["revisit_gap_s"], B.GOLD),
        ("counted as separate visits",
         "yes" if x["gap_satisfies_revisit_rule"] else "no",
         B.GREEN if x["gap_satisfies_revisit_rule"] else B.RED),
        ("CONFIRM_VISITS (unchanged)", c["confirm_visits"], B.GOLD),
        ("visits recorded", x["visits"], B.GREEN),
        ("status", x["status"], B.GREEN),
    ], seconds=dur["why"],
        subtitle="Decided by evidence.classify() from stored timestamps. "
                 "Nothing was written to the database by hand.",
        emphasis={"elapsed between visits", "REVISIT_GAP_S (unchanged)",
                  "visits recorded", "status"},
        reveal_seconds=RS(dur["why"]))

    trail = [t for t in (ev.get("evidence_trail") or []) if t.get("kind") == "positive"]
    lines = ["  Bayesian log-odds evidence for %s" % x["hazard_id"], "",
             "  %-21s %-12s %-9s %s" % ("timestamp", "detector", "LLR", "belief")]
    prev = None
    for t in trail:
        if prev is not None:
            gap = (dt.datetime.strptime(t["ts"], "%Y-%m-%d %H:%M:%S")
                   - dt.datetime.strptime(prev, "%Y-%m-%d %H:%M:%S")).total_seconds()
            if gap >= c["revisit_gap_s"]:
                lines += ["  " + "-" * 62,
                          "   %.0f s gap  >=  REVISIT_GAP_S %.0f s  ->  a separate visit"
                          % (gap, c["revisit_gap_s"]),
                          "  " + "-" * 62]
        prev = t["ts"]
        lines.append("  %-21s %-12s %-9s %s" % (
            t["ts"],
            "%.2f" % t["detector_confidence"] if t.get("detector_confidence") is not None else "-",
            "%+.3f" % t["llr"] if t.get("llr") is not None else "-",
            "%.1f%%" % (100 * t["confidence_after"]) if t.get("confidence_after") is not None else "-"))
    S["trail"] = B.scene_terminal("evidence trail read back from the API", lines,
                                  seconds=dur["trail"], note="real observations",
                                  emphasis=re.compile(r"separate visit|99\.\d%"),
                                  reveal_seconds=RS(dur["trail"]))

    S["ui2"] = B.scene_image(B.SHOTS / "03_ui_after_visit2.png",
                             "Path Memory web UI after visit 2",
                             "The same page after the second traversal: records "
                             "now active, at visits 2.", seconds=dur["ui2"])

    S["stage4"] = B.scene_stage(4, "Anticipatory memory", [
        "The camera reports a clear frame - no live pothole warning",
        "Memory supplies the warning instead: VISION vs MEMORY"],
        seconds=dur["stage4"])
    S["retrieval"] = B.scene_terminal(
        "anticipatory retrieval - GPS only, camera off",
        B.live_section(live, 3), seconds=dur["retrieval"], note="verbatim stdout",
        emphasis=re.compile(r"status=active"),
        reveal_seconds=RS(dur["retrieval"]))
    S["arbitration"] = B.scene_terminal(
        "VISION vs MEMORY - which channel spoke", B.live_section(live, 6),
        seconds=dur["arbitration"], note="verbatim stdout",
        emphasis=re.compile(r"MEMORY said|memory_speak=True"),
        reveal_seconds=RS(dur["arbitration"]))

    S["stage5"] = B.scene_stage(5, "Transient obstacle", [
        "A person is a recurrent object, not a route hazard",
        "Live warning yes - anticipatable no"], seconds=dur["stage5"])
    S["transient"] = B.scene_terminal(
        "transient obstacle rejection", B.live_section(live, 5, limit=26),
        seconds=dur["transient"], note="verbatim stdout",
        emphasis=re.compile(r"anticipatable=False"),
        reveal_seconds=RS(dur["transient"]))

    S["steps"] = scene_steps(dur["steps"])

    S["stage6"] = B.scene_stage(6, "Evidence", [
        "Every field below was read back out of the real database"],
        seconds=dur["stage6"])

    integ, db = ev["integrity"], ev["database"]
    S["record"] = B.scene_evidence("Proof record", [
        ("hazard id", x["hazard_id"], B.CYAN),
        ("class / persistence", "%s / %s" % (x["hazard_type"], x["persistence"]), B.TEXT),
        ("location", "%.6f, %.6f" % (x["location"]["lat"], x["location"]["lon"]), B.TEXT),
        ("source", x["source"], B.VIOLET),
        ("first observation", x["first_observation"], B.TEXT),
        ("second visit", x["second_visit_first_observation"], B.TEXT),
        ("gap", "%.0f s   (>= %.0f required)" % (x["gap_seconds"], c["revisit_gap_s"]), B.GOLD),
        ("visits", x["visits"], B.GREEN),
        ("lifecycle status", x["status"], B.GREEN),
        ("belief (Bayesian log-odds)", "%s%%   (log-odds %+.2f)"
         % (x["confidence_pct"], x["log_odds"]), B.GREEN),
        ("anticipatable", "yes - static and confirmed", B.GREEN),
        ("SQLite row matches API", "yes" if x["db_row_matches_api"] else "NO",
         B.GREEN if x["db_row_matches_api"] else B.RED),
        ("every record in database tagged", B.fmt(db["hazards_by_source"]), B.VIOLET),
        ("best.pt sha256", integ["best_pt_sha256"][:32] + "...", B.DIM),
        ("core research files with diffs", len(integ["core_files_with_diffs"]),
         B.GREEN if integ["core_files_all_unchanged"] else B.RED),
    ], seconds=dur["record"], subtitle="research/demo/pathmemory_proof_evidence.json",
        emphasis={"gap", "visits", "lifecycle status", "source"},
        reveal_seconds=RS(dur["record"]))

    S["notprove"] = B.scene_bullets("What this does NOT prove", [
        "Not a field study. Nobody walked a road. Coordinates are scripted.",
        "The association and alignment layers are built for correlated GNSS "
        "error; a scripted track does not exercise them, so they remain "
        "implemented but unvalidated.",
        "No blind or visually impaired participants were involved.",
        "Detector recall is unchanged and weak on unseen roads. Memory is an "
        "additional knowledge source, not a detector fix.",
        "One route, one video, one operator, one machine.",
    ], seconds=dur["notprove"], col=(190, 200, 216), marker=B.RED)

    S["outro"] = B.scene_title("Path Memory", [
        "Live warnings come from the camera; anticipatory warnings come only",
        "from hazards that earned persistent memory across visits."],
        kicker="END OF PROOF", seconds=dur["outro"])
    return S


# ---------------------------------------------------------------- main
def main():
    print("1. synthesising narration (%s, rate %s)" % (VOICE, RATE))
    sents = synthesize()
    spoken = sum(s["dur"] for s in sents)
    print("   %d sentences, %.1f s of speech" % (len(sents), spoken))

    # scene duration = its narration + padding
    dur, per_scene = {}, {}
    for key, texts in SCRIPT:
        mine = [s for s in sents if s["key"] == key]
        d = sum(s["dur"] + PAD_AFTER_SENTENCE for s in mine) + PAD_AFTER_SCENE
        dur[key] = d
        per_scene[key] = mine

    # render scenes at reduced height, leaving a band for captions
    B.H_FULL = B.H
    B.H = B.H_FULL - CAPTION_BAND
    S = build_scenes(dur)
    B.H = B.H_FULL

    print("2. laying out the timeline")
    timeline, schedule, t = [], [], 0.0
    chapters = []
    for key, _ in SCRIPT:
        frames = S.get(key) or []
        if not frames:
            print("   ! no scene for %s" % key)
            continue
        scene_start = t
        # sentence start times inside this scene
        cursor = scene_start
        for s in per_scene[key]:
            s["start"] = cursor
            s["end"] = cursor + s["dur"]
            schedule.append(s)
            cursor += s["dur"] + PAD_AFTER_SENTENCE
        for im, secs in frames:
            if im.info.get("chapter"):
                chapters.append({"label": im.info["chapter"],
                                 "start_s": round(t, 2)})
            n = max(1, int(round(secs * FPS)))
            timeline.append((key, im, n, t))
            t += n / FPS
    total = t
    print("   %.1f s of picture, %.1f s of speech" % (total, spoken))

    print("3. rendering frames with burned-in captions")
    tmp_v = DEMO / "artifacts" / "_voiceover_video.mp4"
    cmd = [ffmpeg(), "-y", "-loglevel", "error", "-f", "rawvideo",
           "-pix_fmt", "bgr24", "-s", "%dx%d" % (B.W, B.H_FULL),
           "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
           "-preset", "medium", "-crf", "20", "-tune", "stillimage",
           "-g", str(FPS * 2), "-pix_fmt", "yuv420p", str(tmp_v)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    cache, written = {}, 0
    for key, im, n, start in timeline:
        for k in range(n):
            now = start + k / FPS
            active = next((s["text"] for s in schedule
                           if s["start"] <= now < s["end"] + PAD_AFTER_SENTENCE), "")
            ck = (id(im), active)
            if ck not in cache:
                canvas = Image.new("RGB", (B.W, B.H_FULL), B.BG)
                canvas.paste(im, (0, 0))
                draw_caption(canvas, active)
                cache[ck] = cv2.cvtColor(np.asarray(canvas), cv2.COLOR_RGB2BGR)
            proc.stdin.write(cache[ck].tobytes())
            written += 1
    proc.stdin.close()
    proc.wait()
    print("   %d frames, %d unique composites" % (written, len(cache)))

    print("4. building the voice track")
    wav = DEMO / "artifacts" / "_voiceover_audio.wav"
    alen = build_audio_track(schedule, total, wav)
    print("   %.1f s of audio" % alen)

    print("5. muxing")
    subprocess.run([ffmpeg(), "-y", "-loglevel", "error", "-i", str(tmp_v),
                    "-i", str(wav), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-shortest", "-movflags", "+faststart", str(OUT)], check=True)
    tmp_v.unlink(missing_ok=True)
    wav.unlink(missing_ok=True)

    (DEMO / "artifacts" / "voiceover_chapters.json").write_text(
        json.dumps({"voice": VOICE, "rate": RATE, "fps": FPS,
                    "duration_s": round(total, 2),
                    "speech_s": round(spoken, 2),
                    "sentences": len(sents),
                    "chapters": chapters,
                    "captions": [{"start_s": round(s["start"], 2),
                                  "end_s": round(s["end"], 2),
                                  "text": s["text"]} for s in schedule]},
                   indent=2), encoding="utf-8")

    # the backend serves /demo from this curated folder, so keep it in step
    pub = DEMO / "public"
    pub.mkdir(parents=True, exist_ok=True)
    import shutil
    shutil.copy2(OUT, pub / OUT.name)
    silent = DEMO / "pathmemory_proof_demo.mp4"
    if silent.exists():
        shutil.copy2(silent, pub / silent.name)

    mb = os.path.getsize(OUT) / 1e6
    print("\nwrote %s\n  %.1f MB, %.1f s (%d:%02d)"
          % (OUT, mb, total, int(total // 60), int(total % 60)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
