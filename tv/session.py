"""TV20 + GDBG20 on MAME revx: what every TV session needs (used by run.py and revx/run.py)."""
import os, shutil, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib"))
import dosrun

TV = dosrun.path("tv")

def new_drive(work):
    c = dosrun.new_drive(work)
    shutil.copy(os.path.join(TV, "TV20P.EXE"), c)
    shutil.copy(os.path.join(TV, "GDBG20.OUT"), os.path.join(c, "bin", "gdbg20.out"))
    os.makedirs(os.path.join(c, "mw"))
    for dst in ("TV.HLP", os.path.join("mw", "tv.hlp")):                      # H in TV shows \mw\tv.hlp
        dosrun.crlf(os.path.join(TV, "TV.HLP"), os.path.join(c, dst))
    dosrun.crlf(os.path.join(TV, "TVKEYS.TXT"), os.path.join(c, "TVKEYS.TXT"))
    return c

def start(work, args, preload=()):
    env = {"BGT_GAME": "revxp5", "BGT_LUA": "tv.lua", "BGT_PRELOAD": os.pathsep.join(preload),
           "BGT_MAMEARGS": "-debug -debugger none"}                            # also skips MAME's warning screen
    # TV waits for a key after "GSP is I/O Mapped": autotype presses it
    dosrun.run("TV20", work, ["set trgtaddr=2c0", "artshim", "autotype -w 6 space", "tv20p " + args], env)
