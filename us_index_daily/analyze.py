"""指标计算：日涨跌幅、20 日均线、均线穿越判定。"""

from __future__ import annotations

from dataclasses import dataclass

MA_DAYS = 20


@dataclass
class IndexResult:
    key: str
    label: str
    short: str
    tiny: str             # 邮件主题用的极短名，如「标普」「纳指」
    source: str
    date: str            # 交易日 YYYY-MM-DD
    close: float
    prev_close: float
    change: float        # 涨跌点数
    pct: float           # 涨跌幅（小数，如 -0.0147）
    ma20: float | None   # 当日 20 日均线
    prev_ma20: float | None
    cross: str | None    # "up" / "down" / None
    dist_pct: float | None  # 收盘相对 MA20 的偏离（小数）

    @property
    def above_ma(self) -> bool | None:
        if self.ma20 is None:
            return None
        return self.close > self.ma20


def compute_ma(closes: list[float], end_index: int, days: int = MA_DAYS) -> float | None:
    """取 closes[end_index] 往前 days 根的简单均值。"""
    start = end_index - days + 1
    if start < 0:
        return None
    window = closes[start : end_index + 1]
    return sum(window) / days


def analyze(instrument: dict, source: str, bars: list[tuple[str, float]]) -> IndexResult:
    if len(bars) < 2:
        raise ValueError(f"{instrument['label']} 日线数据不足（{len(bars)} 根）")

    dates = [d for d, _ in bars]
    closes = [c for _, c in bars]
    last = len(closes) - 1

    close = closes[last]
    prev_close = closes[last - 1]
    change = close - prev_close
    pct = change / prev_close if prev_close else 0.0

    ma20 = compute_ma(closes, last)
    prev_ma20 = compute_ma(closes, last - 1)

    cross: str | None = None
    if ma20 is not None and prev_ma20 is not None:
        # 严格穿越：前一日在均线一侧，当日翻到另一侧
        if prev_close <= prev_ma20 and close > ma20:
            cross = "up"
        elif prev_close >= prev_ma20 and close < ma20:
            cross = "down"

    dist_pct = (close / ma20 - 1.0) if ma20 else None

    return IndexResult(
        key=instrument["key"],
        label=instrument["label"],
        short=instrument["short"],
        tiny=instrument["tiny"],
        source=source,
        date=dates[last],
        close=close,
        prev_close=prev_close,
        change=change,
        pct=pct,
        ma20=ma20,
        prev_ma20=prev_ma20,
        cross=cross,
        dist_pct=dist_pct,
    )
