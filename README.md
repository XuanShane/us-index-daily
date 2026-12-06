# us-index-daily

A tiny zero-dependency Python script that emails you the daily close of the **S&P 500** and **Nasdaq 100**, every morning at 10:00 Beijing time, straight from GitHub Actions.

[English](#english) · [中文](#中文)

---

## English

### What it does

Every trading day, it fetches the previous US session's close, works out the change, and tells you whether either index has **crossed its 20-day moving average**. If nothing crossed, you get just the numbers — no noise.

```
标普📉 -1.47% 纳指📉 -2.59%
```

📈 marks a close that crossed *above* the MA20, 📉 one that crossed *below*, and no emoji means no crossover that day.

The email body:

```
美股收盘 · 2026-12-04（周五）

标普500      7,297.07  -1.47%  (-108.91)
纳指100     26,895.39  -2.59%  (-715.60)

20 日均线信号
  ▼ 标普500 下穿 MA20（7,358.00），收盘位于均线下方 0.83%
  ▼ 纳指100 下穿 MA20（27,115.18），收盘位于均线下方 0.81%

数据源：腾讯财经 · 生成于 2026-12-05 09:39（中国时间）
```

An HTML version is sent alongside the plain-text part. Preview: [`docs/email-preview.html`](docs/email-preview.html).

### How it works

1. **Trading-day gate** — takes today's Beijing date minus one day. Weekends exit silently. This also absorbs US market holidays automatically: if the data source has no bar for that date, nothing is sent.
2. **Fetch** — pulls the last ~80 daily closes, walking a source chain and stopping at the first one that answers.
3. **Analyse** — change = `close / prev_close - 1`; MA20 = mean of the last 20 closes.
4. **Cross detection** — strictly "previous day on one side, today on the other". A close that merely sits above the MA20 is *not* reported as a cross, so you don't get the same status repeated every day.
5. **Send** — plain text + HTML over SMTP, using an app-specific auth code.

**No third-party dependencies.** Only the standard library (`urllib`, `smtplib`, `email`), so GitHub Actions never runs `pip install`.

### Data sources

| Index | Primary | Fallbacks |
|---|---|---|
| S&P 500 | Tencent `usINX` | Eastmoney `100.SPX` → Yahoo `^GSPC` |
| Nasdaq 100 | Tencent `usNDX` | Yahoo `^NDX` |

Two gotchas worth knowing:

- **Eastmoney's `100.NDX` is not the Nasdaq 100.** It is labelled "纳斯达克" but its value matches the Nasdaq *Composite* (IXIC) — verified by cross-checking snapshot endpoints. It is therefore excluded from the Nasdaq 100 chain.
- **Stooq's CSV endpoint now serves a JavaScript proof-of-work challenge** and can no longer be fetched headlessly. Yahoo is blocked from mainland China but works from GitHub Actions, so it stays as a fallback.

### Project layout

```
main.py                      entry: gate → fetch → analyse → render → send
us_index_daily/
  sources.py                 source chain (Tencent / Eastmoney / Yahoo)
  analyze.py                 change, MA20, crossover detection
  render.py                  plain-text + HTML body, subject line
  mailer.py                  SMTP (465 SSL / 587 STARTTLS)
  config.py                  env vars, with a local .env fallback
.github/workflows/daily.yml  the schedule
```

### Configuration

| Variable | Example | Notes |
|---|---|---|
| `SMTP_HOST` | `smtp.qq.com` | |
| `SMTP_PORT` | `465` | 465 = SSL, 587 = STARTTLS |
| `SMTP_USER` | `you@qq.com` | sender address |
| `SMTP_PASS` | 16-char code | **app auth code, not your login password** |
| `MAIL_TO` | `you@qq.com` | comma-separated for multiple recipients |
| `MAIL_FROM` | *(optional)* | defaults to `SMTP_USER`; QQ requires them to match |

For QQ Mail: Settings → Account → enable IMAP/SMTP → generate an auth code.

### Local testing

```bash
python main.py --test        # ignore trading-day rules, fetch latest, print only
python main.py --test -v     # ...plus MA20 diagnostics
python main.py --test --send # actually send an email
python main.py --dry-run     # full production path, but don't send
```

`--test` is the "doesn't matter what day it is" mode: it grabs whatever the latest bar is, so it runs any time.

### Deploy

1. Create an empty repo on GitHub (don't initialise with README / gitignore / license).
2. `git remote add origin git@github.com:<you>/us-index-daily.git && git push -u origin main`
3. Add the five secrets above under **Settings → Secrets and variables → Actions**.
4. Run it once from the **Actions** tab with `test_mode` and `send_mail` checked.

Schedule: `0 2 * * 2-6` (UTC) = 10:00 Beijing, Tuesday–Saturday, i.e. the morning after each US session. Monday is skipped because the US market is closed on Sunday.

### Notes

- GitHub's scheduler drifts by a few minutes; the trading-day gate makes this harmless.
- US market holidays produce no email — by design, not a bug.
- Scheduled workflows are disabled after 60 days without repository activity.
- Credentials live only in Secrets (and a gitignored `.env` locally); the source contains none.

---

## 中文

一个零依赖的 Python 小脚本：北京时间每天早上 10:00，由 GitHub Actions 自动把**标普500**和**纳斯达克100**的前一日收盘情况发到你邮箱。

### 做什么

每个交易日抓取美股前一天的收盘数据，算出涨跌幅，并告诉你这两个指数有没有**上穿或下穿 20 日均线**。没有穿越就只报涨跌，不啰嗦。

```
标普📉 -1.47% 纳指📉 -2.59%
```

📈 表示当日上穿均线，📉 表示下穿，没有 emoji 就是当天没穿越。

邮件正文：

```
美股收盘 · 2026-12-04（周五）

标普500      7,297.07  -1.47%  (-108.91)
纳指100     26,895.39  -2.59%  (-715.60)

20 日均线信号
  ▼ 标普500 下穿 MA20（7,358.00），收盘位于均线下方 0.83%
  ▼ 纳指100 下穿 MA20（27,115.18），收盘位于均线下方 0.81%
```

纯文本之外还会发一份 HTML 版，手机上更好看。预览见 [`docs/email-preview.html`](docs/email-preview.html)。

### 怎么跑

1. **交易日过滤** —— 拿北京今天减一天，周末直接静默退出；美国法定假日也会被这一层自动吃掉（数据源没有那天的 K 线，就不发）。
2. **抓取** —— 取最近约 80 个交易日的收盘价，按源链依次尝试，第一个能出数就用。
3. **计算** —— 涨跌幅 = `收盘 / 前收 - 1`；MA20 = 最近 20 个收盘价的简单均值。
4. **穿越判定** —— 严格按"前一天在均线一侧、当天翻到另一侧"来判。仅仅"收盘在均线上方"不算穿越，所以不会每天重复报同一个状态。
5. **发信** —— 纯文本 + HTML 双版本，走 SMTP 授权码认证。

**零第三方依赖**，只用标准库（`urllib`、`smtplib`、`email`），GitHub Actions 上不需要 `pip install`。

### 数据源

| 标的 | 主源 | 备源 |
|---|---|---|
| 标普500 | 腾讯 `usINX` | 东财 `100.SPX` → Yahoo `^GSPC` |
| 纳斯达克100 | 腾讯 `usNDX` | Yahoo `^NDX` |

两个坑：

- **东财的 `100.NDX` 不是纳指100。** 它名字写"纳斯达克"，但数值等于纳斯达克**综合**指数（IXIC），用快照接口交叉验证过，所以它被排除在纳指100 的源链之外。
- **Stooq 的 CSV 接口已加 JS 验证挑战**，没法免登录直抓。Yahoo 国内被墙但 GitHub Actions（境外）可用，所以留作备源。

### 目录结构

```
main.py                     入口：判定 → 抓取 → 计算 → 渲染 → 发信
us_index_daily/
  sources.py                数据源链（腾讯 / 东财 / Yahoo）
  analyze.py                涨跌幅、MA20、穿越判定
  render.py                 纯文本 + HTML 正文、邮件主题
  mailer.py                 SMTP（465 SSL / 587 STARTTLS）
  config.py                 环境变量读取，本地 .env 兜底
.github/workflows/daily.yml 定时任务
```

### 配置

| 变量 | 示例 | 说明 |
|---|---|---|
| `SMTP_HOST` | `smtp.qq.com` | |
| `SMTP_PORT` | `465` | 465 走 SSL，587 走 STARTTLS |
| `SMTP_USER` | `you@qq.com` | 发件邮箱 |
| `SMTP_PASS` | 16 位授权码 | **是授权码，不是登录密码** |
| `MAIL_TO` | `you@qq.com` | 多个用逗号分隔 |
| `MAIL_FROM` | *(可选)* | 默认同 `SMTP_USER`；QQ 要求两者一致 |

QQ 邮箱获取授权码：设置 → 账号 → 开启 IMAP/SMTP 服务 → 生成授权码。

### 本地测试

```bash
python main.py --test        # 忽略交易日判断，拉最新数据，只打印不发信
python main.py --test -v     # 附带 MA20 明细
python main.py --test --send # 真的发一封
python main.py --dry-run     # 走完整生产流程，但不发信
```

`--test` 就是"不管今天是不是工作日、是不是开盘日"的模式，任何时间都能跑。

### 部署

1. 在 GitHub 建一个空仓库（不要勾 README / .gitignore / license）。
2. `git remote add origin git@github.com:<你>/us-index-daily.git && git push -u origin main`
3. 在 **Settings → Secrets and variables → Actions** 里加上面 5 个变量。
4. 到 **Actions** 页手动 Run 一次，勾上 `test_mode` 和 `send_mail`。

定时：`0 2 * * 2-6`（UTC）= 北京时间周二到周六 10:00，也就是每个美股交易日收盘之后的那个早上。周一不跑，因为那时美股是周日、休市。

### 注意

- GitHub 定时任务会有几分钟漂移，交易日过滤让这点延迟没有影响。
- 美国法定假日不会收到邮件 —— 这是有意设计，不是故障。
- 仓库连续 60 天没有活动，定时任务会被 GitHub 自动停用。
- 凭据只存在 Secrets（以及本地被 gitignore 的 `.env`）里，源码中不含任何密码。
