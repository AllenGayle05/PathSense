# -*- coding: utf-8 -*-
"""Render the PathSense paper to IEEE-style PDF and DOCX."""
import html
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import content as C                                              # noqa: E402

PDF = HERE / "PathSense_IEEE_Conference_Paper.pdf"
DOCX = HERE / "PathSense_IEEE_Conference_Paper.docx"
HTML = HERE / "_paper.html"


def strip(t):
    return re.sub(r"<[^>]+>", "", t)


# ------------------------------------------------------------------ PDF
CSS = """
@page { size: A4; margin: 19mm 16mm 20mm 16mm; }
* { box-sizing: border-box; }
body { font-family: "Times New Roman", Times, serif; font-size: 9.6pt;
       line-height: 1.22; color: #000; margin: 0; text-align: justify; }
.title { font-size: 21pt; font-weight: bold; text-align: center;
         line-height: 1.18; margin: 0 0 16px; }
.authors { display: flex; justify-content: space-around; margin: 0 0 16px; }
.author { width: 31%; text-align: center; font-size: 9.3pt; line-height: 1.3; }
.author .nm { font-size: 11pt; margin-bottom: 2px; }
.author .it { font-style: italic; }
.cols { column-count: 2; column-gap: 6mm; }
p { margin: 0 0 6px; text-indent: 12px; }
p.noind { text-indent: 0; }
h1 { font-size: 10pt; font-weight: normal; text-align: center;
     text-transform: uppercase; margin: 12px 0 6px; letter-spacing: .2px;
     break-after: avoid; }
h2 { font-size: 9.6pt; font-style: italic; font-weight: normal;
     margin: 9px 0 4px; break-after: avoid; }
.abs { font-size: 9.3pt; font-weight: bold; font-style: italic;
       text-indent: 12px; margin-bottom: 8px; }
.terms { font-size: 9.3pt; font-weight: bold; font-style: italic;
         text-indent: 12px; margin-bottom: 6px; }
ol.contrib { margin: 0 0 6px 0; padding-left: 16px; }
ol.contrib li { margin-bottom: 5px; }
.eq { text-align: center; font-style: italic; margin: 6px 0; text-indent: 0; }
figure { margin: 8px 0 10px; break-inside: avoid; }
figure img { width: 100%; }
figcaption { font-size: 8.3pt; margin-top: 4px; text-align: justify; }
table { width: 100%; border-collapse: collapse; font-size: 8.3pt;
        margin: 2px 0 8px; break-inside: avoid; }
th, td { padding: 2px 3px; text-align: left; }
thead th { border-top: 1.1px solid #000; border-bottom: .7px solid #000;
           font-weight: bold; }
tbody tr:last-child td { border-bottom: 1.1px solid #000; }
.tcap { font-size: 8.3pt; text-align: center; margin: 10px 0 3px;
        break-inside: avoid; break-after: avoid; }
.tcap b { display: block; font-weight: normal; }
.refs { font-size: 8.3pt; }
.refs ol { margin: 0; padding-left: 18px; }
.refs li { margin-bottom: 3px; text-align: justify; }
"""


def build_html():
    a = []
    a.append('<!doctype html><meta charset="utf-8"><style>%s</style>' % CSS)
    a.append('<div class="title">%s</div>' % html.escape(C.TITLE))
    a.append('<div class="authors">')
    for au in C.AUTHORS:
        a.append(
            '<div class="author"><div class="nm">%s</div>'
            '<div class="it">%s</div><div class="it">%s</div>'
            '<div>%s</div><div>%s</div></div>'
            % (html.escape(au["name"]), html.escape(au["dept"]),
               html.escape(au["org"]), html.escape(au["city"]),
               html.escape(au["email"])))
    a.append("</div>")

    a.append('<div class="cols">')
    a.append('<p class="abs"><i>Abstract</i>&mdash;%s</p>' % C.ABSTRACT)
    a.append('<p class="terms"><i>Index Terms</i>&mdash;%s</p>' % C.INDEX_TERMS)

    for kind, val in C.BODY:
        if kind == "h1":
            a.append("<h1>%s</h1>" % val)
        elif kind == "h2":
            a.append("<h2>%s</h2>" % val)
        elif kind == "p":
            a.append("<p>%s</p>" % val)
        elif kind == "eq":
            a.append('<p class="eq">%s</p>' % val)
        elif kind == "list":
            a.append('<ol class="contrib">')
            for li in val:
                a.append("<li>%s</li>" % li)
            a.append("</ol>")
        elif kind == "fig":
            src, cap = val
            a.append('<figure><img src="%s"><figcaption>%s</figcaption></figure>'
                     % (src, cap))
        elif kind == "table":
            head, rest = val["caption"].split("\n", 1)
            a.append('<div class="tcap"><b>%s</b>%s</div>' % (head, rest))
            a.append("<table><thead><tr>")
            for h in val["head"]:
                a.append("<th>%s</th>" % h)
            a.append("</tr></thead><tbody>")
            for r in val["rows"]:
                a.append("<tr>" + "".join("<td>%s</td>" % c for c in r) + "</tr>")
            a.append("</tbody></table>")

    a.append("<h1>References</h1>")
    a.append('<div class="refs"><ol>')
    for r in C.REFERENCES:
        a.append("<li>%s</li>" % r)
    a.append("</ol></div>")
    a.append("</div>")
    HTML.write_text("\n".join(a), encoding="utf-8")


