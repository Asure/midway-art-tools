#!/usr/bin/env python3
"""bgtedit — keyboard editor for BGT.OUT running in MAME (stand-in for BGTOOL's editing UI).

    python3 bgtedit.py LIB.IMG [scene.txt]            edit a scene built from a WIMP .IMG library
    python3 bgtedit.py FILE.BDB [scrollx scrolly]     edit a Midway .BDB background (images/palettes from its .BDD)

Keys (focus the MAME window; the editor polls it):
  arrows          move the cursor 1 px (hold SHIFT: 8 px)          PGUP/PGDN  cursor Z (IMG scenes only)
  TAB             next image (IMG library or BDD image)             Q  previous palette (BDB mode)  W  next palette
  SPACE           place the current image at the cursor
  ENTER           pick up the object under the cursor / drop it at the cursor (move)
  F / G           choose a flag (GRND ENEMY 2XSCL BLOCK PORTAL NOSCL HFLP VFLP NOVEC DANIM DAMAGE 1SHOT NOPXSCN) / toggle it on the object under the cursor
  DEL             delete the object under the cursor
  S               save (scene.txt, or the .BDB file with a .bak copy)
  ESC             quit
Scene files are text ("img PATH IDX px SX SY Z"), loadable with `bgtool.py ... scene FILE`.

GSP editing model (found by experiment): the cursor hover selects (SELECT_OBJECT 1 = topmost object under the cursor),
STICK_CUR_OBJ moves the selected object to the cursor, DELETE_CUR_OBJ deletes it, new objects follow the cursor until stuck.
"""
import os, shutil, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bgtool, bgtimg, bgtbdd, bgtuni

class Entry:
    def __init__(self, lib, im, sx, sy, z, bdb=None):
        self.lib, self.im, self.sx, self.sy, self.z, self.bdb = lib, im, sx, sy, z, bdb
    def contains(self, px, py):
        sc = 0.5 * 65536 / self.z; w, h = self.im.w * sc, self.im.h * sc
        return self.sx <= px < self.sx + w and self.sy <= py < self.sy + h

