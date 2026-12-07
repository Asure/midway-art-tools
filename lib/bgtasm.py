#!/usr/bin/env python3
"""bgtasm — parse / rewrite the background-module tables (BGNDTBL.ASM) used by Midway games (MOD = background module).

    xHDRS:  .word w,h / .long bitaddr / .word dmactrl         (one 3-line group per image header)
    xBLKS:  .word flags / .word x,y / .word pal+hdr            first block; then repeated  .word flags,x,y,pal+hdr ... .word 0FFFFH
    xBMOD:  .word xsize,ysize,#blocks / .long xBLKS,xHDRS,xPALS
Block = (dma flags, x, y, palhdr): hdr = palhdr & 0x3FFF (1-based? see Module.hdr_index), palette bits in the top nibble(s).
"""
import re, sys

def num(t):
    t = t.strip().rstrip(',')
    return int(t[:-1], 16) if t.upper().endswith('H') else int(t, 0)

class Module:
    def __init__(self, name): self.name = name; self.xsize = self.ysize = 0; self.blks = []; self.hdrs = []; self.pals = ""; self.blks_lbl = self.hdrs_lbl = ""; self.span = None

class Asm:
    def __init__(self, path):
        self.path = path; self.lines = open(path, errors="replace").read().split("\n")
        self.labels = {}      # label -> line index of the label
        for i, ln in enumerate(self.lines):
            m = re.match(r'^([A-Za-z_][\w$]*):', ln)
            if m: self.labels[m.group(1)] = i
        self.hdr_cache = {}; self.modules = {}
        for i, ln in enumerate(self.lines):
            m = re.match(r'^(\w+)BMOD:', ln)
            if m: self.modules[m.group(1)] = self._module(m.group(1), i)

    def _words(self, s):
        s = s.split(';')[0]; return [num(t) for t in s.replace('.word', ' ').replace('\t', ' ').replace(',', ' ').split()]
    def _hdrs(self, label):
        """header groups: `.word w,h` / `.long addr` / optional `.word ctrl` (1 value); returns (w,h,addr,ctrl or None)"""
        if label in self.hdr_cache: return self.hdr_cache[label]
        i = self.labels[label] + 1; out = []; L = self.lines
        def kind(k):
            t = L[k].split(';')[0].strip() if k < len(L) else ''
            return t.split()[0] if t else ''
        while i + 1 < len(L):
            if kind(i) == '.word' and kind(i + 1) == '.long' and len(self._words(L[i])) == 2:
                w, h = self._words(L[i])[:2]; addr = num(L[i + 1].split('.long')[1].split(';')[0]); ctl = None; i += 2
                if kind(i) == '.word' and len(self._words(L[i])) == 1: ctl = self._words(L[i])[0]; i += 1
                out.append((w, h, addr, ctl))
            else: break
        self.hdr_cache[label] = out; return out
    def _blks(self, label):
        i = self.labels[label] + 1; ws = []
        while i < len(self.lines):
            ln = self.lines[i].split(';')[0].strip()
            if ln.startswith('.word'):
                w = self._words(ln); ws += w
                if 0xFFFF in w: break
            elif ln and not ln.startswith(('.', ';')): break
            i += 1
        ws = ws[:ws.index(0xFFFF)] if 0xFFFF in ws else ws
        return [tuple(ws[k:k + 4]) for k in range(0, len(ws) - 3, 4)]
    def _module(self, name, i):
        m = Module(name); xs, ys, n = self._words(self.lines[i + 1])[:3]; m.xsize, m.ysize, m.nblocks = xs, ys, n
        lab = [t.strip() for t in self.lines[i + 2].split('.long')[1].split(';')[0].split(',')]
        m.blks_lbl, m.hdrs_lbl, m.pals = lab
        m.blks = self._blks(m.blks_lbl); m.hdrs = self._hdrs(m.hdrs_lbl); m.bmod_line = i
        idx = [b[3] & 0x3FFF for b in m.blks]      # some tables count header index in units of 2 (8-byte headers)
        m.hdr_unit = 2 if idx and all(k % 2 == 0 for k in idx) and max(idx) >= len(m.hdrs) else 1
        return m

    def write_blocks(self, m, path=None):
        """Rewrite module m's BLKS table from m.blks (one `.word flags,x,y,palhdr` per line) and save."""
        i = self.labels[m.blks_lbl] + 1; j = i
        while j < len(self.lines) and '0FFFFH' not in self.lines[j].upper().split(';')[0]: j += 1
        new = ["\t.word\t0%XH,%d,%d,0%XH" % b for b in m.blks] + ["\t.word\t0FFFFH\t;End Marker"]
        self.lines[i:j + 1] = new
        open(path or self.path, "w").write("\n".join(self.lines))

if __name__ == "__main__":
    a = Asm(sys.argv[1])
    for n, m in a.modules.items():
        print("%-14s %dx%d blocks=%d(parsed %d) hdrs=%d  %s/%s/%s" % (n, m.xsize, m.ysize, m.nblocks, len(m.blks), len(m.hdrs), m.blks_lbl, m.hdrs_lbl, m.pals))
