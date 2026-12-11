---
name: clash-verge-ai-proxy
description: >-
  在 macOS 或 Windows 上使用单一 Clash Verge Rev 客户端完成「精简 3 分组（Claude 独享住宅专线 + 反重力美/新专线独立隔离 + 日常高速全节点自动选最快）+ Claude 硬熔断防泄露 + 实测筛选真实稳定美国/新加坡节点 + 国内全量直连（抖音/阿里云/腾讯云/GEOSITE:cn）+ 纯 443 国内 DoH 兼容 OpenVPN + 私有 DoH 自动防死锁」的一键配置与体检验收。
  当用户希望用 Clash Verge Rev 隔离 Claude 专用住宅 IP、将反重力（Antigravity/Gemini）锁定在真实且速度稳定的美国/新加坡节点不因日常换节点断连、解决 Clash/虚拟网卡与 OpenVPN 冲突、修复抖音白屏或阿里云/腾讯云等国内域名走海外、或修复私有 DoH 订阅超时时使用本 Skill。
---

# Clash Verge Rev 单客户端 AI 代理与三线隔离配置指南

本 Skill 帮助用户用**唯一一个客户端（Clash Verge Rev）**同时满足以下需求，彻底告别多代理打架、日常换节点导致反重力断连、国内站点绕海外与复杂分组：
- **精简 3 分组界面**：自动重写并合并订阅内繁杂分组，界面只留 3 张清晰中文卡片（另有 2 个隐藏自动测速子组）：
  - **「🔒 Claude 专属住宅专线」**：仅 Claude 全家桶（桌面版进程 / 网页版 / Claude Code）锁死走用户独享静态住宅 ISP，绝不含 `DIRECT` 或普通机场，波动或断连直接硬熔断，0% 暴露本机或机场共享 IP；
  - **「🚀 反重力专线」**：仅保留**真实且速度稳定的美国/新加坡 IP 节点**（内置独立隐藏的 `⚡ 反重力自动选最快`），反重力（Antigravity 域名与 `agy` 进程）、Gemini、Google AI Studio 与 Google 登录认证全部锁定在此专线，彻底避免日常换节点误切到不支持地区/高抖动节点导致反重力连不上；
  - **「🌐 日常高速」**：包含订阅内**全部真实节点**与全局 `⚡ 自动选最快`，承载 ChatGPT、YouTube、GitHub 及所有其他海外日常流量，随时自由切换任意地区节点都不会干扰反重力或 Claude。
- **独立隔离实测优选美/新节点**：提供 [probe_ag_nodes.py](./scripts/probe_ag_nodes.py)，在不干扰当前代理会话的前提下并发核验美/新候选节点的**真实出口国家（`US`/`SG`）、连续 3 轮 Google 延迟稳定性及 Gemini `200 OK` 可达性**，剔除假地区、高抖动、集群漂移和报错节点。
- **国内全量原生直连（零白屏不绕路）**：显式直连抖音/字节全系 CDN、阿里云全家桶、腾讯云/微信全家桶、华为云、B 站、小红书、飞书、钉钉等，并启用 Mihomo 内置 **`GEOSITE,cn`（约 11 万条国内域名）**与 **`GEOSITE,private`** 兜底；同时强制国内域名走**纯 443 端口国内 DoH（`223.5.5.5` / `223.6.6.6`）**，杜绝海外 DNS 污染国内 CDN 导致抖音白屏。
- **OpenVPN 共存防坑**：纯 443 DoH 绕过 OpenVPN Connect 防火墙对 UDP 53 端口的封杀；不覆写 `config.tun` 干扰虚拟网卡开关；支持在「规则模式 + 系统代理」下与公司 OpenVPN 和平共存。
- **高兼容性与防死锁**：自动继承原订阅自带的私有 DoH `nameserver-policy` 并追加 `#DIRECT` 打破死锁；强制关闭 IPv6 杜绝国内无公网 IPv6 导致的 5 秒拨号超时；开启 `unified-delay` 与 TLS/QUIC `sniffer`。

---

## 操作红线（执行前必读）

