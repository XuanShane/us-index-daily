#!/usr/bin/env python3
"""美股收盘推送 —— 入口。

核心思路
--------
GitHub Actions 的 schedule 不准时（可能晚几小时，也可能整个丢掉），
所以不能靠「运行时刻 = 第二天早上」这个假设。改为：

    数据源里最新一根 K 线是哪天，就报哪天；那天报过就不再报。

配合每天多次触发 + state.json 去重，任何时间点运行都安全。

用法
----
    python main.py                    生产模式：最新交易日未发过才发
    python main.py --test             测试模式：绕过去重，直接拉最新数据，只打印
    python main.py --test --send      测试模式 + 真的发一封
    python main.py --dry-run          生产模式走完整流程，但不发信、不写状态
    python main.py --force            生产模式，忽略去重强制重发

环境变量（或用同目录 .env）
--------------------------
    SMTP_HOST / SMTP_PORT / SMTP_USER / SMTP_PASS / MAIL_TO / MAIL_FROM
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import sys
import traceback
from pathlib import Path

# 允许 `python main.py` 直接运行
sys.path.insert(0, str(Path(__file__).resolve().parent))

from us_index_daily.analyze import analyze  # noqa: E402
from us_index_daily.config import load_mail_config  # noqa: E402
from us_index_daily.lock import exclusive  # noqa: E402
from us_index_daily.mailer import MailError, send  # noqa: E402
from us_index_daily.render import render_html, render_text, subject  # noqa: E402
from us_index_daily.sources import INSTRUMENTS, SourceError, fetch_bars  # noqa: E402
from us_index_daily.state import STATE_FILE, already_sent, mark_sent  # noqa: E402

CN_TZ = dt.timezone(dt.timedelta(hours=8))  # 中国无夏令时，固定 UTC+8
ROOT = Path(__file__).resolve().parent
# 允许用环境变量覆盖状态文件位置（测试用）
STATE_PATH = Path(os.getenv("STATE_PATH") or (ROOT / STATE_FILE))


def log(tag: str, msg: str) -> None:
    print(f"[{tag}] {msg}", flush=True)


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="美股标普500 / 纳指100 收盘推送")
    p.add_argument("--test", action="store_true", help="绕过去重，直接拉最新数据")
    p.add_argument("--send", action="store_true", help="测试模式下也真的发信")
    p.add_argument("--dry-run", action="store_true", help="只渲染不发信、不写状态")
    p.add_argument("--force", action="store_true", help="忽略去重，强制重发")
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

    # ---------- 0. 进程锁 ----------
    # 手机上可能挂了 crontab 和 JobScheduler 两路触发，互为兜底。
    # 万一同时触发，只让一个进程干活，另一个直接退出，避免重复发信。
    if not args.test and not args.dry_run:
        lock_path = STATE_PATH.with_suffix(STATE_PATH.suffix + ".lock")
        with exclusive(lock_path) as got:
            if not got:
                log("SKIP", "另一个实例正在运行，本次退出")
                return 0
            return _run(args, now_cn)
    return _run(args, now_cn)


def _run(args, now_cn: dt.datetime) -> int:
    """真正的主流程（已在锁内）。"""
    # ---------- 1. 抓取（先拿数据，再决定该报哪天） ----------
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

    # 两个指数必须对齐到同一个交易日，否则数据不完整
    dates = {r.date for r in results}
    if len(dates) > 1:
        log("ERROR", f"两个指数的最新交易日不一致：{sorted(dates)}，本次不推送")
        return 1
    trade_date = results[0].date

    # ---------- 2. 去重：这个交易日发过了吗 ----------
    if not args.test and not args.force and not args.dry_run:
        if already_sent(STATE_PATH, trade_date):
            log("SKIP", f"{trade_date} 的报告已经发过，本次不重复推送")
            return 0
        log("INFO", f"{trade_date} 尚未推送，继续")

    # ---------- 3. 渲染 ----------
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

    # ---------- 4. 发信 ----------
    want_send = not args.dry_run and (args.send or not args.test)
    if not want_send:
        if args.dry_run:
            log("INFO", "未发送（--dry-run 只渲染，不发信、不写状态）")
        else:
            log("INFO", "未发送（--test 默认只打印；要真发请加 --send）")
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

    # ---------- 5. 只在真发成功后记账 ----------
    if not args.test and not args.dry_run:
        try:
            mark_sent(
                STATE_PATH,
                trade_date,
                extra={
                    "date": trade_date,
                    "subject": subj,
                    "sent_at": now_cn.strftime("%Y-%m-%d %H:%M:%S"),
                },
            )
            log("INFO", f"已记录状态：{trade_date} 推送完成")
        except OSError as exc:
            log("WARN", f"写状态文件失败（不影响本次发送）：{exc}")

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception:  # noqa: BLE001
        traceback.print_exc()
        sys.exit(1)
