"""去重状态：记录「哪个交易日的报告已经发过了」。

为什么要这个
------------
GitHub Actions 的 schedule 完全不准时：可能晚几小时，也可能整个丢掉。
所以不能靠「运行时刻」来猜该发哪天，只能看数据源里最新的一根 K 线是哪天，
再靠这里的记录保证同一个交易日只发一次 —— 这样无论跑几次、几点跑都安全。

状态存在 state.json，由 workflow 提交回仓库。失败时静默降级（当成没发过），
宁可重复一次，也不要漏发。
"""

from __future__ import annotations

import json
from pathlib import Path

STATE_FILE = "state.json"
MAX_KEEP = 30  # 只留最近 30 个交易日，别让文件无限长


def load_state(path: Path) -> dict:
    if not path.is_file():
        return {"sent": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {"sent": []}
    if not isinstance(data, dict):
        return {"sent": []}
    sent = data.get("sent")
    if not isinstance(sent, list):
        sent = []
    return {"sent": [str(x) for x in sent]}


def already_sent(path: Path, trade_date: str) -> bool:
    return trade_date in load_state(path).get("sent", [])


def mark_sent(path: Path, trade_date: str, extra: dict | None = None) -> None:
    state = load_state(path)
    sent = [d for d in state["sent"] if d != trade_date]
    sent.append(trade_date)
    sent = sorted(set(sent))[-MAX_KEEP:]
    payload = {"sent": sent}
    if extra:
        payload["last"] = extra
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
