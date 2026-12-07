# BGTOOL: Pseudo-3D Universe Design Tool (Williams, 1991)

A mouse-driven editor that builds a "universe": a 3D background of scaled objects over sky and ground.
The PC program holds the menus; `BGT.OUT`, running on the board, draws the world.

| File | |
|---|---|
| `BGTOOL.EXE` | the original |
| `BGTOOLP.EXE` | the same with its board routines patched to `INT 60h` (made by `../shim/mkshim.py`) |
| `BGT.OUT` | the TMS34010 program for the board (COFF) |

## Run

```sh
python3 bgtool/run.py [folder with .IMG and .UNI files]
```

The title bar should read `BGtool Ver 1.16 : GSP Ver 1.05`: the second number comes from the board, so
it proves the whole chain works. Menus open with the mouse. Load image libraries with
**GENERAL > Open WIMP File** (the image list is empty until then). The 3D view is in the MAME window.

The mouse is read as relative motion, so click into DOSBox-X to capture it. Without a mouse the cursor
keys and keypad move the pointer.

**Status:** the UI starts, talks to the board and shows live cursor, scroll and universe values.
Loading and saving universes through the DOS menus has not been tested.

## How we made it work

1. **Found the board.** BGTOOL reads `ARTADDR` and talks to a TMS34010 host interface (address, data
   and control registers), memory-mapped or at an I/O port. We use `ARTADDR=2c0`.
2. **Found the machine.** `BGT.OUT`'s symbols and register addresses match Midway's T-unit, so MAME's
   `mk2` driver is nearly the right board. (`mk3` looks close but has colour RAM elsewhere.)
3. **Booted the board program.** `mame/bgt.lua` writes the COFF sections into memory and jumps to the
   entry point instead of letting the game start. `BGT.OUT` expects RAM where MK2 has ROM, so those
   writes are mirrored into the ROM and graphics regions.
4. **Replaced the hardware access.** Seven routines (set address, read/write word, block read/write,
   control byte) became `INT 60h` calls served by `ARTSHIM.COM`.
5. **Stand-in for `sdbl`.** BGTOOL spawns Williams' downloader, which is lost. A batch file takes its
   place, because MAME has the program loaded already.

## A modern alternative: the Python tools

The mailbox protocol of `BGT.OUT` is decoded well enough to drive it without BGTOOL (87 commands,
see `CMDS` in `../lib/bgtool.py`):

```sh
python3 lib/bgtool.py launch version ';' img LOGO.IMG 0 ';' wait 1 ';' snap out.png
python3 lib/bgtool.py launch uni LEVEL.UNI ';' wait 2 ';' snap level.png   # original .UNI files
python3 lib/bgtmod.py BGNDTBL.ASM MODULE          # show a background module, live-reload on save
python3 lib/bgtmod.py BGNDTBL.ASM MODULE --edit   # move blocks on screen, save back to the .ASM
```

Findings worth knowing: `.UNI` files are decoded (43 real files round-trip byte for byte; the module
tail is kept but not interpreted), and objects are only drawn for 0 < Z < 1, which matches the format.
