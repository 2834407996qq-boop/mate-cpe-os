# Mate CPE OS · 自研与二次开发 LuCI 插件合集

面向 **MangoPi M28C（RK3528，1GB RAM，无 Swap）+ FM350-GL 5G SA + QWRT / OpenWrt 24.10** 的轻量化管理套件与统一 Liquid Glass UI 设计系统。

> **关于命名声明**：本项目的 `Mate` 命名纯属玩梗整活（致敬某大厂“玄武 / 昆仑 / 巨鲸 / 妙妙汽车”等玄学营销命名风格），**并非某为粉丝**，纯图一乐，技术归技术。
>
> 本仓库已做**完整脱敏处理**：不包含任何密码、订阅链接、机场域名、服务器 IP、真实设备 MAC、手机号、IMEI/ICCID 或个人配置文件，仅分享工程架构、自研脚本与二次开发 LuCI 插件源码。

## 界面预览

### 桌面端 · 概览（深色 / 浅色自适应）

| 深色模式 | 浅色模式 |
| :---: | :---: |
| ![概览深色](docs/screenshots/home-dark.png) | ![概览浅色](docs/screenshots/home-light.png) |

### 桌面端 · 智能分流与 5G 蜂窝面板

| 智能分流 & 一键补救 | FM350-GL 5G SA 蜂窝状态 |
| :---: | :---: |
| ![智能分流](docs/screenshots/router-dark.png) | ![蜂窝状态](docs/screenshots/fm350-dark.png) |

### 移动端 · 悬浮胶囊导航（iPhone 390px 实测）

| 概览（移动端） | 智能分流（移动端） |
| :---: | :---: |
| <img src="docs/screenshots/home-mobile.png" width="280" alt="概览移动端" /> | <img src="docs/screenshots/router-mobile.png" width="280" alt="分流移动端" /> |

> *注：以上截图取自 v1.0 UI 统一阶段；最新代码已新增概览页运营商 IPv4/IPv6 显示、纯往返 RTT 测速与四合一 AI 综合探测（Codex + Antigravity + Claude + Muse）。*

## 系统架构

```mermaid
flowchart LR
    UI["Mate OS Liquid Glass UI<br/>(mate.css / mate.js · 零 CDN)"] --> LUCI["OpenWrt uhttpd + LuCI"]
    LUCI --> HOME["matehome<br/>系统概览 / WAN IPv4·IPv6"]
    LUCI --> ROUTE["ocguard<br/>智能分流 / 补救 / 节点订阅"]
    LUCI --> LIMIT["matelimit<br/>tc 分段限速 / 踢出 / 黑名单"]
    LUCI --> AD["matead<br/>双实例 AdGuard Home"]
    LUCI --> MODE["matemode<br/>5G CPE / 有线路由切换"]
    LUCI --> FM["fm350dash<br/>5G SA 蜂窝与套餐流量"]

    ROUTE --> MIHOMO["OpenClash / Mihomo<br/>(Fake-IP + TUN)"]
    LIMIT --> TC["br-lan clsact tc<br/>pref 10-49 黑名单 · 50 内网直通<br/>1000-1999 计费 · 2000-2999 限速"]
    AD --> AGH["AdGuard Home × 2<br/>(Smart / Direct)"]
```

## 核心亮点

- **零额外常驻内存开销**：所有管理面板（概览、限速、补救、节点/订阅管理、模式切换）均采用按需执行（CGI / Python CLI），不增加后台常驻守护进程，适配 1GB RAM 嵌入式盒子。
- **克制版 Liquid Glass 设计系统 (`mate-ui/`)**：
  - 3 层材质体系：低饱和度纯色画布 + 不透明内容卡片 + 仅在悬浮导航/弹窗/顶栏/流量条使用 `backdrop-filter: blur(28px) saturate(180%)`。
  - 零外部 CDN、全内联 SVG 图标、支持浅色/深色自动切换、`prefers-reduced-transparency` / `prefers-reduced-motion`。
  - 针对 iOS Safari 滚动时的 `position: fixed` + 毛玻璃漂移问题，做了独立 GPU 合成层 (`translate3d(0,0,0)` + `will-change: transform`) 与去 `background-attachment: fixed` 修复。
