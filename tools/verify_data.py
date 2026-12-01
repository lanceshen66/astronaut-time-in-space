#!/usr/bin/env python3
"""构建后硬校验：在轨人数、站别、航班一致性。

为什么需要这个脚本：2026-12-01 的线上事故是「神舟23 整组着陆」被当成
「所有人都回来了」，导致留守的朱杨柱被抹掉，中国空间站少了一个人。
这类错误肉眼很难发现（2 人 vs 3 人都说得通），必须在构建阶段用规则挡住。

用法：
    python tools/verify_data.py          # 校验 dashboard/data.js
    python tools/verify_data.py --quiet  # 只输出错误

退出码 0 = 通过，1 = 有硬错误（CI 会因此不提交、不发布）。
"""
from __future__ import annotations

import datetime
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
DASH = ROOT / "dashboard" / "data.js"
RAW = ROOT / "data" / "adb_raw.json"

KNOWN_STATIONS = {"中国空间站", "国际空间站", "其他/未定", "天宫空间站"}
errors: list[str] = []
warnings: list[str] = []


def load_data(path: pathlib.Path | None = None):
    text = (path or DASH).read_text(encoding="utf-8")
    return json.loads(text.split("=", 1)[1].strip().rstrip(";"))


def iso(v):
    if isinstance(v, dict):
        return v.get("utc") or v.get("date")
    return v if isinstance(v, str) and v.strip() else None


def dt(v):
    s = iso(v)
    if not s:
        return None
    try:
        d = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)


def main() -> int:
    quiet = "--quiet" in sys.argv
    target = DASH
    if "--file" in sys.argv:
        target = pathlib.Path(sys.argv[sys.argv.index("--file") + 1])
    now = datetime.datetime.now(datetime.timezone.utc)
    data = load_data(target)
    people = [a for a in data["astronauts"] if a.get("human")]
    in_space = [a for a in people if a.get("inSpace")]

    # 1) 计数自洽
    if data["meta"]["inSpaceTotal"] != len(in_space):
        errors.append(f"meta.inSpaceTotal={data['meta']['inSpaceTotal']} 与实际在轨 {len(in_space)} 人不一致")

    # 2) 每个在轨者都要有完整的当前航班
    for a in in_space:
        cf = a.get("currentFlight")
        if not cf:
            errors.append(f"{a['name']} 标在轨但没有当前航班")
            continue
        if not cf.get("l"):
            errors.append(f"{a['name']} 的当前航班缺发射时间")
        if cf.get("x"):
            errors.append(f"{a['name']} 的当前航班已有返回时刻 {cf['x']}，却仍标在轨")
        if not a.get("station"):
            errors.append(f"{a['name']} 标在轨但没有站别")
        if not a.get("activeSince"):
            errors.append(f"{a['name']} 标在轨但没有 activeSince（前端无法实时累加）")
        else:
            t = dt(a["activeSince"])
            if t is None:
                errors.append(f"{a['name']} 的 activeSince 无法解析：{a['activeSince']}")
            elif t > now + datetime.timedelta(days=1):
                errors.append(f"{a['name']} 的在轨起点在未来：{a['activeSince']}")

    # 3) 站别汇总必须等于在轨人数，且成员与站别一致
    by_station = {s["name"]: s for s in data["stations"]}
    counted = sum(len(s["crew"]) for s in data["stations"])
    if counted != len(in_space):
        errors.append(f"站别卡片合计 {counted} 人，但在轨 {len(in_space)} 人")
    seen = {}
    for s in data["stations"]:
        if not s["crew"]:
            errors.append(f"站点 {s['name']} 没有任何乘员")
        if s["name"] not in KNOWN_STATIONS:
            warnings.append(f"出现未登记的站别：{s['name']}")
        for aid in s["crew"]:
            if aid in seen:
                errors.append(f"{aid} 同时出现在 {seen[aid]} 和 {s['name']}")
            seen[aid] = s["name"]
            p = next((x for x in people if x["id"] == aid), None)
            if p is None:
                errors.append(f"站点 {s['name']} 引用了不存在的航天员 {aid}")
            elif p.get("station") != s["name"]:
                errors.append(f"{p['name']} 的 station={p.get('station')} 与卡片 {s['name']} 不一致")
    for a in in_space:
        if a["id"] not in seen:
            errors.append(f"{a['name']} 在轨但没被任何站点收录")

    # 4) 源数据级：整组着陆不能把留守的人一起抹掉
    if RAW.exists():
        raw = json.loads(RAW.read_text(encoding="utf-8"))
        flag = {a["id"]: a for a in people}
        launch_crew, land_crew = {}, {}
        for m in raw["missions"]:
            launch_crew[m["_id"]] = {x["_id"] for x in (m.get("astronauts") or []) if isinstance(x, dict)}
            land_crew[m["_id"]] = {x["_id"] for x in (m.get("landingCrew") or []) if isinstance(x, dict)}
        for m in raw["missions"]:
            lv, ld = iso(m.get("launchDate")), iso(m.get("landDate"))
            if not lv or not ld:
                continue
            t_land, t_launch = dt(ld), dt(lv)
            if not t_land or not t_launch or t_land > now:
                continue
            crew, back = launch_crew[m["_id"]], land_crew[m["_id"]]
            if not back or not (back & crew):
                continue  # 返回名单缺失或不可信，不做推断
            for aid in crew - back:
                p = flag.get(aid)
                if not p:
                    continue
                if (now - t_launch) > datetime.timedelta(days=500):
                    continue
                # 他若在这之后另有返回记录，已经下来了
                later = [f for f in p.get("flights") or []
                        if f.get("x") and f["x"] > ld]
                if later:
                    continue
                if not p.get("inSpace"):
                    errors.append(
                        f"{p['name']} 在 {m.get('name')} 的返回名单里没有他，但结果标为不在轨"
                        f"（这正是 2026-12-01 的 bug 类型）")

    if not quiet:
        print(f"快照 {data['meta']['snapshotDate']} | 在轨 {len(in_space)} 人 | "
              f"告警 {len(data['meta'].get('warnings') or [])} 条")
        for s in data["stations"]:
            names = []
            for aid in s["crew"]:
                p = next((x for x in people if x["id"] == aid), None)
                if p:
                    names.append(p.get("nameZh") or p["name"])
            print(f"  {s['name']}：{len(s['crew'])} 人 —— {'、'.join(names)}")

    for w in warnings:
        print(f"WARN {w}")
    for e in errors:
        print(f"FAIL {e}")
    if errors:
        print(f"\n校验失败：{len(errors)} 项硬错误")
        return 1
    if not quiet:
        print("校验通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
