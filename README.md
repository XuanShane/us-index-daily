# us-index-daily

美股两大指数（**标普500**、**纳斯达克100**）每日收盘推送。跑在 GitHub Actions 上，北京时间每天 10:00 发一封邮件到指定邮箱。

## 它每天做什么

1. 判断"中国日期前一天"是否为美股交易日（周一到周五）。
2. 不是交易日（周末 / 美国法定假日 / 数据未更新）→ **静默跳过，不发信**。
3. 是交易日 → 拉取当天收盘数据，计算：
   - 收盘点位、涨跌点数、涨跌幅
   - 20 日均线，以及当日收盘是否**上穿 / 下穿** MA20
4. 有均线穿越时在正文里单独列出信号；没有穿越就只报涨跌。
5. 通过 SMTP 授权码发邮件（纯文本 + HTML 双版本，手机端也好看）。

## 邮件长什么样

```
⚠ 【美股】12-04 标普500 -1.47% 纳指100 -2.59%

美股收盘 · 2026-12-04（周五）

标普500      7,297.07  -1.47%  (-108.91)
纳指100     26,895.39  -2.59%  (-715.60)

20 日均线信号
  ▼ 标普500 下穿 MA20（7,358.00），收盘位于均线下方 0.83%
  ▼ 纳指100 下穿 MA20（27,115.18），收盘位于均线下方 0.81%

数据源：腾讯财经 · 生成于 2026-12-05 09:39（中国时间）
```

HTML 版见 [`docs/email-preview.html`](docs/email-preview.html)（浏览器直接打开）。

## 结构

```
main.py                     入口：判定交易日 → 抓取 → 计算 → 渲染 → 发信
us_index_daily/
  sources.py                数据源层（腾讯 / 东方财富 / Yahoo），带源链兜底
  analyze.py                涨跌幅、MA20、穿越判定
  render.py                 纯文本 + HTML 正文，邮件主题
  mailer.py                 SMTP 发信（465 SSL / 587 STARTTLS）
  config.py                 配置读取（环境变量优先，本地 .env 兜底）
.github/workflows/daily.yml 定时任务
```

**零第三方依赖**，只用 Python 标准库，Actions 上不需要 `pip install`。

## 数据源

| 标的 | 主源 | 备源 | 说明 |
|---|---|---|---|
| 标普500 | 腾讯 `usINX` | 东财 `100.SPX` → Yahoo `^GSPC` | 三源数值一致 |
| 纳斯达克100 | 腾讯 `usNDX` | Yahoo `^NDX` | — |

两个坑，已经踩过并绕开：

1. **东财 `100.NDX` 返回的其实是纳斯达克综合指数（IXIC）**，不是纳指100。用快照接口交叉验证过：东财 `100.NDX` 的 24186.78 = 腾讯 `usIXIC`。所以东财不能用于纳指100。
2. **Stooq 的 CSV 接口已经加了 JS 验证**（proof-of-work 挑战），不再适合免登录直抓。Yahoo 在国内直连被墙，但在 GitHub Actions（境外）可用，所以留作境外备源。

## 涨跌幅与均线口径

- 涨跌幅 = 当日收盘 / 前一日收盘 − 1（指数无除权，无需复权）。
- MA20 = 最近 20 个交易日收盘价的简单均值（含当日）。
- **上穿**：前一日收盘 ≤ 前一日 MA20，且当日收盘 > 当日 MA20。
- **下穿**：前一日收盘 ≥ 前一日 MA20，且当日收盘 < 当日 MA20。

用"前一日在另一侧 → 当日在另一侧"的严格穿越定义，而不是"今天刚好在均线上方"，避免每天重复报同一个状态。

## 本地测试

```bash
cd us-index-daily

# 1) 只看正文，不发信（忽略交易日限制，永远拉最新数据）
python main.py --test

# 2) 连 MA20 明细一起看
python main.py --test -v

# 3) 走完整生产判定流程，但不发信
python main.py --dry-run

# 4) 真的发一封到邮箱（先在 .env 里填好配置）
python main.py --test --send
```

`--test` 的作用就是你说的"测试模式"：不管今天是不是工作日、是不是开盘日，直接拉数据源里最新的一根日线，所以任何时间都能跑。

配置：把 `.env.example` 复制成 `.env` 填好。`.env` 已在 `.gitignore` 里，不会进仓库。

### 授权码怎么拿（这就是你说的"一个什么码"）

邮件发送用的是**邮箱的 SMTP 授权码**，不是登录密码 —— 登录密码在第三方客户端用不了。

- **QQ 邮箱**：设置 → 账号 → 「POP3/IMAP/SMTP 服务」开启 IMAP/SMTP → 生成授权码（16 位）。Host `smtp.qq.com`，端口 `465`。
- **163 邮箱**：设置 → POP3/SMTP/IMAP → 开启 SMTP → 设置客户端授权密码。Host `smtp.163.com`，端口 `465`。
- **Gmail**：先开两步验证 → 「应用专用密码」生成 16 位密码。Host `smtp.gmail.com`，端口 `465`。

发件人（`SMTP_USER`）和收件人（`MAIL_TO`）可以填同一个邮箱，自己发给自己。

## 部署到 GitHub

```bash
git init
git add .
git commit -m "feat: 美股指数每日收盘推送"
git branch -M main
git remote add origin git@github.com:<你的用户名>/us-index-daily.git
git push -u origin main
```

然后在 GitHub 仓库里：

1. **Settings → Secrets and variables → Actions → New repository secret**，依次加：
   `SMTP_HOST`、`SMTP_PORT`、`SMTP_USER`、`SMTP_PASS`、`MAIL_TO`（`MAIL_FROM` 可选）。
2. **Actions 标签页 → 选中 US Index Daily → Run workflow**，`test_mode` 勾选、`send_mail` 勾选，跑一次确认真能收到信。
3. 之后每天北京时间 10:00 自动跑（UTC 02:00，周二~周六）。

## 已知限制

- **GitHub Actions 的 cron 会延迟**，通常几分钟，极端情况十几分钟。程序按"北京日期 − 1"判断交易日，同一天内延迟不影响结果。
- **美国法定假日**（感恩节、圣诞节等）数据不会更新到目标日期，程序自动跳过、不发信 —— 这是有意设计，不是 bug。
- 仓库连续 60 天没有任何 commit 活动，GitHub 会自动暂停定时任务。偶尔手动 Run 一次或用其他方式保持活跃即可。
- 只在测试模式发信时受 SMTP 配置影响；生产模式配置缺失会直接报错退出，不会静默失败。
