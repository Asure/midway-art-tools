#!/usr/bin/env python3
"""Todd's View (TV20) on MAME revx.

usage: python3 tv/run.py                  the small test program (tv/tvtest)
       python3 tv/run.py FOLDER NAME      your program: NAME.out, NAME.map, NAME.lst, *.asm in FOLDER
"""
import glob, os, shutil, subprocess, sys
import session, dosrun

folder, name = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else (os.path.join(session.TV, "tvtest"), "tvtest")
work = os.path.join(session.TV, "run")
c = session.new_drive(work)

def find(ext):
    for f in os.listdir(folder):
        if f.lower() == (name + ext).lower(): return os.path.join(folder, f)
    sys.exit("%s%s not found in %s" % (name, ext, folder))

shutil.copy(find(".out"), os.path.join(c, name + ".out"))
subprocess.check_call([sys.executable, os.path.join(session.TV, "tv_map.py"), find(".map"), os.path.join(c, name + ".map")])
listings = [f for f in glob.glob(os.path.join(folder, "*")) if f.lower().endswith(".lst")]
subprocess.check_call([sys.executable, os.path.join(session.TV, "tv_lst.py")] + listings + [c])
for f in glob.glob(os.path.join(folder, "*")):
    if f.lower().endswith(".asm"): dosrun.crlf(f, os.path.join(c, os.path.basename(f)))
session.start(work, name + " /V")
