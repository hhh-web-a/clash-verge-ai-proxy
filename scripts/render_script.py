#!/usr/bin/env python3
"""
根据用户提供的独享静态住宅 ISP 信息，渲染并安装 Clash Verge Rev 全局扩展脚本 (Script.js) 与 Merge.yaml，
并自动调用本地 verge-mihomo -t 执行内核级合法性校验。

用法示例：
  python3 render_script.py \
    --proxy "住宅IP-1|http|isp.example.com|10001|your_user|your_pass" \
    --proxy "住宅IP-2|http|isp.example.com|10002|your_user|your_pass"

或直接传入常见的 host:port:user:pass 简写格式：
  python3 render_script.py \
    --raw "isp.example.com:10001:your_user:your_pass" \
    --tls \
    --direct-domain "company.cn" \
    --direct-cidr "203.0.113.10/32"
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def detect_clash_verge_dir() -> Path:
    system = platform.system()
    if system == "Darwin":
        return Path.home() / "Library" / "Application Support" / "io.github.clash-verge-rev.clash-verge-rev"
    if system == "Windows":
        appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(appdata) / "io.github.clash-verge-rev.clash-verge-rev"
    return Path.home() / ".local" / "share" / "io.github.clash-verge-rev.clash-verge-rev"


def detect_mihomo_bin() -> str | None:
    system = platform.system()
    candidates = []
    if system == "Darwin":
        candidates = [
            "/Applications/Clash Verge.app/Contents/MacOS/verge-mihomo",
            "/Library/Application Support/clash-verge-service/cores/verge-mihomo",
        ]
    elif system == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates = [
            str(Path(prog) / "Clash Verge" / "verge-mihomo.exe"),
            str(Path(local_app) / "Clash Verge" / "verge-mihomo.exe"),
        ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return shutil.which("verge-mihomo") or shutil.which("mihomo")


def detect_geodata_dir(cv_dir: Path) -> Path:
    """优先使用包含 geosite.dat 的目录用于 verge-mihomo -t 校验。"""
    candidates = [cv_dir]
    system = platform.system()
    if system == "Windows":
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        local_app = os.environ.get("LOCALAPPDATA", "")
        candidates += [
            Path(prog) / "Clash Verge" / "resources",
            Path(local_app) / "Clash Verge" / "resources",
        ]
    elif system == "Darwin":
        candidates += [
            Path("/Applications/Clash Verge.app/Contents/Resources/resources"),
        ]
    for d in candidates:
        try:
            if (d / "geosite.dat").is_file():
                return d
        except OSError:
            continue
    return cv_dir


def parse_proxies(args) -> list[dict]:
    proxies = []
    idx = 1

    for entry in args.proxy or []:
        parts = entry.split("|")
        if len(parts) != 6:
            raise ValueError(f"--proxy 参数格式应为 名称|协议|域名|端口|用户名|密码，收到: {entry}")
        name, ptype, server, port, user, pwd = [p.strip() for p in parts]
        ptype = ptype.lower()
        if ptype not in ("http", "socks5"):
            raise ValueError(f"不支持的住宅代理协议 {ptype}，请使用 http 或 socks5")
        item = {
            "name": name,
            "type": ptype,
            "server": server,
            "port": int(port),
            "username": user,
            "password": pwd,
        }
        if args.tls:
            item["tls"] = True
            item["skip-cert-verify"] = False
        proxies.append(item)
        idx += 1

    for raw in args.raw or []:
        parts = raw.strip().split(":")
        if len(parts) < 4:
            raise ValueError(f"--raw 参数格式应为 host:port:user:pass，收到: {raw}")
        server = parts[0].strip()
        port = int(parts[1].strip())
        user = parts[2].strip()
        pwd = ":".join(parts[3:]).strip()
        item = {
            "name": f"{args.prefix}-{idx}",
            "type": args.raw_type.lower(),
            "server": server,
            "port": port,
            "username": user,
            "password": pwd,
        }
        if args.tls:
            item["tls"] = True
            item["skip-cert-verify"] = False
        proxies.append(item)
        idx += 1

    if not proxies:
        raise ValueError("请至少提供一个独享静态住宅 IP（使用 --proxy 或 --raw）")
    return proxies


def build_extra_direct_rules(args) -> list[str]:
    rules = []
    for d in args.direct_domain or []:
        d = d.strip().lstrip(".")
        if d:
            rules.append(f"DOMAIN-SUFFIX,{d},DIRECT")
    for c in args.direct_cidr or []:
        c = c.strip()
        if c:
            if "/" not in c:
                c = f"{c}/32"
            rules.append(f"IP-CIDR,{c},DIRECT,no-resolve")
    return rules


def build_ag_nodes(args) -> list[str]:
    nodes: list[str] = []
    if args.ag_nodes_file:
        raw_text = Path(args.ag_nodes_file).read_text(encoding="utf-8").strip()
        if raw_text:
            try:
                parsed = json.loads(raw_text)
                if isinstance(parsed, list):
                    for item in parsed:
                        name = str(item).strip()
                        if name and name not in nodes:
                            nodes.append(name)
            except json.JSONDecodeError:
                for line in raw_text.splitlines():
                    name = line.strip()
                    if name and not name.startswith("#") and name not in nodes:
                        nodes.append(name)
    for n in args.ag_node or []:
        name = n.strip()
        if name and name not in nodes:
            nodes.append(name)
    return nodes


def dry_run_validate(script_path: Path, cv_dir: Path) -> None:
    node_bin = shutil.which("node") or str(Path.home() / ".local" / "node" / "bin" / "node")
    if not os.path.isfile(node_bin):
        node_bin = shutil.which("node")

    if node_bin:
        chk = subprocess.run([node_bin, "--check", str(script_path)], capture_output=True, text=True)
        if chk.returncode != 0:
            raise RuntimeError(f"Script.js 语法校验失败:\n{chk.stderr}")
        print("[OK] Node.js 语法检查通过")

    mihomo_bin = detect_mihomo_bin()
    if node_bin and mihomo_bin:
        js_harness = r"""
