#!/usr/bin/env python3
"""
独立隔离实测脚本：在不影响当前运行的 Clash Verge Rev 主代理会话的前提下，
自动拉起临时只读 verge-mihomo 实例，对订阅内所有美国/新加坡候选节点并发核验：
  1) 真实出口 IP 地理位置是否为 US（美国）或 SG（新加坡），剔除挂羊头卖狗肉的假地区节点；
  2) 连续 3 轮 Google 204 延迟与稳定性，剔除丢包、超时或单轮飙升破秒的高抖动节点；
  3) 实测 https://gemini.google.com/app 连通性（HTTP 200），剔除报错或地区受限节点；
  4) 默认排除 mieru、集群、WARP 等非固定/易波动节点，并可导出优选节点列表供 render_script.py --ag-nodes-file 使用。

用法示例：
  python3 scripts/probe_ag_nodes.py
  python3 scripts/probe_ag_nodes.py --out ag_nodes.json --max-us-ms 900 --max-sg-ms 220
"""

import argparse
import concurrent.futures
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

try:
    import yaml
except ImportError:
    print("[ERROR] 需要 PyYAML 库（请运行 pip install pyyaml）", file=sys.stderr)
    sys.exit(1)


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


def detect_active_subscription(cv_dir: Path) -> Path:
    profiles_yaml = cv_dir / "profiles.yaml"
    if not profiles_yaml.is_file():
        raise FileNotFoundError(f"未找到 {profiles_yaml}，请通过 --sub 手动指定订阅 YAML 文件路径")
    meta = yaml.safe_load(profiles_yaml.read_text(encoding="utf-8")) or {}
    current_uid = meta.get("current")
    for item in meta.get("items") or []:
        if item.get("uid") == current_uid and item.get("file"):
            p = cv_dir / "profiles" / item["file"]
            if p.is_file():
                return p
    raise FileNotFoundError("未在 profiles.yaml 中找到当前活跃订阅文件，请通过 --sub 指定")


def build_probe_config(sub_cfg: dict, tmp_dir: str, base_port: int):
    include_pat = re.compile(r"美国|新加坡|狮城|\bUS\b|\bSG\b|Singapore|United\s*States|🇺🇸|🇸🇬", re.I)
    skip_pat = re.compile(r"剩余|流量|到期|官网|地址|重置|客服|邀请|通知|失联|更新订阅", re.I)

    proxies = []
    for p in sub_cfg.get("proxies") or []:
        name = str(p.get("name", ""))
        if not name or p.get("type") in ("direct", "reject") or skip_pat.search(name):
            continue
        if include_pat.search(name):
            proxies.append(p)

    listeners = []
    port_map = {}
    for idx, p in enumerate(proxies):
        port = base_port + idx
        listeners.append({
            "name": f"probe-{idx}",
            "type": "http",
            "port": port,
            "listen": "127.0.0.1",
            "proxy": p["name"],
        })
        port_map[p["name"]] = (port, p.get("type", ""), p.get("server", ""))

    # 继承订阅的私有 DoH nameserver-policy，并追加 #DIRECT 防死锁
    orig_dns = sub_cfg.get("dns") or {}
    orig_policy = orig_dns.get("nameserver-policy") or {}
    normalized_policy = {}
    for k, v in orig_policy.items():
        if isinstance(v, list):
            normalized_policy[k] = [
                (str(u) + "#DIRECT")
                if (re.match(r"^(?:https?|tls|quic)://", str(u), re.I) and "#DIRECT" not in str(u))
                else str(u)
                for u in v
            ]
        else:
            normalized_policy[k] = v

    probe_cfg = {
        "mode": "direct",
        "ipv6": False,
        "allow-lan": False,
        "log-level": "silent",
        "unified-delay": True,
        "dns": {
            "enable": True,
            "ipv6": False,
            "enhanced-mode": "redir-host",
            "default-nameserver": ["223.5.5.5", "119.29.29.29"],
            "nameserver": ["https://223.5.5.5/dns-query", "https://223.6.6.6/dns-query"],
            "proxy-server-nameserver": ["https://223.5.5.5/dns-query", "https://223.6.6.6/dns-query"],
            "proxy-server-nameserver-policy": normalized_policy,
            "nameserver-policy": normalized_policy,
        },
        "listeners": listeners,
        "proxies": proxies,
        "rules": ["MATCH,DIRECT"],
    }
    cfg_path = os.path.join(tmp_dir, "probe.yaml")
    with open(cfg_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(probe_cfg, f, allow_unicode=True, sort_keys=False)
    return cfg_path, port_map


def http_get_via_proxy(port: int, url: str, timeout: int = 8):
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({"http": f"http://127.0.0.1:{port}", "https": f"http://127.0.0.1:{port}"})
    )
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    t0 = time.perf_counter()
    with opener.open(req, timeout=timeout) as resp:
        body = resp.read(4096)
        ms = int((time.perf_counter() - t0) * 1000)
        return resp.status, ms, body.decode("utf-8", errors="ignore")


