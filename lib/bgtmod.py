#!/usr/bin/env python3
"""bgtmod — live background-module (MOD) viewer/editor: renders a module of a BGNDTBL.ASM in BGT.OUT/MAME and
follows edits of the .ASM file in real time (moves, palette/flag changes, added/removed blocks).

    python3 bgtmod.py BGNDTBL.ASM [MODULE] [--scroll X Y] [--bdd FILE.BDD] [--bdb FILE.BDB] [--once SNAP.png] [--pan PX [PY]] [--edit]
(viewport: modules wider than the 400px screen are scrolled with the GSP scroll register; in watch mode LEFT/RIGHT/UP/DOWN pan, SHIFT = x8)

No MODULE: list the modules. Block = `.word flags,x,y,palhdr`: flags = DMA ctrl word (hi byte = parallax layer, 0x10/0x20 H/V flip,
low nibble = palette index), x,y = pixels from the module's top-left, palhdr & 0x3FFF = header index (0-based) into the module's HDRS
table (w,h,address,ctrl). Pixel data is taken from the module's .BDD (found next to the ASM via the .BDB with the same module name):
header -> BDD image by (offset,size) match against the BDB objects, else by size.
Edit the .ASM in any editor and save: changed blocks are moved/recreated on the board within ~0.3 s.
"""
import glob, os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bgtool, bgtimg, bgtbdd, bgtasm, bgtuni

class Placed:
    def __init__(self, blk, ii, w, h, sx, sy, ptr): self.blk, self.ii, self.w, self.h, self.sx, self.sy, self.ptr = blk, ii, w, h, sx, sy, ptr; self.seq = 0

def find_sources(asmpath, mod, bdd=None, bdb=None):
    d = os.path.dirname(os.path.abspath(asmpath)); best = None
    cands = glob.glob(os.path.join(d, "*.[bB][dD][bB]")) + glob.glob(os.path.join(d, "[iI][mM][gG]", "*.[bB][dD][bB]")) + glob.glob(os.path.join(d, "..", "[iI][mM][gG]", "*.[bB][dD][bB]"))
    for p in ([bdb] if bdb else cands):
        try: b = bgtbdd.Bdb(p)
        except Exception: continue
        names = [os.path.splitext(os.path.basename(p))[0].upper()] + [m.split()[0].upper() for m in b.modules]
        if mod.upper() in names or mod.upper() + "BMOD" in names: best = (p, b); break
    dd = bdd or (bgtbdd.find_sibling(best[0], ".bdd") if best else None)
    return best, dd

