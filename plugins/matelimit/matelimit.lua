module("luci.controller.matelimit", package.seeall)

function index()
	entry({"admin", "services", "matelimit"}, template("matelimit"), "设备限速", 13)
	entry({"admin", "services", "matelimit", "status"}, call("status")).leaf = true
	entry({"admin", "services", "matelimit", "action"}, post("action")).leaf = true
end

local function shell_quote(s)
	s = tostring(s or "")
	return "'" .. s:gsub("'", "'\\''") .. "'"
end

local function respond(cmd)
	local h = require "luci.http"
	local sys = require "luci.sys"
	h.header("Cache-Control", "no-store")
	h.prepare_content("application/json")
	h.write(sys.exec(cmd))
end

function status()
	local h = require "luci.http"
	local ip = h.getenv("REMOTE_ADDR") or ""
	respond("python3 /etc/matelimit/limit.py status " .. shell_quote(ip))
end

function action()
	local h = require "luci.http"
	local ip = h.getenv("REMOTE_ADDR") or ""
	local op = h.formvalue("op") or ""
	local mac = h.formvalue("mac") or ""

	if op == "set" then
		local down = h.formvalue("down_kbs") or "0"
		local up = h.formvalue("up_kbs") or "0"
		local note = h.formvalue("note")
		local cmd = "python3 /etc/matelimit/limit.py set "
			.. shell_quote(ip) .. " "
			.. shell_quote(mac) .. " "
			.. shell_quote(down) .. " "
			.. shell_quote(up)
		if note ~= nil then
			cmd = cmd .. " " .. shell_quote(note)
		end
		respond(cmd)
	elseif op == "kick" then
		local secs = h.formvalue("secs") or "60"
		respond("python3 /etc/matelimit/limit.py kick "
			.. shell_quote(ip) .. " "
			.. shell_quote(mac) .. " "
			.. shell_quote(secs))
	elseif op == "block" or op == "unblock" then
		respond("python3 /etc/matelimit/limit.py " .. op .. " "
			.. shell_quote(ip) .. " "
			.. shell_quote(mac))
	else
		h.status(400, "Bad Request")
	end
end
