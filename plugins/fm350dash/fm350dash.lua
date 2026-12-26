module("luci.controller.fm350dash",package.seeall)
function index()
 entry({"admin","services","fm350dash","quota"},call("quota")).leaf=true
 entry({"admin","services","fm350dash","query"},post("query")).leaf=true
 entry({"admin","services","fm350dash"},template("fm350dash"),"蜂窝网络",11)
 entry({"admin","services","fm350dash","status"},call("status")).leaf=true
end
function status()
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("luci.sys").exec("python3 /usr/lib/fm350dash.py"))
end


local function balance(mode)
 local h=require "luci.http"
 h.header("Cache-Control","no-store")
 h.prepare_content("application/json")
 h.write(require("luci.sys").exec("python3 /usr/bin/fm350_quota.py "..mode))
end
function quota() balance("status") end
function query() balance("send") end
