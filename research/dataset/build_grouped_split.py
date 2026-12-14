"""
PathSense — Phase A: drive-count-balanced grouped split (31 / 7 / 7 drives).

Why this replaces the first clean split
---------------------------------------
The first drive-level split (research/results/dataset_split.json) balanced
image count, annotation count and positive-image count, but let the *number of
drives* fall where it may. It landed on 15 train / 20 valid / 10 test drives.
A model trained on only 15 road environments then scored 0.04-0.11 mAP@0.5 on
unseen drives, which confounds two different explanations:

    (a) the detector cannot generalise across roads, or
    (b) 15 environments is simply too few to learn from.

This split fixes the drive budget at 31 / 7 / 7 so that (b) is controlled and
(a) can be tested. Drive independence has priority over numerical balance.

Selection rule, fixed before any training
-----------------------------------------
Candidate partitions are scored ONLY on how evenly they distribute images,
annotations and positive images relative to a 70/15/15 target. No model is
trained during selection and no partition is ever chosen because it produces a
better score later. The search is a seeded random search over partitions that
already satisfy the 31/7/7 drive quota, and the best-balanced one is kept.

A structural caveat this split cannot remove
--------------------------------------------
Drive sizes are extremely skewed: the largest drive holds 14.5% of all images,
the 14 largest hold 81%, and ten drives hold three images or fewer. Fixing the
drive count therefore does not equalise the amount of road each split covers,
and a "drive" is not a constant unit of diversity. This is reported rather than
engineered away.

The original archive, the original splits and dataset_clean/ (v1) are all left
untouched; this writes a new tree.

Usage:  python research/dataset/build_grouped_split.py
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image

REPO = Path(__file__).resolve().parents[2]
SRC = Path(r"C:\DOW\PathSense_research\dataset_original\BharatPotHole\BharatPotHole")
DST = Path(r"C:\DOW\PathSense_research\dataset_clean_v2")
OUT_JSON = REPO / "research" / "results" / "dataset_split_v2.json"

SPLITS = ["train", "valid", "test"]
DRIVE_QUOTA = {"train": 31, "valid": 7, "test": 7}
FRACTION_TARGET = {"train": 0.70, "valid": 0.15, "test": 0.15}
DRIVE_GAP_S = 600
NEAR_DUP_MAX_DIST = 3
SEED = 20260905
RESTARTS = 60000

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


def n_instances(p: Path) -> int:
    t = p.read_text().strip()
    return len([l for l in t.splitlines() if l.strip()]) if t else 0


def main() -> None:
    # ---- inventory, with the same global exact-duplicate removal as v1 -----
    items, seen, dropped = [], {}, 0
    for split in SPLITS:
        for img in sorted((SRC / split / "images").glob("*.jpg")):
            session = FRAME_RE.match(img.name).group("session")
            lbl = SRC / split / "labels" / f"{img.stem}.txt"
            with Image.open(img) as im:
                im.load()
                md5 = hashlib.md5(np.asarray(im.convert("RGB")).tobytes()).hexdigest()
                h = dhash(im)
            if md5 in seen:
                dropped += 1
                continue
            seen[md5] = True
            items.append({"img": img, "lbl": lbl, "session": session,
                          "inst": n_instances(lbl), "dhash": h})

    # ---- drives ------------------------------------------------------------
    sessions = sorted({it["session"] for it in items},
                      key=lambda s: (parse_ts(s) or datetime.min, s))
    drive_of, d = {}, 0
    for i, s in enumerate(sessions):
        if i > 0:
            a, b = parse_ts(sessions[i - 1]), parse_ts(s)
            gap = (b - a).total_seconds() if (a and b) else float("inf")
            if gap > DRIVE_GAP_S:
                d += 1
        drive_of[s] = d
    n_drives = d + 1
    for it in items:
        it["drive"] = drive_of[it["session"]]

    by_drive = defaultdict(list)
    for it in items:
        by_drive[it["drive"]].append(it)
    drives = sorted(by_drive)
    d_img = {k: len(v) for k, v in by_drive.items()}
    d_ins = {k: sum(i["inst"] for i in v) for k, v in by_drive.items()}
    d_pos = {k: sum(1 for i in v if i["inst"] > 0) for k, v in by_drive.items()}
    T_img, T_ins, T_pos = sum(d_img.values()), sum(d_ins.values()), sum(d_pos.values())

    if sum(DRIVE_QUOTA.values()) != n_drives:
        raise SystemExit(f"quota {DRIVE_QUOTA} sums to {sum(DRIVE_QUOTA.values())} "
                         f"but there are {n_drives} drives")

    # ---- seeded random search over partitions meeting the drive quota ------
    rng = np.random.default_rng(SEED)
    order_template = np.array(drives)
    best, best_score = None, float("inf")
    for _ in range(RESTARTS):
        perm = rng.permutation(order_template)
        a = {}
        i = 0
        for s in SPLITS:
            for k in perm[i:i + DRIVE_QUOTA[s]]:
                a[int(k)] = s
            i += DRIVE_QUOTA[s]
        img = {s: 0 for s in SPLITS}
        ins = {s: 0 for s in SPLITS}
        pos = {s: 0 for s in SPLITS}
        for k, s in a.items():
            img[s] += d_img[k]
            ins[s] += d_ins[k]
            pos[s] += d_pos[k]
        score = 0.0
        for s in SPLITS:
            t = FRACTION_TARGET[s]
            score = max(score,
                        abs(img[s] / T_img - t) / t,
                        abs(ins[s] / T_ins - t) / t,
                        abs(pos[s] / T_pos - t) / t)
        if score < best_score:
            best, best_score = a, score
    assign = best
    print(f"best worst-relative-deviation over {RESTARTS} seeded restarts: {best_score:.4f}")

    for it in items:
        it["split"] = assign[it["drive"]]

    # ---- write -------------------------------------------------------------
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
        "train: train/images\nval: valid/images\ntest: test/images\n"
        "nc: 1\nnames: ['pothole']\n"
    )

    # ---- verification ------------------------------------------------------
    dsp, ssp = defaultdict(set), defaultdict(set)
    for it in items:
        dsp[it["drive"]].add(it["split"])
        ssp[it["session"]].add(it["split"])
    buckets = defaultdict(list)
    for idx, it in enumerate(items):
        buckets[it["dhash"] >> 32].append(idx)
    cross = []
    for b in buckets.values():
        for i in range(len(b)):
            for j in range(i + 1, len(b)):
                x, y = items[b[i]], items[b[j]]
                if x["split"] == y["split"]:
                    continue
                if bin(x["dhash"] ^ y["dhash"]).count("1") <= NEAR_DUP_MAX_DIST:
                    cross.append({"a": f"{x['split']}/{x['img'].name}",
                                  "b": f"{y['split']}/{y['img'].name}"})

    per = {}
    for s in SPLITS:
        sel = [it for it in items if it["split"] == s]
        pos = sum(1 for it in sel if it["inst"] > 0)
        dv = sorted({it["drive"] for it in sel})
        per[s] = {
            "drives": len(dv),
            "drive_ids": dv,
            "sessions": len({it["session"] for it in sel}),
            "images": len(sel),
            "images_pct": round(100 * len(sel) / len(items), 2),
            "instances": sum(it["inst"] for it in sel),
            "instances_pct": round(100 * sum(it["inst"] for it in sel) / T_ins, 2),
            "positive_images": pos,
            "positive_pct": round(100 * pos / T_pos, 2),
            "empty_images": len(sel) - pos,
            "empty_pct": round(100 * (len(sel) - pos) / len(sel), 2),
            "instances_per_image": round(sum(it["inst"] for it in sel) / len(sel), 3),
            "drive_sizes": sorted((d_img[k] for k in dv), reverse=True),
        }

    result = {
        "method": {
            "split_unit": f"drive (sessions <= {DRIVE_GAP_S}s apart chained)",
            "drive_quota": DRIVE_QUOTA,
            "fraction_target": FRACTION_TARGET,
            "priority": "drive independence and drive-count quota are hard "
                        "constraints; numerical balance is the objective",
            "selection_criterion": "worst relative deviation of image, annotation "
                                   "and positive-image fractions from target. "
                                   "No model is trained during selection.",
            "seed": SEED,
            "restarts": RESTARTS,
            "achieved_worst_relative_deviation": round(best_score, 4),
            "exact_duplicate_policy": "global dedup on MD5 of decoded pixels",
        },
        "source_totals": {
            "images_before_dedup": len(items) + dropped,
            "exact_duplicates_dropped": dropped,
            "images_after_dedup": len(items),
            "instances": T_ins,
            "positive_images": T_pos,
            "sessions": len(sessions),
            "drives": n_drives,
        },
        "per_split": per,
        "verification": {
            "drives_spanning_splits": len([k for k, v in dsp.items() if len(v) > 1]),
            "sessions_spanning_splits": len([k for k, v in ssp.items() if len(v) > 1]),
            "cross_split_near_duplicate_pairs": len(cross),
            "cross_split_near_duplicate_examples": cross[:10],
            "PASS": (not any(len(v) > 1 for v in dsp.values())
                     and not any(len(v) > 1 for v in ssp.values())
                     and not cross),
        },
        "output_dir": str(DST),
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(result, indent=2))

    hdr = f"{'split':6s} {'drives':>6s} {'sess':>5s} {'images':>7s} {'img%':>6s} {'inst':>6s} {'inst%':>6s} {'pos':>5s} {'pos%':>6s} {'empty%':>7s}"
    print(hdr); print("-" * len(hdr))
    for s in SPLITS:
        v = per[s]
        print(f"{s:6s} {v['drives']:6d} {v['sessions']:5d} {v['images']:7d} {v['images_pct']:6.2f} "
              f"{v['instances']:6d} {v['instances_pct']:6.2f} {v['positive_images']:5d} "
              f"{v['positive_pct']:6.2f} {v['empty_pct']:7.2f}")
    print(f"\nverification PASS = {result['verification']['PASS']}")
    print(f"Saved {OUT_JSON}\nDataset written to {DST}")


if __name__ == "__main__":
    main()
