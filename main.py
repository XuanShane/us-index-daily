#!/usr/bin/env python3
"""美股收盘推送 —— 入口。

用法
----
    python main.py                    生产模式：只在「中国日期前一天是美股交易日」时推送
    python main.py --test             测试模式：无视交易日/节假日，直接拉最新数据，只打印不发信
    python main.py --test --send      测试模式 + 真的发一封邮件
    python main.py --dry-run          生产模式走完整流程，但不发信（只看正文）

环境变量（或用同目录 .env）
--------------------------
    SMTP_HOST   如 smtp.qq.com / smtp.163.com / smtp.gmail.com
    SMTP_PORT   465(SSL，默认) 或 587(STARTTLS)
    SMTP_USER   发件邮箱
    SMTP_PASS   授权码（不是登录密码）
    MAIL_TO     收件邮箱，多个用逗号分隔
    MAIL_FROM   可选，默认同 SMTP_USER
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import traceback
from pathlib import Path

# 允许 `python main.py` 直接运行
sys.path.insert(0, str(Path(__file__).resolve().parent))

from us_index_daily.analyze import analyze  # noqa: E402
from us_index_daily.config import load_mail_config  # noqa: E402
from us_index_daily.mailer import MailError, send  # noqa: E402
from us_index_daily.render import render_html, render_text, subject  # noqa: E402
from us_index_daily.sources import INSTRUMENTS, SourceError, fetch_bars  # noqa: E402

CN_TZ = dt.timezone(dt.timedelta(hours=8))  # 中国无夏令时，固定 UTC+8
ROOT = Path(__file__).resolve().parent


def log(tag: str, msg: str) -> None:
    print(f"[{tag}] {msg}", flush=True)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="美股标普500 / 纳指100 收盘推送")
    p.add_argument("--test", action="store_true", help="忽略交易日判断，直接拉最新数据")
    p.add_argument("--send", action="store_true", help="测试模式下也真的发信")
    p.add_argument("--dry-run", action="store_true", help="只渲染不发信")
    p.add_argument("--verbose", "-v", action="store_true", help="打印 MA20 明细")
    p.add_argument("--env-file", default=str(ROOT / ".env"), help=".env 路径")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # Windows 控制台防乱码
        except Exception:  # noqa: BLE001
            pass

    now_cn = dt.datetime.now(CN_TZ)
    mode = "测试" if args.test else "生产"
    log("INFO", f"当前时间 {now_cn.strftime('%Y-%m-%d %H:%M')} (UTC+8) · 模式={mode}")

    # ---------- 1. 判定应关注的交易日 ----------
    expected_date: str | None = None
    if not args.test:
        target = now_cn.date() - dt.timedelta(days=1)
        if target.weekday() >= 5:
            log("SKIP", f"{target}（{'周六' if target.weekday() == 5 else '周日'}）美股休市，本次不推送")
            return 0
        expected_date = target.isoformat()
        log("INFO", f"应关注的交易日：{expected_date}")

    # ---------- 2. 抓取 ----------
    results = []
    for inst in INSTRUMENTS:
        try:
            source, bars = fetch_bars(inst)
        except SourceError as exc:
            log("ERROR", str(exc))
            return 1
        r = analyze(inst, source, bars)
        log("INFO", f"抓取 {inst['label']}: 源={source} 共{len(bars)}根 最新={r.date}")
        results.append(r)

    # ---------- 3. 新鲜度校验 ----------
    if expected_date:
        stale = [r for r in results if r.date != expected_date]
        if stale:
            detail = "；".join(f"{r.label}最新到 {r.date}" for r in stale)
            log("SKIP", f"数据未更新到 {expected_date}（可能为休市日或源延迟）：{detail}")
            return 0

    # ---------- 4. 渲染 ----------
    text_body = render_text(results, now_cn)
    html_body = render_html(results, now_cn)
    subj = subject(results)

    print("\n" + "=" * 58, flush=True)
    print(subj, flush=True)
    print("=" * 58, flush=True)
    print(text_body, flush=True)
    print("=" * 58 + "\n", flush=True)

    if args.verbose:
        for r in results:
            if r.ma20 is None:
                log("DEBUG", f"{r.short}: MA20 数据不足")
                continue
            state = "上方" if (r.dist_pct or 0) > 0 else "下方"
            log(
                "DEBUG",
                f"{r.short}: close={r.close:,.2f} MA20={r.ma20:,.2f} "
                f"prev_ma20={r.prev_ma20:,.2f} 距均线={r.dist_pct * 100:+.2f}% "
                f"位置={state} 穿越={r.cross or '无'}",
            )

    # ---------- 5. 发信 ----------
    want_send = not args.dry_run and (args.send or not args.test)
    if not want_send:
        log("INFO", "未发送（--test 默认只打印；要真发请加 --send，或去掉 --dry-run）")
        return 0

    cfg = load_mail_config(Path(args.env_file))
    if not cfg.ready:
        log("ERROR", "邮件配置缺失：" + ", ".join(cfg.missing()))
        return 1

    try:
        send(cfg, subj, text_body, html_body)
    except MailError as exc:
        log("ERROR", str(exc))
        return 1

    log("OK", f"已发送至 {', '.join(cfg.mail_to)}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
