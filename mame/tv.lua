-- tv.lua : MAME `revx` (Midway X-unit, TMS34020) as the debugger target board for TV20.EXE (Todd's View) + GDBG20.OUT.
-- Nothing is loaded here: TV downloads GDBG20 and the application itself through the DOS shim. This script only gives the
-- host side of the 340x0 host interface: memory peek/poke and HSTCTL. Line protocol as bgt.lua (127.0.0.1:$BGT_PORT):
--   PING | PEEK addr n | POKE addr hex | HCTLR | HCTLW v | PC | STATE name | SNAP file.png | QUIT   (GSP bit addresses, hex)
local port = os.getenv("BGT_PORT") or "5034"
local mach = manager.machine
local rom  = mach.memory.regions[":maincpu"]
local cpu  = mach.devices[":maincpu"]
local prog = cpu.spaces["program"]
local ROMBASE = 0x100000000 - rom.size * 8        -- the boot ROM sits at the top of the address space
local HSTCTLL, HSTCTLH = 0xc00000f0, 0xc0000100

-- HSTCTL low byte, host half: bits 0-2 MSGIN, 3 INTIN (host), 4-6 MSGOUT, 7 INTOUT (GSP)
HC_IN, HC_OUT = 0, 0
-- 32-bit bus: the tap covers the longword C00000E0..FF; HSTCTLL (C00000F0) is its upper half
local HC_LW, HC_MASK = 0xc00000e0, 0x00ff0000
BGT_HC_RD = prog:install_read_tap(HC_LW, HC_LW + 0x1f, "hstctl-r", function(offset, data, mask)
  if (mask & HC_MASK) ~= 0 then return (data & ~HC_MASK) | ((HC_IN | HC_OUT) << 16) end
end)
BGT_HC_WR = prog:install_write_tap(HC_LW, HC_LW + 0x1f, "hstctl-w", function(offset, data, mask)
  if (mask & HC_MASK) ~= 0 then
    HC_OUT = (data >> 16) & 0xf0
    if ((data >> 16) & 0x08) == 0 then HC_IN = HC_IN & 0xf7 end
  end
end)
local function host_ctl(v)                          -- host writes the low byte
  HC_IN = v & 0x0f
  if (v & 0x80) == 0 then HC_OUT = HC_OUT & 0x70 end
end

-- the real board has RAM where we have boot ROM (vectors a debugger installs): keep the GSP's writes
BGT_TAP = prog:install_write_tap(ROMBASE, 0xffffffff, "rom-as-ram", function(offset, data, mask)
  local o = (offset - ROMBASE) // 8
  if mask == 0xffffffff then rom:write_u32(o, data)
  elseif mask == 0xffff then rom:write_u16(o, data)
  else for i = 0, 3 do local m = (mask >> (i * 8)) & 0xff
    if m ~= 0 then rom:write_u8(o + i, (rom:read_u8(o + i) & ~m) | ((data >> (i * 8)) & m)) end end
  end
end)

-- TV/GDBG install their vectors at 20FFFC00..20FFFFFF: on the real X-unit the vector area at the top of the address
-- space is that RAM. Here vectors are fetched from boot ROM, so copy.
local VEC_RAM = 0x20fffc00
local VEC_OFF = rom.size - 0x80                      -- FFFFFC00..FFFFFFFF in the region
BGT_VTAP = prog:install_write_tap(VEC_RAM, VEC_RAM + 0x3ff, "vectors", function(offset, data, mask)
  local o = VEC_OFF + (offset - VEC_RAM) // 8
  rom:write_u32(o, (rom:read_u32(o) & ~mask) | (data & mask))
end)
local function mirror_vec(a, v, bytes)               -- host writes (a = bit address)
  if a >= VEC_RAM and a <= VEC_RAM + 0x3ff then
    local o = VEC_OFF + (a - VEC_RAM) // 8
    if bytes == 2 then rom:write_u16(o, v) else rom:write_u8(o, v) end
  end
end

local function rd8(a)
  if a >= ROMBASE then return rom:read_u8((a - ROMBASE) // 8) end
  if a >= 0xc0000000 and a < 0xc0000400 then return (prog:read_u16(a & ~0xf) >> (a & 0xf)) & 0xff end   -- I/O registers: word access
  return prog:read_u8(a)
end
local function peek(a, n) local t = {} for i = 0, n-1 do t[#t+1] = string.format("%02x", rd8(a + i*8)) end return table.concat(t) end
local function wr16(a, v)
  if a >= ROMBASE then rom:write_u16((a - ROMBASE) // 8, v)
  elseif a == HSTCTLL then host_ctl(v & 0xff)
  else
    if a == HSTCTLH then print(string.format("tv: host HSTCTLH = %04x (pc=%08x)", v, cpu.state["PC"].value)) end
    prog:write_u16(a, v); mirror_vec(a, v, 2)
  end
end
local function poke(a, hex)
  local i, n = 1, #hex
  while i <= n do
    if a % 16 == 0 and i + 3 <= n then
      wr16(a, tonumber(hex:sub(i, i+1), 16) | (tonumber(hex:sub(i+2, i+3), 16) << 8)); i = i + 4; a = a + 16
    else
      local v = tonumber(hex:sub(i, i+1), 16)
      if a >= ROMBASE then rom:write_u8((a - ROMBASE) // 8, v) else prog:write_u8(a, v); mirror_vec(a, v, 1) end
      i = i + 2; a = a + 8
    end
  end
end

-- put a COFF program straight into memory at its run addresses (what TV does with /R, but TV's serial load takes minutes)
local function load_coff(path)
  local f = assert(io.open(path, "rb")); local d = f:read("a"); f:close()
  local ns, opt = string.unpack("<I2", d, 3), string.unpack("<I2", d, 17)
  local total = 0
  for i = 0, ns - 1 do
    local h = 21 + opt + i * 40
    local vaddr, _, bits, ptr = string.unpack("<I4I4I4I4", d, h + 8)   -- s_paddr = run address (s_vaddr = load)
    if ptr > 0 and bits > 0 then
      for o = 0, bits // 16 - 1 do wr16(vaddr + o * 16, (string.unpack("<I2", d, ptr + 1 + o * 2))) end
      total = total + bits // 8
    end
  end
  return total
end

-- put a LOAD2 raw image file (.IRW: 0x44-byte header, load address @2C, size @30) into the image ROM region:
-- bit address F8000000 + n*8 = region byte n (both for the DMA and for CPU reads)
local function load_irw(path)
  local gfx = assert(mach.memory.regions[":video"] or mach.memory.regions[":gfxrom"], "no image region")
  local f = assert(io.open(path, "rb")); local d = f:read("a"); f:close()
  local base, size = string.unpack("<I4I4", d, 0x2d)
  local o = (base - 0xf8000000) // 8
  size = math.min(size, #d - 0x44, gfx.size - o)
  for i = 0, size - 4, 4 do gfx:write_u32(o + i, (string.unpack("<I4", d, 0x45 + i))) end
  for i = size - size % 4, size - 1 do gfx:write_u8(o + i, d:byte(0x45 + i)) end
  return size
end

local sock, buf = nil, ""
local function reply(s) if sock then sock:write(s .. "\n") end end
local function handle(line)
  local cmd, a, b = line:match("^(%S+)%s*(%S*)%s*(%S*)")
  if cmd == "PING" then reply("OK")
  elseif cmd == "PEEK" then reply("OK " .. peek(tonumber(a,16), tonumber(b)))
  elseif cmd == "POKE" then poke(tonumber(a,16), b); reply("OK")
  elseif cmd == "LOADCOFF" then reply("OK " .. load_coff(line:match("^%S+%s+(.*)$")))
  elseif cmd == "LOADIRW" then reply("OK " .. load_irw(line:match("^%S+%s+(.*)$")))
  elseif cmd == "HCTLR" then reply(string.format("OK %02x", HC_IN | HC_OUT))
  elseif cmd == "HCTLW" then host_ctl(tonumber(a,16)); reply("OK")
  elseif cmd == "PC" then reply(string.format("OK %08x", cpu.state["PC"].value))
  elseif cmd == "STATE" then local ok, v = pcall(function() return cpu.state[a].value end); reply(ok and v and string.format("OK %x", v) or "ERR nostate")
  elseif cmd == "SNAP" then for _, scr in pairs(mach.screens) do scr:snapshot(a) break end; reply("OK")
  elseif cmd == "QUIT" then reply("OK"); mach:exit()
  else reply("ERR unknown") end
end
local function pump()
  if not sock then
    local fl = emu.file("rwc")
    if fl:open("socket.127.0.0.1:" .. port) == nil then sock = fl; print("tv: client connected, ROM base " .. string.format("%08x", ROMBASE)) end
    return
  end
  local data = sock:read(4096)
  if data and #data > 0 then buf = buf .. data end
  while true do
    local l, rest = buf:match("^([^\n]*)\n(.*)$")
    if not l then break end
    buf = rest
    local ok, err = pcall(handle, (l:gsub("\r", "")))
    if not ok then reply("ERR lua: " .. tostring(err):gsub("\n", " ")) end
  end
end
-- park the CPU on the first frame: the game (security errors, long boot) is never run; TV loads its own monitor
local parked = false
emu.register_frame_done(function()
  if not parked then
    parked = true
    local idle = 0x20600000                       -- RAM no program uses (GX: .bss ends 2054xxxx, stack top 207FFFF0)
    prog:write_u16(idle, 0xc0ff)                  -- JRUC to itself
    cpu.state["ST"].value = 0x00000010            -- interrupts off
    cpu.state["PC"].value = idle
    prog:write_u16(0xc0000110, 0)                 -- INTENB = 0
    print(string.format("tv: CPU parked at %08x", idle))
  end
  pump()
end)
