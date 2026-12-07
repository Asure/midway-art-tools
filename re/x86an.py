#!/usr/bin/env python3
"""x86an — annotated 16-bit disassembly of BGTOOL.EXE: x86an.py START END  (image offsets, hex). DGROUP strings are shown."""
import struct, sys
sys.path.insert(0, __file__.rsplit('/', 1)[0]); import x86refs as X
img, rpos, ent = X.load(); DS = 0x20900
def cstr(off):
    p = DS + off
    if 0 <= off < 0x8000 and 32 <= img[p] < 127:
        e = img.find(b'\0', p); s = img[p:e]
        if 3 <= len(s) < 70 and all(32 <= c < 127 or c in (10, 9) for c in s): return s.decode()
lo, hi = int(sys.argv[1], 16), int(sys.argv[2], 16)
fars = {}
for a, b, m, o in X.dis(img, lo, hi - lo):
    note = ""
    if m in ("push", "mov") and o and ("0x" in o):
        try:
            v = int(o.split(",")[-1].strip(), 16) if m == "mov" else int(o, 16); s = cstr(v)
            if s: note = '   ; "%s"' % s
        except ValueError: pass
    if m == "call" and "0x" in o and ":" in o: note = "   ; far call"
    print("%05x  %-14s %-6s %s%s" % (a, b, m, o, note))
