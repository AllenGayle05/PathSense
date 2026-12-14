# -*- coding: utf-8 -*-
"""The PathSense conference paper, as structured content.

Every figure quoted here is produced by research/experiments/ and stored in
research/results/, and research/verify_claims.py fails if any of them stops
matching its artefact.
"""

TITLE = ("PathSense: Visit-Gated Persistent Hazard Memory for Assistive "
         "Pedestrian Navigation on Unstructured Roads")

AUTHORS = [
    {
        "name": "Allen Gayle S",
        "dept": "Division of Data Science and Cyber Security",
        "org": "Karunya Institute of Technology and Sciences",
        "city": "Coimbatore, India",
        "email": "allengayle05@gmail.com",
    },
    {
        "name": "M. Roshni Thanka",
        "dept": "Division of Data Science and Cyber Security",
        "org": "Karunya Institute of Technology and Sciences",
        "city": "Coimbatore, India",
        "email": "roshni@karunya.edu",
    },
    {
        "name": "E. Bijolin Edwin",
        "dept": "Division of Computer Science and Engineering",
        "org": "Karunya Institute of Technology and Sciences",
        "city": "Coimbatore, India",
        "email": "bijolin@karunya.edu",
    },
]

ABSTRACT = (
    "Assistive navigation aids for blind and visually impaired pedestrians answer a "
    "question about the present frame: what is in front of the camera now. On the "
    "poorly maintained rural roads where such aids are most needed that framing is "
    "fragile, because the same pothole is a different image on every pass and a "
    "detector that misses it has nothing left to offer. We describe PathSense, a "
    "pedestrian navigation prototype in which a second knowledge source runs beside "
    "the detector: a route-aware persistent hazard memory that stores each hazard at "
    "a location, accumulates Bayesian evidence for it across separate walks, and may "
    "announce it before the camera resolves it. The design rests on one restriction. "
    "Observations made within a single traversal are strongly correlated, so the "
    "system counts them as one visit; a hazard is promoted only after observations "
    "separated by more than 600 s, and only a promoted hazard may speak. We evaluate "
    "the mechanism by controlled indoor replay of recorded road video along scripted "
    "coordinate tracks, holding the detector, the label space and the protocol fixed. "
    "Across 70 paired trials on 35 confirmed hazards, memory supplied a hazard "
    "decision in 35 of the 35 approaches where current-frame vision produced none "
    "(95% CI [90%, 100%]), at a median lead of 18.1 m, and added nothing in the 35 "
    "approaches where vision had already fired. A second experiment dissociates the "
    "arbitration rule: with the memory record equally available in both arms, the "
    "live channel suppressed it 6/6 when busy and yielded to it 6/6 when idle. The "
    "visit gate is not cosmetic. A policy counting every observation as a visit would "
    "have confirmed 49% of hazards inside a single traversal, against 0% under the "
    "gate. Nor is the gate redundant with the belief threshold, since nine hazards "
    "reached two visits on sparse evidence and only one became announceable. "
    "A sweep over the three output encodings shows that speaking the warning costs "
    "2.17 to 4.07 m of the approach at walking pace. Memory therefore matters mainly "
    "because it puts the decision far enough out that a full spoken sentence still "
    "fits. One earlier claim of ours turned out to be wrong and we correct it here: "
    "recurrent classes such as people and vehicles do get promoted and do get "
    "announced, though what the system says about them is a rate for the place rather "
    "than the presence of an object. The detector itself remains weak and we report "
    "it as such."
)

INDEX_TERMS = ("assistive pedestrian navigation, road hazard memory, repeated "
               "traversal, Bayesian persistence, visually impaired users, spoken "
               "warning scheduling, hazard confirmation gate")

