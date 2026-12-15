# Termux 部署：用一台旧安卓手机跑定时任务

把整个项目搬到一台闲置安卓手机上，用 Termux 跑。手机插着电放在家里，每天 10:00 准点发信，不依赖 GitHub 的定时器。

**为什么这条路比 GitHub 更合适**：项目零第三方依赖，腾讯数据源和 QQ 邮箱都在国内，Termux 里直接 `python main.py` 就能跑；`state.json` 去重也能原生工作，不用 git 绕一圈。

---

## 前提

- 一台安卓手机（7.0+），能连 WiFi，长期插电
- 装 [Termux](https://f-droid.org/packages/com.termux/) —— **从 F-Droid 装，别用 Google Play 那个**（Play 版已停止更新，装包会失败）
- 建议同时装 [Termux:Boot](https://f-droid.org/packages/com.termux.boot/)（开机自启）和 [Termux:API](https://f-droid.org/packages/com.termux.api/)（系统级定时器）

## 一、装 Termux 基础环境

打开 Termux，逐条执行：

```bash
pkg update -y
pkg install -y python git cronie termux-api
termux-wake-lock
```

`termux-wake-lock` 是让 Android 不要休眠 Termux 的关键，**每次重启手机后都要重新执行**（装了 Termux:Boot 就自动了）。

## 二、把代码弄到手机上

**方式 A：直接传 ZIP（推荐，不依赖网络能不能上 GitHub）**

把 `us-index-daily-termux.zip` 用微信/QQ/数据线传到手机，然后用 Termux 从下载目录解压：

```bash
pkg install -y unzip
termux-setup-storage          # 第一次要授权存储权限
unzip ~/storage/downloads/us-index-daily-termux.zip -d ~/
# 如果拿到的是 us-index-daily-main 目录名，改一下
mv ~/us-index-daily-main ~/us-index-daily 2>/dev/null || true
cd ~/us-index-daily
```

**方式 B：git clone**

```bash
pkg install -y git
git clone https://github.com/XuanShane/us-index-daily.git ~/us-index-daily
cd ~/us-index-daily
```

国内直连 GitHub 经常超时。拉不动就用方式 A。

## 三、填配置

```bash
cd ~/us-index-daily
cp env.example .env      # 用 ZIP 装的没有 env.example 就手动新建
nano .env
```

内容：

```
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=你的QQ邮箱@qq.com
SMTP_PASS=你的16位授权码
MAIL_TO=收件邮箱@qq.com
```

`nano` 保存：`Ctrl+O` → 回车 → `Ctrl+X`。

> ⚠️ 已经发过的日期记在 `state.json` 里。如果传过去的包带着 `state.json`，把里面的 `sent` 清空再开始，否则它会以为最近几天已经发过了。或者干脆删掉这个文件，程序会自动重建。

## 四、跑一次确认能发信

**这一步别跳过**，先确认网络和账号都通：

```bash
cd ~/us-index-daily
python main.py --test --send
```

看到 `[OK] 已发送至 xxx@qq.com` 就说明整条链路通了。

## 五、挂定时任务

一键脚本：

```bash
bash ~/us-index-daily/tools/termux_setup.sh
```

它会做这些事：

1. 装 python / cronie
2. 生成 `.env` 模板（如果还没有）
3. 写 crontab：每天 **10:00** 执行（本地跑没有排队问题，用正点）
4. 启动 `crond`
5. 申请 wake lock
6. 落地开机自启脚本

**再加一重保险**（强烈建议）：

```bash
bash ~/us-index-daily/tools/termux_guard.sh
```

这条命令注册一个 **Android 系统级 JobScheduler**，每小时唤醒一次。为什么需要：

> Android 会为了省电杀掉后台进程，Termux 的 `crond` 经常活不过一晚。JobScheduler 是系统级的，存活率高得多。两路并行，谁活着谁干活。

**为什么每小时跑一次不会重复发信**：`main.py` 判断「数据源里最新那根 K 线是哪天」，那天已经发过就秒退。同时还有文件锁，两路撞上了只有一个进程能干活。

## 六、手机设置（不做这步，半夜会被杀）

| 位置 | 设置 |
|---|---|
| 设置 → 应用 → Termux → 电池 | 选 **「不受限制」** 或「允许后台活动」 |
| 设置 → 应用 → Termux → 自启动 | **允许**（小米/华为/OPPO 都有这个开关） |
| 设置 → 电池 → 省电模式 | **关闭**，或把 Termux 加入白名单 |

不同厂商路径不一样，关键词是「后台运行」「自启动」「电池优化」。**小米的「神隐模式」、华为的「应用启动管理」是最容易漏掉的两个。**

## 七、验证

手动跑一次看日志：

```bash
tail -f ~/us-index-daily/logs/run.log     # crontab 的日志
tail -f ~/us-index-daily/logs/job.log     # JobScheduler 的日志
```

看下一次定时有没有正常触发。也可以直接查 crontab：

```bash
crontab -l
```

查 JobScheduler：

```bash
termux-job-scheduler --pending
```

## 常见问题

**`pkg install` 报错 404 / 签名错误**
换 Termux 源，或重装 F-Droid 版。别用 Play 商店版。

**提示 `python: command not found`**
Termux 里 python 装的包名就是 `python`，不是 `python3`。如果装了还找不到，执行 `hash -r`。

**日志显示 `另一个实例正在运行`**
正常，说明两路触发撞上了，锁挡住了第二个。不会重复发信。

**日志显示 `[SKIP] xxx 的报告已经发过`**
也正常，去重生效。

**第二天没收到邮件**
按顺序查：① 手机有没有被杀后台（看 `logs/` 有没有新记录）② `crond` 还在不在（`pgrep crond`）③ wifi 断没断

**想暂停**
```bash
crontab -e          # 注释掉那行
termux-job-scheduler --cancel --job-id 1001
```

## 和 GitHub 的关系

代码仍然托管在 GitHub，但**执行完全在手机上**。GitHub workflow 里的 `schedule` 已经删掉（只保留 `repository_dispatch` 和手动触发），不会和手机这一路抢着发。`state.json` 去重依然有效：哪怕你手动用 PAT 触发了一次，和手机撞上也不会重复发信。

手机这条路的好处是：不用外网、不用 token、不依赖任何第三方调度器，`state.json` 就是一个本地文件。