class ModView:
    def __init__(self, b, asm, mod, bdd, bdb, scroll=(0, 0)):
        self.b, self.dl, self.asm, self.name = b, bgtimg.Downloader(b), asm, mod
        self.oid = 0; self.panx = self.pany = 0; self.seq = 0; self.live = []; self.lib = bgtbdd.BddLib(bdd); self.bdb = bdb; self.scroll = scroll; self.placed = []
        self.z = 0x8000; self.sc = 0.5 * 65536 / self.z
        m = asm.modules[mod]
        self.map = self.build_map(m)

    def find_origin(self, m):
        """a BDB may hold several modules: find the offset (ox,oy) at which the most of this module's blocks coincide with BDB objects of the same image size"""
        if not self.bdb or not m.blks: return 0, 0
        objs = [(o['depth'], o['sy'], self.lib.raw.get(o['ii'])) for o in self.bdb.objs]
        objs = [(d, y, im[0], im[1]) for d, y, im in objs if im]
        have = {(d, y, w, h) for d, y, w, h in objs}
        def hdr(blk):
            k = (blk[3] & 0x3FFF) // m.hdr_unit; return m.hdrs[k][:2] if k < len(m.hdrs) else None
        b0 = m.blks[0]; h0 = hdr(b0); best = (-1, 0, 0)
        for d, y, w, h in objs:
            if h0 and (w, h) != tuple(h0): continue
            ox, oy = d - b0[1], y - b0[2]
            n = sum(1 for bk in m.blks if hdr(bk) and (bk[1] + ox, bk[2] + oy, *hdr(bk)) in have)
            if n > best[0]: best = (n, ox, oy)
        return best[1], best[2]

    def build_map(self, m):
        """header index -> BDD image index"""
        hm = {}
        if self.bdb:
            self.ox, self.oy = self.find_origin(m)
            for (fl, x, y, ph) in m.blks:
                h = (ph & 0x3FFF) // m.hdr_unit
                if h in hm or h >= len(m.hdrs): continue
                w, hh = m.hdrs[h][:2]
                for o in self.bdb.objs:
                    im = self.lib.raw.get(o['ii'])
                    if im and im[0] == w and im[1] == hh and o['depth'] - self.ox == x and o['sy'] - self.oy == y: hm[h] = o['ii']; break
        self.unmapped = [h for h in range(len(m.hdrs)) if h not in hm]
        for h, hd in enumerate(m.hdrs):
            if h not in hm:
                hm[h] = next((k for k, v in sorted(self.lib.raw.items()) if v[0] == hd[0] and v[1] == hd[1]), None)
        return hm

    # ---- board operations ----
    def geom(self, blk, m):
        fl, x, y, ph = blk; h = (ph & 0x3FFF) // m.hdr_unit; w_, h_ = m.hdrs[h][:2]; return fl, x, y, h, w_, h_
    def _cursor(self, sx, sy): X, Y = bgtool.px_to_world(sx, sy, self.z); self.b.call("SET_CURSOR_WRLD", X, Y, self.z)
    def create(self, blk, m):
        """create a block at its true top-left; H/V flips are baked into the pixel data on the host (the GSP flip flag needs a selected object and
        proved unreliable); the block is tagged with an OID when it is on screen so it can be found again by hovering"""
        fl, x, y, h, w, hh = self.geom(blk, m); ii = self.map.get(h)
        if ii is None or h >= len(m.hdrs): print("  no image for header", h); return None
        pal = fl & 0xF
        if pal >= len(self.lib.pals): print("  palette %d missing" % pal); pal = 0
        im = self.lib.image(ii, pal, (1 if fl & 0x10 else 0) | (2 if fl & 0x20 else 0)); hdr = self.dl.image(self.lib, im)
        sx, sy = x - self.scroll[0], y - self.scroll[1]
        self.oid = self.oid % 254 + 1; self.seq += 1; p = Placed(blk, ii, w, hh, sx, sy, self.oid); p.seq = self.seq
        self._cursor(sx, sy)
        rep, _ = self.b.raw_call(16, struct.pack('<IIH', hdr, 0, 0))
        if rep != 1: print("  OBJECT_CREATE failed", rep); return None
        self.b.call("STICK_CUR_OBJ", 0, 0, 0); self.live.append(p)
        pts = [] if os.environ.get('BGT_NOTAG') else self.hover_points(p)
        tagged = False
        for pt in pts:
            self._cursor(*pt)
            if self.b.call("SELECT_OBJECT", 1)[1][0] and self.b.call("GET_CUR_OID")[1][0] & 0xFF == 0: self.b.call("SET_CUR_OID", p.ptr); tagged = True
            self.b.call("RESTORE_CUROBJ")
            if tagged: break
        if not tagged: p.ptr = 0      # off screen / fully covered: cannot be hovered until panned and reloaded
        return p
    def hover_points(self, p, shift=(0, 0)):
        """screen points inside block p that no later-created block covers (SELECT_OBJECT only returns the topmost object)"""
        above = [q for q in self.live if q.seq > p.seq and q is not p]; pts = []
        for fy_ in (.5, .25, .75, .1, .9, .4, .6):
            for fx_ in (.5, .25, .75, .1, .9, .4, .6):
                cx, cy = int(p.sx + shift[0] + p.w * fx_), int(p.sy + shift[1] + p.h * fy_)
                if 0 <= cx < 400 and 0 <= cy < 254 and not any(q.sx <= cx < q.sx + q.w and q.sy <= cy < q.sy + q.h for q in above): pts.append((cx, cy))
        return pts[:12]
    def select(self, p):
        """hover points of the block until the topmost object under the cursor carries p's OID"""
        if not p.ptr: return False
        for pt in self.hover_points(p):
            self._cursor(*pt)
            if self.b.call("SELECT_OBJECT", 1)[1][0] and self.b.call("GET_CUR_OID")[1][0] & 0xFF == p.ptr: return True
            self.b.call("RESTORE_CUROBJ")
        return False
    def delete(self, p):
        ok = self.select(p) and self.b.call("DELETE_CUR_OBJ", 0)[0] == 1
        self.b.call("RESTORE_CUROBJ")
        if ok and p in self.live: self.live.remove(p)
        return ok
    def move(self, p, blk, m):
        fl, x, y, h, w, hh = self.geom(blk, m); sx, sy = x - self.scroll[0], y - self.scroll[1]
        if not self.select(p): return False
        self._cursor(sx, sy); self.b.call("STICK_CUR_OBJ", 0, 0, 0)
        self.b.call("RESTORE_CUROBJ"); p.sx, p.sy, p.blk = sx, sy, blk; return True

    def load(self):
        """create every block in draw order (flags high byte = parallax layer, ascending; ASM order within a layer) - the GSP stacks by creation order"""
        m = self.asm.modules[self.name]; placed = [None] * len(m.blks)
        for k in sorted(range(len(m.blks)), key=lambda k: (m.blks[k][0] >> 8, k)): placed[k] = self.create(m.blks[k], m)
        self.placed = [p for p in placed if p]
        print("module %s: %d blocks placed (%d selectable); origin in BDB %s; headers matched by size only: %d" % (self.name, len(m.blks), sum(1 for p in self.placed if p and p.ptr), (self.ox, self.oy), len(self.unmapped)))

    def sync(self, newasm):
        """bring the board in line with a re-parsed ASM: sequence-diff the block lists, keep equal blocks, move/recreate/add/remove the rest"""
        import difflib
        self.asm = newasm; m = newasm.modules[self.name]; old = self.placed; new = m.blks; out = []
        stats = dict(kept=0, moved=0, redone=0, added=0, removed=0); self.map = self.build_map(m)
        oldblks = [p.blk for p in old]
        todo = []          # creations are deferred until all removals/moves are done (old blocks stay hoverable)
        for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, oldblks, new, autojunk=False).get_opcodes():
            if tag == 'equal': out += old[i1:i2]; stats['kept'] += i2 - i1; continue
            olds, news = list(old[i1:i2]), list(new[j1:j2])
            for bk in news:
                same = next((p for p in olds if p.blk[0] == bk[0] and p.blk[3] == bk[3]), None)     # same look -> a move
                if same:
                    olds.remove(same)
                    if same.ptr and self.move(same, bk, m): out.append(same); stats['moved'] += 1; continue
                    if same.ptr and not self.delete(same): print("  warning: could not move/remove block", same.blk); out.append(same); continue
                    todo.append((bk, 'redone')); continue
                todo.append((bk, 'added'))
            for p in olds:
                if p.ptr and self.delete(p): stats['removed'] += 1
                else: print("  warning: could not remove block %s (covered/off-screen); restart to rebuild" % (p.blk,)); out.append(p)
        for bk, kind in sorted(todo, key=lambda t: t[0][0] >> 8):
            q = self.create(bk, m)
            if q: out.append(q); stats[kind] += 1
        self.placed = out; print("sync:", stats); return stats

    def pan(self, px, py=0):
        """scroll the whole module viewport (GSP SET_SCROLL: units = px/2 at Z 0.5; positive moves the view right)"""
        self.panx, self.pany = px, py; self.b.call("SET_SCROLL", int(px / 2 * 65536), int(py / 2 * 65536))

    # ---- interactive editing (board -> ASM) ----
    def block_at(self, px, py):
        """index of the topmost block under screen point (px,py): hover + OID"""
        self._cursor(px, py); r = self.b.call("SELECT_OBJECT", 1)[1]
        oid = self.b.call("GET_CUR_OID")[1][0] & 0xFF if r and r[0] else None
        self.b.call("RESTORE_CUROBJ")
        for k in range(len(self.placed) - 1, -1, -1):
            if self.placed[k].ptr == oid and oid: return k
        return None
    def edit(self, k, dx=0, dy=0, dpal=0, flip=0):
        """change block k of the module (dx,dy pixels, palette delta, flip bit 0x10/0x20) on the board and in the in-memory ASM"""
        m = self.asm.modules[self.name]; fl, x, y, ph = m.blks[k]
        if dpal: fl = (fl & ~0xF) | ((fl + dpal) % len(self.lib.pals) & 0xF)
        fl ^= flip; nb = (fl, x + dx, y + dy, ph); p = self.placed[k]
        if not (dpal or flip):
            ok = self.move(p, nb, m)
        else:
            self.delete(p); q = self.create(nb, m); ok = q is not None
            if q: self.placed[k] = q
        if ok: m.blks[k] = nb
        return ok
    def save(self, path=None):
        self.asm.write_blocks(self.asm.modules[self.name], path)

