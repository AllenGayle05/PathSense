"""Builds the IEEE-format PathSense paper as .docx, then renders .pdf via Word.

Every numeric claim in the prose below traces to paper/paper_inputs.md, which in
turn traces to backend/models/best.pt, backend/app.py, LiveWebcam.jsx, the WAV
files in backend/audio/, or a measurement script in paper/data/.
"""
import os
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.enum.section import WD_SECTION
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
OUT_DOCX = os.path.join(HERE, "PathSense_IEEE_Paper.docx")

SERIF = "Times New Roman"

# ----------------------------------------------------------------------------- helpers
def set_cols(section, num, space=360):
    sectPr = section._sectPr
    cols = sectPr.find(qn('w:cols'))
    if cols is None:
        cols = OxmlElement('w:cols'); sectPr.append(cols)
    cols.set(qn('w:num'), str(num))
    cols.set(qn('w:space'), str(space))
    cols.set(qn('w:equalWidth'), '1')

def set_margins(section):
    section.top_margin = Inches(0.75)
    section.bottom_margin = Inches(1.0)
    section.left_margin = Inches(0.625)
    section.right_margin = Inches(0.625)

def para(doc, text="", size=10, bold=False, italic=False, align=None,
         indent=0.0, space_before=0, space_after=0, font=SERIF, keep=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before); pf.space_after = Pt(space_after)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    if indent: pf.first_line_indent = Inches(indent)
    if align is not None: p.alignment = align
    if keep: pf.keep_with_next = True
    if text:
        r = p.add_run(text)
        r.font.name = font; r.font.size = Pt(size); r.bold = bold; r.italic = italic
        r._element.rPr.rFonts.set(qn('w:eastAsia'), font)
    return p

