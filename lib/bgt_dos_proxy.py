#!/usr/bin/env python3
"""bgt_dos_proxy.py - host side of the DOS shim: DOSBox-X COM1 (nullmodem server) <-> MAME bridge (PEEK/POKE on GSP memory).

Frames from dos/ARTSHIM.COM:  'R' addr32 count16  -> reply count*2 bytes     'W' addr32 count16 <count*2 bytes> -> reply 0x06
(addr = GSP BIT address, count in 16-bit words, little endian).  Launches MAME (windowed) itself. Usage: bgt_dos_proxy.py [dosbox_port=5100]   (env BGT_PROXY_LOG=1 logs frames)
"""
import os, socket, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bgtool

def recvn(s, n):
    buf = b""
    while len(buf) < n:
        c = s.recv(n - len(buf))
        if not c: raise EOFError
        buf += c
    return buf

def serve(b, port=5100, log=False):
    while True:
        try: s = socket.create_connection(("127.0.0.1", port), timeout=1); break
        except OSError: time.sleep(0.3)
    s.settimeout(None); s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    print("proxy: connected to DOSBox-X COM1 on port", port, flush=True); nframes = 0
    try:
        while True:
            cmd = recvn(s, 1)
            if cmd == b"T":      # trace frame from a TRACE=1 build of ARTSHIM: fn, ctl, arg1, arg2
                fn, ctl, a1, a2 = struct.unpack("<BBHH", recvn(s, 6)); print("proxy: INT60 fn=%d ctl=%02x arg1=%04x arg2=%04x" % (fn, ctl, a1, a2), flush=True); continue
            addr, cnt = struct.unpack("<IH", recvn(s, 6)); n = cnt * 2
            if cmd == b"C":      # write host control low byte (value in the addr field) -> MAME-side HSTCTL model
                b._tx("HCTLW %x" % (addr & 0xff)); s.sendall(b"\x06")
                if log and (addr & 0xff): print("proxy: MSG type %d (ctl %02x)" % (addr & 7, addr & 0xff), flush=True)
                continue
            if cmd == b"H":      # read it
                s.sendall(bytes([int(b._tx("HCTLR"), 16)])); continue
            if cmd == b"R":
                data = b"".join(b.peek(addr + o * 8, min(512, n - o)) for o in range(0, n, 512))
                s.sendall(data)
            elif cmd == b"W":
                data = recvn(s, n); b.poke(addr, data); s.sendall(b"\x06")
            else: print("proxy: bad frame %r" % cmd, flush=True); continue
            nframes += 1
            if log: print("proxy: %s %08x x%d %s" % (cmd.decode(), addr, cnt, (data[:16].hex() if n else "")), flush=True)
    except EOFError: print("proxy: DOSBox-X closed (%d frames)" % nframes, flush=True)

def start_dosbox(exe, dosdir, conf="dbx.conf"):
    """DOSBox-X with dosdir/dbx.conf (COM1 = nullmodem server on tcp 5100); started only after MAME is up so BGTOOL's first board access finds the proxy."""
    import subprocess
    return subprocess.Popen([exe, "-conf", conf, "-nopromptfolder"], cwd=dosdir)

if __name__ == "__main__":
    proc = bgtool.launch(); time.sleep(3); b = bgtool.connect(); print("proxy: MAME bridge up", flush=True)      # the bridge accepts ONE client: this process owns it
    for f in filter(None, os.environ.get("BGT_PRELOAD", "").split(os.pathsep)):      # tv.lua only: .out and .irw put into memory directly
        cmd = "LOADIRW" if f.lower().endswith(".irw") else "LOADCOFF"
        print("proxy: preloaded %s bytes from %s" % (b._tx("%s %s" % (cmd, os.path.abspath(f))), f), flush=True)
    a = sys.argv[1:]; dos = None
    if "--dosbox" in a: i = a.index("--dosbox"); dos = tuple(a[i + 1:i + 4]); del a[i:i + 4]       # --dosbox EXE DOSDIR [CONF]
    port = int(a[0]) if a else 5100
    if dos:
        threading_dos = start_dosbox(*dos)
        def _wait():       # when DOSBox-X is closed, take MAME down as well
            threading_dos.wait(); print("proxy: DOSBox-X exited", flush=True); proc.kill(); os._exit(0)
        import threading; threading.Thread(target=_wait, daemon=True).start()
    serve(b, port, bool(os.environ.get("BGT_PROXY_LOG")))
