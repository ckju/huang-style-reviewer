#!/usr/bin/env python
"""PDF -> page-anchored text for CJK papers (GBK simple fonts + CID fonts).

No third-party dependencies. Handles: plain objects, FlateDecode streams,
per-page font resources, Type0/CIDFontType2 with ToUnicode, simple TrueType
fonts with GBK single-byte encoding, Tj/TJ/'/\" operators, Td/TD/T*/Tm,
Form XObjects (recursed).

Usage: python pdf2md.py <input.pdf> [output.txt]
"""

import re
import sys
import zlib

WS = re.compile(rb"\s+")


def inflate(raw):
    if not raw:
        return b""
    try:
        return zlib.decompress(raw)
    except Exception:
        pass
    try:
        return zlib.decompressobj().decompress(raw)
    except Exception:
        return b""


def parse_objects(data):
    objs = {}
    head = re.compile(rb"(\d+)\s+(\d+)\s+obj\b")
    pos = 0
    while True:
        m = head.search(data, pos)
        if not m:
            break
        num = int(m.group(1))
        i = m.end()
        s = data.find(b"stream", i)
        e_obj = data.find(b"endobj", i)
        if s >= 0 and (e_obj < 0 or s < e_obj):
            k = s + 6
            if data[k:k + 2] == b"\r\n":
                k += 2
            elif data[k:k + 1] in (b"\n", b"\r"):
                k += 1
            e = data.find(b"endstream", k)
            if e < 0:
                e = len(data)
            objs[num] = (data[i:s], data[k:e])
            nxt = data.find(b"endobj", e)
            pos = nxt + 6 if nxt >= 0 else e
        else:
            end = e_obj if e_obj >= 0 else len(data)
            objs[num] = (data[i:end], None)
            pos = end + 6
    return objs


def as_text(b):
    return b.decode("latin-1", "replace")


REF = re.compile(r"(\d+)\s+\d+\s+R")


def obj_dict(objs, num):
    if num is None or num not in objs:
        return ""
    return as_text(objs[num][0])


def get_stream(objs, num, depth=0):
    if num not in objs or depth > 4:
        return b""
    d, s = objs[num]
    if s is None:
        return b""
    return inflate(s) if b"FlateDecode" in d else s


def resolve_dict(objs, raw, key):
    """Value of /Key: inline <<...>> text or the object number of a reference."""
    m = re.search(r"/" + key + r"\s*(\d+)\s+\d+\s+R", raw)
    if m:
        return as_text(objs[int(m.group(1))][0]) if int(m.group(1)) in objs else ""
    m = re.search(r"/" + key + r"\s*<<", raw)
    if not m:
        return ""
    start = m.end() - 2
    depth = 0
    for i in range(start, len(raw)):
        if raw.startswith("<<", i):
            depth += 1
        elif raw.startswith(">>", i):
            depth -= 1
            if depth == 0:
                return raw[start:i + 2]
    return raw[start:]