def probe_one(item):
    name, (port, ptype, _server) = item
    res = {
        "name": name,
        "type": ptype,
        "ip": "",
        "country": "",
        "city": "",
        "org": "",
        "google_ok": 0,
        "google_ms": [],
        "gemini_status": None,
        "error": "",
    }
    try:
        st, _ms, body = http_get_via_proxy(port, "https://ipinfo.io/json", timeout=8)
        if st == 200:
            info = json.loads(body)
            res["ip"] = info.get("ip", "")
            res["country"] = info.get("country", "")
            res["city"] = info.get("city", "")
            res["org"] = info.get("org", "")
    except Exception as e:
        res["error"] = f"ipinfo:{type(e).__name__}"

    if not res["country"]:
        try:
            st, _ms, body = http_get_via_proxy(
                port, "http://ip-api.com/json/?fields=status,countryCode,city,isp,org,query", timeout=7
            )
            if st == 200:
                info = json.loads(body)
                if info.get("status") == "success":
                    res["ip"] = info.get("query", "")
                    res["country"] = info.get("countryCode", "")
                    res["city"] = info.get("city", "")
                    res["org"] = info.get("org") or info.get("isp") or ""
                    res["error"] = ""
        except Exception as e:
            if not res["error"]:
                res["error"] = f"ipapi:{type(e).__name__}"

    for _ in range(3):
        try:
            st, ms, _ = http_get_via_proxy(port, "https://www.gstatic.com/generate_204", timeout=6)
            if st in (200, 204):
                res["google_ok"] += 1
                res["google_ms"].append(ms)
        except Exception:
            pass
        time.sleep(0.2)

    if res["google_ok"] > 0:
        try:
            st, _ms, _ = http_get_via_proxy(port, "https://gemini.google.com/app", timeout=8)
            res["gemini_status"] = st
        except Exception as e:
            res["gemini_status"] = f"ERR:{type(e).__name__}"

    return res


def is_selected(r: dict, max_sg_ms: int, max_us_ms: int, exclude_pat: re.Pattern) -> tuple[bool, str]:
    if exclude_pat.search(r["name"]):
        return False, "排除波动/非固定类型"
    if r["country"] not in ("SG", "US"):
        return False, f"实际地区={r['country'] or '未知'}"
    if r["google_ok"] < 3:
        return False, f"Google成功率={r['google_ok']}/3"
    if r["gemini_status"] != 200:
        return False, f"Gemini={r['gemini_status']}"
    avg_ms = sum(r["google_ms"]) / len(r["google_ms"])
    peak_ms = max(r["google_ms"])
    if r["country"] == "SG" and (avg_ms > max_sg_ms or peak_ms > max_sg_ms + 120):
        return False, f"SG延迟偏高(均{int(avg_ms)}/峰{peak_ms}ms)"
    if r["country"] == "US" and (avg_ms > max_us_ms or peak_ms > 900):
        return False, f"US抖动偏大(均{int(avg_ms)}/峰{peak_ms}ms)"
    return True, "入选"


