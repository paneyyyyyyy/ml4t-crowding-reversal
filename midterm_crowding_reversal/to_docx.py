"""report/report_en.html -> Crowding_Reversal_midterm_report_EN.docx via pandoc, then style it with python-docx."""
import re, subprocess, sys
from pathlib import Path
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

REP = Path(__file__).resolve().parent / "report"
html = (REP / "report_en.html").read_text(encoding="utf-8")
for c, s in [("box", "BoxBlue"), ("warn", "BoxWarn"), ("fill", "BoxGreen")]:
    html = html.replace(f'<div class="{c}">', f'<div custom-style="{s}">')
html = re.sub(r"<title>.*?</title>", "", html)
html = html.replace('<div class="sub">', '<div custom-style="Subtitle">')
html = re.sub(r'<span class="todo">(.*?)</span>', r'<span custom-style="Todo">\1</span>', html)
tmp = REP / "_pandoc_in.html"; tmp.write_text(html, encoding="utf-8")
out = REP / "Crowding_Reversal_midterm_report_EN.docx"
subprocess.run(["pandoc", str(tmp), "-f", "html", "-t", "docx", "-o", str(out)], check=True)
tmp.unlink()

d = Document(out)
BLUE = RGBColor(0x1F, 0x4E, 0x9C)
for s in d.sections:
    s.page_width, s.page_height = Inches(8.5), Inches(11)
    s.left_margin = s.right_margin = Inches(0.75); s.top_margin = s.bottom_margin = Inches(0.7)
usable = Inches(8.5 - 1.5)


def font(style, size=None, color=None, bold=None):
    f = style.font; f.name = "Calibri"
    rpr = style.element.get_or_add_rPr(); rf = rpr.find(qn("w:rFonts"))
    if rf is None: rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs"): rf.set(qn(a), "Calibri")
    rf.set(qn("w:eastAsia"), "Microsoft JhengHei")
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(a)) is not None: del rf.attrib[qn(a)]
    if size: f.size = Pt(size)
    if color is not None: f.color.rgb = color
    if bold is not None: f.bold = bold


def shade(ppr_or_tcpr, fill):
    sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), fill)
    ppr_or_tcpr.append(sh)


def left_bar(ppr, color):
    bd = OxmlElement("w:pBdr"); l = OxmlElement("w:left")
    for k, v in [("val", "single"), ("sz", "24"), ("space", "8"), ("color", color)]: l.set(qn(f"w:{k}"), v)
    bd.append(l); ppr.append(bd)


st = {x.name: x for x in d.styles}
for name in ["Normal", "Body Text", "First Paragraph", "Compact"]:
    if name in st:
        font(st[name], 10.5)
        st[name].paragraph_format.space_after = Pt(4)
font(st["Heading 1"], 20, RGBColor(0x22, 0x22, 0x22), True)
font(st["Heading 2"], 15, BLUE, True)
font(st["Heading 3"], 12, BLUE, True)
h2 = st["Heading 2"].element.get_or_add_pPr()
bd = OxmlElement("w:pBdr"); b = OxmlElement("w:bottom")
for k, v in [("val", "single"), ("sz", "18"), ("space", "2"), ("color", "1F4E9C")]: b.set(qn(f"w:{k}"), v)
bd.append(b); h2.append(bd)
st["Heading 2"].paragraph_format.space_before = Pt(16)
for s_name, fill, bar in [("BoxBlue", "EEF3FB", "1F4E9C"), ("BoxWarn", "FFF7E8", "E0A020"), ("BoxGreen", "F2FBF2", "2E8B57")]:
    s = st[s_name]; font(s, 10.5); p = s.element.get_or_add_pPr(); shade(p, fill); left_bar(p, bar)
    s.paragraph_format.space_before = Pt(6); s.paragraph_format.space_after = Pt(6)
font(st["Subtitle"], 10.5, RGBColor(0x66, 0x66, 0x66), False)
font(st["Todo"], None, RGBColor(0xC0, 0x39, 0x2B), True)
st["Verbatim Char"].font.size = Pt(9.5)

for t in d.tables:
    t.autofit = True
    tblPr = t._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for e in ("top", "left", "bottom", "right", "insideH", "insideV"):
        x = OxmlElement(f"w:{e}")
        for k, v in [("val", "single"), ("sz", "4"), ("space", "0"), ("color", "C9CFD8")]: x.set(qn(f"w:{k}"), v)
        borders.append(x)
    tblPr.append(borders)
    w = tblPr.find(qn("w:tblW"))
    if w is None: w = OxmlElement("w:tblW"); tblPr.append(w)
    w.set(qn("w:type"), "pct"); w.set(qn("w:w"), "5000")
    lay = tblPr.find(qn("w:tblLayout"))
    if lay is not None: tblPr.remove(lay)
    for tcw in t._tbl.xpath(".//w:tcW"): tcw.set(qn("w:type"), "auto"); tcw.set(qn("w:w"), "0")
    hdr_rows = 2 if len(t.rows) > 1 and any("Total return" in c.text for c in t.rows[1].cells) else 1
    for ri, row in enumerate(t.rows):
        for c in row.cells:
            if ri < hdr_rows: shade(c._tc.get_or_add_tcPr(), "E3E9F3")
            for p in c.paragraphs:
                p.paragraph_format.space_after = Pt(0)
                for r in p.runs:
                    r.font.size = Pt(9)
                    if ri < hdr_rows: r.font.bold = True

for shp in d.inline_shapes:  # fit images to the text width, keep ratio
    if shp.width > usable:
        ratio = usable / shp.width; shp.width = int(shp.width * ratio); shp.height = int(shp.height * ratio)
for p in d.paragraphs:
    if p._p.xpath(".//pic:pic"):
        p.alignment = 1
d.save(out)
print("wrote", out)
