#!/usr/bin/env python3
"""mkshim.py - build the DOS side of the BGTOOL<->MAME shim (needs `pip install keystone-engine`, e.g. in a venv).

  dos/ARTSHIM.COM   TSR: INT 60h = software model of the TMS34010 host interface (HSTADR/HSTCTL/HSTDATA with INCW=ctl-hi bit 3, INCR=bit 4; BGTOOL uses 0x98 to write, 0x18 to read), forwarding every
                    GSP memory access over COM1 (115200 8N1) as frames:  'R' addr32 count16 -> count*2 bytes | 'W' addr32 count16 data -> 0x06
                    (addr = GSP BIT address, little endian; the host side is tools/bgt_dos_proxy.py).
  dos/BGTOOLP.EXE   BGTOOL.EXE with its 7 board-access routines (image 0x13b82.. : ctl rd/wr, data rd/wr, set addr, block wr/rd)
                    replaced by `mov ah,N / int 60h / retf` stubs (the stack arguments stay where the original routines found them).
"""
import os, re, struct, sys
from keystone import Ks, KS_ARCH_X86, KS_MODE_16
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
ks = Ks(KS_ARCH_X86, KS_MODE_16)
def asm(src, addr):
    """Two-pass assembler: keystone encodes plain instructions one at a time (its own label resolution hangs in 16-bit mode);
    branches (jmp/call near, jcc/loop/jcxz short) and `mov dx, LABEL` are encoded here."""
    items = []                                   # (kind, data)
    for ln in src.splitlines():
        t = ln.split(';')[0].strip()
        if not t: continue
        while ':' in t.split(' ')[0] and not t.startswith('db'):
            lab, _, t = t.partition(':'); items.append(('label', lab.strip())); t = t.strip()
            if not t: break
        if not t: continue
        m = t.split()[0]
        if m == 'db':
            body = t[2:].strip(); out = bytearray()
            for part in [p.strip() for p in body.replace("', ", "'|").split('|')]:
                for q in part.split(','):
                    q = q.strip()
                    if q.startswith("'"): out += q.strip("'").encode()
                    elif q: out.append(int(q, 0))
            items.append(('bytes', bytes(out)))
        elif m == 'ret': items.append(('bytes', b'\xc3'))      # keystone emits a 32-bit `66 c3` in 16-bit mode
        elif m in ('jmp', 'call') or m in JCC:
            items.append((m, t.split(None, 1)[1].strip()))
        elif m == 'mov' and t.replace(' ', '').startswith('movdx,') and re.fullmatch(r'[A-Za-z_]\w*', t.split(',')[1].strip()):
            items.append(('movdx', t.split(',')[1].strip()))
        else:
            items.append(('bytes', bytes(ks.asm(t, 0)[0])))
    size = lambda it: len(it[1]) if it[0] == 'bytes' else 0 if it[0] == 'label' else 3 if it[0] in ('jmp', 'call', 'movdx') else 2
    labels = {}; pc = addr
    for it in items:
        if it[0] == 'label': labels[it[1]] = pc
        pc += size(it)
    out = bytearray(); pc = addr
    for it in items:
        k, d = it; n = size(it); end = pc + n
        if k == 'bytes': out += d
        elif k == 'jmp': out += b'\xe9' + struct.pack('<h', labels[d] - end)
        elif k == 'call': out += b'\xe8' + struct.pack('<h', labels[d] - end)
        elif k == 'movdx': out += b'\xba' + struct.pack('<H', labels[d] if d in labels else int(d, 0))
        elif k != 'label':
            rel = labels[d] - end
            if not -128 <= rel <= 127: raise ValueError("short jump %s %s out of range (%d)" % (k, d, rel))
            out += bytes([JCC[k], rel & 0xff])
        pc = end
    return bytes(out)
JCC = {'je': 0x74, 'jz': 0x74, 'jne': 0x75, 'jnz': 0x75, 'jcxz': 0xe3, 'loop': 0xe2, 'jb': 0x72, 'jae': 0x73}

