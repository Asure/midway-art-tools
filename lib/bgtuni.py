"""bgtuni — universe model for the BGTOOL replacement (what BGTOOL.EXE's menus operate on).

BGTOOL.EXE (strings): a universe = settings (GROUND Y, HALFY, CLOSE Z, FAR Z, sky/ground colour) + opened WIMP .IMG libraries
+ objects placed in X/Y/Z (from images, sequences or modules) with per-object flags and an OID (object id name list).
The original binary .UNI layout is NOT decoded yet; this module saves a documented text format ("BGTUNI 1") instead.

Flag letters (BGTOOL's flag menu) -> TOGGLE_FLAG index, verified against GET_CUROBJ_FLGS bits on the GSP:
  GRND 0->0x0008  ENEMY 1->0x8000  2XSCL 2->0x0002  BLOCK 3->0x0004  PORTAL 4->0x2000  NOSCL 5->0x0001  HFLP 6->0x0010
  VFLP 7->0x0020  NOVEC 8->0x4000  DANIM 9->w2 0x5000  DAMAGE 10->w2 0x0020  1SHOT 11->w2 0x0010  NOPXSCN 12->0x0800
"""
import os, struct

FLAGS = ["GRND", "ENEMY", "2XSCL", "BLOCK", "PORTAL", "NOSCL", "HFLP", "VFLP", "NOVEC", "DANIM", "DAMAGE", "1SHOT", "NOPXSCN"]
FLAG_BITS = {"GRND": (0, 0x0008), "ENEMY": (0, 0x8000), "2XSCL": (0, 0x0002), "BLOCK": (0, 0x0004), "PORTAL": (0, 0x2000), "NOSCL": (0, 0x0001),
             "HFLP": (0, 0x0010), "VFLP": (0, 0x0020), "NOVEC": (0, 0x4000), "DANIM": (1, 0x5000), "DAMAGE": (1, 0x0020),
             "1SHOT": (1, 0x0010), "NOPXSCN": (0, 0x0800)}

def decode_flags(w1, w2):
    w = (w1, w2); return [n for n, (i, m) in FLAG_BITS.items() if (w[i] & m) == m]

class Obj:
    def __init__(self, lib, img, x, y, z, flags=(), oid=""):
        self.lib, self.img, self.x, self.y, self.z, self.flags, self.oid = lib, img, x, y, z, list(flags), oid