class Editor:
    def __init__(self, b, path, extra):
        self.b, self.dl = b, bgtimg.Downloader(b)
        self.entries = []; self.picked = None; self.sx, self.sy, self.z = 200, 130, 0x8000
        self.bdb = None; self.scrollx = self.scrolly = 0; self.flagi = 0; self.flagmsg = ""
        path = os.path.expanduser(path)
        if path.lower().endswith(".bdb"):
            self.bdb = bgtbdd.Bdb(path); self.bdb_path = path
            if extra: self.scrollx = int(extra[0]); self.scrolly = int(extra[1]) if len(extra) > 1 else 0
            self.lib = bgtbdd.BddLib(bgtbdd.find_sibling(path, ".bdd")); self.lib.file = self.lib.path
            self.bddidx = sorted(self.lib.raw); self.idx = 0; self.pal = 0
            for o in self.bdb.objs:
                if o['ii'] in self.lib.raw and o['pal'] < len(self.lib.pals):
                    self.place(self.lib.image(o['ii'], o['pal']), o['depth'] - self.scrollx, o['sy'] - self.scrolly, self.z, dict(o))
            self.savefile = path
        else:
            self.lib = bgtimg.Lib(path); self.lib.file = path; self.idx = 0
            self.savefile = extra[0] if extra else "scene.txt"
            if extra and os.path.exists(extra[0]): self.load_scene()
        self.move_cursor()

    # --- GSP helpers ---
    def move_cursor(self):
        x, y = bgtool.px_to_world(self.sx, self.sy, self.z); self.b.call("SET_CURSOR_WRLD", x, y, self.z)

    def place(self, im, sx, sy, z, bdb=None):
        """sx,sy = logical top-left. A flipped object (BDB wx bits 4/5) is mirrored about its anchor, so it is created at the far edge."""
        wx = bdb['wx'] if bdb else 0; hf, vf = bool(wx & 0x10), bool(wx & 0x20)
        sc = 0.5 * 65536 / z
        hdr = self.dl.image(self.lib, im); x, y = bgtool.px_to_world(sx + (im.w * sc if hf else 0), sy + (im.h * sc if vf else 0), z)
        self.b.call("SET_CURSOR_WRLD", x, y, z)
        rep, _ = self.b.raw_call(16, struct.pack('<IIH', hdr, 0, 0))
        if rep != 1: print("\nOBJECT_CREATE failed", rep); self.move_cursor(); return None
        self.b.call("STICK_CUR_OBJ", 0, 0, 0)
        if (hf or vf) and self.b.call("SELECT_OBJECT", 1)[1][0]:
            if hf: self.b.call("TOGGLE_FLAG", 6)
            if vf: self.b.call("TOGGLE_FLAG", 7)
        e = Entry(self.lib, im, sx, sy, z, bdb); self.entries.append(e); self.move_cursor(); return e

    def under_cursor(self):
        for e in reversed(self.entries):
            if e.contains(self.sx, self.sy): return e

    def select_gsp(self):
        self.move_cursor(); r = self.b.call("SELECT_OBJECT", 1)[1]; return bool(r and r[0])

    def pick_or_drop(self):
        if self.picked is None:
            e = self.under_cursor()
            if e and self.select_gsp(): self.picked = e; self.off = (self.sx - e.sx, self.sy - e.sy)
        else:   # drop: object top-left follows the pick offset
            e = self.picked; self.b.call("STICK_CUR_OBJ", 0, 0, 0)
            e.sx, e.sy = self.sx - self.off[0], self.sy - self.off[1]; self.picked = None
            self.refresh_object(e)

    def refresh_object(self, e):
        # STICK puts the object's anchor on the cursor (top-left for BDD/most IMGs; right/bottom edge when flipped)
        wx = e.bdb['wx'] if e.bdb else 0; sc = 0.5 * 65536 / e.z
        e.sx = self.sx - (e.im.w * sc if wx & 0x10 else 0); e.sy = self.sy - (e.im.h * sc if wx & 0x20 else 0)

    def toggle_flag(self):
        e = self.under_cursor()
        if e and self.select_gsp():
            self.b.call("TOGGLE_FLAG", self.flagi); r = self.b.call("GET_CUROBJ_FLGS")[1]
            self.flagmsg = "flags: " + (",".join(bgtuni.decode_flags(*r)) or "none")
        else: self.flagmsg = "no object under cursor"

    def delete_under(self):
        e = self.under_cursor()
        if e and self.select_gsp() and self.b.call("DELETE_CUR_OBJ", 0)[0] == 1: self.entries.remove(e)

    # --- save / load ---
    def save(self):
        if self.bdb:
            shutil.copyfile(self.bdb_path, self.bdb_path + ".bak")
            h = open(self.bdb_path + ".bak").read().splitlines()[0].split(); h[6] = str(len(self.entries))
            with open(self.bdb_path, "w") as f:
                f.write(" ".join(h) + "\n")
                for m in self.bdb.modules: f.write(m + "\n")
                for e in self.entries:
                    o = e.bdb or dict(wx=0x100, ii=e.im.src, pal=e.im.pal)
                    f.write("%X %d %d %X %d\n" % (o['wx'], e.sx + self.scrollx, e.sy + self.scrolly, e.im.src, e.im.pal))
            print("\nsaved %d objects to %s (backup .bak)" % (len(self.entries), self.bdb_path))
        else:
            with open(self.savefile, "w") as f:
                f.write("# bgtedit scene: img PATH INDEX px SX SY Z\n")
                for e in self.entries: f.write("img %s %d px %d %d %.5f\n" % (e.lib.file, e.im.index, e.sx, e.sy, e.z / 65536))
            print("\nsaved %d objects to %s" % (len(self.entries), self.savefile))

    def load_scene(self):
        for ln in open(self.savefile):
            t = ln.split('#')[0].split()
            if len(t) >= 7 and t[0] == "img" and t[3] == "px":
                lib = bgtimg.Lib(os.path.expanduser(t[1])); lib.file = t[1]; self.lib = lib
                self.place(lib.images[int(t[2])], float(t[4]), float(t[5]), bgtool.fx(t[6]))

    def current_image(self):
        if self.bdb: return self.lib.image(self.bddidx[self.idx % len(self.bddidx)], self.pal)
        return self.lib.images[self.idx % len(self.lib.images)]

    def status(self):
        im = self.current_image()
        print("\rcursor (%3d,%3d) z=%.2f  image %s %dx%d%s  objects %d  %s   " % (self.sx, self.sy, self.z / 65536, im.name, im.w, im.h,
              " pal %d" % self.pal if self.bdb else "", len(self.entries), ("PICKED (ENTER=drop)" if self.picked else "") + self.flagmsg), end="", flush=True)

    def run(self):
        prev = set(); self.status()
        while True:
            try: keys = set(self.b._tx("KEYS").split())
            except Exception: print("\nMAME closed"); return
            new = keys - prev; prev = keys; step = 8 if "LSHIFT" in keys else 1
            if "ESC" in new: print(); return
            moved = False
            for k, dx, dy in (("LEFT", -1, 0), ("RIGHT", 1, 0), ("UP", 0, -1), ("DOWN", 0, 1)):
                if k in keys: self.sx += dx * step; self.sy += dy * step; moved = True
            if not self.bdb:
                if "PGUP" in keys: self.z = max(0x4000, self.z - 0x400); moved = True
                if "PGDN" in keys: self.z = min(0x10000, self.z + 0x400); moved = True
            if moved: self.move_cursor()
            if "TAB" in new: self.idx += 1
            if self.bdb and "W" in new: self.pal = (self.pal + 1) % len(self.lib.pals)
            if self.bdb and "Q" in new: self.pal = (self.pal - 1) % len(self.lib.pals)
            if "SPACE" in new: self.place(self.current_image(), self.sx, self.sy, self.z)
            if "ENTER" in new: self.pick_or_drop()
            if "F" in new: self.flagi = (self.flagi + 1) % len(bgtuni.FLAGS); self.flagmsg = "flag: " + bgtuni.FLAGS[self.flagi]
            if "G" in new: self.toggle_flag()
            if "DEL" in new: self.delete_under()
            if "S" in new: self.save()
            self.status(); time.sleep(0.04)

def main(argv):
    if not argv: print(__doc__); return
    proc = bgtool.launch(); b = bgtool.connect()
    try:
        time.sleep(2.0); print(__doc__)
        ed = Editor(b, argv[0], argv[1:]); ed.run()
    finally:
        try: b.quit(); proc.wait(timeout=10)
        except Exception: proc.kill()

if __name__ == "__main__": main(sys.argv[1:])
