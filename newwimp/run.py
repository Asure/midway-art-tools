#!/usr/bin/env python3
"""NEWWIMP (original DOS program) on ART.OUT running in MAME.   usage: python3 newwimp/run.py [folder with .IMG files]"""
import os, shutil, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import dosrun

work = dosrun.path("newwimp", "run")
c = dosrun.new_drive(work)
shutil.copy(dosrun.path("newwimp", "NEWWIMPP.EXE"), c)
shutil.copy(dosrun.path("newwimp", "ART.OUT"), os.path.join(c, "bin"))
if len(sys.argv) > 1: dosrun.copy_data(sys.argv[1], c, ".IMG")
dosrun.run("NEWWIMP", work, ["artshim", "newwimpp /COL=0x8,0xffff"], {"BGT_OUT": dosrun.path("newwimp", "ART.OUT")})
