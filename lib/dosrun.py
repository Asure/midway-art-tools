"""Start one of the DOS tools: build its C: drive, then run MAME + the serial proxy + DOSBox-X (Linux and Windows).

Environment:  DOSBOX   dosbox-x executable          MAME     mame executable
              BGT_ROMS ROM folder (default ./roms)  BGT_PORT / BGT_DOS_PORT  TCP ports (5034 / 5100)
Closing the DOSBox-X window ends everything.
"""
import os, shutil, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def path(*parts): return os.path.join(ROOT, *parts)

def dosbox():
    exe = os.environ.get("DOSBOX") or shutil.which("dosbox-x")
    if not exe: sys.exit("DOSBox-X not found: install it or set DOSBOX to the dosbox-x executable")
    return exe

def new_drive(work):
    """empty work/c and put the shim and the stand-in for Williams' downloader on it"""
    c = os.path.join(work, "c")
    shutil.rmtree(c, ignore_errors=True)
    os.makedirs(os.path.join(c, "bin"))
    shutil.copy(path("shim", "ARTSHIM.COM"), c)
    with open(os.path.join(c, "SDBL.BAT"), "wb") as f: f.write(b"@echo sdbl %1 %2 %3 >> c:\\sdbl.log\r\n")
    return c

def copy_data(folder, c, *extensions):
    """copy the user's own data files (image libraries, universes) onto the drive"""
    n = 0
    for name in sorted(os.listdir(folder)):
        if name.upper().endswith(extensions): shutil.copy(os.path.join(folder, name), c); n += 1
    print("copied %d files from %s" % (n, folder))

def crlf(src, dst):
    with open(src, "rb") as f: data = f.read()
    with open(dst, "wb") as f: f.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))

def run(title, work, commands, env=None):
    """write dbx.conf (COM1 = nullmodem server) and hand over to the proxy, which starts MAME and then DOSBox-X"""
    port = int(os.environ.get("BGT_DOS_PORT", "5100"))
    conf = os.path.join(work, "dbx.conf")
    with open(conf, "w") as f:
        f.write("[sdl]\nfullscreen=false\nwindowresolution=800x600\noutput=surface\n"
                "[dosbox]\ntitle=%s\nquit warning=false\n[cpu]\ncycles=max\n"
                "[serial]\nserial1=nullmodem port:%d transparent:1 rxdelay:0\n"
                '[autoexec]\n@echo off\nmount c "%s"\nc:\nset artaddr=2c0\n%s\n'
                % (title, port, os.path.join(work, "c"), "\n".join(commands)))
    e = dict(os.environ, **(env or {}))
    sys.exit(subprocess.call([sys.executable, "-u", path("lib", "bgt_dos_proxy.py"),
                              "--dosbox", dosbox(), work, conf, str(port)], env=e))
