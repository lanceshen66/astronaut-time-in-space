# -*- coding: utf-8 -*-
"""
下载航天员头像到 dashboard/avatars/（可选增强）

背景：头像原图在 Supercluster 的 Sanity CDN 上。本机在无代理环境下连不通
（curl 报 schannel 握手失败、Chrome 报 ERR_CONNECTION_RESET），所以看板默认
用「首字母 + 国籍色」的合成头像兜底；一旦你挂了代理/梯子，跑一次本脚本就能
把真人头像落到本地，之后彻底离线也能显示。

用法：
    python tools/fetch_avatars.py            # 只下缺的（默认）
    python tools/fetch_avatars.py --force    # 全部重下
    python tools/fetch_avatars.py --limit 20 # 先试 20 张看看通不通

脚本会走 curl，遵守 HTTPS_PROXY / HTTP_PROXY 环境变量。

注意：本机实测 curl 到 cdn.sanity.io 会被代理重置（schannel 握手失败），但 Chrome 能通
（走 QUIC/UDP）。若本脚本全部失败而浏览器里能看到人像，可用无头 Chrome 批量落盘：
    chrome --headless=new --remote-debugging-port=9222 --user-data-dir=<临时目录> about:blank
然后通过 CDP 在该页面里 fetch 图片转 base64 写盘（见 scripts 备注 / ADR-0006）。
本项目 dashboard/avatars/ 里已有的 791 个文件就是这么拿到的。
"""
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data" / "adb_raw.json"
OUT = ROOT / "dashboard" / "avatars"
PARAMS = "?w=200&h=200&fit=crop&auto=format"


def load():
    adb = json.loads(RAW.read_text(encoding="utf-8"))
    rows = []
    for a in adb["astronauts"]:
        if a.get("speciesGroup") != "human":
            continue
        url = ((a.get("image") or {}).get("asset") or {}).get("url") or ""
        if not url:
            continue
        rows.append((a["_id"], url + PARAMS))
    return rows


def _ext_of(head: bytes) -> str:
    """按文件头判断真实格式（源图 jpg/png 混用，不能写死扩展名）"""
    if head[:2] == b"\xff\xd8":
        return "jpg"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return ""


def _existing(aid):
    for ext in ("jpg", "png", "webp"):
        p = OUT / f"{aid}.{ext}"
        if p.exists() and p.stat().st_size > 800:
            return p
    return None


def one(item, force=False):
    aid, url = item
    if not force and _existing(aid):
        return aid, "cached"
    tmp = OUT / f"{aid}.part"
    for _ in range(3):
        subprocess.run(["curl", "-sL", "--max-time", "45", "-o", str(tmp), url], capture_output=True)
        if tmp.exists() and tmp.stat().st_size > 800:
            ext = _ext_of(tmp.read_bytes()[:16])
            if ext:
                tmp.replace(OUT / f"{aid}.{ext}")
                return aid, "ok"
    tmp.unlink(missing_ok=True)
    return aid, "fail"


def main():
    force = "--force" in sys.argv
    limit = 0
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    if not RAW.exists():
        print("缺少 data/adb_raw.json，请先跑 update_data.bat")
        sys.exit(1)
    OUT.mkdir(parents=True, exist_ok=True)
    rows = load()
    if limit:
        rows = rows[:limit]

    ok = cached = fail = 0
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = [ex.submit(one, r, force) for r in rows]
        for i, f in enumerate(as_completed(futs), 1):
            aid, st = f.result()
            if st == "ok":
                ok += 1
            elif st == "cached":
                cached += 1
            else:
                fail += 1
            if i % 50 == 0 or i == len(futs):
                print(f"  进度 {i}/{len(futs)}  新下载 {ok}  已有 {cached}  失败 {fail}", flush=True)

    print(f"\n完成：新下载 {ok}，已有 {cached}，失败 {fail}，目录 {OUT}")
    if ok:
        print("正在重建 data.js 让看板识别本地头像…")
        subprocess.run([sys.executable, str(ROOT / "tools" / "update_data.py"), "--build-only"])
        print("好了，刷新看板即可看到真人头像。")
    elif fail:
        print("全部失败：当前网络仍连不上 cdn.sanity.io。先挂代理再跑，或忽略（看板会继续用字母头像）。")


if __name__ == "__main__":
    main()
