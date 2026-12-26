import csv
import io
import json

from business_assistant.schemas import Report
from business_assistant.security.policy import safe_cell


def markdown(report):
    r = Report.model_validate(report)
    s = [f"# {r.title}", "합성 자료 / 오프라인 / 검토용", ""]
    for f in r.facts:
        s.extend([f"## {f.role}", *[f"- {line}" for line in f.lines], "근거: " + ", ".join(f.evidence), ""])
    s.extend(["## 근거", *[f"- {e.id} | {e.source}: {e.text}" for e in r.evidence], "## 검증", *r.qa])
    return "\n".join(s)


def export(report, kind):
    r = Report.model_validate(report)
    text = markdown(report)
    b = io.BytesIO()
    if kind == "md":
        return text.encode()
    if kind == "json":
        return json.dumps(report, ensure_ascii=False, indent=2).encode()
    if kind == "csv":
        s = io.StringIO()
        w = csv.writer(s)
        w.writerow(["role", "metric", "value"])
        for f in r.facts:
            for k, v in f.metrics.items():
                w.writerow([safe_cell(f.role), safe_cell(k), safe_cell(v)])
        return s.getvalue().encode("utf-8-sig")
    if kind == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        wb = Workbook()
        ws = wb.active
        ws.title = "Metrics"
        ws.append(["Role", "Metric", "Value"])
        for f in r.facts:
            for k, v in f.metrics.items():
                ws.append([safe_cell(f.role), safe_cell(k), safe_cell(v)])
        facts = wb.create_sheet("Evidence")
        facts.append(["ID", "Source", "Text"])
        for e in r.evidence:
            facts.append([safe_cell(e.id), safe_cell(e.source), safe_cell(e.text)])
        out = wb.create_sheet("Report")
        out.append(["Role", "Result"])
        for f in r.facts:
            for line in f.lines:
                out.append([safe_cell(f.role), safe_cell(line)])
        for sheet in wb:
            sheet.freeze_panes = "A2"
            for c in sheet[1]:
                c.font = Font(bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="176B63")
            sheet.column_dimensions["A"].width = 28
            sheet.column_dimensions["B"].width = 70
            sheet.column_dimensions["C"].width = 80
        wb.save(b)
    elif kind == "docx":
        from docx import Document

        d = Document()
        d.add_heading(r.title, 0)
        for line in text.splitlines()[1:]:
            if line.startswith("## "):
                d.add_heading(line[3:], 1)
            elif line:
                d.add_paragraph(line)
        d.save(b)
    elif kind == "pptx":
        from pptx import Presentation
        from pptx.util import Inches, Pt

        p = Presentation()
        slide = p.slides.add_slide(p.slide_layouts[0])
        slide.shapes.title.text = r.title
        slide.placeholders[1].text = "합성 데이터 / 검토용 / Offline"
        for f in r.facts:
            for start in range(0, len(f.lines), 5):
                slide = p.slides.add_slide(p.slide_layouts[5])
                slide.shapes.title.text = f.role
                box = slide.shapes.add_textbox(Inches(0.6), Inches(1.55), Inches(8.8), Inches(5))
                tf = box.text_frame
                tf.word_wrap = True
                for i, line in enumerate(f.lines[start : start + 5]):
                    para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    para.text = line
                    para.font.size = Pt(21)
        p.save(b)
    elif kind == "pdf":
        from xml.sax.saxutils import escape

        from reportlab.lib.styles import ParagraphStyle
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.cidfonts import UnicodeCIDFont
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

        pdfmetrics.registerFont(UnicodeCIDFont("HYSMyeongJo-Medium"))
        st = ParagraphStyle("Korean", fontName="HYSMyeongJo-Medium", fontSize=11, leading=17, wordWrap="CJK")
        story = []
        for line in text.splitlines():
            story.append(Paragraph(escape(line), st) if line else Spacer(1, 7))
        SimpleDocTemplate(b).build(story)
    else:
        raise ValueError("지원하지 않는 파일 형식")
    return b.getvalue()
