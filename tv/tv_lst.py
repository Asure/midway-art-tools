#!/usr/bin/env python3
"""tv_lst.py FILE.LST... OUTDIR - turn GSPA 6.10 listings into the "crunched" form TV20 reads.

TV20 takes a plain listing only from the older assemblers ("GSP COFF Assembler," header, other columns). Anything else
it parses as one record per source line: u16 line number, u32 section address (FFFFFFFF = none), source text, LF.
It follows .text/.data/.sect itself from the source text. (Format taken from TV20's listing loader at image 2EBC.)"""
import os, re, struct, sys

def crunch(data):
    out = bytearray()
    for line in data.split(b'\n'):
        line = line.rstrip(b'\r').lstrip(b'\f')
        num = line[:8].strip()
        if not num.isdigit() or line[:1] != b' ':
            continue                                     # page header, or an extra object word of the line above
        a = line[9:17]
        addr = int(a, 16) if re.match(rb'[0-9a-f]{8}$', a) else 0xFFFFFFFF
        text = line[28:]                       # source column of a 6.10 listing
        if text[:1] == b'.': text = b' ' + text   # TV looks for directives from the second column on
        # TV knows the section directives in lower case only, and must not take .bss/.usect offsets for code addresses
        m = re.match(rb'((?:[A-Za-z_$:][\w$:?]*)?\s*)(\.[A-Za-z]+)', text)
        if m:
            d = m.group(2).lower()
            if d in (b'.text', b'.data', b'.sect'): text = m.group(1) + d + text[m.end():]
            if d in (b'.bss', b'.usect'): addr = 0xFFFFFFFF
        out += struct.pack('<HI', int(num) & 0xFFFF, addr) + text + b'\n'
    return bytes(out)

if __name__ == '__main__':
    for f in sys.argv[1:-1]:
        open(os.path.join(sys.argv[-1], os.path.basename(f)), 'wb').write(crunch(open(f, 'rb').read()))
