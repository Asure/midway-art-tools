# ARTSHIM: the DOS side of the board

`ARTSHIM.COM` is a small resident program that offers the board's host interface on `INT 60h` and
forwards every access over COM1. DOSBox-X connects COM1 to a TCP socket (`serial1=nullmodem`), where
`lib/bgt_dos_proxy.py` is listening.

| File | |
|---|---|
| `mkshim.py` | assembles `ARTSHIM.COM` and patches the three programs. The addresses of every patched routine are listed here |
| `unexepack.py` | unpacks Microsoft EXEPACK files (`TV20.EXE`) |
| `ARTSHIM.COM` | ready built |

Rebuilding is only needed if you change the shim:

```sh
pip install keystone-engine
python3 shim/mkshim.py          # TRACE=1 builds a version that reports every INT 60h call
```

Serial frames: `R address count` and `W address count data` (16-bit words, bit addresses), `C` / `H`
write and read the low control byte.

Traps we hit: Keystone assembles `ret` as `66 C3` in 16-bit mode, and its label resolution hangs there,
so `mkshim.py` has its own two-pass label handling. A DOSBox-X nullmodem with no peer returns `FF`.

## Adapting another tool

Disassemble it, find the routines that touch the board (look for the host register addresses or `IN` /
`OUT`), and replace the start of each with `mov ah,N / int 60h / retf`. Arguments stay on the caller's
stack, where the resident handler reads them.
