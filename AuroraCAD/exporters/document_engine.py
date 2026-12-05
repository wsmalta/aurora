"""AuroraCAD Document Engine — generates structured A4 documents in PDF, Word (DOCX), Markdown (MD), Plain Text (TXT), and Rich Text (RTF)."""

import os
import re
import math
import unicodedata
from datetime import date, datetime
from pathlib import Path

# ReportLab imports
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, black, white
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table as RLTable, TableStyle, PageBreak, HRFlowable, KeepTogether
from reportlab.pdfgen import canvas

# python-docx imports
try:
    import docx
    from docx.shared import Inches, Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import parse_xml
    from docx.oxml.ns import nsdecls
except ImportError:
    docx = None

# Aurora CAD imports (lazy imports or try/except to be robust)
from config.profile import (
    ProjectProfile, build_satellite_spec, build_subwoofer_spec,
    build_center_spec, build_atmos_spec,
)
from config.builders import resolve_topology, get_driver_label
from acoustic.calculator import sealed_box, DRIVERS, net_driver_volume_liters
from exporters.bom import generate_bom, format_bom_text
from models.satellite import SatelliteCabinet
from models.subwoofer import SubwooferCabinet
from models.center import CenterCabinet
from models.atmos import AtmosCabinet
from structural.advisor import analyze_cabinet_structure
from acoustic.crossover import design_crossover
from exporters.glossary import GLOSSARY_SECTIONS
from models.lining import lining_cut_plan, format_lining_table, lining_note, calculate_fiberglass_grams, fiberglass_note


def _tweeter_driver_label(profile: ProjectProfile) -> str:
    """Nome comercial do tweeter definido no perfil (via banco de drivers)."""
    tw = DRIVERS.get(profile.tweeter_driver)
    if tw:
        return tw.name
    return profile.tweeter_driver or "Bomber Tweeter Upgrade 1\" (1.49.010)"

# ── Document Model ──────────────────────────────────────────────────────────

class Block:
    pass

class CoverBlock(Block):
    def __init__(self, title: str, subtitle: str = "", author: str = "AuroraCAD", date_str: str = "", metadata: dict = None):
        self.title = title
        self.subtitle = subtitle
        self.author = author
        self.date_str = date_str or date.today().strftime("%d/%m/%Y")
        self.metadata = metadata or {}

class HeadingBlock(Block):
    def __init__(self, text: str, level: int = 1):
        self.text = text
        self.level = level

class ParagraphBlock(Block):
    def __init__(self, text: str):
        self.text = text

class BulletListBlock(Block):
    def __init__(self, items: list[str]):
        self.items = items

class NumberedListBlock(Block):
    def __init__(self, items: list[str]):
        self.items = items

class TableBlock(Block):
    def __init__(self, headers: list[str], rows: list[list[str]], col_aligns: list[str] = None, col_widths: list[float] = None):
        self.headers = headers
        self.rows = rows
        self.col_aligns = col_aligns or ["left"] * len(headers)
        self.col_widths = col_widths

class CodeBlock(Block):
    def __init__(self, text: str):
        self.text = text

class PageBreakBlock(Block):
    pass

class DividerBlock(Block):
    pass

class Document:
    def __init__(self, title: str, subtitle: str = "", author: str = "AuroraCAD", code: str = ""):
        self.title = title
        self.subtitle = subtitle
        self.author = author
        self.code = code
        self.blocks = []

    def cover(self, title: str, subtitle: str = "", author: str = "AuroraCAD", date_str: str = "", metadata: dict = None):
        self.blocks.append(CoverBlock(title, subtitle, author, date_str, metadata))
        self.blocks.append(PageBreakBlock())

    def heading(self, text: str, level: int = 1):
        self.blocks.append(HeadingBlock(text, level))

    def paragraph(self, text: str):
        self.blocks.append(ParagraphBlock(text))

    def bullet_list(self, items: list[str]):
        self.blocks.append(BulletListBlock(items))

    def numbered_list(self, items: list[str]):
        self.blocks.append(NumberedListBlock(items))

    def table(self, headers: list[str], rows: list[list[str]], col_aligns: list[str] = None, col_widths: list[float] = None):
        self.blocks.append(TableBlock(headers, rows, col_aligns, col_widths))

    def code(self, text: str):
        self.blocks.append(CodeBlock(text))

    def page_break(self):
        self.blocks.append(PageBreakBlock())

    def divider(self):
        self.blocks.append(DividerBlock())


def document_slug(doc: Document) -> str:
    """Filename slug for a document: code + normalized title.

    Example: Document("MEM-001 — Especificações Técnicas", ...) -> "MEM-001_especificacoes_tecnicas".
    The code prefix is kept and the rest of the title is lowercased, ASCII-folded and
    joined with underscores.
    """
    code = doc.code or ""
    title = doc.title or ""
    if title.lower().startswith(code.lower()):
        title = title[len(code):].lstrip(" -–—")
    title = unicodedata.normalize("NFKD", title)
    title = "".join(ch for ch in title if not unicodedata.combining(ch))
    title = re.sub(r"[^a-zA-Z0-9]+", "_", title).strip("_").lower()
    return f"{code}_{title}".strip("_")


# ── PDF Numbered Canvas ──────────────────────────────────────────────────────

class NumberedCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_elements(num_pages)
            super().showPage()
        super().save()

    def draw_page_elements(self, page_count):
        if self._pageNumber == 1:
            # Suppress running header/footer on cover
            return
        self.saveState()
        self.setFont("Helvetica-Bold", 8)
        self.setFillColor(HexColor("#1a5276"))
        self.setStrokeColor(HexColor("#1a5276"))
        self.setLineWidth(0.5)
        # Running header
        self.line(20 * mm, A4[1] - 15 * mm, A4[0] - 20 * mm, A4[1] - 15 * mm)
        self.drawString(20 * mm, A4[1] - 13 * mm, "AURORACAD — DOCUMENTAÇÃO TÉCNICA DE ENGENHARIA")
        
        # Running footer
        self.setFont("Helvetica", 8)
        self.setFillColor(HexColor("#666666"))
        self.setStrokeColor(HexColor("#cccccc"))
        self.setLineWidth(0.3)
        self.line(20 * mm, 18 * mm, A4[0] - 20 * mm, 18 * mm)
        self.drawString(20 * mm, 11 * mm, "PROJETO AURORA 2.1 — SISTEMA HI-FI PASSIVO")
        self.drawRightString(A4[0] - 20 * mm, 11 * mm, f"Página {self._pageNumber} de {page_count}")
        self.restoreState()


# ── Renderers ───────────────────────────────────────────────────────────────

def render_pdf(doc: Document, filepath: str | Path):
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    # 1. Template
    doc_template = SimpleDocTemplate(
        str(filepath),
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
    )
    
    # 2. Styles
    styles = getSampleStyleSheet()
    
    body_style = ParagraphStyle(
        "DocBody",
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        textColor=HexColor("#222222"),
        spaceAfter=8,
    )
    h1_style = ParagraphStyle(
        "DocH1",
        fontName="Helvetica-Bold",
        fontSize=16,
        leading=20,
        textColor=HexColor("#1a5276"),
        spaceBefore=14,
        spaceAfter=10,
        keepWithNext=True,
    )
    h2_style = ParagraphStyle(
        "DocH2",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=17,
        textColor=HexColor("#1a5276"),
        spaceBefore=11,
        spaceAfter=7,
        keepWithNext=True,
    )
    h3_style = ParagraphStyle(
        "DocH3",
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=HexColor("#333333"),
        spaceBefore=9,
        spaceAfter=5,
        keepWithNext=True,
    )
    bullet_style = ParagraphStyle(
        "DocBullet",
        parent=body_style,
        leftIndent=15,
        firstLineIndent=-10,
        spaceAfter=4,
    )
    code_style = ParagraphStyle(
        "DocCode",
        fontName="Courier",
        fontSize=8.5,
        leading=11,
        textColor=HexColor("#1a1a1a"),
        backColor=HexColor("#f8f9fa"),
        borderPadding=5,
        borderWidth=0.5,
        borderColor=HexColor("#e2e8f0"),
        spaceBefore=8,
        spaceAfter=8,
    )
    
    # 3. Flowables
    story = []
    
    for block in doc.blocks:
        if isinstance(block, CoverBlock):
            story.append(Spacer(1, 40 * mm))
            story.append(Paragraph(f"<font size=26 color='#1a5276'><b>{block.title}</b></font>", h1_style))
            if block.subtitle:
                story.append(Spacer(1, 5 * mm))
                story.append(Paragraph(f"<font size=14 color='#666666'><i>{block.subtitle}</i></font>", body_style))
            story.append(Spacer(1, 15 * mm))
            story.append(HRFlowable(width="100%", thickness=1.5, color=HexColor("#1a5276"), spaceAfter=15 * mm))
            
            # Metadata table
            meta_data = []
            if block.author:
                meta_data.append([Paragraph("<b>Autor:</b>", body_style), Paragraph(block.author, body_style)])
            meta_data.append([Paragraph("<b>Data:</b>", body_style), Paragraph(block.date_str, body_style)])
            for k, v in block.metadata.items():
                meta_data.append([Paragraph(f"<b>{k}:</b>", body_style), Paragraph(str(v), body_style)])
                
            t_meta = RLTable(meta_data, colWidths=[40 * mm, 130 * mm])
            t_meta.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 2),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
            ]))
            story.append(t_meta)
            story.append(Spacer(1, 40 * mm))
            
        elif isinstance(block, HeadingBlock):
            style = h1_style if block.level == 1 else (h2_style if block.level == 2 else h3_style)
            story.append(Paragraph(block.text, style))
            
        elif isinstance(block, ParagraphBlock):
            story.append(Paragraph(block.text, body_style))
            
        elif isinstance(block, BulletListBlock):
            for item in block.items:
                story.append(Paragraph(f"• {item}", bullet_style))
            story.append(Spacer(1, 4))
            
        elif isinstance(block, NumberedListBlock):
            for idx, item in enumerate(block.items, 1):
                story.append(Paragraph(f"{idx}. {item}", bullet_style))
            story.append(Spacer(1, 4))
            
        elif isinstance(block, TableBlock):
            # Wrap table cells in Paragraphs to support auto-wrapping!
            headers_p = [Paragraph(f"<b>{h}</b>", ParagraphStyle("TH", parent=body_style, textColor=white)) for h in block.headers]
            rows_p = []
            for row in block.rows:
                row_p = []
                for idx, cell in enumerate(row):
                    align = block.col_aligns[idx] if idx < len(block.col_aligns) else "left"
                    c_style = ParagraphStyle(
                        "TD",
                        parent=body_style,
                        alignment=0 if align == "left" else (2 if align == "right" else 1),
                        spaceAfter=0
                    )
                    row_p.append(Paragraph(str(cell), c_style))
                rows_p.append(row_p)
                
            data = [headers_p] + rows_p
            
            # Map column widths
            page_content_w = A4[0] - 40 * mm # 170 mm
            col_widths = None
            if block.col_widths:
                # Interpret col_widths as fractions of page_content_w
                col_widths = [frac * page_content_w for frac in block.col_widths]
                
            t = RLTable(data, colWidths=col_widths, repeatRows=1)
            
            # Beautiful styling
            t_styles = [
                ("BACKGROUND", (0, 0), (-1, 0), HexColor("#1a5276")),
                ("ALIGN", (0, 0), (-1, -1), "LEFT"),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("GRID", (0, 0), (-1, -1), 0.5, HexColor("#cbd5e1")),
            ]
            # Alternate row background
            for idx in range(1, len(data)):
                if idx % 2 == 0:
                    t_styles.append(("BACKGROUND", (0, idx), (-1, idx), HexColor("#f8f9fa")))
                    
            t.setStyle(TableStyle(t_styles))
            story.append(t)
            story.append(Spacer(1, 8))
            
        elif isinstance(block, CodeBlock):
            # Replace single backticks with bold tags
            clean_text = block.text.replace("\n", "<br/>").replace(" ", "&nbsp;")
            story.append(Paragraph(clean_text, code_style))
            
        elif isinstance(block, PageBreakBlock):
            story.append(PageBreak())
            
        elif isinstance(block, DividerBlock):
            story.append(HRFlowable(width="100%", thickness=0.5, color=HexColor("#cbd5e1"), spaceBefore=10, spaceAfter=15))
            
    doc_template.build(story, canvasmaker=NumberedCanvas)


