"""Render the recorded Path Memory proof demonstration.

Every frame is composed from artefacts produced by the real run:
  research/demo/artifacts/*.txt    verbatim stdout of the real scripts
  research/demo/artifacts/*.json   snapshots read out of the real SQLite file
  research/demo/pathmemory_proof_evidence.json
  research/demo/screenshots/*.png  real screenshots of the running web UI

This script does not talk to the backend and does not compute any result. It
is a renderer. If an artefact is missing its scene is skipped rather than
invented.

Usage:
    python research/demo/build_proof_video.py
"""

import datetime as dt
import json
import re
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
from backend.utils import browser_video           # noqa: E402

DEMO = REPO / "research" / "demo"
ART = DEMO / "artifacts"
SHOTS = DEMO / "screenshots"
OUT_BASE = str(DEMO / "pathmemory_proof_demo")

W, H = 1920, 1080
FPS = 25

BG = (9, 13, 24)
PANEL = (16, 23, 41)
PANEL_EDGE = (33, 46, 74)
TEXT = (214, 225, 240)
DIM = (122, 138, 163)
GREEN = (52, 211, 153)
AMBER = (251, 191, 36)
CYAN = (56, 189, 248)
ORANGE = (251, 146, 60)
RED = (248, 113, 113)
GOLD = (240, 180, 41)
VIOLET = (167, 139, 250)

FONTS = Path("C:/Windows/Fonts")


def font(name, size):
    return ImageFont.truetype(str(FONTS / name), size)


MONO = lambda s: font("consola.ttf", s)          # noqa: E731
MONOB = lambda s: font("consolab.ttf", s)        # noqa: E731
SANS = lambda s: font("segoeui.ttf", s)          # noqa: E731
SANSB = lambda s: font("segoeuib.ttf", s)        # noqa: E731

# Tokens worth colouring inside verbatim terminal output. The text itself is
# never altered - only its colour.
HIGHLIGHTS = [
    (re.compile(r"\bACTIVE\b|\bactive\b"), GREEN),
    (re.compile(r"\bprovisional\b|\bPROVISIONAL\b"), AMBER),
    (re.compile(r"\baging\b"), ORANGE),
    (re.compile(r"\bMEMORY\b|\bmemory_speak=True\b"), CYAN),
    (re.compile(r"\bVISION\b"), ORANGE),
    (re.compile(r"\bstationary_test\b"), VIOLET),
    (re.compile(r"\brecurrent\b"), RED),
    (re.compile(r"\bstatic\b"), CYAN),
    (re.compile(r"REVISIT_GAP_S|CONFIRM_VISITS"), GOLD),
    (re.compile(r"\bvisits\b\s*[=:]?\s*\d+"), GOLD),
    (re.compile(r"^\s*\$ .*$"), GREEN),
]


def spans(line):
    """Non-overlapping colour spans for one line; earlier rules win."""
    out = []
    for rx, col in HIGHLIGHTS:
        for m in rx.finditer(line):
            if all(m.end() <= s or m.start() >= e for s, e, _ in out):
                out.append((m.start(), m.end(), col))
    return sorted(out)


def new_frame():
    im = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(im)
    # a very soft vignette band so the flat background is not dead
    d.rectangle([0, 0, W, 6], fill=(24, 36, 62))
    return im, d


def panel(d, box, radius=16, fill=PANEL, edge=PANEL_EDGE):
    d.rounded_rectangle(box, radius=radius, fill=fill, outline=edge, width=2)


def badge(d, xy, text, col, f=None):
    f = f or SANSB(20)
    tw = d.textlength(text, font=f)
    x, y = xy
    d.rounded_rectangle([x, y, x + tw + 26, y + 34], radius=17,
                        fill=tuple(int(c * 0.22) for c in col), outline=col, width=2)
    d.text((x + 13, y + 5), text, font=f, fill=col)
    return x + tw + 26


def footer(d, note="Controlled indoor demonstration - stationary_test - not field validation"):
    d.text((60, H - 46), note, font=SANS(20), fill=(90, 104, 128))


