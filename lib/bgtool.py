#!/usr/bin/env python3
"""bgtool — modern host-side client for BGT.OUT running in MAME (see mame/bgt.lua).

    python3 bgtool.py launch version ';' universe ';' horizon 100 ';' wait 1 ';' snap out.png
    python3 bgtool.py version | universe | horizon N | sky C | ground C | snap out.png | call NAME [params]
    python3 bgtool.py launch img LOGO.IMG 0 0 0 0x70000 ';' wait 1 ';' snap obj.png
    python3 bgtool.py shell             # interactive: type commands, e.g.  SET_SKY_COLR 0x7c00

The GSP side is the original BGT.OUT; commands are the 87 entries of its host command table.
Param formats: 'w' = 16-bit word, 'l' = 32-bit long, packed in order from HPARMS (FFFFFA10).
"""
import os, shutil, socket, struct, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)                  # the repository
# MAME needs the mk2 driver (T-Unit) for BGT.OUT / ART.OUT and revxp5 (X-unit) for TV20. Override with env MAME / BGT_ROMS.
MAME = os.environ.get("MAME") or shutil.which("mame") or shutil.which("mame", path="/usr/games") or "mame"
ROMS = os.environ.get("BGT_ROMS") or os.path.join(ROOT, "roms")
PORT = int(os.environ.get("BGT_PORT", "5034"))

# name: (number, in-format, out-format)   -- formats inferred from the GSP handlers (first pass; '?' = unverified)
CMDS = {
 'SET_UNIVERSE': (1, 'lwll', ''),      'SET_SCROLL': (2, 'll', ''),        'RET_VSN': (3, '', 'w'),
 'SET_CURSOR_POS': (4, 'l??lwl', ''),  'SELECT_CURS_Z': (5, '', ''),       'GET_CURS_WPOS': (6, '', 'lll'),
 'GET_UNIVERSE': (7, '', 'lwll'),      'SET_GRND_COLR': (8, 'w', ''),      'SET_SKY_COLR': (9, 'w', ''),
 'GET_GRND_COLR': (10, '', 'w'),       'GET_SKY_COLR': (11, '', 'w'),      'CHG_CURSOR_Z': (12, 'w', ''),
 'GET_CURS_SPOS': (13, '', 'l'),       'ALLOC_ROM': (14, 'w', 'l'),        'ALLOC_IHDR': (15, 'wwll', 'll'),
 'OBJECT_CREATE': (16, 'llll', 'llll'), 'STICK_CUR_OBJ': (17, 'www', ''),  'DELETE_CUR_OBJ': (18, 'w', 'w'),
 'UNSTICK_CUR_OBJ': (19, '', ''),      'CHANGE_XSKEW': (20, '', ''),       'CHANGE_YSKEW': (21, 'w', 'll'),
 'STOP_SCROLL': (22, '', ''),          'GET_SCROLL': (23, '', 'lllllw'),   'SELECT_OBJECT': (24, 'w', 'l'),
 'GET_NUMOBJS': (25, '', 'lwwl'),      'GET_LINKOFF': (26, '', 'lllll'),   'GET_LINK_START': (27, '', 'l'),
 'SET_SCROLL_SPD': (28, 'll', ''),     'CLR_ALL_OBJS': (29, '', ''),       'RESET_SKEWS': (30, '', ''),
 'FREE_IMAGE': (31, 'l', ''),          'FREE_PAL': (32, 'l', ''),          'LINK_RECREATE': (33, 'l?l?l?l', ''),
 'SAVE_HORIZON': (34, '', ''),         'SET_CURS_HORIZON': (35, '', ''),   'RESTORE_HORIZON': (36, '', ''),
 'SET_CURS_ZFAR': (37, '', 'w'),       'HFLIP_CUROBJ': (38, '', ''),       'VFLIP_CUROBJ': (39, '', 'l'),
 'GET_ZSCROLL': (40, '', 'llw'),       'SET_ZSCROLL_SPD': (41, 'l', ''),   'SET_ZSCROLL': (42, 'l', ''),
 'CHANGE_ZSKEW': (43, '', ''),         'ALLOC_SEQ': (44, 'w', 'l'),        'ADD_TO_SEQ': (45, 'llw', ''),
 'TERMIN8_SEQ': (46, 'l', ''),         'KILL_BG': (47, '', ''),            'ANIMATE_OBJECT': (48, 'll', ''),
 'RESTORE_CUROBJ': (49, '', ''),       'GET_MOD_LINK': (50, 'w', 'l'),     'SET_MOD_OBJ_POS': (51, 'lll', ''),
 'MOD_OBJ_CREATE': (52, 'll', ''),     'DEL_MOD_PARTS': (53, '', ''),      'RESTART_BG': (54, '', ''),
 'MOD_PART_CREATE': (55, 'll', ''),    'START_WALL': (56, '', ''),         'NXT_WALL_PC': (57, 'l', ''),
 'TERMINATE_WALL': (58, '', 'w'),      'SET_LFT_W_EDGE': (59, '', ''),     'SET_RT_W_EDGE': (60, '', ''),
 'FLIP_WALL_PC': (61, '', ''),         'PAGE_HJUMP': (62, 'w', ''),        'PAGE_VJUMP': (63, 'w', ''),
 'HOW_MANY_USED': (64, 'l', 'w'),      'DELETE_IMG_OBJS': (65, 'l', ''),   'BREAK_MODULE': (66, '', ''),
 'PAGE_ZJUMP': (67, 'w', ''),          'SET_CURS_ZWRLD': (68, 'l', 'l'),   'STOP_XSCROLL': (69, '', ''),
 'STOP_YSCROLL': (70, '', ''),         'STOP_ZSCROLL': (71, '', ''),       'GET_CUROBJ_FLGS': (72, '', 'ww'),
 'TOGGLE_FLAG': (73, 'w', ''),         'SWAP_OBJ': (74, 'lw', ''),         'SET_CURSOR_WRLD': (75, 'lll', ''),
 'ADJ_CURSOR_DLT': (76, 'w?w', ''),    'PAGE_ZHOME': (77, '', ''),         'CLR_TIL_ORG': (78, '', ''),
 'MARK_MULTIPLE': (79, 'llllll', 'w'), 'UNMARK_MULTIPLE': (80, '', ''),    'GET_CUR_OID': (81, '', 'w'),
 'SET_CUR_OID': (82, 'w', ''),         'CHANGE_IMG_OID': (83, 'lw', ''),   'RESTORE_NEW_Z': (84, 'l', ''),
 'SETFLAG_MULTIPLE': (85, 'w', ''),     'CLRFLAG_MULTIPLE': (86, 'w', ''),  'CHG_MRKIMG_FLG': (87, 'lww', ''),
}
SZ = {'w': 2, 'l': 4, '?': 2}

