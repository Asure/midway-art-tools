#!/usr/bin/env python3
"""Revolution X (built by build.py) under Todd's View on MAME revx. Press G in TV to run it."""
import glob, os, shutil, struct, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import session, dosrun

WORK = os.path.join(HERE, "work")
program, images = os.path.join(WORK, "GX.out"), os.path.join(WORK, "img", "GX.IRW")
if not os.path.exists(program): sys.exit("build first: python3 tv/revx/build.py SOURCE_DIR")
run_dir = os.path.join(HERE, "run")
c = session.new_drive(run_dir)

# MAME gets the program and the art directly (TV's serial load takes minutes), so TV gets only the headers:
# it sets PC to the entry point and transfers nothing
d = bytearray(open(program, "rb").read())
nsections, opt = struct.unpack_from("<H", d, 2)[0], struct.unpack_from("<H", d, 16)[0]
for i in range(nsections): struct.pack_into("<4I", d, 20 + opt + i * 40 + 16, 0, 0, 0, 0)     # size, data, reloc, line pointers
open(os.path.join(c, "GX.OUT"), "wb").write(d[:20 + opt + nsections * 40])

for m in ("GX", "GXSYSTEM", "GXDIAG"):                                       # GX.MAP lists the two .RLO inputs
    subprocess.check_call([sys.executable, os.path.join(session.TV, "tv_map.py"), os.path.join(WORK, m + ".map"), os.path.join(c, m + ".MAP")])
for f in glob.glob(os.path.join(WORK, "*.ASM")): dosrun.crlf(f, os.path.join(c, os.path.basename(f)))
subprocess.check_call([sys.executable, os.path.join(session.TV, "tv_lst.py")] + glob.glob(os.path.join(WORK, "*.LST")) + [c])
for f in ("GX.TVS", "GXSTRC.TVS"):                                           # Midway's watch points, structures, macros
    if os.path.exists(os.path.join(WORK, f)): shutil.copy(os.path.join(WORK, f), c)
session.start(run_dir, "GX /V /R", preload=(program, images))
