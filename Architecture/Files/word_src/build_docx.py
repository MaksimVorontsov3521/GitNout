# -*- coding: utf-8 -*-
"""Convert a formalized Markdown lab text into a styled Word document."""
import re
import sys
import argparse
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

DARK = RGBColor(0x1F, 0x38, 0x64)
BLUE = RGBColor(0x2F, 0x54, 0x96)
GRAY = RGBColor(0x59, 0x59, 0x59)
MID = RGBColor(0x40, 0x40, 0x40)
DARK_HEX = '1F3864'
LIGHT_HEX = 'EDF2FA'
CODE_HEX = 'F5F6F8'
NOTE_HEX = 'F4F7FC'
FONT = 'Times New Roman'
MONO = 'Consolas'
CONTENT_WIDTH_CM = 16.6


def _insert_before(parent, elm, *tags):
    idx = len(parent)
    for i, ch in enumerate(list(parent)):
        if ch.tag in tags:
            idx = i
            break
    parent.insert(idx, elm)


def set_rfonts(rpr, name):
    rf = rpr.find(qn('w:rFonts'))
    if rf is None:
        rf = OxmlElement('w:rFonts')
        rpr.insert(0, rf)
    for a in ('w:ascii', 'w:hAnsi', 'w:cs', 'w:eastAsia'):
        rf.set(qn(a), name)


def style_setup(style, name=FONT, size=11, bold=None, italic=None, color=None):
    style.font.name = name
    style.font.size = Pt(size)
    if bold is not None:
        style.font.bold = bold
    if italic is not None:
        style.font.italic = italic
    if color is not None:
        style.font.color.rgb = color
    set_rfonts(style.element.get_or_add_rPr(), name)


def style_setup_run(run, name, size, bold=None, italic=None, color=None):
    run.font.name = name
    run.font.size = Pt(size)
    if bold is not None:
        run.font.bold = bold
    if italic is not None:
        run.font.italic = italic
    if color is not None:
        run.font.color.rgb = color
    set_rfonts(run._element.get_or_add_rPr(), name)


def shade(par, fill):
    pPr = par._p.get_or_add_pPr()
    shd = pPr.find(qn('w:shd'))
    if shd is None:
        shd = OxmlElement('w:shd')
        _insert_before(pPr, shd, qn('w:tabs'), qn('w:suppressAutoHyphens'), qn('w:kinsoku'),
                                  qn('w:wordWrap'), qn('w:overflowPunct'), qn('w:topLinePunct'),
                                  qn('w:autoSpaceDE'), qn('w:autoSpaceDN'), qn('w:bidi'),
                                  qn('w:adjustRightInd'), qn('w:snapToGrid'), qn('w:spacing'),
                                  qn('w:ind'), qn('w:contextualSpacing'), qn('w:mirrorIndents'),
                                  qn('w:suppressOverlap'), qn('w:jc'), qn('w:textDirection'),
                                  qn('w:textAlignment'), qn('w:textboxTightWrap'), qn('w:outlineLvl'),
                                  qn('w:divId'), qn('w:cnfStyle'), qn('w:rPr'), qn('w:sectPr'),
                                  qn('w:pPrChange'))
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill)


def cell_shade(cell, fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill)
    _insert_before(tcPr, shd, qn('w:noWrap'), qn('w:tcMar'), qn('w:textDirection'),
                               qn('w:tcFitText'), qn('w:vAlign'), qn('w:hideMark'),
                               qn('w:headers'), qn('w:cellIns'), qn('w:cellDel'),
                               qn('w:cellMerge'), qn('w:tcPrChange'))


def borders(par, sides=('left',), color=DARK_HEX, sz=18, space=6):
    pPr = par._p.get_or_add_pPr()
    pBdr = pPr.find(qn('w:pBdr'))
    if pBdr is None:
        pBdr = OxmlElement('w:pBdr')
        _insert_before(pPr, pBdr, qn('w:shd'), qn('w:tabs'), qn('w:suppressAutoHyphens'),
                                  qn('w:spacing'), qn('w:ind'), qn('w:jc'), qn('w:rPr'), qn('w:sectPr'),
                                  qn('w:pPrChange'))
    for side in sides:
        el = OxmlElement('w:' + side)
        el.set(qn('w:val'), 'single')
        el.set(qn('w:sz'), str(sz))
        el.set(qn('w:space'), str(space))
        el.set(qn('w:color'), color)
        pBdr.append(el)


def preserve_spaces(run):
    for t in run._r.findall(qn('w:t')):
        t.set(qn('xml:space'), 'preserve')


