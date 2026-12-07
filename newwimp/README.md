# NEWWIMP: Williams Image Management Program 6.66

The art tool: import pictures, cut images out of them on the board's "target screen", edit pixels,
palettes, animation points and sequences, and save `.IMG` libraries.

| File | |
|---|---|
| `NEWWIMP.EXE` | the original |
| `NEWWIMPP.EXE` | patched to `INT 60h` (made by `../shim/mkshim.py`) |
| `ART.OUT` | the board program (GSP Art 3.08) |

## Run

```sh
python3 newwimp/run.py [folder with .IMG files]
```

The status line should show `WIMP version 6.66, GSP Art version 3.08`.

1. **GENERAL > Load Image File**, pick a library.
2. **IMAGES > Directory**, click the *numbers* of the images you want (a `*` marks them).
3. **RANGE1 > Show Imgs**, choose single point or separately.
4. "Click on Target": move the mouse **past the left edge** of the DOSBox-X window. That switches
   NEWWIMP to the target screen; click there and the image appears in the MAME window.

Click into DOSBox-X first to capture the mouse. Images are anchored by their animation point, so one
placed near the top or left edge is clipped. Keyboard: arrows move, Enter = left click, Esc = right.

**Status:** loading libraries and showing images works (confirmed on Windows). Importing, extracting,
palette editing and saving have not been tested.

## How we made it work

* `ART.OUT` boots on MAME `mk2` with `mame/bgt.lua`, like `BGT.OUT`.
* Unlike BGTOOL, it does not poll a mailbox. It uses the 34010 **host interrupt handshake**: the PC
  writes parameters, then a message number with the interrupt bit, and waits for the board's reply
  bit. MAME has no host side for that, so the Lua script models it with taps on `HSTCTL`.
* The shim patches nine routines, including the command send/receive and palette upload.
* Two bugs of ours that you might meet in similar projects:
  * Images came out as noise: on `mk2` the CPU and the blitter read image memory at different offsets
    of the graphics region. Uploads are now written to both.
  * The screen flickered: `ART.OUT` installs its interrupt vectors at run time, in what is ROM on this
    machine, so MK2's frame handler kept running. The write mirror now covers the vector area.
