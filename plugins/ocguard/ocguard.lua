module("luci.controller.ocguard",package.seeall)
function index()
 entry({"admin","services","routeguard","switchmode"},post("switchmode")).leaf=true
 entry({"admin","services","routeguard","heal"},post("heal")).leaf=true
 entry({"admin","services","routeguard","nodes"},call("nodes")).leaf=true
 entry({"admin","services","routeguard","subs"},call("subs")).leaf=true
 entry({"admin","services","routeguard","meter"},call("meter")).leaf=true
 entry({"admin","services","routeguard","devices"},call("devices")).leaf=true
 entry({"admin","services","routeguard","switch"},post("toggle")).leaf=true
 entry({"admin","services","routeguard","ai"},call("ai")).leaf=true
 entry({"admin","services","routeguard"},template("routeguard"),"智能分流",9)
 entry({"admin","services","routeguard","status"},call("state")).leaf=true
 entry({"admin","services","routeguard","action"},post("change")).leaf=true
end
function state()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 local fs=require "nixio.fs"
 local j=require "luci.jsonc"
 local d=j.parse(fs.readfile("/tmp/ocguard/state") or "{}")
 local mode=require("luci.model.uci").cursor():get("openclash","config","en_mode")
 if mode then d.tunOn=(mode=="fake-ip-tun") end
 h.write_json(d)
end
function change()
 local h=require "luci.http"
 local fs=require "nixio.fs"
 local cmd=h.formvalue("cmd") or ""
 local ok=false
 if cmd=="autoon" or cmd=="autooff" or cmd=="smart" or cmd=="direct" or cmd=="recover" or cmd=="test" or cmd:match("^pick:%d+:%d+$") then
  if #cmd<30 and fs.writefile("/tmp/ocguard/next",cmd) then ok=fs.rename("/tmp/ocguard/next","/tmp/ocguard/action") end
 end
 h.prepare_content("application/json")
 h.write_json({ok=ok})
end

function ai()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("luci.sys").exec("/usr/bin/python3 /etc/ocguard/ai_status.py"))
end

function devices()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("luci.sys").exec("python3 /etc/ocguard/devices.py"))
end
function toggle()
 local h=require "luci.http"
 local mac=h.formvalue("mac") or ""
 local op=h.formvalue("op") or ""
 h.prepare_content("application/json")
 if not mac:match("^%x%x:%x%x:%x%x:%x%x:%x%x:%x%x$") or not (op=="on" or op=="off") then h.write('{"ok":false}') return end
 h.write(require("luci.sys").exec("python3 /etc/ocguard/devices.py "..op..","..mac))
end

function meter()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("nixio.fs").readfile("/tmp/oc-meter") or "{}")
end

function switchmode()
 local h=require "luci.http"
 h.prepare_content("application/json")
 local c=h.formvalue("cmd")
 if c=="tun" or c=="redir" then
  h.write(require("luci.sys").exec("python3 /etc/ocguard/switchmode.py "..c))
 else h.write_json({ok=false}) end
end

function heal()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 local op=h.formvalue("op") or ""
 if op=="fast" or op=="flush" or op=="restart" or op=="rollback" then
  h.write(require("luci.sys").exec("python3 /etc/ocguard/heal.py "..op))
 else h.write_json({ok=false,error="未知操作"}) end
end

local function sq(s)
 s=tostring(s or "")
 return "'"..s:gsub("'","'\\''").."'"
end
function nodes()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 local m=h.getenv("REQUEST_METHOD") or "GET"
 if m=="POST" then
  local op=h.formvalue("op") or ""
  if op=="auto" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py nodes_auto"))
  elseif op=="pick" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py nodes_pick "..sq(h.formvalue("group")).." "..sq(h.formvalue("node"))))
  elseif op=="test" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py nodes_test "..sq(h.formvalue("group"))))
  else h.write_json({ok=false,error="未知操作"}) end
 else
  h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py nodes_list"))
 end
end
function subs()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 local m=h.getenv("REQUEST_METHOD") or "GET"
 if m=="POST" then
  local op=h.formvalue("op") or ""
  if op=="add" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py subs_add "..sq(h.formvalue("name")).." "..sq(h.formvalue("url")).." "..sq(h.formvalue("activate") or "1")))
  elseif op=="activate" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py subs_activate "..sq(h.formvalue("name"))))
  elseif op=="update" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py subs_update "..sq(h.formvalue("name"))))
  elseif op=="delete" then
   h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py subs_delete "..sq(h.formvalue("name"))))
  else h.write_json({ok=false,error="未知操作"}) end
 else
  h.write(require("luci.sys").exec("python3 /etc/ocguard/nodesub.py subs_list"))
 end
end
