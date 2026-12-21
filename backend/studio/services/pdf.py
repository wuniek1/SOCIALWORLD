"""Raport z Analizy jako PDF: czytelny, w kolorach marki, z polskimi znakami."""

from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from studio.models import Brand
from studio.services.analysis_report import ReportContent

FONTS = Path(__file__).resolve().parent.parent / "assets" / "fonts"
INK = colors.HexColor("#1d2733")
MUTED = colors.HexColor("#4a5866")
LINE = colors.HexColor("#dcd9d0")


def _register_fonts() -> None:
    if "DMSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DMSans", FONTS / "DMSans-Regular.ttf"))
        pdfmetrics.registerFont(TTFont("DMSans-Bold", FONTS / "DMSans-Bold.ttf"))


def _styles(accent: colors.Color) -> dict[str, ParagraphStyle]:
    base = ParagraphStyle("body", fontName="DMSans", fontSize=10.5, leading=15, textColor=INK, alignment=TA_LEFT)
    return {
        "body": base,
        "muted": ParagraphStyle("muted", parent=base, fontSize=9, leading=13, textColor=MUTED),
        "kicker": ParagraphStyle("kicker", parent=base, fontName="DMSans-Bold", fontSize=9, textColor=accent),
        "title": ParagraphStyle("title", parent=base, fontName="DMSans-Bold", fontSize=24, leading=29, spaceAfter=4),
        "h2": ParagraphStyle("h2", parent=base, fontName="DMSans-Bold", fontSize=14, leading=18, textColor=accent,
                             spaceBefore=14, spaceAfter=6, keepWithNext=1),
        "h3": ParagraphStyle("h3", parent=base, fontName="DMSans-Bold", fontSize=11, leading=15, spaceAfter=2,
                             keepWithNext=1),
        "cell": ParagraphStyle("cell", parent=base, fontSize=9, leading=12),
        "head": ParagraphStyle("head", parent=base, fontName="DMSans-Bold", fontSize=9, leading=12, textColor=MUTED),
    }


def _text(value) -> str:
    return escape(str(value))


def _number(value) -> str:
    return f"{value:,}".replace(",", " ") if isinstance(value, int) else "—"


def _table(rows: list[list], styles: dict, widths: list[float]) -> Table:
    data = [[Paragraph(_text(cell), styles["head" if i == 0 else "cell"]) for cell in row] for i, row in enumerate(rows)]
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return table


