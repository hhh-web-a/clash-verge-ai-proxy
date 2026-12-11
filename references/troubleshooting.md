# 常见问题与实战排坑速查手册

本手册整理了在实际部署 Clash Verge Rev + 独享静态住宅 IP + 反重力专线过程中最容易遇到的 9 类坑及精确排查方法。

---

## 1. 导入新订阅后节点「全部 Timeout 超时」

### 现象 A：订阅使用了私有加密 DoH 域名解析
- **根因**：部分高端机场的节点域名在公网 DNS（`223.5.5.5` / `119.29.29.29`）无法解析，必须在配置里通过它自带的私有 `nameserver-policy`（如 `https://private-doh.example:2096/dns-query/...`）解析。如果开启了防泄露选项 `respect-rules: true`，且未给该私有 DoH 域名指定 `#DIRECT` 放行，就会产生 **“连接节点前要连 DoH → 连 DoH 又去走节点”** 的死锁，导致全部节点 5 秒超时。
- **解决**：本 Skill 的 [Script.template.js](../resources/Script.template.js) 已内置自动提取原订阅 `nameserver-policy`、自动追加 `#DIRECT` 并置顶 `DOMAIN,<doh-host>,DIRECT` 的防死锁逻辑。若仍超时，检查原订阅的 `dns` 字段是否使用了非常规字段名。

### 现象 B：原订阅开启了 `ipv6: true`，但本地宽带无公网 IPv6
- **根因**：节点域名同时返回了 IPv4 (`A`) 和 IPv6 (`AAAA`) 记录，在无公网 IPv6 的路由器/宽带下，Mihomo 尝试拨号 IPv6 会死等 5 秒超时。
- **解决**：模板脚本已强制写入 `config["ipv6"] = false` 与 `config.dns["ipv6"] = false`。

### 现象 C：macOS Wi-Fi 残留了 `198.18.0.1` 手动 DNS
- **根因**：此前用过某些基于 FlClash/Clash 换皮的第三方客户端，它们开虚拟网卡时会把 macOS Wi-Fi 手动 DNS 硬改写成 `198.18.0.1`，关闭时没还原。结果测速时并发解析 50 个节点域名全部打回虚拟网卡发生 5000ms / 8000ms 自环卡顿（典型症状：延迟显示为 `5071ms`、`8079ms`）。
- **解决**：
  - 图形界面：`系统设置 → 网络 → Wi-Fi → 详细信息 → DNS`，删掉 `198.18.0.1` 留空恢复自动获取；
  - 终端一行：`networksetup -setdnsservers "Wi-Fi" Empty && dscacheutil -flushcache`。

---

## 2. 普通节点能上网，但「🔒 Claude 专属住宅专线」全部超时

- **排查方向 1：机场服务端封禁了外部代理端口（最常见！）**
  - 很多机场为了防止套娃转发，会在节点防火墙屏蔽常见的外部住宅代理端口（如 `10001~10003`）。
  - **判断方法**：在「🚀 反重力专线」或「🌐 日常高速」里切换不同地区节点（如从香港换成日本或新加坡）重测住宅节点延迟；若整个订阅所有节点都无法连通 `isp-host:port`，则说明该机场服务端封了端口，需更换支持放行端口的机场订阅。
- **排查方向 2：本地同时开了两个代理软件抢虚拟网卡**
  - 同一时刻只能有一个软件掌管虚拟网卡。彻底退出其他所有代理软件，仅保留 Clash Verge Rev，刷新 DNS 缓存后重测。

---

## 3. Claude 桌面端（`Claude.app` / `Claude.exe`）能连上但一直卡骨架屏、传图超时

