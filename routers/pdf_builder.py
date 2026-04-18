"""
PDF generation utilities using ReportLab.
Produces professional-grade French franchise study documents.
"""

import base64
import io
from datetime import datetime
from typing import Optional

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm, mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import KeepTogether

# ── Brand colours ─────────────────────────────────────────────────────────────
PRIMARY = colors.HexColor("#1a2e5a")      # dark navy
ACCENT = colors.HexColor("#e8a020")       # amber
LIGHT_BG = colors.HexColor("#f4f6fb")
GREY = colors.HexColor("#6b7280")
DARK_TEXT = colors.HexColor("#111827")
WHITE = colors.white

PAGE_W, PAGE_H = A4
MARGIN = 2 * cm


# ── Style helpers ─────────────────────────────────────────────────────────────
def _build_styles():
    base = getSampleStyleSheet()
    styles = {}

    styles["cover_title"] = ParagraphStyle(
        "cover_title",
        fontName="Helvetica-Bold",
        fontSize=26,
        textColor=WHITE,
        alignment=TA_CENTER,
        spaceAfter=8,
    )
    styles["cover_subtitle"] = ParagraphStyle(
        "cover_subtitle",
        fontName="Helvetica",
        fontSize=14,
        textColor=colors.HexColor("#d1daf0"),
        alignment=TA_CENTER,
        spaceAfter=4,
    )
    styles["cover_meta"] = ParagraphStyle(
        "cover_meta",
        fontName="Helvetica",
        fontSize=10,
        textColor=colors.HexColor("#a0aec0"),
        alignment=TA_CENTER,
    )
    styles["h1"] = ParagraphStyle(
        "h1",
        fontName="Helvetica-Bold",
        fontSize=16,
        textColor=PRIMARY,
        spaceBefore=18,
        spaceAfter=6,
        borderPad=4,
    )
    styles["h2"] = ParagraphStyle(
        "h2",
        fontName="Helvetica-Bold",
        fontSize=13,
        textColor=PRIMARY,
        spaceBefore=12,
        spaceAfter=4,
    )
    styles["h3"] = ParagraphStyle(
        "h3",
        fontName="Helvetica-Bold",
        fontSize=11,
        textColor=ACCENT,
        spaceBefore=8,
        spaceAfter=3,
    )
    styles["body"] = ParagraphStyle(
        "body",
        fontName="Helvetica",
        fontSize=10,
        textColor=DARK_TEXT,
        leading=15,
        alignment=TA_JUSTIFY,
        spaceAfter=6,
    )
    styles["bullet"] = ParagraphStyle(
        "bullet",
        fontName="Helvetica",
        fontSize=10,
        textColor=DARK_TEXT,
        leading=14,
        leftIndent=16,
        spaceAfter=3,
        bulletIndent=6,
    )
    styles["label"] = ParagraphStyle(
        "label",
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=GREY,
        spaceAfter=2,
    )
    styles["disclaimer"] = ParagraphStyle(
        "disclaimer",
        fontName="Helvetica-Oblique",
        fontSize=8,
        textColor=GREY,
        alignment=TA_JUSTIFY,
        leading=11,
        spaceAfter=4,
    )
    styles["footer_style"] = ParagraphStyle(
        "footer_style",
        fontName="Helvetica",
        fontSize=7,
        textColor=GREY,
        alignment=TA_CENTER,
    )
    return styles


STYLES = _build_styles()


def _header_footer(canvas, doc):
    """Draw running header and footer on every page except the cover."""
    canvas.saveState()
    page_num = doc.page

    if page_num > 1:
        # Header bar
        canvas.setFillColor(PRIMARY)
        canvas.rect(MARGIN, PAGE_H - 1.5 * cm, PAGE_W - 2 * MARGIN, 0.35 * cm, fill=1, stroke=0)
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7)
        canvas.drawString(MARGIN, PAGE_H - 1.1 * cm, doc.title or "FranchisIA Geo")
        canvas.drawRightString(PAGE_W - MARGIN, PAGE_H - 1.1 * cm,
                               datetime.now().strftime("%d/%m/%Y"))

        # Footer
        canvas.setFillColor(GREY)
        canvas.setFont("Helvetica", 7)
        canvas.drawCentredString(PAGE_W / 2, 1 * cm, f"Page {page_num}")
        canvas.setFillColor(ACCENT)
        canvas.rect(MARGIN, 0.7 * cm, PAGE_W - 2 * MARGIN, 0.15 * cm, fill=1, stroke=0)

    canvas.restoreState()


