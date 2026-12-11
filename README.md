# Clash Verge Rev 精简 3 分组 + Claude 独享住宅硬熔断 + 反重力美/新专线隔离 Skill

这是一个开箱即用的标准化 **AI Agent Skill**，兼容 **Antigravity、Claude Code、Codex、Cursor** 等支持 `SKILL.md` 规范的 AI 工具，支持 **macOS / Windows**。

## 这套配置能帮你解决什么？

1. **全电脑只开一个代理客户端（Clash Verge Rev）**：告别多个代理软件抢虚拟网卡、改坏 DNS 断网的烦恼；
2. **界面精简到只剩 3 张中文卡片，三线彻底物理隔离**：
   - **`🔒 Claude 专属住宅专线`**：Claude 桌面版 / 网页版 / 终端 Claude Code 100% 锁死走你自己买的独享静态住宅 IP，**无直连后门，波动断链即自动熔断，绝不泄露本机或机场 IP**；
   - **`🚀 反重力专线`**：仅保留**经实测真实且速度稳定的美国/新加坡 IP 节点**（内置独立 `⚡ 反重力自动选最快`），反重力（Antigravity 域名与客户端进程）、网页版 Gemini 与 Google 登录认证全部锁定在此专线，**彻底解决日常换节点后反重力连不上的痛点**；
   - **`🌐 日常高速`**：包含订阅内**全部真实节点**与全局 `⚡ 自动选最快`，ChatGPT、YouTube、GitHub 及日常浏览自由切换任意地区节点，绝不牵连反重力和 Claude；
3. **内置独立节点实测优选工具**：`scripts/probe_ag_nodes.py` 可在不干扰当前会话的前提下，自动核验美/新节点的真实出口国家（`US`/`SG`）、连续 3 轮延迟稳定性及 Gemini 可达性，自动踢掉假地区、高抖动与报错节点；
4. **国内全量原生直连，杜绝白屏与绕路**：显式覆盖抖音/字节全系 CDN、阿里云全家桶、腾讯云/微信全家桶、华为云、B 站、小红书、飞书、钉钉等，并以 `GEOSITE,cn`（约 11 万条国内域名）兜底，所有国内流量不走海外分组；
5. **纯 443 国内 DoH，兼容公司 OpenVPN**：国内域名强制走 `https://223.5.5.5/dns-query` / `https://223.6.6.6/dns-query`，彻底防止海外 DNS 污染国内 CDN，同时绕过 OpenVPN Connect 防火墙对 UDP 53 端口的封杀；
6. **深度防坑**：自动兼容带私有 DoH 解析的高端订阅防死锁、自动关闭 IPv6 防国内无 IPv6 超时、全链路防 DNS 泄露。

---

## 30 秒安装与使用（发给同事看这里）

### 第 1 步：克隆本仓库到你的 AI 技能目录

按你正在使用的 AI 工具，选择对应路径执行 `git clone` 即可：

```bash
# Antigravity（反重力，全局生效）
git clone https://github.com/hhh-web-a/clash-verge-ai-proxy.git ~/.gemini/config/skills/clash-verge-ai-proxy

# Claude Code
git clone https://github.com/hhh-web-a/clash-verge-ai-proxy.git ~/.claude/skills/clash-verge-ai-proxy

# Codex
git clone https://github.com/hhh-web-a/clash-verge-ai-proxy.git ~/.codex/skills/clash-verge-ai-proxy
```

> 也可以直接下载 ZIP 解压到上述对应目录（或当前项目的 `.agents/skills/clash-verge-ai-proxy/`）。

### 第 2 步：提前准备好你自己的 2 样东西

1. 一个能导出 **标准 Clash 订阅链接** 且 **放行外部代理端口（如 `10001~10003`）** 的高速机场订阅（先在 Clash Verge Rev 里导入好）；
2. 你自己购买的 **1~3 个独享静态住宅 ISP 连接信息**（格式如 `isp.example.com:10001:用户名:密码`）。

### 第 3 步：直接跟 AI 说一句话

打开你的 AI 对话框，直接把下面这句话发给它：

> 帮我用 `clash-verge-ai-proxy` 这个 skill 配置我的 Clash Verge Rev：Claude 锁死走我自己的独享静态住宅 IP，反重力单独走实测真实且稳定的美国/新加坡专线，日常上网单独开全节点自动选最快分组，国内站点全部直连。

AI 会自动引导你核对环境、帮你生成并校验全局扩展脚本、最后一键跑通全链路体检！

---

## 日常使用铁律

- 永远只开 **Clash Verge Rev** 这一个代理软件，**彻底退出**其他代理客户端；
- Clash Verge Rev 永远保持 **「规则（Rule）」模式**，**不要切「全局（Global）」模式**；
- **如果同时使用公司 OpenVPN**：保持 Clash **只开「系统代理」、关闭「虚拟网卡模式（TUN）」**，网页版 Gemini、反重力、Claude 与公司内网即可 100% 和平共存不打架。