- **先做控制变量带宽测速**：分别测「仅走前置机场下载 500KB」和「走前置 → 静态住宅代理下载 500KB」：
  - 若前置机场自己只有几十~100 KB/s：换延迟更低、不丢包的香港/日本/新加坡固定 IP 节点，并优先使用有线网络或 `5GHz` Wi-Fi；
  - 若前置机场本身有 `1 MB/s+`，但一过住宅代理就骤降到 `10~30 KB/s`：大概率是**静态住宅 IP 服务商当前网段正在发生故障或带宽严重拥堵**，登录住宅代理后台看是否有服务中断告警，直接联系客服要求更换至**非故障网段的美国西海岸/中西部双 ISP**。

---

## 4. 购买和更换独享静态住宅 IP 的避坑建议

1. **拒绝商业骨干网 / 机房 ASN**：客服有时会提议把故障网段免费换成 **`GTT Communications (AS3257)`** 等商业骨干网运营商，这类 ASN 在主流风控库里经常被标为 `Hosting / Business`，**务必婉拒**。
2. **优先挑选正宗美国家宽 / 双 ISP（Dual-ISP）**：如 **RCN-Lumen（盐湖城等中西部，离亚洲更近延迟低）**、**AT&T**、**Comcast**、**Verizon**、**Charter/Spectrum** 等，拿到手后立即用 `verify_proxy.py` 核验 `hosting: false` 且 `proxy: false`。
3. **防止跨城市 IP 漂移**：如果服务商支持在用户名里绑定具体 IP（如 `user-<账号>-ip-<目标IP>`），优先使用绑定单 IP 的凭证填入 `render_script.py`，确保账号长期固定在同一个美国城市和同一个 IP 上。

---

## 5. 为什么不要切到 Clash 的「全局（Global）」模式？反重力能连上吗？

- **绝对不要切「全局」**：Clash 的「全局模式」会跳过所有 `rules`，把 Claude 也一起切到普通机场共享节点，直接破坏住宅 IP 隔离。
- **规则模式下反重力 100% 稳连**：本脚本已把 `antigravity.google`、`gemini.google.com`、`googleapis.com`、`google.com` 及 `agy` / `Antigravity` 进程锁定指向独立的「🚀 反重力专线」（仅含真实且稳定的美国/新加坡节点），而其他日常海外流量由「🌐 日常高速」和底部 `MATCH,🌐 日常高速` 承接，互不干扰。

---

## 6. 网页版 Gemini 提示「异常流量」且出现 `IP1 ≠ IP2`（如 `2a09:bac...`）

- **根因**：
  1. `2a09:bac...` 是 Cloudflare WARP 的共享 IPv6 段，信誉度低易触发 Google 硬风控；
  2. `IP1 ≠ IP2` 说明代理开启了负载均衡/多节点轮询，或不同 Google 域名分流到了不同节点，导致跳转验证时出口 IP 跳变。
- **解决**：
  1. 在「🚀 反重力专线」中保持默认「⚡ 反重力自动选最快」或**手动固定单个非 WARP 出口的稳定新加坡/美国固定 IP 节点**，不要用负载均衡；
  2. 确认脚本已强制关闭 IPv6（`ipv6: false`）；
  3. 清理 Chrome 中 `google.com` 与 `gemini.google.com` 的 Cookie（`chrome://settings/content/all`）。

---

## 7. 打开 Clash 虚拟网卡（TUN）后，公司 OpenVPN 失效或全网下行变 `0 B/s`

- **根因（Windows 实测复盘）**：
  1. 许多公司 OpenVPN 服务端会推送全局接管路由（`0.0.0.0/1` 和 `128.0.0.0/1`，掩码 `/1` 按最长前缀匹配原则永远优先于虚拟网卡写入的 `0.0.0.0/0`），并让 OpenVPN Connect 下发全局 NRPT 策略及 Windows 防火墙规则 `block IPv4 DNS requests from other apps`（封杀其他程序发出的 UDP 53 与回环 DNS 请求）；
  2. 当同时开启代理虚拟网卡（Clash TUN 或 DOVE 虚拟网卡）与全局模式 OpenVPN 时，外网流量会被 `/1` 路由直接截走走公司国内出口，甚至导致旁路路由错绑引发 **虚拟网卡 ↔ OpenVPN 死循环**（外网全挂或下行流量直接归零）；
  3. 同时，开启 Clash 虚拟网卡后 `DIRECT` 流量会被绑定到物理网卡直出，导致需要走公司 OpenVPN 出口白名单的业务域名（如内部 Jenkins / 管理后台）绕过 OpenVPN 无法访问。