class BGT:
    def __init__(self, port=PORT, timeout=30):
        self.s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        self.f = self.s.makefile('rw')
    def _tx(self, line):
        self.f.write(line + "\n"); self.f.flush()
        r = self.f.readline().strip()
        if not r.startswith("OK"): raise RuntimeError(r or "connection closed")
        return r[2:].strip()
    def peek(self, bitaddr, n): return bytes.fromhex(self._tx("PEEK %x %d" % (bitaddr, n)))
    def poke(self, bitaddr, data, chunk=1024):
        # the Lua side mis-handles long lines (>~2 KB): send small chunks
        data = bytes(data)
        for o in range(0, len(data), chunk):
            self._tx("POKE %x %s" % (bitaddr + o * 8, data[o:o + chunk].hex()))
    def w16(self, bitaddr, value): self._tx("W16 %x %x" % (bitaddr, value & 0xffff))
    def raw_call(self, num, params=b""):
        r = self._tx("CALL %d %s" % (num, params.hex())).split()
        return int(r[0], 16), bytes.fromhex(r[1])
    def call(self, name, *args):
        num, fin, fout = CMDS[name]
        if len(args) != len(fin): raise TypeError("%s takes %d params (%s)" % (name, len(fin), fin))
        p = b"".join(struct.pack('<i' if c == 'l' else '<h', _s(a, c)) if c != '?' else struct.pack('<h', _s(a, 'w')) for a, c in zip(args, fin))
        rep, tp = self.raw_call(num, p)
        out, o = [], 0
        for c in fout:
            n = SZ[c]; out.append(struct.unpack('<i' if c == 'l' else '<H', tp[o:o+n])[0]); o += n
        return rep, out
    def snap(self, name="bgt.png"):
        self._tx("SNAP " + name); time.sleep(0.2)
    def quit(self):
        try: self._tx("QUIT")
        except Exception: pass