def interactive(b, v):
    """keys: arrows move cursor (SHIFT=8px); ENTER pick block / drop; with a block picked: arrows move it, Q/W palette, F hflip, G vflip;
    DEL none; S save into the .ASM; ESC quit"""
    prev = set(); cx, cy = 200, 127; picked = None; last = 0
    print("keys: arrows=cursor ENTER=pick/drop  picked: arrows move, Q/W palette, F hflip, G vflip   S=save into the ASM  ESC=quit")
    while True:
        try: keys = set(b._tx("KEYS").split())
        except Exception: print("MAME closed"); return
        new = keys - prev; prev = keys; step = 8 if "LSHIFT" in keys else 1
        if "ESC" in new: return
        d = [(k_, dx, dy) for k_, dx, dy in (("LEFT", -1, 0), ("RIGHT", 1, 0), ("UP", 0, -1), ("DOWN", 0, 1)) if k_ in keys]
        if picked is None:
            for _, dx, dy in d: cx = min(max(cx + dx * step, 0), 399); cy = min(max(cy + dy * step, 0), 253)
            if d: v._cursor(cx, cy)
            if "ENTER" in new:
                picked = v.block_at(cx, cy); v._cursor(cx, cy)
                print("picked block", picked, v.asm.modules[v.name].blks[picked] if picked is not None else "(none)")
        else:
            for _, dx, dy in d:
                if v.edit(picked, dx * step, dy * step): cx += dx * step; cy += dy * step
            if "W" in new: v.edit(picked, dpal=1)
            if "Q" in new: v.edit(picked, dpal=-1)
            if "F" in new: v.edit(picked, flip=0x10)
            if "G" in new: v.edit(picked, flip=0x20)
            if "ENTER" in new: print("dropped", v.asm.modules[v.name].blks[picked]); picked = None
        if "S" in new: v.save(); print("saved", v.asm.path)
        time.sleep(0.04)

