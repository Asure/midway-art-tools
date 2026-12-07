#!/usr/bin/env python3
"""BGTOOL (original DOS program) on BGT.OUT running in MAME.   usage: python3 bgtool/run.py [folder with .IMG/.UNI files]"""
import os, shutil, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import dosrun

work = dosrun.path("bgtool", "run")
c = dosrun.new_drive(work)
shutil.copy(dosrun.path("bgtool", "BGTOOLP.EXE"), c)
shutil.copy(dosrun.path("bgtool", "BGT.OUT"), os.path.join(c, "bin"))        # BGTOOL expects c:\bin\bgt.out
if len(sys.argv) > 1: dosrun.copy_data(sys.argv[1], c, ".IMG", ".UNI")
dosrun.run("BGTOOL", work, ["artshim", "bgtoolp /NOOUT"])
