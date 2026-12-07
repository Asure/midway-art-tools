#!/usr/bin/env python3
"""unexepack.py IN.EXE OUT.EXE - unpack a Microsoft EXEPACK'ed MZ executable (TV20.EXE). Anything after the load image
(CodeView debug info) is dropped. Prints the image layout."""
import struct, sys

def unpack(data):
    h = struct.unpack_from('<14H', data, 0)
    hdr = h[4] * 16; size = h[2] * 512 - (512 - h[1] if h[1] else 0); image = data[hdr:size]
    minalloc, cs, ip = h[5], h[11], h[10]
    base = cs * 16
    real_ip, real_cs, _, stub_size, real_sp, real_ss, dest_len = struct.unpack_from('<7H', image, base)
    if image[base + ip - 2: base + ip] != b'RB': raise SystemExit("no EXEPACK 'RB' signature")
    skip = struct.unpack_from('<H', image, base + 12)[0] if ip == 0x12 else 1
    out = bytearray(dest_len * 16)
    src = base - (skip - 1) * 16
    out[:min(src, len(out))] = image[:min(src, len(out))]
    while image[src - 1] == 0xFF: src -= 1
    dst = len(out) - (skip - 1) * 16
    while True:
        cmd = image[src - 1]; n = struct.unpack_from('<H', image, src - 3)[0]; src -= 3
        if cmd & 0xFE == 0xB0:
            fill = image[src - 1]; src -= 1; dst -= n; out[dst:dst + n] = bytes([fill]) * n
        elif cmd & 0xFE == 0xB2:
            dst -= n; src -= n; out[dst:dst + n] = image[src:src + n]
        else:
            raise SystemExit("bad EXEPACK command %02x at %x" % (cmd, src))
        if cmd & 1: break
    stub = image[base: base + stub_size]
    msg = b'Packed file is corrupt'
    p = stub.index(msg) + len(msg); relocs = []
    for i in range(16):
        n = struct.unpack_from('<H', stub, p)[0]; p += 2
        for _ in range(n):
            relocs.append((struct.unpack_from('<H', stub, p)[0], i * 0x1000)); p += 2
    return bytes(out), relocs, (real_cs, real_ip, real_ss, real_sp), minalloc

def write_mz(path, image, relocs, regs, minalloc):
    cs, ip, ss, sp = regs
    hdrlen = (0x1C + 4 * len(relocs) + 511) & ~511
    total = hdrlen + len(image)
    h = struct.pack('<14H', 0x5A4D, total % 512, (total + 511) // 512, len(relocs), hdrlen // 16,
                    max(minalloc, (ss * 16 + sp - len(image) + 15) // 16, 0), 0xFFFF, ss, sp, 0, ip, cs, 0x1C, 0)
    h += b''.join(struct.pack('<HH', o, s) for o, s in relocs)
    open(path, 'wb').write(h + bytes(hdrlen - len(h)) + image)
    return hdrlen

if __name__ == "__main__":
    image, relocs, regs, minalloc = unpack(open(sys.argv[1], 'rb').read())
    hl = write_mz(sys.argv[2], image, relocs, regs, minalloc)
    print("image %#x bytes, %d relocations, header %#x, cs:ip %04x:%04x ss:sp %04x:%04x" % ((len(image), len(relocs), hl) + regs))