- **纯往返 RTT 探测 + 四合一 AI 综合探测 (`plugins/ocguard/`)**：
  - 探测延迟采用 `curl -w` 计算 `time_starttransfer - time_appconnect`（去掉冷启动进程/TLS 握手水分），并按 `mtime` 缓存代理认证凭据。
  - 并发探测 **Codex + Antigravity + Claude + Muse (`api.muse.ai`)**，汇总显示平均 RTT 与 `N/4` 可达状态。
- **与流量统计共存的 `tc` 限速优先级分段 (`plugins/matelimit/`)**：
  - 在 `br-lan` 的 `clsact` 队列上划分独立 `pref` 频段：`10–49` 黑名单 L2 丢包、`50` 内网直通绕过、`1000–1999` 流量计费统计（零冲突）、`2000–2999` `act_police` 公网限速（NAS/局域网保持满速）。

## 目录结构

```text
mate-cpe-os/
├── docs/screenshots/         # 桌面端 / 移动端 UI 预览图（已脱敏）
├── mate-ui/                  # 统一 Liquid Glass CSS/JS 设计系统
│   ├── mate.css
│   └── mate.js
├── plugins/
│   ├── matehome/             # 概览仪表盘（运营商 IPv4/IPv6、实时网速、CPU/内存/温度/NAS）
│   ├── ocguard/              # 智能分流守护、一键补救、Shadowrocket 风节点选择与订阅导入
│   ├── matelimit/            # IP/MAC 限速、Wi-Fi 踢出与黑名单（tc + iptables/ip6tables）
│   ├── matead/               # 双实例 AdGuard Home 管控与国内/海外广告规则子集 (1486 条)
│   ├── matemode/             # 5G CPE / 有线路由模式切换
│   ├── autopanel/            # 轻量定时任务面板
│   └── fm350dash/            # FM350-GL 5G 蜂窝状态与套餐流量面板（LuCI 视图与控制器）
└── standalone/               # 配套独立页面统一主题模板
    ├── fan_index.html        # 风扇温控页
    ├── share_index.html      # 局域网屏幕共享页
    └── sent_ui.html          # 局域网快传页
```

## 部署路径对照（OpenWrt / QWRT）

| 仓库目录 | 设备目标路径 |
|---|---|
| `mate-ui/*` | `/www/luci-static/mate-ui/` |
| `plugins/<name>/*.lua` | `/usr/lib/lua/luci/controller/` |
| `plugins/<name>/*.htm` | `/usr/lib/lua/luci/view/` |
| `plugins/matehome/sys.py` | `/etc/matehome/sys.py` |
| `plugins/matelimit/limit.py` | `/etc/matelimit/limit.py` |
| `plugins/matelimit/matelimit` | `/etc/init.d/matelimit` |
| `plugins/ocguard/*.py` | `/etc/ocguard/` |
| `plugins/matead/watch.py` | `/etc/matead/watch.py` |
| `plugins/matead/subset` | `/etc/matead/v2/subset` |
| `plugins/matemode/*` | `/etc/matemode/` |
| `plugins/autopanel/panel.py` | `/etc/autopanel/panel.py` |

> **说明**：部署前请根据自己的 OpenClash 配置文件名修改 `plugins/ocguard/` 中的 `MateNAS.yaml` 与策略组名（仓库中已用通用名 `节点选择` 替代个人节点组名）。

## 语法检查

```bash
# Python 脚本校验
find plugins -name '*.py' -exec python3 -m py_compile {} +

# OpenWrt 端 Lua 校验（BusyBox/QWRT 无 luac 时）
lua -e 'assert(loadfile("/usr/lib/lua/luci/controller/ocguard.lua"))'
```

## 姊妹项目

- [cpe-toolkit](https://github.com/2834407996qq-boop/cpe-toolkit)：CPE 短信网关 + 异地访问 + 自愈工具包

## License

[MIT](./LICENSE)