def render_md(doc: Document, filepath: str | Path):
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    lines = []
    
    for block in doc.blocks:
        if isinstance(block, CoverBlock):
            lines.append(f"# {block.title}")
            if block.subtitle:
                lines.append(f"*{block.subtitle}*")
            lines.append("")
            lines.append(f"**Autor:** {block.author}")
            lines.append(f"**Data:** {block.date_str}")
            for k, v in block.metadata.items():
                lines.append(f"**{k}:** {v}")
            lines.append("")
            lines.append("---")
            lines.append("")
            
        elif isinstance(block, HeadingBlock):
            prefix = "#" * block.level
            lines.append(f"{prefix} {block.text}")
            lines.append("")
            
        elif isinstance(block, ParagraphBlock):
            lines.append(block.text)
            lines.append("")
            
        elif isinstance(block, BulletListBlock):
            for item in block.items:
                lines.append(f"- {item}")
            lines.append("")
            
        elif isinstance(block, NumberedListBlock):
            for idx, item in enumerate(block.items, 1):
                lines.append(f"{idx}. {item}")
            lines.append("")
            
        elif isinstance(block, TableBlock):
            headers_str = " | ".join(block.headers)
            lines.append(f"| {headers_str} |")
            
            separators = []
            for idx, align in enumerate(block.col_aligns):
                if align == "right":
                    separators.append("---:")
                elif align == "center":
                    separators.append(":---:")
                else:
                    separators.append("---")
            lines.append(f"| {' | '.join(separators)} |")
            
            for row in block.rows:
                row_str = " | ".join(str(c) for c in row)
                lines.append(f"| {row_str} |")
            lines.append("")
            
        elif isinstance(block, CodeBlock):
            lines.append("```")
            lines.append(block.text)
            lines.append("```")
            lines.append("")
            
        elif isinstance(block, PageBreakBlock):
            lines.append("\n<!-- PAGEBREAK -->\n")
            
        elif isinstance(block, DividerBlock):
            lines.append("---")
            lines.append("")
            
    filepath.write_text("\n".join(lines), encoding="utf-8")


def render_txt(doc: Document, filepath: str | Path):
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    lines = []
    
    for block in doc.blocks:
        if isinstance(block, CoverBlock):
            border = "=" * 80
            lines.append(border)
            lines.append(block.title.center(80))
            if block.subtitle:
                lines.append(block.subtitle.center(80))
            lines.append(border)
            lines.append(f"Autor: {block.author}")
            lines.append(f"Data: {block.date_str}")
            for k, v in block.metadata.items():
                lines.append(f"{k}: {v}")
            lines.append(border)
            lines.append("")
            
        elif isinstance(block, HeadingBlock):
            lines.append("")
            lines.append(block.text)
            if block.level == 1:
                lines.append("=" * len(block.text))
            elif block.level == 2:
                lines.append("-" * len(block.text))
            else:
                lines.append("~" * len(block.text))
            lines.append("")
            
        elif isinstance(block, ParagraphBlock):
            # Clean HTML tags
            clean = re.sub(r'<[^>]+>', '', block.text)
            lines.append(clean)
            lines.append("")
            
        elif isinstance(block, BulletListBlock):
            for item in block.items:
                clean = re.sub(r'<[^>]+>', '', item)
                lines.append(f"  * {clean}")
            lines.append("")
            
        elif isinstance(block, NumberedListBlock):
            for idx, item in enumerate(block.items, 1):
                clean = re.sub(r'<[^>]+>', '', item)
                lines.append(f"  {idx}. {clean}")
            lines.append("")
            
        elif isinstance(block, TableBlock):
            # Calculate column widths
            col_widths = [len(h) for h in block.headers]
            for row in block.rows:
                for idx, cell in enumerate(row):
                    if idx >= len(col_widths):
                        break
                    col_widths[idx] = max(col_widths[idx], len(str(cell)))
                    
            # ASCII table helper
            row_sep = "+" + "+".join("-" * (w + 2) for w in col_widths) + "+"
            
            lines.append(row_sep)
            # Header
            header_cells = []
            for h, w in zip(block.headers, col_widths):
                header_cells.append(f" {h.ljust(w)} ")
            lines.append("|" + "|".join(header_cells) + "|")
            lines.append(row_sep.replace("-", "="))
            
            for row in block.rows:
                row_cells = []
                for idx, cell in enumerate(row):
                    if idx >= len(col_widths):
                        break
                    w = col_widths[idx]
                    align = block.col_aligns[idx] if idx < len(block.col_aligns) else "left"
                    c_str = str(cell)
                    if align == "right":
                        row_cells.append(f" {c_str.rjust(w)} ")
                    elif align == "center":
                        row_cells.append(f" {c_str.center(w)} ")
                    else:
                        row_cells.append(f" {c_str.ljust(w)} ")
                lines.append("|" + "|".join(row_cells) + "|")
            lines.append(row_sep)
            lines.append("")
            
        elif isinstance(block, CodeBlock):
            lines.append(block.text)
            lines.append("")
            
        elif isinstance(block, DividerBlock):
            lines.append("-" * 80)
            lines.append("")
            
        elif isinstance(block, PageBreakBlock):
            lines.append("\n" + "." * 80 + "\n")
            
    filepath.write_text("\n".join(lines), encoding="utf-8")


def render_rtf(doc: Document, filepath: str | Path):
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    rtf = []
    # RTF header with standard font and color table
    rtf.append(r"{\rtf1\ansi\deff0")
    rtf.append(r"{\fonttbl{\f0\fnil\fcharset0 Courier New;}{\f1\fnil\fcharset0 Arial;}}")
    rtf.append(r"{\colortbl ;\red26\green82\blue118;\red102\green102\blue102;\red240\green240\green240;}")
    rtf.append(r"\viewkind4\uc1")
    
    for block in doc.blocks:
        if isinstance(block, CoverBlock):
            rtf.append(r"\f1\fs48\b\cf1 " + block.title + r"\par")
            if block.subtitle:
                rtf.append(r"\fs28\i\cf2 " + block.subtitle + r"\par")
            rtf.append(r"\par\fs20\b\cf0 Autor: \b0 " + block.author + r"\par")
            rtf.append(r"\b Data: \b0 " + block.date_str + r"\par")
            for k, v in block.metadata.items():
                rtf.append(f"\\b {k}: \\b0 {v}\\par")
            rtf.append(r"\par\cf0\fs22\b0\i0------------------------------------------------------------------------\par\par")
            
        elif isinstance(block, HeadingBlock):
            size = "fs36" if block.level == 1 else ("fs28" if block.level == 2 else "fs22")
            rtf.append(f"\\par\\f1\\cf1\\b\\{size} " + block.text + r"\cf0\b0\par\par")
            
        elif isinstance(block, ParagraphBlock):
            clean = re.sub(r'<[^>]+>', '', block.text)
            rtf.append(r"\f1\fs20 " + clean + r"\par\par")
            
        elif isinstance(block, BulletListBlock):
            for item in block.items:
                clean = re.sub(r'<[^>]+>', '', item)
                rtf.append(r"\f1\fs20  \bullet  " + clean + r"\par")
            rtf.append(r"\par")
            
        elif isinstance(block, NumberedListBlock):
            for idx, item in enumerate(block.items, 1):
                clean = re.sub(r'<[^>]+>', '', item)
                rtf.append(f"\\f1\\fs20  {idx}. " + clean + r"\par")
            rtf.append(r"\par")
            
        elif isinstance(block, TableBlock):
            # Render tables as a tabbed monospaced block for bulletproof cross-platform RTF compatibility
            col_widths = [len(h) for h in block.headers]
            for row in block.rows:
                for idx, cell in enumerate(row):
                    if idx >= len(col_widths):
                        break
                    col_widths[idx] = max(col_widths[idx], len(str(cell)))
            
            rtf.append(r"\f0\fs16") # Monospace
            
            # Row builder
            def make_row(cells):
                out = []
                for idx, cell in enumerate(cells):
                    if idx >= len(col_widths):
                        break
                    w = col_widths[idx]
                    out.append(str(cell).ljust(w + 3))
                return "".join(out)
                
            rtf.append(r"\b " + make_row(block.headers) + r"\b0\par")
            rtf.append("-" * (sum(col_widths) + len(col_widths) * 3) + r"\par")
            
            for row in block.rows:
                rtf.append(make_row(row) + r"\par")
            rtf.append(r"\par\f1\fs20") # Restore Arial
            
        elif isinstance(block, CodeBlock):
            rtf.append(r"\f0\fs16 " + block.text.replace("\n", r"\par ") + r"\par\par\f1\fs20")
            
        elif isinstance(block, DividerBlock):
            rtf.append(r"\par------------------------------------------------------------------------\par\par")
            
        elif isinstance(block, PageBreakBlock):
            rtf.append(r"\page ")
            
    rtf.append("}")
    filepath.write_text("".join(rtf), encoding="ascii", errors="ignore")


