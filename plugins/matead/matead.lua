module("luci.controller.matead",package.seeall)
function index()
 entry({"admin","services","matead"},template("matead"),"广告过滤",12)
 entry({"admin","services","matead","status"},call("status")).leaf=true
 entry({"admin","services","matead","change"},post("change")).leaf=true
end
function status()
 local h=require "luci.http"
 local fs=require "nixio.fs"
 local sys=require "luci.sys"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(sys.exec("python3 /etc/matead/v2/stats.py"))
end
function change()
 local h=require "luci.http"
 local fs=require "nixio.fs"
 local c=h.formvalue("op")
 if c=="off" or c=="pause" or c=="on" then
  if c=="off" then fs.writefile("/etc/matead/off","1") else fs.unlink("/etc/matead/off") end
  if c=="pause" then fs.writefile("/tmp/matead/pause","1") else fs.unlink("/tmp/matead/pause") end
  if c~="on" then require("luci.sys").call("ipset flush ad_direct; ipset flush ad_smart") end
  h.prepare_content("application/json")
  h.write_json({ok=true})
 else h.status(400,"Bad Request") end
end
