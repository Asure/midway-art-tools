"""bgtseq — animation sequences on the BGT.OUT board (BGTOOL's "Seqs").

Protocol (from the GSP handlers):
  ALLOC_SEQ(n)               -> pointer P to space for n frames (+ terminator); each entry is 48 bits: long IHDR pointer + word ticks
  ADD_TO_SEQ(P, ihdr, ticks) -> writes one entry at P (the host advances P by 48 bits itself)
  TERMIN8_SEQ(P_end)         -> writes the 0 terminator after the last entry
  OBJECT_CREATE reply        -> first long of the reply params is the new object's block address
  ANIMATE_OBJECT(seq, obj)   -> object block address is the SECOND param (FA30), the sequence pointer the first (FA10)
"""
import struct

def build(b, dl, frames):
    """frames = [(lib, image, ticks), ...] -> sequence pointer"""
    rep, out = b.call("ALLOC_SEQ", len(frames))
    if rep != 1 or not out[0]: raise RuntimeError("ALLOC_SEQ failed rep=%d" % rep)
    seq = ptr = out[0] & 0xFFFFFFFF
    for lib, im, ticks in frames:
        b.call("ADD_TO_SEQ", ptr, dl.image(lib, im), ticks); ptr += 48
    b.call("TERMIN8_SEQ", ptr); return seq

def create_animated(b, dl, frames, x, y, z, seq=None):
    """create an object showing frames[0] at world (x,y,z) (16.16) and start the animation; returns (object block address, sequence pointer)"""
    seq = seq or build(b, dl, frames); lib, im, _ = frames[0]
    b.call("SET_CURSOR_WRLD", x, y, z)
    rep, out = b.raw_call(16, struct.pack("<IIH", dl.image(lib, im), 0, 0))
    if rep != 1: raise RuntimeError("OBJECT_CREATE failed rep=%d" % rep)
    obj = struct.unpack("<I", out[:4])[0]; b.call("STICK_CUR_OBJ", 0, 0, 0)
    b.call("ANIMATE_OBJECT", seq, obj); return obj, seq