def add_field(par, instr, placeholder='1', size=9, color=GRAY):
    r1 = par.add_run()
    f1 = OxmlElement('w:fldChar')
    f1.set(qn('w:fldCharType'), 'begin')
    r1._r.append(f1)
    r2 = par.add_run()
    it = OxmlElement('w:instrText')
    it.set(qn('xml:space'), 'preserve')
    it.text = instr
    r2._r.append(it)
    r3 = par.add_run()
    f2 = OxmlElement('w:fldChar')
    f2.set(qn('w:fldCharType'), 'separate')
    r3._r.append(f2)
    r4 = par.add_run(placeholder)
    r5 = par.add_run()
    f3 = OxmlElement('w:fldChar')
    f3.set(qn('w:fldCharType'), 'end')
    r5._r.append(f3)
    for r in (r1, r2, r3, r4, r5):
        style_setup_run(r, FONT, size, color=color)
    return par


INLINE_RE = re.compile(r'(\*\*\*[^*]+\*\*\*|\*\*[^*]+\*\*|`[^`]+`|\*[^*\s][^*]*\*)')


def add_inline(par, text, size=11, color=None, bold=False, italic=False):
    for tok in INLINE_RE.split(text):
        if not tok:
            continue
        if tok.startswith('***') and tok.endswith('***') and len(tok) > 6:
            add_inline(par, tok[3:-3], size, color, True, True)
        elif tok.startswith('**') and tok.endswith('**') and len(tok) > 4:
            add_inline(par, tok[2:-2], size, color, True, italic)
        elif tok.startswith('`') and tok.endswith('`') and len(tok) > 2:
            r = par.add_run(tok[1:-1])
            style_setup_run(r, MONO, size - 1.5, bold=(True if bold else None), italic=(True if italic else None), color=RGBColor(0x20, 0x30, 0x50))
            preserve_spaces(r)
            rPr = r._element.get_or_add_rPr()
            shd = OxmlElement('w:shd')
            shd.set(qn('w:val'), 'clear')
            shd.set(qn('w:color'), 'auto')
            shd.set(qn('w:fill'), 'F0F2F5')
            rPr.append(shd)
        elif tok.startswith('*') and tok.endswith('*') and len(tok) > 2:
            add_inline(par, tok[1:-1], size, color, bold, True)
        else:
            r = par.add_run(tok)
            style_setup_run(r, FONT, size, bold=(True if bold else None), italic=(True if italic else None), color=color)


def add_code(doc, lines):
    maxlen = max((len(x) for x in lines), default=0)
    size = 8.5
    if maxlen > 92:
        size = 7.6
    elif maxlen > 80:
        size = 8.0
    for idx, line in enumerate(lines):
        line = line.replace('\t', '    ')
        par = doc.add_paragraph()
        pf = par.paragraph_format
        pf.space_before = Pt(0)
        pf.space_after = Pt(0)
        pf.line_spacing = 1.0
        pf.left_indent = Cm(0.6)
        pf.right_indent = Cm(0.2)
        pf.keep_together = True
        pf.keep_with_next = idx < len(lines) - 1
        shade(par, CODE_HEX)
        borders(par, sides=('left',), color=DARK_HEX, sz=24, space=4)
        if line == '':
            line = ' '
        r = par.add_run(line)
        style_setup_run(r, MONO, size, color=RGBColor(0x1A, 0x1A, 0x1A))
        preserve_spaces(r)
    gap = doc.add_paragraph()
    gap.paragraph_format.space_before = Pt(0)
    gap.paragraph_format.space_after = Pt(0)
    gap.paragraph_format.line_spacing = 1.0
    gap.add_run('').font.size = Pt(4)