1. **绝不擅自强杀正在承载当前 AI 会话的主代理软件**：涉及退出旧客户端或切换虚拟网卡时，先准备好全部配置，再指引用户按顺序手动切换，避免对话中断。
2. **凭据仅保存在用户本地**：所有静态住宅 IP 的账号密码只写入用户本机的 `Clash Verge Rev` 配置目录（macOS/Linux 权限 `600`），严禁写入项目仓库、严禁回传或记录到公共位置。
3. **单虚拟网卡铁律**：同一台电脑上严禁同时运行多个抢占全局路由的虚拟网卡（如同时开 Clash 虚拟网卡与全局模式 OpenVPN 或其他代理客户端），否则必然发生底层路由回环与断网。**日常使用公司 OpenVPN 时，Clash 仅开「系统代理」、关闭「虚拟网卡模式」即可稳定共存**。
4. **绝不在 `Script.js` 中硬覆写 `config.tun`**：将虚拟网卡开关完全交由 Clash Verge Rev 界面控制，避免在 OpenVPN 开启状态下触发路由死循环。

---

## 标准执行步骤

### 第 1 步：环境检测与软件准备

1. 检测用户操作系统与芯片架构（macOS Apple Silicon / Intel，或 Windows）。
2. 检查是否已安装 **Clash Verge Rev**：
   - **macOS**：检查 `/Applications/Clash Verge.app`；若未安装，优先通过 `brew install --cask clash-verge-rev` 安装，否则指引从 Clash Verge Rev 官方 GitHub Releases 下载对应架构最新版。
   - **Windows**：检查默认安装目录（`C:\Program Files\Clash Verge`）；未安装则指引从官方 GitHub Releases 安装。
3. **冲突与残留检查（只读）**：
   - 运行 [verify_proxy.py](./scripts/verify_proxy.py) 的冲突检查或手动确认后台没有其他残留代理进程；
   - macOS 务必检查 `networksetup -getdnsservers "Wi-Fi"`：若存在残留的 `198.18.0.1`（某些第三方客户端退出未清理的 Fake-IP DNS），提示用户在「系统设置 → 网络 → Wi-Fi → 详细信息 → DNS」中删除它并恢复自动获取。
4. 确认用户已在 Clash Verge Rev 的「订阅」页导入了至少一个**支持放行外部代理端口（如 `10001~10003`）的标准 Clash 订阅**。

### 第 2 步：采集用户的独享静态住宅 IP 凭据与可选直连项

向用户索取其购买的 **1~3 个独享静态住宅 ISP 连接信息**（如 Decodo / 类似服务商的静态住宅代理），任选以下格式之一即可：
- 常见四段格式：`host:port:username:password`（例如 `isp.example.com:10001:user-xxx-ip-x.x.x.x:password`）
- 或分别提供：协议（`http` 或 `socks5`，是否启用 TLS）、入口域名、端口、用户名、密码。
- 若用户有需要直连的**公司内部域名或 OpenVPN 服务器 IP**，一并记录用于 `--direct-domain` / `--direct-cidr`。

> **选型防坑提示（可顺便提醒用户）**：
> - 尽量选美国西海岸或中西部（如洛杉矶、圣何塞、盐湖城）的纯净家宽双 ISP（如 RCN-Lumen、AT&T、Comcast、Verizon），**避开 GTT Communications 等易被识别为 Hosting 机房的商业骨干网 ASN**；
> - 若代理商后台支持 **Direct IP（用户名锁死单一出口 IP）**，优先使用锁死单 IP 的用户名，防止端口波动时跨城市漂移触发账号风控。

### 第 3 步：（推荐）独立隔离实测筛选真实稳定的美国/新加坡节点

在生成脚本前，先调用 [probe_ag_nodes.py](./scripts/probe_ag_nodes.py) 对用户当前活跃订阅中的所有美国/新加坡候选节点执行独立进程实测（不改系统代理、不干扰当前会话），剔除假地区 IP、Gemini 报错节点、高抖动节点与集群/mieru 等不稳定节点：

```bash
python3 scripts/probe_ag_nodes.py --out ag_nodes.json
```

> 若跳过本步未传 `--ag-nodes-file` / `--ag-node`，模板脚本仍会自动按正则动态筛选订阅中的美国/新加坡节点并自动排除 `mieru`、`集群`、`warp` 等不稳定类型。

### 第 4 步：生成全局扩展脚本并执行真内核校验

