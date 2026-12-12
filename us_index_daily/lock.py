"""进程锁：防止 crond 和 JobScheduler 同时跑导致重复发信。

背景
----
手机上我们挂了两路触发（crontab + Android JobScheduler），互为兜底。
如果两路恰好同时触发，两个进程会都读到「今天还没发过」，然后各发一封。

用文件锁解决：拿不到锁就直接退出，让另一个进程干活。
锁文件放在状态文件旁边，命名 <state>.lock。
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

try:
    import fcntl  # Linux / Android(Termux) / macOS
except ImportError:  # Windows
    fcntl = None

try:
    import msvcrt  # Windows
except ImportError:
    msvcrt = None


@contextmanager
def exclusive(lock_path: Path):
    """非阻塞独占锁。拿不到就 yield False，让调用方决定怎么退出。"""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(lock_path, "a+")
    acquired = False
    try:
        if fcntl is not None:
            try:
                fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                acquired = True
            except OSError:
                acquired = False
        elif msvcrt is not None:
            try:
                fh.seek(0)
                msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                acquired = True
            except OSError:
                acquired = False
        else:
            # 既没有 fcntl 也没有 msvcrt：退化为「不锁」，至少不崩
            acquired = True

        if acquired:
            fh.seek(0)
            fh.truncate()
            fh.write(str(os.getpid()))
            fh.flush()
        yield acquired
    finally:
        try:
            if acquired:
                if fcntl is not None:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
                elif msvcrt is not None:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        fh.close()
