#!/usr/bin/env python3
"""LOAD20 5/5/94 writes 4 scale headers for some images; the shipped GX.OUT has at most 3 (and its code overflows ROM
with 4). Drop the 4th and later header of every image in the given tables. Header = .word ctrl,w,h / .long sag / .word ax,ay"""
import re, sys
total = 0
for f in sys.argv[1:]:
    lines = open(f, 'rb').read().split(b'\n'); out = []; i = n = 0
    while i < len(lines):
        a = lines[i:i + 3]
        is_hdr = len(a) == 3 and re.match(rb'\s*\.word\s+[^,;]+,[^,;]+,[^,;]+\s*$', a[0]) and \
                 re.match(rb'\s*\.long\s+\w+\s*$', a[1]) and re.match(rb'\s*\.word\s+[^,;]+,[^,;]+\s*$', a[2])
        if is_hdr:
            n += 1
            if n <= 3: out += a
            else: total += 1
            i += 3
        else:
            n = 0; out.append(lines[i]); i += 1
    open(f, 'wb').write(b'\n'.join(out))
print('trim_mips: removed %d headers' % total)
