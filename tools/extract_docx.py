"""Extract text from a .docx manuscript for review: paragraphs and tables, with
table numbers and cell boundaries preserved as plain text so findings can carry
locators like 表1/第2节."""

import sys

from docx import Document
from docx.table import Table
from docx.text.paragraph import Paragraph


def iter_block_items(parent):
    from docx.oxml.ns import qn
    body = parent.element.body
    for child in body.iterchildren():
        if child.tag == qn('w:p'):
            yield Paragraph(child, parent)
        elif child.tag == qn('w:tbl'):
            yield Table(child, parent)


def main():
    src = sys.argv[1]
    dst = sys.argv[2]
    doc = Document(src)
    out = []
    table_no = 0
    for block in iter_block_items(doc):
        if isinstance(block, Paragraph):
            style = block.style.name if block.style is not None else ''
            text = block.text.strip()
            if not text:
                continue
            if 'Heading' in style or style.startswith('标题'):
                out.append('\n## ' + text + '\n')
            else:
                out.append(text)
        elif isinstance(block, Table):
            table_no += 1
            out.append('\n[表%d]\n' % table_no)
            for row in block.rows:
                cells = [c.text.strip().replace('\n', ' ') for c in row.cells]
                out.append(' | '.join(cells))
            out.append('[/表%d]\n' % table_no)
    with open(dst, 'w', encoding='utf-8') as f:
        f.write('\n'.join(out))
    print('chars=%d tables=%d -> %s' % (sum(len(l) for l in out), table_no, dst))


if __name__ == '__main__':
    main()
