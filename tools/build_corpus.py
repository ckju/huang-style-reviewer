#!/usr/bin/env python
"""Build corpus/<class>/<id>.md from paper/*.pdf using pypdf, write corpus/_manifest.json.

pypdf preserves reading order and spacing far better than the hand-rolled
extractor in pdf2md.py (which stays as a no-dependency fallback), and it reads
the GBK-EUC/ToUnicode fonts and nested Form XObjects these journals use.

Console output stays ASCII: this machine's console codepage mangles CJK, so the
manifest file is the source of truth.
"""

import json
import logging
import os
import re
import sys
from datetime import datetime

from pypdf import PdfReader

# pypdf logs a fontTools/CFF warning per font at WARNING level; noisy but harmless.
logging.getLogger("pypdf").setLevel(logging.ERROR)

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAPER_DIR = os.path.join(_REPO_ROOT, "paper")
OUT_DIR = os.path.join(_REPO_ROOT, "corpus")
MAX_YEAR = datetime.now().year

RULES = [
    ("review", "R", ["进展", "展望", "思考", "发展分析"]),
    ("model-revision", "MR", ["改化"]),
    ("application", "A", ["适配区", "误差检测", "的应用", "精度评估"]),
    ("method", "M", []),
]


def classify(title):
    for cls, code, keys in RULES:
        if any(k in title for k in keys):
            return cls, code
    return "method", "M"


def split_name(stem):
    m = re.match(r"^(.*?)_([\u4e00-\u9fa5]{2,4})$", stem)
    if m:
        return m.group(1), m.group(2)
    return stem, ""


def find_year(head, whole):
    pats = [
        r"(20[0-2]\d)\s*年\s*\d+\s*月",   # 2024 年 7 月
        r"(20[0-2]\d)\s*[，,]\s*\d+\s*[（(]\s*\d",  # 海洋测绘，2024，44(1)
        r"\.(20[0-2]\d)\.",               # DOI stamp
    ]
    for pat in pats:
        for y in re.findall(pat, head):
            if 1990 <= int(y) <= MAX_YEAR:
                return y
    cands = [y for y in re.findall(r"(19[89]\d|20[0-2]\d)", whole) if 1990 <= int(y) <= MAX_YEAR]
    if cands:
        counts = {}
        for y in cands:
            counts[y] = counts.get(y, 0) + 1
        return max(counts.items(), key=lambda kv: kv[1])[0]
    return "0000"


def fold(text):
    """Fold fullwidth ASCII (２０２２, Ｖｏｌ．) back to ASCII; journals use both forms."""
    out = []
    for ch in text:
        code = ord(ch)
        if 0xFF01 <= code <= 0xFF5E:
            out.append(chr(code - 0xFEE0))
        elif code == 0x3000:
            out.append(" ")
        else:
            out.append(ch)
    return "".join(out)


def build(fn):
    stem = os.path.splitext(fn)[0]
    title, author = split_name(stem)
    cls, code = classify(title)
    if fn.lower().endswith(".docx"):
        return build_docx(fn, title, author, cls, code)
    return build_pdf(fn, title, author, cls, code)


def build_pdf(fn, title, author, cls, code):
    reader = PdfReader(os.path.join(PAPER_DIR, fn))
    parts = []
    for idx, page in enumerate(reader.pages, 1):
        text = fold(page.extract_text() or "")
        text = re.sub(r"\n{2,}", "\n", text)
        text = "\n".join(ln.strip() for ln in text.split("\n"))
        parts.append("<!-- p.%d -->\n%s" % (idx, text.strip()))
    body = "\n\n".join(parts)
    return title, author, cls, code, len(reader.pages), body, "pypdf"


def build_docx(fn, title, author, cls, code):
    from docx import Document
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    from docx.oxml.ns import qn

    doc = Document(os.path.join(PAPER_DIR, fn))
    out = []
    table_no = 0
    for child in doc.element.body.iterchildren():
        if child.tag == qn("w:p"):
            p = Paragraph(child, doc)
            text = p.text.strip()
            if text:
                style = p.style.name if p.style is not None else ""
                out.append("## " + text if "Heading" in style or style.startswith("标题") else text)
        elif child.tag == qn("w:tbl"):
            table = Table(child, doc)
            table_no += 1
            out.append("[表%d]" % table_no)
            for row in table.rows:
                out.append(" | ".join(c.text.strip().replace("\n", " ") for c in row.cells))
            out.append("[/表%d]" % table_no)
    body = "\n\n".join(out)
    return title, author, cls, code, len(out), body, "docx"


def main():
    files = sorted(f for f in os.listdir(PAPER_DIR) if f.lower().endswith((".pdf", ".docx")))
    manifest = {"built": [], "failed": []}
    registry_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "id_registry.json")
    try:
        registry = json.load(open(registry_path, encoding="utf-8"))
    except FileNotFoundError:
        registry = {}
    changed = False
    for fn in files:
        try:
            title, author, cls, code, pages, body, extractor = build(fn)
        except Exception as exc:  # noqa: BLE001 - report and continue
            manifest["failed"].append({"source": fn, "error": repr(exc)[:200]})
            sys.stderr.write("FAIL %s %s\n" % (fn.encode("ascii", "replace").decode(), exc))
            continue
        if len(body) < 2000:
            manifest["failed"].append({"source": fn, "chars": len(body), "pages": pages})
            sys.stderr.write("FAIL chars=%d %s\n" % (len(body), fn.encode("ascii", "replace").decode()))
            continue
        year = find_year(body[:2500], body)
        if title in registry:
            pid = registry[title]
        else:
            used = {v for v in registry.values() if v.startswith("HMT-%s%s-" % (code, year))}
            n = 1
            while True:
                pid = "HMT-%s%s-%s" % (code, year, chr(ord("A") + n - 1))
                if pid not in used:
                    break
                n += 1
            registry[title] = pid
            changed = True
        dst_dir = os.path.join(OUT_DIR, cls)
        os.makedirs(dst_dir, exist_ok=True)
        dst = os.path.join(dst_dir, pid + ".md")
        front = (
            "---\nid: %s\ntitle: %s\nauthors: %s\nyear: %s\nclass: %s\n"
            "source: paper/%s\nextractor: %s\ntool: tools/build_corpus.py\n"
            "status: unverified\n---\n\n" % (pid, title, author, year, cls, fn, extractor)
        )
        with open(dst, "w", encoding="utf-8") as fh:
            fh.write(front + body)
        manifest["built"].append(
            {"id": pid, "class": cls, "year": year, "title": title, "author": author,
             "pages": pages, "chars": len(body), "file": dst}
        )
        sys.stderr.write("ok %s p=%d chars=%d\n" % (pid, pages, len(body)))
    with open(os.path.join(OUT_DIR, "_manifest.json"), "w", encoding="utf-8") as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    if changed:
        json.dump(registry, open(registry_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("built=%d failed=%d" % (len(manifest["built"]), len(manifest["failed"])))


if __name__ == "__main__":
    main()
