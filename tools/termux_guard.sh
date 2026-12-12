#!/usr/bin/env bash
# Termux 兜底：用 Android 系统 JobScheduler 作为 crond 之外的第二重保障。
#
# 为什么需要
# ----------
# Android 会为省电杀掉后台进程，Termux 的 crond 经常活不过一晚。
# termux-job-scheduler 注册的是系统级 JobScheduler，由 Android 自己唤醒，
# 存活率远高于 crond。两个一起用，哪个活着哪个干活——
# main.py 里的 state.json 去重保证不会重复发信。
#
# 用法：
#   bash tools/termux_guard.sh
#
# 取消：
#   termux-job-scheduler --cancel --job-id 1001

set -euo pipefail

PROJECT_DIR="${1:-$HOME/us-index-daily}"
JOB_ID=1001

if ! command -v termux-job-scheduler >/dev/null 2>&1; then
  echo "缺 termux-job-scheduler。安装："
  echo "  pkg install termux-api"
  echo "  并在 F-Droid 安装 Termux:API 这个配套 App"
  exit 1
fi

if [ ! -f "$PROJECT_DIR/main.py" ]; then
  echo "找不到 $PROJECT_DIR/main.py"
  exit 1
fi

WRAPPER="$PROJECT_DIR/tools/termux_job.sh"
chmod +x "$WRAPPER"

# Android N 之后 period 最小 900000ms（15 分钟），这里用 1 小时。
# 频率高没有副作用：main.py 判断「今天的报告发过没」，发过就秒退。
echo "==> 注册 JobScheduler，每 1 小时唤醒一次（靠 state.json 去重）"

# termux-job-scheduler 的参数集在不同 Termux 版本上略有差异，
# 先用完整参数注册，失败则退回最小参数集，避免因为一个不支持的开关整个脚本挂掉。
if ! termux-job-scheduler \
      --job-id "$JOB_ID" \
      --script "$WRAPPER" \
      --period-ms 3600000 \
      --persisted true \
      --network any \
      --battery-not-low false 2>/dev/null; then
  echo "    完整参数注册失败，改用最小参数集重试"
  termux-job-scheduler \
    --job-id "$JOB_ID" \
    --script "$WRAPPER" \
    --period-ms 3600000
fi

echo
echo "==> 已注册。检查："
echo "    termux-job-scheduler --pending"
echo
echo "查看执行日志："
echo "    tail -f $PROJECT_DIR/logs/job.log"