def hex_to_unicode(h):
    h = re.sub(r"\s+", "", h)
    if len(h) % 4:
        h = h.rjust((len(h) // 4 + 1) * 4, "0")
    out = []
    for i in range(0, len(h), 4):
        try:
            out.append(chr(int(h[i:i + 4], 16)))
        except ValueError:
            pass
    return "".join(out)


def parse_cmap(data):
    txt = as_text(data)
    cmap = {}
    for block in re.finditer(r"beginbfchar(.*?)endbfchar", txt, re.S):
        for m in re.finditer(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", block.group(1)):
            cmap[int(m.group(1), 16)] = hex_to_unicode(m.group(2))
    for block in re.finditer(r"beginbfrange(.*?)endbfrange", txt, re.S):
        for m in re.finditer(
            r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]+)>|\[(.*?)\])",
            block.group(1),
            re.S,
        ):
            lo = int(m.group(1), 16)
            hi = int(m.group(2), 16)
            if m.group(3) is not None:
                base = int(m.group(3), 16)
                width = max(1, len(m.group(3)) // 4)
                for k in range(min(hi - lo + 1, 65535)):
                    cmap[lo + k] = hex_to_unicode(format(base + k, "0%dx" % (width * 4)))
            else:
                for k, item in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", m.group(4))):
                    if lo + k > hi:
                        break
                    cmap[lo + k] = hex_to_unicode(item)
    return cmap


class Font(object):
    __slots__ = ("cmap", "mode")

    def __init__(self, cmap, mode):
        self.cmap = cmap
        self.mode = mode

    def decode(self, raw):
        if not raw:
            return ""
        if self.mode == "cmap2":
            out = []
            for i in range(0, len(raw) - 1, 2):
                code = (raw[i] << 8) | raw[i + 1]
                out.append(self.cmap.get(code, chr(code) if 32 <= code < 0xD800 else ""))
            return "".join(out)
        if self.mode == "cmap1":
            return "".join(self.cmap.get(b, chr(b) if 32 <= b < 0x7F else "") for b in raw)
        if self.mode == "ucs2":
            out = []
            for i in range(0, len(raw) - 1, 2):
                code = (raw[i] << 8) | raw[i + 1]
                out.append(chr(code) if 32 <= code < 0xD800 else "")
            return "".join(out)
        if self.mode == "gbk":
            try:
                return raw.decode("gbk", "ignore")
            except Exception:
                return ""
        return "".join(chr(b) if 32 <= b < 0x7F else "" for b in raw)


DEFAULT_FONT = Font({}, "gbk")


def font_from_obj(objs, num, cache):
    if num in cache:
        return cache[num]
    d = obj_dict(objs, num)
    is_type0 = "/Type0" in d
    cmap = {}
    tm = re.search(r"/ToUnicode\s+(\d+)\s+\d+\s+R", d)
    if tm:
        cmap = parse_cmap(get_stream(objs, int(tm.group(1))))
    enc = ""
    em = re.search(r"/Encoding\s*/([A-Za-z0-9#+.-]+)", d)
    if em:
        enc = em.group(1)
    if cmap and is_type0:
        mode = "cmap2"
    elif cmap:
        mode = "cmap1"
    elif is_type0 and "UCS2" in enc.upper():
        mode = "ucs2"
    elif is_type0:
        # GBK-EUC-H / GBK2K-H / GB-EUC-H: content bytes are already GBK
        mode = "gbk"
    else:
        mode = "gbk" if "GBK" in enc.upper() else "latin"
    f = Font(cmap, mode)
    cache[num] = f
    return f


def page_resource_dict(objs, page_d):
    res = resolve_dict(objs, page_d, "Resources")
    return res


def page_font_map(objs, page_d, cache, page_cache):
    res = page_resource_dict(objs, page_d)
    key = None
    m = re.search(r"/Resources\s+(\d+)\s+\d+\s+R", page_d)
    if m:
        key = int(m.group(1))
    if key is not None and key in page_cache:
        return page_cache[key]
    fonts = {}
    fdict = resolve_dict(objs, res, "Font") if res else ""
    for fm in re.finditer(r"/([A-Za-z0-9#+._-]+)\s+(\d+)\s+\d+\s+R", fdict or ""):
        name = fm.group(1).replace("#2D", "-").replace("#2B", "+").replace("#2E", ".")
        fonts[name] = font_from_obj(objs, int(fm.group(2)), cache)
    if key is not None:
        page_cache[key] = fonts
    return fonts


def page_xobject_map(objs, page_d):
    res = page_resource_dict(objs, page_d)
    xd = resolve_dict(objs, res, "XObject") if res else ""
    out = {}
    for m in re.finditer(r"/([A-Za-z0-9#+._-]+)\s+(\d+)\s+\d+\s+R", xd or ""):
        out[m.group(1).replace("#2D", "-")] = int(m.group(2))
    return out


# ------------------------------------------------------------------ pages

def page_order(objs):
    root = None
    for num, (d, _s) in objs.items():
        dt = as_text(d)
        if "/Catalog" in dt:
            root = num
            break
    order = []

    def walk(num, depth=0):
        if depth > 15 or num not in objs or len(order) > 5000:
            return
        dt = as_text(objs[num][0])
        if re.search(r"/Type\s*/Page\b", dt) and "/Kids" not in dt:
            order.append(num)
            return
        kids = re.search(r"/Kids\s*\[(.*?)\]", dt, re.S)
        if kids:
            for km in REF.finditer(kids.group(1)):
                walk(int(km.group(1)), depth + 1)

    if root is not None:
        pm = re.search(r"/Pages\s+(\d+)\s+\d+\s+R", as_text(objs[root][0]))
        if pm:
            walk(int(pm.group(1)))
    if not order:
        order = sorted(
            n for n, (d, _s) in objs.items() if re.search(r"/Type\s*/Page\b", as_text(d))
        )
    return order


TOKEN = re.compile(
    rb"(?P<ws>\s+)"
    rb"|(?P<comment>%[^\r\n]*)"
    rb"|(?P<name>/[^\s/\[\]<>(){}%]*)"
    rb"|(?P<hex><[0-9A-Fa-f\s]*>)"
    rb"|(?P<str>\((?:\\[\s\S]|[^\\()])*\))"
    rb"|(?P<arr>[\[\]])"
    rb"|(?P<num>[-+]?(?:\d+\.?\d*|\.\d+))"
    rb"|(?P<op>[A-Za-z'\"*]+)"
)


def unescape(raw):
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):
            n = raw[i + 1]
            simple = {0x6E: 10, 0x72: 13, 0x74: 9, 0x62: 8, 0x66: 12}
            if n in simple:
                out.append(simple[n])
                i += 2
                continue
            if 0x30 <= n <= 0x37:
                m = re.match(rb"[0-7]{1,3}", raw[i + 1:i + 4])
                out.append(int(m.group(0), 8) & 0xFF)
                i += 1 + len(m.group(0))
                continue
            out.append(n)
            i += 2
            continue
        out.append(c)
        i += 1
    return bytes(out)


