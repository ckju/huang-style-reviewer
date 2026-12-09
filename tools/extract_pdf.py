"""Extract text from a single PDF (pypdf) to a plain-text file with page anchors."""

import re
import sys

from pypdf import PdfReader


def main():
    src, dst = sys.argv[1], sys.argv[2]
    reader = PdfReader(src)
    parts = []
    for idx, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        text = re.sub(r"\n{2,}", "\n", text)
        text = "\n".join(ln.strip() for ln in text.split("\n"))
        parts.append("<!-- p.%d -->\n%s" % (idx, text.strip()))
    body = "\n\n".join(parts)
    with open(dst, "w", encoding="utf-8") as f:
        f.write(body)
    print("pages=%d chars=%d -> %s" % (len(reader.pages), len(body), dst))


if __name__ == "__main__":
    main()