def main(argv):
    if not argv: print(__doc__); return
    scroll = (0, 0); bdd = bdb = snap = None; args = []; i = 0; edit = False; pan = (0, 0)
    while i < len(argv):
        a = argv[i]
        if a == "--scroll": scroll = (int(argv[i + 1]), int(argv[i + 2])); i += 3; continue
        if a == "--bdd": bdd = argv[i + 1]; i += 2; continue
        if a == "--bdb": bdb = argv[i + 1]; i += 2; continue
        if a == "--once": snap = argv[i + 1]; i += 2; continue
        if a == "--edit": edit = True; i += 1; continue
        if a == "--pan": pan = (int(argv[i + 1]), int(argv[i + 2]) if i + 2 < len(argv) and argv[i + 2].lstrip("-").isdigit() else 0); i += 3 if i + 2 < len(argv) and argv[i + 2].lstrip("-").isdigit() else 2; continue
        args.append(a); i += 1
    asmp = os.path.expanduser(args[0]); asm = bgtasm.Asm(asmp)
    if len(args) < 2:
        for n, m in asm.modules.items(): print("%-14s %dx%d  %d blocks, %d headers" % (n, m.xsize, m.ysize, len(m.blks), len(m.hdrs)))
        return
    mod = next((n for n in asm.modules if n.upper() == args[1].upper()), None)
    if not mod: raise SystemExit("no module %s" % args[1])
    found, bddp = find_sources(asmp, mod, bdd, bdb)
    if not bddp: raise SystemExit("no .BDD found for %s (use --bdd/--bdb)" % mod)
    print("module %s  bdb=%s bdd=%s" % (mod, found and found[0], bddp))
    proc = bgtool.launch(); b = bgtool.connect()
    try:
        time.sleep(2.0); v = ModView(b, asm, mod, bddp, found[1] if found else None, scroll); v.load()
        if pan != (0, 0): v.pan(*pan)
        if snap: time.sleep(0.6); b.snap(snap); return
        if edit: interactive(b, v); return
        print("watching %s — edit & save the .ASM; Ctrl-C to quit" % asmp); mt = os.path.getmtime(asmp)
        while True:
            time.sleep(0.05)
            try: keys = set(b._tx("KEYS").split())
            except Exception: print("MAME closed"); return
            st = 32 if "LSHIFT" in keys else 4; dx = (("RIGHT" in keys) - ("LEFT" in keys)) * st; dy = (("DOWN" in keys) - ("UP" in keys)) * st
            if dx or dy: v.pan(v.panx + dx, v.pany + dy)
            if os.path.getmtime(asmp) != mt:
                time.sleep(0.1); mt = os.path.getmtime(asmp)
                try: v.sync(bgtasm.Asm(asmp))
                except Exception as e: print("reload failed:", e)
    except KeyboardInterrupt: pass
    finally:
        try: b.quit(); proc.wait(timeout=10)
        except Exception: proc.kill()

if __name__ == "__main__": main(sys.argv[1:])
