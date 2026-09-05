"""The hazard taxonomy: what Path Memory is willing to remember, and how.

Two decisions are encoded here, and both are load-bearing.

**1. Which classes exist at all.** The detector stack can name eighty COCO
classes plus one fine-tuned class. Most of them are irrelevant to a pedestrian
who cannot see -- a toothbrush is not a walking hazard -- and admitting a class
the system cannot act on costs audio budget, which is the scarcest resource in
this system. The subset below is restricted to objects that can obstruct,
endanger, or divert a person walking on or beside a road, and every one of them
comes from a label space with published detection accuracy: `pothole` from the
fine-tuned specialist, the rest from COCO.

**2. Whether a class has a persistent identity.** This is the more important
decision and it is the reason this module is not a flat list.

    STATIC hazards occupy the same physical spot next week. A pothole seen on
    Monday and a pothole seen on Friday at the same place are the same pothole.
    These get an individual identity, cross-visit re-identification, position
    fusion, and slow decay.

    RECURRENT hazards do not. A dog seen on Monday is not the dog seen on
    Friday. Giving each one a persistent identity would fill the database with
    rows that can never, even in principle, be re-identified, and would make
    the system say things like "known pedestrian ahead", which is nonsense.
    What *is* stable about them is the place: a crossing where vehicles pass
    often is a durable property of the road. So these are aggregated per cell
    and per type into a recurrence statistic, and warn about the place rather
    than the object.

The split is what keeps the memory small, keeps re-identification measurable on
the class where it is meaningful, and keeps the spoken warnings sensible.
"""

STATIC = "static"
RECURRENT = "recurrent"

# ---------------------------------------------------------------------------
# Hazard types
# ---------------------------------------------------------------------------
# severity   [0, 1] baseline harm to a blind pedestrian who walks into it.
#            Trip/fall hazards at foot level score high because they are both
#            likely to be stepped in and invisible to a cane sweep until close.
# half_life_days
#            time for the existence log-odds to halve with no further evidence.
#            A pothole outlives a fallen branch; the constant says by how much.
# min_conf   detector confidence below which an observation is not admitted to
#            memory at all. Higher for classes whose false positives are
#            common or whose consequences of a false memory are worse.
# label      what the map and hazard list show.
# phrase     the noun used in a spoken warning. Kept to one or two words: the
#            whole point of the memory channel is that it must fit in an audio
#            budget the deployed system has already been measured to exceed.
HAZARD_TYPES = {
    # -- static: individually remembered ------------------------------------
    "pothole": dict(persistence=STATIC, severity=0.85, half_life_days=120.0,
                    min_conf=0.35, label="Pothole", phrase="pothole",
                    group="surface"),
    "debris": dict(persistence=STATIC, severity=0.60, half_life_days=7.0,
                   min_conf=0.45, label="Debris", phrase="debris",
                   group="surface"),
    "barrier": dict(persistence=STATIC, severity=0.75, half_life_days=21.0,
                    min_conf=0.45, label="Barrier", phrase="barrier",
                    group="obstruction"),
    "pole": dict(persistence=STATIC, severity=0.70, half_life_days=365.0,
                 min_conf=0.45, label="Pole or post", phrase="post",
                 group="obstruction"),
    "street_furniture": dict(persistence=STATIC, severity=0.55,
                             half_life_days=180.0, min_conf=0.45,
                             label="Street furniture", phrase="obstacle",
                             group="obstruction"),
    "vegetation": dict(persistence=STATIC, severity=0.40, half_life_days=60.0,
                       min_conf=0.50, label="Vegetation", phrase="planter",
                       group="obstruction"),

    # -- recurrent: remembered as a property of the place -------------------
    "person": dict(persistence=RECURRENT, severity=0.35, half_life_days=14.0,
                   min_conf=0.45, label="Pedestrian traffic",
                   phrase="people", group="dynamic"),
    "animal": dict(persistence=RECURRENT, severity=0.55, half_life_days=14.0,
                   min_conf=0.45, label="Animals", phrase="animals",
                   group="dynamic"),
    "cycle": dict(persistence=RECURRENT, severity=0.60, half_life_days=14.0,
                  min_conf=0.45, label="Cycle traffic", phrase="cycles",
                  group="dynamic"),
    "vehicle": dict(persistence=RECURRENT, severity=0.90, half_life_days=21.0,
                    min_conf=0.45, label="Vehicle traffic",
                    phrase="vehicles", group="dynamic"),
    "heavy_vehicle": dict(persistence=RECURRENT, severity=0.95,
                          half_life_days=21.0, min_conf=0.45,
                          label="Heavy vehicle traffic", phrase="large vehicles",
                          group="dynamic"),
}

