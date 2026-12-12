#!/usr/bin/env bash
# Termux 一键部署：让旧安卓手机每天准点跑 us-index-daily
#
# 用法（在 Termux 里执行）：
#   bash tools/termux_setup.sh [项目目录]
#
# 默认项目目录为 ~/us-index-daily
#
# 做的事：
#   1. 装 Python + cronie
#   2. 写 .env 模板（如果还没有）
#   3. 装 crontab（每天 10:00 跑一次）
#   4. 申请 wake lock，防止系统休眠杀进程
#   5. 落地开机自启脚本（需配合 Termux:Boot）

set -euo pipefail

PROJECT_DIR="${1:-$HOME/us-index-daily}"
PREFIX_BIN="/data/data/com.termux/files/usr/bin"

echo "==> 项目目录: $PROJECT_DIR"

if [ ! -f "$PROJECT_DIR/main.py" ]; then
  echo "!! 找不到 $PROJECT_DIR/main.py"
  echo "   先把仓库放到手机上： git clone <仓库地址> \"$PROJECT_DIR\""
  exit 1
fi

# ---------- 1. 依赖 ----------
echo "==> 安装 python 与 cronie"
pkg update -y >/dev/null 2>&1 || true
pkg install -y python cronie termux-api >/dev/null 2>&1 || pkg install -y python cronie

if ! command -v python >/dev/null 2>&1; then
  echo "!! python 安装失败，请手动执行： pkg install python"
  exit 1
fi
echo "    python: $(python --version 2>&1)"

# ---------- 2. .env ----------
if [ ! -f "$PROJECT_DIR/.env" ]; then
  if [ -f "$PROJECT_DIR/env.example" ]; then
    cp "$PROJECT_DIR/env.example" "$PROJECT_DIR/.env"
  elif [ -f "$PROJECT_DIR/.env.example" ]; then
    cp "$PROJECT_DIR/.env.example" "$PROJECT_DIR/.env"
  else
    cat > "$PROJECT_DIR/.env" <<'EOF'
# 只改这五行
SMTP_HOST=smtp.qq.com
SMTP_PORT=465
SMTP_USER=你的QQ邮箱@qq.com
SMTP_PASS=你的16位授权码
MAIL_TO=收件邮箱@qq.com
EOF
  fi
  echo "==> 已生成 .env，请编辑填好账号："
  echo "    nano $PROJECT_DIR/.env"
else
  echo "==> .env 已存在，跳过"
fi

# ---------- 2.5 状态文件 ----------
# 从电脑传过来的包可能带着 state.json，里面有「已发过哪几天」。
# 不清掉的话，手机第一天会误以为报告已经发过了。
# 用标记文件保证只做一次，重复执行脚本不会把手机跑出来的记录也清掉。
if [ -f "$PROJECT_DIR/state.json" ] && [ ! -f "$PROJECT_DIR/.state_reset_done" ]; then
  echo "==> 检测到旧的 state.json，备份为 state.json.bak 并重置推送记录"
  mv "$PROJECT_DIR/state.json" "$PROJECT_DIR/state.json.bak"
  : > "$PROJECT_DIR/.state_reset_done"
fi

# ---------- 3. 日志目录 ----------
mkdir -p "$PROJECT_DIR/logs"

# ---------- 4. crontab ----------
# 注意两个 Termux 特有的坑：
#   1. cron 不继承你的 shell PATH —— python 必须写绝对路径
#   2. Termux 的 cron 不支持 `VAR=x cmd` 内联环境变量写法，必须用 env 包一层
PY_BIN="$(command -v python)"
# 手机上本地跑没有「排队等 runner」的问题，就用正点 10:00，不用错开。
CRON_LINE="0 10 * * * cd $PROJECT_DIR && /usr/bin/env TZ=Asia/Shanghai $PY_BIN main.py >> $PROJECT_DIR/logs/run.log 2>&1"

echo "==> 配置 crontab"
if command -v crontab >/dev/null 2>&1; then
  # 先移除旧的同名条目，避免重复
  ( crontab -l 2>/dev/null | grep -v "us-index-daily" | grep -v "main.py" || true ) > /tmp/_cron_tmp
  echo "$CRON_LINE" >> /tmp/_cron_tmp
  crontab /tmp/_cron_tmp
  rm -f /tmp/_cron_tmp
  echo "    已写入: $CRON_LINE"
else
  echo "!! 没有 crontab，尝试 termux-job-scheduler 兜底"
fi

# ---------- 5. 启动 crond ----------
if ! pgrep -x crond >/dev/null 2>&1; then
  echo "==> 启动 crond"
  crond 2>/dev/null || echo "   crond 启动失败，稍后手动执行： crond"
else
  echo "==> crond 已在运行"
fi

# ---------- 6. wake lock ----------
echo "==> 申请 wake lock（防止系统休眠）"
if command -v termux-wake-lock >/dev/null 2>&1; then
  termux-wake-lock && echo "    已持有 wake lock"
else
  echo "    缺 termux-api，可稍后 pkg install termux-api"
fi

# ---------- 7. 开机自启 ----------
BOOT_DIR="$HOME/.termux/boot"
mkdir -p "$BOOT_DIR"
cat > "$BOOT_DIR/start-us-index-daily.sh" <<EOF
#!/data/data/com.termux/files/usr/bin/bash
termux-wake-lock
crond
EOF
chmod +x "$BOOT_DIR/start-us-index-daily.sh"
echo "==> 开机自启脚本已写入 $BOOT_DIR/start-us-index-daily.sh"
echo "    需要安装 Termux:Boot 才会生效"

cat <<'DONE'

================ 接下来三件事 ================

1) 填 .env
     nano ~/us-index-daily/.env

2) 手动试跑一次（必做，先确认能发信）
     cd ~/us-index-daily && python main.py --test --send

3) 手机设置里做两件事，否则半夜会被系统杀掉：
   - 设置 → 应用 → Termux → 电池 → 选「不受限制 / 允许后台活动」
   - 设置 → 应用 → Termux → 权限 → 允许存储（可选，便于导日志）

装 Termux:Boot（F-Droid 上搜）才能重启后自动恢复 cron。
不装也能用，但手机重启后要手动执行一次：
     termux-wake-lock && crond

查日志：
     tail -f ~/us-index-daily/logs/run.log

DONE
