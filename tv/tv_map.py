#!/usr/bin/env python3
"""tv_map.py IN.map OUT.MAP - make a gsplnk map readable by TV20:
 * sections that load to ROM and run in RAM get the RUN address as their origin (TV is run with /R = load to RAM, and
   matches the PC to a .lst by that origin)
 * the global symbol list is cut to TV's limits (3000 symbols, 0x7c00 bytes of names): code and RAM labels first,
   then .data labels (image tables), constants last; the list stays in name order."""
import re, sys

t = open(sys.argv[1], encoding='latin1').read().replace('\r', '')
t = re.sub(r'^(\S+\s+0\s+)[0-9a-f]{8}([^\n]*?)(?:\n[ \t]+)?RUN ADDR = ([0-9a-f]{8})', r'\g<1>\3\2', t, flags=re.M)
head, sep, glob = t.partition('GLOBAL SYMBOLS')
if sep:
    syms = [m.groups() for l in glob.split('\n') for m in [re.match(r'([0-9a-f]{8}) (\S+)', l)] if m]
    def sect(n):
        m = re.search(r'^%s\s+0\s+([0-9a-f]{8})\s+([0-9a-f]{8})' % re.escape(n), head, re.M)
        if not m: return (0, 0)
        a = int(m.group(1), 16); return (a, a + int(m.group(2), 16))
    ranges = [sect(n) for n in ('.text', '.bss', 'OFIXED', '.data')]
    def rank(s):
        v = int(s[0], 16)
        for i, (a, b) in enumerate(ranges):
            if a <= v < b: return (0, 1, 1, 2)[i]
        return 3
    keep, count, chars = set(), 0, 0
    for i in sorted(range(len(syms)), key=lambda i: (rank(syms[i]), syms[i][1].startswith('.'), i)):
        n = len(syms[i][1]) + 1
        if count < 2999 and chars + n <= 0x7c00: keep.add(i); count += 1; chars += n
    kept = [syms[i] for i in sorted(keep)]
    # two columns as the linker writes them: by name, and from column 42 by address (the one TV reads)
    body = ''.join('%-42s%s %s\n' % (('%s %s' % l)[:41], r[0], r[1]) for l, r in zip(kept, sorted(kept)))
    t = head + sep + '\n\naddress  name                             address  name\n-------- ----                             -------- ----\n' + body + '\n[%d symbols]\n' % len(keep)
    dropped = [0, 0, 0, 0]
    for i, s in enumerate(syms):
        if i not in keep: dropped[rank(s)] += 1
    print('%s: %d of %d globals kept (dropped: %d code, %d RAM, %d data, %d other)' % ((sys.argv[2], len(keep), len(syms)) + tuple(dropped)))
open(sys.argv[2], 'w', encoding='latin1', newline='\n').write(t)