# ---------------------------------------------------------------------------
# Detector label -> hazard type
# ---------------------------------------------------------------------------
# Left side is the raw class name emitted by a model. `pothole` comes from the
# fine-tuned specialist (backend/models/best.pt, nc=1); everything else is a
# COCO class name as emitted by backend/models/yolo11n.pt.
#
# COCO classes absent from this map are dropped before they reach the guidance
# rule or memory. That is deliberate: the cost of a class is not inference time
# (the model computes all eighty regardless) but the audio budget and the
# database rows it consumes.
DETECTOR_TO_HAZARD = {
    # fine-tuned specialist
    "pothole": "pothole",

    # people and animals
    "person": "person",
    "dog": "animal",
    "cat": "animal",
    "horse": "animal",
    "cow": "animal",
    "sheep": "animal",
    "bird": "animal",

    # wheeled traffic
    "bicycle": "cycle",
    "motorcycle": "cycle",
    "car": "vehicle",
    "bus": "heavy_vehicle",
    "truck": "heavy_vehicle",
    "train": "heavy_vehicle",

    # fixed street objects a cane may miss at torso height
    "fire hydrant": "pole",
    "parking meter": "pole",
    "stop sign": "pole",
    "traffic light": "pole",
    "bench": "street_furniture",
    "chair": "street_furniture",
    "couch": "street_furniture",
    "potted plant": "vegetation",
    "suitcase": "debris",
    "backpack": "debris",
}

# COCO class ids kept at inference time, derived from the map above. Passing
# these to Ultralytics as `classes=` filters inside NMS, which is cheaper than
# filtering the returned boxes and keeps max_det meaningful.
COCO_NAME_TO_ID = {}


def build_coco_filter(model_names):
    """Class ids of `model_names` that the taxonomy actually uses.

    `model_names` is the Ultralytics `model.names` dict, {id: name}. Returns a
    sorted list of ids. Called once when the COCO model is loaded, so a change
    to DETECTOR_TO_HAZARD needs no second edit here.
    """
    keep = []
    for cid, name in (model_names or {}).items():
        n = str(name).lower()
        COCO_NAME_TO_ID[n] = int(cid)
        if n in DETECTOR_TO_HAZARD and n != "pothole":
            keep.append(int(cid))
    return sorted(keep)


def hazard_type_for(detector_label):
    """Map a raw detector label to a taxonomy key, or None to drop it."""
    if not detector_label:
        return None
    return DETECTOR_TO_HAZARD.get(str(detector_label).strip().lower())


def spec(hazard_type):
    """Taxonomy record for a hazard type. Unknown types fall back to debris."""
    return HAZARD_TYPES.get(hazard_type) or HAZARD_TYPES["debris"]


def is_static(hazard_type):
    return spec(hazard_type)["persistence"] == STATIC


def is_recurrent(hazard_type):
    return spec(hazard_type)["persistence"] == RECURRENT


def base_severity(hazard_type):
    return float(spec(hazard_type)["severity"])


def half_life_s(hazard_type):
    return float(spec(hazard_type)["half_life_days"]) * 86400.0


def min_conf(hazard_type):
    return float(spec(hazard_type)["min_conf"])


def phrase(hazard_type):
    return spec(hazard_type)["phrase"]


def label(hazard_type):
    return spec(hazard_type)["label"]


def compatible(type_a, type_b):
    """May two observations of these types be the same remembered hazard?

    Exact match, or the same taxonomy group. The group relaxation exists
    because the COCO label for one physical object is not stable across
    viewpoints -- a bench seen end-on is regularly called a chair -- and
    refusing to associate across that would fragment one real obstacle into
    several remembered ones, which is precisely the failure mode Path Memory
    exists to avoid.
    """
    if type_a == type_b:
        return True
    sa, sb = spec(type_a), spec(type_b)
    if sa["persistence"] != sb["persistence"]:
        return False
    return sa["group"] == sb["group"] and sa["group"] in ("obstruction", "dynamic")


def public_taxonomy():
    """Serialisable description of the taxonomy, for the API and the UI."""
    return {
        k: {
            "key": k,
            "label": v["label"],
            "phrase": v["phrase"],
            "persistence": v["persistence"],
            "group": v["group"],
            "base_severity": v["severity"],
            "half_life_days": v["half_life_days"],
            "min_confidence": v["min_conf"],
        }
        for k, v in HAZARD_TYPES.items()
    }
