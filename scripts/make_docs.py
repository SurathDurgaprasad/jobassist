"""Builds Rao_Senior-Frontend-Engineer.docx and .pdf (resume + cover letter)
from sample-output/*-pro.txt. Needs python-docx and reportlab.

    python3 scripts/make_docs.py
"""
import sys
from pathlib import Path
from docx import Document
from docx.shared import Pt, RGBColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent / "sample-output"
resume = (OUT / "tailored-resume-pro.txt").read_text().strip().split("\n")
letter = (OUT / "cover-letter-pro.txt").read_text().strip()
HEADS = {"SUMMARY", "EXPERIENCE", "EDUCATION", "SKILLS", "PROJECTS", "CERTIFICATIONS"}
base = "Rao_Senior-Frontend-Engineer"

# DOCX: one column, standard headings, real text (screening-software friendly)
doc = Document()
st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)
for i, line in enumerate(resume):
    if not line.strip():
        continue
    if i == 0:
        p = doc.add_paragraph(); r = p.add_run(line.title()); r.bold = True; r.font.size = Pt(18)
    elif line in HEADS:
        p = doc.add_paragraph(); r = p.add_run(line.title()); r.bold = True; r.font.size = Pt(12); r.font.color.rgb = RGBColor(0xC2, 0x3A, 0x00)
    elif line.startswith("- "):
        doc.add_paragraph(line[2:], style="List Bullet")
    elif "|" in line and any(ch.isdigit() for ch in line):
        p = doc.add_paragraph(); p.add_run(line).bold = True
    else:
        doc.add_paragraph(line)
doc.add_page_break()
for para in letter.split("\n\n"):
    doc.add_paragraph(para)
doc.save(OUT / f"{base}.docx")

# PDF
H = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=12, textColor="#c23a00", spaceBefore=10, spaceAfter=4)
N = ParagraphStyle("n", fontName="Helvetica", fontSize=10, leading=14, spaceAfter=3)
T = ParagraphStyle("t", fontName="Helvetica-Bold", fontSize=18, leading=22, spaceAfter=2)
J = ParagraphStyle("j", parent=N, fontName="Helvetica-Bold", spaceBefore=6)
B = ParagraphStyle("b", parent=N, leftIndent=12, bulletIndent=2)
flow = []
for i, line in enumerate(resume):
    if not line.strip():
        continue
    if i == 0: flow.append(Paragraph(escape(line.title()), T))
    elif line in HEADS: flow.append(Paragraph(escape(line.title()), H))
    elif line.startswith("- "): flow.append(Paragraph(escape(line[2:]), B, bulletText="\u2022"))
    elif "|" in line and any(ch.isdigit() for ch in line): flow.append(Paragraph(escape(line), J))
    else: flow.append(Paragraph(escape(line), N))
flow.append(PageBreak())
for para in letter.split("\n\n"):
    flow.append(Paragraph(escape(para).replace("\n", "<br/>"), N)); flow.append(Spacer(1, 6))
SimpleDocTemplate(str(OUT / f"{base}.pdf"), pagesize=A4, leftMargin=18*mm, rightMargin=18*mm, topMargin=16*mm, bottomMargin=16*mm,
                  title="Ananya Rao - Senior Frontend Engineer (sample)", author="JobAssist sample").build(flow)
print("wrote", base + ".docx", base + ".pdf")