def render_docx(doc: Document, filepath: str | Path):
    if docx is None:
        # Fallback to plain text if python-docx is somehow unavailable
        render_txt(doc, str(filepath).replace(".docx", ".txt"))
        return
        
    filepath = Path(filepath)
    filepath.parent.mkdir(parents=True, exist_ok=True)
    
    wdoc = docx.Document()
    
    # helper for background cell coloring in docx
    def set_cell_background(cell, fill_hex):
        shading_elm = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
        cell._tc.get_or_add_tcPr().append(shading_elm)
        
    for block in doc.blocks:
        if isinstance(block, CoverBlock):
            p_title = wdoc.add_paragraph()
            p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
            run_title = p_title.add_run(block.title)
            run_title.font.name = "Arial"
            run_title.font.size = Pt(24)
            run_title.font.bold = True
            run_title.font.color.rgb = RGBColor(26, 82, 118) # #1a5276
            
            if block.subtitle:
                p_sub = wdoc.add_paragraph()
                p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
                run_sub = p_sub.add_run(block.subtitle)
                run_sub.font.name = "Arial"
                run_sub.font.size = Pt(12)
                run_sub.font.italic = True
                run_sub.font.color.rgb = RGBColor(102, 102, 102)
                
            wdoc.add_paragraph() # Spacer
            wdoc.add_paragraph(f"Autor: {block.author}")
            wdoc.add_paragraph(f"Data: {block.date_str}")
            for k, v in block.metadata.items():
                wdoc.add_paragraph(f"{k}: {v}")
                
            wdoc.add_page_break()
            
        elif isinstance(block, HeadingBlock):
            p = wdoc.add_heading(level=block.level)
            run = p.add_run(block.text)
            run.font.name = "Arial"
            run.font.color.rgb = RGBColor(26, 82, 118)
            
        elif isinstance(block, ParagraphBlock):
            clean = re.sub(r'<[^>]+>', '', block.text)
            p = wdoc.add_paragraph(clean)
            p.paragraph_format.space_after = Pt(6)
            
        elif isinstance(block, BulletListBlock):
            for item in block.items:
                clean = re.sub(r'<[^>]+>', '', item)
                wdoc.add_paragraph(clean, style="List Bullet")
                
        elif isinstance(block, NumberedListBlock):
            for idx, item in enumerate(block.items, 1):
                clean = re.sub(r'<[^>]+>', '', item)
                # Word handles list formatting natively when using 'List Number'
                wdoc.add_paragraph(clean, style="List Number")
                
        elif isinstance(block, TableBlock):
            wtable = wdoc.add_table(rows=len(block.rows) + 1, cols=len(block.headers), style="Table Grid")
            wtable.alignment = WD_TABLE_ALIGNMENT.CENTER
            
            # Format header
            hdr_cells = wtable.rows[0].cells
            for idx, h in enumerate(block.headers):
                hdr_cells[idx].text = h
                set_cell_background(hdr_cells[idx], "1A5276")
                # Bold text
                p = hdr_cells[idx].paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                for run in p.runs:
                    run.font.bold = True
                    run.font.color.rgb = RGBColor(255, 255, 255)
                    run.font.size = Pt(9.5)
                    
            # Format rows
            for r_idx, row in enumerate(block.rows):
                row_cells = wtable.rows[r_idx + 1].cells
                fill_color = "F8F9FA" if r_idx % 2 == 1 else "FFFFFF"
                for c_idx, cell in enumerate(row):
                    row_cells[c_idx].text = str(cell)
                    set_cell_background(row_cells[c_idx], fill_color)
                    # Align cell
                    p = row_cells[c_idx].paragraphs[0]
                    align = block.col_aligns[c_idx] if c_idx < len(block.col_aligns) else "left"
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if align == "right" else (WD_ALIGN_PARAGRAPH.CENTER if align == "center" else WD_ALIGN_PARAGRAPH.LEFT)
                    for run in p.runs:
                        run.font.size = Pt(9)
                        
            wdoc.add_paragraph() # Spacer after table
            
        elif isinstance(block, CodeBlock):
            p = wdoc.add_paragraph()
            run = p.add_run(block.text)
            run.font.name = "Courier New"
            run.font.size = Pt(8.5)
            p.paragraph_format.left_indent = Inches(0.2)
            
        elif isinstance(block, DividerBlock):
            p = wdoc.add_paragraph()
            run = p.add_run("-" * 50)
            run.font.color.rgb = RGBColor(200, 200, 200)
            
        elif isinstance(block, PageBreakBlock):
            wdoc.add_page_break()
            
    wdoc.save(filepath)


# ── Content Builders ─────────────────────────────────────────────────────────

def build_mem001(profile: ProjectProfile, sat_spec, sub_spec) -> Document:
    doc = Document("MEM-001 — Especificações Técnicas", "Parâmetros Físicos e Acústicos", code="MEM-001")
    doc.heading("Volume III — Memorial: Especificações Técnicas (MEM-001)", level=1)
    
    ds = DRIVERS[profile.satellite_driver]
    dw = DRIVERS[profile.subwoofer_driver]
    rs = sealed_box(ds, net_driver_volume_liters(sat_spec))
    rw = sealed_box(dw, net_driver_volume_liters(sub_spec))
    sat_cab = SatelliteCabinet(spec=sat_spec)
    sub_cab = SubwooferCabinet(spec=sub_spec)
    
    doc.heading("1. Especificações Gerais do Sistema", level=2)
    doc.table(
        ["Parâmetro", "Valor"],
        [
            ["Projeto", f"{profile.project_name} — {profile.project_subtitle}"],
            ["Configuração", "2 Satélites + 1 Subwoofer Dual-Câmara"],
            ["Tipo", "Selado (acusticamente), amplificação externa"],
            ["Material", f"{profile.material.name} ({profile.material.density_kgm3} kg/m³)"],
            ["Acabamento", profile.finish or "PU Preto Acetinado"],
        ]
    )
    
    doc.heading("2. Especificações do Satélite", level=2)
    doc.table(
        ["Parâmetro", "Valor"],
        [
            ["Gabinete / Modelo", "S-165 (Selada)"],
            ["Dimensões Externas (LxAxP)", f"{sat_spec.width:.0f} × {sat_spec.height:.0f} × {sat_spec.depth:.0f} mm"],
            ["Volume Bruto (geométrico interno)", f"{sat_spec.internal_volume_liters:.2f} L"],
            ["Volume Líquido (sintonia efetiva)", f"{net_driver_volume_liters(sat_spec):.2f} L (subtraídos transdutores e travessas)"],
            ["Espessura Baffle Frontal", f"{sat_spec.front:.0f} mm (MDF Colado)"],
            ["Espessura Painéis", f"{sat_spec.panel:.0f} mm"],
            ["Midwoofer", f"{ds.name} (6.5\")"],
            ["Tweeter", f"{_tweeter_driver_label(profile)} (1\" dome)"],
            ["Crossover (Satélite)", "Passivo de 2 vias (~2.5 kHz). Crossover ativo SAT↔SUB: ~80-100 Hz (externo)"],
            ["Frequência de Ressonância (Fc)", f"{rs.fc:.1f} Hz"],
            ["Qtc do Sistema", f"{rs.qtc:.3f} ({rs.alignment})"],
            ["Frequência de Corte (F3)", f"{rs.f3:.1f} Hz"],
            ["Massa Estimada", f"~{sat_cab.estimate_weight_kg():.1f} kg por caixa"],
        ]
    )
    
    doc.heading("3. Especificações do Subwoofer", level=2)
    doc.table(
        ["Parâmetro", "Valor"],
        [
            ["Gabinete / Modelo", "Dual 10\" Selada"],
            ["Dimensões Externas (LxAxP)", f"{sub_spec.width:.0f} × {sub_spec.height:.0f} × {sub_spec.depth:.0f} mm"],
            ["Volume Bruto por Câmara (geométrico)", f"{sub_spec.internal_volume_liters_per_chamber:.2f} L"],
            ["Volume Líquido por Câmara (sintonia)", f"{net_driver_volume_liters(sub_spec):.2f} L (subtraídos transdutores e travessas)"],
            ["Espessura Baffle Frontal", f"{sub_spec.front:.0f} mm (MDF Colado)"],
            ["Divisória Interna Dupla", f"{sub_spec.divider:.0f} mm (MDF Colado)"],
            ["Drivers Subwoofer", f"2 × {dw.name} (10\")"],
            ["Potência Admissível", f"2 × {dw.power_rms:.0f} W RMS"],
            ["Crossover (Subwoofer)", "Apenas crossover ativo externo (~80-100 Hz). Não há crossover passivo interno."],
            ["Frequência de Ressonância (Fc)", f"{rw.fc:.1f} Hz"],
            ["Qtc do Sistema", f"{rw.qtc:.3f} ({rw.alignment})"],
            ["Frequência de Corte (F3)", f"{rw.f3:.1f} Hz"],
            ["Massa Estimada", f"~{sub_cab.estimate_weight_kg():.1f} kg"],
        ]
    )
    
    doc.heading("4. Comparativo de Parâmetros Acústicos", level=2)
    doc.table(
        ["Parâmetro", "SATÉLITE (S-165)", "SUBWOOFER (DUAL 10\")"],
        [
            ["Fs do Alto-Falante", f"{ds.fs:.0f} Hz", f"{dw.fs:.0f} Hz"],
            ["Qts do Alto-Falante", f"{ds.qts:.3f}", f"{dw.qts:.3f}"],
            ["Vas do Alto-Falante", f"{ds.vas:.1f} L", f"{dw.vas:.1f} L"],
            ["Fc do Sistema", f"{rs.fc:.1f} Hz", f"{rw.fc:.1f} Hz"],
            ["Qtc do Sistema", f"{rs.qtc:.3f}", f"{rw.qtc:.3f}"],
            ["F3 (-3 dB)", f"{rs.f3:.1f} Hz", f"{rw.f3:.1f} Hz"],
            ["Alinhamento Teórico", rs.alignment, rw.alignment],
        ]
    )
    
    doc.paragraph("<b>Observações sobre o comportamento acústico:</b> O Qtc do satélite (~1.30) corresponde a um alinhamento subamortecido com elevação na região de ~110 Hz, priorizando impacto e compactação (<b>alinhamento compacto de alto impacto — Hi-Fi / HT</b>). O subwoofer (Qtc ~1.65) produz um pico de ~4.7 dB em ~55 Hz, característico de caixa selada compacta com alta autoridade em graves de impacto. Não se trata de resposta plana (Butterworth Qtc=0.707), e sim de um alinhamento deliberado para gabinetes compactos com elevada energia na faixa sub-graves. O sistema completo é selado, sem dutos, e o crossover ativo externo em ~80-100 Hz completa a transição entre satélites e subwoofer.")
    
    return doc