def decode_string(kind, val, font):
    if kind == "hex":
        raw = bytes.fromhex(re.sub(r"[^0-9A-Fa-f]", "", val.decode("latin-1")))
    else:
        body = val
        if body.startswith(b"(") and body.endswith(b")"):
            body = body[1:-1]
        raw = unescape(body)
    return font.decode(raw)


def extract_content(data, fonts, xobjects, objs, out, font_cache=None, page_font_cache=None, depth=0, visited=None):
    if depth > 8:
        return
    if font_cache is None:
        font_cache = {}
    if page_font_cache is None:
        page_font_cache = {}
    if visited is None:
        visited = set()
    font = DEFAULT_FONT
    pending = []
    last_y = None
    for m in TOKEN.finditer(data):
        kind = m.lastgroup
        if kind in ("ws", "comment", "name"):
            pending.append((kind, m.group(kind)))
            continue
        if kind in ("hex", "str", "num", "arr"):
            pending.append((kind, m.group(kind)))
            continue
        op = m.group(kind).decode("latin-1", "replace")
        nums = []
        if op in ("Td", "TD", "Tm", "cm"):
            try:
                nums = [float(v) for k, v in pending if k == "num"]
            except ValueError:
                nums = []
        if op == "Tf":
            names = [v for k, v in pending if k == "name"]
            if names:
                key = names[-1].decode("latin-1", "replace").lstrip("/")
                key = key.replace("#2D", "-").replace("#2B", "+").replace("#2E", ".")
                font = fonts.get(key, DEFAULT_FONT)
        elif op in ("Tj", "TJ"):
            for k, v in pending:
                if k in ("hex", "str"):
                    out.append(decode_string(k, v, font))
        elif op in ("Td", "TD"):
            if len(nums) >= 2:
                ty, tx = nums[-1], nums[-2]
                if abs(ty) > 4.0 or tx < -30.0:
                    out.append("\n")
        elif op == "Tm":
            if len(nums) >= 6:
                y = nums[-1]
                if last_y is None or abs(y - last_y) > 4.0:
                    out.append("\n")
                last_y = y
        elif op == "T*":
            out.append("\n")
        elif op in ("'", '"'):
            for k, v in pending:
                if k in ("hex", "str"):
                    out.append(decode_string(k, v, font))
            out.append("\n")
        elif op == "Do":
            names = [v for k, v in pending if k == "name"]
            if names:
                nm = names[-1].decode("latin-1", "replace").lstrip("/").replace("#2D", "-")
                num = xobjects.get(nm)
                if num is not None and num not in visited:
                    visited.add(num)
                    sub = get_stream(objs, num)
                    fd = obj_dict(objs, num)
                    sf, sx = fonts, xobjects
                    if "/Resources" in fd:
                        sf = page_font_map(objs, fd, font_cache, page_font_cache) or fonts
                        sx = page_xobject_map(objs, fd) or xobjects
                    if sub:
                        extract_content(sub, sf, sx, objs, out, font_cache, page_font_cache, depth + 1, visited)
        pending = []
    return out


def extract_page(objs, page_num, font_cache, page_font_cache):
    dt = obj_dict(objs, page_num)
    refs = []
    cm = re.search(r"/Contents\s*(\[.*?\]|\d+\s+\d+\s+R)", dt, re.S)
    if cm:
        refs = [int(r) for r in REF.findall(cm.group(1))]
    chunks = [get_stream(objs, r) for r in refs]
    data = b"\n".join(c for c in chunks if c)
    if not data:
        return ""
    fonts = page_font_map(objs, dt, font_cache, page_font_cache)
    xobjs = page_xobject_map(objs, dt)
    out = []
    extract_content(data, fonts, xobjs, objs, out, font_cache, page_font_cache)
    text = "".join(out)
    text = text.replace("\u0000", "").replace("\ufffd", "")
    # Many CNKI-style PDFs typeset ASCII as fullwidth forms (２０２２, Ｖｏｌ．),
    # which breaks year/abbreviation search; fold them back to ASCII.
    text = "".join(chr(ord(c) - 0xFEE0) if 0xFF01 <= ord(c) <= 0xFF5E else c for c in text)
    text = re.sub(r"[ \t]+", " ", text)
    # Journal PDFs position every glyph absolutely, so geometry yields one
    # token per line; rebuild sentences from punctuation instead.
    text = re.sub(r"\s*\n\s*", "", text)
    text = re.sub(r"([。；！？])", r"\1\n", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def main():
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else None
    data = open(src, "rb").read()
    objs = parse_objects(data)
    pages = page_order(objs)
    font_cache = {}
    page_font_cache = {}
    parts = []
    for idx, p in enumerate(pages, 1):
        t = extract_page(objs, p, font_cache, page_font_cache)
        parts.append("<!-- p.%d -->\n%s" % (idx, t))
    out = "\n\n".join(parts)
    if dst:
        with open(dst, "w", encoding="utf-8") as f:
            f.write(out)
        sys.stderr.write("pages=%d chars=%d -> %s\n" % (len(pages), len(out), dst))
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
