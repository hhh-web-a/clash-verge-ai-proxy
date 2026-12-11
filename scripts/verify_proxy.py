#!/usr/bin/env python3
"""
Clash Verge Rev + 独享静态住宅 IP 一键只读验收脚本（零外部依赖，兼容 macOS / Windows）
绝不修改系统网络或重启代理客户端，仅检测：
  1) 是否存在多代理软件或公司 OpenVPN 虚拟网卡冲突；
  2) macOS Wi-Fi 是否残留 198.18.0.1 Fake-IP DNS；
  3) Clash Verge Rev 实时模式 (必须为 rule)、TUN 状态与 3 分组结构；
  4) 四通道实测：国内直连（抖音 / 阿里云 / 腾讯云）/ 反重力专线（美/新 IP）/ 日常高速（GitHub）/ Claude 专属住宅通道；
  5) 核验 Claude 出口 IP 的纯净度标识（hosting / proxy 必须为 false）。
"""

import argparse
import http.client
import json
import os
import platform
import socket
import subprocess
import sys
from pathlib import Path


def run_cmd(cmd: list[str], timeout: int = 8) -> tuple[int, str]:
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.returncode, (r.stdout + r.stderr).strip()
    except Exception as e:
        return -1, str(e)


def check_conflicts() -> None:
    print("=== [1/4] 检查后台多代理冲突、OpenVPN 共存与 DNS 残留 ===")
    system = platform.system()
    if system == "Darwin":
        _, out = run_cmd(["ps", "aux"])
        hits = []
        for line in out.splitlines():
            low = line.lower()
            if any(k in low for k in ("flclash", "voguesly", "dove-core", "clashx", "mihomo", "clash-verge")) and "grep" not in low:
                hits.append(line.split(None, 10)[-1][:95])
        if hits:
            print("  当前代理相关进程:")
            for h in hits:
                print(f"    - {h}")
            other = [h for h in hits if not any(ok in h.lower() for ok in ("clash-verge", "verge-mihomo"))]
            if other:
                print("  [警告] 检测到除 Clash Verge 外的其他代理进程，强烈建议彻底退出以防抢占虚拟网卡！")
            else:
                print("  [通过] 仅 Clash Verge Rev 运行，无代理冲突。")

        _, dns_out = run_cmd(["networksetup", "-getdnsservers", "Wi-Fi"])
        print(f"  Wi-Fi 手动 DNS: {dns_out.replace(chr(10), ', ')}")
        if "198.18." in dns_out:
            print("  [警告] 检测到残留 Fake-IP DNS (198.18.x.x)，请在系统设置 Wi-Fi DNS 中删除，否则会造成 5s/8s 超时！")
        else:
            print("  [通过] Wi-Fi DNS 正常无 Fake-IP 残留。")
    elif system == "Windows":
        _, out = run_cmd(["tasklist", "/FO", "CSV", "/NH"])
        low = out.lower()
        others = [
            p for p in ("flclash.exe", "v2rayn.exe", "clash for windows.exe", "clash-nyanpasu.exe", "dove.exe", "dove-core.exe")
            if p in low
        ]
        if others:
            print(f"  [警告] 检测到其他代理客户端正在运行: {', '.join(others)}，建议关闭以防端口或网卡冲突。")
        else:
            print("  [通过] 未检测到其他 Clash/V2Ray 代理客户端冲突。")
        if any(k in low for k in ("openvpnconnect.exe", "ovpnconnector.exe", "openvpn.exe")):
            print("  [提示] 检测到 OpenVPN 正在运行：请保持 Clash 仅开启「系统代理」、关闭「虚拟网卡模式」，防止底层路由打架。")
    else:
        print(f"  当前系统为 {system}，请手动确认未同时开启其他代理/VPN 软件。")


def query_clash_api(port: int) -> None:
    print("\n=== [2/4] 检查 Clash Verge 实时模式与分组 ===")
    if platform.system() == "Darwin":
        uid = os.getuid()
        sock_path = f"/var/run/clash-verge-service/users/{uid}/verge-mihomo.sock"
        cfg_path = f"/Library/Application Support/clash-verge-service/users/{uid}/runtime/config.yaml"
        secret = ""
        if os.path.isfile(cfg_path):
            for line in Path(cfg_path).read_text(errors="ignore").splitlines():
                if line.startswith("secret:"):
                    secret = line.split(":", 1)[1].strip().strip("'\"")
                    break
        if os.path.exists(sock_path):
            class UnixConn(http.client.HTTPConnection):
                def __init__(self, path):
                    super().__init__("localhost", timeout=3)
                    self.path = path
                def connect(self):
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    s.settimeout(3)
                    s.connect(self.path)
                    self.sock = s

            def get_json(p: str):
                c = UnixConn(sock_path)
                hdr = {"Authorization": f"Bearer {secret}"} if secret else {}
                c.request("GET", p, headers=hdr)
                data = json.loads(c.getresponse().read().decode())
                c.close()
                return data

            try:
                cfg = get_json("/configs")
                mode = str(cfg.get("mode", "")).lower()
                tun_on = cfg.get("tun", {}).get("enable", False)
                print(f"  运行模式: {mode} | TUN 虚拟网卡: {tun_on} | 混合端口: {cfg.get('mixed-port')}")
                if mode != "rule":
                    print("  [危险] 当前不是 rule（规则）模式！请立即切回「规则」模式，否则 Claude 会泄露走普通机场节点！")
                else:
                    print("  [通过] 已锁定 rule 规则模式。")
                ps = get_json("/proxies").get("proxies", {})
                for k, v in ps.items():
                    if v.get("type") in ("Selector", "URLTest", "Fallback") and k != "GLOBAL":
                        print(f"  分组 [{k}] ({v.get('type')}): 当前选中 = {v.get('now')}")
                return
            except Exception as e:
                print(f"  [提示] 无法读取控制套接字 ({e})，跳过内部状态读取。")
    print(f"  请确认本地代理端口 127.0.0.1:{port} 归属 Clash Verge Rev，且处于「规则」模式（如同时使用 OpenVPN，建议仅开「系统代理」）。")


