"""bgtbdd — Midway .BDD (image+palette container) / .BDB (object placement list) loader + placement on BGT.OUT.

Formats (as read by midway-bddtool's bddview.c):
  BDD: line "<count>"; then per image: ascii line "<idx hex> <w> <h> <flags>\\n" + w*h 8-bit pixels (unpadded);
       then per palette: ascii line "<NAME> <n>\\n" + n little-endian 15-bit RGB words.
  BDB: line "<name> <world_w> <world_h> <max_depth> <num_modules> <num_pals> <num_objs>", <num_modules> module lines,
       then one object per line "<wx hex> <depth> <sy> <image idx hex> <palette idx>"; wx bit4 = hflip, bit5 = vflip,
       wx>>8 = parallax layer (draw order), depth = horizontal position, sy = screen Y.
"""
import os, struct

class BImg: pass

class BddLib:
    """Duck-types bgtimg.Lib so bgtimg.Downloader can download its images (one entry per (image, palette) pair)."""
    def __init__(self, path):
        self.path = path; d = open(path, 'rb').read(); pos = d.index(b'\n') + 1
        self.raw = {}; self.pals = []
        def line():
            nonlocal pos
            e = d.index(b'\n', pos); s = d[pos:e].decode('latin1').strip(); pos = e + 1; return s
        while pos < len(d):
            save = pos; ln = line()
            if not ln: continue
            t = ln.split()
            if len(t) == 4 and all(_hex(x) for x in t):
                idx, w, h, fl = int(t[0], 16), int(t[1]), int(t[2]), int(t[3])
                if w <= 0 or h <= 0 or pos + w * h > len(d): pos = save; break
                self.raw[idx] = (w, h, fl, d[pos:pos + w * h]); pos += w * h
            else: pos = save; break
        while pos < len(d):                       # palettes
            ln = line()
            if not ln: continue
            t = ln.split()
            if len(t) != 2 or not t[1].isdigit(): break
            n = int(t[1]); self.pals.append((t[0], n, d[pos:pos + 2 * n])); pos += 2 * n
        self.images = []; self._map = {}
    def image(self, idx, pal, flip=0):
        """flip: bit0 = mirror horizontally, bit1 = vertically (pixels are mirrored on the host - no GSP flip flag needed)"""
        key = (idx, pal, flip)
        if key not in self._map:
            w, h, fl, px = self.raw[idx]; im = BImg(); im.flip = flip
            im.w, im.h, im.anix, im.aniy, im.pal, im.name = w, h, 0, 0, pal, "%X/p%d%s" % (idx, pal, "hv"[0:0] + ("h" if flip & 1 else "") + ("v" if flip & 2 else ""))
            im.index = len(self.images); im.src = idx; self.images.append(im); self._map[key] = im
        return self._map[key]
    def pixels(self, im):
        w, h, fl, px = self.raw[im.src]; w4 = (w + 3) & ~3; f = getattr(im, 'flip', 0)
        rows = [px[y * w:(y + 1) * w] for y in range(h)]
        if f & 1: rows = [r[::-1] for r in rows]
        if f & 2: rows.reverse()
        return b''.join(r + bytes(w4 - w) for r in rows)
    def palette(self, n):                         # BDB palette index n (0-based, file order)
        name, cnt, data = self.pals[n]; return cnt, data

def _hex(s):
    try: int(s, 16); return True
    except ValueError: return False

def find_sibling(path, ext):
    d, f = os.path.split(path); stem = os.path.splitext(f)[0].lower()
    for g in os.listdir(d or '.'):
        if os.path.splitext(g)[0].lower() == stem and g.lower().endswith(ext): return os.path.join(d, g)

class Bdb:
    def __init__(self, path):
        self.path = path; L = open(path).read().splitlines()
        h = L[0].split(); self.name, self.world_w, self.world_h, self.max_depth, nmod, self.npal, self.nobj = h[0], *map(int, h[1:7])
        self.modules = L[1:1 + nmod]; self.objs = []
        for ln in L[1 + nmod:]:
            t = ln.split()
            if len(t) >= 5: self.objs.append(dict(wx=int(t[0], 16), depth=int(t[1]), sy=int(t[2]), ii=int(t[3], 16), pal=int(t[4])))
        self.objs.sort(key=lambda o: (o['wx'] >> 8) & 255)      # parallax layer order (stable)

def place_bdb(b, dl, bdb_path, scrollx=0, scrolly=0, z=0x8000, log=print, flips=True):
    """Download the BDD next to the BDB and create/stick every BDB object at screen (depth-scrollx, sy)."""
    import struct as st, bgtool
    bdb = Bdb(bdb_path); bddp = find_sibling(bdb_path, '.bdd')
    if not bddp: raise SystemExit("no matching .BDD for " + bdb_path)
    lib = BddLib(bddp); n = 0
    log("%s: %d images, %d palettes, %d objects (world %dx%d)" % (os.path.basename(bddp), len(lib.raw), len(lib.pals), len(bdb.objs), bdb.world_w, bdb.world_h))
    for o in bdb.objs:
        if o['ii'] not in lib.raw or o['pal'] >= len(lib.pals): log("  skip object", o); continue
        im = lib.image(o['ii'], o['pal']); hdr = dl.image(lib, im)
        sc = 0.5 * 65536 / z      # on-screen scale of an object at depth z (1:1 at Z=0.5)
        w, h = im.w * sc, im.h * sc
        hf, vf = flips and (o['wx'] & 0x10), flips and (o['wx'] & 0x20)
        # a flipped object is mirrored about its anchor, so create it at the far edge, then toggle the flag (object must be selected)
        sx = (o['depth'] - scrollx) * sc + (w if hf else 0); sy = (o['sy'] - scrolly) * sc + (h if vf else 0)
        x, y = bgtool.px_to_world(sx, sy, z); b.call("SET_CURSOR_WRLD", x, y, z)
        rep, _ = b.raw_call(16, st.pack('<IIH', hdr, 0, 0))
        if rep != 1: log("  OBJECT_CREATE failed for", o, rep); continue
        b.call("STICK_CUR_OBJ", 0, 0, 0)
        if hf or vf:
            if b.call("SELECT_OBJECT", 1)[1][0]:
                if hf: b.call("TOGGLE_FLAG", 6)     # HFLP
                if vf: b.call("TOGGLE_FLAG", 7)     # VFLP
            else: log("  could not select object for flip", o)
        n += 1
    log("placed %d objects" % n); return bdb, lib