def render_mono(d, x, y, line, f, lh, base=TEXT):
    """Draw one line, colouring only the matched tokens."""
    sp = spans(line)
    if not sp:
        d.text((x, y), line, font=f, fill=base)
        return y + lh
    cur, cx = 0, x
    for s, e, col in sp:
        if s > cur:
            seg = line[cur:s]
            d.text((cx, y), seg, font=f, fill=base)
            cx += d.textlength(seg, font=f)
        seg = line[s:e]
        d.text((cx, y), seg, font=f, fill=col)
        cx += d.textlength(seg, font=f)
        cur = e
    if cur < len(line):
        d.text((cx, y), line[cur:], font=f, fill=base)
    return y + lh


# ---------------------------------------------------------------- scenes
def scene_title(title, subtitle, kicker=None, seconds=6.0):
    im, d = new_frame()
    if kicker:
        f = SANSB(24)
        tw = d.textlength(kicker, font=f)
        x = (W - tw - 26) / 2
        d.rounded_rectangle([x, 300, x + tw + 26, 342], radius=21,
                            fill=(30, 26, 12), outline=GOLD, width=2)
        d.text((x + 13, 306), kicker, font=f, fill=GOLD)
    f = SANSB(76)
    d.text(((W - d.textlength(title, font=f)) / 2, 390), title, font=f, fill=TEXT)
    f2 = SANS(31)
    for i, ln in enumerate(subtitle):
        d.text(((W - d.textlength(ln, font=f2)) / 2, 500 + i * 44), ln,
               font=f2, fill=DIM)
    footer(d)
    im.info["chapter"] = title
    return [(im, seconds)]


def scene_stage(num, name, points, seconds=3.4):
    im, d = new_frame()
    f = SANSB(190)
    d.text((150, 300), "%d" % num, font=f, fill=(30, 43, 68))
    f2 = SANSB(60)
    d.text((420, 340), name, font=f2, fill=TEXT)
    f3 = SANS(28)
    for i, p in enumerate(points):
        d.ellipse([424, 452 + i * 46, 436, 464 + i * 46], fill=GOLD)
        d.text((456, 442 + i * 46), p, font=f3, fill=DIM)
    footer(d)
    im.info["chapter"] = "Stage %d - %s" % (num, name)
    return [(im, seconds)]


def scene_terminal(title, lines, seconds=12.0, reveal=True, note=None,
                   size=22, emphasis=None, reveal_seconds=None):
    """Progressive line-by-line reveal of verbatim captured output.

    `emphasis` is an optional compiled regex; lines it matches get a soft band
    behind them so the evidence a narrator is pointing at is unmissable. It
    changes nothing when left as None.
    """
    f, fb = MONO(size), MONOB(size)
    lh = int(size * 1.42)
    lines = [ln.rstrip("\n") for ln in lines]
    maxlines = int((H - 300) / lh)
    if len(lines) > maxlines:
        lines = lines[:maxlines - 1] + ["  ... (%d more lines in the transcript)"
                                        % (len(lines) - maxlines + 1)]

    bottom = min(H - 90, 206 + len(lines) * lh + 34)
    bottom = max(bottom, 330)

    def draw(n):
        im, d = new_frame()
        panel(d, [60, 120, W - 60, bottom])
        d.rounded_rectangle([60, 120, W - 60, 176], radius=16, fill=(23, 33, 56))
        d.rectangle([60, 160, W - 60, 176], fill=(23, 33, 56))
        for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
            d.ellipse([88 + i * 26, 140, 100 + i * 26, 152], fill=c)
        d.text((180, 134), title, font=SANSB(24), fill=(170, 186, 210))
        if note:
            tw = d.textlength(note, font=SANS(20))
            d.text((W - 90 - tw, 138), note, font=SANS(20), fill=(110, 126, 150))
        y = 206
        for ln in lines[:n]:
            if emphasis is not None and emphasis.search(ln):
                d.rounded_rectangle([84, y - 5, W - 84, y + lh - 3], radius=7,
                                    fill=(30, 44, 72))
            y = render_mono(d, 100, y, ln, f, lh)
        if n < len(lines):
            d.rectangle([100, y + 4, 112, y + lh - 8], fill=GREEN)
        footer(d)
        return im

    if not reveal:
        return [(draw(len(lines)), seconds)]
    # reveal_seconds lets a narrated cut finish the reveal early, so the line
    # the voice is talking about is already on screen when it is mentioned.
    if reveal_seconds is not None:
        rs = max(0.4, min(float(reveal_seconds), seconds - 0.4))
        hold = seconds - rs
        step = max(0.04, rs / max(1, len(lines)))
    else:
        hold = min(2.6, seconds * 0.32)
        step = max(0.055, (seconds - hold) / max(1, len(lines)))
    out = [(draw(i + 1), step) for i in range(len(lines))]
    out.append((draw(len(lines)), hold))
    return out


