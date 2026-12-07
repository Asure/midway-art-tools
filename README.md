# midway-art-tools

Williams / Midway's in-house DOS tools for the TMS340 ("GSP") arcade boards, running again.

These programs from the early 1990s drove a development board plugged into the PC. The board is gone,
the tools are abandoned. Here the board is **MAME**, and the original DOS programs run unmodified
apart from the few routines that touched the hardware.

| Folder | Original program | What it is | Board program | MAME machine |
|---|---|---|---|---|
| [`bgtool/`](bgtool) | `BGTOOL.EXE` 1.16 | Pseudo-3D Universe Design Tool: place objects in a 3D background world | `BGT.OUT` | `mk2` (T-unit) |
| [`newwimp/`](newwimp) | `NEWWIMP.EXE` 6.66 | Williams Image Management Program: the image library (`.IMG`) editor | `ART.OUT` | `mk2` (T-unit) |
| [`tv/`](tv) | `TV20.EXE` 5.16 | "Todd's View": source-level debugger for the TMS34020 | `GDBG20.OUT` | `revxp5` (X-unit) |

Supporting code: [`shim/`](shim) (the DOS resident driver), [`lib/`](lib) (Python bridge, launchers and
modern tools), [`mame/`](mame) (Lua), [`re/`](re) (reverse-engineering helpers).

## How it works

```
 DOS program (DOSBox-X)                                     MAME
   board routines patched to  INT 60h                        TMS340 CPU runs the original
          |                                                  board program
   ARTSHIM.COM (resident)  --COM1/TCP-->  Python proxy  --TCP-->  Lua script: read/write
                                                                  board memory
```

The PC side of these tools only ever did a handful of things to the board: set an address, read and
write words, copy blocks, poke the control register. Each of those routines was found by disassembly
and replaced by a five-byte `INT 60h` call. Everything above them is the original code.

## Quick start

You need:

* **DOSBox-X** and **MAME** (tested: DOSBox-X 2024.03.01, MAME 0.264)
* **Python 3** (standard library only)
* **ROM sets, which are not included**: `mk2` for BGTOOL and NEWWIMP, `revxp5` + `revx` for TV20

```sh
export BGT_ROMS=/path/to/roms          # or put the zips in ./roms
python3 bgtool/run.py  [folder with .IMG / .UNI files]
python3 newwimp/run.py [folder with .IMG files]
python3 tv/run.py                      # TV20 with a small test program
```

Two windows open: DOSBox-X (the tool's own screen) and MAME (the board's video). Close DOSBox-X to stop.

| Variable | Meaning |
|---|---|
| `BGT_ROMS` | ROM folder (default `./roms`) |
| `MAME`, `DOSBOX` | executables, if not on `PATH` |
| `BGT_PORT`, `BGT_DOS_PORT` | TCP ports (5034, 5100), to run two sessions side by side |

On Windows use `set` instead of `export` and `python` instead of `python3`. The launchers are plain
Python, but they have only been tested on Linux (WSL2); an earlier batch-file version of the same
chain was used successfully with NEWWIMP on Windows.

## Not included

No ROMs, no game source code and no game artwork.

The original programs (`*.EXE`, `*.OUT`) are the work of Williams / Midway and belong to their
respective rights holders. They are here to keep abandoned tools usable; this project is not
affiliated with or endorsed by anyone who owns them.
