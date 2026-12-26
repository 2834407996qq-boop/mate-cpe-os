module("luci.controller.matehome", package.seeall)

function index()
	entry({"admin", "services", "matehome"}, template("matehome"), "Mate 概览", 1)
	entry({"admin", "services", "matehome", "sys"}, call("sysinfo")).leaf = true
end

function sysinfo()
	local h = require "luci.http"
	h.header("Cache-Control", "no-store")
	h.prepare_content("application/json")
	h.write(require("luci.sys").exec("python3 /etc/matehome/sys.py"))
end
