"""行情数据源层。

设计原则
--------
1. 零第三方依赖，只用标准库（urllib），这样 GitHub Actions 上不用 pip install。
2. 每个标的配置一条「源链」，按优先级依次尝试，第一个拿到足够多日线的源胜出。
3. 只取日线收盘价 —— 指数不存在除权，close 比值即为涨跌幅。

经实测（2026-12-05）：
- 腾讯 usINX   = 标普500      ✅
- 腾讯 usNDX   = 纳斯达克100  ✅
- 腾讯 usIXIC  = 纳斯达克综合（不是我们需要的）
- 东财 100.NDX 名字叫「纳斯达克」，但数值等于 IXIC，**不能用**
- 东财 100.SPX  = 标普500      ✅（仅作标普备源）
- Yahoo ^GSPC / ^NDX 国内直连被墙，境外（Actions）可用，作境外备源
"""

from __future__ import annotations

import datetime as dt
import json
import time
import urllib.parse
import urllib.request

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# 每个标的的源链：(源名, 该源下的代码)
INSTRUMENTS = [
    {
        "key": "sp500",
        "label": "标普500",
        "short": "标普500",
        "tiny": "标普",
        "sources": [
            ("tencent", "usINX"),
            ("eastmoney", "100.SPX"),
            ("yahoo", "^GSPC"),
        ],
    },
    {
        "key": "ndx100",
        "label": "纳斯达克100",
        "short": "纳指100",
        "tiny": "纳指",
        "sources": [
            ("tencent", "usNDX"),
            # 东财无真正的 NDX 数据（其 100.NDX 实为 IXIC），故不放入
            ("yahoo", "^NDX"),
        ],
    },
]

MIN_BARS = 25  # 20 日均线 + 前一日对照，至少要这么多根


class SourceError(RuntimeError):
    pass


def _get(url: str, timeout: int = 20, retries: int = 2) -> bytes:
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(
                url,
                headers={
                    "User-Agent": UA,
                    "Accept": "*/*",
                    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
                },
            )
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except Exception as exc:  # noqa: BLE001 - 网络层就是要兜住所有异常再重试
            last_err = exc
            if attempt < retries:
                time.sleep(1.5 * (attempt + 1))
    raise SourceError(f"请求失败 {url}: {last_err}")


def _get_json(url: str, timeout: int = 20) -> dict:
    raw = _get(url, timeout=timeout)
    return json.loads(raw.decode("utf-8", errors="replace"))


def _dedup_sort(bars: list[tuple[str, float]]) -> list[tuple[str, float]]:
    """按日期升序、去重。"""
    seen: dict[str, float] = {}
    for d, c in bars:
        if not d or c is None:
            continue
        seen[str(d)[:10]] = float(c)
    return sorted(seen.items(), key=lambda kv: kv[0])


def tencent(code: str, bars: int = 80) -> list[tuple[str, float]]:
    """腾讯财经美股日K。

    返回数组每行: [日期, 开, 收, 高, 低, 成交量, {}, ...]
    """
    url = (
        "https://web.ifzq.gtimg.cn/appstock/app/usfqkline/get"
        f"?param={code},day,,,{bars},qfq"
    )
    data = _get_json(url)
    node = (data.get("data") or {}).get(code) or {}
    arr = node.get("day") or node.get("qfqday") or []
    out = []
    for row in arr:
        if len(row) < 3:
            continue
        out.append((str(row[0]), float(row[2])))
    return _dedup_sort(out)


def eastmoney(secid: str, lmt: int = 80) -> list[tuple[str, float]]:
    """东方财富日K，fields2=f51(日期),f53(收盘)。"""
    url = (
        "https://push2his.eastmoney.com/api/qt/stock/kline/get"
        f"?secid={secid}&fields1=f1,f2&fields2=f51,f53"
        f"&klt=101&fqt=1&end=20500101&lmt={lmt}"
    )
    data = _get_json(url)
    klines = (data.get("data") or {}).get("klines") or []
    out = []
    for line in klines:
        parts = str(line).split(",")
        if len(parts) < 2:
            continue
        out.append((parts[0], float(parts[1])))
    return _dedup_sort(out)


def yahoo(symbol: str, range_: str = "1y") -> list[tuple[str, float]]:
    """Yahoo Finance chart API（境外可用，国内多半被墙）。"""
    sym = urllib.parse.quote(symbol, safe="")
    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
        f"?range={range_}&interval=1d"
    )
    data = _get_json(url)
    result = (data.get("chart") or {}).get("result") or []
    if not result:
        raise SourceError(f"Yahoo 无数据: {symbol}")
    node = result[0]
    ts = node.get("timestamp") or []
    closes = ((node.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
    out = []
    for t, c in zip(ts, closes):
        if c is None:
            continue
        d = dt.datetime.fromtimestamp(t, dt.timezone.utc).date().isoformat()
        out.append((d, float(c)))
    return _dedup_sort(out)


_FETCHERS = {
    "tencent": tencent,
    "eastmoney": eastmoney,
    "yahoo": yahoo,
}


def fetch_bars(instrument: dict, min_bars: int = MIN_BARS) -> tuple[str, list]:
    """按源链拉取，返回 (源名, bars)。全部失败则抛 SourceError。"""
    errors = []
    for src_name, code in instrument["sources"]:
        try:
            bars = _FETCHERS[src_name](code)
            if len(bars) < min_bars:
                errors.append(f"{src_name}:{code} 仅 {len(bars)} 根日线(<{min_bars})")
                continue
            return src_name, bars
        except Exception as exc:  # noqa: BLE001
            errors.append(f"{src_name}:{code} -> {exc}")
    raise SourceError(
        f"{instrument['label']} 所有数据源均失败:\n  " + "\n  ".join(errors)
    )
