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

1. **Which day to report** — it looks at the *latest bar in the data source*, not at the clock. So whenever the run happens, you get the most recent completed session — never a stale one, never a future one. Weekends and US holidays need no special handling: the bar simply isn't there yet.
2. **Fetch** — pulls the last ~80 daily closes, walking a source chain and stopping at the first one that answers.
3. **Analyse** — change = `close / prev_close - 1`; MA20 = mean of the last 20 closes.
4. **Cross detection** — strictly "previous day on one side, today on the other". A close that merely sits above the MA20 is *not* reported as a cross, so you don't get the same status repeated every day.
5. **Deduplicate** — `state.json` records which trade dates have been mailed, and the workflow commits it back. The same date is never sent twice, which is what makes the external trigger safe to retry.
6. **Send** — plain text + HTML over SMTP, using an app-specific auth code.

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
  state.py                   which trade dates were already mailed (dedupe)
tools/dispatch.py            on-time trigger: sends repository_dispatch to GitHub
.github/workflows/daily.yml  job definition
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
python main.py --test        # bypass dedupe, fetch latest bar, print only
python main.py --test -v     # ...plus MA20 diagnostics
python main.py --test --send # actually send an email
python main.py --dry-run     # full production path, but don't send or record
python main.py --force       # ignore state.json, resend the latest session
```

`--test` never touches `state.json`, so it won't spoil the daily dedupe.

### Deploy

1. Create an empty repo on GitHub (don't initialise with README / gitignore / license).
2. `git remote add origin git@github.com:<you>/us-index-daily.git && git push -u origin main`
3. Add the five secrets above under **Settings → Secrets and variables → Actions**.
4. Run it once from the **Actions** tab with `test_mode` and `send_mail` checked.
5. Make sure **Settings → Actions → General → Workflow permissions** is set to *Read and write* — the job commits `state.json` back to the repo.

### Triggering it on time

**GitHub's own `schedule` cannot give you a fixed delivery time.** This isn't a tuning problem, it's a design one. A cron entry only *enqueues* a run; the job then waits for a free runner. Under load that wait is minutes to hours, and a run can be dropped entirely. We measured it: one run arrived 10h43m late, the next day never ran at all.

So the trigger lives outside GitHub. The workflow listens for `repository_dispatch` (`daily-tick`), and anything that can send one HTTP POST on schedule can start it — on the dot.

**A. cron-job.org (no code, ~3 minutes)**

1. Get a fine-grained PAT: **Settings → Developer settings → Personal access tokens → Fine-grained tokens**, scope it to this repo, permission **Contents: Read and write**.
2. Sign up at [cron-job.org](https://cron-job.org) and create a job:
   - URL: `https://api.github.com/repos/<you>/us-index-daily/dispatches`
   - Method: `POST`
   - Schedule: `10:00` daily, timezone **Asia/Shanghai**
   - Headers:
     ```
     Authorization: Bearer <your PAT>
     Accept: application/vnd.github+json
     Content-Type: application/json
     ```
   - Body: `{"event_type":"daily-tick","client_payload":{"mode":"prod"}}`
3. Save. cron-job.org fires within seconds of the minute.

**B. Cloudflare Workers Cron Trigger (free, very reliable)**

```js
export default {
  async scheduled(_event, env, _ctx) {
    await fetch("https://api.github.com/repos/<you>/us-index-daily/dispatches", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "us-index-daily",
      },
      body: JSON.stringify({ event_type: "daily-tick", client_payload: { mode: "prod" } }),
    });
  },
};
```

Add a `GH_TOKEN` secret in the Worker and a cron trigger of `0 2 * * *` (UTC).

**C. Any machine you already own**

```bash
# crontab -e  (server timezone Asia/Shanghai)
0 10 * * * cd /opt/us-index-daily && GH_TOKEN=ghp_xxx python tools/dispatch.py --repo <you>/us-index-daily
```

`tools/dispatch.py` is included for this. From mainland China it needs a proxy — GitHub's API is blocked there, which is exactly why A or B (running abroad) is better.

**No schedule inside GitHub.** The workflow has no `schedule` trigger at all — it only runs when someone POSTs a `daily-tick` (or when you press *Run workflow* by hand). So if no external trigger fires, nothing runs; that is the deliberate trade-off.

If you only ever trigger it by hand (or from your own script), skip A/B/C: just send the POST above. A `204 No Content` means GitHub accepted it; check the **Actions** tab for the run itself, which logs `[OK] 已发送至 …` or `[SKIP] … 已经发过`.

**D. An old Android phone (most reliable, zero cost)**