def build_mem002(profile: ProjectProfile, sat_spec) -> Document:
    doc = Document("MEM-002 — Materiais e Fornecedores", "Especificações e Sugestões", code="MEM-002")
    doc.heading("Volume III — Memorial: Materiais e Fornecedores (MEM-002)", level=1)
    
    doc.heading("1. Materiais Estruturais", level=2)
    doc.table(
        ["Material", "Especificação", "Fornecedor Sugerido", "Observações"],
        [
            ["MDF Ultra Premium", f"{sat_spec.panel:.0f} mm, 760 kg/m³", "Duratex / Berneck", "Classe E1, alta densidade e resistência à umidade."],
            ["MDF Frente Dupla", f"2 × {sat_spec.panel:.0f} mm coladas = {sat_spec.front:.0f} mm", "Duratex / Berneck", "Garante baffle extremamente rígido, ideal para usinagem."],
            ["Cola PVA D3", "Impermeável, classe D3", "Tecbond / Cascola", "Aplicação contínua em todas as juntas para selagem hermética."],
            ["Manta Acústica", "Poliéster 40 mm", "Sonex / Termicol", "Forro interno das paredes (fundo, laterais, topo/base). Não aplicar na frontal."],
            ["Fibra Siliconada", "Poliéster siliconada, ~25 g/L", "Sonex / Termicol", "Preenchimento solto interno para amortecimento de ondas estacionárias."],
            ["Primer PU", "Fundo poliuretano", "Sayerlack / Renner", "Para preparação da superfície de MDF antes da pintura."],
            ["Tinta PU", "Preto Acetinado / Fosco", "Sayerlack / Renner", "Pintura de alto acabamento por pulverização com cura de 48h."],
        ],
        col_widths=[0.25, 0.25, 0.25, 0.25]
    )
    
    doc.heading("2. Transdutores e Eletrônica", level=2)
    doc.table(
        ["Componente", "Especificação", "Fornecedor Sugerido", "Observações"],
        [
            ["Woofer 6.5\"", f"{DRIVERS[profile.satellite_driver].name}", "Bomber Speakers", "100 W RMS, 4 ohms, excelente dinâmica."],
            ["Tweeter 1\"", f"{_tweeter_driver_label(profile)} (Dome)", "Parts Express", "Suave dispersão e casamento ideal de sensibilidade."],
            ["Subwoofer 10\"", f"{DRIVERS[profile.subwoofer_driver].name}", "Bomber Speakers", "400 W RMS, 4 ohms por câmara."],
            ["Crossover", "Passivo de 2 vias (~2.5 kHz)", "Soma / Mondial", "Componentes selecionados para distorção mínima."],
            ["Borne de Conexão", "Terminal duplo dourado", "Navo / Som Innov", "Bornes do tipo bananeira de alto contato elétrico."],
            ["Cabo Interno (Graves)", "Cabo OFC de 2.5 mm²", "Starke / Nextel", "Cobre puro livre de oxigênio para woofer/sub."],
            ["Cabo Interno (Agudos)", "Cabo OFC de 1.5 mm²", "Starke / Nextel", "Cobre puro livre de oxigênio para tweeter."],
        ],
        col_widths=[0.25, 0.25, 0.25, 0.25]
    )
    
    doc.heading("3. Ferragens e Acabamento", level=2)
    ferragens_rows = [
        ["Parafusos Woofer/Sub", "Parafuso M6 sextavado (bucha americana)", "Ciser / Tigre", "Fixação dos alto-falantes de graves com bucha americana M6."],
        ["Pinos Guia", "6 mm × 30 mm", "Tigre / Ciser", "Para alinhamento das chapas da frente dupla colada."],
        ["Pés de Borracha", "Diâmetro de 30 mm", "3M / Diversos", "Para amortecimento da base do subwoofer (4 unidades)."],
    ]
    if getattr(sat_spec, "tweeter_screw_count", 0) > 0:
        ferragens_rows.insert(0, ["Parafusos Tweeter", "Parafuso M4 sextavado", "Ciser / Tigre", "Fixação do tweeter utilizando porca-garra."])
    doc.table(
        ["Componente", "Especificação", "Fornecedor Sugerido", "Observações"],
        ferragens_rows,
        col_widths=[0.25, 0.25, 0.25, 0.25]
    )
    
    doc.paragraph("<i>Nota de Fornecimento:</i> Todos os fornecedores listados são sugestões oficiais recomendadas pelo laboratório de acústica. Materiais equivalentes de marcas premium do mercado podem ser aplicados com total equivalência de qualidade.")
    
    return doc


def build_mem003(profile: ProjectProfile) -> Document:
    doc = Document("MEM-003 — Cabeamento e Esquema Elétrico", "Esquemas e Conexões", code="MEM-003")
    doc.heading("Volume III — Memorial: Cabeamento e Esquema Elétrico (MEM-003)", level=1)
    
    xo = profile.crossover
    passive_hz = xo.passive_hz if hasattr(xo, "passive_hz") else 2500.0
    subwoofer_hz = xo.subwoofer_hz if hasattr(xo, "subwoofer_hz") else 80.0
    order = xo.order if hasattr(xo, "order") else 2
    
    doc.heading("1. Diagrama Geral de Conexões Elétricas", level=2)
    doc.paragraph("<b>Módulo Satélite (2 vias passivo):</b>")
    doc.paragraph("[ BORNE PRINCIPAL DE ENTRADA ] --( Cabo OFC 2.5 mm² )--> [ CROSSOVER PASSIVO ]")
    doc.paragraph("     |---> [ FILTRO PASSA-ALTA ] --( Cabo OFC 1.5 mm² )--> [ TWEETER 1\" ]")
    doc.paragraph("     |---> [ FILTRO PASSA-BAIXA ] --( Cabo OFC 2.5 mm² )--> [ WOOFER 6.5\" ]")
    
    doc.paragraph("<b>Módulo Subwoofer (Dual-Mono):</b>")
    doc.paragraph("Cada câmara independente possui seu próprio borne no painel de fundo:")
    doc.paragraph("[ BORNE DA CÂMARA A (ESQ) ] --( Cabo OFC 2.5 mm² )--> [ SUBWOOFER A 10\" ]")
    doc.paragraph("[ BORNE DA CÂMARA B (DIR) ] --( Cabo OFC 2.5 mm² )--> [ SUBWOOFER B 10\" ]")
    
    doc.heading("2. Especificação Física dos Cabos Internos", level=2)
    doc.table(
        ["Trecho", "Tipo de Cabo", "Comprimento Recomendado", "Conexão na Extremidade"],
        [
            ["Borne -> Crossover (SAT)", "Cabo OFC de 2.5 mm²", "Mínimo Possível (~35 cm)", "Terminais faston de encaixe rápido ou solda pura"],
            ["Crossover -> Woofer (SAT)", "Cabo OFC de 2.5 mm²", "Mínimo Possível (~30 cm)", "Terminais faston macho/fêmea de latão niquelado"],
            ["Crossover -> Tweeter (SAT)", "Cabo OFC de 1.5 mm²", "Mínimo Possível (~35 cm)", "Terminais faston com isolamento termoencolhível"],
            ["Borne -> Driver (SUB)", "Cabo OFC de 2.5 mm²", "Mínimo Possível (~45 cm)", "Terminais de pressão ou soldagem direta nos drivers"],
        ],
        col_aligns=["left", "left", "center", "left"]
    )
    
    doc.heading("3. Projeto da Rede de Crossover (Filtro Passivo)", level=2)
    doc.paragraph(f"A rede de divisão de frequências projetada consiste em um filtro Linkwitz-Riley ou Butterworth de {order}ª ordem ({order * 6} dB/oitava) com frequência de corte em <b>{passive_hz:.0f} Hz</b>.")
    
    # Simple crossover calculation values
    try:
        des = design_crossover(fc_hz=passive_hz, impedance=8.0, order=order, series="E24")
        leg = des.to_legacy()
        doc.table(
            ["Filtro", "Componente", "Valor Calculado", "Série Comercial (E24)"],
            [
                ["Passa-Baixa (Woofer)", "Indutor Série (L1)", f"{leg.lp_inductor_mH} mH", f"{des.commercial_parts[0].nominal} mH"],
                ["Passa-Baixa (Woofer)", "Capacitor Paralelo (C1)", f"{leg.lp_capacitor_uF} µF", f"{des.commercial_parts[1].nominal} µF"],
                ["Passa-Alta (Tweeter)", "Capacitor Série (C2)", f"{leg.hp_capacitor_uF} µF", f"{des.commercial_parts[2].nominal} µF"],
                ["Passa-Alta (Tweeter)", "Indutor Paralelo (L2)", f"{leg.hp_inductor_mH} mH", f"{des.commercial_parts[3].nominal} mH"],
            ]
        )
    except Exception:
        doc.paragraph("<i>Componentes estimados para impedância de 8 ohms (consulte o memorial eletrônico detalhado para sintonizar conforme os drivers exatos).</i>")
        
    doc.paragraph("<b>Atenção à Polaridade:</b> Respeitar estritamente a fase elétrica (sinal + vermelho, sinal - preto). No filtro de 2ª ordem, é comum inverter a polaridade do tweeter em 180° para compensar o atraso de fase na região de cruzamento e evitar cancelamentos indesejados no baffle step.")
    
    return doc


def build_mem004(profile: ProjectProfile) -> Document:
    doc = Document("MEM-004 — Posicionamento no Ambiente", "Instalação e Acústica de Sala", code="MEM-004")
    doc.heading("Volume III — Memorial: Posicionamento no Ambiente (MEM-004)", level=1)
    
    doc.heading("1. Posicionamento dos Módulos Satélite S-165", level=2)
    doc.paragraph("Os satélites principais são responsáveis pela imagem estéreo frontal, claridade vocal e palco sonoro tridimensional. Recomenda-se seguir as seguintes regras práticas de instalação:")
    doc.bullet_list([
        "<b>Altura do Tweeter:</b> O tweeter deve ser posicionado na altura exata do ouvido do ouvinte sentado na posição principal (geralmente entre 90 cm e 110 cm do piso).",
        "<b>Triângulo Estéreo:</b> Formar um triângulo equilátero perfeito entre as caixas esquerda (L), direita (R) e a cabeça do ouvinte principal (ângulo de 60° entre caixas).",
        "<b>Toe-in (Ângulo de Convergência):</b> Apontar os satélites levemente para dentro (cerca de 10° a 25°) para alinhar o eixo acústico dos tweeters com a posição de audição, melhorando a precisão do foco central e agudos.",
        "<b>Distância das Paredes:</b> Evitar encostar as caixas nas paredes traseiras ou laterais. Uma folga mínima de 30 cm a 50 cm é recomendada para reduzir reflexões precoces de médias-frequências e evitar reforço artificial de graves baixos.",
    ])
    
    doc.heading("2. Posicionamento do Subwoofer Dual 10\"", level=2)
    doc.paragraph("Diferente das frequências médias e agudas, as baixas frequências (abaixo de 120 Hz) propagam-se de forma omnidirecional. A posição do subwoofer define a distribuição das ondas estacionárias (modos de sala) e o impacto geral:")
    doc.bullet_list([
        "<b>Posição de Canto (Corner Loading):</b> Posicionar o subwoofer próximo a um canto da sala aumenta a sensibilidade teórica do sistema (reforço mecânico de contorno), mas pode causar picos e ressonâncias exageradas em salas não tratadas (graves descontrolados).",
        "<b>Posicionamento Central:</b> Colocar o subwoofer centralizado horizontalmente entre os dois satélites (alinhado com o canal central técnico) garante o melhor acoplamento de fase acústica na transição de frequências satélite-subwoofer.",
        "<b>Método do Subcrawl (Rastejamento):</b> Posicione o subwoofer na cadeira do ouvinte principal tocando um grave senoidal contínuo. Rasteje pelo piso da sala e encontre onde o grave soa mais plano e limpo, sem cancelamentos. Esse é o ponto acústico ideal para instalar a caixa do subwoofer.",
    ])
    
    doc.heading("3. Ângulos de Dispersão Acústica recomendados", level=2)
    doc.table(
        ["Módulo", "Eixo Horizontal", "Eixo Vertical", "Frequência Limiar"],
        [
            ["Satélite S-165 (Tweeter)", "Dispersão linear de ±30°", "Dispersão estreita de ±15°", "> 3.500 Hz"],
            ["Satélite S-165 (Woofer)", "Dispersão de ±45°", "Dispersão de ±40°", "< 2.000 Hz"],
            ["Subwoofer Dual 10\"", "Omnidirecional (360°)", "Omnidirecional (360°)", "< 120 Hz"],
        ],
        col_aligns=["left", "center", "center", "left"]
    )
    
    return doc