def rich(doc, chunks, size=10, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=0.2,
         space_before=0, space_after=0, font=SERIF):
    """chunks: list of (text, style) where style in {'', 'b', 'i', 'bi'}"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(space_before); pf.space_after = Pt(space_after)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    if indent: pf.first_line_indent = Inches(indent)
    p.alignment = align
    for text, st in chunks:
        r = p.add_run(text)
        r.font.name = font; r.font.size = Pt(size)
        r.bold = 'b' in st; r.italic = 'i' in st
        r._element.rPr.rFonts.set(qn('w:eastAsia'), font)
    return p

def body(doc, text, first=False):
    return rich(doc, [(text, '')], size=10, indent=0.0 if first else 0.2)

def h1(doc, text):
    return para(doc, text, size=10, align=WD_ALIGN_PARAGRAPH.CENTER,
                space_before=12, space_after=4, keep=True)

def h2(doc, text):
    return para(doc, text, size=10, italic=True, align=WD_ALIGN_PARAGRAPH.LEFT,
                space_before=8, space_after=3, keep=True)

def caption(doc, text, align=WD_ALIGN_PARAGRAPH.LEFT):
    p = doc.add_paragraph(); pf = p.paragraph_format
    pf.space_before = Pt(3); pf.space_after = Pt(9)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.alignment = align
    r = p.add_run(text); r.font.name = SERIF; r.font.size = Pt(8)
    return p

def figure(doc, fname, cap, width_in):
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(0)
    p.add_run().add_picture(os.path.join(FIG, fname), width=Inches(width_in))
    caption(doc, cap, WD_ALIGN_PARAGRAPH.LEFT)

def wide_figure2(doc, fname, cap, width_in=5.95):
    s = doc.add_section(WD_SECTION.CONTINUOUS); set_margins(s); set_cols(s, 1)
    figure(doc, fname, cap, width_in)
    s2 = doc.add_section(WD_SECTION.CONTINUOUS); set_margins(s2); set_cols(s2, 2)

def wide_figure(doc, fname, cap, width_in=5.95):
    s = doc.add_section(WD_SECTION.CONTINUOUS); set_margins(s); set_cols(s, 1)
    figure(doc, fname, cap, width_in)
    s2 = doc.add_section(WD_SECTION.CONTINUOUS); set_margins(s2); set_cols(s2, 2)

def no_split(t):
    """Stop a boxed block from breaking across a column or page."""
    for row in t.rows:
        trPr = row._tr.get_or_add_trPr()
        trPr.append(OxmlElement('w:cantSplit'))

def fix_layout(t, widths):
    """Fixed column widths + tight cell margins, so numbers stop wrapping."""
    tbl = t._tbl; tblPr = tbl.tblPr
    lay = OxmlElement('w:tblLayout'); lay.set(qn('w:type'), 'fixed'); tblPr.append(lay)
    w = OxmlElement('w:tblW')
    w.set(qn('w:w'), str(int(sum(widths) * 1440))); w.set(qn('w:type'), 'dxa')
    tblPr.append(w)
    mar = OxmlElement('w:tblCellMar')
    for side in ('left', 'right'):
        e = OxmlElement('w:' + side); e.set(qn('w:w'), '36'); e.set(qn('w:type'), 'dxa')
        mar.append(e)
    tblPr.append(mar)
    grid = tbl.find(qn('w:tblGrid'))
    if grid is not None:
        for gc, wd in zip(grid.findall(qn('w:gridCol')), widths):
            gc.set(qn('w:w'), str(int(wd * 1440)))

import re
_TOK = re.compile(r'\*\*(.+?)\*\*|\*(.+?)\*|~(.+?)~')
def parse_markup(text):
    """**bold**  *italic*  ~italic subscript~"""
    out, i = [], 0
    for m in _TOK.finditer(text):
        if m.start() > i: out.append((text[i:m.start()], {}))
        if m.group(1) is not None:   out.append((m.group(1), {'b': True}))
        elif m.group(2) is not None: out.append((m.group(2), {'i': True}))
        else:                        out.append((m.group(3), {'i': True, 'sub': True}))
        i = m.end()
    if i < len(text): out.append((text[i:], {}))
    return out

def bodym(doc, markup, first=False):
    """Body paragraph carrying real italic variables and true subscripts."""
    p = doc.add_paragraph(); pf = p.paragraph_format
    pf.space_before = Pt(0); pf.space_after = Pt(0)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    if not first: pf.first_line_indent = Inches(0.2)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    for text, st in parse_markup(markup):
        r = p.add_run(text)
        r.font.name = SERIF; r.font.size = Pt(10)
        r.bold = st.get('b', False); r.italic = st.get('i', False)
        if st.get('sub'): r.font.subscript = True
        r._element.rPr.rFonts.set(qn('w:eastAsia'), SERIF)
    return p

def shade(cell, hexcolor):
    tcPr = cell._tc.get_or_add_tcPr()
    sh = OxmlElement('w:shd'); sh.set(qn('w:val'), 'clear')
    sh.set(qn('w:fill'), hexcolor); tcPr.append(sh)

def table(doc, rows, widths=None, size=8, header=True, align_right_from=1):
    t = doc.add_table(rows=0, cols=len(rows[0]))
    t.style = 'Table Grid'
    t.autofit = False
    for ri, row in enumerate(rows):
        cells = t.add_row().cells
        for ci, val in enumerate(row):
            cells[ci].text = ""
            p = cells[ci].paragraphs[0]
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            p.alignment = (WD_ALIGN_PARAGRAPH.LEFT if ci < align_right_from
                           else WD_ALIGN_PARAGRAPH.CENTER)
            r = p.add_run(str(val))
            r.font.name = SERIF; r.font.size = Pt(size)
            r.bold = (header and ri == 0)
            if header and ri == 0:
                shade(cells[ci], "EDEDEB")
            if widths:
                cells[ci].width = Inches(widths[ci])
    if widths:
        fix_layout(t, widths)
    return t

def algo(doc, title, lines):
    """Numbered algorithm block, boxed."""
    t = doc.add_table(rows=1, cols=1); t.style = 'Table Grid'
    c = t.rows[0].cells[0]
    c.text = ""
    p = c.paragraphs[0]
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run(title); r.font.name = SERIF; r.font.size = Pt(8); r.bold = True
    for i, (indent, txt) in enumerate(lines, 1):
        pp = c.add_paragraph()
        pp.paragraph_format.space_before = Pt(0); pp.paragraph_format.space_after = Pt(0)
        pp.paragraph_format.left_indent = Inches(0.12 + 0.11 * indent)
        pp.paragraph_format.first_line_indent = Inches(-0.12)
        rr = pp.add_run(f"{i:>2}:  {txt}")
        rr.font.name = SERIF; rr.font.size = Pt(8)
    no_split(t)
    doc.add_paragraph().paragraph_format.space_after = Pt(4)

# ----------------------------------------------------------------------------- document
doc = Document()
st = doc.styles['Normal']
st.font.name = SERIF; st.font.size = Pt(10)
st.element.rPr.rFonts.set(qn('w:eastAsia'), SERIF)
st.paragraph_format.space_after = Pt(0)
st.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE

s0 = doc.sections[0]; set_margins(s0); set_cols(s0, 1)

# ---- title block (spans both columns) ----
para(doc, "Fast Enough to See, Too Slow to Say: Measuring and Closing the "
          "Audio Bottleneck in a Real-Time Pothole Warning Aid",
     size=20, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=12)

para(doc, "Allen Gayle", size=11, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=1)
para(doc, "Department of Artificial Intelligence and Data Science",
     size=9, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
para(doc, "Karunya Institute of Technology and Sciences, Coimbatore, India",
     size=9, italic=True, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=0)
para(doc, "[[NEEDS INPUT: email]]   ·   [[NEEDS INPUT: co-authors and affiliations]]",
     size=9, align=WD_ALIGN_PARAGRAPH.CENTER, space_after=14)

s1 = doc.add_section(WD_SECTION.CONTINUOUS); set_margins(s1); set_cols(s1, 2)

# ---- abstract ----
rich(doc, [
    ("Abstract—", 'bi'),
    ("A camera-based walking aid that names road hazards aloud is normally engineered "
     "as a detection problem, and detector speed is treated as the constraint that "
     "matters. We built such a system from a YOLOv8n pothole detector, a lateral "
     "guidance rule and a browser speech interface, then instrumented every stage of "
     "it. On a 15 s, 1280×720 clip the detector needs 30.3 to 48.8 ms per frame on a "
     "laptop CPU with no CUDA device, which fits inside the client's 110 ms capture "
     "period with room to spare. The guidance decision it feeds changes 5.73 times per "
     "second, while one spoken alert occupies the channel for 1631 ms, measured across "
     "80 renderings spanning two voices and four speaking rates and confirmed to within "
     "2.0 % by the WAV files the deployed system wrote during a live session. We adopt "
     "a stricter success criterion than completion: an utterance is valid only if the "
     "command it names is still current when it ends. By that measure the deployed "
     "system delivers 2.6 % of what it says. We then close the loop. A speech governor "
     "admits a command only once it has outlasted a dwell requirement scaled to the "
     "measured utterance duration, a proximity-weighted rule cuts uninformative output "
     "from 40.8 % to 21.6 %, and replacing sentences with 167 ms earcons removes the "
     "term the mismatch turns on. Together they raise validity from 2.6 % to 72.2 % "
     "while announcing more commands sooner than the deployed system does, and to "
     "94.1 % if roughly one second of onset latency is acceptable. The auditory "
     "channel, not the detector, sets the design budget for speech-based navigation "
     "aids, and it is a budget that can be met.", 'b'),
], size=9, indent=0.0, space_after=6)

rich(doc, [
    ("Index Terms—", 'bi'),
    ("Assistive technology, auditory displays, earcons, object detection, real-time "
     "systems, speech synthesis.", 'b'),
], size=9, indent=0.0, space_after=8)

# ============================================================ I. INTRODUCTION
h1(doc, "I.  Introduction")

body(doc,
 "Potholes are a walking hazard before they are a driving hazard: a car wheel absorbs "
 "the depression that turns an ankle. For a pedestrian with limited vision a pothole is "
 "close to a worst case, since it sits below the arc of a long cane swept at a shallow "
 "angle, breaks no skyline, and on a wet road can be optically indistinguishable from a "
 "puddle. Systems built to help have converged on one shape: a body-worn camera streams "
 "frames, a detector locates the hazard, a rule turns boxes into an instruction, and a "
 "synthesiser speaks it into an earphone. Almost all reported engineering effort goes "
 "into the second of those four stages.", first=True)

body(doc,
 "There are good reasons for that. Single-stage detection is what made the category "
 "feasible [1], and the accuracy of pothole detectors is measurable, comparable and "
 "improving [4], [5]. Our own detector follows the standard recipe. It is a YOLOv8n "
 "backbone of 3.01 M parameters, initialised from COCO weights [2] and fine-tuned for "
 "50 epochs on a single pothole class. It reaches mAP@0.5 of 0.463 and needs between "
 "30.3 and 48.8 ms per frame on an Intel i7-12650HX with no GPU available. The client "
 "asks for a frame every 110 ms. Measured against that budget the detector has about "
 "half its time spare, and by the usual accounting the system is real-time and the "
 "work is done.")

body(doc,
 "The usual accounting stops one stage too early. Speech is serial. An instruction "
 "occupies the auditory channel for as long as it takes to say, and a second "
 "instruction cannot be delivered without either queuing behind the first or cutting "
 "it off. Neither option is free for a walking user. We measured how often our own "
 "guidance stage changes its answer, and how long the utterances the system actually "
 "produced last, and found the two rates are not compatible by an order of magnitude. "
 "We therefore treat the aid as a pipeline whose slowest human-facing stage sets the "
 "budget for every stage above it, and we instrument all four stages rather than the "
 "one that has a leaderboard.")

body(doc,
 "Diagnosis alone would leave the more useful half of the question unanswered, so we "
 "also ask what has to change. Three things do, and none of them is the detector. The "
 "scheduler has to know how long speech takes, which means measuring it at run time "
 "rather than encoding a constant chosen by hand. The guidance rule has to prefer the "
 "hazard that is near over the hazard that is centred, which costs one arithmetic "
 "expression over geometry the detector already returns. And the output token has to "
 "be short enough to fit the interval it describes, which is a representation choice "
 "rather than an engineering constraint. We implement all three, and measure them "
 "against the same recorded stream that exposed the problem.")

body(doc, "This paper contributes the following.")

for txt in [
 "1)  A direct measurement of the rate mismatch in a working aid. The guidance command "
 "has a mean lifetime of 172.4 ms while one delivered alert occupies 1631 ms, a factor "
 "of 9.5. We give the method for measuring both on any comparable system.",
 "2)  A validity criterion, and the observation that it is not the same as completion. "
 "An utterance that finishes uninterrupted can still describe a world that has moved "
 "on. Scored on completion the deployed system delivers 5.1 % of its utterances; "
 "scored on validity it delivers 2.6 %.",
 "3)  A measurement of τ, the cost of one delivered command, as a distribution rather "
 "than a constant: 80 renderings across two voices and four speaking rates, plus "
 "earcons. Sentences occupy 1631 ms, single words 1302 ms and earcons 167 ms. A fixed "
 "891 ms of synthesiser padding, not the words, dominates the short forms.",
 "4)  An adaptive speech governor that scales its dwell requirement to the measured "
 "τ instead of a hand-set constant, and a proximity-weighted guidance rule that cuts "
 "uninformative output from 40.8 % to 21.6 % at unchanged stability. Combined with "
 "earcons they raise validity from 2.6 % to 72.2 % with lower onset latency and higher "
 "coverage than the deployed system, and to 94.1 % if 1.1 s of latency is acceptable.",
 "5)  A full CPU-only latency profile: per-stage cost, a resolution sweep from 320 to "
 "640 px, and the ±25 % run-to-run variation we observed across four identical passes "
 "on an unmanaged consumer laptop.",
]:
    rich(doc, [(txt, '')], size=10, indent=0.0, space_before=2)

# ============================================================ II. RELATED WORK
h1(doc, "II.  Related Work")

h2(doc, "A.  Road hazard detection with single-stage networks")
body(doc,
 "Redmon et al. [1] replaced region proposal with one regression pass over a grid, "
 "which is why a three-million-parameter detector runs on a CPU at all, and Terven "
 "et al. [3] trace the revisions from there to the anchor-free head we use. Applied "
 "pothole work has followed the accuracy gradient: Khare et al. [5] train YOLOv8 on "
 "potholes, sewer covers and manholes and compare mAP against earlier generations, "
 "while Yurdakul and Tasdemir [4] add depth so that pothole dimensions can be measured "
 "rather than only located; a recent review surveys the field [10]. These papers "
 "report detection quality and inference speed. What happens to a detection after it "
 "leaves the detector is out of their scope, and it is where we look.", first=True)

h2(doc, "B.  Vision-based aids for pedestrians who cannot see the hazard")
body(doc,
 "Rodríguez et al. [6] built a wearable stereo system that bins obstacles into a polar "
 "grid and signals them with bone-conducted beeps of varying frequency. Their use of "
 "non-speech audio reads as an engineering decision rather than a stylistic one, since "
 "a beep occupies the channel for tens of milliseconds where a sentence occupies it "
 "for over a second, and our measurements put a number on that intuition. Later "
 "systems fold a YOLO detector into smart glasses and speak object names [13], and "
 "spatial audio has been used to encode direction without words [11]. The trend runs "
 "towards richer "
 "spoken description. We locate a ceiling on it set by speech itself.", first=True)

h2(doc, "C.  The auditory channel as a scarce resource")
body(doc,
 "Auditory display research has treated output time as a budget for decades. Walker "
 "et al. [7], [8] introduced spearcons, speech compressed past intelligibility but "
 "still identifiable as a signature, and measured faster and more accurate menu "
 "navigation than either hierarchical earcons or full speech; short-range navigation "
 "work reports auditory feedback carrying a heavier cognitive load than haptic for "
 "cane users [12]. That literature addresses menus and waypoints, where information "
 "arrives when the user asks for it. We connect it to the output of a per-frame "
 "detector, where arrival rate is set by a frame loop and is an order of magnitude "
 "higher.", first=True)

# ============================================================ III. SYSTEM
h1(doc, "III.  System Design and Formulation")

h2(doc, "A.  Notation and what the system is trying to achieve")
bodym(doc,
 "Let *f*~t~ be the frame captured at time *t* from a stream of width *W* and height "
 "*H*. The detector *D* maps a frame to a set of boxes *B*~t~ = {(*x*₁, *y*₁, "
 "*x*₂, *y*₂, *c*)}, where *c* is a confidence score. A guidance function *g* "
 "maps that set to one command from the alphabet *C* = {path clear, pothole detected, "
 "pothole ahead, move left, move right}. A speech scheduler *S* consumes the resulting "
 "command stream and decides which commands are actually uttered. Let τ~u~ denote "
 "the wall-clock duration of one spoken command.", first=True)

bodym(doc,
 "The property the user needs is not that a command is correct when it is issued. It "
 "is that the command is still correct when the sentence finishes. We call a speech "
 "event beginning at time *t* valid when *g*~s~ = *g*~t~ for every *s* in [*t*, *t* + "
 "τ~u~]. That definition makes the design target explicit: the mean lifetime of a "
 "command must exceed τ~u~, or most of what the user hears describes a world that "
 "has already changed. Sections V-C and V-D measure both quantities directly.")

h2(doc, "B.  Architecture")
body(doc,
 "The system splits across a browser client and a Python server, shown in Fig. 1. The "
 "client acquires frames through getUserMedia, encodes each as JPEG at quality 0.75, "
 "and posts it on a 110 ms interval; a single outstanding request is enforced by an "
 "in-flight flag, so the client applies back-pressure rather than queueing when the "
 "server runs slow. The FastAPI server decodes the frame, runs the detector, applies "
 "the guidance rule and returns boxes and command as JSON. The client draws the boxes, "
 "passes the command through the scheduler, and speaks what survives.", first=True)

body(doc,
 "PyTorch 2.9.1 reports no CUDA device on the deployment machine, so all inference "
 "reported here is CPU inference. A second server path exists for whole-file "
 "processing, which runs the detector on every third frame and synthesises alerts to "
 "WAV with pyttsx3 at 150 words per minute. Those WAV files are the source of the "
 "utterance durations in Section V-D.")

h2(doc, "C.  Detector")
body(doc,
 "We fine-tune YOLOv8n from COCO-pretrained weights for a single class. Table I lists "
 "every hyperparameter, all of them read back from the trained checkpoint rather than "
 "from a training script, so the table describes the model that is actually deployed. "
 "Mosaic augmentation is disabled for the final ten epochs. At inference the deployed "
 "endpoint uses a confidence threshold of 0.35 and an IoU threshold of 0.45 at 640 px, "
 "which are stricter on confidence than the whole-file path.", first=True)

table(doc, [
 ["Parameter", "Value"],
 ["Backbone / init", "YOLOv8n, COCO-pretrained, 3.01 M par."],
 ["Classes", "1 (pothole)"],
 ["Epochs / batch / imgsz", "50 / 16 / 640"],
 ["Optimizer / lr0 → lrf", "auto / 0.01 → 0.01"],
 ["Loss gains (box/cls/dfl)", "7.5 / 0.5 / 1.5"],
 ["Mosaic / flip LR", "1.0, off last 10 ep. / 0.5"],
 ["Seed / deterministic", "0 / true"],
 ["Inference (deployed)", "conf 0.35, IoU 0.45, 640 px"],
], widths=[1.62, 1.78], size=7.5)
caption(doc,
 "TABLE I.  Training and inference settings, read back from the deployed checkpoint "
 "rather than from a script, so they describe the weights actually in service.")

h2(doc, "D.  Lateral guidance rule")
body(doc,
 "The rule divides the frame into vertical thirds and reasons only about horizontal "
 "position. It is deliberately simple, and Section VI is honest about what that costs.",
 first=True)

algo(doc, "Algorithm 1  Lateral guidance from detections", [
 (0, "Input: boxes B, frame width W"),
 (0, "Output: command in C"),
 (0, "if B is empty then return path clear"),
 (0, "for each b in B: cx(b) ← (x1 + x2) / 2"),
 (0, "L ← { b : cx(b) < W/3 }"),
 (0, "R ← { b : cx(b) > 2W/3 }"),
 (0, "if L ≠ ∅ and R ≠ ∅ then return pothole ahead"),
 (0, "b* ← arg min over B of ( |cx(b) − W/2|, −c(b) )"),
 (0, "if cx(b*) < W/3 then return move right"),
 (0, "if cx(b*) > 2W/3 then return move left"),
 (0, "return pothole detected"),
])

body(doc,
 "Line 8 selects the detection closest to the centre of the frame and breaks ties "
 "towards higher confidence, so the command describes the hazard most likely to be "
 "stepped in rather than the one the detector is most sure about. Lines 9 and 10 "
 "produce an avoidance direction away from that hazard. The client mirrors left and "
 "right before speaking, because the preview shown on screen is mirrored.", first=True)

h2(doc, "E.  Proximity-weighted hazard selection")
body(doc,
 "Algorithm 1 asks which hazard is most central. The question the walker needs "
 "answered is which hazard is nearest, and the two come apart whenever a distant "
 "pothole sits in the middle third of the frame. We add an ordinal proximity score "
 "built from geometry the detector already returns, with no depth sensor and no "
 "second network. For a ground-plane hazard seen by a forward-facing camera, apparent "
 "size grows as the inverse square of distance and the bottom edge of the box moves "
 "down the image, so for a box b in a frame of width W and height H we take",
 first=True)

bodym(doc,
 "        *u*(*b*) = λ · √(*area*(*b*) / *WH*) + (1 − λ) · *y*₂(*b*) / *H*,")

body(doc,
 "where the square root linearises the area term so that both cues scale with inverse "
 "distance and combine on comparable ranges. Selection then takes the highest-scoring "
 "detection rather than the most central one, and hazards scoring below a floor are "
 "not announced at all. We stress what this is not: it is an ordinal cue, not metric "
 "depth, and no depth claim is made anywhere in this paper. An ordinal cue is "
 "nonetheless sufficient for the only question the rule actually asks, which is which "
 "of the hazards visible right now deserves the channel. Both λ and the floor are "
 "swept in Section V-E rather than reported at a single flattering value.")

h2(doc, "F.  Two-stage stabiliser")
body(doc,
 "A per-frame command stream cannot be spoken directly, so the client interposes two "
 "stages before the synthesiser.", first=True)

body(doc,
 "Stage 1 rides through short detection dropouts by reusing the last stable command "
 "for up to 900 ms or seven consecutive misses, whichever expires later. Stage 2 emits "
 "only on a change of command, and latches the all-clear so a clear path is announced "
 "once rather than continuously. One further behaviour matters for the results: each "
 "emission cancels any utterance still playing, so a new command silences the previous "
 "sentence mid-word rather than waiting for it.", first=True)

h2(doc, "G.  Adaptive speech-rate governor")
bodym(doc,
 "Both constants in the deployed stabiliser were set by hand and neither refers to τ~u~. A "
 "scheduler that does not know how long speech takes cannot enforce the validity "
 "property of Section III-A; it can only fail it more or less often. Algorithm 2 "
 "closes that loop. It maintains a running estimate τ̂ of utterance duration, updated "
 "from the utterances the system itself produces, and admits a command only once that "
 "command has already held steady for a dwell requirement expressed in units of τ̂:",
 first=True)

bodym(doc, "        *D* = α · τ̂.")

body(doc,
 "The reasoning is that a command which has not survived ατ̂ of observation has little "
 "prospect of surviving the τ̂ it would take to say. Setting α = 0 recovers "
 "edge-triggered behaviour. Larger α buys validity and pays in two currencies we "
 "report rather than hide: onset latency, how stale a command is when speech begins, "
 "and coverage, the fraction of distinct commands ever announced. A scheduler that "
 "says nothing is trivially valid, so neither may be omitted. Because a dwell "
 "requirement would otherwise delay exactly the commands that must not wait, a rise in "
 "urgency past a threshold pre-empts both the dwell requirement and any utterance in "
 "progress; this is where the proximity score re-enters as a scheduling signal rather "
 "than a selection one.")

algo(doc, "Algorithm 2  Adaptive speech governor", [
 (0, "State: τ̂, candidate, t_cand, last_spoken, busy_until, u_spoken"),
 (0, "Input: time t, command g, urgency u"),
 (0, "if g ≠ candidate then candidate ← g; t_cand ← t"),
 (0, "if g = last_spoken then return silent"),
 (0, "escalating ← (u − u_spoken) ≥ δ"),
 (0, "if t < busy_until and not escalating then return silent"),
 (0, "if (t − t_cand) < α·τ̂ and not escalating then return silent"),
 (0, "τ ← measured duration of g under the active encoding"),
 (0, "speak g; last_spoken ← g; busy_until ← t + τ; u_spoken ← u"),
 (0, "τ̂ ← (1 − β)·τ̂ + β·τ"),
])

h2(doc, "H.  Output encodings")
bodym(doc,
 "The governor rations the channel; it cannot make the channel wider. That term is "
 "τ~u~ itself, which is set by how the command is represented. We implement three "
 "encodings of the identical command alphabet, so that the cost of the representation "
 "can be measured instead of argued about. The *sentence* form is what the system "
 "deploys. The *word* form carries the same instruction in one lexical item, so "
 "“move left” becomes “left” and “pothole ahead” becomes “stop”. The *earcon* form "
 "is non-speech: a short tone sequence in which direction is carried by pitch contour, "
 "a falling pair for left and a rising pair for right, each shaped by a 5 ms "
 "raised-cosine ramp so that the onset does not click. Nothing about the guidance "
 "decision changes across the three. Only the time it takes to deliver it changes.",
 first=True)

wide_figure2(doc, "fig1_architecture.png",
 "Fig. 1.  The four pipeline stages, with the measured cost of each. The detector "
 "finishes in 30–49 ms and the network round trip fits inside the 110 ms capture "
 "period, so the first three stages are not the constraint. The fourth stage needs "
 "1600 ms to deliver one command and is where the pipeline stalls.")

# ============================================================ IV. SETUP
h1(doc, "IV.  Experimental Setup")

body(doc,
 "All runtime measurements were taken on one machine: an Intel Core i7-12650HX with 20 "
 "logical cores and 15.7 GB of RAM, running Windows 11, with PyTorch 2.9.1 in CPU-only "
 "configuration and Ultralytics 8.3.241. No GPU was available to the process, which "
 "matches the intended deployment target of an unaccelerated portable device more "
 "closely than a workstation benchmark would.", first=True)

body(doc,
 "The evaluation clip is a 15.00 s road video at 1280×720 and 25 fps, giving 375 "
 "frames, every one processed. It carries no frame-level ground truth, so detection "
 "counts in Section V are reported as yield, the number of boxes the deployed "
 "thresholds accept, and never as precision or recall; detector accuracy is reported "
 "only from the validation split recorded in the training checkpoint.")

body(doc,
 "Latency is measured around the full predict call at the deployed settings after five "
 "discarded warm-up inferences, and because a laptop CPU throttles, the 640 px "
 "configuration was repeated three further times from cold. Command lifetime comes "
 "from running Algorithm 1 on every frame and measuring maximal runs of identical "
 "consecutive commands at the 25 fps source rate.")

body(doc,
 "The scheduler comparison replays one cached detection pass so that every rule and "
 "every scheduler sees identical perception, on the client's real 110 ms grid. This is "
 "a replay rather than a set of live trials, which we regard as the main methodological "
 "limitation of Section V-F: it isolates the scheduler by holding perception fixed, and "
 "in exchange it cannot capture any effect a different speech pattern would have on the "
 "walker or the camera. Utterance duration is never simulated. Speech is rendered to "
 "WAV and decoded for its true length across both installed SAPI5 voices at 120, 150, "
 "180 and 200 wpm, 80 renderings in all, and earcons are decoded the same way. We "
 "report both the full file length and a span trimmed at −40 dBFS, because the "
 "synthesiser pads every utterance with silence and that padding is part of what the "
 "channel actually costs. As a check on the whole chain, the same procedure is applied "
 "to the 16 WAV files the deployed system wrote during a live session on 19 February "
 "2026.")

body(doc,
 "[[NEEDS INPUT: dataset name, source, licence, image counts and train/validation "
 "split. The training checkpoint records only the filename data.yaml, and that file is "
 "not in the repository. Section IV cannot be reproduced without it.]]")

# ============================================================ V. RESULTS
h1(doc, "V.  Results and Discussion")

h2(doc, "A.  Detector training")
body(doc,
 "Fifty epochs took 5852 s, averaging 117 s per epoch, and the final model reaches "
 "precision 0.556, recall 0.466, mAP@0.5 of 0.463 and mAP@0.5:0.95 of 0.187. Two "
 "things about that need saying plainly. The model is under-trained: mAP@0.5 rose by "
 "0.048 across the last ten epochs and was still climbing at epoch 50, so the stopping "
 "point was a budget decision, not convergence. And the saved checkpoint is not the "
 "best one, since mAP@0.5 peaked at 0.475 on epoch 49. Neither fact is fatal here, "
 "because our argument concerns the stages downstream of the detector and holds for "
 "any detector of roughly this quality, but an accuracy claim built on these numbers "
 "would be weak.", first=True)

h2(doc, "B.  Server-side latency")
body(doc,
 "Table II gives the per-stage cost at the deployed configuration. Inference accounts "
 "for 94.1 % of the server's per-frame time; decoding and post-processing together "
 "cost about 2 ms and are not worth optimising.", first=True)

table(doc, [
 ["Stage", "Mean", "Med.", "Std", "p95", "Min", "Max"],
 ["Pre-process", "1.34", "1.29", "0.15", "1.60", "1.08", "2.42"],
 ["Inference", "48.77", "48.63", "3.40", "54.56", "39.07", "62.43"],
 ["Post-process", "0.82", "0.78", "0.51", "1.30", "0.43", "7.95"],
 ["End-to-end", "51.81", "51.56", "3.51", "57.79", "41.81", "67.21"],
], widths=[0.86, 0.44, 0.44, 0.38, 0.44, 0.44, 0.44], size=7)
caption(doc,
 "TABLE II.  Server cost per frame in ms at 1280×720 and 640 px inference, 375 frames, "
 "CPU only. Inference is 94.1 % of the total, so the frame pipeline is detector-bound "
 "and nothing else on the server is worth tuning.")

body(doc,
 "Three further passes gave end-to-end means of 32.17, 32.34 and 47.13 ms, so "
 "inference alone ranges from 30.3 to 48.8 ms across four identical runs, a spread of "
 "about ±25 % attributable to thermal behaviour on an unmanaged laptop. We report the "
 "range rather than the fastest pass; every value in it clears the 110 ms capture "
 "period, so the argument is unaffected by the choice. The resolution sweep in "
 "Sweeping resolution drops latency to 16.25 ms at 320 px, with detection yield behaving "
 "non-monotonically, with 861 boxes at 320 px, 1055 at 512 px and 701 at 640 px. "
 "Without ground truth on this clip we cannot say which of those are correct, so the "
 "honest reading is that our choice of 640 px is not justified by anything we "
 "measured.", first=True)

h2(doc, "C.  The guidance stream")
body(doc,
 "Across 375 frames the detector accepted 701 boxes, with at least one detection in "
 "77.1 % of frames and a mean of 1.87 per frame; confidences average 0.52 against a "
 "0.35 threshold. The command stream those detections produce changes 86 times over "
 "the clip, or 5.73 times per second. The mean command run lasts 4.31 frames, or "
 "172.4 ms, the median only two frames, and 72 of the 87 runs, 82.8 %, are shorter "
 "than 250 ms.", first=True)

body(doc,
 "The distribution of commands is skewed in a way that works against the user. The "
 "single most frequent output is the bare centre alert at 40.8 % of frames, which "
 "tells a walker that something is in front of them without telling them where to put "
 "their foot. The two commands that carry an avoidance direction account for 20.0 % "
 "between them, and they are lopsided: move right occurs on 16.3 % of frames and move "
 "left on 3.7 %. We take that asymmetry as a property of this particular clip rather "
 "than of the method, and it is a reason not to generalise from a single video.")

h2(doc, "D.  The audio channel")
body(doc,
 "During a live session the system wrote 16 alert files in 6.180 s, a rate of 2.59 "
 "alerts per second. The mean gap between consecutive alerts was 412.0 ms and the "
 "median 283.3 ms, with 8 of the 15 gaps falling under 300 ms. Every file decodes and "
 "none is empty. Their mean duration is 1599.9 ms.", first=True)

body(doc,
 "Those two numbers are the result. The system generates a new alert every 412 ms on "
 "average and each alert needs 1600 ms to deliver, so it is producing speech 3.9 times "
 "faster than speech can be delivered. Measured against command lifetime instead, the "
 "ratio is 9.5. Because each emission cancels the utterance in progress, the user does "
 "not hear a queue of stale instructions. They hear the first fragment of a sequence "
 "of instructions, none of which completes.")

body(doc,
 "Since the entire argument turns on that one constant, we measured it as a "
 "distribution instead of trusting a single session. Table III renders every command "
 "in every encoding at four speaking rates on both installed voices, 80 speech "
 "renderings in all, and reads the duration back from each decoded WAV. Two durations "
 "have to be distinguished. The rendered file is what the channel is occupied for when "
 "the server plays a WAV. The silence-trimmed span is the intrinsic cost of the token, "
 "and the gap between them is a fixed 891 ms of synthesiser padding that SAPI5 applies "
 "regardless of what was said.")

table(doc, [
 ["Encoding", "File", "Trimmed", "n"],
 ["Sentence (deployed)", "1631 ms", "740 ms", "40"],
 ["Single word", "1302 ms", "436 ms", "40"],
 ["Earcon", "167 ms", "166 ms", "5"],
], widths=[1.45, 0.62, 0.62, 0.35], size=7.5)
caption(doc,
 "TABLE III.  τ by output encoding, decoded from rendered WAV files. Speech spans "
 "two voices and 120–200 wpm. The 891 ms difference between the two sentence columns "
 "is synthesiser padding, and because it is fixed it dominates the short forms: moving "
 "from a sentence to a single word saves 41 % of the token but only 20 % of the "
 "channel. The earcon is synthesised directly and carries no padding.")

body(doc,
 "The sentence figure of 1631 ms sits 2.0 % from the 1599.9 ms measured on the 16 WAV "
 "files the deployed system wrote on a different day from a different input. Two "
 "independent measurements of τ agreeing that closely is what licenses us to treat it "
 "as a property of the output stage rather than of one recording.", first=True)

body(doc,
 "The practical consequence is that shortening the words is close to useless while the "
 "padding remains. Only the earcon, at 167 ms, changes the order of magnitude, and it "
 "does so by a factor of 9.8 against the deployed sentence.")

body(doc,
 "Re-running the full scheduler comparison at each of the eight measured speech "
 "conditions bounds how much of this depends on one synthesiser setting. The deployed "
 "configuration scores between 0.0 % and 5.1 % valid across all eight, mean 1.9 %. The "
 "earcon configuration scores 72.2 % at every one of them, because an earcon is "
 "synthesised directly and its duration does not depend on a voice or a speaking rate "
 "at all. The proposed design is not merely better on this machine; it removes the "
 "dependence on the synthesiser that made the original constant fragile.")

figure(doc, "fig4_validity.png",
 "Fig. 2.  Validity against staleness across every governor setting. The deployed "
 "system is the star at the lower left. The earcon curve is not a better point on the "
 "same trade-off; it is a different trade-off, reaching validity the speech encodings "
 "cannot reach at any latency.", 3.35)

h2(doc, "E.  What proximity weighting changes")
body(doc,
 "Over the 701 accepted boxes the proximity score of Section III-E has a mean of 0.371 "
 "and a median of 0.350, with a quartile range of 0.275 to 0.470, so the clip does "
 "contain a usable spread of near and far hazards rather than a single cluster. "
 "Sweeping the floor from 0 to 0.45 at λ = 0.5, we take 0.35 as the operating point: "
 "it is where uninformative output is nearly halved while run length and switch rate "
 "stay within 3 % of the deployed rule. Higher floors keep improving the content and "
 "start suppressing real hazards, which is not a trade this system gets to make.",
 first=True)

table(doc, [
 ["Guidance rule", "Run", "Switch/s", "Uninform.", "Action."],
 ["Deployed (centre-most)", "172.4 ms", "5.73", "40.8 %", "36.3 %"],
 ["Proximity (λ 0.5, floor 0.35)", "168.5 ms", "5.87", "21.6 %", "45.6 %"],
], widths=[1.55, 0.55, 0.5, 0.55, 0.45], size=7.5)
caption(doc,
 "TABLE IV.  Proximity weighting nearly halves the share of output spent on the bare "
 "centre alert and raises actionable output by 9.3 points, at a cost of 3.9 ms of mean "
 "run length. It changes what the system says. It does not change how fast it changes "
 "its mind.")

body(doc,
 "That last point is the useful one, and it is a negative result we want on the record. "
 "The uninformative share falls from 40.8 % to 21.6 %, but mean run length falls "
 "slightly too, from 172.4 ms to 168.5 ms, and the switch rate rises from 5.73 to 5.87 "
 "per second. A better guidance rule does not buy a slower guidance stream. The content "
 "problem and the rate problem are separable, and only the second one is a scheduling "
 "problem. Nothing in Section V-F could have been obtained by improving Algorithm 1.",
 first=True)

h2(doc, "F.  Schedulers, and what actually closes the gap")
body(doc,
 "Table V replays the same measured stream through every scheduler on the client's "
 "110 ms grid, scoring each on both criteria of Section III-A. The distinction earns "
 "its place immediately: the deployed configuration finishes 5.1 % of its utterances "
 "uninterrupted but only 2.6 % of them are still true when they end. Half of what "
 "little the deployed system delivers intact is already stale on arrival.", first=True)

table(doc, [
 ["Configuration", "Ev/s", "Valid", "Onset", "Announced"],
 ["Sentence, no scheduler", "9.13", "0.7 %", "0 ms", "100 %"],
 ["Sentence, fixed (deployed)", "2.60", "2.6 %", "189 ms", "93.3 %"],
 ["Earcon, fixed stabiliser", "1.60", "58.3 %", "1991 ms", "92.9 %"],
 ["Earcon, governor α = 0", "2.40", "72.2 %", "152 ms", "100 %"],
 ["Earcon, governor α = 0.75", "1.13", "94.1 %", "1065 ms", "83.3 %"],
], widths=[1.5, 0.42, 0.5, 0.53, 0.65], size=7.5)
caption(doc,
 "TABLE V.  All rows replay one measured command stream at the deployed 110 ms client "
 "cadence, with τ taken per command from Table III. Rows 3–5 also use the "
 "proximity-weighted rule. Validity is the Section III-A criterion; onset latency and "
 "the announced share are the costs of waiting, reported so that a scheduler cannot "
 "buy validity by falling silent.")

body(doc,
 "The fourth row is the result. Against the deployed system it raises validity from "
 "2.6 % to 72.2 %, a factor of 27.8, and it does so while announcing every distinct "
 "command rather than 93.3 % of them, and while starting to speak 37 ms sooner. It is "
 "not a trade. It dominates the deployed configuration on validity, on coverage and on "
 "latency at once, at a marginally lower speech rate. Accepting about a second of "
 "onset latency buys the fifth row, 94.1 % validity, which is a genuine trade and one "
 "a deployment might reasonably refuse.", first=True)

body(doc,
 "The two mechanisms are not interchangeable and Fig. 3 separates them. Holding the "
 "encoding at sentences, the governor lifts validity only from 2.6 % to 9.1 %, because "
 "no admission policy makes a 1631 ms utterance fit a 172 ms command. Holding the "
 "scheduler fixed and switching to earcons reaches 58.3 %, but at 1991 ms of onset "
 "latency, because a hand-set 900 ms hold is far larger than the 167 ms it now "
 "schedules around. The encoding supplies the headroom; the governor spends it well.")

figure(doc, "fig5_scheduler.png",
 "Fig. 3.  Encoding and scheduler are not substitutes. No scheduler rescues the "
 "sentence form, and the fixed stabiliser leaves most of the earcon headroom unspent. "
 "Only the two together reach 94.1 %.", 3.35)

h2(doc, "G.  Discussion")
body(doc,
 "The shape of these results inverts the usual optimisation target. Every stage before "
 "the earphone is comfortably inside budget: the detector finishes in 30 to 49 ms "
 "against a 110 ms period, and at 320 px it finishes in 16 ms. The claim that follows "
 "is that making the perception stage faster makes the delivered result worse, and "
 "Table VI measures it rather than asserting it. Replaying the same stream at capture "
 "periods from 55 to 880 ms, command lifetime on the polling grid grows from 200 ms to "
 "2640 ms, and the deployed configuration gets *better* as the camera is slowed down, "
 "from 0.0 % valid at 55 ms to 20.0 % at 880 ms. A pipeline whose output improves when "
 "its front end is throttled is an unusual object, and it is the reason the mismatch is "
 "easy to miss when only detector metrics are reported.", first=True)

table(doc, [
 ["Capture period", "55", "110", "220", "440", "880"],
 ["Command lifetime (ms)", "200", "335", "690", "1283", "2640"],
 ["Deployed valid", "0.0", "2.6", "0.0", "16.7", "20.0"],
 ["Earcon + gov. valid", "34.8", "72.2", "100", "100", "100"],
], widths=[1.35, 0.4, 0.4, 0.4, 0.42, 0.42], size=7.5)
caption(doc,
 "TABLE VI.  Capture period swept over the same recorded stream, in ms; validity in %. "
 "The deployed configuration improves as the camera slows, which is the inversion "
 "stated above. The proposed configuration moves the other way and saturates at 220 ms, "
 "so it converts a faster front end from a liability back into slack. The 880 ms column "
 "yields few speech events and its percentages are correspondingly coarse.")

body(doc,
 "The proposed configuration behaves in the opposite direction, rising from 34.8 % to "
 "100 % and saturating once the capture period reaches 220 ms. This matters more than "
 "the headline number. Under the deployed design a faster detector is actively harmful, "
 "so the engineering incentive points the wrong way; under a governor that knows how "
 "long delivery takes, extra perception speed is simply unspent slack.", first=True)

body(doc,
 "The obvious objection to the diagnosis is that our stabiliser is simply too weak, "
 "and that a longer hold would fix it. Table V answers that directly. Holding the "
 "sentence encoding and giving the governor an arbitrarily large dwell requirement "
 "never carries validity past 33 %, and it reaches even that only by dropping 62 % of "
 "commands and speaking almost six seconds late. No admission policy closes an order "
 "of magnitude, because scheduling redistributes channel time and the deficit here is "
 "in the total. This is the sense in which the bottleneck is structural rather than a "
 "tuning failure.")

body(doc,
 "What does close it is changing τ, and the measurement is more specific than “use "
 "shorter tokens”. Moving from a sentence to a single word shortens the spoken content "
 "by 41 % but the occupied channel by only 20 %, because 891 ms of synthesiser padding "
 "survives the edit. A system that adopted single-word speech and measured nothing "
 "would conclude shorter tokens barely help. They help, but only once the padding goes, "
 "which for us meant generating the token directly instead of through the synthesiser. "
 "That is an implementation detail with a factor of four inside it, invisible unless "
 "τ is measured rather than inferred from speaking rates.")

body(doc,
 "The governor and the earcon divide the work cleanly: the earcon widens the channel "
 "and the governor stops the system wasting the width. Fig. 3 shows neither alone "
 "reaches where they reach together. The governor has its own limit, with validity "
 "peaking at α = 0.75 and declining after, because past that point the dwell "
 "requirement refuses commands faster than it protects them. A scheduler tuned on "
 "validity alone would sit at that peak; a deployment should probably sit at α = 0, "
 "giving up 22 points of validity for full coverage and a seventh of the latency.")

body(doc,
 "Two results complicate our own account and we would rather state them than let a "
 "reviewer find them. The first is the non-monotonic detection yield across "
 "resolutions, which means our choice of 640 px rests on convention rather than "
 "evidence, and a cheaper setting might well serve better. The second is that "
 "proximity weighting improved what the system says without improving how often it "
 "changes its mind, and slightly worsened the latter. We had expected a rule that "
 "ignores distant hazards to produce a calmer stream. It does not, and the honest "
 "reading is that command churn on this clip is driven by detector flicker on hazards "
 "that are already near, which no selection rule can smooth.")

# ============================================================ VI. LIMITATIONS
h1(doc, "VI.  Limitations")
body(doc,
 "No blind or low-vision person has used this system, and this bounds every other "
 "claim. Validity as we define it is a timing property: it says an instruction was "
 "still true when it finished, not that anyone understood, trusted or could act on it. "
 "The earcon result is most exposed to this, since a tone replaces a word the user "
 "need not learn with a mapping they must, and whether the 27.8-fold gain survives "
 "that substitution is precisely what a user study has to answer. Until one is run, "
 "the earcon result establishes that the timing budget can be met, not that this is "
 "the encoding to meet it with.", first=True)

body(doc,
 "All runtime results come from a single 15 s clip on one machine, the detector was "
 "trained once with one seed, and the scheduler comparisons are replays over one "
 "recorded stream rather than live trials, so no number here carries an interval. The "
 "dataset behind the checkpoint is not recorded in the repository, making Section IV "
 "incompletely reproducible, and the detector is unconverged. Speech durations are "
 "specific to Windows SAPI5 and its two installed voices, though sweeping all eight "
 "voice and rate conditions moves the deployed result only between 0.0 % and 5.1 %; the "
 "891 ms padding is a property of that synthesiser, not of speech. The camera was a "
 "laptop webcam at desk "
 "height, so gait, shake and outdoor lighting are absent, and the detector knows one "
 "class. The proximity score is an ordinal cue from box geometry, not metric depth: it "
 "orders hazards without knowing how far away any of them is.")

# ============================================================ VII. CONCLUSION
h1(doc, "VII.  Conclusion")
body(doc,
 "We instrumented a working pothole-warning aid end to end and found the constraint in "
 "an unexpected place. The detector runs in 30 to 49 ms on a CPU with no accelerator "
 "and fits its budget comfortably. The guidance command it produces lives 172 ms on "
 "average. The alert describing that command occupies the channel for 1631 ms, a "
 "figure two independent measurements agree on to within 2.0 %. Judged by whether an "
 "instruction is still true when it finishes, the deployed system delivers 2.6 % of "
 "what it says.", first=True)

body(doc,
 "The same instrumentation then showed what to do about it. A governor that scales its "
 "dwell requirement to the measured utterance duration, a guidance rule that prefers "
 "near hazards to central ones, and an output token short enough to fit the interval "
 "it describes together raise that figure to 72.2 % while announcing more commands, "
 "sooner, than the deployed system does, and to 94.1 % where a second of onset latency "
 "is acceptable. None of the three touches the detector, and one of the clearest "
 "findings is that making the detector faster would make the delivered result worse.")

body(doc,
 "Two things follow. The first is a user study: every number here is a timing property, "
 "and the step from a valid instruction to a useful one cannot be taken by measuring "
 "the machine alone. The second is to recover the dataset provenance and retrain past "
 "the point where mAP@0.5 stops rising, so the perception claim becomes as defensible "
 "as the timing claim now is.")

# ============================================================ ACK
h1(doc, "Acknowledgment")
body(doc,
 "[[EDIT THIS BEFORE SUBMISSION — it must describe what you actually did.]] "
 "The author used Claude (Anthropic) as a writing and analysis assistant to instrument "
 "the existing PathSense codebase, run the measurements reported in Section V, generate "
 "the figures and draft the text. The trained model and the system implementation are "
 "the author's own work. The author verified every reported measurement against its "
 "source artifact and takes full responsibility for the content.", first=True)

# ============================================================ REFERENCES
h1(doc, "References")

REFS = [
 "J. Redmon, S. Divvala, R. Girshick, and A. Farhadi, “You only look once: "
 "Unified, real-time object detection,” in Proc. IEEE Conf. Comput. Vis. Pattern "
 "Recognit. (CVPR), 2016, pp. 779–788, doi: 10.1109/CVPR.2016.91.",

 "T.-Y. Lin, M. Maire, S. Belongie, J. Hays, P. Perona, D. Ramanan, P. Dollár, "
 "and C. L. Zitnick, “Microsoft COCO: Common objects in context,” in Proc. "
 "Eur. Conf. Comput. Vis. (ECCV), 2014, pp. 740–755, "
 "doi: 10.1007/978-3-319-10602-1_48.",

 "J. Terven, D.-M. Córdova-Esparza, and J.-A. Romero-González, “A "
 "comprehensive review of YOLO architectures in computer vision: From YOLOv1 to YOLOv8 "
 "and YOLO-NAS,” arXiv:2304.00501, 2023.",

 "M. Yurdakul and Ş. Tasdemir, “An enhanced YOLOv8 model for real-time and "
 "accurate pothole detection and measurement,” arXiv:2505.04207, 2025.",

 "O. M. Khare, S. Gandhi, A. M. Rahalkar, and S. Mane, “YOLOv8-based visual "
 "detection of road hazards: Potholes, sewer covers, and manholes,” "
 "arXiv:2311.00073, 2023.",

 "A. Rodríguez, J. J. Yebes, P. F. Alcantarilla, L. M. Bergasa, J. Almazán, "
 "and A. Cela, “Assisting the visually impaired: Obstacle detection and warning "
 "system by acoustic feedback,” Sensors, vol. 12, no. 12, pp. 17476–17496, "
 "2012, doi: 10.3390/s121217476.",

 "B. N. Walker, A. Nance, and J. Lindsay, “Spearcons: Speech-based earcons "
 "improve navigation performance in auditory menus,” in Proc. Int. Conf. Auditory "
 "Display (ICAD), London, U.K., 2006, pp. 63–68.",

 "B. N. Walker, J. Lindsay, A. Nance, Y. Nakano, D. K. Palladino, T. Dingler, and "
 "M. Jeon, “Spearcons (speech-based earcons) improve navigation performance in "
 "advanced auditory menus,” Human Factors, 2013, "
 "doi: 10.1177/0018720812450587.",

 "G. Jocher, A. Chaurasia, and J. Qiu, “Ultralytics YOLO,” software v8.3.241, "
 "2023. [Online]. Available: https://github.com/ultralytics/ultralytics",

 "Y. Safyari, M. Mahdianpari, and H. Shiri, “A review of vision-based pothole "
 "detection methods using computer vision and machine learning,” Sensors, vol. 24, "
 "no. 17, art. 5652, 2024, doi: 10.3390/s24175652.",

 "M. A. H. Fauzul and N. D. H. M. Salleh, “Navigation for the vision impaired with "
 "spatial audio and ultrasonic obstacle sensors,” Springer, 2021, "
 "doi: 10.1007/978-3-030-68133-3_5.",

 "M. Martínez, A. Constantinescu, B. Schauerte, D. Koester, and R. Stiefelhagen, "
 "“Cognitive evaluation of haptic and audio feedback in short range navigation "
 "tasks,” in Proc. Int. Conf. Comput. Helping People Special Needs (ICCHP), 2014, "
 "doi: 10.1007/978-3-319-08599-9_20.",

 "P. Kumari and R. Hammady, “Assisting blind people with AI and audio using smart "
 "glasses: System design with YOLOv8 variants comparisons,” Multimedia Systems, "
 "vol. 32, no. 1, 2026, doi: 10.1007/s00530-025-02139-z.",
]
for i, r in enumerate(REFS, 1):
    p = doc.add_paragraph(); pf = p.paragraph_format
    pf.space_before = Pt(0); pf.space_after = Pt(2)
    pf.left_indent = Inches(0.22); pf.first_line_indent = Inches(-0.22)
    pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    run = p.add_run(f"[{i}]  ")
    run.font.name = SERIF; run.font.size = Pt(8)
    r2 = p.add_run(r.strip()); r2.font.name = SERIF; r2.font.size = Pt(8)

# ---- Table I lives near the end of the flow but is referenced in III-C.
# Place it as its own block after references would be wrong, so insert earlier is
# handled by document order: we add it here only if it was not added above.
doc.save(OUT_DOCX)
print("wrote", OUT_DOCX)