def main():
    parser = argparse.ArgumentParser(description="独立隔离实测订阅内美国/新加坡节点的真实 IP 归属与稳定性")
    parser.add_argument("--sub", help="指定 Clash 订阅 YAML 路径（默认自动读取 Clash Verge 当前活跃订阅）")
    parser.add_argument("--base-port", type=int, default=28100, help="临时隔离监听起始端口，默认 28100")
    parser.add_argument("--max-sg-ms", type=int, default=210, help="新加坡节点平均延迟上限(ms)，默认 210")
    parser.add_argument("--max-us-ms", type=int, default=700, help="美国节点平均延迟上限(ms)，默认 700")
    parser.add_argument("--exclude-regex", default=r"mieru|集群|warp|家宽测试", help="排除节点名正则，默认 mieru|集群|warp|家宽测试")
    parser.add_argument("--out", help="将筛选通过的节点名列表保存为 JSON 文件，供 render_script.py --ag-nodes-file 使用")
    args = parser.parse_args()

    mihomo_bin = detect_mihomo_bin()
    if not mihomo_bin:
        raise RuntimeError("未找到 verge-mihomo / mihomo 可执行文件，请先安装 Clash Verge Rev")

    cv_dir = detect_clash_verge_dir()
    sub_path = Path(args.sub) if args.sub else detect_active_subscription(cv_dir)
    print(f"[INFO] 正在分析订阅: {sub_path}")
    sub_cfg = yaml.safe_load(sub_path.read_text(encoding="utf-8")) or {}

    tmp_dir = tempfile.mkdtemp(prefix="mihomo_ag_probe_")
    proc = None
    try:
        cfg_path, port_map = build_probe_config(sub_cfg, tmp_dir, args.base_port)
        if not port_map:
            print("[WARN] 订阅中未找到匹配美国/新加坡的候选节点")
            return
        print(f"[INFO] 共匹配 {len(port_map)} 颗美/新候选节点，正在独立进程并发实测（不影响当前会话）...")
        proc = subprocess.Popen(
            [mihomo_bin, "-d", tmp_dir, "-f", cfg_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(2.5)

        results = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as ex:
            for r in ex.map(probe_one, port_map.items()):
                results.append(r)

        results.sort(
            key=lambda x: (
                0 if x["country"] in ("SG", "US") else 1,
                -x["google_ok"],
                (sum(x["google_ms"]) / len(x["google_ms"])) if x["google_ms"] else 99999,
            )
        )

        exclude_pat = re.compile(args.exclude_regex, re.I)
        selected = []
        print(f"\n{'状态':<6} {'节点名':<26} {'地区':<4} {'Google':<6} {'3轮延迟(ms)':<22} {'Gemini':<8} {'说明'}")
        print("-" * 115)
        for r in results:
            ok, reason = is_selected(r, args.max_sg_ms, args.max_us_ms, exclude_pat)
            if ok:
                selected.append(r["name"])
            ms_str = ",".join(str(m) for m in r["google_ms"]) if r["google_ms"] else "-"
            avg = f" (均{int(sum(r['google_ms'])/len(r['google_ms']))})" if r["google_ms"] else ""
            tag = "[入选]" if ok else "[剔除]"
            detail = f"{r['city']} | {r['org']}" if ok else reason
            print(f"{tag:<6} {r['name']:<26} {r['country'] or 'ERR':<4} {r['google_ok']}/3{'':<3} {(ms_str + avg):<22} {str(r['gemini_status'] or '-'):<8} {detail[:40]}")

        print(f"\n[完成] 精选通过 {len(selected)} / {len(results)} 颗真实稳定美/新节点。")
        if args.out:
            Path(args.out).write_text(json.dumps(selected, ensure_ascii=False, indent=2), encoding="utf-8")
            print(f"[OK] 已导出优选节点清单 -> {args.out}")
    finally:
        if proc:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"[ERROR] {e}", file=sys.stderr)
        sys.exit(1)
