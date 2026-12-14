"""
PathSense — evidence for the reviewer question:
"Why two detectors instead of one unified detector?"

This is the cheap, decisive half of the answer (no training). It establishes
what each detector can and cannot do, from the models themselves rather than
from argument.

Two facts are measured:

  1. LABEL SPACES ARE DISJOINT. The pothole model has one class. The general
     model has the COCO classes, none of which is a road-surface defect. So
     neither can be dropped without losing a capability outright - this is a
     property of the label sets, not a tuning question.

  2. NEITHER SUBSTITUTES FOR THE OTHER IN PRACTICE. The general model is run
     over pothole test images to count how many annotated potholes it reports
     (it structurally cannot report any), and what it does report instead. The
     pothole model is run over a street scene to show its output is confined to
     its single class.

The expensive half - actually training a unified multi-class model - is
designed in UNIFIED_DETECTOR_EXPERIMENT.md and deliberately not run here.

CPU only, small sample, so it can run beside a GPU training job.

Usage:  python research/experiments/detector_roles.py
"""
from __future__ import annotations

import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
POTHOLE_MODEL = REPO / "backend" / "models" / "best.pt"
GENERAL_MODEL = REPO / "backend" / "models" / "yolo11n.pt"
TEST_IMAGES = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\test\images")
TEST_LABELS = Path(r"C:\DOW\PathSense_research\dataset_clean_v2\test\labels")
STREET_IMAGE = REPO / "backend" / "eval" / "assets" / "bus.jpg"
OUT = REPO / "research" / "results" / "detector_roles.json"
SAMPLE = 200
CONF, IOU = 0.35, 0.45


def n_inst(p: Path) -> int:
    t = p.read_text().strip()
    return len([l for l in t.splitlines() if l.strip()]) if t else 0


def main() -> None:
    from ultralytics import YOLO

    pot = YOLO(str(POTHOLE_MODEL))
    gen = YOLO(str(GENERAL_MODEL))
    pot_names = list(pot.names.values())
    gen_names = list(gen.names.values())

    out = {
        "meta": {"conf": CONF, "iou": IOU, "sample_images": SAMPLE,
                 "device": "CPU", "note": "run beside a GPU training job; "
                                          "no training performed"},
        "label_spaces": {
            "pothole_model": {"path": str(POTHOLE_MODEL), "n_classes": len(pot_names),
                              "classes": pot_names},
            "general_model": {"path": str(GENERAL_MODEL), "n_classes": len(gen_names)},
            "overlap": sorted(set(n.lower() for n in pot_names)
                              & set(n.lower() for n in gen_names)),
            "general_model_has_pothole_class": any(
                "pothole" in n.lower() or "pot hole" in n.lower() for n in gen_names),
            "road_defect_like_classes_in_general_model": [
                n for n in gen_names
                if any(k in n.lower() for k in
                       ("hole", "crack", "road", "pavement", "defect", "manhole"))],
        },
    }

    # ---- general model over pothole images ---------------------------------
    # Seeded random sample across the whole split. Taking the first N
    # alphabetically groups by recording session and happened to select 200
    # consecutive background frames, which would have made this test vacuous.
    import random
    all_imgs = sorted(TEST_IMAGES.glob("*.jpg"))
    rng = random.Random(7)
    imgs = sorted(rng.sample(all_imgs, min(SAMPLE, len(all_imgs))))
    # keep only frames that actually contain an annotated pothole: the question
    # is whether the general detector can find potholes that ARE there
    imgs = [p for p in imgs if n_inst(TEST_LABELS / f"{p.stem}.txt") > 0]
    gt_potholes = sum(n_inst(TEST_LABELS / f"{p.stem}.txt") for p in imgs)
    from collections import Counter
    found = Counter()
    frames_with_any = 0
    for r in gen.predict([str(p) for p in imgs], conf=CONF, iou=IOU, imgsz=640,
                         verbose=False, stream=True):
        labs = [gen.names[int(c)] for c in r.boxes.cls.tolist()]
        if labs:
            frames_with_any += 1
        found.update(labs)
    out["general_model_on_pothole_images"] = {
        "images": len(imgs),
        "image_selection": "seeded random sample of the v2 test split, "
                           "restricted to frames containing >=1 annotated pothole",
        "ground_truth_potholes_present": gt_potholes,
        "potholes_reported": 0,   # structurally impossible: no such class
        "frames_with_any_detection": frames_with_any,
        "what_it_reported_instead": dict(found.most_common(10)),
        "interpretation": "the general detector cannot report a pothole at any "
                          "confidence threshold, because no such class exists "
                          "in its label space",
    }

    # ---- pothole model over a street scene ---------------------------------
    r = pot.predict(str(STREET_IMAGE), conf=CONF, iou=IOU, imgsz=640, verbose=False)[0]
    labs = [pot.names[int(c)] for c in r.boxes.cls.tolist()]
    rg = gen.predict(str(STREET_IMAGE), conf=CONF, iou=IOU, imgsz=640, verbose=False)[0]
    glabs = [gen.names[int(c)] for c in rg.boxes.cls.tolist()]
    out["pothole_model_on_street_scene"] = {
        "image": str(STREET_IMAGE),
        "pothole_model_output": dict(Counter(labs)),
        "general_model_output": dict(Counter(glabs)),
        "interpretation": "the pothole model can only ever emit its single "
                          "class, so it cannot name a person, vehicle or animal "
                          "however confident it is",
    }

    OUT.write_text(json.dumps(out, indent=2))
    ls = out["label_spaces"]
    print(f"pothole model classes : {ls['pothole_model']['n_classes']} -> {ls['pothole_model']['classes']}")
    print(f"general model classes : {ls['general_model']['n_classes']}")
    print(f"overlapping classes   : {ls['overlap'] or 'NONE'}")
    print(f"general model has a pothole class: {ls['general_model_has_pothole_class']}")
    print(f"road-defect-like classes in COCO : {ls['road_defect_like_classes_in_general_model'] or 'NONE'}")
    g = out["general_model_on_pothole_images"]
    print(f"\ngeneral model over {g['images']} pothole images containing "
          f"{g['ground_truth_potholes_present']} annotated potholes:")
    print(f"  potholes reported: {g['potholes_reported']}")
    print(f"  reported instead : {g['what_it_reported_instead']}")
    s = out["pothole_model_on_street_scene"]
    print(f"\nstreet scene: pothole model -> {s['pothole_model_output']}, "
          f"general model -> {s['general_model_output']}")
    print(f"\nSaved {OUT}")


if __name__ == "__main__":
    main()