FOOTER = ("<div style=\"width:100%;font-family:'Times New Roman',serif;"
          "font-size:12px;text-align:center;margin:0 0 6mm 0;\">"
          "<span class=\"pageNumber\"></span></div>")
EMPTY = "<div></div>"


def build_pdf():
    """Print through the DevTools protocol so the page number can be placed.

    The --print-to-pdf command line has no footer control; printToPDF does.
    """
    import base64, json, time, urllib.request
    import websocket

    build_html()
    chrome = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    proc = subprocess.Popen(
        [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
         "--remote-debugging-port=9333",
         "--user-data-dir=" + str(HERE / "_chrome"), "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(30):
            try:
                tabs = json.load(urllib.request.urlopen(
                    "http://127.0.0.1:9333/json/list"))
                page = next(t for t in tabs if t["type"] == "page")
                break
            except Exception:
                time.sleep(1)
        ws = websocket.create_connection(page["webSocketDebuggerUrl"],
                                         timeout=120, suppress_origin=True)
        n = [0]

        def send(method, params=None):
            n[0] += 1
            ws.send(json.dumps({"id": n[0], "method": method,
                                "params": params or {}}))
            while True:
                m = json.loads(ws.recv())
                if m.get("id") == n[0]:
                    return m

        send("Page.enable")
        send("Page.navigate", {"url": HTML.as_uri()})
        time.sleep(6)
        r = send("Page.printToPDF", {
            "printBackground": True, "preferCSSPageSize": True,
            "displayHeaderFooter": True,
            "headerTemplate": EMPTY, "footerTemplate": FOOTER,
            "marginTop": 0.75, "marginBottom": 0.79,
            "marginLeft": 0.63, "marginRight": 0.63,
            "paperWidth": 8.27, "paperHeight": 11.69,
        })
        PDF.write_bytes(base64.b64decode(r["result"]["data"]))
        ws.close()
    finally:
        proc.terminate()
    print("wrote %s  (%.1f KB)" % (PDF, PDF.stat().st_size / 1024))


# ------------------------------------------------------------------ DOCX
def build_docx():
    from docx import Document
    from docx.enum.section import WD_SECTION
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, Inches, RGBColor

    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(9.5)
    st.paragraph_format.space_after = Pt(4)
    st.paragraph_format.line_spacing = 1.0

    for s in doc.sections:
        s.top_margin = Inches(0.75)
        s.bottom_margin = Inches(0.8)
        s.left_margin = Inches(0.63)
        s.right_margin = Inches(0.63)

    def para(text, *, size=9.5, bold=False, italic=False, align=None,
             indent=0.16, space_after=4, style_runs=True):
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        if indent:
            p.paragraph_format.first_line_indent = Inches(indent)
        if align is not None:
            p.alignment = align
        else:
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        if style_runs:
            add_rich(p, text, size, bold, italic)
        else:
            r = p.add_run(strip(text)); r.font.size = Pt(size)
            r.bold, r.italic = bold, italic
        return p

    def add_rich(p, text, size, bold, italic):
        """Honour <b> and <i> inline markup."""
        for chunk in re.split(r"(<b>.*?</b>|<i>.*?</i>)", text, flags=re.S):
            if not chunk:
                continue
            b, i = bold, italic
            if chunk.startswith("<b>"):
                b, chunk = True, chunk[3:-4]
            elif chunk.startswith("<i>"):
                i, chunk = True, chunk[3:-4]
            r = p.add_run(chunk)
            r.font.size = Pt(size)
            r.bold, r.italic = b, i

    # ---- title block (single column)
    t = doc.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.paragraph_format.space_after = Pt(12)
    r = t.add_run(C.TITLE)
    r.bold = True
    r.font.size = Pt(20)

    tbl = doc.add_table(rows=1, cols=3)
    tbl.autofit = True
    for cell, au in zip(tbl.rows[0].cells, C.AUTHORS):
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        lines = [(au["name"], 11, False), (au["dept"], 9.5, True),
                 (au["org"], 9.5, True), (au["city"], 9.5, False),
                 (au["email"], 9.5, False)]
        first = True
        for txt, sz, it in lines:
            p = cell.paragraphs[0] if first else cell.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            rr = p.add_run(txt)
            rr.font.size = Pt(sz)
            rr.italic = it
            first = False
    doc.add_paragraph().paragraph_format.space_after = Pt(6)

    # ---- switch to two columns
    sec = doc.add_section(WD_SECTION.CONTINUOUS)
    sec.top_margin = Inches(0.75); sec.bottom_margin = Inches(0.8)
    sec.left_margin = Inches(0.63); sec.right_margin = Inches(0.63)
    cols = sec._sectPr.xpath("./w:cols")[0]
    cols.set(qn("w:num"), "2")
    cols.set(qn("w:space"), "340")

    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Inches(0.16)
    r = p.add_run("Abstract—"); r.bold = True; r.italic = True; r.font.size = Pt(9.5)
    r = p.add_run(C.ABSTRACT); r.bold = True; r.font.size = Pt(9.5)

    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Inches(0.16)
    r = p.add_run("Index Terms—"); r.bold = True; r.italic = True; r.font.size = Pt(9.5)
    r = p.add_run(C.INDEX_TERMS); r.bold = True; r.font.size = Pt(9.5)

    for kind, val in C.BODY:
        if kind == "h1":
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(8); p.paragraph_format.space_after = Pt(4)
            r = p.add_run(val.upper()); r.font.size = Pt(10)
        elif kind == "h2":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.first_line_indent = Inches(0.16)
            r = p.add_run(val); r.italic = True; r.font.size = Pt(9.5)
        elif kind == "p":
            para(val)
        elif kind == "eq":
            para(val, align=WD_ALIGN_PARAGRAPH.CENTER, indent=0, italic=True)
        elif kind == "list":
            for n, li in enumerate(val, 1):
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.left_indent = Inches(0.22)
                p.paragraph_format.first_line_indent = Inches(-0.14)
                p.paragraph_format.space_after = Pt(4)
                add_rich(p, "%d)&nbsp;".replace("&nbsp;", " ") % n + li, 9.5, False, False)
        elif kind == "fig":
            src, cap = val
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(6)
            p.add_run().add_picture(str(HERE / src), width=Inches(3.35))
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_after = Pt(6)
            r = p.add_run(strip(cap)); r.font.size = Pt(8)
        elif kind == "table":
            head, rest = val["caption"].split("\n", 1)
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
            r = p.add_run(head); r.font.size = Pt(8)
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_after = Pt(3)
            r = p.add_run(rest); r.font.size = Pt(8)
            t = doc.add_table(rows=1, cols=len(val["head"]))
            t.style = "Table Grid"
            for c, h in zip(t.rows[0].cells, val["head"]):
                c.paragraphs[0].paragraph_format.space_after = Pt(1)
                rr = c.paragraphs[0].add_run(h); rr.bold = True; rr.font.size = Pt(8)
            for row in val["rows"]:
                cells = t.add_row().cells
                for c, v in zip(cells, row):
                    c.paragraphs[0].paragraph_format.space_after = Pt(1)
                    rr = c.paragraphs[0].add_run(str(v)); rr.font.size = Pt(8)
            doc.add_paragraph().paragraph_format.space_after = Pt(4)

    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(8); p.paragraph_format.space_after = Pt(4)
    r = p.add_run("REFERENCES"); r.font.size = Pt(10)
    for n, ref in enumerate(C.REFERENCES, 1):
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.left_indent = Inches(0.22)
        p.paragraph_format.first_line_indent = Inches(-0.22)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run("[%d] %s" % (n, ref)); r.font.size = Pt(8)

    doc.save(DOCX)
    print("wrote %s  (%.1f KB)" % (DOCX, DOCX.stat().st_size / 1024))


if __name__ == "__main__":
    build_pdf()
    build_docx()
