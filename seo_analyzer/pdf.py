"""PDF report generation with Reportlab.

Extracted from the Flask monolith (app.py). Keeps the second, active
definition of ``build_pdf_reportlab`` (the first one was shadowed by it and
is now removed).
"""

from __future__ import annotations

import base64
import io
from urllib.parse import urlparse

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas as pdfcanvas
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


def _clean(text: str) -> str:
    """Reemplaza emojis/iconos por texto legible en PDF."""
    replacements = [
        ('✅', '[OK]'), ('⚠️', '[!]'), ('❌', '[X]'), ('ℹ️', '[i]'),
        ('🔍', ''), ('📝', ''), ('📄', ''), ('🏗', ''), ('🖼', ''),
        ('🔗', ''), ('🔧', ''), ('⚡', ''), ('📱', ''), ('→', '->'), ('—', '-'),
    ]
    for emoji, txt in replacements:
        text = text.replace(emoji, txt)
    return text.strip()


def _issue_style(kind: str) -> ParagraphStyle:
    base = dict(fontName='Helvetica', fontSize=8, leading=12, spaceAfter=2)
    if kind == 'ok':
        return ParagraphStyle('ok', textColor=colors.HexColor('#065F46'), **base)
    if kind == 'warn':
        return ParagraphStyle('warn', textColor=colors.HexColor('#92400E'), **base)
    if kind == 'err':
        return ParagraphStyle('err', textColor=colors.HexColor('#991B1B'), **base)
    return ParagraphStyle('info', textColor=colors.HexColor('#64748B'), **base)


def _issue_para(text: str) -> Paragraph:
    t = _clean(text)
    if '[OK]' in t:
        return Paragraph(t, _issue_style('ok'))
    if '[!]' in t:
        return Paragraph(t, _issue_style('warn'))
    if '[X]' in t:
        return Paragraph(t, _issue_style('err'))
    return Paragraph(t, _issue_style('info'))


