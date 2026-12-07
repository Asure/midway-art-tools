# MAME Lua scripts

Run through MAME's `-autoboot_script`; no MAME changes needed. Both serve a line protocol on
`127.0.0.1:$BGT_PORT`: `PING`, `PEEK addr n`, `POKE addr hex`, `PC`, `SNAP file.png`, `QUIT`
(addresses are TMS340 bit addresses in hex).

| Script | Machine | |
|---|---|---|
| `bgt.lua` | `mk2` | loads `$BGT_OUT` (`BGT.OUT` or `ART.OUT`), mirrors writes to "ROM", host-interrupt handshake |
| `tv.lua` | `revxp5` | parks the CPU; vectors, `HSTCTL`, direct loading of COFF and image files |

Things that cost us time:

* Keep tap handles in global variables, or Lua collects them and the taps stop after a few seconds.
* Do not `soft_reset` from an autoboot script: the script runs again on every reset.
* Large lines wedge the socket; the client sends memory in 1 KB pieces.