def build_mem005(profile: ProjectProfile) -> Document:
    doc = Document("MEM-005 — Checklist Final e Manutenção", "Controle de Qualidade", code="MEM-005")
    doc.heading("Volume III — Memorial: Checklist Final e Manutenção (MEM-005)", level=1)
    
    doc.heading("1. Checklist de Montagem e Testes Físicos", level=2)
    doc.paragraph("Antes de conectar o sistema a qualquer amplificador de potência de áudio, execute rigidamente a seguinte rotina de controle de qualidade física:")
    doc.bullet_list([
        "<b>Inspeção Visual:</b> Verificar ausência total de trincas nas colagens, lascas ou imperfeições de vedação ao redor dos anéis de assentamento dos alto-falantes.",
        "<b>Hermeticidade (Teste de Vedação):</b> Com o gabinete montado, pressione levemente o cone do woofer/subwoofer para dentro com a palma das mãos. O cone deve retornar de forma lenta e controlada (retorno rápido de <0.2 s indica vazamento severo de ar nas juntas ou no borne).",
        "<b>Conectividade Elétrica:</b> Utilizar multímetro digital em escala de resistência (ohms) nos terminais externos para certificar impedância compatível e ausência de curto-circuito.",
        "<b>Polaridade das Bobinas:</b> Encoste uma bateria de 1.5V nos bornes externos. O cone do woofer/subwoofer deve deslocar-se para frente (sinal positivo). Se deslocar para trás, a fiação interna está invertida.",
    ])
    
    doc.heading("2. Calibração Inicial do Sistema", level=2)
    doc.paragraph("Rotina de testes sugerida utilizando gerador de áudio ou software de medição (ex: REW - Room EQ Wizard) com microfone de medição calibrado:")
    doc.bullet_list([
        "<b>Varredura de Frequência (Sweeps):</b> Rodar varredura de tom senoidal contínuo de 20 Hz a 20 kHz em baixo volume para verificar ruídos estruturais (chocalhar, vibrações de cabos ou sopro nos parafusos).",
        "<b>Ajuste do Crossover Ativo:</b> Se utilizar amplificador ativo ou receiver com crossover ativo, ajustar frequência de corte (crossover) na faixa recomendada de 80 Hz a 100 Hz (filtro de 2ª ordem ou superior).",
        "<b>Amortecimento de Sala:</b> Adicionar almofadas, carpetes ou painéis de espuma acústica de alta densidade se notar eco excessivo (reverb de sala) ou perda de inteligibilidade de voz na faixa do satélite.",
    ])
    
    doc.heading("3. Manutenção Preventiva do Sistema", level=2)
    doc.paragraph("Para garantir a durabilidade e o desempenho de alta fidelidade ao longo de décadas, siga os seguintes cuidados de conservação:")
    doc.table(
        ["Componente", "Ação Recomendada", "Frequência", "Material Aplicado"],
        [
            ["Gabinete (Acabamento)", "Remover poeira fina", "Semanalmente", "Pano de microfibra macio, seco ou levemente úmido com água"],
            ["Suspensão de Borracha", "Evitar ressecamento solar", "Semanal", "Manter caixas distantes de incidência direta de radiação solar"],
            ["Parafusos de Fixação", "Reaperto de torques", "Semestral", "Chave para manter 2.5 Nm (woofer/sub) e 1.0 Nm (tweeter)"],
            ["Contatos Traseiros", "Limpeza de bornes", "Anual", "Álcool isopropílico para remover oxidações metálicas"],
        ]
    )
    
    return doc


def build_gen001(profile: ProjectProfile, sat_spec, sub_spec) -> Document:
    doc = Document("GEN-001 — Matriz Mestra de Dimensões", "Dimensões Oficiais do Gabinete", code="GEN-001")
    doc.heading("Volume I — Geral: Matriz Mestra de Dimensões (GEN-001)", level=1)
    
    doc.paragraph("A matriz mestra estabelece as dimensões matemáticas oficiais de fabricação de todos os módulos. Quaisquer desenhos 3D ou representações de prancha derivam diretamente destes valores sintonizados.")
    
    doc.heading("1. Dimensões Gerais do Módulo Satélite (S-165)", level=2)
    doc.table(
        ["Parâmetro Físico", "Fórmula / Cálculo", "Valor sintonizado (mm)", "Código de Peça"],
        [
            ["Largura Externa (W)", "Perfil", f"{sat_spec.width:.1f}", "SAT-EXT-W"],
            ["Altura Externa (H)", "Perfil", f"{sat_spec.height:.1f}", "SAT-EXT-H"],
            ["Profundidade Externa (D)", "Perfil", f"{sat_spec.depth:.1f}", "SAT-EXT-D"],
            ["Baffle Frontal Colado", "Frente Dupla (2x)", f"{sat_spec.front:.1f}", "SAT-FR-T"],
            ["Painel de MDF Comum", "Espessura Nominal", f"{sat_spec.panel:.1f}", "MDF-T"],
            ["Largura Interna (w_int)", "W - 2 × Painel", f"{sat_spec.internal_width:.1f}", "SAT-INT-W"],
            ["Altura Interna (h_int)", "H - 2 × Painel", f"{sat_spec.internal_height:.1f}", "SAT-INT-H"],
            ["Profundidade Interna (d_int)", "D - Frente - Painel", f"{sat_spec.internal_depth:.1f}", "SAT-INT-D"],
            ["Volume Útil Estimado", "Cálculo Físico", f"{sat_spec.internal_volume_liters:.2f} L", "SAT-VOL"],
            ["Eixo vertical do Tweeter", "Topo externo - Y_tw", f"{sat_spec.tweeter_center_y:.1f}", "SAT-TW-Y"],
            ["Eixo vertical do Woofer", "Topo externo - Y_wf", f"{sat_spec.woofer_center_y:.1f}", "SAT-WF-Y"],
        ],
        col_widths=[0.3, 0.3, 0.2, 0.2]
    )
    
    doc.heading("2. Dimensões Gerais do Subwoofer Dual 10\"", level=2)
    doc.table(
        ["Parâmetro Físico", "Fórmula / Cálculo", "Valor sintonizado (mm)", "Código de Peça"],
        [
            ["Largura Externa (W)", "Perfil", f"{sub_spec.width:.1f}", "SUB-EXT-W"],
            ["Altura Externa (H)", "Perfil", f"{sub_spec.height:.1f}", "SUB-EXT-H"],
            ["Profundidade Externa (D)", "Perfil", f"{sub_spec.depth:.1f}", "SUB-EXT-D"],
            ["Baffle Frontal Colado", "Frente Dupla (2x)", f"{sub_spec.front:.1f}", "SUB-FR-T"],
            ["Divisória Interna Dupla", "Chapa Dupla (2x)", f"{sub_spec.divider:.1f}", "SUB-DIV-T"],
            ["Largura Interna Total", "W - 2 × Painel", f"{sub_spec.internal_width:.1f}", "SUB-INT-W"],
            ["Largura Útil por Câmara", "(W_int - Divisória)/2", f"{sub_spec.chamber_width:.1f}", "SUB-CH-W"],
            ["Altura Interna", "H - 2 × Painel", f"{sub_spec.internal_height:.1f}", "SUB-INT-H"],
            ["Profundidade Interna", "D - Frente - Painel", f"{sub_spec.internal_depth:.1f}", "SUB-INT-D"],
            ["Volume Útil por Câmara", "Cálculo por Cavidade", f"{sub_spec.internal_volume_liters_per_chamber:.2f} L", "SUB-CH-V"],
        ],
        col_widths=[0.3, 0.3, 0.2, 0.2]
    )
    
    return doc


def build_gen002(profile: ProjectProfile, sat_spec) -> Document:
    doc = Document("GEN-002 — Especificação Geral de Fabricação", "Normas e Tolerâncias Técnicas", code="GEN-002")
    doc.heading("Volume I — Geral: Especificação Geral de Fabricação (GEN-002)", level=1)
    
    doc.heading("1. Tolerâncias Dimensionais de Usinagem", level=2)
    doc.table(
        ["Operação de Fabricação", "Tolerância Máxima Admitida", "Instrumento de Controle"],
        [
            ["Corte Linear de Painéis", "±0.3 mm", "Paquímetro Digital de precisão de oficina"],
            ["Esquadro de Juntas / Alinhamento", "±0.5 mm", "Esquadro de precisão de aço retificado"],
            ["Furo Passante dos Drivers", "±0.2 mm", "Compasso de tupia ou fresadora CNC sintonizada"],
            ["Rebaixo de Embutimento (Diâmetro)", "±0.2 mm", "Paquímetro Digital / Gabarito circular"],
            ["Rebaixo de Embutimento (Profundidade)", "±0.1 mm", "Paquímetro com haste de profundidade / CNC"],
            ["Posicionamento das Travessas Internas", "±1.0 mm", "Trena de aço sintonizada"],
        ]
    )
    
    doc.heading("2. Especificações de Corte e Colagem", level=2)
    doc.bullet_list([
        "<b>Qualidade das Bordas:</b> Os cortes de painéis de MDF devem ser perfeitamente retilíneos, limpos e livres de lascamento ou quebras na superfície de melamina protetora. Utilizar serras com dentes trapezoidais de metal duro específicos para painéis revestidos.",
        "<b>Adesivos Estruturais:</b> Aplicar de forma contínua em todas as juntas o adesivo de acetato de polivinila <i>PVA classe D3 Premium</i> de alta performance. Juntas secas sem adesivo ou vãos na aplicação causam sérios problemas de estanqueidade e ruídos estruturais.",
        "<b>Pressão e Cura:</b> Prensar as juntas com sargentos do tipo barra longa com força de aperto uniforme por um período mínimo de 45 minutos. Permitir a cura estrutural completa por 24 horas antes de aplicar qualquer esforço de lixamento ou movimentação pesada.",
    ])
    
    doc.heading("3. Usinagem de Detalhes Geométricos", level=2)
    doc.bullet_list([
        "<b>Recortes Circulares:</b> Executar obrigatoriamente utilizando tupia manual com compasso de corte ou centro de usinagem computadorizado (CNC). Evitar totalmente o uso de serra tico-tico manual, que gera ovalização indesejada.",
        "<b>Chanfro Traseiro (Chamfer):</b> Chanfrar as bordas internas traseiras dos recortes circulares dos midwoofers em 45° (cerca de 12 mm a 18 mm de largura). Isso garante o fluxo de ar livre traseiro sem reflexões precoces de compressão.",
        "<b>Buchas Americanas (T-Nuts):</b> Instalar de forma robusta buchas americanas do tipo rosca métrica (M4 para tweeters, M6 para woofers e subwoofers) na face traseira interna do baffle duplo antes de fechar a caixa com a tampa traseira.",
    ])
    
    return doc