- **解决**：
  1. **最稳方案（推荐）**：同时使用公司 OpenVPN 时，**Clash 仅开启「系统代理」、关闭「虚拟网卡模式（TUN）」**。此时底层路由归 OpenVPN，Chrome、网页版 Gemini、反重力、Claude 均走 Clash 系统代理，公司内网与白名单站点走 `DIRECT` 后顺着系统路由自然进入 OpenVPN，零冲突；
  2. **DNS 防封杀**：新版 [Script.template.js](../resources/Script.template.js) 已将国内 DNS 全部改为纯 TCP 443 端口 DoH（`https://223.5.5.5/dns-query`、`https://223.6.6.6/dns-query`），彻底绕开 OpenVPN 防火墙对 UDP 53 端口的拦截，且不再在脚本中硬覆写 `config.tun`。

---

## 8. 抖音白屏、阿里云 / 腾讯云等国内域名走海外分组

- **根因**：
  1. 原先仅手工列出少量国内域名（漏掉 `douyincdn.com`、`bytetos.com`、`amemv.com`、`aliyun.com`、`aliyuncs.com`、`tencentcloud.com`、`myqcloud.com` 等）；
  2. 未配置 `GEOSITE,cn` 规则与 `nameserver-policy["geosite:cn,private"]` 时，未命中的国内域名在 `GEOIP,CN` 判断前会先发往海外 DNS（`1.1.1.1` / `8.8.8.8`）解析，拿到海外 CDN IP 后匹配 `GEOIP,CN` 失败、最终落入 `MATCH` 走了海外分组，导致抖音跨区白屏、国内云控制台卡顿。
- **解决**：
  - 新版 [Script.template.js](../resources/Script.template.js) 已全面补全抖音/字节、阿里云、腾讯云/微信等全系域名直连，内置 `GEOSITE,cn,DIRECT`（约 11 万条国内域名），并配置 `nameserver-policy["geosite:cn,private"]` 走纯 443 国内 DoH。
  - 若仍有特定公司或小众国内域名需强制直连，生成脚本时传入 `--direct-domain yourdomain.cn` 即可。

---

## 9. 为什么日常一换节点，反重力（Antigravity）或网页版 Gemini 就连不上？

- **根因**：
  1. 当反重力与日常上网共用同一个分组时，若网络波动导致自动测速切换到香港、澳门、欧洲或不支持地区/风控严格的共享节点，反重力（Antigravity）与网页版 Gemini 会立刻报地区不支持或连接超时；
  2. 部分机场中名称标注为「美国/新加坡」的节点实际存在假地区（出口不在 `US`/`SG`）、`mieru` 等协议连 Gemini 报错、或单轮延迟飙升破秒等问题。
- **解决**：
  1. 新版 [Script.template.js](../resources/Script.template.js) 已将原分组拆分为独立的 **「🚀 反重力专线」** 与 **「🌐 日常高速」**，反重力域名与客户端进程（`agy.exe` / `Antigravity.exe` 等）锁死走反重力专线，日常切节点完全不干扰反重力；
  2. 部署前先运行 `python3 scripts/probe_ag_nodes.py --out ag_nodes.json` 实测筛选真实归属 `SG`/`US`、连续 3 轮稳定低延迟且 Gemini 返回 `200 OK` 的节点，再通过 `render_script.py --ag-nodes-file ag_nodes.json` 注入即可。