def _s(v, c):
    v = int(v, 0) if isinstance(v, str) else int(v)
    bits = 32 if c == 'l' else 16
    v &= (1 << bits) - 1
    return v - (1 << bits) if v >= 1 << (bits - 1) else v


HALFX, HALFY = 199, 143
def fx(v):
    """world coordinate -> 16.16: '0x..' = raw fixed value, anything else = float world units (screen px = units / Z)"""
    v = str(v)
    return int(v, 16) if v.lower().startswith(("0x", "-0x")) else int(round(float(v) * 65536))
def px_to_world(sx, sy, z):
    """screen pixel (x right, y down, centre 199,143) at depth z (16.16 raw) -> world x, y raw 16.16"""
    return int(round((float(sx) - HALFX) * z)), int(round((float(sy) - HALFY) * z))

def launch(extra=()):
    env = dict(os.environ, BGT_OUT=os.environ.get("BGT_OUT") or os.path.join(ROOT, "bgtool", "BGT.OUT"), BGT_PORT=str(PORT), **({"BGT_HOSTCTL": "1"} if os.environ.get("BGT_OUT") else {}))   # BGT_OUT=path runs another GSP program (e.g. NEWWIMP's ART.OUT)
    cmd = [MAME, os.environ.get("BGT_GAME", "mk2"), "-rompath", ROMS, "-sound", "none", "-window", "-nomax", "-skip_gameinfo", "-autoboot_script",
           os.path.join(ROOT, "mame", os.environ.get("BGT_LUA", "bgt.lua")), "-snapshot_directory", os.path.join(ROOT, "snap"), *os.environ.get("BGT_MAMEARGS", "").split(), *extra]
    os.makedirs(os.path.join(ROOT, "snap"), exist_ok=True)
    proc = subprocess.Popen(cmd, env=env, cwd=ROOT, stdout=None if os.environ.get("BGT_DMALOG") or os.environ.get("BGT_VERBOSE") else subprocess.DEVNULL, stderr=subprocess.DEVNULL)   # cwd: MAME's cfg/nvram live in the repository folder
    import atexit
    atexit.register(lambda: proc.poll() is None and (proc.kill(), proc.wait(timeout=5)))   # never leave MAME behind
    return proc

def connect(retries=60):
    for _ in range(retries):
        try: return BGT()
        except OSError: time.sleep(0.5)
    raise SystemExit("cannot connect to MAME bridge on port %d (is MAME running with mame/bgt.lua?)" % PORT)

