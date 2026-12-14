import sys
sys.stdout.reconfigure(encoding='utf-8')
from docx import Document

d = Document(r'D:\Desktop\NF\GitNout\Architecture\LAB7_DOS\Lab7_work\Лабораторная_работа_7.docx') if False else Document(r'D:\Desktop\NF\GitNout\Architecture\LAB7_DOS\Лабораторная_работа_7.docx')
out = []
out.append('=== PARAGRAPHS ===')
for i, p in enumerate(d.paragraphs):
    t = p.text
    if t.strip():
        out.append('%5d [%s] %s' % (i, p.style.name, t[:200]))
out.append('')
out.append('=== TABLES: %d ===' % len(d.tables))
for ti, tb in enumerate(d.tables):
    out.append('table %d: rows=%d cols=%d' % (ti, len(tb.rows), len(tb.columns)))
    for ri, row in enumerate(tb.rows):
        cells = [c.text.replace(chr(10), ' | ')[:70] for c in row.cells]
        out.append('  r%d: %s' % (ri, cells))
txt = chr(10).join(out)
open(r'D:\Desktop\docx_dump.txt', 'w', encoding='utf-8').write(txt)
print('paragraphs:', len(d.paragraphs), 'tables:', len(d.tables))