const fs = require("fs");
const code = fs.readFileSync(process.argv[1], "utf8");
const main = new Function(code + "\nreturn main;")();
const mock = {
  proxies: [
    { name: "测试高速节点-HK", type: "ss", server: "1.2.3.4", port: 443, cipher: "aes-128-gcm", password: "demo" },
    { name: "新加坡-固定IP-1🇸🇬", type: "ss", server: "5.6.7.8", port: 443, cipher: "aes-128-gcm", password: "demo" },
    { name: "美国-稳定-1🇺🇸", type: "ss", server: "9.10.11.12", port: 443, cipher: "aes-128-gcm", password: "demo" }
  ],
  "proxy-groups": [
    { name: "Proxy", type: "select", proxies: ["测试高速节点-HK", "新加坡-固定IP-1🇸🇬", "美国-稳定-1🇺🇸"] },
    { name: "Domestic", type: "select", proxies: ["DIRECT"] }
  ],
  rules: [
    "DOMAIN-SUFFIX,qq.com,Domestic",
    "MATCH,Proxy"
  ],
  dns: {
    enable: true,
    "enhanced-mode": "fake-ip",
    "nameserver-policy": {
      "+.example-private.test": ["https://doh.example-private.test:2096/dns-query#skip-cert-verify=true"]
    }
  }
};
const out = main(mock, "DryRun");
fs.writeFileSync(process.argv[2], JSON.stringify(out, null, 2));
console.log("VISIBLE_GROUPS=" + JSON.stringify(out["proxy-groups"].filter(g => !g.hidden).map(g => g.name)));
const agGroup = out["proxy-groups"].find(g => g.name === "🚀 反重力专线");
console.log("AG_MEMBERS=" + JSON.stringify(agGroup ? agGroup.proxies : []));
"""
        geo_dir = detect_geodata_dir(cv_dir)
        with tempfile.TemporaryDirectory(prefix="cv_validate_") as tmpdir:
            out_cfg = Path(tmpdir) / "test.yaml"
            r1 = subprocess.run([node_bin, "-e", js_harness, str(script_path), str(out_cfg)], capture_output=True, text=True)
            if r1.returncode != 0:
                raise RuntimeError(f"Script.js 模拟执行失败:\n{r1.stderr}")
            print("[OK] 脚本模拟执行通过:", r1.stdout.strip())

            r2 = subprocess.run([mihomo_bin, "-d", str(geo_dir), "-t", "-f", str(out_cfg)], capture_output=True, text=True)
            if r2.returncode != 0:
                raise RuntimeError(f"verge-mihomo -t 内核校验失败:\n{r2.stdout}\n{r2.stderr}")
            print("[OK] verge-mihomo -t 真内核配置校验通过 (0 报错)")
    else:
        print("[WARN] 未检测到 node 或 verge-mihomo，已跳过自动内核 dry-run 校验，请在 Clash Verge 中点击刷新验证")


def main():
    parser = argparse.ArgumentParser(description="生成并校验 Clash Verge Rev 全局扩展脚本 Script.js")
    parser.add_argument("--proxy", action="append", help="格式: 名称|协议(http/socks5)|域名|端口|用户名|密码，可重复传入多个")
    parser.add_argument("--raw", action="append", help="简写格式: host:port:user:pass，可重复传入多个")
    parser.add_argument("--raw-type", default="http", choices=["http", "socks5"], help="--raw 默认协议，默认 http")
    parser.add_argument("--prefix", default="独享住宅", help="--raw 自动命名节点前缀，默认 独享住宅")
    parser.add_argument("--tls", action="store_true", help="为住宅代理启用 TLS（适用于支持 HTTPS 入口的住宅服务商，如 Decodo）")
    parser.add_argument("--dialer-proxy", default="🚀 反重力专线", help="住宅代理链式前置组或固定前置节点名，默认 🚀 反重力专线")
    parser.add_argument("--ag-node", action="append", help="指定「🚀 反重力专线」实测精选的真实美/新节点名，可重复传入（不传则自动动态筛选美/新非集群节点）")
    parser.add_argument("--ag-nodes-file", help="从 JSON 数组或按行文本文件读取「🚀 反重力专线」精选节点清单（可由 probe_ag_nodes.py --out 生成）")
    parser.add_argument("--direct-domain", action="append", help="额外追加直连域名后缀（如公司域名），可重复传入")
    parser.add_argument("--direct-cidr", action="append", help="额外追加直连 IP/CIDR（如公司 OpenVPN 服务器 IP），可重复传入")
    parser.add_argument("--output-dir", help="自定义 Clash Verge 配置根目录（默认自动检测本机路径）")
    parser.add_argument("--dry-run", action="store_true", help="仅打印生成结果与校验，不写入本机 Clash Verge 目录")
    args = parser.parse_args()

    proxies = parse_proxies(args)
    ag_nodes = build_ag_nodes(args)
    extra_direct_rules = build_extra_direct_rules(args)
    skill_root = Path(__file__).resolve().parent.parent
    tpl_path = skill_root / "resources" / "Script.template.js"
    tpl_text = tpl_path.read_text(encoding="utf-8")

    markers = {
        "/*__RESIDENTIAL_PROXIES_JSON__*/[]": json.dumps(proxies, ensure_ascii=False, indent=2),
        '/*__DIALER_PROXY_JSON__*/"🚀 反重力专线"': json.dumps(args.dialer_proxy, ensure_ascii=False),
        "/*__AG_NODES_JSON__*/[]": json.dumps(ag_nodes, ensure_ascii=False, indent=2),
        "/*__EXTRA_DIRECT_RULES_JSON__*/[]": json.dumps(extra_direct_rules, ensure_ascii=False, indent=2),
    }
    rendered = tpl_text
    for marker, replacement in markers.items():
        if marker not in rendered:
            raise RuntimeError(f"模板文件缺少占位符 {marker}")
        rendered = rendered.replace(marker, replacement)

    cv_dir = Path(args.output_dir) if args.output_dir else detect_clash_verge_dir()
    profiles_dir = cv_dir / "profiles"

    if args.dry_run:
        with tempfile.TemporaryDirectory(prefix="cv_dry_") as tmpdir:
            tmp_js = Path(tmpdir) / "Script.js"
            tmp_js.write_text(rendered, encoding="utf-8")
            dry_run_validate(tmp_js, cv_dir if cv_dir.exists() else Path(tmpdir))
        print("[DRY-RUN] 完成，未修改本机文件。")
        return

    profiles_dir.mkdir(parents=True, exist_ok=True)
    target_script = profiles_dir / "Script.js"
    if target_script.exists():
        backup = profiles_dir / f"Script.js.bak.{int(time.time())}"
        shutil.copy2(target_script, backup)
        print(f"[BACKUP] 已备份原有脚本 -> {backup}")

    target_script.write_text(rendered, encoding="utf-8")
    if platform.system() != "Windows":
        os.chmod(target_script, 0o600)
    print(f"[OK] 已写入全局扩展脚本 -> {target_script}（共注入 {len(proxies)} 个独享住宅 IP）")

    # 确保 Merge.yaml 保留节点选中状态
    merge_path = profiles_dir / "Merge.yaml"
    if not merge_path.exists() or "store-selected" not in merge_path.read_text(encoding="utf-8", errors="ignore"):
        merge_path.write_text("# Profile Enhancement Merge Template for Clash Verge\n\nprofile:\n  store-selected: true\n", encoding="utf-8")
        print(f"[OK] 已写入全局合并配置 -> {merge_path}")

    dry_run_validate(target_script, cv_dir)
    print("\n下一步：打开 Clash Verge Rev -> 左侧「订阅」-> 点击当前订阅右上角刷新图标，即可切换为精简 3 分组界面（Claude 专线 / 反重力专线 / 日常高速）。")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
