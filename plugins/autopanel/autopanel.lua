module("luci.controller.autopanel",package.seeall)
function index()
 entry({"admin","services","autopanel"},template("autopanel"),"自动任务",10)
 entry({"admin","services","autopanel","status"},call("status")).leaf=true
 entry({"admin","services","autopanel","action"},post("action")).leaf=true
end
local function respond(args)
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("luci.sys").exec("python3 /etc/autopanel/panel.py "..args))
end
function status() respond("list") end
function action()
 local h=require "luci.http"
 local k=h.formvalue("id") or ""
 local op=h.formvalue("op") or ""
 local at=h.formvalue("at") or ""
 if not k:match("^[%w_-]+$") or #k>48 or not ({on=true,off=true,run=true,time=true})[op] or (op=="time" and not at:match("^%d%d:%d%d$")) then h.status(400,"Bad Request") return end
 respond(op.." "..k..(op=="time" and " "..at or ""))
end