def build_gen003(profile: ProjectProfile, sat_spec, sub_spec) -> Document:
    doc = Document("GEN-003 — Lista Geral de Materiais (BOM)", "BOM Consolidada", code="GEN-003")
    doc.heading("Volume I — Geral: Lista Geral de Materiais - BOM Geral (GEN-003)", level=1)
    
    sat_cab = SatelliteCabinet(spec=sat_spec)
    sub_cab = SubwooferCabinet(spec=sub_spec)
    
    doc.heading("1. Painéis de MDF (para o sistema completo 2.1: 2x Satélite + 1x Subwoofer)", level=2)
    
    panel_rows = []
    for p in sat_cab.panels:
        panel_rows.append(["SAT", f"{p.name}", f"{p.width:.0f} × {p.height:.0f} × {p.thickness:.0f}", str(p.quantity * 2), p.notes or "Estrutural"])
    for p in sub_cab.panels:
        panel_rows.append(["SUB", f"{p.name}", f"{p.width:.0f} × {p.height:.0f} × {p.thickness:.0f}", str(p.quantity), p.notes or "Estrutural"])

    doc.table(
        ["Módulo", "Peça", "Dimensões de Corte (mm)", "Qtde Total", "Função / Obs"],
        panel_rows
    )
    
    doc.heading("2. Transdutores e Ferragens do Sistema", level=2)
    doc.table(
        ["Componente", "Especificação Comercial", "Qtde", "Aplicação e Detalhes"],
        [
            ["Midwoofer 6.5\"", f"{DRIVERS[profile.satellite_driver].name}", "2", "Gama média e vocal nos módulos satélite"],
            ["Tweeter 1\"", _tweeter_driver_label(profile), "2", "Agudos de alta fidelidade e palco sonoro"],
            ["Subwoofer 10\"", f"{DRIVERS[profile.subwoofer_driver].name}", "2", "Graves de alto impacto (um por câmara)"],
            ["Parafusos M4", "Aço zincado, 12 mm sextavados", "8", "Fixação do tweeter em porca-garra (4 por tweeter × 2 satélites)"],
            ["Parafusos M6", "Aço zincado, 20 mm sextavados", "32", "Fixação de woofers e subwoofers com buchas americanas (8 por driver × 4 drivers)"],
            ["Porcas / Buchas M4", "Rosca métrica M4 em aço", "8", "Embutidos no fundo do baffle do tweeter"],
            ["Buchas M6", "Rosca métrica M6 para madeira", "32", "Embutidos no fundo dos baffles de woofers e subwoofers"],
        ]
    )

    # ── Seção 3: Manta e Fibra Siliconada ──
    doc.heading("3. Manta Acústica e Fibra Siliconada (Sistema Completo)", level=2)
    sat_vol = float(sat_cab.internal_volume_liters)
    sub_vol_chamber = float(sub_cab.chamber_volume_liters)
    sat_fiber_g = calculate_fiberglass_grams(sat_vol)
    sub_fiber_per_chamber_g = calculate_fiberglass_grams(sub_vol_chamber)
    sub_fiber_total_g = sub_fiber_per_chamber_g * 2
    total_fiber_g = sat_fiber_g * 2 + sub_fiber_total_g
    doc.table(
        ["Material", "Módulo", "Quantidade", "Detalhes"],
        [
            ["Manta de Poliéster 40 mm", "Satélite (2×)", "Recortes por caixa (ver SAT-007)", "Forra interna (fundo, laterais, topo/base). Não aplicar na frontal."],
            ["Manta de Poliéster 40 mm", "Subwoofer (1×)", "Recortes por câmara (ver SUB-007)", "Forra interna por câmara. Não aplicar na frontal."],
            ["Fibra Siliconada", "Satélite (2×)", f"≈ {sat_fiber_g} g por caixa ({sat_fiber_g * 2} g total)", f"Volume útil: {sat_vol:.1f} L cada"],
            ["Fibra Siliconada", "Subwoofer (1×)", f"≈ {sub_fiber_per_chamber_g} g por câmara ({sub_fiber_total_g} g total)", f"Volume por câmara: {sub_vol_chamber:.1f} L"],
            ["Fibra Siliconada", "TOTAL SISTEMA", f"≈ {total_fiber_g} g ({total_fiber_g / 1000:.2f} kg)", "Regra: ~25 g/L de volume útil"],
        ]
    )
    doc.paragraph(
        "Nota: A manta é aplicada como forro nas paredes internas (exceto frontal). "
        "A fibra siliconada é preenchimento solto distribuído no volume restante. "
        "Ambos são complementares — manta + fibra otimizam a resposta acústica."
    )
    
    return doc


