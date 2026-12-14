"""
PathSense — Phase 1: dataset forensics on the original DashCam v14 archive.

Reads the extracted original dataset (never writes to it) and checks:
  * image integrity (openable, dimensions, mode)
  * label validity (field count, class ids, coords in range, degenerate boxes)
  * missing / orphan labels
  * exact duplicates (MD5 of decoded pixels, so Roboflow re-exports of the
    same frame under different hashes are caught)
  * near duplicates (dHash Hamming distance <= NEAR_DUP_MAX_DIST)
  * recording-session composition and cross-split session leakage

Outputs research/results/dataset_audit.json. Pure analysis: no file in the
dataset is created, modified or deleted.

Usage:  python research/dataset/audit_dataset.py
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
DATASET_ROOT = Path(r"C:\DOW\PathSense_research\dataset_original\BharatPotHole\BharatPotHole")
OUT_PATH = REPO / "research" / "results" / "dataset_audit.json"
SPLITS = ["train", "valid", "test"]
NEAR_DUP_MAX_DIST = 3  # Hamming distance on a 64-bit dHash

# `<session>_frame_<n>_jpg.rf.<hash>.jpg`; sessions look like
# `20250501091922_0060` or `signal-2025-06-25-151313`.
FRAME_RE = re.compile(r"^(?P<session>.+)_frame_(?P<frame>\d+)_jpg\.rf\.(?P<hash>[0-9a-f]+)\.jpg$")


def parse_name(fname: str):
    m = FRAME_RE.match(fname)
    if not m:
        return None
    return m.group("session"), int(m.group("frame")), m.group("hash")


def dhash(img: Image.Image, size: int = 8) -> int:
    """64-bit difference hash — robust to compression, sensitive to content."""
    g = img.convert("L").resize((size + 1, size), Image.LANCZOS)
    a = np.asarray(g, dtype=np.int16)
    bits = (a[:, 1:] > a[:, :-1]).flatten()
    out = 0
    for b in bits:
        out = (out << 1) | int(b)
    return out


def parse_label(path: Path):
    """Return (rows, n_polygon, problems) where rows are (cls, cx, cy, w, h).

    The dataset mixes two YOLO label formats. Most lines are boxes
    (`cls cx cy w h`, 5 fields). A minority are segmentation polygons
    (`cls x1 y1 x2 y2 ...`, an odd field count >= 7), which Ultralytics'
    detection loader silently converts to their enclosing box via
    segments2boxes(). We do the same conversion here so the counts match
    what the model actually trained on.
    """
    rows, problems = [], []
    n_polygon = 0
    text = path.read_text().strip()
    if not text:
        return rows, n_polygon, problems  # legitimately empty = background image
    for lineno, line in enumerate(text.splitlines(), 1):
        parts = line.split()
        if len(parts) != 5:
            # polygon: class id followed by an even number of coords (>= 3 points)
            if len(parts) >= 7 and len(parts) % 2 == 1:
                try:
                    cls = int(parts[0])
                    coords = [float(p) for p in parts[1:]]
                except ValueError:
                    problems.append(f"{path.name}:{lineno} non-numeric polygon coord")
                    continue
                xs, ys = coords[0::2], coords[1::2]
                cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
                w, h = max(xs) - min(xs), max(ys) - min(ys)
                n_polygon += 1
                if cls != 0:
                    problems.append(f"{path.name}:{lineno} unexpected class id {cls}")
                if w <= 0 or h <= 0:
                    problems.append(f"{path.name}:{lineno} degenerate polygon bbox")
                if not all(0.0 <= v <= 1.0 for v in coords):
                    problems.append(f"{path.name}:{lineno} polygon coord outside [0,1]")
                rows.append((cls, cx, cy, w, h))
            else:
                problems.append(f"{path.name}:{lineno} unparseable: {len(parts)} fields")
            continue
        try:
            cls = int(parts[0])
            cx, cy, w, h = (float(p) for p in parts[1:])
        except ValueError:
            problems.append(f"{path.name}:{lineno} non-numeric field")
            continue
        if cls != 0:
            problems.append(f"{path.name}:{lineno} unexpected class id {cls} (dataset is nc=1)")
        for nm, v in (("cx", cx), ("cy", cy), ("w", w), ("h", h)):
            if not (0.0 <= v <= 1.0):
                problems.append(f"{path.name}:{lineno} {nm}={v} outside [0,1]")
        if w <= 0 or h <= 0:
            problems.append(f"{path.name}:{lineno} degenerate box w={w} h={h}")
        # box must not extend beyond the image
        if cx - w / 2 < -1e-6 or cx + w / 2 > 1 + 1e-6 or cy - h / 2 < -1e-6 or cy + h / 2 > 1 + 1e-6:
            problems.append(f"{path.name}:{lineno} box extends outside image bounds")
        rows.append((cls, cx, cy, w, h))
    return rows, n_polygon, problems


def main() -> None:
    records = []          # one dict per image
    problems: list[str] = []
    pixel_md5 = defaultdict(list)   # md5(decoded pixels) -> [record index]
    hashes: list[tuple[int, int]] = []  # (dhash, record index)
    resolutions = Counter()
    modes = Counter()

    for split in SPLITS:
        img_dir = DATASET_ROOT / split / "images"
        lbl_dir = DATASET_ROOT / split / "labels"
        img_files = sorted(img_dir.glob("*.jpg"))
        label_files = {p.stem for p in lbl_dir.glob("*.txt")}

        for img_path in img_files:
            stem = img_path.stem
            rec = {"split": split, "file": img_path.name, "stem": stem}

            parsed = parse_name(img_path.name)
            if parsed is None:
                problems.append(f"{split}/{img_path.name}: filename does not match expected pattern")
                rec["session"], rec["frame"] = None, None
            else:
                rec["session"], rec["frame"], _ = parsed

            try:
                with Image.open(img_path) as im:
                    im.load()                       # forces full decode: catches truncation
                    rec["width"], rec["height"] = im.size
                    resolutions[f"{im.size[0]}x{im.size[1]}"] += 1
                    modes[im.mode] += 1
                    arr = np.asarray(im.convert("RGB"))
                    pixel_md5[hashlib.md5(arr.tobytes()).hexdigest()].append(len(records))
                    hashes.append((dhash(im), len(records)))
                rec["readable"] = True
            except Exception as exc:                # noqa: BLE001 - report any decode failure
                rec["readable"] = False
                problems.append(f"{split}/{img_path.name}: unreadable image ({exc})")

            lbl_path = lbl_dir / f"{stem}.txt"
            if not lbl_path.exists():
                problems.append(f"{split}/{stem}: MISSING label file")
                rec["n_instances"] = None
            else:
                rows, n_poly, probs = parse_label(lbl_path)
                problems.extend(f"{split}/{p}" for p in probs)
                rec["n_instances"] = len(rows)
                rec["n_polygon"] = n_poly
                label_files.discard(stem)

            records.append(rec)

        for orphan in sorted(label_files):
            problems.append(f"{split}/{orphan}.txt: orphan label with no matching image")

    # ---- exact duplicates (identical decoded pixels) -----------------------
    exact_groups = [idxs for idxs in pixel_md5.values() if len(idxs) > 1]
    n_exact_dup_files = sum(len(g) - 1 for g in exact_groups)
    exact_cross_split = 0
    for g in exact_groups:
        if len({records[i]["split"] for i in g}) > 1:
            exact_cross_split += 1

    # ---- near duplicates ---------------------------------------------------
    # Bucket by the top 32 bits so we only compare plausible candidates; then
    # confirm with full 64-bit Hamming distance.
    buckets = defaultdict(list)
    for h, idx in hashes:
        buckets[h >> 32].append((h, idx))
    near_pairs_cross_split = 0
    near_pairs_total = 0
    near_examples = []
    for bucket in buckets.values():
        for i in range(len(bucket)):
            for j in range(i + 1, len(bucket)):
                d = bin(bucket[i][0] ^ bucket[j][0]).count("1")
                if d <= NEAR_DUP_MAX_DIST:
                    near_pairs_total += 1
                    a, b = records[bucket[i][1]], records[bucket[j][1]]
                    if a["split"] != b["split"]:
                        near_pairs_cross_split += 1
                        if len(near_examples) < 10:
                            near_examples.append(
                                {"a": f"{a['split']}/{a['file']}", "b": f"{b['split']}/{b['file']}",
                                 "hamming": d}
                            )

    # ---- session composition & leakage ------------------------------------
    sessions_by_split = {s: set() for s in SPLITS}
    per_split = {}
    for s in SPLITS:
        recs = [r for r in records if r["split"] == s]
        inst = sum(r["n_instances"] or 0 for r in recs)
        empty = sum(1 for r in recs if r["n_instances"] == 0)
        for r in recs:
            if r["session"]:
                sessions_by_split[s].add(r["session"])
        per_split[s] = {
            "images": len(recs),
            "instances": inst,
            "polygon_annotations": sum(r.get("n_polygon", 0) for r in recs),
            "empty_images": empty,
            "empty_pct": round(100 * empty / len(recs), 2) if recs else 0,
            "unique_sessions": len(sessions_by_split[s]),
        }

    train_sessions = sessions_by_split["train"]
    leakage = {}
    for s in ("valid", "test"):
        overlap = sessions_by_split[s] & train_sessions
        leaked_imgs = sum(
            1 for r in records if r["split"] == s and r["session"] in overlap
        )
        leakage[s] = {
            "sessions": len(sessions_by_split[s]),
            "sessions_also_in_train": len(overlap),
            "session_overlap_pct": round(100 * len(overlap) / len(sessions_by_split[s]), 2),
            "images_from_leaked_sessions": leaked_imgs,
            "image_leakage_pct": round(100 * leaked_imgs / per_split[s]["images"], 2),
        }

    all_sessions = set().union(*sessions_by_split.values())
    clean_sessions = sorted(all_sessions - train_sessions)

    result = {
        "dataset": {
            "local_name": "BharatPotHole",
            "real_name": "DashCam",
            "version": 14,
            "source": "Roboflow Universe",
            "url": "https://universe.roboflow.com/yolo-ewrwa/dashcam-mg6en/dataset/14",
            "license": "CC BY 4.0",
            "classes": ["pothole"],
        },
        "totals": {
            "images": len(records),
            "instances": sum(r["n_instances"] or 0 for r in records),
            "empty_images": sum(1 for r in records if r["n_instances"] == 0),
            "polygon_annotations": sum(r.get("n_polygon", 0) for r in records),
            "unique_sessions": len(all_sessions),
        },
        "per_split": per_split,
        "resolutions": dict(resolutions),
        "image_modes": dict(modes),
        "integrity": {
            "unreadable_images": sum(1 for r in records if not r.get("readable")),
            "problem_count": len(problems),
            "problems_sample": problems[:50],
        },
        "duplicates": {
            "exact_duplicate_groups": len(exact_groups),
            "exact_duplicate_extra_files": n_exact_dup_files,
            "exact_groups_spanning_splits": exact_cross_split,
            "near_duplicate_pairs_total": near_pairs_total,
            "near_duplicate_pairs_cross_split": near_pairs_cross_split,
            "near_duplicate_threshold_hamming": NEAR_DUP_MAX_DIST,
            "near_duplicate_cross_split_examples": near_examples,
        },
        "session_leakage": leakage,
        "sessions_never_in_train": clean_sessions,
        "n_sessions_never_in_train": len(clean_sessions),
    }

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(result, indent=2))

    print(json.dumps({k: v for k, v in result.items()
                      if k not in ("sessions_never_in_train",)}, indent=2))
    print(f"\nSaved {OUT_PATH}")


if __name__ == "__main__":
    main()
