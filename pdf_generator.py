"""
Geração de PDF executivo de processos SEI — SEG/TJDFT
Utiliza reportlab conforme especificações técnicas definidas.
"""

import io
import re
from datetime import date

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

# ── Cores institucionais ──────────────────────────────────────────────────────
DARK_BLUE = colors.HexColor("#003366")
LIGHT_GRAY = colors.HexColor("#DDDDDD")

# ── Padrões de extração ───────────────────────────────────────────────────────
_DIVIDER = r"[━═─]+"
_META_FIELDS = {
    "process": r"Processo SEI:\s*(.+)",
    "subject": r"Assunto:\s*(.+)",
    "unit": r"Unidade atual:\s*(.+)",
    "status": r"Situa[çc][ãa]o:\s*(.+)",
}


def _extract(pattern: str, text: str, fallback: str = "") -> str:
    m = re.search(pattern, text, re.IGNORECASE)
    return m.group(1).strip() if m else fallback


def _extract_section(number: int, text: str) -> str:
    """Extrai o conteúdo de uma seção numerada do resumo."""
    pattern = (
        rf"{number}\.\s*[A-ZÁÉÍÓÚÂÊÎÔÛÃÕÀÜÇ\s]+\n"
        rf"{_DIVIDER}\n"
        rf"(.*?)"
        rf"(?:\n{_DIVIDER}|\n{number + 1}\.|\Z)"
    )
    m = re.search(pattern, text, re.DOTALL)
    return m.group(1).strip() if m else ""


def _parse_flow_steps(flow_text: str) -> list[dict]:
    """Extrai etapas individuais do fluxo de tramitação."""
    steps = []
    # Cada etapa: "Etapa N — ..." seguida de "→ ..."
    pattern = re.compile(
        r"(Etapa\s+\d+\s*[—–-][^\n]+)\n→\s*(.+?)(?=\nEtapa|\Z)",
        re.DOTALL,
    )
    for m in pattern.finditer(flow_text):
        steps.append({
            "header": m.group(1).strip(),
            "description": re.sub(r"\s+", " ", m.group(2)).strip(),
        })
    return steps


def parse_analysis(text: str) -> dict:
    """
    Converte o texto de análise produzido pelo assistente em um dicionário
    estruturado para alimentar a geração do PDF.
    """
    data: dict = {}

    # Metadados do cabeçalho
    for key, pattern in _META_FIELDS.items():
        data[key] = _extract(pattern, text, f"[{key.upper()}]")

    # Seção 1 — Objeto
    data["object"] = _extract_section(1, text)

    # Seção 2 — Fluxo de tramitação
    flow_raw = _extract_section(2, text)
    data["flow_text"] = flow_raw
    data["flow_steps"] = _parse_flow_steps(flow_raw)

    # Seção 4 — Situação atual e próximos passos
    data["current"] = _extract_section(4, text)

    return data


# ── Estilos ───────────────────────────────────────────────────────────────────