拿到用户的住宅 IP 凭据（及上一步导出的 `ag_nodes.json`）后，调用 [render_script.py](./scripts/render_script.py) 基于模板 [Script.template.js](./resources/Script.template.js) 自动生成并校验 `Script.js` 与 `Merge.yaml`：

```bash
# 示例 A：结合实测优选美/新节点清单 + 常见 host:port:user:pass 简写格式
python3 scripts/render_script.py \
  --prefix "独享住宅" \
  --tls \
  --raw "isp.example.com:10001:your_user:your_pass" \
  --ag-nodes-file ag_nodes.json \
  --direct-domain "company.cn"

# 示例 B：自定义节点名称与协议，并固定住宅前置节点（名称|协议|域名|端口|用户名|密码）
python3 scripts/render_script.py \
  --proxy "住宅-主线|http|isp.example.com|10001|your_user|your_pass" \
  --proxy "住宅-备线|http|isp.example.com|10002|your_user|your_pass" \
  --dialer-proxy "🚀 反重力专线"
```

确认输出以下全部通过信号后才可进入下一步：
- `[OK] 已写入全局扩展脚本 -> .../profiles/Script.js`
- `[OK] Node.js 语法检查通过`
- `[OK] verge-mihomo -t 真内核配置校验通过 (0 报错)`

### 第 5 步：指引用户刷新生效并正确选择代理模式

向用户给出清晰的 3 步操作指引：
1. **彻底退出其他代理客户端**（macOS 须右键菜单栏点 Quit，Windows 须退出托盘图标），确保系统里代理客户端只有 Clash Verge Rev 一家。
2. 在 Clash Verge Rev 中：
   - 点左侧 **「订阅」** → 点击当前订阅卡片右上角刷新图标 **`↻`**（或切一下订阅再切回）使全局脚本生效；
   - 确认始终保持 **「规则（Rule）」模式**（**严禁切到「全局（Global）」模式**，否则会跳过规则导致 Claude 泄露走普通机场节点）；
   - **代理开关建议**：
     - **默认推荐仅开启「系统代理」（关闭「虚拟网卡模式」）**：Chrome（网页版 Gemini）、反重力（`agy`）、Claude 桌面端均正常走系统代理，且可与公司 OpenVPN 无缝共存不打架；
     - 仅在**未连接公司 VPN** 且遇到不认系统代理的软件/命令行时，再临时开启「虚拟网卡（TUN）」。
3. 点左侧 **「代理」**，界面现在只剩 3 张清晰卡片：
   - **`🔒 Claude 专属住宅专线`**：默认选中第 1 颗住宅 IP，平时无需改动；
   - **`🚀 反重力专线`**：仅含实测稳定的真实美国/新加坡节点，保持默认 **`⚡ 反重力自动选最快`**（或手动固定其中一颗低延迟新加坡固定 IP），专门保障反重力与网页版 Gemini 永不掉线；
   - **`🌐 日常高速`**：包含订阅内全部真实节点，保持默认 **`⚡ 自动选最快`** 或随心切换任意地区节点，绝不影响反重力与 Claude。

### 第 6 步：全链路只读验收

待用户刷新并开启 Clash Verge Rev 后，运行一键只读验收脚本核实最终效果：

```bash
python3 scripts/verify_proxy.py --port 7897
```

验收通过标准：
1. 无多代理进程冲突，macOS Wi-Fi DNS 无 `198.18.0.1` 残留；
2. 运行模式为 `rule`，3 分组已正确加载；
3. 四通道全通：国内直连（抖音、阿里云、腾讯云）快速直通不绕海外，反重力专线（CloudCode/Gemini）稳定快速，日常高速（GitHub）畅通，Claude 专属通道连通正常；
4. `ipinfo.io` 返回的 IP 确为用户购买的独享静态住宅 IP，且 `ip-api` 核验 `hosting=False`、`proxy=False`。

---

## 常见问题与排障索引

如遇 Clash 虚拟网卡与 OpenVPN 冲突、抖音白屏/阿里云腾讯云走海外、测速全员超时、延迟飙升、住宅代理连不上等问题，直接阅读 [troubleshooting.md](./references/troubleshooting.md) 按现象对症处理。