BODY = [
("h1", "I. INTRODUCTION"),

("p", "Walk the same village road twice and it is the same road both times. The "
      "broken edge outside the shop has not moved since yesterday, and neither has "
      "the sunken patch just before the culvert. Yet most camera-based navigation "
      "aids start every walk from nothing. A frame comes in, the detector runs, "
      "something is spoken, and when the walk ends the aid has kept none of it. Each "
      "morning it knows nothing about a route the user may have taken a hundred "
      "times."),

("p", "That is a defensible design when detection is reliable. It is a poor one when "
      "it is not. Detectors trained on curated road imagery degrade sharply on "
      "photographs taken in the field [17], [19], and on unmetalled rural roads the "
      "failure is not graceful: a pothole in shadow, or seen at a shallow angle, or "
      "half filled with water, is simply absent from the output. The user is told the "
      "path is clear. Our own detector, described honestly in Section IV-B, misses "
      "more than it finds. Improving it is worth doing, but it is not the only thing "
      "worth doing, and it is not what this paper is about."),

("p", "The alternative we pursue is that a hazard the system has already seen, on a "
      "previous walk, should not have to be re-detected to be useful. If the system "
      "remembers where it saw a pothole and can locate the user, it can say so before "
      "the camera resolves anything. This turns a perception problem into a memory "
      "problem for exactly the class of hazards where memory is appropriate, namely "
      "fixed defects in the road surface, and it leaves everything else to the camera."),

("p", "The idea is only as good as its discipline. A memory that believes whatever it "
      "was told once is worse than no memory, because a wrong entry is repeated "
      "confidently on every subsequent walk. The restriction we impose is that "
      "evidence must come from separate visits. Frames captured seconds apart during "
      "one traversal share lighting, viewpoint sequence and detector state, and "
      "treating them as independent confirmations inflates belief for free. PathSense "
      "therefore counts observations closer together than 600 s as a single visit, and "
      "a hazard is announceable only after two such visits and only once its belief "
      "clears a threshold. A hazard seen once, however clearly, cannot speak."),

("p", "We set out to test whether this buys anything measurable, and to be able to say "
      "what it does not buy. Because a memory claim is meaningless without the "
      "prediction it supplements, every result below is measured against the "
      "deployed detector, the deployed label space and a fixed protocol, under "
      "controlled indoor replay of recorded road video along scripted coordinate "
      "tracks. Our contributions are as follows."),

("list", [
 "<b>Visit-gated persistent hazard memory, and a measurement of what the gate "
 "changes.</b> A policy treating each observation as a visit would have confirmed "
 "24 of 35 hazards inside the first traversal, and 31 of 63 in a replication where "
 "the second visit showed different imagery; the deployed gate confirms none "
 "(Section IV-F). The gate is also not redundant with the belief threshold: nine "
 "hazards satisfied it on sparse evidence and one became announceable (Section IV-E).",

 "<b>A controlled dissociation of live-versus-memory arbitration.</b> Holding "
 "position and the memory record fixed and varying only what the camera sees, the "
 "memory channel was suppressed in 6 of 6 approaches where the live channel was "
 "busy and announced in 6 of 6 where it was idle (Section IV-D).",

 "<b>An announcement deadline that binds at walking pace.</b> A warning is useful "
 "only if it finishes before the user arrives. Sweeping three output encodings "
 "against the deployed retrieval code shows the utterance consumes between 2.17 m "
 "and 4.07 m of lead distance at 1.3 m/s, which is the quantity memory's retrieval "
 "range has to exceed (Section IV-G).",

 "<b>Persistence-class-dependent proposition semantics, and a correction to our own "
 "claim.</b> We had stated that transient classes never earn an anticipatory "
 "warning. Measurement showed that is false. They are promoted and announced, but "
 "as a statement about the place rather than about an object, which is what the "
 "taxonomy implements and what we should have written (Section IV-H).",
]),

("p", "We do not claim that persistent spatial memory or Bayesian persistence is new; "
      "both have a long history in robotics, and Section II says so plainly. What we "
      "report is a specific composition, evaluated end to end, in an application where "
      "the binding constraint is not map accuracy but a human listener's attention."),

("h1", "II. LITERATURE REVIEW"),

("h2", "A. Assistive navigation for blind and visually impaired pedestrians"),
("p", "Electronic travel aids have a long lineage and a recent shift toward vision "
      "[2], [23]. Systems such as NavCog [3] localise the user indoors and issue "
      "turn-by-turn instruction; camera-based aids classify obstacles and describe "
      "them; crowdsourcing projects such as Project Sidewalk [4] collect accessibility "
      "features at scale, though the collecting and the walking are separate acts "
      "performed by different people. What these share is that the guidance given "
      "during a walk is computed from that walk. Where prior knowledge appears it is "
      "usually a map of the built environment (kerbs, crossings, doorways) rather "
      "than a record of transient road damage the system itself observed. Our system "
      "is on the other side of that line: it has no prior map, and everything it "
      "knows about a route it learned by walking it."),

("h2", "B. Long-term mapping and the persistence of map features"),
("p", "Robotics has thought carefully about environments that change. Tipaldi et al. "
      "[9] model occupancy as a dynamic process rather than a static grid; Biswas and "
      "Veloso [10] separate long-term from short-term structure during localisation; "
      "Rosen et al. [7] give a persistence filter that maintains an explicit Bayesian "
      "belief over whether a mapped feature still exists, with a survival prior per "
      "feature; Krajník et al. [8] model the environment's periodicity in the "
      "frequency domain so that a robot can predict when a state recurs. Our evidence "
      "layer is a simple member of this family and we make no claim of novelty for it: "
      "log-odds accumulation, bounded positive and negative updates, and decay toward "
      "ignorance rather than toward absence are all standard [12]. The differences are "
      "in what the belief is used for and what is allowed to update it, which we take "
      "up in Section III."),

("h2", "C. Repeated observation of road hazards"),
("p", "Confirming road damage by seeing it more than once is established practice "
      "outside assistive technology. Vision-based pavement inspection detects defects "
      "from imagery [5], and crowdsourced schemes such as StreetBump [6] accumulate "
      "accelerometer hits from many vehicles and treat a location as damaged once "
      "enough independent passes agree. The resemblance to our visit gate is real and "
      "we state it rather than work around it. The differences are the sensing "
      "modality, the scale, and, decisively, the consumer. Those systems aggregate "
      "a fleet to produce a repair list for a municipality; the confirmation threshold "
      "protects a works budget. Ours accumulates one pedestrian's own repeated walks "
      "to produce a spoken warning for that pedestrian, seconds before they reach the "
      "defect, and the confirmation threshold protects a person from being told to "
      "step around something that is not there."),

("h2", "D. Research gap"),
("p", "Prior work improves detection on curated corpora, models feature persistence "
      "for robot localisation, or aggregates road damage across a fleet. We could not "
      "find work that carries a hazard across a single pedestrian's repeated "
      "traversals, requires those traversals to be independent before the hazard may "
      "be announced, decides what kind of claim to make about it from its persistence "
      "class, and arbitrates the resulting utterance against live detection under an "
      "explicit audio budget. Nor could we find such a mechanism measured against the "
      "prediction it is supposed to supplement. That is the gap addressed here."),

("h1", "III. PROPOSED METHODOLOGY"),

("h2", "A. System architecture"),
("p", "PathSense processes a frame in the order shown in Fig. 1. A YOLOv8n detector "
      "[15], [16] fine-tuned for road-surface defects runs at confidence 0.35 and NMS "
      "IoU 0.45 over 29 hazard classes; a SORT-style tracker [13] links detections "
      "across frames; guidance is derived from the corridor geometry of the surviving "
      "tracks. Everything to that point concerns the present frame, and it runs "
      "unchanged whether or not memory is enabled. Memory is strictly additive, which "
      "matters for a mobility aid: a fault in the memory layer must never remove the "
      "detection the user already had."),
("fig", ("fig1_pipeline.png",
         "Fig. 1. Where memory sits. The live path (left) reacts to the current frame. "
         "The memory block writes only tracks that survived four frames, and the visit "
         "gate decides whether a stored hazard has earned the right to be announced. "
         "Retrieval then checks that the utterance can finish before the user arrives, "
         "and arbitration lets it speak only into an idle audio channel.")),

("h2", "B. Locating and associating a hazard"),
("p", "When a track is confirmed, the system converts it to a world position using "
      "the contact row of its box together with the current fix, and the result "
      "carries an explicit covariance. We do not treat this as depth estimation. "
      "Dressing it up as one would corrupt everything downstream in the association "
      "step. Candidate matches pass through a Mahalanobis gate on the combined "
      "positional covariance and are then scored as a likelihood ratio against the "
      "alternative that the sighting is simply a new hazard; assignment is by "
      "Hungarian matching [14]. Where the match is ambiguous the system declines it "
      "instead of guessing. A separate per-pass offset estimate soaks up the "
      "correlated part of the GNSS error, since within a single walk that error "
      "behaves more like a slowly drifting bias than like independent per-frame "
      "noise. That stage is not exercised by the evaluation in Section IV, since "
      "scripted coordinates contain no such error."),

("h2", "C. Evidence, the lifecycle, and the visit gate"),
("p", "Belief for each hazard is held in log-odds. A positive observation adds a "
      "bounded log-likelihood ratio. Walking close to where a hazard is supposed to "
      "be and seeing nothing subtracts one instead, scaled by how well the system "
      "could plausibly have seen it. Between observations the belief decays toward "
      "0.5 on a half-life that depends on the hazard class, so a record left "
      "unvisited drifts back to uncertainty and not to a confident denial. We clamp "
      "the log-odds at ±6.0, so that no run of agreeing observations, however long, "
      "can make a record impossible to falsify."),
("p", "States run provisional → active → aging → expired. Reaching active takes "
      "two conditions at the same time:"),
("eq", "visits ≥ CONFIRM_VISITS = 2   and   p(exists) ≥ P_ACTIVE = 0.65.   (1)"),
("p", "Most of the discipline sits in that visit count. If two observations of the "
      "same hazard fall less than REVISIT_GAP_S = 600 s apart, they count once, no "
      "matter how many frames separate them. They are not independent: the same "
      "detector is looking at the same defect from more or less the same viewpoint "
      "in the same light, so its errors are correlated across the window. Count them "
      "separately and one slow walk past a false positive is enough to install it as "
      "a permanent route hazard. How often that would actually happen is measured in "
      "Section IV-F."),
("p", "The two conditions in (1) are deliberately not merged. Visits count the "
      "independence of the evidence; belief counts its strength. A hazard can satisfy "
      "one and fail the other, and Section IV-E shows that it does."),

("h2", "D. Retrieval, the announcement deadline, and arbitration"),
("p", "Retrieval is spatial and directional. A remembered hazard is considered only if "
      "it lies inside a walking corridor whose half-width grows with positional "
      "uncertainty, and only if it is reachable within a bounded time to encounter "
      "(TTE ≤ 25 s), which at 1.3 m/s corresponds to an effective range of about "
      "33.8 m. Proximity alone is not relevance: a pothole two metres to the side of "
      "the path is not on the path."),
("p", "A warning is then subject to a constraint that we believe is under-appreciated "
      "in this application. Speech is slow. A rendered sentence in our system lasts "
      "τ = 1631 ms, a single word 1302 ms and a non-speech earcon 167 ms, measured "
      "over 85 decoded renders. An utterance is only useful if it finishes with enough "
      "margin for the user to act, so a hazard is announceable only while"),
("eq", "TTE − τ − t_react > 0,   t_react = 1.5 s.   (2)"),
("p", "At walking pace this is not a formality: it removes several metres of the "
      "approach from the announceable window, and the amount depends on which "
      "encoding is chosen. Section IV-G measures it."),
("p", "Finally, the two channels are arbitrated. A hazard visible now outranks a "
      "hazard in memory, because sight is evidence and memory is a prior. The memory "
      "warning is therefore offered to the audio channel only when the live rule has "
      "nothing to say, which is precisely when the channel is idle and precisely the "
      "opportunity that makes an anticipatory warning affordable. Announcement is "
      "further limited to once per hazard per approach, so the system does not repeat "
      "itself while the user walks in."),
("p", "Two classes of hazard are treated differently, and the difference is in what is "
      "asserted rather than in whether anything is. Static classes (potholes, debris, "
      "barriers, poles, street furniture, vegetation) are fixed to the road surface, "
      "so memory claims presence: <i>known pothole ahead</i>. Recurrent classes "
      "(people, animals, cycles, vehicles, heavy vehicles) move, so a claim that one "
      "is present at a location the camera cannot see would be false. For these, "
      "memory is a property of the place and the claim is a rate: <i>large vehicles "
      "often here</i>. Eleven classes are partitioned this way, six static and five "
      "recurrent."),

("h1", "IV. EXPERIMENTAL SETUP AND RESULTS"),

("h2", "A. Protocol"),
("p", "The system is evaluated by controlled indoor replay. Recorded road video is "
      "posted frame by frame to the deployed HTTP interface along scripted coordinate "
      "tracks, so the detector, tracker, association, evidence, lifecycle and SQLite "
      "store all run exactly as they do in the field, while position is supplied "
      "rather than sensed. Every record is tagged with a source field marking it as "
      "controlled test data, so it can never be confused with a field observation. We "
      "state plainly what this is: functional evaluation of a mechanism, not a field "
      "study."),
("p", "Six route instances were used, each replaying a different span of the video "
      "along a different heading, plus one site reserved for a transient-obstacle "
      "control. Each route was learned twice, and the interval between the two visits "
      "was waited out in real wall-clock time and never shortened; the promotions "
      "reported below were produced by the deployed lifecycle code reading real "
      "timestamps. In the exemplar record used for the demonstration, the two visits "
      "were 662.7 s apart against the 600 s requirement, and belief rose to 99.2%."),
("p", "For measurement, each confirmed hazard was approached from a fixed 30 m and one "
      "condition was posted under two arms with byte-identical input, differing only "
      "in whether memory was enabled. In condition C1 the posted frame is one the "
      "system reports as clear with zero detections, which is the situation memory "
      "exists to cover; in C2 the frame contains a pothole the detector reports. C1 is "
      "a manipulation we created deliberately and we label it as one. It is not a "
      "measurement of how often the detector misses. Each approach posts six frames, "
      "because a track must survive four before the system treats it as stable. Vision "
      "is read from the last frame of the approach and memory from the first frame "
      "that announces. Intervals are Wilson score intervals [22]."),

("h2", "B. The detector, stated plainly"),
("p", "The deployed checkpoint is a 6.2 MB YOLOv8n fine-tuned on a public dashcam "
      "corpus of 7,074 images and 12,221 annotated instances. An audit of that corpus "
      "found that its published splits are not independent: 95.5% of validation "
      "recording sessions also appear in training, 99.4% of validation images come "
      "from a leaked session, and 1,401 near-duplicate pairs cross the split boundary. "
      "On a drive-level split the same checkpoint scores mAP@0.5 of 0.6405 on frames "
      "it trained on and 0.4126 on frames it did not, a memorisation gap of 0.228."),
("p", "We are explicit about what that second figure is not. Both sets come from the "
      "same recordings, so 0.4126 measures memorisation of individual frames, not "
      "generalisation to new roads; we retracted an earlier description of it as an "
      "honest generalisation estimate. No cross-road figure can be computed for this "
      "checkpoint from this corpus, which contains only twelve drive-disjoint images. "
      "Models we retrained on strictly drive-disjoint splits reach cross-road mAP@0.5 "
      "of only 0.0417 to 0.0801. The detector is the weak component of this system. "
      "Memory does not repair it, is not claimed to, and none of the results below "
      "should be read as a detection improvement."),

("h2", "C. Does memory produce warnings vision cannot?"),
("p", "Table I gives the paired comparison over 70 trials on 35 confirmed hazards. In "
      "C1, vision alone returned no hazard decision in all 35 approaches, and memory "
      "supplied one in all 35, a recovery rate of 100% with a 95% interval of "
      "[90%, 100%]. The hazard memory chose to announce lay at a median 18.1 m ahead "
      "(IQR 14.2–23.0, range 6.1–30.0), which at 1.3 m/s is about fourteen seconds of "
      "notice on a hazard the camera was not reporting."),
("p", "The C2 column is the control and it is equally important. When the detector did "
      "fire, memory recovered nothing, because there was nothing to recover: vision "
      "had already flagged all 35. A memory layer that appeared to help in both "
      "conditions would be measuring its own eagerness rather than a gap in "
      "perception. In both conditions the announcement occurred on exactly one frame "
      "of the six-frame approach, which is the per-hazard cooldown behaving as "
      "specified."),
("table", {
    "caption": "TABLE I\nPaired comparison over 70 trials on 35 confirmed hazards across six route "
               "instances. The two arms are given identical input bytes and differ only in the "
               "memory flag. C1 posts a frame the system reports as clear, which is a manipulation "
               "we introduced on purpose; C2 posts a frame containing a pothole. Intervals are "
               "95% Wilson score intervals.",
    "head": ["", "C1 (detector silent)", "C2 (detector fires)"],
    "rows": [
        ["Trials", "35", "35"],
        ["Vision alone: no hazard decision", "35", "0"],
        ["Vision alone: hazard flagged", "0", "35"],
        ["Memory announced, of those silent", "35 / 35 = 100%", "—"],
        ["95% CI on recovery", "[90%, 100%]", "—"],
        ["Recovered by memory alone", "35", "0"],
        ["Announced distance, median", "18.1 m", "18.1 m"],
        ["Announced distance, IQR", "14.2–23.0 m", "14.2–23.0 m"],
        ["Frames announced on, per approach", "1.00", "1.00"],
    ],
}),

("h2", "D. Testing the suppression rule in isolation"),
("p", "The experiment above cannot answer this, and it is worth saying why rather than "
      "quietly omitting it. Retrieval needs only a fix and is available on the first "
      "frame, whereas the tracker needs four frames to confirm. Whenever memory spoke, "
      "the live channel was genuinely idle, so the suppression branch was never "
      "reached. The rule was implemented but untested."),
("p", "We isolated it. The walker stands still 28 m before a confirmed hazard. The "
      "tracker is warmed with memory disabled, so no memory session exists and no "
      "announcement ledger is charged; memory is then enabled at the same position. "
      "The two arms differ only in what the camera sees. Table II gives the result: "
      "with the memory record equally relevant in both arms (6/6 and 6/6), it was "
      "suppressed in all six approaches where the live channel was busy and announced "
      "in all six where it was idle. With six samples per arm the Wilson interval is "
      "wide, [61%, 100%], and we report it rather than lean on the point estimate; "
      "but the separation is complete and the only variable was the imagery."),
("table", {
    "caption": "TABLE II\nArbitration, isolated. Position and the memory record are held fixed; only "
               "the camera input differs between arms. n = 6 per arm, one confirmed hazard per "
               "route instance.",
    "head": ["Arm", "Live channel busy", "Memory relevant", "Memory announced", "Memory suppressed"],
    "rows": [
        ["SUPPRESS (pothole imagery)", "6 / 6", "6 / 6", "0", "6"],
        ["YIELD (clear imagery)", "0 / 6", "6 / 6", "6", "0"],
    ],
}),

("h2", "E. The two gates are not redundant"),
("p", "Promotion requires independent visits and sufficient belief, and it is fair to "
      "ask whether the second condition ever does any work once the first is met. It "
      "does. An early configuration produced one observation per hazard per visit, "
      "because a single frame at each waypoint never let a track reach the four-frame "
      "minimum and only the session-end flush committed it. All nine hazards in that "
      "run reached two visits, so the gate was satisfied, and exactly one crossed the "
      "belief threshold, a promotion rate of 11%. With six frames per waypoint, "
      "mean observations per hazard rose from 2.0 to 6.0 and 34 of 69 hazards were "
      "promoted, 49%. The visit count was identical in both. Independence and strength "
      "are separate properties of evidence, and requiring both is not belt and braces."),

("h2", "F. What the visit gate changes"),
("p", "We compared the deployed policy against a naive one that counts every "
      "observation as a visit, on the same recorded evidence. Over the 35 hazards used "
      "in the paired trials, the naive policy would have declared 24 of them confirmed "
      "before the first traversal ended, 69%, against none under the gate."),
("p", "That comparison has an obvious weakness: if both visits replay identical "
      "frames, the evidence really is identical and the exercise only contrasts two "
      "counting rules. We therefore repeated the entire learning procedure on six "
      "further route instances in which the second visit posted <i>different</i> frames "
      "of the same scene at the same waypoints. Sixty-three hazards were matched "
      "across both visits and accumulated evidence from two visually distinct "
      "observations, which is what association across visits is supposed to do. The "
      "naive policy confirms 31 of those 63 within the first traversal, 49% with a "
      "95% interval of [37%, 61%]; the gate confirms none."),
("p", "One honest limit remains, and no amount of replay removes it. That two "
      "<i>real</i> traversals, at a different hour and in different light and on a "
      "different approach, carry more independent evidence than one is a modelling "
      "assumption. Replaying "
      "different frames is a step toward testing it, not a substitute."),

("h2", "G. The utterance consumes the lead"),
("p", "Sweeping approach distance, walking speed and output encoding against the "
      "deployed retrieval code over 648 queries gives Table III. At 1.3 m/s a "
      "non-speech earcon needs 2.17 m of lead before it can complete in time, a single "
      "word 3.64 m and a full sentence 4.07 m; measured minimum feasible approach "
      "distances were 3 m, 4 m and 5 m respectively. Raise the pace to 1.8 m/s and "
      "the sentence floor moves to 5.64 m."),
("p", "Those are short distances. A hazard the camera only resolves at close range "
      "can already be too late to put into a sentence, and swapping in a better "
      "detector does not change that; the bottleneck is the person listening rather "
      "than the network. Memory retrieves out to roughly 33.8 m and announced at a "
      "median of 18.1 m, clearing every floor in Table III. That operating range is "
      "the concrete thing persistent memory provides."),
("table", {
    "caption": "TABLE III\nAnnouncement feasibility by output encoding, from 648 queries put to the "
               "deployed relevance code. The floor column is the lead distance that (2) implies; "
               "the measured column is the shortest approach distance at which a warning still "
               "went out. Reaction margin 1.5 s.",
    "head": ["Encoding", "τ (ms)", "Floor at 1.3 m/s", "Measured at 1.3 m/s", "Floor at 1.8 m/s"],
    "rows": [
        ["Earcon", "167", "2.17 m", "3 m", "3.00 m"],
        ["Single word", "1302", "3.64 m", "4 m", "5.04 m"],
        ["Full sentence", "1631", "4.07 m", "5 m", "5.64 m"],
    ],
}),

("h2", "H. A correction concerning transient obstacles"),
("p", "Our documentation and our demonstration material both stated that a transient "
      "obstacle never becomes a route hazard and can never earn an anticipatory "
      "warning. When we finally tested it, that turned out to be false. We report "
      "the correction here rather than quietly drop it, since leaving the original "
      "claim in circulation would mean leaving something our own data contradicts."),
("p", "A person and a heavy vehicle were carried to two visits across a real interval, "
      "the same count a confirmed pothole reaches. Both were promoted to active, and "
      "four of the five records produced a memory announcement. What the system "
      "actually said, however, was <i>large vehicles often here</i>, a statement about "
      "the frequency of encounters at that place rather than a claim that a vehicle is "
      "there now. That is what the taxonomy implements: persistence class does not "
      "decide <i>whether</i> memory may speak, it decides <i>what kind of claim</i> "
      "memory is entitled to make. Across all eleven classes the partition holds: the "
      "six static classes are announced as presence, the five recurrent classes as a "
      "rate. The corrected statement is stronger than the one we replaced, and we "
      "would not have found it by inspection."),

("h1", "V. DISCUSSION"),

("p", "<b>What the evaluation is, and is not.</b> Every number above comes from "
      "controlled indoor replay along scripted coordinates. The detector, tracker, "
      "association, evidence, lifecycle and database are the deployed components and "
      "the revisit intervals were waited out in real time, so the mechanism is genuinely "
      "exercised; but no road was walked and no GNSS error was reproduced. The "
      "per-pass alignment stage exists precisely to absorb correlated GNSS error, and "
      "a scripted track contains none, so that component remains implemented and "
      "unvalidated. We would rather say this than let a reader infer field validation "
      "from the phrase “route instance”."),

("p", "<b>Sample size.</b> One recorded video, six route instances, 35 confirmed "
      "hazards, 70 paired trials, and six approaches per arm in the arbitration "
      "experiment. The recovery result is complete separation and its interval "
      "excludes chance; the arbitration result is a complete separation on a small "
      "sample and its interval is correspondingly wide. Neither supports a claim about "
      "roads in general, and we make none."),

("p", "<b>Why the recovery rate is 100%, and what it does not mean.</b> C1 is "
      "something we constructed. At a location where a confirmed hazard exists, we "
      "post a frame that the system reports as clear. Memory retrieval is geometric "
      "and the hazard sits inside the corridor, so a high recovery rate is fairly "
      "close to what the mechanism guarantees by construction. The measurement still "
      "earns its place, because it exercises the full path: association, promotion, "
      "retrieval, the deadline check and arbitration all have to work for the number "
      "to come out. But it says the mechanism functions, not how often a real walk "
      "presents that condition. Answering that would take field data we do not "
      "have."),

("p", "<b>The detector.</b> Read Section IV-B in the most direct way available and "
      "the conclusion is that this checkpoint should not be deployed unsupervised on "
      "roads it has not seen. No memory layer fixes that. What memory changes is the "
      "experience on routes the user repeats, and for a village pedestrian that "
      "covers most of their walking; on a road walked exactly once it changes nothing "
      "at all. We regard this as a statement about where the contribution applies, "
      "not as a weakness we are burying."),

("p", "<b>Generality of the mechanism.</b> None of the three ideas here is tied to "
      "potholes or to our particular detector. The visit gate, the announcement "
      "deadline and the proposition-type rule each need only a stream of located and "
      "classified detections plus a clock. We would expect the audio-budget argument "
      "to carry across to any assistive system that speaks aloud, for a simple "
      "reason: an utterance takes time, that time comes out of whatever the user has "
      "left, and a warning that does not finish before the user arrives has not done "
      "its job."),

("h1", "VI. CONCLUSION AND FUTURE WORK"),

("p", "The question we set out to answer was whether a persistent, route-aware "
      "memory of road hazards contributes anything that a current-frame detector "
      "cannot, under conditions built to give the question a fair hearing. It does, "
      "though less broadly than the phrase might suggest. "
      "Memory returned a hazard in every approach where the detector returned none, "
      "at a median of 18.1 m. Where the detector did fire, memory correctly stayed "
      "out of the way. The rule that memory defers to live detection is now "
      "dissociated by experiment rather than merely written into the design, six to "
      "nothing in both directions. Requiring evidence from separate visits also "
      "changes real outcomes: a policy that would have confirmed roughly half the "
      "hazards inside a single walk confirms none once the gate is applied, and that "
      "gate is doing work the belief threshold does not duplicate."),

("p", "The result we would most like to see carried forward is also the least "
      "exciting one. A spoken sentence costs 1631 ms and eats about four metres of "
      "the user's approach; an earcon costs 167 ms and eats two. A system that only "
      "discovers a hazard when the camera resolves it is often already inside that "
      "window. Memory does not see "
      "better than the camera. It does not see at all. What it does is move the "
      "decision earlier, out to a distance where a complete warning still fits."),

("p", "We also correct a claim we had made about transient obstacles, and note the "
      "general lesson behind it: a rule that is written in a design document and "
      "believed by its authors is not a measured property of the system until someone "
      "tries to falsify it. Future work is a field study on a real repeated route with "
      "genuine GNSS error, which is the only way to validate the alignment and "
      "association layers; evaluation with blind and visually impaired participants, "
      "without which no usability claim is available to us; and a detector trained on "
      "drive-disjoint data, which Section IV-B shows is a prerequisite rather than an "
      "improvement."),

("p", "<i>Reproducibility.</i> Every number in Sections III and IV is produced by "
      "scripts in the project's research directory and written to JSON artefacts, and "
      "a claim-verification script checks each documented figure against the artefact "
      "it came from and fails if any has drifted or if a cited document is missing. At "
      "the time of writing it passes 100 of 100 checks. Three acceptance suites contribute "
      "a further 120 checks against the running server, and the recorded demonstration "
      "is re-verified independently by a script that re-reads the database, re-hashes "
      "the model weights and decodes the video: 38 checks, with 16 more on its narrated "
      "version. The deployed detector weights are unchanged and verified by "
      "checksum, and the eight files implementing the memory algorithm carry no "
      "modifications from any experiment reported here."),
]

