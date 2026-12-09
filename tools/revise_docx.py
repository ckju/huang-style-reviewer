"""Apply whole-paragraph text replacements to a .docx and highlight changed
paragraphs yellow (a readable 修改稿). Reads src + revisions.json, writes dst."""

import json
import sys

from docx import Document
from docx.shared import RGBColor


def main():
    src, dst, spec_file = sys.argv[1], sys.argv[2], sys.argv[3]
    spec = json.load(open(spec_file, encoding="utf-8"))
    doc = Document(src)
    changed = 0
    for item in spec:
        old, new = item["old"], item["new"]
        done = False
        for p in doc.paragraphs:
            if old in p.text:
                for r in list(p.runs):
                    r._element.getparent().remove(r._element)
                run = p.add_run(new)
                run.font.color.rgb = RGBColor(0xFF, 0x00, 0x00)
                changed += 1
                done = True
                break
        if not done:
            print("NO MATCH:", old[:24])
    doc.save(dst)
    print("changed=%d -> %s" % (changed, dst))


if __name__ == "__main__":
    main()