def _cover_page(story, doc_type: str, title: str, subtitle: str, meta_lines: list[str]):
    """Full-bleed navy cover page."""
    from reportlab.platypus.flowables import Flowable

    class CoverBackground(Flowable):
        def draw(self):
            c = self.canv
            # Navy background
            c.setFillColor(PRIMARY)
            c.rect(-MARGIN, -MARGIN, PAGE_W, PAGE_H + MARGIN, fill=1, stroke=0)
            # Amber accent strip
            c.setFillColor(ACCENT)
            c.rect(-MARGIN, PAGE_H * 0.52, PAGE_W, 0.6 * cm, fill=1, stroke=0)
            # Subtle grid lines
            c.setStrokeColor(colors.HexColor("#1e3a6e"))
            c.setLineWidth(0.3)
            for x in range(0, int(PAGE_W) + 50, 50):
                c.line(x - MARGIN, -MARGIN, x - MARGIN, PAGE_H)
            for y in range(0, int(PAGE_H) + 50, 50):
                c.line(-MARGIN, y - MARGIN, PAGE_W, y - MARGIN)

        def wrap(self, *args):
            return (0, 0)

    story.append(CoverBackground())
    story.append(Spacer(1, PAGE_H * 0.25))

    badge = ParagraphStyle(
        "badge",
        fontName="Helvetica-Bold",
        fontSize=9,
        textColor=ACCENT,
        alignment=TA_CENTER,
        spaceAfter=12,
    )
    story.append(Paragraph(f"● {doc_type.upper()} ●", badge))
    story.append(Paragraph(title, STYLES["cover_title"]))
    story.append(Spacer(1, 0.3 * cm))
    story.append(Paragraph(subtitle, STYLES["cover_subtitle"]))
    story.append(Spacer(1, 1 * cm))

    for line in meta_lines:
        story.append(Paragraph(line, STYLES["cover_meta"]))

    story.append(Spacer(1, 1 * cm))
    story.append(
        Paragraph(
            "Généré par FranchisIA Geo · Confidentiel",
            STYLES["cover_meta"],
        )
    )
    story.append(PageBreak())


def _section(story, title: str, level: int = 1):
    style = STYLES[f"h{level}"]
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph(title, style))
    if level == 1:
        story.append(HRFlowable(width="100%", thickness=1.5, color=ACCENT, spaceAfter=6))


def _para(story, text: str):
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            story.append(Spacer(1, 0.2 * cm))
        elif line.startswith("- ") or line.startswith("• "):
            story.append(Paragraph(f"• {line[2:]}", STYLES["bullet"]))
        else:
            story.append(Paragraph(line, STYLES["body"]))


def _kv_table(story, rows: list[tuple[str, str]]):
    """Two-column label/value table."""
    table_data = [[Paragraph(k, STYLES["label"]), Paragraph(v, STYLES["body"])] for k, v in rows]
    t = Table(table_data, colWidths=[5 * cm, 11 * cm])
    t.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
            ("ROWBACKGROUNDS", (1, 0), (1, -1), [WHITE, LIGHT_BG]),
            ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f0")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(t)
    story.append(Spacer(1, 0.4 * cm))


def _score_badge(story, score: int, label: str = "Score de viabilité"):
    color = (
        colors.HexColor("#15803d") if score >= 75
        else colors.HexColor("#b45309") if score >= 50
        else colors.HexColor("#b91c1c")
    )
    badge_style = ParagraphStyle(
        "score_badge",
        fontName="Helvetica-Bold",
        fontSize=28,
        textColor=color,
        alignment=TA_CENTER,
    )
    label_style = ParagraphStyle(
        "score_label",
        fontName="Helvetica",
        fontSize=10,
        textColor=GREY,
        alignment=TA_CENTER,
        spaceAfter=8,
    )
    story.append(Paragraph(f"{score}/100", badge_style))
    story.append(Paragraph(label, label_style))


def _disclaimer(story):
    story.append(PageBreak())
    _section(story, "Mentions légales et avertissements")
    story.append(
        Paragraph(
            "Ce document a été généré automatiquement par FranchisIA Geo à titre informatif et "
            "ne constitue en aucun cas une garantie de résultats, de rentabilité ou de succès "
            "commercial. Les informations présentées sont basées sur des données statistiques et "
            "des analyses de marché disponibles à la date de génération. Tout investissement "
            "comporte des risques. Le franchisé potentiel est invité à consulter un conseiller "
            "juridique et financier indépendant avant toute décision d'engagement.",
            STYLES["disclaimer"],
        )
    )
    story.append(
        Paragraph(
            "Conformément à la loi Doubin (loi n° 89-1008 du 31 décembre 1989) et à l'article "
            "L330-3 du Code de commerce, ce document d'information précontractuelle doit être "
            "remis au moins 20 jours avant la signature du contrat de franchise. Les données "
            "démographiques sont issues de sources publiques (INSEE, IGN) et peuvent ne pas "
            "refléter les évolutions les plus récentes du marché.",
            STYLES["disclaimer"],
        )
    )


def build_pdf(story_content_fn, doc_title: str) -> str:
    """
    Build a PDF from a story-building function, return base64-encoded string.

    story_content_fn(story, styles) — function that appends flowables to `story`.
    """
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=2.5 * cm,
        bottomMargin=2 * cm,
        title=doc_title,
    )
    doc.title = doc_title

    story: list = []
    story_content_fn(story)

    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    pdf_bytes = buf.getvalue()
    return base64.b64encode(pdf_bytes).decode("utf-8")