REFERENCES = [
 "World Health Organization, “World report on vision,” WHO, Geneva, Switzerland, 2019.",
 "M. M. Islam, M. S. Sadi, K. Z. Zamli, and M. M. Ahmed, “Developing walking "
 "assistants for visually impaired people: A review,” IEEE Sensors Journal, vol. 19, "
 "no. 8, pp. 2814–2828, 2019.",
 "D. Ahmetovic, C. Gleason, C. Ruan, K. Kitani, H. Takagi, and C. Asakawa, "
 "“NavCog: A navigational cognitive assistant for the blind,” in Proc. 18th Int. "
 "Conf. Human-Computer Interaction with Mobile Devices and Services (MobileHCI), "
 "2016, pp. 90–99.",
 "M. Saha et al., “Project Sidewalk: A web-based crowdsourcing tool for collecting "
 "sidewalk accessibility data at scale,” in Proc. ACM CHI Conf. Human Factors in "
 "Computing Systems, 2019, pp. 1–14.",
 "C. Koch and I. Brilakis, “Pothole detection in asphalt pavement images,” "
 "Advanced Engineering Informatics, vol. 25, no. 3, pp. 507–515, 2011.",
 "F. Carrera, S. Guerin, and J. B. Thorp, “By the people, for the people: The "
 "crowdsourcing of ‘StreetBump’, an automatic pothole mapping app,” Int. Archives "
 "of the Photogrammetry, Remote Sensing and Spatial Information Sciences, "
 "vol. XL-4/W1, pp. 19–23, 2013.",
 "D. M. Rosen, J. Mason, and J. J. Leonard, “Towards lifelong feature-based mapping "
 "in semi-static environments,” in Proc. IEEE Int. Conf. Robotics and Automation "
 "(ICRA), 2016, pp. 1063–1070.",
 "T. Krajník, J. P. Fentanes, J. M. Santos, and T. Duckett, “FreMEn: Frequency map "
 "enhancement for long-term mobile robot autonomy in changing environments,” IEEE "
 "Trans. Robotics, vol. 33, no. 4, pp. 964–977, 2017.",
 "G. D. Tipaldi, D. Meyer-Delius, and W. Burgard, “Lifelong localization in changing "
 "environments,” Int. J. Robotics Research, vol. 32, no. 14, pp. 1662–1678, 2013.",
 "J. Biswas and M. M. Veloso, “Episodic non-Markov localization,” Robotics and "
 "Autonomous Systems, vol. 87, pp. 162–176, 2017.",
 "C. Cadena et al., “Past, present, and future of simultaneous localization and "
 "mapping: Toward the robust-perception age,” IEEE Trans. Robotics, vol. 32, no. 6, "
 "pp. 1309–1332, 2016.",
 "S. Thrun, W. Burgard, and D. Fox, Probabilistic Robotics. Cambridge, MA, USA: MIT "
 "Press, 2005.",
 "A. Bewley, Z. Ge, L. Ott, F. Ramos, and B. Upcroft, “Simple online and realtime "
 "tracking,” in Proc. IEEE Int. Conf. Image Processing (ICIP), 2016, pp. 3464–3468.",
 "H. W. Kuhn, “The Hungarian method for the assignment problem,” Naval Research "
 "Logistics Quarterly, vol. 2, no. 1–2, pp. 83–97, 1955.",
 "G. Jocher, A. Chaurasia, and J. Qiu, “Ultralytics YOLOv8,” 2023. [Online]. "
 "Available: https://github.com/ultralytics/ultralytics",
 "J. Redmon, S. Divvala, R. Girshick, and A. Farhadi, “You only look once: Unified, "
 "real-time object detection,” in Proc. IEEE Conf. Computer Vision and Pattern "
 "Recognition (CVPR), 2016, pp. 779–788.",
 "A. Torralba and A. A. Efros, “Unbiased look at dataset bias,” in Proc. IEEE Conf. "
 "Computer Vision and Pattern Recognition (CVPR), 2011, pp. 1521–1528.",
 "S. Kaufman, S. Rosset, and C. Perlich, “Leakage in data mining: Formulation, "
 "detection, and avoidance,” ACM Trans. Knowledge Discovery from Data, vol. 6, "
 "no. 4, art. 15, 2012.",
 "B. Recht, R. Roelofs, L. Schmidt, and V. Shankar, “Do ImageNet classifiers "
 "generalize to ImageNet?,” in Proc. Int. Conf. Machine Learning (ICML), 2019, "
 "pp. 5389–5400.",
 "S. A. Brewster, P. C. Wright, and A. D. N. Edwards, “An evaluation of earcons for "
 "use in auditory human-computer interfaces,” in Proc. INTERCHI Conf. Human Factors "
 "in Computing Systems, 1993, pp. 222–227.",
 "W. W. Gaver, “Auditory icons: Using sound in computer interfaces,” Human-Computer "
 "Interaction, vol. 2, no. 2, pp. 167–177, 1986.",
 "E. B. Wilson, “Probable inference, the law of succession, and statistical "
 "inference,” J. American Statistical Association, vol. 22, no. 158, pp. 209–212, "
 "1927.",
 "M. A. Hersh and M. A. Johnson, Assistive Technology for Visually Impaired and Blind "
 "People. London, U.K.: Springer, 2008.",
]
