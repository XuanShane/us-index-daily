#!/data/data/com.termux/files/usr/bin/bash
# termux-job-scheduler 的包装脚本：由 Android JobScheduler 定期唤起。
#
# 为什么要包装一层
# ----------------
# termux-job-scheduler 的 --script 必须指向一个可执行文件，且不会加载你的 shell 配置
# （没有 PATH、没有 TZ）。这里把环境固定死，再调 main.py。
#
# 去重由 main.py 里的 state.json 负责：非交易时段 / 当天已发过 → 秒退，
# 所以这个脚本被高频调用完全无害。

set -uo pipefail

PROJECT_DIR="${PROJECT_DIR:-$HOME/us-index-daily}"
LOG="$PROJECT_DIR/logs/job.log"
mkdir -p "$PROJECT_DIR/logs"

# JobScheduler 唤起时不会加载 .bashrc，PATH 和 PREFIX 都可能是空的。
# 这里把它们补回来，否则 command -v python 永远找不到东西。
TERMUX_PREFIX="${PREFIX:-/data/data/com.termux/files/usr}"
export PATH="$TERMUX_PREFIX/bin:$PATH"
export PREFIX="$TERMUX_PREFIX"

# 找 python（Termux 里通常就在 $PREFIX/bin）
if command -v python >/dev/null 2>&1; then
  PY=python
elif [ -x "$TERMUX_PREFIX/bin/python" ]; then
  PY="$TERMUX_PREFIX/bin/python"
else
  echo "[$(date '+%F %T')] ERROR: 找不到 python（PATH=$PATH）" >> "$LOG"
  exit 1
fi

cd "$PROJECT_DIR" || exit 1

echo "[$(date '+%F %T')] --- job start ---" >> "$LOG"
TZ=Asia/Shanghai "$PY" main.py >> "$LOG" 2>&1
RC=$?
echo "[$(date '+%F %T')] --- job end rc=$RC ---" >> "$LOG"
exit $RC