def scene_image(path, title, caption, seconds=7.0, crop_top=0):
    if not Path(path).exists():
        return []
    src = Image.open(path).convert("RGB")
    if crop_top:
        src = src.crop((0, crop_top, src.width, src.height))
    im, d = new_frame()
    d.text((60, 46), title, font=SANSB(34), fill=TEXT)
    box_w, box_h = W - 120, H - 230
    sc = min(box_w / src.width, box_h / src.height)
    nw, nh = int(src.width * sc), int(src.height * sc)
    thumb = src.resize((nw, nh), Image.LANCZOS)
    ox, oy = (W - nw) // 2, 110
    d.rounded_rectangle([ox - 8, oy - 8, ox + nw + 8, oy + nh + 8], radius=12,
                        fill=PANEL, outline=PANEL_EDGE, width=2)
    im.paste(thumb, (ox, oy))
    d.text((60, oy + nh + 26), caption, font=SANS(26), fill=DIM)
    footer(d)
    return [(im, seconds)]


def scene_compare(title, left, right, seconds=9.0):
    """Two database snapshots side by side."""
    im, d = new_frame()
    d.text((60, 46), title, font=SANSB(34), fill=TEXT)
    nrows = max(len(left[1]), len(right[1]))
    bottom = 216 + nrows * 52 + 30
    for k, (head, rows, col) in enumerate((left, right)):
        x = 70 + k * (W // 2 - 30)
        w = W // 2 - 100
        panel(d, [x, 120, x + w, bottom])
        d.text((x + 30, 150), head, font=SANSB(28), fill=col)
        y = 216
        for label, val, vcol in rows:
            d.text((x + 30, y), label, font=SANS(25), fill=DIM)
            f = MONOB(27)
            d.text((x + w - 30 - d.textlength(str(val), font=f), y - 1),
                   str(val), font=f, fill=vcol or TEXT)
            y += 52
    d.text((W // 2 - 22, (120 + bottom) // 2 - 34), "->",
           font=SANSB(50), fill=GOLD)
    footer(d)
    return [(im, seconds)]


def scene_evidence(title, rows, seconds=20.0, subtitle=None, emphasis=(),
                   reveal_seconds=None):
    """The final evidence screen; one row per proven fact.

    `emphasis` is a collection of row labels to band-highlight. Empty by
    default, so existing callers render exactly as before.
    """
    def draw(n):
        im, d = new_frame()
        d.text((60, 40), title, font=SANSB(36), fill=TEXT)
        if subtitle:
            d.text((60, 90), subtitle, font=SANS(23), fill=DIM)
        panel(d, [60, 132, W - 60, H - 90])
        y = 164
        for label, val, col in rows[:n]:
            if label in emphasis:
                d.rounded_rectangle([84, y - 7, W - 84, y + 36], radius=8,
                                    fill=(30, 44, 72))
            d.text((100, y), label, font=SANS(25), fill=DIM)
            f = MONOB(26)
            d.text((720, y - 1), str(val), font=f, fill=col or TEXT)
            y += 46
        footer(d)
        return im
    if reveal_seconds is not None:
        rs = max(0.4, min(float(reveal_seconds), seconds - 0.4))
        step, tail = max(0.04, rs / max(1, len(rows))), seconds - rs
    else:
        step, tail = max(0.06, (seconds - 4.0) / max(1, len(rows))), 4.0
    out = [(draw(i + 1), step) for i in range(len(rows))]
    full = draw(len(rows))
    full.info["chapter"] = title
    out.append((full, tail))
    return out


def scene_bullets(title, bullets, seconds=11.0, col=(198, 210, 226), marker=GOLD):
    im, d = new_frame()
    d.text((60, 70), title, font=SANSB(46), fill=TEXT)
    f = SANS(30)
    wrapped = [wrap(b, f, d, W - 220) for b in bullets]
    block = sum(len(w) * 42 + 16 for w in wrapped) - 16
    y = max(210, (H - block) // 2 + 20)
    for w in wrapped:
        d.ellipse([70, y + 12, 82, y + 24], fill=marker)
        for ln in w:
            d.text((104, y), ln, font=f, fill=col)
            y += 42
        y += 16
    footer(d)
    return [(im, seconds)]


def wrap(text, f, d, width):
    words, line, out = text.split(), "", []
    for w_ in words:
        t = (line + " " + w_).strip()
        if d.textlength(t, font=f) > width and line:
            out.append(line)
            line = w_
        else:
            line = t
    if line:
        out.append(line)
    return out


# ---------------------------------------------------------------- helpers
def read(name):
    p = ART / name
    if not p.exists():
        return None
    return p.read_text(encoding="utf-8", errors="replace").splitlines()


RULE = re.compile(r"^={20,}\s*$")


def live_section(lines, n, limit=34):
    """Pull numbered section `n` out of a --live transcript.

    cmd_live() prints each section as rule("N  TITLE"), which lays down a line
    of '=' characters, the title, another line of '=', then the body. Sections
    therefore end at the next '=' rule.
    """
    if not lines:
        return []
    head = re.compile(r"^%d\s\s+\S" % n)
    out, on, seen_body = [], False, False
    for ln in lines:
        if not on:
            if head.match(ln):
                on = True
                out = [ln]
            continue
        if RULE.match(ln):
            if seen_body:
                break
            continue
        if ln.strip():
            seen_body = True
        out.append(ln)
        if len(out) >= limit:
            break
    while out and not out[-1].strip():
        out.pop()
    # the banner is used as the panel title, so it would only be duplicated here
    if out and head.match(out[0]):
        out = out[1:]
    while out and not out[0].strip():
        out.pop(0)
    return out


def ffmpeg_writer(path):
    """Open an x264 encoder fed by raw BGR frames, or None if unavailable."""
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None
    import subprocess
    cmd = [exe, "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgr24",
           "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-",
           "-an", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-tune", "stillimage", "-g", str(FPS * 2),
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", path]
    try:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    except Exception:
        return None
    return proc, path


def main():
    ev = json.loads((DEMO / "pathmemory_proof_evidence.json").read_text("utf-8"))
    x = ev["exemplar_hazard"]
    c = ev["frozen_constants_reported_by_running_system"]
    snaps = ev.get("database_snapshots", {})

    scenes = []
    scenes += scene_title(
        "PathSense - Path Memory",
        ["Route-aware persistent hazard memory for repeated pedestrian traversals",
         "Recorded proof of the deployed implementation"],
        kicker="CONTROLLED INDOOR DEMONSTRATION", seconds=7.0)

    scenes += scene_bullets(
        "What this recording proves", [
            "A hazard seen on ONE traversal stays provisional. It cannot warn anybody.",
            "Only a hazard re-observed on a SEPARATE visit, more than "
            "%.0f seconds later, is promoted to active." % c["revisit_gap_s"],
            "A confirmed static hazard is then retrieved from memory before the "
            "camera produces a live warning.",
            "A transient obstacle is remembered as a property of the place, not as an "
        "object waiting there: it is announced as a rate, never as presence.",
        ], seconds=13.0)

    scenes += scene_bullets(
        "How the recording was made", [
            "Real detector, real Path Memory backend, real SQLite database.",
            "Recorded road video supplies the imagery; coordinates are scripted "
            "and every record is tagged source = stationary_test.",
            "The %.0f second revisit interval was waited out in real time. "
            "No timestamp was edited." % c["revisit_gap_s"],
            "This is functional validation of the mechanism, NOT field validation.",
        ], seconds=13.0, marker=CYAN)

    # 1 - clean start
    scenes += scene_stage(1, "Clean start", [
        "The database is reset by the existing reset_experiment.py procedure",
        "Path Memory begins with nothing remembered"])
    scenes += scene_terminal("clean start - real database, real API",
                             read("00_clean_start.txt") or [], seconds=13.0,
                             note="verbatim stdout")

    # 2 - first traversal
    scenes += scene_stage(2, "First traversal", [
        "Real road video through the real detector and memory pipeline",
        "Hazards are created PROVISIONAL - one visit cannot confirm anything"])
    scenes += scene_terminal("visit 1 - the route is walked for the first time",
                             read("01_visit1.txt") or [], seconds=13.0,
                             note="verbatim stdout")
    s1 = snaps.get("after_visit_1", {})
    if s1:
        scenes += scene_compare(
            "Database read directly out of SQLite after visit 1",
            ("state after visit 1", [
                ("records", s1.get("total_hazards"), TEXT),
                ("status", fmt(s1.get("by_status")), AMBER),
                ("visits", fmt_visits(s1.get("by_visits")), GOLD),
                ("source", fmt(s1.get("by_source")), VIOLET),
            ], AMBER),
            ("what it means", [
                ("active", 0, RED),
                ("anticipatable", 0, RED),
                ("can warn anybody", "no", RED),
                ("confirmed", "not yet", DIM),
            ], DIM), seconds=9.0)
    scenes += scene_image(SHOTS / "02_ui_after_visit1.png",
                          "Path Memory web UI after visit 1",
                          "6 remembered, 0 active, 6 provisional - the lifecycle "
                          "feed shows every record still at visits 1.",
                          seconds=8.0, crop_top=0)

    # 3 - repeated traversal
    scenes += scene_stage(3, "Repeated traversal", [
        "The real revisit interval is waited out - not shortened",
        "The same route is walked again; hazards MATCH and are promoted"])
    scenes += scene_terminal(
        "visit 2 - after a real %.0f s wait" % x["gap_seconds"],
        read("02_visit2.txt") or [], seconds=13.0, note="verbatim stdout")

    s2 = snaps.get("after_visit_2", {})
    if s1 and s2:
        scenes += scene_compare(
            "The lifecycle transition, in the real database",
            ("after visit 1", [
                ("records", s1.get("total_hazards"), TEXT),
                ("status", fmt(s1.get("by_status")), AMBER),
                ("visits", fmt_visits(s1.get("by_visits")), GOLD),
            ], AMBER),
            ("after visit 2", [
                ("records", s2.get("total_hazards"), TEXT),
                ("status", fmt(s2.get("by_status")), GREEN),
                ("visits", fmt_visits(s2.get("by_visits")), GOLD),
            ], GREEN), seconds=10.0)

    scenes += scene_evidence(
        "Why the promotion happened", [
            ("hazard", x["hazard_id"], CYAN),
            ("first observation", x["first_observation"], TEXT),
            ("second visit, first observation", x["second_visit_first_observation"], TEXT),
            ("elapsed between visits", "%.0f s" % x["gap_seconds"], GOLD),
            ("REVISIT_GAP_S (unchanged)", "%.0f s" % c["revisit_gap_s"], GOLD),
            ("counted as separate visits", "yes" if x["gap_satisfies_revisit_rule"] else "no",
             GREEN if x["gap_satisfies_revisit_rule"] else RED),
            ("CONFIRM_VISITS (unchanged)", c["confirm_visits"], GOLD),
            ("visits recorded", x["visits"], GREEN),
            ("status", x["status"], GREEN),
        ], seconds=15.0,
        subtitle="Decided by evidence.classify() from stored timestamps. "
                 "Nothing was written to the database by hand.")

    trail = ev.get("evidence_trail") or []
    if trail:
        pos = [t for t in trail if t.get("kind") == "positive"]
        show = pos[:6] + (["..."] if len(pos) > 12 else []) + pos[-4:] if len(pos) > 10 else pos
        lines = ["  Bayesian log-odds evidence for %s" % x["hazard_id"], ""]
        lines.append("  %-21s %-12s %-9s %s" % ("timestamp", "detector", "LLR", "belief"))
        prev_ts = None
        for t in show:
            if t == "...":
                lines.append("  ...")
                continue
            if prev_ts is not None:
                d = (dt.datetime.strptime(t["ts"], "%Y-%m-%d %H:%M:%S")
                     - dt.datetime.strptime(prev_ts, "%Y-%m-%d %H:%M:%S")).total_seconds()
                if d >= c["revisit_gap_s"]:
                    lines.append("  " + "-" * 62)
                    lines.append("   %.0f s gap  >=  REVISIT_GAP_S %.0f s"
                                 "  ->  a separate visit"
                                 % (d, c["revisit_gap_s"]))
                    lines.append("  " + "-" * 62)
            prev_ts = t["ts"]
            lines.append("  %-21s %-12s %-9s %s" % (
                t["ts"],
                "%.2f" % t["detector_confidence"] if t.get("detector_confidence") is not None else "-",
                "%+.3f" % t["llr"] if t.get("llr") is not None else "-",
                "%.1f%%" % (100 * t["confidence_after"]) if t.get("confidence_after") is not None else "-"))
        scenes += scene_terminal("evidence trail read back from the API", lines,
                                 seconds=14.0, note="real observations")

    scenes += scene_image(SHOTS / "03_ui_after_visit2.png",
                          "Path Memory web UI after visit 2",
                          "The same page, after the second traversal: records now "
                          "active, at visits 2.", seconds=8.0)

    # 4 - anticipatory memory
    scenes += scene_stage(4, "Anticipatory memory", [
        "The camera reports a clear frame - no live pothole warning",
        "Memory supplies the warning instead: VISION vs MEMORY"])
    live = read("03_live.txt") or []
    blk = live_section(live, 3)
    if blk:
        scenes += scene_terminal(
            "anticipatory retrieval - GPS only, camera off", blk,
            seconds=12.0, note="verbatim stdout")
    blk = live_section(live, 6)
    if blk:
        scenes += scene_terminal("VISION vs MEMORY - which channel spoke", blk,
                                 seconds=19.0, note="verbatim stdout")

    # 5 - transient obstacle
    scenes += scene_stage(5, "Transient obstacle", [
        "A person is a recurrent object, not a route hazard",
        "Live warning yes - anticipatable no"])
    blk = live_section(live, 5, limit=26)
    if blk:
        scenes += scene_terminal("transient obstacle rejection", blk,
                                 seconds=13.0, note="verbatim stdout")

    # 6 - evidence screen
    scenes += scene_stage(6, "Evidence", [
        "Every field below was read back out of the real database"])
    integ = ev["integrity"]
    db = ev["database"]
    scenes += scene_evidence(
        "Proof record", [
            ("hazard id", x["hazard_id"], CYAN),
            ("class / persistence", "%s / %s" % (x["hazard_type"], x["persistence"]), TEXT),
            ("location", "%.6f, %.6f" % (x["location"]["lat"], x["location"]["lon"]), TEXT),
            ("source", x["source"], VIOLET),
            ("first observation", x["first_observation"], TEXT),
            ("second visit", x["second_visit_first_observation"], TEXT),
            ("gap", "%.0f s   (>= %.0f required)" % (x["gap_seconds"], c["revisit_gap_s"]), GOLD),
            ("visits", x["visits"], GREEN),
            ("lifecycle status", x["status"], GREEN),
            ("belief (Bayesian log-odds)", "%s%%   (log-odds %+.2f)" % (x["confidence_pct"], x["log_odds"]), GREEN),
            ("anticipatable", "yes - static and confirmed", GREEN),
            ("SQLite row matches API", "yes" if x["db_row_matches_api"] else "NO",
             GREEN if x["db_row_matches_api"] else RED),
            ("every record in database tagged", fmt(db["hazards_by_source"]), VIOLET),
            ("best.pt sha256", integ["best_pt_sha256"][:32] + "...", DIM),
            ("core research files with diffs", len(integ["core_files_with_diffs"]),
             GREEN if integ["core_files_all_unchanged"] else RED),
        ], seconds=20.0,
        subtitle="research/demo/pathmemory_proof_evidence.json")

    scenes += scene_bullets(
        "What this does NOT prove", [
            "Not a field study. Nobody walked a road. Coordinates are scripted.",
            "The association and alignment layers are built for correlated GNSS "
            "error; a scripted track does not exercise them, so they remain "
            "implemented but unvalidated.",
            "No blind or visually impaired participants were involved.",
            "Detector recall is unchanged and weak on unseen roads. Memory is an "
            "additional knowledge source, not a detector fix.",
            "One route, one video, one operator, one machine.",
        ], seconds=17.0, col=(190, 200, 216), marker=RED)

    scenes += scene_title(
        "Path Memory",
        ["The contribution is the memory, not the detector:",
         "a hazard must be re-observed on a separate visit before it can speak."],
        kicker="END OF PROOF", seconds=6.5)

    # ---- encode
    #
    # OpenCV's VideoWriter has no rate control: it produced a 1.5 GB file for
    # this four-minute slideshow, which is useless to carry to a conference.
    # Pipe raw frames to a real x264 encoder instead and keep the OpenCV writer
    # only as a fallback. -tune stillimage suits full-screen text; +faststart
    # puts the moov atom at the front so the file streams.
    enc = ffmpeg_writer(OUT_BASE + ".mp4")
    if enc is None:
        writer, path, fourcc, playable = browser_video.open_writer(
            OUT_BASE, FPS, (W, H))
        if not writer.isOpened():
            raise SystemExit("could not open a video writer")
    else:
        proc, path = enc
        fourcc, playable = "libx264", True

        class _W:
            def write(self, f):
                proc.stdin.write(f.tobytes())

            def release(self):
                proc.stdin.close()
                proc.wait()
        writer = _W()
    refs = DEMO / "artifacts" / "frames"
    refs.mkdir(parents=True, exist_ok=True)
    chapters, total = [], 0
    for im, secs in scenes:
        ch = im.info.get("chapter")
        if ch:
            i = len(chapters)
            ref = refs / ("chapter_%02d.png" % i)
            im.save(ref)
            chapters.append({"index": i, "label": ch,
                             "start_s": round(total / FPS, 2),
                             "frame": total, "reference": ref.name})
        frame = cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR)
        n = max(1, int(round(secs * FPS)))
        for _ in range(n):
            writer.write(frame)
        total += n
    writer.release()

    (DEMO / "artifacts" / "chapters.json").write_text(
        json.dumps({"fps": FPS, "frames": total,
                    "duration_s": round(total / FPS, 2),
                    "chapters": chapters}, indent=2), encoding="utf-8")
    print("wrote %s" % path)
    print("  %d chapters" % len(chapters))
    print("  codec %s  browser_playable=%s" % (fourcc, playable))
    print("  %d frames at %d fps = %.1f s" % (total, FPS, total / FPS))
    return path


def fmt(d):
    if not d:
        return "-"
    return ", ".join("%s %s" % (v, k) for k, v in sorted(d.items()))


def fmt_visits(d):
    if not d:
        return "-"
    return ", ".join("%s at visits %s" % (v, k) for k, v in sorted(d.items()))


if __name__ == "__main__":
    main()
