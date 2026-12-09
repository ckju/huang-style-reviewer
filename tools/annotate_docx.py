"""Add Word 批注 (comments) to a .docx, anchored to whole paragraphs by a
substring key. Reads src + annotations.json, writes dst with word/comments.xml
and the required content-type/relationship entries. No third-party deps beyond
lxml + stdlib zipfile."""

import json
import re
import sys
import zipfile

from lxml import etree

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
CT_NS = "http://schemas.openxmlformats.org/package/2006/content-types"
COMMENTS_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/comments"
COMMENTS_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.comments+xml"


def qn(tag):
    return "{%s}%s" % (W, tag)


def para_text(p):
    return "".join(t.text or "" for t in p.iter(qn("t")))


def main():
    src, dst, spec_file = sys.argv[1], sys.argv[2], sys.argv[3]
    spec = json.load(open(spec_file, encoding="utf-8"))
    zin = zipfile.ZipFile(src)
    names = set(zin.namelist())

    root = etree.fromstring(zin.read("word/document.xml"))
    body = root.find(qn("body"))
    paragraphs = body.findall(".//" + qn("p"))

    matched = 0
    for item in spec:
        key, note = item["key"], item["note"]
        target = None
        for p in paragraphs:
            if key in para_text(p):
                target = p
                break
        if target is None:
            print("NO MATCH:", key)
            continue
        cid = matched
        matched += 1
        # commentRangeStart after pPr (if present), else at start
        first = target[0]
        pos = 1 if first is not None and first.tag == qn("pPr") else 0
        start = etree.Element(qn("commentRangeStart"))
        start.set(qn("id"), str(cid))
        target.insert(pos, start)
        end = etree.Element(qn("commentRangeEnd"))
        end.set(qn("id"), str(cid))
        target.append(end)
        run = etree.SubElement(target, qn("r"))
        ref = etree.SubElement(run, qn("commentReference"))
        ref.set(qn("id"), str(cid))

    # build comments.xml (one comment per annotation, multi-paragraph for newlines)
    comments_root = etree.Element(qn("comments"), nsmap={"w": W})
    for cid, item in enumerate(spec):
        c = etree.SubElement(comments_root, qn("comment"))
        c.set(qn("id"), str(cid))
        c.set(qn("author"), "审稿")
        c.set(qn("date"), "2026-12-09T00:00:00Z")
        for line in item["note"].split("\n"):
            p = etree.SubElement(c, qn("p"))
            r = etree.SubElement(p, qn("r"))
            t = etree.SubElement(r, qn("t"))
            t.text = line

    # content types
    ct = etree.fromstring(zin.read("[Content_Types].xml"))
    if not any(o.get("PartName") == "/word/comments.xml" for o in ct):
        ov = etree.SubElement(ct, "{%s}Override" % CT_NS)
        ov.set("PartName", "/word/comments.xml")
        ov.set("ContentType", COMMENTS_CT)

    # relationship
    rels = etree.fromstring(zin.read("word/_rels/document.xml.rels"))
    rel_xml = etree.tostring(rels).decode("utf-8")
    max_id = max((int(m) for m in re.findall(r'rId(\d+)', rel_xml)), default=0)
    rel = etree.SubElement(rels, "{%s}Relationship" % REL_NS)
    rel.set("Id", "rId%d" % (max_id + 1))
    rel.set("Type", COMMENTS_REL)
    rel.set("Target", "comments.xml")

    zout = zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED)
    for name in zin.namelist():
        data = zin.read(name)
        if name == "word/document.xml":
            data = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)
        elif name == "[Content_Types].xml":
            data = etree.tostring(ct, xml_declaration=True, encoding="UTF-8", standalone=True)
        elif name == "word/_rels/document.xml.rels":
            data = etree.tostring(rels, xml_declaration=True, encoding="UTF-8", standalone=True)
        zout.writestr(name, data)
    zout.writestr("word/comments.xml", etree.tostring(
        comments_root, xml_declaration=True, encoding="UTF-8", standalone=True))
    zout.close()
    zin.close()
    print("annotated=%d -> %s" % (matched, dst))


if __name__ == "__main__":
    main()
