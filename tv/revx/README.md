# Debugging Revolution X under TV20

**You need your own copy of the game source.** None of it is in this repository.

Also needed: the native assembler and linker, [gsp-modern](https://github.com/Asure/gsp-modern), with
`-v20` (TMS34020) support, built with `make`.

```sh
python3 tv/revx/build.py /path/to/revx-source --gsp /path/to/gsp-modern     # about 4 minutes
python3 tv/revx/run.py                                                      # then press G in TV
```

The source folder needs `MAKEFILE`, the `*.ASM`, `*.H`, `*.CMD`, `*.GLO`, `*.LIB` files and `IMG/` with the
art and `GX.LOD`. It is only read; everything is built in `tv/revx/work`.

## What the build does

1. Copies the source.
2. Runs `LOAD20.EXE` in DOSBox-X to turn the art into tables, universes and `GX.IRW` (image ROM).
3. `trim_mips.py`: this LOAD20 writes four scale headers per image where the shipped game has three,
   and the fourth overflows ROM.
4. Sets Midway's own `NOPIC` and `UNSECURE` switches in `GXASM.H`, as the emulated board has no security
   chip (`--secure` keeps the checks; the game then stops on security errors).
5. Assembles with `gspa -v20` and links with `gsplnk`.

## What run does

`GX.out` and `GX.IRW` are written straight into MAME's memory, because TV's serial load takes minutes.
TV is given a headers-only `GX.OUT`, which sets the PC to the entry point and sends nothing. Midway's
`GX.TVS` is loaded, so its watch points and macros are available.

On first start the game asks for gun calibration; MAME keeps it in its NVRAM.