class Universe:
    def __init__(self):
        self.ground_y, self.halfy, self.zclose, self.zfar = 42 << 16, 143, 0x70000, 0x60dd
        self.sky = self.ground = None; self.libs = []; self.objs = []; self.oids = []

    def save(self, path):
        with open(path, "w") as f:
            f.write("BGTUNI 1\n")
            f.write("universe ground_y=%d halfy=%d zclose=%d zfar=%d\n" % (self.ground_y, self.halfy, self.zclose, self.zfar))
            if self.sky is not None: f.write("sky %d\n" % self.sky)
            if self.ground is not None: f.write("ground %d\n" % self.ground)
            for l in self.libs: f.write("lib %s\n" % l)
            for o in self.oids: f.write("oid %s\n" % o)
            for o in self.objs:       # raw 16.16 world coordinates
                f.write("obj lib=%s img=%s x=%d y=%d z=%d flags=%s oid=%s\n" % (o.lib, o.img, o.x, o.y, o.z, ",".join(o.flags) or "-", o.oid or "-"))
    @classmethod
    def load(cls, path):
        u = cls(); L = open(path).read().splitlines()
        if not L or not L[0].startswith("BGTUNI"): raise ValueError("not a BGTUNI file")
        for ln in L[1:]:
            t = ln.split()
            if not t: continue
            kv = dict(x.split("=", 1) for x in t[1:] if "=" in x)
            if t[0] == "universe": u.ground_y, u.halfy, u.zclose, u.zfar = (int(kv[k]) for k in ("ground_y", "halfy", "zclose", "zfar"))
            elif t[0] == "sky": u.sky = int(t[1])
            elif t[0] == "ground": u.ground = int(t[1])
            elif t[0] == "lib": u.libs.append(ln.split(None, 1)[1])
            elif t[0] == "oid": u.oids.append(ln.split(None, 1)[1])
            elif t[0] == "obj":
                u.objs.append(Obj(kv["lib"], kv["img"], int(kv["x"]), int(kv["y"]), int(kv["z"]),
                                  [] if kv["flags"] == "-" else kv["flags"].split(","), "" if kv["oid"] == "-" else kv["oid"]))
        return u

    def apply(self, b, log=print):
        """Send the universe to the GSP: settings, then download + create + stick + flag every object."""
        import bgtimg
        b.call("SET_UNIVERSE", self.ground_y, self.halfy, self.zclose, self.zfar)
        if self.sky is not None: b.call("SET_SKY_COLR", self.sky)
        if self.ground is not None: b.call("SET_GRND_COLR", self.ground)
        libs = {}; dl = bgtimg.Downloader(b); n = 0; self.board = []      # self.board: (object block address, Obj) of everything created
        # The cursor clamps new objects' Z to a universe-dependent floor, so exact X/Y/Z are poked into the object block afterwards (+0x120/+0x140/+0x160,
        # 16.16). Objects are created far (large Z) to near so the board's Z-sorted list / draw order stays right.
        for o in (self.objs if os.environ.get('BGT_FILEORDER') else sorted(self.objs, key=lambda o: -o.z)):
            path = os.path.expanduser(o.lib)
            lib = libs.get(path) or libs.setdefault(path, bgtimg.Lib(path))
            im = next((i for i in lib.images if i.name == o.img), None)
            if im is None: log("  missing image %s in %s" % (o.img, o.lib)); continue
            hdr = dl.image(lib, im); b.call("SET_CURSOR_WRLD", o.x, o.y, max(o.z, 0x4000))
            rep, out = b.raw_call(16, struct.pack('<IIH', hdr, 0, 0))
            if rep != 1: log("  OBJECT_CREATE failed for %s (%d)" % (o.img, rep)); continue
            obj = struct.unpack('<I', out[:4])[0]; b.call("STICK_CUR_OBJ", 0, 0, 0)
            if not os.environ.get('BGT_NOPOKE'): b.poke(obj + 0x120, struct.pack('<i', o.x)); b.poke(obj + 0x140, struct.pack('<i', o.y)); b.poke(obj + 0x160, struct.pack('<i', o.z))
            if o.flags and not os.environ.get('BGT_NOFLAGS'):      # flags apply to the *selected* object: hover it (screen position from the exact coordinates)
                sx, sy = 199 + o.x / max(o.z, 1), 143 + o.y / max(o.z, 1)
                if 0 <= sx < 400 and 0 <= sy < 254:
                    b.call("SET_CURSOR_WRLD", o.x, o.y, max(o.z, 0x4000))
                    if b.call("SELECT_OBJECT", 1)[1][0]:
                        for fl in o.flags: b.call("TOGGLE_FLAG", FLAGS.index(fl))
                    b.call("RESTORE_CUROBJ")
            self.board.append((obj, o)); n += 1
        log("universe applied: %d objects" % n); return n


# ---------------------------------------------------------------------------------------------------------------
# Original BGTOOL binary .UNI format (decoded from BGTOOL.EXE's save routine and verified against 43 real files:
# 10833/11735 object records match name+index in their .IMG libraries; the remainder are sequences/other lib versions).
#   header 0x30: u16 version(0x10e/0x110/0x112) nlibs nobjs halfY | s32 farZ closeZ groundY scrollX scrollY scrollZ(16.16)
#                | u16 sky(15-bit) ground(15-bit) | u16 nmodules @0x24 | pad
#   nlibs * 64 bytes: DOS path of each WIMP .IMG (NUL padded; a second copy of the file name follows the NUL)
#   (Z is really u16 @0x1c, 0.16 fixed; the high word is sign junk)
#   nobjs * 48 bytes: u16 lib, char name[16], u16 index-in-lib @0x12, s32 X Y Z @0x14 (16.16), u16 flags @0x20, u16 @0x22 (0x090c typ.),
#                     u16 type @0x24 (bit2 seen), rest 0
#   tail: module / OID name tables, kept verbatim (not interpreted yet)
UNI_VERSION = 0x110

