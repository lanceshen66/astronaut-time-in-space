# -*- coding: utf-8 -*-
"""静默刷新入口：供 Windows 计划任务调用，不弹窗、不 pause，结果写日志。"""
import sys
import traceback
import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOG = ROOT / "data" / "refresh.log"
sys.path.insert(0, str(Path(__file__).resolve().parent))


def write(line):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(line, flush=True)


def main():
    ts = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
    write(f"=== {ts} 开始刷新 ===")
    try:
        from update_data import run
        p = run(force=True)
        m = p["meta"]
        write(f"OK  快照 {m['snapshotDate']} · 人类 {m['humanTotal']} / 全部 {m['rawTotal']} · 任务 {m['missionTotal']}")
        write("=== 刷新完成 ===\n")
        return 0
    except Exception as e:
        write(f"FAIL {e}")
        write(traceback.format_exc())
        write("=== 刷新失败（已有 data.js 保持不变）===\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