def add_table(doc, rows):
    header = rows[0]
    body = rows[1:]
    cols = len(header)
    for r in rows:
        if len(r) < cols:
            r.extend([''] * (cols - len(r)))
        elif len(r) > cols:
            del r[cols:]
    t = doc.add_table(rows=1 + len(body), cols=cols)
    t.style = 'Table Grid'
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = True
    weights = []
    for c in range(cols):
        lens = [len(re.sub(r'[*`]', '', r[c])) for r in rows]
        weights.append(min(max(sum(lens) / max(len(lens), 1), max(lens) * 0.6, 4), 55))
    total = sum(weights)
    widths = [CONTENT_WIDTH_CM * w / total for w in weights]

    def fill_row(row_idx, values, is_header):
        row = t.rows[row_idx]
        trPr = row._tr.get_or_add_trPr()
        cant = OxmlElement('w:cantSplit')
        trPr.append(cant)
        if is_header:
            th = OxmlElement('w:tblHeader')
            trPr.append(th)
        for c, val in enumerate(values):
            cell = row.cells[c]
            cell.width = Cm(widths[c])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            par = cell.paragraphs[0]
            par.alignment = WD_ALIGN_PARAGRAPH.LEFT
            pf = par.paragraph_format
            pf.space_before = Pt(1)
            pf.space_after = Pt(1)
            pf.line_spacing = 1.0
            pf.first_line_indent = Cm(0)
            if is_header:
                cell_shade(cell, DARK_HEX)
                add_inline(par, '**' + val + '**' if val else '', size=9, color=RGBColor(0xFF, 0xFF, 0xFF))
                for run in par.runs:
                    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    run.font.bold = True
            else:
                if row_idx % 2 == 0:
                    cell_shade(cell, LIGHT_HEX)
                add_inline(par, val, size=9)

    fill_row(0, header, True)
    for i, r in enumerate(body, start=1):
        fill_row(i, r, False)
    gap = doc.add_paragraph()
    gap.paragraph_format.space_before = Pt(0)
    gap.paragraph_format.space_after = Pt(0)
    gap.paragraph_format.line_spacing = 1.0
    gap.add_run('').font.size = Pt(4)


def split_table_row(line):
    s = line.strip()
    if s.startswith('|'):
        s = s[1:]
    if s.endswith('|'):
        s = s[:-1]
    cells = []
    cur = ''
    in_code = False
    for ch in s:
        if ch == '`':
            in_code = not in_code
            cur += ch
        elif ch == '|' and not in_code:
            cells.append(cur.strip())
            cur = ''
        else:
            cur += ch
    cells.append(cur.strip())
    return cells


def is_sep_row(line):
    s = line.strip()
    return bool(re.match(r'^\|?[\s:\-|]+\|?$', s)) and '-' in s


def clean_text(s):
    s = s.replace('\u00a0', ' ')
    emoji = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]')
    return emoji.sub('', s)


