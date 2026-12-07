"""bgtimg — Williams WIMP .IMG library reader + GSP download (mirrors BGTOOL.EXE's download sequence)."""
import struct

class Img:  # NEW_IMG_REC (50 bytes) / OLD_IMG_REC (42 bytes)
    pass

class Lib:
    def __init__(self, path):
        self.path = path; d = self.d = open(path, 'rb').read()
        (self.imgcnt, self.palcnt, oset, self.version, self.seqcnt, self.scrcnt, self.damcnt, temp) = struct.unpack_from('<HHIHHHHH', d, 0)
        new = temp == 0xABCD; rs = 50 if new else 42
        self.images = []
        for i in range(self.imgcnt):
            o = oset + i * rs; im = Img()
            if new:
                name, im.flags, im.anix, im.aniy, im.w, im.h, im.pal, im.oset = struct.unpack_from('<16sHhhHHHI', d, o)
            else:
                name, im.anix, im.aniy, im.w, im.h, im.pal, im.flags, im.oset = struct.unpack_from('<16shhHHBBI', d, o)
            im.name = name.split(b'\0')[0].decode('latin1').strip(); im.index = i; self.images.append(im)
        po = oset + self.imgcnt * rs; self.pals = []
        for i in range(self.palcnt):
            name, flags, bits, numc, pos = struct.unpack_from('<10sBBHI', d, po + i * 26)
            self.pals.append(dict(name=name.split(b'\0')[0].decode('latin1'), numc=numc, oset=pos, bits=bits))
    def pixels(self, im):
        w4 = (im.w + 3) & ~3
        return self.d[im.oset: im.oset + w4 * im.h]
    def palette(self, n):
        p = self.pals[n - 3]; return p['numc'], self.d[p['oset']: p['oset'] + p['numc'] * 2]

def decimate(buf, w, h):
    """BGTOOL mip step: keep even rows/cols; row stride padded to a multiple of 4."""
    w2 = w >> 1; ws = (w2 + 3) & ~3; out = bytearray()
    for y in range(0, (h + 1) & ~1, 2):
        row = buf[y * w: y * w + w]
        r = row[0::2][:w2]; out += r + bytes(ws - len(r))
    return bytes(out)

def mip_levels(buf, w, h, n=4):
    lv = []
    for _ in range(n):
        lv.append(buf)
        buf = decimate(buf, w, h); w = ((w >> 1) + 3) & ~3; h = (h + 1) >> 1
    return lv

def u(v): return v & 0xffffffff

class Downloader:
    def __init__(self, b): self.b = b; self.pal_addr = {}; self.hdr = {}
    def palette(self, lib, n):
        key = (lib.path, n)
        if key in self.pal_addr: return self.pal_addr[key]
        numc, data = lib.palette(n)
        rep, out = self.b.call("ALLOC_ROM", numc + 1)
        if rep != 1 or not out[0]: raise RuntimeError("ALLOC_ROM failed rep=%d" % rep)
        addr = u(out[0]); self.b.poke(addr, struct.pack('<H', numc) + data)
        self.pal_addr[key] = addr; return addr
    def image(self, lib, im):
        key = (lib.path, im.index)
        if key in self.hdr: return self.hdr[key]
        pal = self.palette(lib, im.pal)
        w4 = (im.w + 3) & ~3
        rep, out = self.b.call("ALLOC_IHDR", w4, im.h, (im.aniy << 16) | (im.anix & 0xffff), pal)
        if rep != 1 or not out[0]: raise RuntimeError("ALLOC_IHDR failed rep=%d" % rep)
        hdr, data = u(out[0]), u(out[1])
        addr = data
        for lv in mip_levels(lib.pixels(im), w4, im.h):
            if len(lv) & 1: lv += b'\0'
            self.b.poke(addr, lv); addr += len(lv) * 8
        self.hdr[key] = hdr; return hdr