def build_gen004(profile: ProjectProfile) -> Document:
    doc = Document("GEN-004 — Índice e Controle de Revisões", "Controle de Documentos", code="GEN-004")
    doc.heading("Volume I — Geral: Índice e Controle de Revisões (GEN-004)", level=1)
    
    doc.heading("1. Índice de Documentos do Projeto", level=2)
    doc.paragraph("Abaixo consta a lista atualizada de todos os documentos oficiais que compõem o Dossiê de Engenharia do Projeto Aurora 2.1:")
    
    doc.table(
        ["Código", "Nome da Prancha / Documento", "Revisão", "Data de Emissão", "Tipo"],
        [
            ["GEN-001", "Matriz Mestra de Dimensões", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["GEN-002", "Especificação Geral de Fabricação", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["GEN-003", "Lista Geral de Materiais (BOM)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["GEN-004", "Índice e Controle de Revisões", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["GEN-005", "Glossário de Termos Técnicos", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SAT-001", "Capa do Satélite", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SAT-002", "Vistas Ortográficas (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SAT-003", "Cortes A-A, B-B e C-C (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SAT-004", "Painel Frontal - Usinagem", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SAT-005", "Travamento Estrutural (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SAT-006", "Vista Explodida (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SAT-007", "Lista de Peças e BOM (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SAT-008", "Plano de Corte Otimizado", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SAT-009", "Manual de Montagem (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SAT-010", "Resposta em Frequência (S-165)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SAT-011", "Relatório Técnico de Engenharia", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SUB-001", "Capa do Subwoofer", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SUB-002", "Vistas Ortográficas (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SUB-003", "Cortes A-A, B-B e C-C (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SUB-004", "Painel Frontal - Usinagem (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SUB-005", "Travamento Estrutural (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SUB-006", "Vista Explodida (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SUB-007", "Lista de Peças e BOM (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SUB-008", "Plano de Corte Otimizado (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Desenho A3"],
            ["SUB-009", "Manual de Montagem (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SUB-010", "Resposta em Frequência (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
            ["SUB-011", "Relatório Técnico de Engenharia (Sub)", "A", date.today().strftime("%d/%m/%Y"), "Documento A4"],
        ]
    )
    
    doc.heading("2. Controle de Alterações Técnicas (Revisões)", level=2)
    doc.table(
        ["Revisão", "Documentos Alterados", "Data de Homologação", "Descrição da Modificação"],
        [
            ["A", "Todos os documentos", date.today().strftime("%d/%m/%Y"), "Lançamento inicial homologado do Projeto Aurora 2.1 — Geometria Congelada."],
        ]
    )
    
    return doc


def append_glossary_tables(doc: Document) -> None:
    """Appends the full glossary of technical terms to the given document.

    Shared by the standalone GEN-005 and the consolidated dossier annex.
    """
    doc.heading("Glossário de Termos Técnicos", level=2)
    doc.paragraph(
        "Definições dos termos técnicos, abreviações e parâmetros utilizados ao longo de toda a "
        "documentação do Projeto Aurora 2.1. Consulte este glossário sempre que encontrar um termo desconhecido."
    )
    for section_title, terms in GLOSSARY_SECTIONS:
        doc.heading(section_title, level=3)
        doc.table(
            ["Termo / Abreviação", "Definição"],
            [[f"<b>{term}</b>", definition] for term, definition in terms],
            col_aligns=["left", "left"],
            col_widths=[0.30, 0.70],
        )


def build_gen005(profile: ProjectProfile) -> Document:
    doc = Document("GEN-005 — Glossário de Termos Técnicos", "Referência de Terminologia", code="GEN-005")
    doc.heading("Volume I — Geral: Glossário de Termos Técnicos (GEN-005)", level=1)
    append_glossary_tables(doc)
    return doc


def build_bom_document(prefix: str, cab) -> Document:
    title = f"{prefix}-007 — Lista de Peças"
    doc = Document(title, f"Mapeamento de Painéis de Corte para {cab.name}", code=f"{prefix}-007")
    doc.heading(f"Módulo {prefix} — Lista de Peças e BOM de Corte (Código {prefix}-007)", level=1)

    # Generate panels
    bom_rows = generate_bom(cab)

    doc.heading("1. Tabela Dimensional de Corte do MDF", level=2)
    rows_data = []
    for r in bom_rows:
        rows_data.append([
            r.get("code", "N/A"),
            r.get("name", "N/A"),
            f"{r.get('qty', 0)}",
            f"{r.get('width', 0):.0f} × {r.get('height', 0):.0f} × {r.get('thickness', 0):.0f} mm",
            r.get("obs", "—"),
        ])

    doc.table(
        ["Código", "Nome do Painel", "Qtd", "Dimensões (mm)", "Detalhes / Observações"],
        rows_data,
        col_aligns=["left", "left", "center", "left", "left"],
        col_widths=[0.15, 0.25, 0.1, 0.25, 0.25]
    )

    doc.heading("2. Recortes da Manta de Forramento Acústico", level=2)
    doc.paragraph(
        "Plano de corte derivado das dimensões internas do gabinete, "
        "com folga de 5 mm vs. dimensão interna (margem de corte). "
        "A manta NÃO é aplicada sobre o painel frontal. "
        "Material padrão: Manta de Poliéster 40 mm."
    )
    spec = getattr(cab, "spec", None)
    if spec is not None:
        int_w = float(getattr(spec, "internal_width", 0) or 0)
        int_h = float(getattr(spec, "internal_height", 0) or 0)
        int_d = float(getattr(spec, "internal_depth", 0) or 0)
        chamber_w = float(getattr(spec, "chamber_width", 0) or 0)
        cab_type = {
            "SAT": "satellite",
            "SUB": "subwoofer",
            "CEN": "center",
            "ATM": "atmos",
        }.get(prefix, prefix.lower())
        plan = lining_cut_plan(
            cab_type=cab_type,
            int_w=int_w,
            int_h=int_h,
            int_d=int_d,
            position_name=cab.name,
            chamber_w=chamber_w if chamber_w > 0 else None,
            per_chamber=(cab_type == "subwoofer"),
        )
        headers, rows = format_lining_table(plan, include_total=True)
        doc.table(headers, rows, col_aligns=["left", "left"], col_widths=[0.35, 0.65])
        doc.paragraph(lining_note(cab_type))
    else:
        doc.paragraph("Recortes não disponíveis — spec não encontrada para este gabinete.")

    # ── Seção 3: Fibra Siliconada (preenchimento solto) ──
    doc.heading("3. Fibra Siliconada (Preenchimento Solto)", level=2)
    doc.paragraph(
        "Preenchimento interno com fibra de poliéster siliconada para amortecimento "
        "de ondas estacionárias. Quantidade calculada pela regra de ~25 g/L de volume útil."
    )
    if spec is not None:
        vol = float(getattr(cab, "internal_volume_liters", 0) or 0)
        if cab_type == "subwoofer":
            per_chamber_g = calculate_fiberglass_grams(vol)
            total_g = per_chamber_g * 2
            doc.table(
                ["Parâmetro", "Valor"],
                [
                    ["Volume por câmara", f"{vol:.1f} L"],
                    ["Qtd por câmara", f"≈ {per_chamber_g} g"],
                    ["Qtd total (2 câmaras)", f"≈ {total_g} g ({total_g / 1000:.2f} kg)"],
                ],
                col_aligns=["left", "left"],
                col_widths=[0.45, 0.55]
            )
        else:
            fiber_g = calculate_fiberglass_grams(vol)
            doc.table(
                ["Parâmetro", "Valor"],
                [
                    ["Volume útil", f"{vol:.1f} L"],
                    ["Qtd recomendada", f"≈ {fiber_g} g ({fiber_g / 1000:.2f} kg)"],
                ],
                col_aligns=["left", "left"],
                col_widths=[0.45, 0.55]
            )
        doc.paragraph(fiberglass_note(per_chamber=(cab_type == "subwoofer")))
    else:
        doc.paragraph("Quantidade não disponível — spec não encontrada para este gabinete.")

    doc.heading("4. Métricas de Matéria-Prima de Corte", level=2)
    doc.table(
        ["Indicador de Matéria-Prima", "Cálculo do Otimizador"],
        [
            ["Área Bruta de MDF de 18 mm", f"{cab.total_mdf_area_m2:.2f} m²"],
            ["Massa do MDF (painéis secos)", f"{cab.total_mdf_mass_kg:.1f} kg"],
            ["Massa Estimada Completa (com drivers/acessórios)", f"{cab.estimate_weight_kg():.1f} kg"],
        ]
    )

    return doc


def build_manual_document(prefix: str, cab, spec) -> Document:
    title = f"{prefix}-009 — Manual de Montagem"
    doc = Document(title, f"Guia de Fabricação para {cab.name}", code=f"{prefix}-009")
    doc.heading(f"Módulo {prefix} — Manual de Montagem e Ajuste (Código {prefix}-009)", level=1)
    
    is_sub = (prefix == "SUB")
    is_sat = (prefix == "SAT")
    
    doc.heading("1. Sequência Passo a Passo de Fabricação", level=2)
    
    steps = []
    if is_sat:
        steps = [
            "<b>Pré-montagem estrutural a seco:</b> Apresente a base, laterais e painel de fundo [IDs SAT-P07, P04, P05, P03] para verificar o esquadro e folgas antes de aplicar cola PVA.",
            "<b>Colagem dos painéis internos:</b> Aplique adesivo PVA D3 de forma generosa e junte a base, topo, laterais e fundo, fixando com grampos de pressão e verificando o esquadro.",
            "<b>Instalação da travessa estrutural:</b> Insira as travessas de reforço internas [ID SAT-P08] pelo bocal frontal e cole de topo contra os painéis internos.",
            "<b>União do baffle de frente dupla:</b> Cole as duas chapas pré-usinadas [IDs SAT-P01 e SAT-P02] de 18mm com pino guia. Após 24h, cole esse bloco de 36mm na face frontal da caixa.",
            "<b>Lixamento de nivelamento:</b> Lixe progressivamente todas as arestas com lixas grão 120, 180, 220 e 320 para remover rebarbas de cola e nivelar os cantos vivos.",
            "<b>Seladora e primer:</b> Aplique duas demãos de seladora isolante com lixamento 320 entre as demãos. Aplique fundo Primer PU e faça o lixamento fino final.",
            "<b>Pintura e acabamento:</b> Aplique pintura por pulverização com tinta PU Preto Acetinado ou Fosco. Aguarde 48 horas para cura completa em ambiente seco e livre de poeira.",
            "<b>Instalação elétrica e bornes:</b> Instale o borne traseiro banana duplo e solde a placa de crossover passivo. Solde os cabos OFC de 2.5 mm² para woofer e 1.5 mm² para tweeter.",
            "<b>Montagem dos alto-falantes:</b> Instale a manta de poliéster 40mm. Parafuse o tweeter com parafusos M4 com porca-garra (torque 1.0 Nm) e o woofer com parafusos M6 com bucha americana (torque 2.5 Nm) em cruz.",
        ]
    elif is_sub:
        steps = [
            "<b>Montagem da divisória interna:</b> Cole as duas metades da divisória estrutural [IDs SUB-P10, P11] para formar o bloco rígido de 36 mm que separa as duas câmaras.",
            "<b>Pré-montagem das câmaras:</b> Verifique o esquadro entre base, laterais, divisória e painel de fundo [IDs SUB-P07, P04, P05, P03] antes de aplicar o adesivo PVA.",
            "<b>Instalação das travessas estruturais:</b> Posicione as travessas do tipo window [IDs SUB-P08 e P09] em cada câmara sintonizada e cole de topo nas laterais e divisória central.",
            "<b>Montagem do baffle de frente dupla:</b> Cole as chapas externa e interna [IDs SUB-P01, P02] com pinos guia. Fixe firmemente sob pressão por 24 horas antes de colar no corpo principal.",
            "<b>Lixamento progressivo:</b> Faça o acabamento dos painéis usando lixadeira oscilante de grãos 120 a 320, garantindo arestas perfeitamente planas para recepção do primer.",
            "<b>Aplicação de primer e selagem:</b> Sele o MDF com seladora apropriada e primer PU para impedir a absorção excessiva da tinta de acabamento.",
            "<b>Pintura PU acetinado:</b> Pulverize a tinta PU preto acetinado de alta resistência. Respeite as 48 horas de cura completa das resinas em estufa ou oficina seca.",
            "<b>Fiação dos bornes de contato:</b> Instale os dois bornes traseiros individuais. Passe os cabos OFC de 2.5 mm² blindados e instale a manta de poliéster de 40 mm.",
            "<b>Instalação e parafusamento dos subwoofers:</b> Fixe os dois drivers de 10\" com parafusos M6 sextavados e buchas americanas em cruz aplicando torque de 2.5 Nm para evitar escape de ar.",
        ]
    else:
        steps = [
            "<b>Montagem estrutural externa:</b> Junte e cole base, topo, laterais e fundo usando cola PVA D3 estrutural.",
            "<b>Baffle frontal de chapa colada:</b> Monte o baffle duplo de 36 mm e faça a colagem frontal após cura seca.",
            "<b>Lixamento e primer:</b> Remova resíduos de colagem, lixe as juntas e aplique seladora protetora e primer PU de alta espessura.",
            "<b>Pintura final de acabamento:</b> Aplique spray de tinta PU preta acetinada em cabine de pintura limpa.",
            "<b>Bornes e isolamento térmico:</b> Instale os bornes bananeira e preencha internamente com poliéster de 40 mm de absorção acústica.",
            "<b>Usinagem e aperto dos drivers:</b> Fixe os alto-falantes utilizando parafusos sextavados de aço M6 com buchas americanas.",
        ]
        
    doc.numbered_list(steps)
    
    doc.heading("2. Checklist de Controle de Qualidade (QA/QC)", level=2)
    qc_items = []
    if is_sat:
        qc_items = [
            "Diferença dimensional externa máxima permitida: < 0.5 mm",
            "Diferença de massa seca entre o par de caixas: < 100 g",
            "Hermeticidade acústica excelente: retorno do cone em > 1.5 segundos",
            "Teste de polaridade individual dos bornes e tweeters",
            "Varredura tonal de áudio de 50 Hz a 20.000 Hz sem ruídos mecânicos ou vibrações",
        ]
    elif is_sub:
        qc_items = [
            "Volume simétrico das duas câmaras independentes: diferença de < 0.3 L",
            "Torque uniforme de 2.5 Nm aplicado em estrela/cruz nos parafusos de montagem",
            "Conexão individual com bornes separados para subwoofer esquerdo e direito",
            "Teste de fase acústica: movimento idêntico de compressão nos dois cones simultâneos",
            "Varredura senoidal de baixa frequência (30 Hz a 200 Hz) livre de sopro ou vazamentos",
        ]
    else:
        qc_items = [
            "Conformidade com a matriz mestra de dimensões (tolerância linear < 0.3 mm)",
            "Aperto de torque e ausência de curtos-circuitos elétricos",
            "Fase elétrica e acústica de drivers testada",
        ]
        
    doc.bullet_list(qc_items)
    
    return doc


def build_response_document(prefix: str, cab, spec, driver_key: str) -> Document:
    title = f"{prefix}-010 — Resposta em Frequência"
    doc = Document(title, f"Análise Acústica para {cab.name}", code=f"{prefix}-010")
    doc.heading(f"Módulo {prefix} — Análise de Resposta em Frequência (Código {prefix}-010)", level=1)
    
    ds = DRIVERS[driver_key]
    vol = net_driver_volume_liters(spec)
    ac_r = sealed_box(ds, vol)
    
    doc.heading("1. Parâmetros Acústicos de Alinhamento", level=2)
    doc.table(
        ["Atributo Acústico", "Fórmula Teórica", "Valor Sintonizado"],
        [
            ["Volume do Gabinete (Vb)", "Parâmetro Físico", f"{vol:.2f} L"],
            ["Frequência de Ressonância (Fc)", "Fs × sqrt(1 + Vas/Vb)", f"{ac_r.fc:.1f} Hz"],
            ["Fator de Qualidade do Sistema (Qtc)", "Qts × sqrt(1 + Vas/Vb)", f"{ac_r.qtc:.3f}"],
            ["Frequência Limiar de Graves (F3)", "Fonto de -3 dB", f"{ac_r.f3:.1f} Hz"],
            ["Alinhamento Teórico", "Curva de Rolloff", ac_r.alignment],
        ]
    )
    
    doc.heading("2. Tabela de Atenuação do Rolloff (dB vs Hz)", level=2)
    doc.paragraph("Abaixo consta a projeção teórica de decaimento em baixas frequências sintonizada para o volume do gabinete:")
    
    # Simple simulated response curve
    from acoustic.response import frequency_response
    curve = frequency_response(ac_r, f_start=15, f_end=400, points=12)
    
    curve_rows = []
    for f, db in curve:
        curve_rows.append([f"{f:.0f} Hz", f"{db:+.1f} dB"])
        
    doc.table(
        ["Frequência", "Atenuação Relativa"],
        curve_rows,
        col_aligns=["center", "right"],
        col_widths=[0.5, 0.5]
    )
    
    return doc


def build_report_document(prefix: str, cab, spec, driver_key: str) -> Document:
    title = f"{prefix}-011 — Relatório Técnico"
    doc = Document(title, f"Relatório de Engenharia para {cab.name}", code=f"{prefix}-011")
    doc.heading(f"Módulo {prefix} — Relatório de Engenharia e Simulação (Código {prefix}-011)", level=1)
    
    ds = DRIVERS[driver_key]
    vol = net_driver_volume_liters(spec)
    ac_r = sealed_box(ds, vol)
    sr = analyze_cabinet_structure(spec, prefix.lower())
    
    doc.heading("1. Diagnóstico do Comportamento Acústico", level=2)
    doc.paragraph(f"O gabinete projetado para o alto-falante <b>{ds.name}</b> foi simulado de forma a otimizar a resposta na faixa útil. O volume sintonizado de {vol:.1f} L resulta em um fator de qualidade (Qtc) de <b>{ac_r.qtc:.3f}</b>.")
    
    if ac_r.qtc > 1.1:
        f_low = int(ac_r.fc * 0.9)
        f_high = int(ac_r.fc * 1.4)
        doc.paragraph(f"<b>AVISO DE ENGENHARIA:</b> O Qtc sintonizado está elevado. Isto indica um gabinete muito pequeno, que causará um pico na faixa de {f_low}-{f_high} Hz, gerando graves do tipo 'boomy' e reduzindo a precisão dos transientes e a extensão dos graves profundos.")
    elif ac_r.qtc < 0.55:
        doc.paragraph("<b>AVISO DE ENGENHARIA:</b> O Qtc sintonizado está muito baixo (caixa overdamped). O sistema terá graves extremamente controlados e ótima resposta transiente, mas com menor nível de SPL máximo e extensão fraca sem equalização ativa.")
    else:
        doc.paragraph("<b>SINTONIA EXCELENTE:</b> O Qtc sintonizado encontra-se em faixa ideal (0.6 a 0.9), fornecendo o melhor balanço mecânico entre extensão de graves, resposta transiente dinâmica e sensibilidade física.")
        
    doc.heading("2. Análise Estrutural do Gabinete (Structural Advisor)", level=2)
    doc.paragraph(f"Índice Estrutural Geral do Gabinete: <b>{sr.structural_score}/100</b>")
    
    p_rows = []
    for p in sr.panels:
        p_rows.append([
            p.name,
            f"{p.free_span:.0f} mm",
            f"{p.stiffness_score * 100:.0f}%",
            p.resonance_mode,
            p.recommendation or "Nenhuma ação necessária",
        ])
        
    doc.table(
        ["Painel Analisado", "Vão Livre", "Índice Rigidez", "Ressonância", "Ação / Recomendação"],
        p_rows,
        col_widths=[0.25, 0.15, 0.15, 0.2, 0.25]
    )
    
    return doc


# ── Core Runner: Get and Generate All Documents ──────────────────────────────

def get_all_documents(profile: ProjectProfile) -> dict[str, Document]:
    """Builds and returns all A4 text documents based on the active profile."""
    docs = {}
    
    sat_spec = build_satellite_spec(profile)
    sub_spec = build_subwoofer_spec(profile)
    
    # Sat/Sub Cabinet entities
    sat_cab = SatelliteCabinet(spec=sat_spec)
    sub_cab = SubwooferCabinet(spec=sub_spec)
    
    # 1. Memorial Volume (MEM-001 to MEM-005)
    docs["MEM-001"] = build_mem001(profile, sat_spec, sub_spec)
    docs["MEM-002"] = build_mem002(profile, sat_spec)
    docs["MEM-003"] = build_mem003(profile)
    docs["MEM-004"] = build_mem004(profile)
    docs["MEM-005"] = build_mem005(profile)
    
    # 2. Geral Volume (GEN-001 to GEN-005)
    docs["GEN-001"] = build_gen001(profile, sat_spec, sub_spec)
    docs["GEN-002"] = build_gen002(profile, sat_spec)
    docs["GEN-003"] = build_gen003(profile, sat_spec, sub_spec)
    docs["GEN-004"] = build_gen004(profile)
    docs["GEN-005"] = build_gen005(profile)
    
    # 3. Cabinet Specific Documents (BOM, Manual, Response, Report)
    # Satélites
    docs["SAT-007"] = build_bom_document("SAT", sat_cab)
    docs["SAT-009"] = build_manual_document("SAT", sat_cab, sat_spec)
    docs["SAT-010"] = build_response_document("SAT", sat_cab, sat_spec, profile.satellite_driver)
    docs["SAT-011"] = build_report_document("SAT", sat_cab, sat_spec, profile.satellite_driver)
    
    # Subwoofer
    docs["SUB-007"] = build_bom_document("SUB", sub_cab)
    docs["SUB-009"] = build_manual_document("SUB", sub_cab, sub_spec)
    docs["SUB-010"] = build_response_document("SUB", sub_cab, sub_spec, profile.subwoofer_driver)
    docs["SUB-011"] = build_report_document("SUB", sub_cab, sub_spec, profile.subwoofer_driver)
    
    # Optional cabinets from topology (Center, Atmos)
    topo, resolved = resolve_topology(profile)
    has_center = any(p.cab_type == "center" for p in topo.positions)
    has_atmos = any(p.cab_type == "atmos" for p in topo.positions)
    
    if has_center:
        cen_spec = build_center_spec(profile)
        cen_cab = CenterCabinet(spec=cen_spec)
        docs["CEN-006"] = build_bom_document("CEN", cen_cab)
        docs["CEN-008"] = build_manual_document("CEN", cen_cab, cen_spec)
        docs["CEN-009"] = build_response_document("CEN", cen_cab, cen_spec, profile.center_driver)
        docs["CEN-010"] = build_report_document("CEN", cen_cab, cen_spec, profile.center_driver)
        
    if has_atmos:
        atm_spec = build_atmos_spec(profile)
        atm_cab = AtmosCabinet(spec=atm_spec)
        docs["ATM-006"] = build_bom_document("ATM", atm_cab)
        docs["ATM-008"] = build_manual_document("ATM", atm_cab, atm_spec)
        docs["ATM-010"] = build_response_document("ATM", atm_cab, atm_spec, profile.satellite_driver)
        docs["ATM-011"] = build_report_document("ATM", atm_cab, atm_spec, profile.satellite_driver)
        
    return docs


def build_consolidated_document(profile: ProjectProfile) -> Document:
    """Combines all A4 documents into a single consolidated, professionally structured Document with dividers."""
    docs = get_all_documents(profile)
    
    consolidated = Document(
        "Dossiê de Fabricação e Memorial Técnico",
        "Documentação de Engenharia Completa — Sistema Hi-Fi Aurora 2.1",
        author="AuroraCAD"
    )
    
    # 1. Front Cover Page
    consolidated.cover(
        "PROJETO AURORA 2.1 — DOSSIÊ DE ENGENHARIA",
        "Documentação Paramétrica de Fabricação e Memorial Técnico do Sistema",
        "AuroraCAD",
        date.today().strftime("%d/%m/%Y"),
        {
            "Perfil Ativo": profile.name,
            "Topologia": profile.topology,
            "Alinhamento": profile.goal.value if hasattr(profile.goal, "value") else str(profile.goal),
            "Pintura": profile.finish or "PU Preto Acetinado",
        }
    )
    
    # 2. Append all sections with pagebreaks
    volumes = [
        ("VOLUME I — ESPECIFICAÇÕES DE PROJETO (GERAL)", ["GEN-001", "GEN-002", "GEN-003", "GEN-004"]),
        ("VOLUME II — MÓDULO SATÉLITE S-165", ["SAT-007", "SAT-009", "SAT-010", "SAT-011"]),
        ("VOLUME III — MÓDULO SUBWOOFER DUAL 10\"", ["SUB-007", "SUB-009", "SUB-010", "SUB-011"]),
        ("VOLUME IV — MEMORIAL DESCRITIVO E AJUSTES", ["MEM-001", "MEM-002", "MEM-003", "MEM-004", "MEM-005"]),
    ]
    
    # Check topology additions
    topo, resolved = resolve_topology(profile)
    has_center = any(p.cab_type == "center" for p in topo.positions)
    has_atmos = any(p.cab_type == "atmos" for p in topo.positions)
    
    if has_center:
        volumes.insert(3, ("VOLUME III-B — MÓDULO CANAL CENTRAL C-100", ["CEN-006", "CEN-008", "CEN-009", "CEN-010"]))
    if has_atmos:
        volumes.insert(4, ("VOLUME III-C — MÓDULO ATMOS A-100", ["ATM-006", "ATM-008", "ATM-010", "ATM-011"]))
        
    for vol_title, codes in volumes:
        consolidated.heading(vol_title, level=1)
        consolidated.divider()
        
        for code in codes:
            if code not in docs:
                continue
            doc = docs[code]
            
            # Find the HeadingBlock level=1 in the subdocument and demote it to heading 2 for consolidated document
            for block in doc.blocks:
                if isinstance(block, CoverBlock):
                    continue # Skip sub-covers
                elif isinstance(block, HeadingBlock):
                    consolidated.blocks.append(HeadingBlock(block.text, level=block.level + 1))
                else:
                    consolidated.blocks.append(block)
                    
            consolidated.page_break()
            
    # 3. Glossary annex
    consolidated.heading("ANEXO — GLOSSÁRIO DE TERMOS TÉCNICOS", level=1)
    consolidated.divider()
    append_glossary_tables(consolidated)
            
    return consolidated


def export_document_all_formats(doc: Document, base_filepath_no_ext: str | Path, profile_name: str = "default", append_drawings: bool = True):
    """Exports a Document object into PDF, TXT, MD, RTF, and DOCX formats.

    When ``append_drawings`` is True, the technical drawing pranchas (A3, with
    title block) found in the output tree are appended to the PDF export, mirroring
    the behavior of the "Gerar Dossier PDF" button (report.dossier._append_drawing_pdfs).
    """
    base_filepath_no_ext = Path(base_filepath_no_ext)
    
    # 1. PDF
    render_pdf(doc, base_filepath_no_ext.with_suffix(".pdf"))
    if append_drawings:
        from report.dossier import _append_drawing_pdfs
        _append_drawing_pdfs(base_filepath_no_ext.with_suffix(".pdf"), profile_name)
    # 2. Plain Text
    render_txt(doc, base_filepath_no_ext.with_suffix(".txt"))
    # 3. Markdown
    render_md(doc, base_filepath_no_ext.with_suffix(".md"))
    # 4. Rich Text Format
    render_rtf(doc, base_filepath_no_ext.with_suffix(".rtf"))
    # 5. Word Document (DOCX)
    render_docx(doc, base_filepath_no_ext.with_suffix(".docx"))