def curl_probe(proxy_url: str, url: str, label: str, read_body: bool = False) -> str:
    cmd = ["curl", "-x", proxy_url, "-sS", "-m", "12"]
    if read_body:
        cmd += ["-w", "\n__META__HTTP:%{http_code} 总耗时:%{time_total}s", url]
    else:
        cmd += ["-o", "/dev/null", "-w", "HTTP:%{http_code} 建连:%{time_appconnect}s 总耗时:%{time_total}s", url]
    code, out = run_cmd(cmd, timeout=15)
    if code != 0 and not read_body:
        print(f"  [{label}] 失败: {out}")
        return ""
    if read_body:
        parts = out.split("\n__META__")
        body = parts[0].strip()
        meta = parts[1].strip() if len(parts) > 1 else ""
        print(f"  [{label}] {meta}")
        return body
    print(f"  [{label}] {out}")
    return ""


def check_links(port: int) -> None:
    proxy_url = f"http://127.0.0.1:{port}"
    print(f"\n=== [3/4] 实测分流速度与连通性 (经 {proxy_url}) ===")
    curl_probe(proxy_url, "https://www.douyin.com", "国内直连 (抖音)")
    curl_probe(proxy_url, "https://www.aliyun.com", "国内直连 (阿里云)")
    curl_probe(proxy_url, "https://cloud.tencent.com", "国内直连 (腾讯云)")
    curl_probe(proxy_url, "https://daily-cloudcode-pa.googleapis.com", "反重力专线 (CloudCode)")
    curl_probe(proxy_url, "https://gemini.google.com/app", "反重力专线 (Gemini)")
    curl_probe(proxy_url, "https://api.github.com/zen", "日常高速 (GitHub)")
    curl_probe(proxy_url, "https://claude.ai", "Claude 专属住宅通道")

    ip_json = curl_probe(proxy_url, "https://ipinfo.io/json", "Claude 出口 IP (ipinfo.io)", read_body=True)
    if not ip_json:
        print("  [失败] 无法通过 Claude 专属通道获取出口 IP（请检查当前订阅节点是否放行了住宅代理端口）")
        return

    try:
        info = json.loads(ip_json)
        ip = info.get("ip", "")
        print(f"  --> 实际出口 IP: {ip} | 地区: {info.get('city')}, {info.get('region')}, {info.get('country')} | ASN: {info.get('org')}")
    except Exception:
        print(f"  --> 返回内容: {ip_json[:200]}")
        return

    print("\n=== [4/4] 核验 Claude 出口 IP 纯净度与机房/代理风控标识 ===")
    if ip:
        rep = curl_probe(proxy_url, f"http://ip-api.com/json/{ip}?fields=country,regionName,city,isp,org,as,hosting,proxy,mobile", "ip-api 纯净度核验", read_body=True)
        try:
            d = json.loads(rep)
            hosting = d.get("hosting")
            is_proxy = d.get("proxy")
            print(f"  --> ISP: {d.get('isp')} | Org: {d.get('org')} | hosting={hosting} | proxy={is_proxy}")
            if hosting is False and is_proxy is False:
                print("  [满分通过] 纯净非机房、非代理标记，适合长期稳定使用 Claude！")
            else:
                print("  [注意] 该 IP 带有 hosting 或 proxy 风险标记，建议联系代理商更换纯家宽双 ISP 网段！")
        except Exception:
            pass


def main():
    parser = argparse.ArgumentParser(description="Clash Verge Rev + 独享住宅 IP 一键验收体检")
    parser.add_argument("--port", type=int, default=7897, help="Clash Verge Rev 本地混合端口，默认 7897")
    args = parser.parse_args()

    check_conflicts()
    query_clash_api(args.port)
    check_links(args.port)


if __name__ == "__main__":
    main()
