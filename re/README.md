# Reverse-engineering helpers

| Script | |
|---|---|
| `coffdump.py FILE.OUT [-s]` | sections, entry point and symbols of a TMS340 COFF file |
| `dasm.sh LO HI` | disassemble board code with MAME's debugger (start on an instruction boundary) |
| `x86refs.py`, `x86an.py START END` | disassemble `BGTOOL.EXE`, with its strings |
| `tvdis.py START END` | the same for `TV20.EXE` (run `shim/mkshim.py` first) |

The x86 scripts need `pip install capstone`. Remember that TMS340 addresses and COFF section sizes count
**bits**.
