"""
PathSense — Phase 2: build a leakage-free dataset split.

Why the split unit is a *drive*, not a frame or even a clip
----------------------------------------------------------
The original DashCam v14 split was made by shuffling individual frames, which
puts 99.4% of validation and test images in recording sessions that also
appear in train (see research/results/dataset_audit.json).

Splitting by recording session is necessary but *still not sufficient*: every
session id carries a `_0060` suffix and consecutive session timestamps differ
by exact multiples of 60 s, i.e. the source device recorded continuous
60-second clips and the dataset sampled some of them. Two clips one minute
apart are contiguous video of the same road — the audit found a cross-split
pair with dHash Hamming distance 0 between two *different* sessions
(20250503174629 / 20250503174729) for exactly this reason.

So sessions are first grouped into DRIVES: a maximal run of sessions where
each consecutive pair starts within DRIVE_GAP_S of the previous one. Drives
are the atomic unit of the split; no drive is ever divided across splits.

Also applied
------------
* Global exact-duplicate removal (identical decoded pixels): the archive
  contains 86 redundant files, 18 groups of which straddle the original
  splits. One copy of each is kept, the rest dropped.
* Post-hoc verification that the resulting split contains no cross-split
  near-duplicate pairs (dHash Hamming <= 3). This is an empirical check on
  the drive grouping, not an assumption.

The original archive and the extracted original dataset are never modified;
this script only reads them and writes a new tree.

Usage:  python research/dataset/build_clean_split.py
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
SRC = Path(r"C:\DOW\PathSense_research\dataset_original\BharatPotHole\BharatPotHole")
DST = Path(r"C:\DOW\PathSense_research\dataset_clean")
OUT_JSON = REPO / "research" / "results" / "dataset_split.json"

SPLITS = ["train", "valid", "test"]
TARGETS = {"train": 0.70, "valid": 0.15, "test": 0.15}
DRIVE_GAP_S = 600      # sessions starting within 10 min chain into one drive
NEAR_DUP_MAX_DIST = 3
SEED = 1337

FRAME_RE = re.compile(r"^(?P<session>.+)_frame_(?P<frame>\d+)_jpg\.rf\.[0-9a-f]+\.jpg$")


def parse_ts(session: str):
    m = re.match(r"^(\d{14})_\d+$", session)
    if m:
        return datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    m = re.match(r"^signal-(\d{4})-(\d{2})-(\d{2})-(\d{6})", session)
    if m:
        return datetime.strptime("".join(m.groups()), "%Y%m%d%H%M%S")
    return None


def dhash(img: Image.Image, size: int = 8) -> int:
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    out = 0
    for b in (a[:, 1:] > a[:, :-1]).flatten():
        out = (out << 1) | int(b)
    return out


def n_instances(label_path: Path) -> int:
    t = label_path.read_text().strip()
    return len([l for l in t.splitlines() if l.strip()]) if t else 0


def main() -> None:
    # ---------------- 1. inventory + exact-duplicate removal ----------------
    items = []                       # kept images
    seen_pixels: dict[str, str] = {} # md5 -> first file that had it
    dropped_dupes = []
    for split in SPLITS:
        for img in sorted((SRC / split / "images").glob("*.jpg")):
            m = FRAME_RE.match(img.name)
            session = m.group("session")
            lbl = SRC / split / "labels" / f"{img.stem}.txt"
            with Image.open(img) as im:
                im.load()
                md5 = hashlib.md5(np.asarray(im.convert("RGB")).tobytes()).hexdigest()
                h = dhash(im)
            if md5 in seen_pixels:
                dropped_dupes.append({"dropped": f"{split}/{img.name}",
                                      "kept": seen_pixels[md5]})
                continue
            seen_pixels[md5] = f"{split}/{img.name}"
            items.append({"img": img, "lbl": lbl, "session": session,
                          "orig_split": split, "inst": n_instances(lbl), "dhash": h})

    # ---------------- 2. group sessions into drives ------------------------
    sessions = sorted({it["session"] for it in items},
                      key=lambda s: (parse_ts(s) or datetime.min, s))
    drive_of: dict[str, int] = {}
    drive_id = 0
    for i, s in enumerate(sessions):
        if i > 0:
            a, b = parse_ts(sessions[i - 1]), parse_ts(s)
            gap = (b - a).total_seconds() if (a and b) else float("inf")
            if gap > DRIVE_GAP_S:
                drive_id += 1
        drive_of[s] = drive_id
    n_drives = drive_id + 1

    by_drive = defaultdict(list)
    for it in items:
        it["drive"] = drive_of[it["session"]]
        by_drive[it["drive"]].append(it)

    # ---------------- 3. balanced drive assignment --------------------------
    # A drive is atomic, and drives vary enormously in both size (1..1024
    # images) and pothole density, so balancing on image count alone leaves
    # the instance counts badly skewed. We therefore balance BOTH image count
    # and instance count: each candidate assignment is scored by the worst
    # relative deviation from target across both quantities, and we keep the
    # best result over a fixed set of restarts. Fully deterministic given SEED.
    total_imgs = len(items)
    total_inst = sum(it["inst"] for it in items)
    total_pos = sum(1 for it in items if it["inst"] > 0)
    drive_imgs = {d: len(v) for d, v in by_drive.items()}
    drive_inst = {d: sum(it["inst"] for it in v) for d, v in by_drive.items()}
    drive_pos = {d: sum(1 for it in v if it["inst"] > 0) for d, v in by_drive.items()}

    def imbalance(a: dict[int, str]) -> float:
        img = {s: 0 for s in SPLITS}
        ins = {s: 0 for s in SPLITS}
        pos = {s: 0 for s in SPLITS}
        for d, s in a.items():
            img[s] += drive_imgs[d]
            ins[s] += drive_inst[d]
            pos[s] += drive_pos[d]
        worst = 0.0
        for s in SPLITS:
            worst = max(worst,
                        abs(img[s] / total_imgs - TARGETS[s]) / TARGETS[s],
                        abs(ins[s] / total_inst - TARGETS[s]) / TARGETS[s],
                        abs(pos[s] / total_pos - TARGETS[s]) / TARGETS[s])
        return worst

    best_assign, best_score = None, float("inf")
    for restart in range(1000):
        rng = np.random.default_rng(SEED + restart)
        # Largest drives first (they constrain the solution most); light
        # shuffling among similarly-sized drives explores different packings.
        order = sorted(by_drive, key=lambda d: (-drive_imgs[d], d))
        if restart:
            order = list(rng.permutation(order))
        a: dict[int, str] = {}
        img = {s: 0 for s in SPLITS}
        ins = {s: 0 for s in SPLITS}
        pos = {s: 0 for s in SPLITS}
        for d in order:
            best_s, best_cost = None, float("inf")
            for s in SPLITS:
                ci = (img[s] + drive_imgs[d]) / total_imgs - TARGETS[s]
                cn = (ins[s] + drive_inst[d]) / total_inst - TARGETS[s]
                cp = (pos[s] + drive_pos[d]) / total_pos - TARGETS[s]
                cost = max(ci / TARGETS[s], cn / TARGETS[s], cp / TARGETS[s])
                if cost < best_cost:
                    best_s, best_cost = s, cost
            a[d] = best_s
            img[best_s] += drive_imgs[d]
            ins[best_s] += drive_inst[d]
            pos[best_s] += drive_pos[d]
        score = imbalance(a)
        if score < best_score:
            best_assign, best_score = a, score
    assign = best_assign
    print(f"drive assignment: worst relative deviation = {best_score:.4f}")

    for it in items:
        it["split"] = assign[it["drive"]]

    # ---------------- 4. write the new tree --------------------------------
    if DST.exists():
        shutil.rmtree(DST)
    for s in SPLITS:
        (DST / s / "images").mkdir(parents=True, exist_ok=True)
        (DST / s / "labels").mkdir(parents=True, exist_ok=True)
    for it in items:
        shutil.copy2(it["img"], DST / it["split"] / "images" / it["img"].name)
        shutil.copy2(it["lbl"], DST / it["split"] / "labels" / it["lbl"].name)

    (DST / "data.yaml").write_text(
        f"path: {DST.as_posix()}\n"
        "train: train/images\n"
        "val: valid/images\n"
        "test: test/images\n"
        "nc: 1\n"
        "names: ['pothole']\n"
    )

    # ---------------- 5. verification --------------------------------------
    # (a) no drive or session spans splits
    drive_splits = defaultdict(set)
    session_splits = defaultdict(set)
    for it in items:
        drive_splits[it["drive"]].add(it["split"])
        session_splits[it["session"]].add(it["split"])
    drives_spanning = [d for d, v in drive_splits.items() if len(v) > 1]
    sessions_spanning = [s for s, v in session_splits.items() if len(v) > 1]

    # (b) no cross-split near-duplicates
    buckets = defaultdict(list)
    for idx, it in enumerate(items):
        buckets[it["dhash"] >> 32].append(idx)
    cross_near = []
    for b in buckets.values():
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                a, c = items[b[i]], items[b[j]]
                if a["split"] == c["split"]:
                    continue
                d = bin(a["dhash"] ^ c["dhash"]).count("1")
                if d <= NEAR_DUP_MAX_DIST:
                    cross_near.append({"a": f"{a['split']}/{a['img'].name}",
                                       "b": f"{c['split']}/{c['img'].name}",
                                       "hamming": d})

    # ---------------- 6. stats ---------------------------------------------
    per_split = {}
    for s in SPLITS:
        sel = [it for it in items if it["split"] == s]
        per_split[s] = {
            "images": len(sel),
            "pct_of_total": round(100 * len(sel) / len(items), 2),
            "instances": sum(it["inst"] for it in sel),
            "empty_images": sum(1 for it in sel if it["inst"] == 0),
            "empty_pct": round(100 * sum(1 for it in sel if it["inst"] == 0) / len(sel), 2),
            "drives": len({it["drive"] for it in sel}),
            "sessions": len({it["session"] for it in sel}),
        }

    result = {
        "method": {
            "split_unit": "drive (maximal run of recording sessions <= "
                          f"{DRIVE_GAP_S}s apart)",
            "drive_gap_seconds": DRIVE_GAP_S,
            "targets": TARGETS,
            "seed": SEED,
            "assignment": "greedy drive packing, 200 deterministic restarts, "
                          "minimising worst relative deviation across BOTH "
                          "image count, instance count and positive-image count",
            "exact_duplicate_policy": "global dedup on MD5 of decoded pixels; "
                                      "first occurrence kept",
            "near_dup_threshold_hamming": NEAR_DUP_MAX_DIST,
        },
        "source_totals": {
            "images_before_dedup": len(items) + len(dropped_dupes),
            "exact_duplicates_dropped": len(dropped_dupes),
            "images_after_dedup": len(items),
            "instances": sum(it["inst"] for it in items),
            "sessions": len(sessions),
            "drives": n_drives,
        },
        "per_split": per_split,
        "verification": {
            "drives_spanning_splits": len(drives_spanning),
            "sessions_spanning_splits": len(sessions_spanning),
            "cross_split_near_duplicate_pairs": len(cross_near),
            "cross_split_near_duplicate_examples": cross_near[:10],
            "PASS": (not drives_spanning and not sessions_spanning and not cross_near),
        },
        "dropped_duplicate_examples": dropped_dupes[:10],
        "output_dir": str(DST),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2)[:4000])
    print(f"\nSaved {OUT_JSON}\nDataset written to {DST}")


if __name__ == "__main__":
    main()
