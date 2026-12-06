"""邮件正文渲染：纯文本 + HTML 双版本。

配色遵循 A 股/中国习惯：涨=红，跌=绿。
"""

from __future__ import annotations

import datetime as dt
from html import escape

from .analyze import IndexResult

SOURCE_NAMES = {
    "tencent": "腾讯财经",
    "eastmoney": "东方财富",
    "yahoo": "Yahoo Finance",
}

_CN_WEEK = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]

CROSS_MARK = {"up": "▲", "down": "▼"}


def weekday_cn(date_str: str) -> str:
    try:
        return _CN_WEEK[dt.date.fromisoformat(date_str).weekday()]
    except ValueError:
        return ""


def fmt_num(x: float) -> str:
    return f"{x:,.2f}"


def fmt_pct(x: float) -> str:
    return f"{x * 100:+.2f}%"


def fmt_change(x: float) -> str:
    return f"{x:+,.2f}"


def _display_width(s: str) -> int:
    """CJK 字符按 2 列计（纯文本邮件对齐用）。"""
    return sum(2 if ord(ch) > 127 else 1 for ch in s)


def _pad(s: str, width: int) -> str:
    return s + " " * max(0, width - _display_width(s))


CROSS_EMOJI = {"up": "📈", "down": "📉"}


def subject(results: list[IndexResult]) -> str:
    """邮件主题：`标普📉 -1.47% 纳指📉 -2.59%`

    仅在当日穿越 20 日均线时于名称后挂 emoji：上穿 📈、下穿 📉、无穿越不加。
    """
    parts = []
    for r in results:
        mark = CROSS_EMOJI.get(r.cross or "", "")
        parts.append(f"{r.tiny}{mark} {fmt_pct(r.pct)}")
    return " ".join(parts)


def _source_note(results: list[IndexResult]) -> str:
    names = []
    for r in results:
        n = SOURCE_NAMES.get(r.source, r.source)
        if n not in names:
            names.append(n)
    return " / ".join(names)


def render_text(results: list[IndexResult], now_cn: dt.datetime) -> str:
    date = results[0].date
    lines = [f"美股收盘 · {date}（{weekday_cn(date)}）", ""]

    for r in results:
        lines.append(
            f"{_pad(r.short, 10)} {fmt_num(r.close):>10s}  {fmt_pct(r.pct)}  "
            f"({fmt_change(r.change)})"
        )

    crossed = [r for r in results if r.cross]
    if crossed:
        lines.append("")
        lines.append("20 日均线信号")
        for r in crossed:
            mark = CROSS_MARK[r.cross]
            word = "上穿" if r.cross == "up" else "下穿"
            side = "上方" if (r.dist_pct or 0) > 0 else "下方"
            lines.append(
                f"  {mark} {r.short} {word} MA20（{fmt_num(r.ma20)}），"
                f"收盘位于均线{side} {abs(r.dist_pct) * 100:.2f}%"
            )

    lines.append("")
    lines.append(
        f"数据源：{_source_note(results)} · 生成于 "
        f"{now_cn.strftime('%Y-%m-%d %H:%M')}（中国时间）"
    )
    return "\n".join(lines)


def render_html(results: list[IndexResult], now_cn: dt.datetime) -> str:
    date = results[0].date

    rows = []
    for r in results:
        up = r.pct >= 0
        color = "#c62828" if up else "#2e7d32"
        arrow = "▲" if up else "▼"
        rows.append(
            f"""
      <tr>
        <td style="padding:10px 12px;border-bottom:1px solid #ececec;font-size:15px;color:#1a1a1a;">
          {escape(r.label)}
        </td>
        <td style="padding:10px 12px;border-bottom:1px solid #ececec;text-align:right;
                   font-size:15px;color:#1a1a1a;font-variant-numeric:tabular-nums;">
          {fmt_num(r.close)}
        </td>
        <td style="padding:10px 12px;border-bottom:1px solid #ececec;text-align:right;
                   font-size:15px;font-weight:600;color:{color};font-variant-numeric:tabular-nums;">
          {arrow} {fmt_pct(r.pct)}
        </td>
        <td style="padding:10px 12px;border-bottom:1px solid #ececec;text-align:right;
                   font-size:13px;color:{color};font-variant-numeric:tabular-nums;">
          {fmt_change(r.change)}
        </td>
      </tr>"""
        )

    signals = ""
    for r in results:
        if not r.cross:
            continue
        up_cross = r.cross == "up"
        accent = "#c62828" if up_cross else "#2e7d32"
        word = "上穿" if up_cross else "下穿"
        side = "上方" if (r.dist_pct or 0) > 0 else "下方"
        signals += f"""
      <div style="margin-top:10px;padding:12px 14px;background:#fafafa;
                  border-left:3px solid {accent};border-radius:3px;">
        <div style="font-size:14px;color:{accent};font-weight:600;">
          {CROSS_MARK[r.cross]} {escape(r.label)} {word} 20 日均线
        </div>
        <div style="margin-top:4px;font-size:13px;color:#555;">
          MA20 = {fmt_num(r.ma20)} · 收盘位于均线{side} {abs(r.dist_pct) * 100:.2f}%
        </div>
      </div>"""

    signal_block = (
        f"""
    <div style="margin-top:22px;">
      <div style="font-size:12px;letter-spacing:1px;color:#999;text-transform:uppercase;">
        均线信号 · 20 日
      </div>{signals}
    </div>"""
        if signals
        else ""
    )

    return f"""<!DOCTYPE html>
<html><body style="margin:0;padding:0;background:#f4f4f4;">
<div style="max-width:560px;margin:0 auto;padding:24px 18px;
            font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC',
                        'Hiragino Sans GB','Microsoft YaHei',sans-serif;">

  <div style="font-size:12px;letter-spacing:1px;color:#999;text-transform:uppercase;">
    美股收盘
  </div>
  <div style="margin-top:6px;font-size:22px;font-weight:600;color:#1a1a1a;">
    {date} <span style="font-size:14px;color:#888;font-weight:400;">{weekday_cn(date)}</span>
  </div>

  <table style="width:100%;margin-top:16px;border-collapse:collapse;background:#fff;
                border-radius:6px;overflow:hidden;">
    <thead>
      <tr style="background:#f8f8f8;">
        <th style="padding:8px 12px;text-align:left;font-size:11px;color:#999;
                   font-weight:500;letter-spacing:.5px;">指数</th>
        <th style="padding:8px 12px;text-align:right;font-size:11px;color:#999;
                   font-weight:500;letter-spacing:.5px;">收盘</th>
        <th style="padding:8px 12px;text-align:right;font-size:11px;color:#999;
                   font-weight:500;letter-spacing:.5px;">涨跌幅</th>
        <th style="padding:8px 12px;text-align:right;font-size:11px;color:#999;
                   font-weight:500;letter-spacing:.5px;">涨跌点</th>
      </tr>
    </thead>
    <tbody>{"".join(rows)}
    </tbody>
  </table>
{signal_block}

  <div style="margin-top:22px;padding-top:12px;border-top:1px solid #e5e5e5;
              font-size:11px;color:#aaa;line-height:1.7;">
    数据源：{escape(_source_note(results))}<br>
    生成于 {now_cn.strftime('%Y-%m-%d %H:%M')}（中国时间）
  </div>
</div>
</body></html>"""