def _highlight(label: str, text: str, s: dict, color: colors.Color, width: float) -> Table:
    """Wyróżniona ramka z etykietą, np. „Trend dnia” albo „Przypomnienie”."""
    box = Table([[Paragraph(_text(label.upper()), ParagraphStyle("label", parent=s["kicker"], textColor=color))],
                 [Paragraph(_text(text), s["body"])]], colWidths=[width])
    box.setStyle(TableStyle([
        ("LINEBEFORE", (0, 0), (0, -1), 3, color),
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f6f5f1")),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return box


def _logo(path: Path, height: float = 16 * mm, max_width: float = 70 * mm) -> Image:
    with PILImage.open(path) as picture:
        ratio = picture.width / picture.height
    width = min(height * ratio, max_width)
    return Image(str(path), width=width, height=width / ratio, hAlign="LEFT")


def render(path: Path, brand: Brand, content: ReportContent, data: dict, created: datetime,
           logo: Path | None = None) -> None:
    _register_fonts()
    accent = colors.HexColor(brand.colors.get("primary", "#0f5f57"))
    s = _styles(accent)
    width = A4[0] - 36 * mm
    story = [_logo(logo), Spacer(1, 6)] if logo else []
    story += [
        Paragraph(_text(f"RAPORT Z ANALIZY · {created:%d.%m.%Y}"), s["kicker"]),
        Paragraph(_text(brand.name), s["title"]),
        Paragraph(_text(brand.niche), s["muted"]),
        Spacer(1, 10),
        Paragraph("Podsumowanie", s["h2"]),
        Paragraph(_text(content.summary), s["body"]),
        Spacer(1, 8),
        _highlight("Trend dnia", content.trend_of_day, s, accent, width),
        Paragraph("Tematy i wydarzenia", s["h2"]),
    ]
    link_color = f"#{accent.hexval()[2:]}"
    for number, topic in enumerate(content.topics, 1):
        source = (f'<link href="{_text(topic.url)}" color="{link_color}">{_text(topic.source)}</link>'
                  f" · {_text(topic.date)} · Zasięg: {_text(topic.reach)}")
        story.append(KeepTogether([
            Paragraph(_text(f"{number}. {topic.title}"), s["h3"]),
            Paragraph(_text(topic.facts), s["body"]),
            Paragraph(source, s["muted"]),
            Paragraph(f"<b>Pomysł:</b> {_text(topic.idea)}", s["body"]),
            Spacer(1, 8),
        ]))

    story.append(Paragraph("Najważniejsze wnioski", s["h2"]))
    for number, finding in enumerate(content.findings, 1):
        story.append(KeepTogether([Paragraph(_text(f"{number}. {finding.title}"), s["h3"]),
                                   Paragraph(_text(finding.detail), s["body"]), Spacer(1, 6)]))

    story.append(Paragraph("Analiza trendów", s["h2"]))
    for trend in content.trends:
        block = [
            Paragraph(_text(trend.name), s["h3"]),
            Paragraph(_text(f"Kierunek: {trend.momentum} · dopasowanie do marki: {trend.fit}/100"), s["kicker"]),
            Paragraph(_text(trend.description), s["body"]),
        ]
        block += [Paragraph(_text(f"• {item}"), s["muted"]) for item in trend.evidence]
        block += [Paragraph(f'<link href="{_text(link)}" color="{link_color}">{_text(link)}</link>', s["muted"])
                  for link in trend.links]
        block += [Paragraph(_text(f"Jak wykorzystać: {trend.how_to_use}"), s["body"]), Spacer(1, 8)]
        story.append(KeepTogether(block))

    competitors = data["konkurencja"]
    if competitors:
        story.append(Paragraph("Konkurencja w liczbach", s["h2"]))
        rows = [["Konto", "Serwis", "Obserwujący", "Wyświetlenia", "Materiały"]]
        rows += [[c.get("nazwa", ""), c.get("serwis", ""), _number(c.get("obserwujący")),
                  _number(c.get("wyświetlenia łącznie")), _number(c.get("liczba materiałów"))] for c in competitors]
        story.append(_table(rows, s, [width * 0.34, width * 0.16, width * 0.18, width * 0.18, width * 0.14]))
        story.append(Paragraph("Liczby z YouTube Data API i Apify w chwili ostatniego odświeżenia. "
                               "Kreska oznacza brak danych w tym serwisie.", s["muted"]))

    if content.competitors:
        story.append(Paragraph("Czego uczyć się od konkurencji", s["h2"]))
        rows = [["Konto", "Co robi dobrze", "Czego się nauczyć"]]
        rows += [[f"{c.name} ({c.platform})", c.strength, c.lesson] for c in content.competitors]
        story.append(_table(rows, s, [width * 0.24, width * 0.38, width * 0.38]))

    if content.gaps:
        story.append(Paragraph("Luki, których konkurencja nie wykorzystuje", s["h2"]))
        story += [Paragraph(_text(f"• {gap}"), s["body"]) for gap in content.gaps]

    if content.formats:
        story.append(Paragraph("Formaty, które działają", s["h2"]))
        rows = [["Format", "Dlaczego"]] + [[f.format, f.why] for f in content.formats]
        story.append(_table(rows, s, [width * 0.28, width * 0.72]))

    story.append(Paragraph("Pomysły na treści", s["h2"]))
    rows = [["Temat", "Hak", "Format", "Serwis"]] + [[i.title, i.hook, i.format, i.platform] for i in content.ideas]
    story.append(_table(rows, s, [width * 0.28, width * 0.40, width * 0.16, width * 0.16]))

    story.append(Paragraph("Następne kroki", s["h2"]))
    story += [Paragraph(_text(f"{n}. {step}"), s["body"]) for n, step in enumerate(content.next_steps, 1)]

    if content.reminders:
        story.append(Spacer(1, 10))
        story.append(_highlight("Przypomnienie", " ".join(content.reminders), s, colors.HexColor("#7a4f00"), width))

    def footer(canvas, document):
        canvas.saveState()
        canvas.setFont("DMSans", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 10 * mm, f"AI Brand Studio · {brand.name} · wnioski: Łowca trendów (Claude)")
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"Strona {document.page}")
        canvas.restoreState()

    path.parent.mkdir(parents=True, exist_ok=True)
    document = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                                 topMargin=18 * mm, bottomMargin=18 * mm, title=f"Raport z analizy · {brand.name}",
                                 author="AI Brand Studio")
    document.build(story, onFirstPage=footer, onLaterPages=footer)
