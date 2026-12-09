#!/usr/bin/env python3
"""准点触发器：向 GitHub 发送 repository_dispatch 事件，立刻拉起 daily.yml。

为什么不直接用 GitHub 自己的 schedule
------------------------------------
GitHub 的 schedule 没有服务保证：实测迟到 10 小时 43 分，也整个丢过一天。
它不是「慢」，是**排队**——任务进了队列要等空闲的 runner，高峰期一等就是几小时。
所以准点这件事只能交给外部定时器来做。

用法
----
    # 本机 / 任何服务器上跑
    export GH_TOKEN=github_pat_xxx
    python tools/dispatch.py --repo XuanShane/us-index-daily

    # 只想触发，不想真发信
    python tools/dispatch.py --repo XuanShane/us-index-daily --test

    # cron-job.org 之类的在线定时器直接调 API 也行，见 README
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request

API = "https://api.github.com/repos/{repo}/dispatches"


def main() -> int:
    p = argparse.ArgumentParser(description="触发 GitHub Actions 的 daily-tick 事件")
    p.add_argument("--repo", required=True, help="owner/repo，如 XuanShane/us-index-daily")
    p.add_argument("--token", default=os.getenv("GH_TOKEN", ""), help="PAT，默认读 GH_TOKEN")
    p.add_argument("--test", action="store_true", help="带测试标记（不参与去重、不发信）")
    p.add_argument("--timeout", type=int, default=20)
    args = p.parse_args()

    if not args.token:
        print("缺少 token：设置 GH_TOKEN 环境变量，或用 --token 传入", file=sys.stderr)
        return 2

    body = json.dumps(
        {
            "event_type": "daily-tick",
            "client_payload": {"mode": "test" if args.test else "prod"},
        }
    ).encode()

    req = urllib.request.Request(
        API.format(repo=args.repo),
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {args.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "Content-Type": "application/json",
            "User-Agent": "us-index-daily-dispatch",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=args.timeout) as resp:
            # 成功时 GitHub 返回 204 No Content
            print(f"已触发 {args.repo}（HTTP {resp.status}）")
            return 0
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        print(f"触发失败 HTTP {exc.code}: {detail}", file=sys.stderr)
        if exc.code == 401:
            print("→ token 无效或已过期", file=sys.stderr)
        elif exc.code == 403:
            print("→ token 缺少 Contents: Read and write 权限", file=sys.stderr)
        elif exc.code == 404:
            print("→ 仓库名写错，或 token 无权访问该仓库", file=sys.stderr)
        return 1
    except OSError as exc:
        print(f"网络错误: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