def build(md_path, out_path):
    with open(md_path, 'r', encoding='utf-8') as f:
        raw = f.read()
    raw = raw.replace('\r\n', '\n').replace('\r', '\n')
    lines = clean_text(raw).split('\n')

    title = None
    body_start = 0
    for i, ln in enumerate(lines):
        if ln.startswith('# '):
            title = ln[2:].strip()
            body_start = i + 1
            break
    if not title:
        title = 'Лабораторная работа'
        body_start = 0
    m = re.search(r'№\s*(\d+)', title)
    labno = m.group(1) if m else ''
    topic = title
    if '.' in title:
        parts = title.split('.', 1)
        topic = parts[1].strip() if len(parts) > 1 else title
    topic = re.sub(r'\s+', ' ', topic)

    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(1.9)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin = Cm(2.4)
    sec.right_margin = Cm(2.0)
    sec.header_distance = Cm(0.9)
    sec.footer_distance = Cm(0.8)

    st = doc.styles['Normal']
    style_setup(st, FONT, 11.5)
    st.paragraph_format.line_spacing = 1.15
    st.paragraph_format.space_after = Pt(5)
    st.paragraph_format.space_before = Pt(0)
    st.paragraph_format.first_line_indent = Cm(1.0)
    st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    # язык документа и автоперенос
    docdef = doc.styles.element.find(qn('w:docDefaults'))
    rprdef = docdef.find(qn('w:rPrDefault')).find(qn('w:rPr'))
    lang = OxmlElement('w:lang')
    lang.set(qn('w:val'), 'ru-RU')
    lang.set(qn('w:eastAsia'), 'ru-RU')
    rprdef.append(lang)
    settings = doc.settings.element
    ah = OxmlElement('w:autoHyphenation')
    ah.set(qn('w:val'), 'true')
    _insert_before(settings, ah, qn('w:compat'), qn('w:docVars'), qn('w:rsids'), qn('w:mathPr'), qn('w:themeFontLang'), qn('w:clrSchemeMapping'))
    hz = OxmlElement('w:hyphenationZone')
    hz.set(qn('w:val'), '284')
    _insert_before(settings, hz, qn('w:compat'), qn('w:docVars'), qn('w:rsids'), qn('w:mathPr'), qn('w:themeFontLang'), qn('w:clrSchemeMapping'))

    h1 = doc.styles['Heading 1']
    style_setup(h1, FONT, 18, bold=True, color=DARK)
    h1.paragraph_format.space_before = Pt(6)
    h1.paragraph_format.space_after = Pt(10)
    h1.paragraph_format.keep_with_next = True
    h1.paragraph_format.page_break_before = True
    h1.paragraph_format.first_line_indent = Cm(0)
    h1.paragraph_format.line_spacing = 1.0

    h2 = doc.styles['Heading 2']
    style_setup(h2, FONT, 13.5, bold=True, color=BLUE)
    h2.paragraph_format.space_before = Pt(13)
    h2.paragraph_format.space_after = Pt(5)
    h2.paragraph_format.keep_with_next = True
    h2.paragraph_format.first_line_indent = Cm(0)
    h2.paragraph_format.line_spacing = 1.05

    h3 = doc.styles['Heading 3']
    style_setup(h3, FONT, 12, bold=True, color=MID)
    h3.paragraph_format.space_before = Pt(9)
    h3.paragraph_format.space_after = Pt(3)
    h3.paragraph_format.keep_with_next = True
    h3.paragraph_format.first_line_indent = Cm(0)

    lb = doc.styles['List Bullet']
    style_setup(lb, FONT, 11.5)
    lb.paragraph_format.left_indent = Cm(1.3)
    lb.paragraph_format.first_line_indent = Cm(-0.45)
    lb.paragraph_format.space_after = Pt(3)
    lb.paragraph_format.line_spacing = 1.1
    lb.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    def tp(text, size, bold=False, color=DARK, space_before=0, space_after=0):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pf = p.paragraph_format
        pf.first_line_indent = Cm(0)
        pf.space_before = Pt(space_before)
        pf.space_after = Pt(space_after)
        pf.line_spacing = 1.0
        r = p.add_run(text)
        style_setup_run(r, FONT, size, bold=bold, color=color)
        return p

    for _ in range(3):
        tp('', 11)
    tp('ОТЧЁТ ПО ЛАБОРАТОРНОЙ РАБОТЕ', 11, bold=True, color=GRAY, space_after=2)
    tp('АРХИТЕКТУРА ЭВМ И ВЫЧИСЛИТЕЛЬНЫХ СИСТЕМ', 9, color=GRAY, space_after=40)
    tp('Лабораторная работа', 20, bold=True, color=DARK, space_after=0)
    if labno:
        tp('№ ' + labno, 44, bold=True, color=BLUE, space_before=4, space_after=18)
    tp(topic, 17, bold=False, color=MID, space_before=0, space_after=10)
    line = doc.add_paragraph()
    line.paragraph_format.space_before = Pt(6)
    line.paragraph_format.space_after = Pt(18)
    line.paragraph_format.first_line_indent = Cm(0)
    borders(line, sides=('bottom',), color='C9D3E6', sz=12, space=1)
    tp('Отчёт содержит формализованное изложение материала', 10, color=GRAY, space_after=2)
    tp('с указанием файлов, номеров строк и листингов', 10, color=GRAY, space_after=2)
    for _ in range(6):
        tp('', 11)
    tp('08.12.2026', 11, color=GRAY, space_after=0)
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    head = doc.add_paragraph()
    head.paragraph_format.first_line_indent = Cm(0)
    head.paragraph_format.space_before = Pt(0)
    head.paragraph_format.space_after = Pt(14)
    r = head.add_run('Содержание')
    style_setup_run(r, FONT, 22, bold=True, color=DARK)

    toc = doc.add_paragraph()
    toc.paragraph_format.first_line_indent = Cm(0)
    toc.paragraph_format.space_after = Pt(0)
    r1 = toc.add_run()
    fld1 = OxmlElement('w:fldChar')
    fld1.set(qn('w:fldCharType'), 'begin')
    fld1.set(qn('w:dirty'), 'true')
    r1._r.append(fld1)
    r2 = toc.add_run()
    instr = OxmlElement('w:instrText')
    instr.set(qn('xml:space'), 'preserve')
    instr.text = ' TOC \\o "1-2" \\h \\z \\u '
    r2._r.append(instr)
    r3 = toc.add_run()
    fld3 = OxmlElement('w:fldChar')
    fld3.set(qn('w:fldCharType'), 'separate')
    r3._r.append(fld3)
    r4 = toc.add_run('Оглавление будет сформировано при открытии документа (Ctrl+A, затем F9).')
    style_setup_run(r4, FONT, 10, color=GRAY)
    r5 = toc.add_run()
    fld5 = OxmlElement('w:fldChar')
    fld5.set(qn('w:fldCharType'), 'end')
    r5._r.append(fld5)

    sec.different_first_page_header_footer = True
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hp.paragraph_format.first_line_indent = Cm(0)
    hr = hp.add_run('Лабораторная работа № ' + labno if labno else 'Лабораторная работа')
    style_setup_run(hr, FONT, 9, color=GRAY)
    borders(hp, sides=('bottom',), color='C9D3E6', sz=6, space=2)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.first_line_indent = Cm(0)
    r = fp.add_run('стр. ')
    style_setup_run(r, FONT, 9, color=GRAY)
    add_field(fp, ' PAGE ', '1', 9)
    r = fp.add_run(' из ')
    style_setup_run(r, FONT, 9, color=GRAY)
    add_field(fp, ' NUMPAGES ', '1', 9)

    i = body_start
    n = len(lines)
    while i < n:
        line = lines[i]
        s = line.strip()
        if not s:
            i += 1
            continue
        if s.startswith('```'):
            i += 1
            code = []
            while i < n and not lines[i].strip().startswith('```'):
                code.append(lines[i])
                i += 1
            i += 1
            add_code(doc, code)
            continue
        if s.startswith('|'):
            rows = []
            while i < n and lines[i].strip().startswith('|'):
                row = lines[i]
                i += 1
                if is_sep_row(row):
                    continue
                rows.append(split_table_row(row))
            if rows:
                add_table(doc, rows)
            continue
        if s.startswith('#'):
            mh = re.match(r'^(#{1,4})\s+(.*)$', s)
            if mh:
                level = len(mh.group(1))
                txt = re.sub(r'[*\x60]', '', mh.group(2))
                txt = re.sub(r'\s+', ' ', txt).strip()
                if level <= 2:
                    doc.add_paragraph(txt, style='Heading 1')
                elif level == 3:
                    doc.add_paragraph(txt, style='Heading 2')
                else:
                    doc.add_paragraph(txt, style='Heading 3')
                i += 1
                continue
        if re.match(r'^-{3,}$', s):
            i += 1
            continue
        if s.startswith('> '):
            txt = s[2:].strip()
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.first_line_indent = Cm(0)
            pf.left_indent = Cm(0.8)
            pf.space_before = Pt(4)
            pf.space_after = Pt(8)
            shade(p, NOTE_HEX)
            borders(p, sides=('left',), color=BLUE, sz=18, space=6)
            add_inline(p, txt, size=10.5, color=GRAY)
            i += 1
            continue
        if s.startswith('- ') or (s.startswith('* ') and not s.startswith('**')):
            p = doc.add_paragraph(style='List Bullet')
            add_inline(p, s[2:].strip(), size=11.5)
            i += 1
            continue
        mnum = re.match(r'^(\d+)[.)]\s+(.*)$', s)
        if mnum:
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.first_line_indent = Cm(-0.5)
            pf.left_indent = Cm(1.3)
            pf.space_before = Pt(3)
            pf.space_after = Pt(3)
            r = p.add_run(mnum.group(1) + '. ')
            style_setup_run(r, FONT, 11.5, bold=True, color=DARK)
            add_inline(p, mnum.group(2), size=11.5)
            i += 1
            continue
        buf = [s]
        i += 1
        while i < n:
            nxt = lines[i].strip()
            if (not nxt or nxt.startswith('#') or nxt.startswith('```') or nxt.startswith('|')
                    or nxt.startswith('> ') or nxt.startswith('- ') or nxt.startswith('* ')
                    or re.match(r'^\d+[.)]\s', nxt) or re.match(r'^-{3,}$', nxt)):
                break
            buf.append(nxt)
            i += 1
        p = doc.add_paragraph()
        add_inline(p, ' '.join(buf), size=11.5)

    settings = doc.settings.element
    uf = OxmlElement('w:updateFields')
    uf.set(qn('w:val'), 'true')
    _insert_before(settings, uf, qn('w:hdrShapeDefaults'), qn('w:footnotePr'),
                                   qn('w:endnotePr'), qn('w:compat'), qn('w:docVars'),
                                   qn('w:rsids'), qn('w:mathPr'), qn('w:themeFontLang'),
                                   qn('w:clrSchemeMapping'), qn('w:shapeDefaults'),
                                   qn('w:decimalSymbol'), qn('w:listSeparator'))

    doc.core_properties.title = title
    doc.core_properties.subject = topic
    doc.core_properties.author = ''
    doc.core_properties.last_modified_by = ''
    doc.core_properties.comments = 'Sformirovano iz formalizovannogo teksta.'

    doc.save(out_path)
    return title, labno


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('md')
    ap.add_argument('out')
    args = ap.parse_args()
    t, no = build(args.md, args.out)
    print('OK:', args.out, '| LR', no, '|', t)