def _build_styles():
    base = getSampleStyleSheet()

    institution = ParagraphStyle(
        "Institution",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        alignment=TA_CENTER,
        textColor=colors.white,
        leading=14,
        spaceAfter=2,
    )
    title = ParagraphStyle(
        "Title",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=13,
        alignment=TA_CENTER,
        textColor=colors.white,
        leading=17,
        spaceBefore=4,
        spaceAfter=4,
    )
    section = ParagraphStyle(
        "Section",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        alignment=TA_LEFT,
        textColor=DARK_BLUE,
        spaceBefore=8,
        spaceAfter=4,
        leading=14,
    )
    meta = ParagraphStyle(
        "Meta",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        alignment=TA_LEFT,
        leading=13,
        spaceAfter=2,
    )
    body = ParagraphStyle(
        "Body",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        alignment=TA_JUSTIFY,
        leading=13,
        spaceAfter=6,
    )
    step_header = ParagraphStyle(
        "StepHeader",
        parent=base["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        alignment=TA_LEFT,
        textColor=DARK_BLUE,
        leading=13,
        spaceBefore=6,
    )
    step_body = ParagraphStyle(
        "StepBody",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9,
        alignment=TA_JUSTIFY,
        leading=13,
        leftIndent=16,
        spaceAfter=4,
    )
    footer = ParagraphStyle(
        "Footer",
        parent=base["Normal"],
        fontName="Helvetica-Oblique",
        fontSize=7,
        alignment=TA_CENTER,
        textColor=colors.gray,
    )
    return {
        "institution": institution,
        "title": title,
        "section": section,
        "meta": meta,
        "body": body,
        "step_header": step_header,
        "step_body": step_body,
        "footer": footer,
    }


# ── Construção do PDF ─────────────────────────────────────────────────────────

def generate_executive_pdf(parsed_data: dict) -> bytes:
    """
    Gera o PDF do resumo executivo e retorna os bytes do arquivo.

    Args:
        parsed_data: dicionário retornado por parse_analysis()

    Returns:
        bytes do PDF pronto para download.
    """
    buffer = io.BytesIO()
    margin = 2.5 * cm

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=margin,
        leftMargin=margin,
        topMargin=margin,
        bottomMargin=margin,
        title="Resumo Executivo de Processo SEI",
        author="SEG/TJDFT",
    )

    s = _build_styles()
    today_str = date.today().strftime("%d/%m/%Y")
    elements = []

    # ── Cabeçalho institucional (fundo azul escuro) ───────────────────────────
    header_rows = [
        [Paragraph("TRIBUNAL DE JUSTIÇA DO DISTRITO FEDERAL E DOS TERRITÓRIOS", s["institution"])],
        [Paragraph("Secretaria-Geral — SEG", s["institution"])],
        [Paragraph("RESUMO EXECUTIVO DE PROCESSO", s["title"])],
    ]
    header_table = Table(header_rows, colWidths=[doc.width])
    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), DARK_BLUE),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 12),
        ("RIGHTPADDING", (0, 0), (-1, -1), 12),
    ]))
    elements.append(header_table)
    elements.append(Spacer(1, 0.25 * cm))

    # ── Linha divisória principal ─────────────────────────────────────────────
    elements.append(HRFlowable(
        width="100%", thickness=2, color=DARK_BLUE,
        spaceBefore=2, spaceAfter=8,
    ))

    # ── Metadados ─────────────────────────────────────────────────────────────
    process = parsed_data.get("process", "[NÚMERO SEI]")
    subject = parsed_data.get("subject", "[ASSUNTO]")
    unit = parsed_data.get("unit", "[UNIDADE]")
    status = parsed_data.get("status", "[SITUAÇÃO]")

    meta_rows = [
        [Paragraph("<b>Processo SEI:</b>", s["meta"]), Paragraph(process, s["meta"])],
        [Paragraph("<b>Assunto:</b>", s["meta"]),       Paragraph(subject, s["meta"])],
        [Paragraph("<b>Unidade atual:</b>", s["meta"]), Paragraph(unit, s["meta"])],
        [Paragraph("<b>Situação:</b>", s["meta"]),      Paragraph(status, s["meta"])],
        [Paragraph("<b>Data do resumo:</b>", s["meta"]), Paragraph(today_str, s["meta"])],
    ]
    meta_table = Table(meta_rows, colWidths=[3.8 * cm, doc.width - 3.8 * cm])
    meta_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
    ]))
    elements.append(meta_table)
    elements.append(HRFlowable(
        width="100%", thickness=2, color=DARK_BLUE,
        spaceBefore=8, spaceAfter=6,
    ))

    # ── Seção: Objeto ─────────────────────────────────────────────────────────
    elements.append(Paragraph("OBJETO", s["section"]))
    object_text = parsed_data.get("object", "")
    if object_text:
        # Limitar a aproximadamente 5 linhas (compactar parágrafos múltiplos)
        compact = re.sub(r"\n+", " ", object_text).strip()
        elements.append(Paragraph(compact, s["body"]))

    # ── Seção: Fluxo resumido ─────────────────────────────────────────────────
    elements.append(HRFlowable(
        width="100%", thickness=1, color=LIGHT_GRAY,
        spaceBefore=6, spaceAfter=4,
    ))
    elements.append(Paragraph("FLUXO RESUMIDO", s["section"]))

    flow_steps = parsed_data.get("flow_steps", [])
    if flow_steps:
        for step in flow_steps:
            elements.append(Paragraph(step["header"], s["step_header"]))
            elements.append(Paragraph(f"→ {step['description']}", s["step_body"]))
    else:
        # Fallback: exibir o texto bruto do fluxo
        flow_raw = parsed_data.get("flow_text", "")
        if flow_raw:
            compact = re.sub(r"\n+", "<br/>", flow_raw.strip())
            elements.append(Paragraph(compact, s["body"]))

    # ── Seção: Situação atual ─────────────────────────────────────────────────
    elements.append(HRFlowable(
        width="100%", thickness=1, color=LIGHT_GRAY,
        spaceBefore=6, spaceAfter=4,
    ))
    elements.append(Paragraph("SITUAÇÃO ATUAL", s["section"]))
    current_text = parsed_data.get("current", "")
    if current_text:
        compact = re.sub(r"\n+", " ", current_text).strip()
        elements.append(Paragraph(compact, s["body"]))

    # ── Rodapé ────────────────────────────────────────────────────────────────
    elements.append(Spacer(1, 0.5 * cm))
    elements.append(HRFlowable(
        width="100%", thickness=1, color=LIGHT_GRAY,
        spaceAfter=6,
    ))
    elements.append(Paragraph(
        f"Documento gerado automaticamente pela SEG/TJDFT — {today_str}",
        s["footer"],
    ))

    doc.build(elements)
    buffer.seek(0)
    return buffer.getvalue()


def make_filename(process: str) -> str:
    """Gera o nome do arquivo conforme padrão: resumo_sei_NUMERO_AAAAMMDD.pdf"""
    today = date.today().strftime("%Y%m%d")
    safe = re.sub(r"[^\w]", "_", process.strip())
    safe = re.sub(r"_+", "_", safe).strip("_")
    return f"resumo_sei_{safe}_{today}.pdf"
