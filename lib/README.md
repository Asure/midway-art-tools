# Python code

| File | |
|---|---|
| `bgt_dos_proxy.py` | serial frames from DOSBox-X to memory reads and writes in MAME |
| `dosrun.py` | shared launcher: builds the C: drive, writes the DOSBox-X config, starts everything |
| `bgtool.py` | MAME launcher and bridge client; also a command line for `BGT.OUT` |
| `bgtimg.py`, `bgtbdd.py` | `.IMG` libraries, `.BDD` / `.BDB` backgrounds |
| `bgtuni.py` | `.UNI` universe files |
| `bgtasm.py`, `bgtmod.py` | `BGNDTBL.ASM` background modules: view, live-reload, edit |
| `bgtedit.py` | keyboard object editor |
| `bgtseq.py` | animation sequences |

Only the standard library is needed. The MAME bridge accepts one client at a time.