def run_one(b, argv):
    c = argv[0].lower()
    if c == "version":
        r = b.call("RET_VSN")[0]; print("GSP version %d.%02d" % (r >> 8, r & 255))
    elif c == "universe":
        wy, halfy, zc, zf = b.call("GET_UNIVERSE")[1]
        print("ground Y %.4f  halfY %d  close Z %.4f  far Z %.4f" % (wy / 65536, halfy, zc / 65536, zf / 65536))
    elif c == "horizon":      # horizon line (HALFY) in screen lines
        wy, halfy, zc, zf = b.call("GET_UNIVERSE")[1]
        b.call("SET_UNIVERSE", wy, int(argv[1], 0), zc, zf)
    elif c == "sky": b.call("SET_SKY_COLR", argv[1])
    elif c == "ground": b.call("SET_GRND_COLR", argv[1])
    elif c == "bdb":          # bdb FILE.BDB [scrollx scrolly z] : load a Midway .BDB placement list (+ its .BDD images/palettes)
        import bgtimg, bgtbdd
        bgtbdd.place_bdb(b, bgtimg.Downloader(b), os.path.expanduser(argv[1]), int(argv[2]) if len(argv) > 2 else 0,
                         int(argv[3]) if len(argv) > 3 else 0, fx(argv[4]) if len(argv) > 4 else 0x8000)
    elif c == "uni":          # uni FILE.uni : load a BGTUNI universe file and apply it to the GSP
        import bgtuni; path = os.path.expanduser(argv[1])
        if open(path, "rb").read(6).startswith(b"BGTUNI"): bgtuni.Universe.load(path).apply(b)
        else:     # original BGTOOL binary .UNI (libs are looked up by file name next to the .UNI)
            uf = bgtuni.UniFile.read(path); uf.to_universe(os.path.dirname(os.path.abspath(path))).apply(b)
            b.call("SET_SCROLL", uf.scrollx, uf.scrolly); print("scroll", uf.scrollx / 65536, uf.scrolly / 65536)
    elif c == "flag":         # flag NAME... : toggle flags (GRND ENEMY 2XSCL BLOCK PORTAL NOSCL HFLP VFLP NOVEC DANIM DAMAGE 1SHOT NOPXSCN) on the selected object
        import bgtuni
        for n in argv[1:]: b.call("TOGGLE_FLAG", bgtuni.FLAGS.index(n.upper()))
        r = b.call("GET_CUROBJ_FLGS")[1]; print("flags:", ",".join(bgtuni.decode_flags(*r)) or "none")
    elif c == "flags":        # flags : show the flags of the selected object (hover the cursor over it, then select)
        import bgtuni; r = b.call("GET_CUROBJ_FLGS")[1]; print("flags:", ",".join(bgtuni.decode_flags(*r)) or "none")
    elif c == "select":       # select [N] : select the Nth object under the cursor (1 = topmost)
        print("selected", b.call("SELECT_OBJECT", int(argv[1]) if len(argv) > 1 else 1))
    elif c == "scroll":       # scroll [X Y] : set horizontal/vertical world scroll offset (world units; px = units / Z); no args = show the panel
        if len(argv) >= 3: b.call("SET_SCROLL", fx(argv[1]), fx(argv[2]))
        r = b.call("GET_SCROLL")[1]
        print("SCROLL  HORZ OFF %.3f  HOR SPD %.3f  VERT OFF %.3f  VER SPD %.3f  Z OFF %.3f  Z SPD %.3f" % tuple(v / 65536 for v in r[:6]))
    elif c == "scrollspd":    # scrollspd XSPD YSPD : continuous scroll speed (world units per frame)
        b.call("SET_SCROLL_SPD", fx(argv[1]), fx(argv[2]))
    elif c == "stopscroll":   # stop all scrolling
        b.call("STOP_SCROLL")
    elif c == "anim":         # anim FILE.IMG IDX:TICKS IDX:TICKS ... [px SX SY Z] : create an animated object (sequence of images, ticks per frame)
        import bgtseq, bgtimg
        lib = bgtimg.Lib(os.path.expanduser(argv[1])); dl = bgtimg.Downloader(b); fr = []; i = 2
        while i < len(argv) and ":" in argv[i]: n, t = argv[i].split(":"); fr.append((lib, lib.images[int(n)], int(t))); i += 1
        sx, sy, z = (float(argv[i + 1]), float(argv[i + 2]), fx(argv[i + 3])) if i < len(argv) and argv[i] == "px" else (100, 100, 0x8000)
        X, Y = px_to_world(sx, sy, z); obj, seq = bgtseq.create_animated(b, dl, fr, X, Y, z); print("animated object %#x, sequence %#x, %d frames" % (obj, seq, len(fr)))
    elif c == "markpx":       # markpx SX1 SY1 SX2 SY2 [Z] : mark all objects inside a screen box (px, as seen at depth Z, default 0.5); clears old marks first; prints the count
        z = fx(argv[5]) if len(argv) > 5 else 0x8000; x1, y1 = px_to_world(float(argv[1]), float(argv[2]), z); x2, y2 = px_to_world(float(argv[3]), float(argv[4]), z)
        b.call("UNMARK_MULTIPLE"); n = b.call("MARK_MULTIPLE", min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2), 0x1000, 0x20000)[1]; print("marked", n[0] if n else 0)
    elif c == "unmark":       # unmark : clear all marks
        b.call("UNMARK_MULTIPLE")
    elif c == "markflag":     # markflag NAME... : set flags on all marked objects (names as `flag`)
        import bgtuni
        for n in argv[1:]: b.call("SETFLAG_MULTIPLE", bgtuni.FLAGS.index(n.upper()))
    elif c == "markclr":      # markclr NAME... : clear flags on all marked objects
        import bgtuni
        for n in argv[1:]: b.call("CLRFLAG_MULTIPLE", bgtuni.FLAGS.index(n.upper()))
    elif c == "stick": print("stick ->", b.call("STICK_CUR_OBJ", 0, 0, 0))     # drop the dragged object at the cursor
    elif c == "unstick": print("unstick ->", b.call("UNSTICK_CUR_OBJ"))
    elif c == "cursor":       # cursor X Y Z   world units (or 0x raw 16.16); screen px = units / Z
        x, y, z = (fx(v) for v in argv[1:4]); b.call("SET_CURSOR_WRLD", x, y, z)
        print("cursor world", b.call("GET_CURS_WPOS")[1], "screen (x,y)", (lambda v: (v & 0xffff, v >> 16))(b.call("GET_CURS_SPOS")[1][0]))
    elif c == "cursorpx":     # cursorpx SX SY Z : place the cursor at a screen pixel at depth Z
        z = fx(argv[3]); x, y = px_to_world(argv[1], argv[2], z); b.call("SET_CURSOR_WRLD", x, y, z)
        print("cursor screen (x,y)", (lambda v: (v & 0xffff, v >> 16))(b.call("GET_CURS_SPOS")[1][0]))
    elif c == "img":          # img FILE.IMG INDEX [x y z]  : download image + palette and create an object at the cursor
        import bgtimg
        lib = bgtimg.Lib(os.path.expanduser(argv[1])); im = lib.images[int(argv[2])]
        x, y, z = (fx(v) for v in argv[3:6]) if len(argv) >= 6 else (0, 0, 0x8000)
        hdr = bgtimg.Downloader(b).image(lib, im)
        b.call("SET_CURSOR_WRLD", x, y, z)
        rep, tp = b.raw_call(16, struct.pack('<IIH', hdr, 0, 0))
        if rep == 1: b.call("STICK_CUR_OBJ", 0, 0, 0)     # drop it here (otherwise it blinks and follows the cursor)
        print("object created from %s (%dx%d) header %08x reply %d" % (im.name, im.w, im.h, hdr, rep))
    elif c == "scene":        # scene FILE : lines "img PATH INDEX X Y Z" (also 'horizon N', 'sky C', 'ground C'); '#' comments
        import bgtimg
        libs = {}; dl = bgtimg.Downloader(b)
        for ln in open(os.path.expanduser(argv[1])):
            t = ln.split('#')[0].split()
            if not t: continue
            if t[0] == "img":
                path = os.path.expanduser(t[1]); lib = libs.setdefault(path, bgtimg.Lib(path)); im = lib.images[int(t[2])]
                if t[3] == "px": z = fx(t[6]); x, y = px_to_world(t[4], t[5], z)   # img PATH IDX px SX SY Z
                else: x, y, z = (fx(v) for v in t[3:6])                              # img PATH IDX X Y Z (world units)
                hdr = dl.image(lib, im); b.call("SET_CURSOR_WRLD", x, y, z)
                rep, tp = b.raw_call(16, struct.pack('<IIH', hdr, 0, 0)); 
                if rep == 1: b.call("STICK_CUR_OBJ", 0, 0, 0)
                print("  %s %dx%d at %d,%d,%#x -> %d" % (im.name, im.w, im.h, x, y, z, rep))
            elif t[0] == "sky": b.call("SET_SKY_COLR", t[1])
            elif t[0] == "ground": b.call("SET_GRND_COLR", t[1])
            elif t[0] == "horizon": print("  (horizon via universe cmd)"); 
    elif c == "snapseq":      # snapseq PREFIX N : N consecutive frames -> snap/PREFIXnn.png
        b._tx("SNAPSEQ %s %s" % (argv[1], argv[2])); time.sleep(int(argv[2]) / 50.0 + 0.5)
    elif c == "wait": time.sleep(float(argv[1]))
    elif c == "snap": b.snap(argv[1] if len(argv) > 1 else "bgt.png")
    elif c == "call": print(b.call(argv[1].upper(), *argv[2:]))
    else: raise SystemExit("unknown command " + c)

def main(argv):
    if not argv or argv[0] in ("-h", "--help"): print(__doc__); return
    proc = None
    if argv[0] == "launch": proc = launch(); argv = argv[1:]
    b = connect()
    try:
        if not argv or argv[0] == "shell":
            for line in sys.stdin:
                t = line.split()
                if not t: continue
                try: run_one(b, t) if t[0].lower() in ("version","universe","horizon","sky","ground","wait","snap","call") else print(b.call(t[0].upper(), *t[1:]))
                except Exception as e: print("error:", e)
        else:   # several commands may be chained with ';'
            cmd = []
            for a in argv + [";"]:
                if a == ";":
                    if cmd: run_one(b, cmd)
                    cmd = []
                else: cmd.append(a)
    finally:
        if proc: b.quit(); proc.wait(timeout=10)

if __name__ == "__main__": main(sys.argv[1:])
