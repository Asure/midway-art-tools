#!/usr/bin/env python3
"""x86refs — find code references to strings in BGTOOL.EXE (MZ, MS C large model) and disassemble around them.
   python3 tools/x86refs.py "COUNT MISMATCH"            list code locations referencing the string
   python3 tools/x86refs.py -d SEG:OFF [N]               disassemble N bytes at image seg:off (default 0x200)
"""
import struct, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_16

def load(path=__import__("os").path.join(__import__("os").path.dirname(__file__), "..", "bgtool", "BGTOOL.EXE")):
    d = open(path, "rb").read()
    sig, last, pages, nreloc, hdrpar, minalloc, maxalloc, ss, sp, csum, ip, cs, reloff, ovl = struct.unpack_from("<14H", d, 0)
    img = d[hdrpar * 16:]
    relocs = [struct.unpack_from("<HH", d, reloff + 4 * i) for i in range(nreloc)]     # (offset, segment)
    rpos = [seg * 16 + off for off, seg in relocs]                                      # image offsets of segment words
    return img, rpos, (cs, ip, ss, sp)

def refs(img, rpos, text):
    s = img.find(text.encode())
    out = []
    for p in rpos:
        seg = struct.unpack_from("<H", img, p)[0]
        for q in (p - 3, p + 2, p - 2, p + 3):          # push off ; push seg  /  mov dx,seg ; mov ax,off ...
            if q < 0: continue
            off = struct.unpack_from("<H", img, q)[0]
            if seg * 16 + off == s: out.append((p, seg, off)); break
    return s, out

def dis(img, start, n=0x200):
    md = Cs(CS_ARCH_X86, CS_MODE_16)
    for i in md.disasm(img[start:start + n], 0):
        yield start + i.address, i.bytes.hex(), i.mnemonic, i.op_str

if __name__ == "__main__":
    img, rpos, ent = load()
    if sys.argv[1] == "-d":
        seg, off = (int(x, 16) for x in sys.argv[2].split(":")); n = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x200
        for a, b, m, o in dis(img, seg * 16 + off, n): print("%05x  %-16s %s %s" % (a, b, m, o))
    else:
        s, rs = refs(img, rpos, sys.argv[1]); print("string at %#x; %d refs" % (s, len(rs)))
        for p, seg, off in rs: print("  reloc word at image %#x (code seg %04x:%04x)  -> string %04x:%04x" % (p, p >> 4, p & 15, seg, off))
