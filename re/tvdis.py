#!/usr/bin/env python3
"""tvdis.py START END - disassemble tv/TV20U.EXE (made by shim/mkshim.py) load-image offsets (hex)."""
import capstone, struct, sys, os
d = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tv', 'TV20U.EXE'), 'rb').read(); img = d[struct.unpack_from('<H', d, 8)[0] * 16:]
md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_16)
for i in md.disasm(img[int(sys.argv[1], 16):int(sys.argv[2], 16)], int(sys.argv[1], 16)): print("%05x %s %s" % (i.address, i.mnemonic, i.op_str))
