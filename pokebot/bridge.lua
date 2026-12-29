-- Runs inside mGBA and lets the player on this computer read the game and press buttons.
-- Load it from Tools > Scripting. It only accepts connections from this computer.
--
-- One request per line, one reply per line: "ok ..." or "err ...".
--   info                     game code, title and frame
--   read 2024284:600,*3005008+34:4   memory as hex. * follows the pointer stored at that address first
--   find 8000000 1000000 C2CC        where these bytes appear (start, length, bytes)
--   press 1 8 16             hold these buttons for 8 frames, let go for 16, then reply
--   wait 60                  reply after 60 frames
--   shot, save, load <path>  screenshot or save state

local PORT = 8765
local client, server
local inbox = ""
local clock, job = 0, nil

local function hex(s)
  return (s:gsub(".", function(c) return string.format("%02x", c:byte()) end))
end

local function unhex(s)
  return (s:gsub("%x%x", function(h) return string.char(tonumber(h, 16)) end))
end

local function reply(text)
  if client then client:send(text .. "\n") end
end

local commands = {}

function commands.info()
  return string.format("%s|%s|%d", emu:getGameCode(), emu:getGameTitle(), emu:currentFrame())
end

function commands.read(args)
  local out = {}
  for star, addr, offset, len in args:gmatch("(%*?)(%x+)%+?(%x*):(%d+)") do
    local at = tonumber(addr, 16)
    if star == "*" then at = emu:read32(at) end
    if offset ~= "" then at = at + tonumber(offset, 16) end
    out[#out + 1] = hex(emu:readRange(at, tonumber(len)))
  end
  return table.concat(out, ",")
end

function commands.find(args)
  local first, len, bytes = args:match("^(%x+) (%x+) (%x+)$")
  first, len, bytes = tonumber(first, 16), tonumber(len, 16), unhex(bytes)
  len = math.min(len, 0x8000000 + emu:romSize() - first) -- reading past the end floods mGBA's log
  local out, step = {}, 0x100000
  for at = first, first + len - 1, step do
    local chunk = emu:readRange(at, math.min(step + #bytes - 1, first + len - at))
    local i = chunk:find(bytes, 1, true)
    while i and #out < 64 do
      out[#out + 1] = string.format("%x", at + i - 1)
      i = chunk:find(bytes, i + 1, true)
    end
  end
  return table.concat(out, ",")
end

function commands.press(args)
  local keys, hold, gap = args:match("^(%d+) (%d+) (%d+)$")
  keys, hold, gap = tonumber(keys), tonumber(hold), tonumber(gap)
  emu:addKeys(keys)
  job = { keys = keys, release = clock + hold, done = clock + hold + gap }
end

function commands.wait(args)
  job = { done = clock + tonumber(args) }
end

function commands.shot(path)
  emu:screenshot(path)
  return ""
end

function commands.save(path)
  assert(emu:saveStateFile(path, 31), "could not save")
  return ""
end

function commands.load(path)
  assert(emu:loadStateFile(path, 31), "could not load")
  return ""
end

local function handle(line)
  local name, args = line:match("^(%a+) ?(.*)$")
  if not emu then return reply("err no game is loaded") end
  if not commands[name] then return reply("err unknown command") end
  local good, result = pcall(commands[name], args)
  if not good then
    reply("err " .. tostring(result):gsub("\n", " "))
  elseif result then
    reply("ok " .. result)
  end -- no result means a job is running, and tick() replies when it ends
end

local function drop()
  if job and job.keys and emu then emu:clearKeys(job.keys) end
  if client then client:close() end
  client, job, inbox = nil, nil, ""
end

local function receive()
  while client do
    local data, err = client:receive(4096)
    if not data then
      if err ~= socket.ERRORS.AGAIN then drop() end
      return
    end
    inbox = inbox .. data
    while true do
      local line, rest = inbox:match("^([^\n]*)\n(.*)$")
      if not line then break end
      inbox = rest
      handle(line)
    end
  end
end

local function accept()
  local new, err = server:accept()
  if not new then return end
  drop() -- the newest player wins
  client = new
  client:add("received", receive)
  client:add("error", drop)
end

local function tick()
  clock = clock + 1
  if not job then return end
  if job.release and clock >= job.release then
    emu:clearKeys(job.keys)
    job.release = nil
  end
  if clock >= job.done then
    job = nil
    reply("ok ")
  end
end

local err
server, err = socket.bind("127.0.0.1", PORT)
if err then
  console:error("Ghost Controller could not open port " .. PORT .. ": " .. tostring(err))
else
  server:listen()
  server:add("received", accept)
  callbacks:add("frame", tick)
  console:log("Ghost Controller is ready on port " .. PORT)
end