Run the whole thing locally on a spare phone via Termux — no GitHub scheduler, no token, no third-party service. `state.json` dedupe works natively as a plain file. Two triggers are set up in parallel (cron + Android's JobScheduler) so that whichever survives the battery optimiser gets the job done.

See **[docs/termux.md](docs/termux.md)** for the full walkthrough.

### Notes

- GitHub's scheduler drifts by hours and occasionally drops a run entirely, which is why the workflow's own `schedule` has been removed. Every run now comes from an external `repository_dispatch` POST (or a manual *Run workflow*).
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

1. **该报哪天** —— 看**数据源里最新那根 K 线是哪天**，不看钟点。所以无论什么时候运行，报的都是最近一个已经收盘的交易日，既不会报旧数据，也不会报还没发生的。周末和美国假日不需要特殊处理：那天的 K 线还不存在。
2. **抓取** —— 取最近约 80 个交易日的收盘价，按源链依次尝试，第一个能出数就用。
3. **计算** —— 涨跌幅 = `收盘 / 前收 - 1`；MA20 = 最近 20 个收盘价的简单均值。
4. **穿越判定** —— 严格按"前一天在均线一侧、当天翻到另一侧"来判。仅仅"收盘在均线上方"不算穿越，所以不会每天重复报同一个状态。
5. **去重** —— `state.json` 记录哪些交易日已经发过，workflow 会把它提交回仓库。同一个交易日绝不发两次，所以外部触发重试也不会重复发。
6. **发信** —— 纯文本 + HTML 双版本，走 SMTP 授权码认证。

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
  state.py                  已发交易日记录（去重）
tools/dispatch.py           准点触发器：向 GitHub 发 repository_dispatch
.github/workflows/daily.yml 任务定义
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
python main.py --test        # 绕过去重，拉最新数据，只打印不发信
python main.py --test -v     # 附带 MA20 明细
python main.py --test --send # 真的发一封
python main.py --dry-run     # 走完整生产流程，但不发信、不记状态
python main.py --force       # 忽略 state.json，强制重发最新交易日
```

`--test` 不会碰 `state.json`，所以拿它试跑不会把当天的去重记号弄脏。

### 部署

1. 在 GitHub 建一个空仓库（不要勾 README / .gitignore / license）。
2. `git remote add origin git@github.com:<你>/us-index-daily.git && git push -u origin main`
3. 在 **Settings → Secrets and variables → Actions** 里加上面 5 个变量。
4. 到 **Actions** 页手动 Run 一次，勾上 `test_mode` 和 `send_mail`。
5. 确认 **Settings → Actions → General → Workflow permissions** 选的是 *Read and write* —— 任务要往仓库里提交 `state.json`。

### 怎么做到准点

**GitHub 自带的 `schedule` 给不了固定时间。** 这不是调参问题，是机制问题：cron 只是把任务丢进队列，然后等一个空闲的 runner。忙的时候等几分钟到几小时都正常，甚至整个任务被丢掉。我们实测过——有一次迟到 10 小时 43 分，第二天干脆没跑。

所以触发这件事必须挪到 GitHub 外面。workflow 监听 `repository_dispatch`（事件名 `daily-tick`），任何能按点发一个 HTTP POST 的东西都能把它拉起来。

三种方式，从易到难：

**A. cron-job.org（不写代码，3 分钟搞定）**

1. 生成细粒度 PAT：**Settings → Developer settings → Personal access tokens → Fine-grained tokens**，只勾这个仓库，权限给 **Contents: Read and write**。
2. 到 [cron-job.org](https://cron-job.org) 注册，建一个 job：
   - URL：`https://api.github.com/repos/<你>/us-index-daily/dispatches`
   - Method：`POST`
   - 时间：每天 `10:00`，时区选 **Asia/Shanghai**
   - Headers：
     ```
     Authorization: Bearer <你的 PAT>
     Accept: application/vnd.github+json
     Content-Type: application/json
     ```
   - Body：`{"event_type":"daily-tick","client_payload":{"mode":"prod"}}`
3. 保存。cron-job.org 基本是秒级触发。

**B. Cloudflare Workers 定时触发器（免费，很稳）**

```js
export default {
  async scheduled(_event, env, _ctx) {
    await fetch("https://api.github.com/repos/<你>/us-index-daily/dispatches", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GH_TOKEN}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "User-Agent": "us-index-daily",
      },
      body: JSON.stringify({ event_type: "daily-tick", client_payload: { mode: "prod" } }),
    });
  },
};
```

Worker 里加一个 `GH_TOKEN` 环境变量，再加一个 `0 2 * * *`（UTC）的 cron trigger。

**C. 你自己已有的机器**

```bash
# crontab -e（服务器时区 Asia/Shanghai）
0 10 * * * cd /opt/us-index-daily && GH_TOKEN=ghp_xxx python tools/dispatch.py --repo <你>/us-index-daily
```

仓库里带的 `tools/dispatch.py` 就是干这个的。国内机器需要代理——GitHub 的 API 在国内被墙，所以 A 或 B（跑在境外）更省事。

**GitHub 里不再有任何定时。** workflow 的 `schedule` 已删除，只有外部 POST `daily-tick`（或手动点 *Run workflow*）才会跑。外部没触发就不会有动作——这是刻意的取舍，不再用「可能迟到几小时」的定时当兜底。

如果只有你手动触发：连 A/B/C 都不用，直接发上面那个 POST 即可。返回 `204 No Content` 表示 GitHub 已收下；真正有没有发出信看 **Actions** 页里本次 run 的日志，会打印 `[OK] 已发送至 …` 或 `[SKIP] … 已经发过`。

**D. 一台旧安卓手机（最可靠，零成本）**

用 Termux 把整个项目搬到闲置手机上跑。不依赖 GitHub 的定时器、不需要 token、不经过任何第三方服务，`state.json` 就是一个普通本地文件。同时挂两路触发（cron + Android 系统级 JobScheduler），哪一路没被系统杀掉哪一路干活。

完整步骤见 **[docs/termux.md](docs/termux.md)**。

### 注意

- GitHub 的定时器会漂移几个小时，偶尔整个任务被丢弃，所以 workflow 里的 `schedule` 已经删掉。现在每一次运行都由外部 POST `repository_dispatch`（或手动 *Run workflow*）发起。
- 美国法定假日不会收到邮件 —— 这是有意设计，不是故障。
- 仓库连续 60 天没有活动，定时任务会被 GitHub 自动停用。
- 凭据只存在 Secrets（以及本地被 gitignore 的 `.env`）里，源码中不含任何密码。
