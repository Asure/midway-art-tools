# TV20: Todd's View, the GSP source debugger (3/25/94, X-unit)

Registers, source listing, watch windows and structure views for a program running on the board, with
the resident monitor `GDBG20.OUT`.

| File | |
|---|---|
| `TV20.EXE` / `TV20P.EXE` | original (EXEPACKed) / patched |
| `GDBG20.OUT` | monitor TV loads into the board |
| `LOAD20.EXE` | Midway's art loader, used by `revx/build.py` |
| `TV.HLP`, `TVKEYS.TXT` | key help (press **H** in TV) and the longer list |
| `tv_map.py`, `tv_lst.py` | make linker maps and assembler listings readable by TV |
| `tvtest/` | a five-instruction test program |
| `revx/` | [debugging Revolution X](revx) |

## Run

```sh
python3 tv/run.py                  # the test program
python3 tv/run.py FOLDER NAME      # NAME.out, NAME.map, NAME.lst and *.asm in FOLDER
```

`G` runs, **Space** halts, `s` steps. PC and registers only update while halted; after a halt, `s` also
brings the source window to the PC.

Your program must run from X-unit RAM (`20000000` up). `GDBG20` sits at `20FFA000` and the stack starts
at `207FFFF0`.

**Status:** loading, source display, run, halt, single step and help work. Breakpoints and most other
keys are untried (they are marked in `TVKEYS.TXT`). Instructions can show as `BAD OPCODE` in the header.

## How we made it work

* TV targets the Midway **X-unit** (TMS34020), so the machine is MAME's `revxp5`. `mame/tv.lua` parks
  the CPU in an idle loop on the first frame, so the game never boots, and TV loads its own monitor.
* The 34020 bus is 32 bits wide: memory taps must be 32-bit aligned.
* TV's interrupt vectors are written to RAM at `20FFFC00`; the script copies them to where this
  machine fetches vectors. Without that TV reports "GSP is not responding".
* TV20 is EXEPACKed. `shim/unexepack.py` unpacks it before nine port routines are patched.
* **Listings.** TV reads the output of the 6.10 assembler only in a "crunched" binary form (line
  number, address, source). `tv_lst.py` produces it.
* **Maps.** TV matches the PC to a listing using the section origin, so it must be the run address, and
  it holds at most 3000 global symbols. `tv_map.py` handles both.
* `TV.HLP` is nine lines because TV's help window holds nine and does not scroll.