class UniFile:
    """Raw view of an original .UNI file; write() reproduces the bytes exactly when nothing was changed."""
    def __init__(self, data):
        self.ver, nl, no, self.halfy = struct.unpack_from("<4H", data, 0)
        (self.farz, self.closez, self.groundy, self.scrollx, self.scrolly, self.scrollz) = struct.unpack_from("<6i", data, 8)
        self.sky, self.ground, self.nmodules = struct.unpack_from("<3H", data, 0x20)[0], struct.unpack_from("<H", data, 0x22)[0], struct.unpack_from("<H", data, 0x24)[0]
        self.hdr_rest = data[0x26:0x30]
        self.libs = [data[0x30 + i * 64:0x30 + (i + 1) * 64] for i in range(nl)]
        o = 0x30 + nl * 64
        self.objs = []
        for i in range(no):
            r = data[o + i * 48:o + (i + 1) * 48]
            lib, = struct.unpack_from("<H", r, 0); name = r[2:0x12].split(b"\0")[0].decode("latin1"); idx, = struct.unpack_from("<H", r, 0x12)
            x, y, z = struct.unpack_from("<3i", r, 0x14); w1, w2, w3 = struct.unpack_from("<3H", r, 0x20)
            self.objs.append(dict(lib=lib, raw=r[2:0x12], name=name, idx=idx, x=x, y=y, z=z, w1=w1, w2=w2, w3=w3, tail=r[0x26:]))
        self.tail = data[o + no * 48:]
    @classmethod
    def read(cls, path): return cls(open(path, "rb").read())
    def lib_path(self, i): return self.libs[i].split(b"\0")[0].decode("latin1")
    def flags(self, o): return decode_flags(o["w1"], 0)
    def bytes(self):
        h = struct.pack("<4H6i3H", self.ver, len(self.libs), len(self.objs), self.halfy, self.farz, self.closez, self.groundy,
                        self.scrollx, self.scrolly, self.scrollz, self.sky, self.ground, self.nmodules) + self.hdr_rest
        out = [h] + self.libs
        for o in self.objs:
            n = o["raw"] if o["name"].encode("latin1") == o["raw"].split(b"\0")[0] else o["name"].encode("latin1")[:15]
            out.append(struct.pack("<H16sH", o["lib"], n, o["idx"]) + struct.pack("<3i3H", o["x"], o["y"], o["z"], o["w1"], o["w2"], o["w3"]) + o["tail"])
        out.append(self.tail); return b"".join(out)
    def write(self, path): open(path, "wb").write(self.bytes())
    def to_universe(self, libdir=None):
        """Convert to the editor's Universe model; library paths are resolved case-insensitively by file name in libdir."""
        u = Universe(); u.ground_y, u.halfy, u.zclose, u.zfar, u.sky, u.ground = self.groundy, self.halfy, self.closez, self.farz, self.sky, self.ground
        for i in range(len(self.libs)):
            p = self.lib_path(i).replace("\\", "/"); base = os.path.basename(p)
            if libdir:
                m = {f.lower(): f for f in os.listdir(libdir)}.get(base.lower())
                if m: p = os.path.join(libdir, m)
            u.libs.append(p)
        for o in self.objs: u.objs.append(Obj(u.libs[o["lib"]], o["name"], o["x"], o["y"], o["z"] & 0xFFFF, self.flags(o), ""))
        return u
