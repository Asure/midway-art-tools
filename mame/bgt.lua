-- bgt.lua — MAME bridge for BGT.OUT (the BGTOOL GSP program).
--   mame mk3 -rompath <roms> -autoboot_script mame/bgt.lua      (env: BGT_OUT, BGT_PORT, BGT_TRACE)
-- Boots BGT.OUT on the GSP of a T-Unit machine and serves a line protocol on 127.0.0.1:BGT_PORT:
--   PING                      -> OK
--   PEEK <bitaddr> <nbytes>   -> OK <hex>
--   POKE <bitaddr> <hex>      -> OK
--   CALL <cmd> [hexparams]    -> OK <reply4> <hex tparams>   (runs the HCOMM mailbox protocol)
--   SNAP <file.png>           -> OK
--   QUIT
-- All addresses are TMS34010 bit addresses (hex), like the COFF file uses.
local path = os.getenv("BGT_OUT") or "BGT.OUT"
local port = os.getenv("BGT_PORT") or "5034"
local trace = os.getenv("BGT_TRACE")
local f = assert(io.open(path, "rb")); local d = f:read("a"); f:close()
local function u16(o) return (string.unpack("<I2", d, o+1)) end
local function u32(o) return (string.unpack("<I4", d, o+1)) end
local nsec, opt = u16(2), u16(16)
local entry = u32(20+16)
local secs, off = {}, 20 + opt
for i = 1, nsec do
  secs[#secs+1] = {name=(d:sub(off+1, off+8):gsub("%z.*","")), addr=u32(off+8), bits=u32(off+16), raw=u32(off+20), flags=u16(off+32)}
  off = off + 40
end

local mach = manager.machine
local rom   = mach.memory.regions[":maincpu"]   -- GSP boot ROM region (FF800000..)
local gfx   = mach.memory.regions[":video"] or mach.memory.regions[":gfxrom"]   -- image ROM (IROM, 02000000..); name differs by MAME version
local cpu   = mach.devices[":maincpu"]
local prog  = cpu.spaces["program"]
local ROMBASE, GFXBASE = 0xff800000, 0x02000000
local MB_HCOMM, MB_PARMS, MB_REPLY, MB_TPARMS = 0xfffffa00, 0xfffffa10, 0xfffffb00, 0xfffffb10

-- byte accessors on bit addresses; ROM-space and IROM go through their regions
local function rd8(a)
  if a >= ROMBASE then return rom:read_u8((a - ROMBASE) // 8)
  elseif a >= GFXBASE and a < 0x08000000 then return gfx:read_u8(a // 8)
  else return prog:read_u8(a) end
end
local function wr8(a, v)
  if a >= ROMBASE then
    rom:write_u8((a - ROMBASE) // 8, v)
    -- the blitter reads image data at (bitaddr - F8000000) from the gfx ROM: mirror code-ROM (cursor image etc.)
    if a < 0xffe00000 then gfx:write_u8((a - 0xf8000000) // 8, v) end
  elseif a >= GFXBASE and a < 0x08000000 then
    gfx:write_u8(a // 8, v)                                  -- where the DMA blitter reads IROM
    -- CPU reads of IROM (PIXBLT: ART.OUT draws this way) come from gfx offset 800000 on mk2 (checked with CPUR/GFXFIND)
    local c = 0x800000 + (a - GFXBASE) // 8; if c < gfx.size then gfx:write_u8(c, v) end
  else prog:write_u8(a, v) end
end
local function peek(a, n) local t = {} for i = 0, n-1 do t[#t+1] = string.format("%02x", rd8(a + i*8)) end return table.concat(t) end
local function poke(a, hex) for i = 1, #hex, 2 do wr8(a + (i-1)//2*8, tonumber(hex:sub(i, i+1), 16)) end end

-- load sections
local pending = {}
for _, s in ipairs(secs) do
  local n = s.bits // 8
  if n > 0 and s.raw > 0 and (s.flags & 0x80) == 0 then
    local hex = d:sub(s.raw+1, s.raw+n):gsub(".", function(c) return string.format("%02x", c:byte()) end)
    if s.addr >= ROMBASE then poke(s.addr, hex) else pending[#pending+1] = {s.addr, hex} end
  end
end
-- Cursor image: its mip headers point at IROM 02000000+ (host-loaded on the real board). The pixels live in .text at
-- FFC518A0 (156 bytes: 10x10 + mips), so put them at the start of the image ROM region.
for i = 0, 155 do
  local v = rom:read_u8((0xffc518a0 - ROMBASE) // 8 + i)
  gfx:write_u8(i, v)                    -- non-'large' gfx ROM: IROM base - 02000000 = 0
  gfx:write_u8(0x2000000 // 8 + i, v)   -- 'large' gfx ROM: IROM addr / 8
end
poke(0xffffffe0, string.format("%02x%02x%02x%02x", entry & 255, (entry>>8)&255, (entry>>16)&255, (entry>>24)&255))

-- GSP writes into the mailbox land in ROM space: mirror them
-- (the ART board has RAM at the top of the GSP address space; mk2 has ROM there, so mirror every GSP write.
-- Includes the vector table FFFFFC00+: ART.OUT installs its own vectors at run time, else MK2 interrupt handlers keep running.)
if not os.getenv("BGT_NOTAP") then BGT_TAP = prog:install_write_tap(0xffc00000, 0xffffffff, "toppage-ram", function(offset, data, mask)
  local o = (offset - ROMBASE) // 8
  if mask == 0xffff then rom:write_u16(o, data)
  else rom:write_u16(o, (rom:read_u16(o) & ~mask) | (data & mask)) end
  if offset < 0xffe00000 then   -- the blitter reads GSP memory too (as gfx ROM at bitaddr - F8000000)
    local g = (offset - 0xf8000000) // 8
    gfx:write_u16(g, (gfx:read_u16(g) & ~mask) | (data & mask))
  end
  if trace and offset >= 0xfffffa00 then print(string.format("bgt: GSP write %08x %04x/%04x", offset, data, mask)) end
end) end

-- Host control register (HSTCTL, GSP I/O reg C00000F0) as seen from the PC side: MAME's T-Unit has no host interface, so the host half is modelled here.
-- bits 0-2 MSGIN, 3 INTIN (set by host), 4-6 MSGOUT, 7 INTOUT (set by GSP).  Used by NEWWIMP's ART.OUT (it polls INTIN, answers with INTOUT+MSGOUT).
HC_IN, HC_OUT = 0, 0
if os.getenv("BGT_HOSTCTL") then   -- only for ART.OUT (NEWWIMP): the taps slow down the I/O register page
local HC_LO, HC_HI = 0xc00000f0, 0xc00000ff
BGT_HC_RD = prog:install_read_tap(HC_LO, HC_HI, "hstctl-r", function(offset, data, mask)
  if offset == HC_LO and (mask & 0xff) ~= 0 then return (data & 0xff00) | HC_IN | HC_OUT end
end)
BGT_HC_WR = prog:install_write_tap(HC_LO, HC_HI, "hstctl-w", function(offset, data, mask)
  if offset == HC_LO and (mask & 0xff) ~= 0 then
    HC_OUT = data & 0xf0                                  -- GSP sets MSGOUT/INTOUT
    if (data & 0x08) == 0 then HC_IN = HC_IN & 0xf7 end   -- GSP clears INTIN by writing 0
  end
end)
end

if os.getenv("BGT_DMALOG") then   -- debug: print every blitter register write (01A80000 + 16*n)
  local last = {}
  BGT_DMA_TAP = prog:install_write_tap(0x01a80000, 0x01a800ff, "dmalog", function(offset, data, mask)
    print(string.format("DMA r%X=%04x pc=%08x", (offset - 0x01a80000) // 16, data, cpu.state["PC"].value))
  end)
end

local function rd16(a) return rd8(a) | (rd8(a+8) << 8) end

local sock, buf = nil, ""
local inflight = nil            -- {} while a CALL is pending
local frames, booted = 0, false

local function reply(s) if sock then sock:write(s .. "\n") end end

local function handle(line)
  local cmd, a, b = line:match("^(%S+)%s*(%S*)%s*(%S*)")
  if cmd == "PING" then reply("OK")
  elseif cmd == "PEEK" then reply("OK " .. peek(tonumber(a,16), tonumber(b)))
  elseif cmd == "POKE" then poke(tonumber(a,16), b); reply("OK")
  elseif cmd == "CALL" then
    poke(MB_PARMS, b)
    wr8(MB_HCOMM + 8, 0); wr8(MB_HCOMM, tonumber(a) & 255); wr8(MB_HCOMM + 8, (tonumber(a) >> 8) & 255)
    inflight = {t = frames}
  elseif cmd == "HCTLR" then reply(string.format("OK %02x", HC_IN | HC_OUT))
  elseif cmd == "HCTLW" then   -- host writes the low HSTCTL byte: MSGIN/INTIN; INTOUT is cleared unless bit 7 is written 1
    local v = tonumber(a, 16); HC_IN = v & 0x0f; if (v & 0x80) == 0 then HC_OUT = HC_OUT & 0x70 end; reply("OK")
  elseif cmd == "W16" then prog:write_u16(tonumber(a,16), tonumber(b,16)); reply("OK")   -- 16-bit write (I/O registers need whole words)
  elseif cmd == "TEMPS" then local d = manager.machine.debugger; local o = {} for i = 0, 9 do d:command("print temp" .. i); local lg = d.consolelog; o[#o+1] = lg[#lg] or "?" end reply("OK " .. table.concat(o, ","))
  elseif cmd == "PAL" then   -- PAL first count : MAME palette entries as raw colours
    local pal = mach.devices[":palette"]; local o = {}
    for i = tonumber(a), tonumber(a) + tonumber(b) - 1 do o[#o+1] = string.format("%06x", pal:palette():entry_color(i) & 0xffffff) end
    reply("OK " .. table.concat(o, " "))
  elseif cmd == "FILL" then   -- FILL first count : colour RAM entry i = i (debug: reveals which pens the blitter writes)
    for i = tonumber(a), tonumber(a) + tonumber(b) - 1 do prog:write_u16(0x1800000 + i * 16, i & 0x7fff) end
    reply("OK")
  elseif cmd == "SHARE" then   -- SHARE name byteoff n : read a memory share (u16 words)
    local sh = mach.memory.shares[a]; local o = {}
    for i = 0, tonumber(rest2 or 8) - 1 do o[#o+1] = string.format("%04x", sh:read_u16(tonumber(b) + i * 2)) end
    reply("OK " .. table.concat(o, " "))
  elseif cmd == "SHARENZ" then   -- list non-zero u16 words of a share: index:value (first 40)
    local sh = mach.memory.shares[a]; local o, n = {}, 0
    for i = 0, sh.size // 2 - 1 do local v = sh:read_u16(i * 2); if v ~= 0 then n = n + 1; if #o < 40 then o[#o+1] = string.format("%x:%04x", i, v) end end end
    reply("OK n=" .. n .. " " .. table.concat(o, " "))
  elseif cmd == "KEYS" then   -- keys currently held in the MAME window (for the Python editor)
    local inp = mach.input; local o = {}
    for _, k in ipairs({"LEFT","RIGHT","UP","DOWN","PGUP","PGDN","ENTER","SPACE","TAB","DEL","S","L","ESC","LSHIFT","Q","W","E","R","F","G"}) do
      local ok, code = pcall(function() return inp:code_from_token("KEYCODE_" .. k) end)
      if ok and code and inp:code_pressed(code) then o[#o+1] = k end
    end
    reply("OK " .. table.concat(o, " "))
  elseif cmd == "STATE" then local ok, v = pcall(function() return cpu.state[a].value end); reply(ok and v and string.format("OK %x", v) or "ERR nostate")
  elseif cmd == "STATES" then local t = {} for k in pairs(cpu.state) do t[#t+1] = k end reply("OK " .. table.concat(t, ","))
  elseif cmd == "SCREEN" then local scr; for _, sc in pairs(mach.screens) do scr = sc end; reply(string.format("OK %dx%d refresh %.2f", scr.width, scr.height, scr.refresh))
  elseif cmd == "CPUR" then   -- CPUR addr n : bytes as the GSP CPU sees them (PEEK reads regions for ROM windows)
    local ad, n = line:match("^%S+%s+(%x+)%s+(%d+)"); local t = {}
    for i = 0, tonumber(n) - 1 do t[#t+1] = string.format("%02x", prog:read_u8(tonumber(ad, 16) + i * 8)) end
    reply("OK " .. table.concat(t))
  elseif cmd == "GFXFIND" then   -- GFXFIND hex(4 bytes) : gfx region offsets holding that byte string (debug)
    local want = string.unpack("<I4", (a:gsub("..", function(h) return string.char(tonumber(h, 16)) end)))
    local t = {}
    for o = 0, gfx.size - 4, 4 do if gfx:read_u32(o) == want then t[#t+1] = string.format("%x", o); if #t >= 12 then break end end end
    reply("OK size=" .. string.format("%x", gfx.size) .. " " .. table.concat(t, ","))
  elseif cmd == "PC" then reply(string.format("OK %08x", cpu.state["PC"].value))
  elseif cmd == "SNAPSEQ" then SEQ = {prefix = a, left = tonumber(b), n = tonumber(b)}; reply("OK")   -- snapshot N consecutive frames: prefixNN.png
  elseif cmd == "SNAP" then for _, scr in pairs(mach.screens) do scr:snapshot(a) break end; reply("OK")  -- relative to snapshot dir
  elseif cmd == "QUIT" then reply("OK"); mach:exit()
  else reply("ERR unknown") end
end

local function pump()
  if not sock then
    local fl = emu.file("rwc")
    if fl:open("socket.127.0.0.1:" .. port) == nil then sock = fl; print("bgt: client connected") end
    return
  end
  local data = sock:read(4096)
  if data and #data > 0 then buf = buf .. data end
  while not inflight do
    local l, rest = buf:match("^([^\n]*)\n(.*)$")
    if not l then break end
    buf = rest
    local ok, err = pcall(handle, (l:gsub("\r", "")))
    if not ok then reply("ERR lua: " .. tostring(err):gsub("\n", " ")) end
  end
end

local dbg = manager.machine.debugger
if dbg and os.getenv("BGT_BPCOUNT") then   -- count hits of a code address (needs -debug -debugger none)
  local n = 0
  for addr in os.getenv("BGT_BPCOUNT"):gmatch("%x+") do n = n + 1
    cpu.debug:bpset(tonumber(addr, 16), "", string.format("temp%d=temp%d+1;g", n, n)) end
end
-- BGT_BPACT="addr=expr;addr=expr": run a debugger expression at each address then continue (e.g. "ffc401b0=temp1=a0")
if dbg and os.getenv("BGT_BPACT") then
  for addr, expr in os.getenv("BGT_BPACT"):gmatch("(%x+)=([^;]+)") do cpu.debug:bpset(tonumber(addr, 16), "", expr .. ";g") end
end
if dbg and os.getenv("BGT_WP") then   -- BGT_WP="addr,len": count GSP writes in temp9, last data in temp8
  local wa, wl = os.getenv("BGT_WP"):match("(%x+),(%d+)")
  cpu.debug:wpset(prog, "w", tonumber(wa, 16), tonumber(wl), "", os.getenv("BGT_WPACT") or "temp9=temp9+1;temp8=wpdata;g")
end
local function bpcounts()
  if not (dbg and os.getenv("BGT_BPCOUNT")) then return "" end
  local out = {}
  for i = 1, 3 do dbg:command("print temp" .. i); local log = dbg.consolelog; out[#out+1] = log[#log] or "?" end
  return table.concat(out, ",")
end
local logf = os.getenv("BGT_LOG") and io.open(os.getenv("BGT_LOG"), "w")
emu.register_frame_done(function()
  if SEQ and SEQ.left > 0 then for _, scr in pairs(mach.screens) do scr:snapshot(string.format("%s%02d.png", SEQ.prefix, SEQ.n - SEQ.left)) break end SEQ.left = SEQ.left - 1 end
  frames = frames + 1
  if logf and booted then logf:write(string.format("%d pc=%08x st=%08x ie=%04x ip=%04x tick=%04x bp=%s\n", frames, cpu.state["PC"].value, cpu.state["ST"].value, rd16(0xc0000110), rd16(0xc0000120), rd16(0x10f5b50), bpcounts())); logf:flush() end
  if not booted then
    if frames == 1 then
      for _, p in ipairs(pending) do poke(p[1], p[2]) end
      cpu.state["PC"].value = entry
      booted = true; print("bgt: GSP booted at " .. string.format("%08x", entry) .. ", port " .. port)
    end
    return
  end
  local dz = os.getenv("BGT_DASM")   -- "lo,hi,file" (hex bit addrs): disassemble with the MAME debugger, then exit (needs -debug -debugger none)
  if dz and frames == 5 then
    local lo, hi, fn = dz:match("(%x+),(%x+),(.+)")
    manager.machine.debugger:command(string.format("dasm %s,%s,%x,1", fn, lo, tonumber(hi,16) - tonumber(lo,16)))
    mach:exit()
  end
  -- Only needed on MAME builds whose T-Unit config is 1 px/clock (mk3 in 0.289 gave 202 px): BGT_WIDEFIX=1 doubles the
  -- horizontal values to get the full 400-pixel line (re-applied if BGT rewrites them)
  if frames % 15 == 0 and os.getenv("BGT_WIDEFIX") and rd16(0xc0000010) == 0x2d then
    prog:write_u16(0xc0000000, 0x2a); prog:write_u16(0xc0000010, 0x5a)
    prog:write_u16(0xc0000020, 0x1ee); prog:write_u16(0xc0000030, 0x1f8)
  end
  if inflight then
    if rd16(MB_HCOMM) == 0 then
      local rep = rd16(MB_REPLY)
      reply(string.format("OK %04x %s", rep, peek(MB_TPARMS, 30)))
      inflight = nil
    elseif frames - inflight.t > 600 then reply(string.format("ERR timeout pc=%08x hcomm=%04x", cpu.state["PC"].value, rd16(MB_HCOMM))); inflight = nil end
  end
  pump()
end)