def build_pdf_reportlab(d: dict) -> bytes:
    """Construye el PDF del informe SEO y devuelve los bytes."""
    PAGE_W, PAGE_H = A4

    GREEN = colors.HexColor('#00C48C')
    GREEN_D = colors.HexColor('#009970')
    RED = colors.HexColor('#EF4444')
    YELLOW = colors.HexColor('#F59E0B')
    BLUE = colors.HexColor('#3B82F6')
    DARK = colors.HexColor('#0F172A')
    DARK2 = colors.HexColor('#1E293B')
    DARK3 = colors.HexColor('#334155')
    GRAY = colors.HexColor('#64748B')
    LGRAY = colors.HexColor('#94A3B8')
    LIGHT = colors.HexColor('#F1F5F9')
    LIGHT2 = colors.HexColor('#F8FAFC')
    WHITE = colors.white
    BORDER = colors.HexColor('#E2E8F0')

    GREEN_BG = colors.HexColor('#ECFDF5')
    GREEN_TXT = colors.HexColor('#065F46')
    RED_BG = colors.HexColor('#FEF2F2')
    RED_TXT = colors.HexColor('#991B1B')
    YEL_BG = colors.HexColor('#FFFBEB')
    YEL_TXT = colors.HexColor('#92400E')
    BLU_BG = colors.HexColor('#EFF6FF')
    BLU_TXT = colors.HexColor('#1E40AF')

    score = d.get('score', 0)
    score_color = GREEN if score >= 80 else YELLOW if score >= 60 else RED
    score_bg = GREEN_BG if score >= 80 else YEL_BG if score >= 60 else RED_BG
    score_txt = GREEN_TXT if score >= 80 else YEL_TXT if score >= 60 else RED_TXT
    score_label = 'Buen SEO' if score >= 80 else 'SEO mejorable' if score >= 60 else 'SEO deficiente'
    now = d.get('now') or __import__('datetime').datetime.now().strftime("%d/%m/%Y  %H:%M")
    domain = urlparse(d.get('url', '')).netloc

    def S(name, **kw):
        return ParagraphStyle(name, **kw)

    s_cover_h = S('ch', fontName='Helvetica-Bold', fontSize=28, textColor=WHITE, leading=32, spaceAfter=6)
    s_cover_sub = S('cs', fontName='Helvetica', fontSize=10, textColor=LGRAY, leading=14)
    s_cover_url = S('cu', fontName='Courier-Bold', fontSize=9, textColor=GREEN, spaceAfter=2)
    s_section = S('sec', fontName='Helvetica-Bold', fontSize=13, textColor=WHITE, leading=16)
    s_h2 = S('h2', fontName='Helvetica-Bold', fontSize=10, textColor=DARK, spaceBefore=6, spaceAfter=3)
    s_body = S('bd', fontName='Helvetica', fontSize=8, textColor=DARK3, leading=12, spaceAfter=2)
    s_mono = S('mn', fontName='Courier', fontSize=8, textColor=DARK2, backColor=LIGHT, leading=12, spaceAfter=4, leftIndent=8)
    s_ok = S('ok', fontName='Helvetica', fontSize=8, textColor=GREEN_TXT, leading=12, spaceAfter=2)
    s_warn = S('wn', fontName='Helvetica', fontSize=8, textColor=YEL_TXT, leading=12, spaceAfter=2)
    s_err = S('er', fontName='Helvetica', fontSize=8, textColor=RED_TXT, leading=12, spaceAfter=2)
    s_info = S('inf', fontName='Helvetica', fontSize=8, textColor=GRAY, leading=12, spaceAfter=2)
    s_label = S('lb', fontName='Helvetica-Bold', fontSize=7, textColor=GRAY, spaceAfter=1, leading=10)
    s_bignum = S('bn', fontName='Helvetica-Bold', fontSize=20, textColor=DARK, leading=22)
    s_footer = S('ft', fontName='Helvetica', fontSize=7, textColor=LGRAY, alignment=TA_CENTER)
    s_tag = S('tg', fontName='Helvetica-Bold', fontSize=7, textColor=WHITE, alignment=TA_CENTER)
    s_exec_title = S('et', fontName='Helvetica-Bold', fontSize=9, textColor=DARK, spaceAfter=5, spaceBefore=4)

    def tag_cell(text, bg, fg):
        return Table([[Paragraph(text, S('tgi', fontName='Helvetica-Bold', fontSize=7, textColor=fg, alignment=TA_CENTER))]],
                     colWidths=[2.2 * cm]).__class__

    def section_header(title, color=GREEN):
        d2 = Table([[Paragraph(title, s_section)]], colWidths=[17 * cm])
        d2.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), color),
            ('PADDING', (0, 0), (-1, -1), 10),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 8),
        ]))
        return d2

    def mini_bar(pct, color, width=16 * cm):
        filled = max(0.5, min(pct / 100, 1)) * width
        empty = width - filled
        bar = Table([['', '']], colWidths=[filled, max(empty, 0.1)])
        bar.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), color),
            ('BACKGROUND', (1, 0), (1, 0), BORDER),
            ('ROWHEIGHT', (0, 0), (-1, -1), 7),
            ('PADDING', (0, 0), (-1, -1), 0),
        ]))
        return bar

    def area_row(label, pct):
        c = GREEN if pct >= 75 else YELLOW if pct >= 50 else RED
        bg = GREEN_BG if pct >= 75 else YEL_BG if pct >= 50 else RED_BG
        txt_c = GREEN_TXT if pct >= 75 else YEL_TXT if pct >= 50 else RED_TXT
        bar_w = 10 * cm
        filled = max(0.5, min(pct / 100, 1)) * bar_w
        empty = bar_w - filled
        bar = Table([['', '']], colWidths=[filled, max(empty, 0.1)])
        bar.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (0, 0), c),
            ('BACKGROUND', (1, 0), (1, 0), BORDER),
            ('ROWHEIGHT', (0, 0), (-1, -1), 8),
            ('PADDING', (0, 0), (-1, -1), 0),
        ]))
        pct_p = Paragraph(f'{pct}%', S('pp', fontName='Helvetica-Bold', fontSize=8, textColor=txt_c))
        lbl_p = Paragraph(label, S('lp', fontName='Helvetica', fontSize=8, textColor=DARK3))
        row = Table([[lbl_p, bar, pct_p]], colWidths=[4.5 * cm, bar_w, 1.5 * cm])
        row.setStyle(TableStyle([
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('PADDING', (0, 0), (-1, -1), 0),
            ('RIGHTPADDING', (0, 0), (0, 0), 8),
            ('LEFTPADDING', (2, 0), (2, 0), 8),
            ('BACKGROUND', (0, 0), (-1, -1), bg),
            ('TOPPADDING', (0, 0), (-1, -1), 5),
            ('BOTTOMPADDING', (0, 0), (-1, -1), 5),
            ('LEFTPADDING', (0, 0), (0, 0), 8),
        ]))
        return row

    def stat_box(num, label, color=DARK):
        t = Table([
            [Paragraph(str(num), S('sn', fontName='Helvetica-Bold', fontSize=20, textColor=color, alignment=TA_CENTER))],
            [Paragraph(label, S('sl', fontName='Helvetica', fontSize=7, textColor=GRAY, alignment=TA_CENTER))]
        ], colWidths=[3 * cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), LIGHT2),
            ('BOX', (0, 0), (-1, -1), 0.5, BORDER),
            ('PADDING', (0, 0), (-1, -1), 6),
            ('TOPPADDING', (0, 0), (-1, 0), 10),
        ]))
        return t

    class FooterCanvas(pdfcanvas.Canvas):
        def __init__(self, *args, **kwargs):
            pdfcanvas.Canvas.__init__(self, *args, **kwargs)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for i, state in enumerate(self._saved):
                self.__dict__.update(state)
                if i > 0:
                    self.setFont('Helvetica', 7)
                    self.setFillColor(LGRAY)
                    self.drawString(2 * cm, 1.2 * cm, 'Auditly · Alberto Labarta Holgado · github.com/Albertini97')
                    self.drawRightString(PAGE_W - 2 * cm, 1.2 * cm, f'Pagina {i} de {total - 1}')
                    self.setStrokeColor(BORDER)
                    self.setLineWidth(0.5)
                    self.line(2 * cm, 1.5 * cm, PAGE_W - 2 * cm, 1.5 * cm)
                pdfcanvas.Canvas.showPage(self)
            pdfcanvas.Canvas.save(self)

    doc = SimpleDocTemplate(
        io.BytesIO(), pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=0, bottomMargin=2.5 * cm,
        title=f'SEO Report - {domain}',
        author='Alberto Labarta Holgado',
    )

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
        leftMargin=2 * cm, rightMargin=2 * cm,
        topMargin=0, bottomMargin=2.5 * cm,
        title=f'SEO Report - {domain}',
        author='Alberto Labarta Holgado')

    story = []

    # ══════════════════════════════════════════════════════════
    # PORTADA
    # ══════════════════════════════════════════════════════════
    cover_top = Table([[
        Paragraph('AUDITLY', S('logo', fontName='Helvetica-Bold', fontSize=9, textColor=GREEN, spaceAfter=0)),
        Paragraph(now, S('date', fontName='Helvetica', fontSize=8, textColor=LGRAY, alignment=TA_RIGHT))
    ]], colWidths=[8.5 * cm, 8.5 * cm])
    cover_top.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), DARK),
        ('PADDING', (0, 0), (-1, -1), 14),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
    ]))

    client_name = d.get('client_name', '').strip()
    client_logo_b64 = d.get('client_logo', '')
    hero_subtitle = f'Preparado para: {client_name}' if client_name else 'Auditoría SEO on-page completa'
    hero = Table([[
        Paragraph('Informe de<br/>Auditoría SEO', s_cover_h),
        Paragraph(hero_subtitle, S('hs', fontName='Helvetica', fontSize=10, textColor=GREEN, alignment=TA_RIGHT)),
    ]], colWidths=[11 * cm, 6 * cm])
    hero.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, -1), DARK2),
        ('PADDING', (0, 0), (-1, -1), 28),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 20),
        ('VALIGN', (0, 0), (-1, -1), 'BOTTOM'),
    ]))

    logo_element = None
    if client_logo_b64:
        try:
            header_bytes = client_logo_b64.split(',')[1] if ',' in client_logo_b64 else client_logo_b64
            img_data = base64.b64decode(header_bytes)
            img_buf = io.BytesIO(img_data)
            logo_element = RLImage(img_buf, width=4 * cm, height=2 * cm, kind='proportional')
        except Exception:
            logo_element = None

    if logo_element:
        domain_rows = [[logo_element, Paragraph(domain, S('db', fontName='Helvetica-Bold', fontSize=16, textColor=DARK))]]
        domain_block = Table(domain_rows, colWidths=[4.5 * cm, 12.5 * cm])
        domain_block.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), LIGHT),
            ('PADDING', (0, 0), (-1, -1), 14),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ('LINEBELOW', (0, -1), (-1, -1), 2, GREEN),
        ]))
    else:
        domain_block = Table([[
            Paragraph(domain, S('db', fontName='Helvetica-Bold', fontSize=16, textColor=DARK, spaceAfter=4)),
        ], [
            Paragraph(_clean(d.get('url', '')[:90]) + ('...' if len(d.get('url', '')) > 90 else ''),
                      S('ub', fontName='Courier', fontSize=7, textColor=GRAY)),
        ]], colWidths=[17 * cm])
        domain_block.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), LIGHT),
            ('PADDING', (0, 0), (-1, -1), 16),
            ('LINEBELOW', (0, -1), (-1, -1), 2, GREEN),
        ]))

    story.append(cover_top)
    story.append(hero)
    story.append(domain_block)
    story.append(Spacer(1, 0.6 * cm))

    score_big = Table([[
        Table([[
            Paragraph(str(score), S('sc', fontName='Helvetica-Bold', fontSize=64, textColor=score_color, leading=64, alignment=TA_CENTER)),
            Paragraph('/ 100', S('sc2', fontName='Helvetica', fontSize=12, textColor=LGRAY, alignment=TA_CENTER)),
            Paragraph(score_label, S('sl2', fontName='Helvetica-Bold', fontSize=14, textColor=score_color, alignment=TA_CENTER)),
        ]], colWidths=[8 * cm]),
        Table([[
            Paragraph('PENALIZACIONES', S('ped', fontName='Helvetica-Bold', fontSize=8, textColor=RED_TXT, spaceAfter=8)),
        ]] + ([[Paragraph(f'  - {_clean(x)}', S('pi', fontName='Helvetica', fontSize=8, textColor=RED_TXT, spaceAfter=3))]
               for x in d.get('deductions', [])] if d.get('deductions') else [[Paragraph('Sin penalizaciones detectadas', S('np', fontName='Helvetica', fontSize=8, textColor=GREEN_TXT))]]), colWidths=[9 * cm]),
    ]], colWidths=[8 * cm, 9 * cm])
    score_big.setStyle(TableStyle([
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BACKGROUND', (0, 0), (0, 0), score_bg),
        ('BACKGROUND', (1, 0), (1, 0), RED_BG if d.get('deductions') else GREEN_BG),
        ('BOX', (0, 0), (0, 0), 1.5, score_color),
        ('BOX', (1, 0), (1, 0), 0.5, BORDER),
        ('PADDING', (0, 0), (0, 0), 16),
        ('PADDING', (1, 0), (1, 0), 14),
    ]))
    story.append(score_big)
    story.append(Spacer(1, 0.6 * cm))

    story.append(Table([[
        Paragraph('Alberto Labarta Holgado  ·  Full Stack Developer & SEO Specialist', S('ai', fontName='Helvetica', fontSize=8, textColor=LGRAY)),
        Paragraph('github.com/Albertini97  ·  soyalbertolabartaholgado@gmail.com', S('ai2', fontName='Helvetica', fontSize=8, textColor=LGRAY, alignment=TA_RIGHT)),
    ]], colWidths=[8.5 * cm, 8.5 * cm]))

    story.append(PageBreak())

    # ══════════════════════════════════════════════════════════
    # RESUMEN EJECUTIVO
    # ══════════════════════════════════════════════════════════
    story.append(section_header('  Resumen ejecutivo'))
    story.append(Spacer(1, 0.4 * cm))

    positives, issues_found = [], []

    title = d.get('title', {})
    if not title.get('text'):
        issues_found.append('La pagina no tiene etiqueta titulo.')
    elif title.get('length', 0) < 30 or title.get('length', 0) > 60:
        issues_found.append(f'El titulo tiene {title.get("length", 0)} caracteres, fuera del rango optimo (30-60).')
    else:
        positives.append('El titulo tiene una longitud optima.')

    meta = d.get('meta_description', {})
    if not meta.get('text'):
        issues_found.append('No hay meta description definida.')
    elif meta.get('length', 0) < 70 or meta.get('length', 0) > 160:
        issues_found.append(f'La meta description tiene {meta.get("length", 0)} caracteres, fuera del rango optimo (70-160).')
    else:
        positives.append('La meta description tiene longitud correcta.')

    headings = d.get('headings', {}).get('headings', {})
    h1s = headings.get('h1', [])
    if not h1s:
        issues_found.append('No hay H1. Es uno de los factores SEO on-page mas importantes.')
    elif len(h1s) > 1:
        issues_found.append(f'Hay {len(h1s)} H1. Se recomienda usar solo uno.')
    else:
        positives.append('La estructura de H1 es correcta.')

    technical = d.get('technical', {})
    if not technical.get('canonical'):
        issues_found.append('Falta la URL canonica (rel=canonical).')
    else:
        positives.append('La URL canonica esta correctamente definida.')

    if not technical.get('https'):
        issues_found.append('La pagina no usa HTTPS.')
    else:
        positives.append('La pagina usa HTTPS correctamente.')

    images = d.get('images', {})
    if images.get('without_alt', 0) > 0:
        issues_found.append(f'{images.get("without_alt", 0)} imagen(es) sin atributo alt.')

    lt = d.get('performance', {}).get('load_time', 0)
    if lt > 4:
        issues_found.append(f'Tiempo de respuesta del servidor: {lt}s (demasiado alto).')
    elif lt < 1.5:
        positives.append(f'Excelente tiempo de respuesta: {lt}s.')

    def bullet_table(items, bg, txt_color, prefix):
        if not items:
            return Spacer(1, 0.1 * cm)
        rows = [[Paragraph(f'{prefix}  {i}', S('br', fontName='Helvetica', fontSize=8, textColor=txt_color, leading=12))] for i in items]
        t = Table(rows, colWidths=[7.8 * cm])
        t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, -1), bg),
            ('LEFTPADDING', (0, 0), (-1, -1), 10),
            ('PADDING', (0, 0), (-1, -1), 5),
            ('BOX', (0, 0), (-1, -1), 0.5, txt_color),
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [bg, colors.HexColor(bg.hexval()[:-2] + 'ee')]),
        ]))
        return t

    pos_title = Paragraph('Puntos fuertes', S('pt', fontName='Helvetica-Bold', fontSize=9, textColor=GREEN_TXT, spaceAfter=5))
    iss_title = Paragraph('A mejorar', S('it', fontName='Helvetica-Bold', fontSize=9, textColor=RED_TXT, spaceAfter=5))
    two = Table([[
        [pos_title, bullet_table(positives, GREEN_BG, GREEN_TXT, '+')],
        [iss_title, bullet_table(issues_found, RED_BG, RED_TXT, '-')]
    ]], colWidths=[8.5 * cm, 8.5 * cm])
    two.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('RIGHTPADDING', (0, 0), (0, -1), 10)]))
    story.append(two)
    story.append(Spacer(1, 0.5 * cm))

    story.append(Paragraph('Puntuacion por areas', S('pa', fontName='Helvetica-Bold', fontSize=10, textColor=DARK, spaceAfter=8)))

    def area_score(issues_list):
        ok = sum(1 for i in issues_list if '✅' in i)
        return int((ok / len(issues_list)) * 100) if issues_list else 50

    areas = [
        ('Titulo y meta tags', area_score(title.get('issues', []) + meta.get('issues', []))),
        ('Estructura de headings', area_score(d.get('headings', {}).get('issues', []))),
        ('SEO tecnico', area_score(technical.get('issues', []))),
        ('Imagenes y accesibilidad', area_score(images.get('issues', []))),
        ('Performance', area_score(d.get('performance', {}).get('issues', []))),
    ]
    for label, pct in areas:
        story.append(area_row(label, pct))
        story.append(Spacer(1, 3))

    story.append(PageBreak())

    # ══════════════════════════════════════════════════════════
    # ANALISIS DETALLADO
    # ══════════════════════════════════════════════════════════
    story.append(section_header('  Analisis detallado', DARK2))
    story.append(Spacer(1, 0.4 * cm))

    def detail_section(icon_label, issues, value=None, accent=DARK):
        hdr = Table([[Paragraph(icon_label, S('dh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))]],
                    colWidths=[17 * cm])
        hdr.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), accent), ('PADDING', (0, 0), (-1, -1), 7)]))
        items = [hdr]
        if value is not None:
            v = _clean(value) if value else '(sin valor)'
            items.append(Paragraph(v, s_mono))
        for i in issues:
            items.append(_issue_para(i))
        items.append(Spacer(1, 0.3 * cm))
        story.append(KeepTogether(items))

    detail_section('TITULO DE PAGINA', title.get('issues', []), title.get('text', ''), DARK3)
    detail_section('META DESCRIPTION', meta.get('issues', []), meta.get('text', ''), DARK3)

    # Headings con tabla visual
    hdr_h = Table([[Paragraph('ESTRUCTURA DE HEADINGS', S('hh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))]],
                  colWidths=[17 * cm])
    hdr_h.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), DARK3), ('PADDING', (0, 0), (-1, -1), 7)]))
    story.append(hdr_h)
    hd = headings
    h_header = [Paragraph(f'H{i}  ({len(hd.get(f"h{i}", []))})', S('hth', fontName='Helvetica-Bold', fontSize=7, textColor=WHITE, alignment=TA_CENTER)) for i in range(1, 7)]
    h_data = [h_header]
    max_r = min(max(len(hd.get(f'h{i}', [])) for i in range(1, 7)), 4) or 1
    for r in range(max_r):
        row = []
        for i in range(1, 7):
            items2 = hd.get(f'h{i}', [])
            txt = _clean(items2[r][:30]) if r < len(items2) else '-'
            row.append(Paragraph(txt, S('hc', fontName='Helvetica', fontSize=7, textColor=DARK3)))
        h_data.append(row)
    h_table = Table(h_data, colWidths=[2.83 * cm] * 6)
    h_table.setStyle(TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), DARK2),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [LIGHT, WHITE]),
        ('GRID', (0, 0), (-1, -1), 0.5, BORDER),
        ('PADDING', (0, 0), (-1, -1), 6),
        ('FONTSIZE', (0, 0), (-1, -1), 7),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'),
    ]))
    story.append(h_table)
    for i in d.get('headings', {}).get('issues', []):
        story.append(_issue_para(i))
    story.append(Spacer(1, 0.4 * cm))

    # Imágenes + Links con stat boxes
    hdr_il = Table([[Paragraph('IMAGENES Y ENLAZADO', S('il', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))]],
                   colWidths=[17 * cm])
    hdr_il.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), DARK3), ('PADDING', (0, 0), (-1, -1), 7)]))
    story.append(hdr_il)

    img_c = RED if images.get('without_alt', 0) > 0 else (YELLOW if images.get('empty_alt', 0) > 0 else GREEN)
    img_stats = Table([[
        stat_box(images.get('total', 0), 'Total imagenes'),
        stat_box(images.get('without_alt', 0), 'Sin alt', RED if images.get('without_alt', 0) > 0 else GREEN),
        stat_box(images.get('empty_alt', 0), 'Alt vacio', YELLOW if images.get('empty_alt', 0) > 0 else GREEN),
    ]], colWidths=[3 * cm, 3 * cm, 3 * cm])
    img_stats.setStyle(TableStyle([('PADDING', (0, 0), (-1, -1), 3)]))

    links = d.get('links', {})
    lnk_stats = Table([[
        stat_box(links.get('internal_count', 0), 'Internos'),
        stat_box(links.get('external_count', 0), 'Externos'),
        stat_box(links.get('nofollow_count', 0), 'Nofollow'),
    ]], colWidths=[2.5 * cm, 2.5 * cm, 2.5 * cm])
    lnk_stats.setStyle(TableStyle([('PADDING', (0, 0), (-1, -1), 3)]))

    il_issues_img = [_issue_para(i) for i in images.get('issues', [])]
    il_issues_lnk = [_issue_para(i) for i in links.get('issues', [])]

    il_table = Table([[
        [img_stats, Spacer(1, 4)] + il_issues_img,
        [lnk_stats, Spacer(1, 4)] + il_issues_lnk,
    ]], colWidths=[8.5 * cm, 8.5 * cm])
    il_table.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'TOP'), ('RIGHTPADDING', (0, 0), (0, -1), 10)]))
    story.append(il_table)
    story.append(Spacer(1, 0.4 * cm))

    detail_section('SEO TECNICO', technical.get('issues', []), accent=DARK3)

    # Performance con barras
    hdr_p = Table([[Paragraph('PERFORMANCE DEL SERVIDOR', S('ph', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))]],
                  colWidths=[17 * cm])
    hdr_p.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), DARK3), ('PADDING', (0, 0), (-1, -1), 7)]))
    story.append(hdr_p)

    lt = d.get('performance', {}).get('load_time', 0)
    sz = d.get('performance', {}).get('size_kb', 0)
    lt_c = GREEN if lt < 1.5 else YELLOW if lt < 3 else RED
    sz_c = GREEN if sz < 200 else YELLOW if sz < 500 else RED
    lt_pct = max(0, min(100, int((1 - lt / 6) * 100)))
    sz_pct = max(0, min(100, int((1 - sz / 2000) * 100)))

    for label, pct, c in [(f'Tiempo de respuesta: {lt}s', lt_pct, lt_c), (f'Tamano HTML: {sz} KB', sz_pct, sz_c)]:
        bg = GREEN_BG if c == GREEN else YEL_BG if c == YELLOW else RED_BG
        txt_c2 = GREEN_TXT if c == GREEN else YEL_TXT if c == YELLOW else RED_TXT
        bar_w = 11 * cm
        filled = max(0.5, min(pct / 100, 1)) * bar_w
        empty = bar_w - filled
        bar = Table([['', '']], colWidths=[filled, max(empty, 0.1)])
        bar.setStyle(TableStyle([('BACKGROUND', (0, 0), (0, 0), c), ('BACKGROUND', (1, 0), (1, 0), BORDER), ('ROWHEIGHT', (0, 0), (-1, -1), 8), ('PADDING', (0, 0), (-1, -1), 0)]))
        row = Table([[Paragraph(label, S('pl', fontName='Helvetica', fontSize=8, textColor=txt_c2)), bar, Paragraph(f'{pct}%', S('pp2', fontName='Helvetica-Bold', fontSize=8, textColor=txt_c2))]],
                    colWidths=[4.5 * cm, bar_w, 1.5 * cm])
        row.setStyle(TableStyle([('VALIGN', (0, 0), (-1, -1), 'MIDDLE'), ('BACKGROUND', (0, 0), (-1, -1), bg), ('PADDING', (0, 0), (-1, -1), 6), ('LEFTPADDING', (0, 0), (0, 0), 8), ('LEFTPADDING', (2, 0), (2, 0), 8)]))
        story.append(row)
        story.append(Spacer(1, 3))
    for i in d.get('performance', {}).get('issues', []):
        story.append(_issue_para(i))
    story.append(Spacer(1, 0.4 * cm))

    # Open Graph
    hdr_og = Table([[Paragraph('OPEN GRAPH Y SOCIAL', S('ogh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))]],
                   colWidths=[17 * cm])
    hdr_og.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), DARK3), ('PADDING', (0, 0), (-1, -1), 7)]))
    story.append(hdr_og)
    og = d.get('open_graph', {}).get('og', {})
    if og:
        og_rows = [[
            Paragraph(k, S('ok2', fontName='Helvetica-Bold', fontSize=7, textColor=GREEN)),
            Paragraph(_clean(v[:85]), S('ov', fontName='Helvetica', fontSize=7, textColor=DARK3))
        ] for k, v in list(og.items())[:8]]
        og_t = Table(og_rows, colWidths=[4 * cm, 13 * cm])
        og_t.setStyle(TableStyle([
            ('ROWBACKGROUNDS', (0, 0), (-1, -1), [LIGHT, WHITE]),
            ('GRID', (0, 0), (-1, -1), 0.5, BORDER),
            ('PADDING', (0, 0), (-1, -1), 5),
            ('LINEAFTER', (0, 0), (0, -1), 1, GREEN),
        ]))
        story.append(og_t)
        story.append(Spacer(1, 0.3 * cm))
    for i in d.get('open_graph', {}).get('issues', []):
        story.append(_issue_para(i))

    # PageSpeed
    ps = d.get('pagespeed', {})
    if ps.get('available') and ps.get('performance_score', 0) > 0:
        story.append(Spacer(1, 0.4 * cm))
        hdr_ps = Table([[Paragraph('CORE WEB VITALS - GOOGLE PAGESPEED (MOVIL)', S('psh', fontName='Helvetica-Bold', fontSize=9, textColor=WHITE))]],
                        colWidths=[17 * cm])
        hdr_ps.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), BLUE), ('PADDING', (0, 0), (-1, -1), 7)]))
        story.append(hdr_ps)

        def ps_score_color(v):
            return GREEN if int(v) >= 80 else YELLOW if int(v) >= 50 else RED

        cwv_header = [Paragraph(h, S('ch2', fontName='Helvetica-Bold', fontSize=7, textColor=WHITE, alignment=TA_CENTER))
                      for h in ['Performance', 'SEO Score', 'Accesibilidad', 'LCP', 'TBT', 'CLS']]
        cwv_vals = [
            Paragraph(str(ps['performance_score']), S('cv', fontName='Helvetica-Bold', fontSize=12, textColor=ps_score_color(ps['performance_score']), alignment=TA_CENTER)),
            Paragraph(str(ps['seo_score']), S('cv', fontName='Helvetica-Bold', fontSize=12, textColor=ps_score_color(ps['seo_score']), alignment=TA_CENTER)),
            Paragraph(str(ps['accessibility_score']), S('cv', fontName='Helvetica-Bold', fontSize=12, textColor=ps_score_color(ps['accessibility_score']), alignment=TA_CENTER)),
            Paragraph(_clean(ps['lcp']), S('cv2', fontName='Helvetica-Bold', fontSize=12, textColor=DARK, alignment=TA_CENTER)),
            Paragraph(_clean(ps['tbt']), S('cv2', fontName='Helvetica-Bold', fontSize=12, textColor=DARK, alignment=TA_CENTER)),
            Paragraph(_clean(ps['cls']), S('cv2', fontName='Helvetica-Bold', fontSize=12, textColor=DARK, alignment=TA_CENTER)),
        ]
        cwv_t = Table([cwv_header, cwv_vals], colWidths=[2.83 * cm] * 6)
        cwv_t.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), DARK2),
            ('BACKGROUND', (0, 1), (-1, 1), LIGHT),
            ('GRID', (0, 0), (-1, -1), 0.5, BORDER),
            ('PADDING', (0, 0), (-1, -1), 10),
            ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ]))
        story.append(cwv_t)
    elif ps.get('available'):
        story.append(Spacer(1, 0.3 * cm))
        story.append(Paragraph('[i] Core Web Vitals no disponibles: limite de la API de Google alcanzado. Activa una API key gratuita en console.cloud.google.com para obtener datos reales.', s_info))

    story.append(Spacer(1, 0.5 * cm))
    story.append(HRFlowable(width='100%', thickness=1, color=GREEN))
    story.append(Spacer(1, 0.2 * cm))
    story.append(Paragraph('Auditly  ·  Alberto Labarta Holgado  ·  github.com/Albertini97  ·  soyalbertolabartaholgado@gmail.com', s_footer))

    doc.build(story, canvasmaker=FooterCanvas)
    buf.seek(0)
    return buf.read()
