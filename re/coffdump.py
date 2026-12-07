#!/usr/bin/env python3
"""Dump a TMS340 COFF0 .OUT: sections (bit addresses) and symbols. Usage: coffdump.py file.out [-s]"""
import struct, sys
def load(path):
    d = open(path, 'rb').read()
    magic, nsec, ts, symptr, nsyms, opt, flags = struct.unpack('<HHIIIHH', d[:20])
    entry, text_start, data_start = struct.unpack("<III", d[20+16:20+28]) if opt >= 24 else (0,0,0)
    off = 20 + opt
    secs = []
    for i in range(nsec):
        n, pa, va, sz, rawp, relp, lnp, nr, nl, fl, rs, pg = struct.unpack('<8sIIIIIIHHHBB', d[off:off+40]); off += 40
        secs.append(dict(name=n.rstrip(b'\0').decode(), addr=va, bits=sz, raw=rawp, flags=fl))
    sy = d[symptr:symptr+nsyms*18]; st = d[symptr+nsyms*18:]
    syms = []; i = 0
    while i < nsyms:
        e = sy[i*18:i*18+18]
        if e[:4] == b'\0\0\0\0':
            o = struct.unpack('<I', e[4:8])[0]; nm = st[o:st.index(b'\0', o)].decode('latin1')
        else:
            nm = e[:8].rstrip(b'\0').decode('latin1')
        val, sec, typ, sc, na = struct.unpack('<IhHBB', e[8:18])
        syms.append((nm, val, sec, sc)); i += 1 + na
    return d, dict(entry=entry, secs=secs, syms=syms, flags=flags)
if __name__ == '__main__':
    d, o = load(sys.argv[1])
    print('entry %08x' % o['entry'])
    for s in o['secs']: print('%-10s addr=%08x bits=%08x (%6d bytes) raw=%06x flags=%04x' % (s['name'], s['addr'], s['bits'], s['bits']//8, s['raw'], s['flags']))
    if '-s' in sys.argv:
        for nm, v, sec, sc in sorted(o['syms'], key=lambda x: x[1]): print('%08x %3d %3d %s' % (v & 0xffffffff, sec, sc, nm))
