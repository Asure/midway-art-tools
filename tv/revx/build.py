#!/usr/bin/env python3
"""Build Revolution X from your copy of its source, with the native gspa / gsplnk (https://github.com/Asure/gsp-modern).

usage: python3 tv/revx/build.py SOURCE_DIR [--gsp GSP_DIR] [--secure]
  SOURCE_DIR  the game source (MAKEFILE, *.ASM, *.H, *.CMD, IMG/)
  GSP_DIR     folder holding the built gspa and gsplnk (default: env GSP_DIR, else PATH)
  --secure    keep the security checks (the emulated board has no security PIC, so the default switches them off)
Everything happens in tv/revx/work; SOURCE_DIR is only read. LOAD20.EXE runs under DOSBox-X to make the art tables.
"""
import argparse, glob, os, re, shutil, subprocess, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "lib"))
import dosrun

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")

ap = argparse.ArgumentParser(); ap.add_argument("source"); ap.add_argument("--gsp", default=os.environ.get("GSP_DIR"))
ap.add_argument("--secure", action="store_true"); a = ap.parse_args()

def tool(name):
    exe = shutil.which(name, path=a.gsp) if a.gsp else shutil.which(name)
    if not exe: sys.exit("%s not found; build gsp-modern and pass --gsp DIR" % name)
    return os.path.abspath(exe)
gspa, gsplnk = tool("gspa"), tool("gsplnk")

def copy(folder, dest, *extensions):
    for f in os.listdir(folder):
        p = os.path.join(folder, f)
        if os.path.isfile(p) and (f.upper().endswith(extensions) or f.upper() in extensions): shutil.copy(p, os.path.join(dest, f))

# 1. a private copy of the source
shutil.rmtree(WORK, ignore_errors=True)
img = os.path.join(WORK, "img"); os.makedirs(img)
copy(a.source, WORK, ".ASM", ".H", ".CMD", ".TVS", ".BIN", ".GLO", ".INC", ".LIB", "MAKEFILE")
copy(os.path.join(a.source, "IMG"), img, ".IMG", ".LOD", ".BDB", ".BDD", ".BIN", ".UNI")

# 2. Midway's LOAD20 turns the art into tables and GX.IRW
print("running LOAD20 under DOSBox-X (a couple of minutes)...", flush=True)
with tempfile.TemporaryDirectory() as t:
    copy(img, t, ".IMG", ".LOD", ".BDB", ".BDD", ".BIN", ".UNI")
    shutil.copy(os.path.join(HERE, "..", "LOAD20.EXE"), t)
    for f in ("GXJFUK.GLO", "GXKLUDGE.GLO", "GXKLUDGE.H"): shutil.copy(os.path.join(WORK, f), t)
    conf = os.path.join(t, "ld.conf")
    with open(conf, "w") as f:
        f.write('[dosbox]\nquit warning=false\n[cpu]\ncycles=max\n[autoexec]\nmount c "%s"\nc:\nset imgdir=c:\\\n'
                "load20 gx /X /TC /FC /UC > out.txt\nexit\n" % t)
    subprocess.call([dosrun.dosbox(), "-conf", conf, "-fastlaunch", "-nopromptfolder"], cwd=t,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    made = {os.path.basename(p).upper(): p for p in glob.glob(os.path.join(t, "*"))}
    if "GX.IRW" not in made: sys.exit("LOAD20 produced no GX.IRW")
    tables = [n for n in made if n.endswith(".TBL") or n.startswith(("BGND", "UNIVTBL")) or
              n in ("IMGTBL.ASM", "IMGTBL.GLO", "IMGPAL.ASM") or re.match(r"UNI\d.*\.ASM$", n)]
    for n in tables: shutil.copy(made[n], os.path.join(WORK, n))
    shutil.copy(made["GX.IRW"], os.path.join(img, "GX.IRW"))
# this LOAD20 writes one scale header more than the shipped game uses, which overflows ROM
subprocess.check_call([sys.executable, os.path.join(HERE, "trim_mips.py")] +
                      [os.path.join(WORK, n) for n in tables if n.endswith(".TBL") or n == "IMGTBL.ASM"])

# 3. Midway's developer switches in GXASM.H, and the combined include files the MAKEFILE builds
p = os.path.join(WORK, "GXASM.H"); s = open(p, "rb").read()
s = re.sub(rb"(?m)^((?:NOPIC|UNSECURE)[ \t]+equ[ \t]+)[01]", lambda m: m.group(1) + (b"0" if a.secure else b"1"), s)
open(p, "wb").write(s)
def cat(out, names):
    open(os.path.join(WORK, out), "wb").write(b"".join(open(os.path.join(WORK, n), "rb").read().rstrip(b"\x1a") for n in names))
common = "GXASM.H GXAUSSIE.H GXDISP.H GXMPROC.H GXSYS.H".split()
cat("GX.INC", common + "GXS.H GXEQU.H GXM.H GXDIP.H GXAUDN.H GXGLO.H".split())
cat("GXENEMY.INC", common + "GXEQU.H GXDIP.H GXAUDN.H".split())

# 4. assemble what the MAKEFILE lists, then link
mk = open(os.path.join(WORK, "MAKEFILE"), "rb").read().decode("latin1").replace("\r", "")
objs = [o.upper() for v in ("OBJS", "DOBJS", "SOBJS")
        for o in re.findall(r"(\S+)\.obj", re.search(r"^%s =((?:.*\\\n)*.*)" % v, mk, re.M).group(1), re.I)]
failed = []
for o in objs:
    r = subprocess.run([gspa, o + ".ASM", o + ".OBJ", o + ".LST", "-h", "-l", "-v20"], cwd=WORK, capture_output=True)
    if r.returncode or not os.path.exists(os.path.join(WORK, o + ".OBJ")): failed.append(o)
if failed: sys.exit("assembly failed: " + " ".join(failed))
print("assembled %d files" % len(objs))
for cmd in ("GXSYSTEM.CMD", "GXDIAG.CMD", "GX.CMD"):
    r = subprocess.run([gsplnk, cmd], cwd=WORK, capture_output=True, text=True, errors="replace")
    if r.returncode: sys.exit("link %s failed:\n%s" % (cmd, r.stdout[-2000:]))
print("linked: %s" % os.path.join(WORK, "GX.out"))
