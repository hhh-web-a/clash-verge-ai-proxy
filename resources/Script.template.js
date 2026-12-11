// Clash Verge Rev 全局扩展脚本（精简 3 分组 + 独享静态住宅 IP 硬熔断 + 反重力美/新专线隔离 + 国内全量直连 + 443 纯 DoH 兼容 OpenVPN）
// 特性：
//   1) 界面仅保留 3 个清晰中文分组（另有 2 个隐藏自动测速子组）：
//      - 「🔒 Claude 专属住宅专线」：仅含你的独享静态住宅 ISP（绝无 DIRECT，断链即硬熔断防泄露）
//      - 「🚀 反重力专线」：仅含真实且速度稳定的美国/新加坡节点（默认独立自动选最快），反重力/Gemini/Google 与日常换节点彻底隔离
//      - 「🌐 日常高速」：包含订阅内全部真实节点（默认全量自动选最快），日常上网/ChatGPT/YouTube/GitHub 自由切节点不影响反重力与 Claude
//   2) 国内全量直连防绕路：显式覆盖抖音/字节全系 CDN、阿里云全家桶、腾讯云/微信全家桶、华为云、B站、小红书、飞书、钉钉等，
//      并以 Mihomo 内置全量规则库 GEOSITE,cn 与 GEOSITE,private 兜底，杜绝国内域名掉入海外分组
//   3) 全链路 443 纯 DoH 防污染 & 兼容公司 OpenVPN：
//      - 国内域名强制走纯 443 端口国内 DoH（223.5.5.5 / 223.6.6.6），彻底避免海外 DNS 污染国内 CDN 导致抖音白屏；
//      - 同时绕过 OpenVPN Connect 防火墙对 UDP 53 端口的封杀，且绝不覆写 config.tun 干扰界面虚拟网卡开关
//   4) 兼容任何 Clash / Mihomo 订阅（含带私有 nameserver-policy DoH 解析的高端订阅，自动追加 #DIRECT 防死锁）
//   5) 强制关闭 IPv6 避免无公网 IPv6 环境下拨号超时，开启 unified-delay 真实单程测速

