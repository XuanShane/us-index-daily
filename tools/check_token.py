#!/usr/bin/env python3
"""触发器自检：验证 PAT 能否触发 workflow_dispatch。

为什么要这个
------------
WorkBuddy 云端任务失败有很多种原因（网络不通 / token 无效 / 权限不足），
报错信息往往看不出根因。这个脚本把三件事分开测，一次就知道卡在哪：

    1. 网络：能不能连上 api.github.com
    2. 认证：token 有没有效
    3. 权限：token 能不能触发这个仓库的 workflow

用法
----
    python tools/check_token.py --repo XuanShane/us-index-daily --token ghp_xxx
    # 或
    GH_TOKEN=ghp_xxx python tools/check_token.py --repo XuanShane/us-index-daily

    # 只测网络，不测 token
    python tools/check_token.py --net-only

退出码：0 全部通过 / 1 有失败项
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import time
import urllib.error
import urllib.request

TIMEOUT = 15


def _req(url: str, token: str | None = None, method: str = "GET", body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "us-index-daily-check",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if data:
        headers["Content-Type"] = "application/json"
    return urllib.request.Request(url, data=data, method=method, headers=headers)


def step_network() -> bool:
    """DNS + TCP + HTTPS 三层，把「被墙」和「DNS 污染」区分开。"""
    host = "api.github.com"
    print(f"[1/3] 网络连通性 → {host}")

    try:
        t0 = time.time()
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
        ips = sorted({i[4][0] for i in infos})
        print(f"      DNS 解析成功 ({time.time() - t0:.2f}s): {', '.join(ips[:3])}")
    except socket.gaierror as exc:
        print(f"      ✗ DNS 解析失败：{exc}")
        print("        → 说明域名被污染或没有网络，WorkBuddy 云端任务在这台机器上一定失败")
        return False

    try:
        t0 = time.time()
        with socket.create_connection((host, 443), timeout=TIMEOUT):
            print(f"      TCP 443 连接成功 ({time.time() - t0:.2f}s)")
    except OSError as exc:
        print(f"      ✗ TCP 连接失败：{exc}")
        print("        → 443 端口被阻断，需要代理")
        return False

    try:
        t0 = time.time()
        with urllib.request.urlopen(_req(f"https://{host}/rate_limit"), timeout=TIMEOUT) as r:
            print(f"      HTTPS 请求成功 ({time.time() - t0:.2f}s, HTTP {r.status})")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"      ✗ HTTPS 请求失败：{exc}")
        return False


def step_auth(token: str) -> bool:
    print("[2/3] token 有效性")
    try:
        with urllib.request.urlopen(_req("https://api.github.com/user", token), timeout=TIMEOUT) as r:
            me = json.loads(r.read())
        print(f"      ✓ 有效，身份：{me.get('login')}")
        return True
    except urllib.error.HTTPError as exc:
        print(f"      ✗ HTTP {exc.code}: {exc.read().decode('utf-8', 'replace')[:200]}")
        if exc.code == 401:
            print("        → token 写错了或已过期/被撤销")
        return False
    except Exception as exc:  # noqa: BLE001
        print(f"      ✗ {exc}")
        return False


def step_permission(repo: str, token: str) -> bool:
    print(f"[3/3] 对 {repo} 的 workflow 权限")
    try:
        with urllib.request.urlopen(
            _req(f"https://api.github.com/repos/{repo}", token), timeout=TIMEOUT
        ) as r:
            info = json.loads(r.read())
        print(f"      ✓ 可读仓库（visibility={info.get('visibility')}, "
              f"default_branch={info.get('default_branch')}）")
    except urllib.error.HTTPError as exc:
        print(f"      ✗ HTTP {exc.code}：读不到仓库")
        if exc.code == 404:
            print("        → 仓库名写错，或 token 没勾这个仓库（fine-grained token 必须显式选择仓库）")
        return False

    try:
        url = f"https://api.github.com/repos/{repo}/actions/workflows/daily.yml/dispatches"
        with urllib.request.urlopen(
            _req(url, token, method="POST", body={"ref": "main"}), timeout=TIMEOUT
        ) as r:
            print(f"      ✓ 已触发 workflow（HTTP {r.status}）——去 Actions 页看新运行")
            return True
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        print(f"      ✗ 触发失败 HTTP {exc.code}: {detail}")
        if exc.code == 403:
            print("        → 权限不足：fine-grained token 需要 Contents: Read and write")
        elif exc.code == 404:
            print("        → 找不到 workflow，确认 .github/workflows/daily.yml 在 main 上")
        return False
    except Exception as exc:  # noqa: BLE001
        print(f"      ✗ {exc}")
        return False


def main() -> int:
    p = argparse.ArgumentParser(description="自检 GitHub 触发链路")
    p.add_argument("--repo", help="owner/repo")
    p.add_argument("--token", default=os.getenv("GH_TOKEN", ""))
    p.add_argument("--net-only", action="store_true", help="只测网络")
    args = p.parse_args()

    ok = step_network()
    if args.net_only or not ok:
        return 0 if (args.net_only and ok) else 1

    if not args.token:
        print("[2/3] 跳过：没有提供 token（用 --token 或 GH_TOKEN）")
        return 1
    if not step_auth(args.token):
        return 1
    if not args.repo:
        print("[3/3] 跳过：没有提供 --repo")
        return 1

    return 0 if step_permission(args.repo, args.token) else 1


if __name__ == "__main__":
    sys.exit(main())
