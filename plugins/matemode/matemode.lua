module("luci.controller.matemode",package.seeall)
function index()
 entry({"admin","services","matemode"},template("matemode"),"上网模式",8)
 entry({"admin","services","matemode","status"},call("status")).leaf=true
 entry({"admin","services","matemode","change"},post("change")).leaf=true
end
local function respond(op)
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("luci.sys").exec("python3 /etc/matemode/mode.py "..op))
end
function status() respond("status") end
function change()
 local h=require "luci.http"
 local op=h.formvalue("op")
 if op=="router" or op=="cpe" then respond(op) else h.status(400,"Bad Request") end
end