function main(config, profileName) {
  if (!config || typeof config !== "object") {
    return config;
  }

  config.proxies = Array.isArray(config.proxies) ? config.proxies : [];
  config["proxy-groups"] = Array.isArray(config["proxy-groups"])
    ? config["proxy-groups"]
    : [];
  config.rules = Array.isArray(config.rules) ? config.rules : [];

  var CLAUDE_GROUP = "🔒 Claude 专属住宅专线";
  var AG_GROUP = "🚀 反重力专线";
  var AG_AUTO_GROUP = "⚡ 反重力自动选最快";
  var DAILY_GROUP = "🌐 日常高速";
  var AUTO_FAST_GROUP = "⚡ 自动选最快";

  // 由 render_script.py 按用户自己的配置自动填充（模板本身不含任何真实凭据或节点名）
  var RESIDENTIAL_PROXIES = /*__RESIDENTIAL_PROXIES_JSON__*/[];
  var DIALER_PROXY = /*__DIALER_PROXY_JSON__*/"🚀 反重力专线";
  var AG_VERIFIED_NODES = /*__AG_NODES_JSON__*/[];
  var EXTRA_DIRECT_RULES = /*__EXTRA_DIRECT_RULES_JSON__*/[];

  // 1. 过滤掉历史注入节点与非真实节点（套餐到期 / 剩余流量 / 官网提示 / DIRECT / REJECT）
  var injectedNameSet = {};
  for (var ri = 0; ri < RESIDENTIAL_PROXIES.length; ri++) {
    if (RESIDENTIAL_PROXIES[ri] && RESIDENTIAL_PROXIES[ri].name) {
      injectedNameSet[RESIDENTIAL_PROXIES[ri].name] = true;
    }
  }
  var skipNamePattern = /剩余|流量|到期|官网|地址|重置|客服|邀请|通知|失联|更新订阅|发布页|说明|群组|频道/i;

  var cleanRealProxies = [];
  var realProxyNames = [];
  for (var i = 0; i < config.proxies.length; i++) {
    var p = config.proxies[i];
    if (!p || !p.name) continue;
    if (injectedNameSet[p.name]) continue;
    if (p.type === "direct" || p.type === "reject") continue;
    if (skipNamePattern.test(p.name)) continue;
    cleanRealProxies.push(p);
    realProxyNames.push(p.name);
  }

  // 2. 识别原订阅中哪些旧策略组属于“国内直连”或“拦截”，用于平滑重写原订阅规则，避免报 rule proxy not found
  var directLikeGroups = { DIRECT: true };
  var rejectLikeGroups = { REJECT: true };
  var directNamePattern = /domestic|china|cn|直连|国内|哔哩|bilibili|抖音|douyin|苹果|apple|微软|microsoft|steam|微信|wechat/i;
  var rejectNamePattern = /reject|adblock|广告|拦截|隐私/i;

  for (var g = 0; g < config["proxy-groups"].length; g++) {
    var og = config["proxy-groups"][g];
    if (!og || !og.name) continue;
    var gName = String(og.name);
    var firstChoice = Array.isArray(og.proxies) && og.proxies.length > 0 ? String(og.proxies[0]) : "";
    if (rejectNamePattern.test(gName) || firstChoice === "REJECT") {
      rejectLikeGroups[gName] = true;
    } else if (directNamePattern.test(gName) || firstChoice === "DIRECT") {
      directLikeGroups[gName] = true;
    }
  }

  // 3. 筛选「🚀 反重力专线」节点：优先使用经实测验证的真实稳定美国/新加坡节点白名单；
  //    若未指定白名单或订阅改名导致未命中，则自动按正则动态筛选美/新节点并剔除不稳定类型（mieru/集群/WARP），保证任何订阅永不报错
  var agProxyNames = [];
  if (Array.isArray(AG_VERIFIED_NODES) && AG_VERIFIED_NODES.length > 0) {
    for (var ai = 0; ai < AG_VERIFIED_NODES.length; ai++) {
      var wn = AG_VERIFIED_NODES[ai];
      if (wn && realProxyNames.indexOf(wn) !== -1 && agProxyNames.indexOf(wn) === -1) {
        agProxyNames.push(wn);
      }
    }
  }
  if (agProxyNames.length === 0) {
    var agIncludePattern = /新加坡|美国|狮城|\bSG\b|\bUS\b|Singapore|United\s*States|America|🇸🇬|🇺🇸/i;
    var agExcludePattern = /mieru|集群|warp|家宽测试|倍率|实验|测试/i;
    for (var fi = 0; fi < realProxyNames.length; fi++) {
      var cand = realProxyNames[fi];
      if (agIncludePattern.test(cand) && !agExcludePattern.test(cand)) {
        agProxyNames.push(cand);
      }
    }
  }
  // 极端兜底：若该订阅完全没有美/新节点，回退至全部真实节点避免配置校验报错
  if (agProxyNames.length === 0) {
    agProxyNames = realProxyNames.slice();
  }

  // 4. 绑定所有独享住宅 IP 节点的链式前置（默认走「🚀 反重力专线」或用户指定的稳定前置节点，日常换节点不会影响 Claude）
  var resolvedDialer =
    DIALER_PROXY === AG_GROUP ||
    DIALER_PROXY === DAILY_GROUP ||
    realProxyNames.indexOf(DIALER_PROXY) >= 0
      ? DIALER_PROXY
      : AG_GROUP;

  var residentialNames = [];
  var residentialHosts = [];
  var normalizedResidential = [];
  for (var rIdx = 0; rIdx < RESIDENTIAL_PROXIES.length; rIdx++) {
    var item = Object.assign({}, RESIDENTIAL_PROXIES[rIdx]);
    item["dialer-proxy"] = resolvedDialer;
    normalizedResidential.push(item);
    residentialNames.push(item.name);
    if (item.server && residentialHosts.indexOf(item.server) === -1) {
      residentialHosts.push(item.server);
    }
  }

  config.proxies = cleanRealProxies.concat(normalizedResidential);

  // 5. 重构策略组：界面展示 3 张直观卡片 + 2 个隐藏的独立自动测速选最快组
  // 若用户未填入住宅 IP，则 Claude 专用组设为 REJECT 熔断占位，杜绝静默泄露
  var claudeGroupMembers = residentialNames.length > 0 ? residentialNames : ["REJECT"];
  var agGroupMembers = agProxyNames.length > 0
    ? [AG_AUTO_GROUP].concat(agProxyNames)
    : ["REJECT"];
  var dailyGroupMembers = realProxyNames.length > 0
    ? [AUTO_FAST_GROUP].concat(realProxyNames)
    : ["REJECT"];

  config["proxy-groups"] = [
    {
      name: CLAUDE_GROUP,
      type: "select",
      proxies: claudeGroupMembers
    },
    {
      name: AG_GROUP,
      type: "select",
      proxies: agGroupMembers
    },
    {
      name: DAILY_GROUP,
      type: "select",
      proxies: dailyGroupMembers
    },
    {
      name: AG_AUTO_GROUP,
      type: "url-test",
      hidden: true,
      proxies: agProxyNames.length > 0 ? agProxyNames : ["REJECT"],
      url: "https://www.gstatic.com/generate_204",
      interval: 180,
      tolerance: 50
    },
    {
      name: AUTO_FAST_GROUP,
      type: "url-test",
      hidden: true,
      proxies: realProxyNames.length > 0 ? realProxyNames : ["REJECT"],
      url: "https://www.gstatic.com/generate_204",
      interval: 180,
      tolerance: 50
    }
  ];

  // 6. 平滑改写原订阅规则，将旧策略组名统一收口到 DIRECT / REJECT / 🌐 日常高速
  var validTargets = { DIRECT: true, REJECT: true };
  validTargets[CLAUDE_GROUP] = true;
  validTargets[AG_GROUP] = true;
  validTargets[AG_AUTO_GROUP] = true;
  validTargets[DAILY_GROUP] = true;
  validTargets[AUTO_FAST_GROUP] = true;

  var rewrittenOldRules = [];
  for (var r = 0; r < config.rules.length; r++) {
    var rule = config.rules[r];
    if (typeof rule !== "string") continue;
    var parts = rule.split(",");
    if (parts.length < 2) continue;

    var targetIdx = parts[0].toUpperCase() === "MATCH" ? 1 : 2;
    if (parts.length <= targetIdx) continue;

    var oldTarget = parts[targetIdx].trim();
    if (rejectLikeGroups[oldTarget]) {
      parts[targetIdx] = "REJECT";
    } else if (directLikeGroups[oldTarget]) {
      parts[targetIdx] = "DIRECT";
    } else if (!validTargets[oldTarget]) {
      parts[targetIdx] = DAILY_GROUP;
    }
    rewrittenOldRules.push(parts.join(","));
  }

  // 6. 提取原订阅自带私有 DoH 服务器域名置顶放行 DIRECT，防止开启 respect-rules 后触发“节点↔DoH”死锁
  var privateDohDirectRules = [];
  if (
    config.dns &&
    config.dns["nameserver-policy"] &&
    typeof config.dns["nameserver-policy"] === "object"
  ) {
    var pKeys = Object.keys(config.dns["nameserver-policy"]);
    for (var pi = 0; pi < pKeys.length; pi++) {
      var list = config.dns["nameserver-policy"][pKeys[pi]];
      if (Array.isArray(list)) {
        for (var pj = 0; pj < list.length; pj++) {
          var dm = String(list[pj]).match(/^(?:https?|tls|quic):\/\/([^/:?#]+)/i);
          if (dm && dm[1]) {
            var rLine = "DOMAIN," + dm[1] + ",DIRECT";
            if (privateDohDirectRules.indexOf(rLine) === -1) {
              privateDohDirectRules.push(rLine);
            }
          }
        }
      }
    }
  }

  // 7. 置顶最高优先级分流规则
  var vpnAndLanDirectRules = [
    // 私网网段与 OpenVPN 客户端进程直连，防止隧道回环或内网断流
    "IP-CIDR,10.0.0.0/8,DIRECT,no-resolve",
    "IP-CIDR,172.16.0.0/12,DIRECT,no-resolve",
    "IP-CIDR,192.168.0.0/16,DIRECT,no-resolve",
    "IP-CIDR,100.64.0.0/10,DIRECT,no-resolve",
    "PROCESS-NAME,OpenVPNConnect.exe,DIRECT",
    "PROCESS-NAME,ovpnconnector.exe,DIRECT",
    "PROCESS-NAME,ovpnhelper_service.exe,DIRECT",
    "PROCESS-NAME,openvpn.exe,DIRECT"
  ].concat(Array.isArray(EXTRA_DIRECT_RULES) ? EXTRA_DIRECT_RULES : []);

  var antigravityDomainRules = [
    // 反重力 / Gemini / Google AI / Google 登录与核心接口锁死走「🚀 反重力专线」（仅真实稳定美/新 IP）
    "DOMAIN-SUFFIX,antigravity.google," + AG_GROUP,
    "DOMAIN-SUFFIX,gemini.google.com," + AG_GROUP,
    "DOMAIN-SUFFIX,gemini.google," + AG_GROUP,
    "DOMAIN-SUFFIX,aistudio.google.com," + AG_GROUP,
    "DOMAIN-SUFFIX,deepmind.com," + AG_GROUP,
    "DOMAIN-SUFFIX,deepmind.google," + AG_GROUP,
    "DOMAIN-SUFFIX,labs.google," + AG_GROUP,
    "DOMAIN-SUFFIX,withgoogle.com," + AG_GROUP,
    "DOMAIN-SUFFIX,googleapis.com," + AG_GROUP,
    "DOMAIN-SUFFIX,google.com," + AG_GROUP,
    "DOMAIN-SUFFIX,gstatic.com," + AG_GROUP,
    "DOMAIN-SUFFIX,googleusercontent.com," + AG_GROUP,
    "DOMAIN-SUFFIX,gvt1.com," + AG_GROUP,
    "DOMAIN-SUFFIX,gvt2.com," + AG_GROUP,
    "DOMAIN-SUFFIX,ggpht.com," + AG_GROUP
  ];

  var antigravityProcessRules = [
    // 反重力客户端/CLI 自身发起的其他海外请求兜底走「🚀 反重力专线」（放在国内直连规则之后，确保访问内网/国内站仍直连）
    "PROCESS-NAME,agy.exe," + AG_GROUP,
    "PROCESS-NAME,Antigravity.exe," + AG_GROUP,
    "PROCESS-NAME,language_server_windows_x64.exe," + AG_GROUP,
    "PROCESS-NAME,agy," + AG_GROUP,
    "PROCESS-NAME,Antigravity," + AG_GROUP
  ];

  var dailyForeignRules = [
    // 日常海外常用站点走「🌐 日常高速」（全节点自动选最快，自由切换不影响反重力与 Claude）
    "DOMAIN-SUFFIX,openai.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,chatgpt.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,oaistatic.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,oaiusercontent.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,sora.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,youtube.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,youtu.be," + DAILY_GROUP,
    "DOMAIN-SUFFIX,googlevideo.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,github.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,githubusercontent.com," + DAILY_GROUP,
    "DOMAIN-SUFFIX,githubassets.com," + DAILY_GROUP
  ];

  var domesticDirectRules = [
    // 抖音 / 字节跳动全家桶（含全系 CDN 与接口域名，避免海外 DNS 污染或跨区风控白屏）
    "DOMAIN-SUFFIX,douyin.com,DIRECT",
    "DOMAIN-SUFFIX,douyincdn.com,DIRECT",
    "DOMAIN-SUFFIX,douyinpic.com,DIRECT",
    "DOMAIN-SUFFIX,douyinstatic.com,DIRECT",
    "DOMAIN-SUFFIX,douyinvod.com,DIRECT",
    "DOMAIN-SUFFIX,douyinliving.com,DIRECT",
    "DOMAIN-SUFFIX,iesdouyin.com,DIRECT",
    "DOMAIN-SUFFIX,amemv.com,DIRECT",
    "DOMAIN-SUFFIX,bytedance.com,DIRECT",
    "DOMAIN-SUFFIX,bytedns.net,DIRECT",
    "DOMAIN-SUFFIX,bytedns1.com,DIRECT",
    "DOMAIN-SUFFIX,bytecdn.cn,DIRECT",
    "DOMAIN-SUFFIX,byteimg.com,DIRECT",
    "DOMAIN-SUFFIX,bytegoofy.com,DIRECT",
    "DOMAIN-SUFFIX,bytetos.com,DIRECT",
    "DOMAIN-SUFFIX,byteeffecttos.com,DIRECT",
    "DOMAIN-SUFFIX,bytefcdn.com,DIRECT",
    "DOMAIN-SUFFIX,bytegecko.com,DIRECT",
    "DOMAIN-SUFFIX,zjcdn.com,DIRECT",
    "DOMAIN-SUFFIX,pstatp.com,DIRECT",
    "DOMAIN-SUFFIX,snssdk.com,DIRECT",
    "DOMAIN-SUFFIX,toutiao.com,DIRECT",
    "DOMAIN-SUFFIX,toutiaostatic.com,DIRECT",
    "DOMAIN-SUFFIX,zijieapi.com,DIRECT",
    "DOMAIN-SUFFIX,ecombdapi.com,DIRECT",
    "DOMAIN-SUFFIX,ixigua.com,DIRECT",
    "DOMAIN-SUFFIX,volcengine.com,DIRECT",
    "DOMAIN-SUFFIX,volces.com,DIRECT",
    "DOMAIN-SUFFIX,feishu.cn,DIRECT",
    "DOMAIN-SUFFIX,feishucdn.com,DIRECT",
    "DOMAIN-SUFFIX,larkoffice.com,DIRECT",

    // 阿里云 / 阿里全家桶
    "DOMAIN-SUFFIX,aliyun.com,DIRECT",
    "DOMAIN-SUFFIX,aliyuncs.com,DIRECT",
    "DOMAIN-SUFFIX,alicloud.com,DIRECT",
    "DOMAIN-SUFFIX,alibabacloud.com,DIRECT",
    "DOMAIN-SUFFIX,alibaba.com,DIRECT",
    "DOMAIN-SUFFIX,alicdn.com,DIRECT",
    "DOMAIN-SUFFIX,aliapp.org,DIRECT",
    "DOMAIN-SUFFIX,alipay.com,DIRECT",
    "DOMAIN-SUFFIX,alipayobjects.com,DIRECT",
    "DOMAIN-SUFFIX,taobao.com,DIRECT",
    "DOMAIN-SUFFIX,tmall.com,DIRECT",
    "DOMAIN-SUFFIX,tbcdn.cn,DIRECT",
    "DOMAIN-SUFFIX,dingtalk.com,DIRECT",
    "DOMAIN-SUFFIX,dingtalkapps.com,DIRECT",
    "DOMAIN-SUFFIX,amap.com,DIRECT",
    "DOMAIN-SUFFIX,yuque.com,DIRECT",
    "DOMAIN-SUFFIX,npmmirror.com,DIRECT",

    // 腾讯云 / 腾讯 / 微信全家桶
    "DOMAIN-SUFFIX,tencent.com,DIRECT",
    "DOMAIN-SUFFIX,tencentcloud.com,DIRECT",
    "DOMAIN-SUFFIX,tencent-cloud.net,DIRECT",
    "DOMAIN-SUFFIX,tencentyun.com,DIRECT",
    "DOMAIN-SUFFIX,qcloud.com,DIRECT",
    "DOMAIN-SUFFIX,myqcloud.com,DIRECT",
    "DOMAIN-SUFFIX,qcloudcdn.com,DIRECT",
    "DOMAIN-SUFFIX,qcloudimg.com,DIRECT",
    "DOMAIN-SUFFIX,qq.com,DIRECT",
    "DOMAIN-SUFFIX,weixin.qq.com,DIRECT",
    "DOMAIN-SUFFIX,wechat.com,DIRECT",
    "DOMAIN-SUFFIX,servicewechat.com,DIRECT",
    "DOMAIN-SUFFIX,gtimg.com,DIRECT",
    "DOMAIN-SUFFIX,qpic.cn,DIRECT",
    "DOMAIN-SUFFIX,qlogo.cn,DIRECT",
    "DOMAIN-SUFFIX,idqqimg.com,DIRECT",
    "DOMAIN-SUFFIX,tenpay.com,DIRECT",

    // 其他常用国内云 / 办公 / 开发 / 自媒体站点
    "DOMAIN-SUFFIX,huaweicloud.com,DIRECT",
    "DOMAIN-SUFFIX,huawei.com,DIRECT",
    "DOMAIN-SUFFIX,baidu.com,DIRECT",
    "DOMAIN-SUFFIX,bcebos.com,DIRECT",
    "DOMAIN-SUFFIX,baidubce.com,DIRECT",
    "DOMAIN-SUFFIX,bilibili.com,DIRECT",
    "DOMAIN-SUFFIX,bilivideo.com,DIRECT",
    "DOMAIN-SUFFIX,hdslb.com,DIRECT",
    "DOMAIN-SUFFIX,xiaohongshu.com,DIRECT",
    "DOMAIN-SUFFIX,xhscdn.com,DIRECT",
    "DOMAIN-SUFFIX,gitee.com,DIRECT",
    "DOMAIN-SUFFIX,deepseek.com,DIRECT",
    "DOMAIN-SUFFIX,moonshot.cn,DIRECT",

    // Mihomo 内置全量国内与私有域名库兜底直连（约 11 万条 CN 域名）
    "GEOSITE,private,DIRECT",
    "GEOSITE,cn,DIRECT"
  ];

  // 优先匹配 Claude 官方域名、验分域名与独立进程（绝无 DIRECT 后门，断链即熔断）
  var claudeDomains = ["anthropic.com", "claude.ai", "claude.com", "claudeusercontent.com", "clau.de"];
  var protectedRules = claudeDomains.map(function (d) {
    return "DOMAIN-SUFFIX," + d + "," + CLAUDE_GROUP;
  });
  protectedRules.push(
    "DOMAIN-SUFFIX,ipinfo.io," + CLAUDE_GROUP,
    "DOMAIN-SUFFIX,ip.net.coffee," + CLAUDE_GROUP,
    "IP-CIDR,127.0.0.0/8,DIRECT,no-resolve",
    "IP-CIDR6,::1/128,DIRECT,no-resolve"
  );
  ["Claude.exe", "claude-code.exe", "ClaudeCode.exe"].forEach(function (n) {
    protectedRules.push("PROCESS-NAME," + n + "," + CLAUDE_GROUP);
  });

  var topRules = privateDohDirectRules.concat(
    vpnAndLanDirectRules,
    antigravityDomainRules,
    domesticDirectRules,
    antigravityProcessRules,
    dailyForeignRules
  );
  config.rules = protectedRules.concat(
    topRules,
    rewrittenOldRules.filter(function (line) {
      return !/^MATCH,/i.test(line);
    }),
    ["MATCH," + DAILY_GROUP]
  );

  // 8. 全链路防 DNS 泄露 + 纯 443 国内 DoH（防污染 & 绕开 OpenVPN 53 端口拦截）+ 强制关闭 IPv6
  config["ipv6"] = false;
  config["unified-delay"] = true;

  if (!config.dns || typeof config.dns !== "object") {
    config.dns = { enable: true, "enhanced-mode": "fake-ip" };
  }
  var domesticDoh = [
    "https://223.5.5.5/dns-query",
    "https://223.6.6.6/dns-query"
  ];
  config.dns["enable"] = true;
  config.dns["ipv6"] = false;
  config.dns["respect-rules"] = true;
  config.dns["prefer-h3"] = false;
  config.dns["default-nameserver"] = ["223.5.5.5", "119.29.29.29"];
  config.dns["direct-nameserver"] = domesticDoh.slice();
  config.dns["nameserver"] = [
    "https://1.1.1.1/dns-query#" + DAILY_GROUP,
    "https://8.8.8.8/dns-query#" + DAILY_GROUP
  ];
  config.dns["fallback"] = [];

  if (!Array.isArray(config.dns["fake-ip-filter"])) {
    config.dns["fake-ip-filter"] = ["*.lan", "*.local", "localhost.ptlogin2.qq.com"];
  }
  ["geosite:private", "+.lan", "+.local", "+.internal", "+.corp"].forEach(function (item) {
    if (config.dns["fake-ip-filter"].indexOf(item) === -1) {
      config.dns["fake-ip-filter"].push(item);
    }
  });
  if (
    !config.dns["proxy-server-nameserver-policy"] ||
    typeof config.dns["proxy-server-nameserver-policy"] !== "object"
  ) {
    config.dns["proxy-server-nameserver-policy"] = {};
  }

  // 自动继承原订阅自带的私有 nameserver-policy，并强制追加 #DIRECT 打破死锁
  if (
    config.dns["nameserver-policy"] &&
    typeof config.dns["nameserver-policy"] === "object"
  ) {
    var policyKeys = Object.keys(config.dns["nameserver-policy"]);
    for (var pk = 0; pk < policyKeys.length; pk++) {
      var domainKey = policyKeys[pk];
      var dnsList = config.dns["nameserver-policy"][domainKey];
      var normalizedList = Array.isArray(dnsList)
        ? dnsList.map(function (u) {
            var s = String(u);
            if (/^(?:https?|tls|quic):\/\//i.test(s) && s.indexOf("#DIRECT") === -1) {
              var hashIdx = s.indexOf("#");
              if (hashIdx === -1) {
                s = s + "#DIRECT";
              } else {
                s = s.slice(0, hashIdx + 1) + "DIRECT&" + s.slice(hashIdx + 1);
              }
            }
            return s;
          })
        : dnsList;
      config.dns["nameserver-policy"][domainKey] = normalizedList;
      config.dns["proxy-server-nameserver-policy"][domainKey] = normalizedList;

      if (Array.isArray(dnsList)) {
        for (var dl = 0; dl < dnsList.length; dl++) {
          var m = String(dnsList[dl]).match(/^(?:https?|tls|quic):\/\/([^/:?#]+)/i);
          if (m && m[1] && config.dns["fake-ip-filter"].indexOf(m[1]) === -1) {
            config.dns["fake-ip-filter"].push(m[1]);
          }
        }
      }
    }
  }

  // 为所有独享住宅 ISP 入口域名配置免 Fake-IP 与纯 443 DoH 稳定解析策略
  for (var hIdx = 0; hIdx < residentialHosts.length; hIdx++) {
    var rh = residentialHosts[hIdx];
    if (config.dns["fake-ip-filter"].indexOf(rh) === -1) {
      config.dns["fake-ip-filter"].push(rh);
    }
    config.dns["proxy-server-nameserver-policy"][rh] = domesticDoh.slice();
  }

  config.dns["proxy-server-nameserver"] = domesticDoh.slice();

  // 国内域名强制走纯 443 国内 DoH；反重力/Google 域名走反重力专线加密 DNS；Claude 域名走住宅专线加密 DNS
  config.dns["nameserver-policy"] = config.dns["nameserver-policy"] || {};
  config.dns["nameserver-policy"]["geosite:cn,private"] = domesticDoh.slice();
  ["antigravity.google", "gemini.google", "google.com", "googleapis.com", "gstatic.com", "googleusercontent.com", "deepmind.com", "deepmind.google", "labs.google"].forEach(function (d) {
    config.dns["nameserver-policy"][d] = [
      "https://8.8.8.8/dns-query#" + AG_GROUP,
      "https://1.1.1.1/dns-query#" + AG_GROUP
    ];
    config.dns["nameserver-policy"]["+." + d] = [
      "https://8.8.8.8/dns-query#" + AG_GROUP,
      "https://1.1.1.1/dns-query#" + AG_GROUP
    ];
  });
  claudeDomains.forEach(function (d) {
    config.dns["nameserver-policy"][d] = ["https://1.1.1.1/dns-query#" + CLAUDE_GROUP];
    config.dns["nameserver-policy"]["+." + d] = ["https://1.1.1.1/dns-query#" + CLAUDE_GROUP];
  });

  config["find-process-mode"] = "strict";
  // 对 TLS/QUIC 请求启用域名嗅探，便于按域名精确分流；不覆盖真实目标地址
  config.sniffer = Object.assign({}, config.sniffer || {}, {
    enable: true,
    "force-dns-mapping": true,
    "parse-pure-ip": true,
    "override-destination": false,
    sniff: {
      TLS: { ports: [443, 8443] },
      QUIC: { ports: [443, 8443] }
    }
  });

  // 不覆写 config.tun（将虚拟网卡开关交由 Clash Verge Rev 界面管理，防止与公司 OpenVPN 路由冲突）
  if (config["interface-name"]) {
    delete config["interface-name"];
  }

  return config;
}