TRACE = """    mov al, 0x54
    call tx
    mov al, byte ptr cs:[0x109]
    call tx
    mov al, byte ptr cs:[0x107]
    call tx
    mov ax, word ptr [bp+26]
    call txw
    mov ax, word ptr [bp+28]
    call txw
"""
VEC = 0x60
ADDRLO, ADDRHI, CTL = 0x103, 0x105, 0x107      # 0x109 = saved function number          # variables in the PSP-adjacent header (cs:)
RES_T = r"""
handler:
    sti
    push bx
    push cx
    push dx
    push si
    push di
    push ds
    push es
    push bp
    mov bp, sp
    cld
    mov byte ptr cs:[0x109], ah
TRACEHOOK
    mov ah, byte ptr cs:[0x109]
    ; frame: [bp+16]=ip [18]=cs [20]=flags [22]=retip [24]=retcs  args: [26] [28] [30]
    cmp ah, 1
    jne nx1
    jmp f_rdctl
nx1:
    cmp ah, 2
    jne nx2
    jmp f_wrctl
nx2:
    cmp ah, 3
    jne nx3
    jmp f_wrdata
nx3:
    cmp ah, 4
    jne nx4
    jmp f_rddata
nx4:
    cmp ah, 5
    jne nx5
    jmp f_setaddr
nx5:
    cmp ah, 6
    jne nx6
    jmp f_blkwr
nx6:
    cmp ah, 7
    jne nx7
    jmp f_blkrd
nx7:
    cmp ah, 8
    jne nx8
    jmp f_cmd2
nx8:
    cmp ah, 9
    jne nx9
    jmp f_cmdbuf
nx9:
    cmp ah, 10
    jne nx10
    jmp f_res4
nx10:
    cmp ah, 11
    jne nx11
    jmp f_xblk
nx11:
    cmp ah, 12
    jne nx12
    jmp f_clrctl
nx12:
    cmp ah, 13
    jne nx13
    jmp f_pal
nx13:
    cmp ah, 14
    jne nx14
    jmp f_tvaddr
nx14:
    cmp ah, 15
    jne nx15
    jmp f_wrlong
nx15:
    cmp ah, 16
    jne nx16
    jmp f_rdlong
nx16:
    cmp ah, 17
    jne nx17
    jmp f_rdctlh
nx17:
    cmp ah, 18
    jne nx18
    jmp f_wrctlh
nx18:
    cmp ah, 19
    jne nx19
    jmp f_tvblkrd
nx19:
    cmp ah, 20
    jne nx20
    jmp f_tvblkwr
nx20:
    jmp done
f_rdctl:
    mov al, byte ptr cs:[0x107]
    xor ah, ah
    jmp done
f_wrctl:
    mov al, byte ptr [bp+26]
    mov byte ptr cs:[0x107], al
    jmp done
f_setaddr:
    mov al, byte ptr [bp+30]
    mov byte ptr cs:[0x107], al
    mov ax, word ptr [bp+26]
    mov word ptr cs:[0x103], ax
    mov ax, word ptr [bp+28]
    mov word ptr cs:[0x105], ax
    jmp done
f_wrdata:
    mov cx, 1
    mov al, 0x57
    call sendhdr
    mov ax, word ptr [bp+26]
    call txw
    call rx
    test byte ptr cs:[0x107], 0x08
    jnz js1
    jmp done
js1:
    call incaddr
    jmp done
f_rddata:
    mov cx, 1
    mov al, 0x52
    call sendhdr
    call rx
    mov bl, al
    call rx
    mov ah, al
    mov al, bl
    test byte ptr cs:[0x107], 0x10
    jnz js2
    jmp done
js2:
    push ax
    call incaddr
    pop ax
    jmp done
f_blkwr:
    mov cx, word ptr [bp+30]
    jcxz jc3
    jmp js3
jc3:
    jmp done
js3:
    lds si, dword ptr [bp+26]
    test byte ptr cs:[0x107], 0x08
    jnz bw_inc
    ; no auto-increment: every word lands on the same address, only the last one is visible
    push cx
    mov ax, cx
    dec ax
    shl ax, 1
    add si, ax
    pop cx
    mov cx, 1
    mov al, 0x57
    call sendhdr
    lodsw
    call txw
    call rx
    jmp done
bw_inc:
    mov al, 0x57
    call sendhdr
    push cx
bw_l:
    lodsb
    call tx
    lodsb
    call tx
    loop bw_l
    pop cx
    call rx
    call incaddrn
    jmp done
f_blkrd:
    mov cx, word ptr [bp+30]
    jcxz jc4
    jmp js4
jc4:
    jmp done
js4:
    les di, dword ptr [bp+26]
    test byte ptr cs:[0x107], 0x10
    jnz br_inc
    mov cx, 1
    mov al, 0x52
    call sendhdr
    call rx
    mov bl, al
    call rx
    mov bh, al
    mov cx, word ptr [bp+30]
br_same:
    mov ax, bx
    stosw
    loop br_same
    jmp done
br_inc:
    mov al, 0x52
    call sendhdr
    push cx
br_l:
    call rx
    stosb
    call rx
    stosb
    loop br_l
    pop cx
    call incaddrn
    jmp done
f_cmd2:
    ; NEWWIMP: send a command to the mailbox + interrupt the GSP.  args [26]=msg type [28]=cmd [30]=p1 [32]=p2
    mov word ptr cs:[0x103], 0xfa00
    mov word ptr cs:[0x105], 0xffff
    mov cx, 3
    mov al, 0x57
    call sendhdr
    mov ax, word ptr [bp+28]
    call txw
    mov ax, word ptr [bp+30]
    call txw
    mov ax, word ptr [bp+32]
    call txw
    call rx
    jmp interrupt
f_cmdbuf:
    ; args [26]=type [28]=cmd [30]=off [32]=seg [34]=count words
    mov word ptr cs:[0x103], 0xfa00
    mov word ptr cs:[0x105], 0xffff
    mov cx, word ptr [bp+34]
    inc cx
    mov al, 0x57
    call sendhdr
    mov ax, word ptr [bp+28]
    call txw
    mov cx, word ptr [bp+34]
    lds si, dword ptr [bp+30]
fb_l:
    lodsb
    call tx
    lodsb
    call tx
    loop fb_l
    call rx
interrupt:
    mov al, byte ptr [bp+26]
    or al, 8
    call ctlw
    mov cx, 700
fi_p:
    call ctlr
    test al, 0x80
    jnz fi_got
    loop fi_p
    mov ax, 0xff00
    jmp done
fi_got:
    and ax, 0x70
    jmp done
f_res4:
    mov word ptr cs:[0x103], 0xfb00
    mov word ptr cs:[0x105], 0xffff
    mov cx, 4
    mov al, 0x52
    call sendhdr
    mov di, 0x5119
    push ds
    pop es
    mov cx, 8
fr_l:
    call rx
    stosb
    loop fr_l
    jmp done
f_clrctl:
    xor al, al
    call ctlw
    jmp done
f_xblk:
    ; args [26]=seg [28]=si [30]=count words [32]=colour offset
    mov cx, word ptr [bp+30]
    jcxz xb_done
    mov bx, word ptr [bp+32]
    mov al, 0x57
    call sendhdr
    mov ds, word ptr [bp+26]
    mov si, word ptr [bp+28]
    mov cx, word ptr [bp+30]
xb_l:
    lodsw
    or al, al
    jz xb_1
    add al, bl
xb_1:
    or ah, ah
    jz xb_2
    add ah, bl
xb_2:
    call tx
    mov al, ah
    call tx
    loop xb_l
    call rx
    mov cx, word ptr [bp+30]
    call incaddrn
xb_done:
    jmp done
f_pal:
    ; palette upload into colour RAM: args [26]=count [28]=off [30]=seg [32],[34] = start words
    mov bx, word ptr [bp+32]
    inc bx
    mov cl, 4
    shl bx, cl
    mov dx, word ptr [bp+34]
    mov cl, 4
    ror dx, cl
    add bx, dx
    xor dx, dx
    adc dx, 0x180
    mov word ptr cs:[0x103], bx
    mov word ptr cs:[0x105], dx
    mov cx, word ptr [bp+26]
    dec cx
    jcxz fp_done
    mov al, 0x57
    call sendhdr
    lds si, dword ptr [bp+28]
    add si, 2
fp_l:
    lodsb
    call tx
    lodsb
    call tx
    loop fp_l
    call rx
fp_done:
    jmp done
; --- TV20 (34020 debugger). Its 32-bit routines; no auto-increment except in block moves ---
f_tvaddr:                           ; SetGSPAddr(lo, hi); TV's GetGSPAddr reads its own cache at DS:41CE/41CC
    mov ax, word ptr [bp+26]
    mov word ptr cs:[0x103], ax
    mov word ptr [0x41ce], ax
    mov ax, word ptr [bp+28]
    mov word ptr cs:[0x105], ax
    mov word ptr [0x41cc], ax
    mov byte ptr cs:[0x107], 0
    jmp done
f_wrlong:                           ; WrGSPLong(lo, hi)
    mov cx, 2
    mov al, 0x57
    call sendhdr
    mov ax, word ptr [bp+26]
    call txw
    mov ax, word ptr [bp+28]
    call txw
    call rx
    test byte ptr cs:[0x103], 0x10
    jz wl_done
    call incaddr
wl_done:
    jmp done
f_rdlong:                           ; RdGSPLong() -> DX:AX (DX goes into the saved register at [bp+10])
    mov cx, 2
    mov al, 0x52
    call sendhdr
    call rx
    mov bl, al
    call rx
    mov bh, al
    call rx
    mov dl, al
    call rx
    mov dh, al
    mov word ptr [bp+10], dx
    test byte ptr cs:[0x103], 0x10
    jz rl_done
    call incaddr
rl_done:
    mov ax, bx
    jmp done
f_rdctlh:                           ; AL = HSTCTLH (high byte of the word at C0000100)
    mov word ptr cs:[0x103], 0x0100
    mov word ptr cs:[0x105], 0xc000
    mov cx, 1
    mov al, 0x52
    call sendhdr
    call rx
    call rx
    xor ah, ah
    jmp done
f_wrctlh:                           ; write HSTCTLH = arg & E7 (NMI 01, NMIM 02, CF 40, HLT 80); the port write also zeroes HSTCTLL
    mov word ptr cs:[0x103], 0x0100
    mov word ptr cs:[0x105], 0xc000
    mov cx, 1
    mov al, 0x57
    call sendhdr
    xor al, al
    call tx
    mov al, byte ptr [bp+26]
    and al, 0xe7
    call tx
    call rx
    xor al, al
    call ctlw
    jmp done
f_tvblkrd:                          ; GSPBlkRd(far ptr, count, lo, hi): same stack layout as BGTOOL's block read plus the address
    mov ax, word ptr [bp+32]
    mov word ptr cs:[0x103], ax
    mov ax, word ptr [bp+34]
    mov word ptr cs:[0x105], ax
    mov byte ptr cs:[0x107], 0x18
    jmp f_blkrd
f_tvblkwr:
    mov ax, word ptr [bp+32]
    mov word ptr cs:[0x103], ax
    mov ax, word ptr [bp+34]
    mov word ptr cs:[0x105], ax
    mov byte ptr cs:[0x107], 0x18
    jmp f_blkwr
done:
    pop bp
    pop es
    pop ds
    pop di
    pop si
    pop dx
    pop cx
    pop bx
    iret
; --- helpers ---
ctlw:                               ; write host control low byte = AL
    push ax
    mov al, 0x43
    call tx
    pop ax
    xor ah, ah
    call txw
    xor ax, ax
    call txw
    call txw
    call rx
    ret
ctlr:                               ; AL = host control low byte (MSGIN/INTIN/MSGOUT/INTOUT as modelled by the MAME side)
    mov al, 0x48
    call tx
    xor ax, ax
    call txw
    call txw
    call txw
    call rx
    xor ah, ah
    ret
tx:                                 ; send AL
    push dx
    push ax
    mov dx, 0x3fd
txw1:
    in al, dx
    test al, 0x20
    jz txw1
    pop ax
    mov dx, 0x3f8
    out dx, al
    pop dx
    ret
txw:                                ; send AX little endian
    push ax
    call tx
    pop ax
    mov al, ah
    call tx
    ret
rx:                                 ; AL = next byte from the host
    push dx
    mov dx, 0x3fd
rxw1:
    in al, dx
    test al, 1
    jz rxw1
    mov dx, 0x3f8
    in al, dx
    pop dx
    ret
sendhdr:                            ; AL = cmd, CX = word count, addr from cs: vars
    call tx
    mov ax, word ptr cs:[0x103]
    call txw
    mov ax, word ptr cs:[0x105]
    call txw
    mov ax, cx
    call txw
    ret
incaddr:                            ; addr += 16 bits (one word)
    mov cx, 1
incaddrn:                           ; addr += CX words
    push ax
    push dx
    mov ax, cx
    mov dx, 16
    mul dx                          ; dx:ax = cx*16
    add word ptr cs:[0x103], ax
    adc word ptr cs:[0x105], dx
    pop dx
    pop ax
    ret
"""
RES = RES_T.replace("TRACEHOOK", TRACE if os.environ.get("TRACE") else "")
INIT = r"""
init:
    ; COM1 115200 8N1, no interrupts
    mov dx, 0x3fb
    mov al, 0x80
    out dx, al
    mov dx, 0x3f8
    mov al, 1
    out dx, al
    inc dx
    xor al, al
    out dx, al
    mov dx, 0x3fb
    mov al, 3
    out dx, al
    mov dx, 0x3fc
    mov al, 3
    out dx, al
    mov dx, 0x3fa
    xor al, al
    out dx, al
    ; hook INT 60h
    mov ax, 0x2560
    mov dx, 0x110
    int 0x21
    mov ah, 9
    mov dx, msg
    int 0x21
    mov dx, RESEND
    mov cl, 4
    shr dx, cl
    inc dx
    mov ax, 0x3100
    int 0x21
msg: db 'ARTSHIM: TMS34010 host interface on INT 60h -> COM1', 13, 10, '$'
"""
if __name__ == "__main__":
    resend = 0x110 + len(asm(RES, 0x110))
    body = asm(RES + INIT.replace("RESEND", str(resend)), 0x110)
    head = b"\xe9" + struct.pack("<h", resend - 0x103) + bytes(13)       # jmp init ; variables at 0x103..
    com = head + body
    print("ARTSHIM.COM %d bytes, resident to %#x" % (len(com), resend))
    open(os.path.join(HERE, "ARTSHIM.COM"), "wb").write(com)
    print("ARTSHIM.COM %d bytes, resident to %#x" % (len(com), resend))
    # --- patch the DOS programs: every board routine becomes `mov ah,N / int 60h / retf` ---
    def patch(src, dst, hdr, routines):
        exe = bytearray(open(src, "rb").read())
        for off, n in routines.items():
            o = hdr + off; was = bytes(exe[o:o + 5]); exe[o:o + 5] = bytes([0xb4, n, 0xcd, VEC, 0xcb])
            print("  %s: patched %#x (fn %d): %s -> %s" % (os.path.basename(dst), off, n, was.hex(), exe[o:o + 5].hex()))
        open(dst, "wb").write(exe)
    at = lambda *p: os.path.join(ROOT, *p)
    patch(at("bgtool", "BGTOOL.EXE"), at("bgtool", "BGTOOLP.EXE"), 0x2c00,
          {0x13b82: 1, 0x13b9f: 2, 0x13ca0: 3, 0x13cc6: 4, 0x13ce4: 5, 0x13d2e: 6, 0x13d6a: 7})
    patch(at("newwimp", "NEWWIMP.EXE"), at("newwimp", "NEWWIMPP.EXE"), 0x5000,
          {0x25676: 3, 0x2569c: 4, 0x256ba: 5, 0x25704: 8, 0x25737: 9, 0x25776: 10, 0x257bb: 11, 0x25920: 12, 0x25942: 13})
    # TV20.EXE is EXEPACKed: unpack it first (the unpacked copy is also what re/tvdis.py reads)
    import unexepack
    image, relocs, regs, minalloc = unexepack.unpack(open(at("tv", "TV20.EXE"), "rb").read())
    unexepack.write_mz(at("tv", "TV20U.EXE"), image, relocs, regs, minalloc)
    patch(at("tv", "TV20U.EXE"), at("tv", "TV20P.EXE"), 0x3200,
          {0x2bfda: 3, 0x2bff3: 4, 0x2c004: 15, 0x2c048: 16, 0x2c084: 14, 0x2c1c4: 17, 0x2c1de: 18, 0x2c207: 19, 0x2c299: 20})
