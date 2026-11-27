# -*- coding: utf-8 -*-
"""
下载国旗 SVG 到 dashboard/flags/（一次性）

为什么要这么做：Windows 10/11 不带 emoji 国旗字体，🇺🇸 这类区域指示符
只会渲染成 "US" 两个字母，导致「国旗墙」变成「字母墙」。
改用本地 SVG 后，微信/Windows/任何浏览器离线都能显示真旗。

用法：python tools/fetch_flags.py
"""
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "dashboard" / "flags"
BASE = "https://fastly.jsdelivr.net/npm/flag-icons@7.2.3/flags/4x3/{}.svg"

# 数据里出现的 56 个国家 → ISO2；USSR/Czechoslovakia/Unknown 无现行国旗，前端用符号兜底
NATIONS = {
    "Afghanistan": "af", "Antigua and Barbuda": "ag", "Australia": "au", "Austria": "at",
    "Belarus": "by", "Belgium": "be", "Brazil": "br", "Bulgaria": "bg", "Canada": "ca",
    "China": "cn", "Cuba": "cu", "Denmark": "dk", "EU": "eu", "Egypt": "eg", "France": "fr",
    "Germany": "de", "Hungary": "hu", "India": "in", "Iran": "ir", "Israel": "il",
    "Italy": "it", "Japan": "jp", "Kazakhstan": "kz", "Malaysia": "my", "Malta": "mt",
    "Mexico": "mx", "Mongolia": "mn", "Netherlands": "nl", "New Zealand": "nz",
    "Norway": "no", "PR": "pr", "Pakistan": "pk", "Panama": "pa", "Poland": "pl",
    "Portugal": "pt", "Romania": "ro", "Russia": "ru", "Saint Kitts and Nevis": "kn",
    "Saudi Arabia": "sa", "Singapore": "sg", "Slovakia": "sk", "South Africa": "za",
    "South Korea": "kr", "Spain": "es", "Sweden": "se", "Switzerland": "ch",
    "Syria": "sy", "Turkey": "tr", "UAE": "ae", "UK": "gb", "USA": "us",
    "Ukraine": "ua", "Vietnam": "vn",
}


def one(code):
    dst = OUT / f"{code}.svg"
    if dst.exists() and dst.stat().st_size > 120 and dst.read_bytes()[:4] == b"<svg":
        return code, True, "cached"
    for _ in range(3):
        subprocess.run(["curl", "-sL", "--max-time", "40", BASE.format(code), "-o", str(dst)],
                       capture_output=True)
        if dst.exists() and dst.stat().st_size > 120 and dst.read_bytes()[:4] == b"<svg":
            return code, True, f"{dst.stat().st_size}B"
    return code, False, dst.stat().st_size if dst.exists() else 0


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    codes = sorted(set(NATIONS.values()))
    ok, bad = [], []
    with ThreadPoolExecutor(max_workers=8) as ex:
        for f in as_completed([ex.submit(one, c) for c in codes]):
            c, good, info = f.result()
            (ok if good else bad).append(c)
            if not good:
                print(f"FAIL {c} {info}")
    print(f"国旗 SVG: 成功 {len(ok)} / {len(codes)}，目录 {OUT}")
    if bad:
        print("失败代码:", bad)
        sys.exit(1)


if __name__ == "__main__":
    main()
