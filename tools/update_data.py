# -*- coding: utf-8 -*-
"""
spacetime统计 —— 数据刷新与构建管道

职责：
  1. 分段并发下载 Supercluster ADB 全量数据（逐段校验字节数，规避本机静默截断）
  2. 抓取页面内联的 nations / crafts / agencies 查找表
  3. join 引用、清洗脏值、计算派生字段
  4. 输出 dashboard/data.js（window.ADB = ...），供离线看板 <script> 加载

用法：
  python tools/update_data.py            # 完整刷新
  python tools/update_data.py --build-only   # 只重建（用已有 raw 数据，不联网）

也可被 serve.py 调用：from update_data import run; run()
"""
import json
import os
import re
import sys
import subprocess
import datetime
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DASH = ROOT / "dashboard"
RAW = DATA / "adb_raw.json"
LOOKUPS = DATA / "lookups.json"
META = DATA / "meta.json"
OUT = DASH / "data.js"
NAMES_ZH = DATA / "names_zh.json"
AVATARS = DASH / "avatars"
SANITY_PARAMS = "?w=200&h=200&fit=crop&auto=format"

URL = "https://supercluster-iadb.s3.us-east-2.amazonaws.com/adb_mobile.json"
PAGE = "https://supercluster.com/astronauts"
TMP = Path(os.environ.get("TEMP", "/tmp")) / "spacetime_parts"
SEGMENTS = 16
WORKERS = 8


def log(msg):
    print(msg, flush=True)


def _curl(args, timeout=180):
    return subprocess.run(["curl", "-sL", "--max-time", str(timeout)] + args,
                          capture_output=True)


# ---------------------------------------------------------------- 下载原始 ADB
def fetch_raw():
    head = _curl(["-I", URL], 40).stdout.decode("utf-8", "ignore")
    m = re.search(r"content-length:\s*(\d+)", head, re.I)
    if not m:
        raise RuntimeError("无法获取 Content-Length，请检查网络")
    total = int(m.group(1))
    lm = re.search(r"last-modified:\s*(.+)", head, re.I)
    last_modified = lm.group(1).strip() if lm else ""
    log(f"[1/4] 源文件 {total:,} 字节，Last-Modified: {last_modified}")

    TMP.mkdir(parents=True, exist_ok=True)
    seg_size = (total + SEGMENTS - 1) // SEGMENTS
    ranges = [(i, i * seg_size, min((i + 1) * seg_size - 1, total - 1))
              for i in range(SEGMENTS)]

    def one(args):
        i, s, e = args
        path = TMP / f"p{i:02d}"
        want = e - s + 1
        for _ in range(5):
            if path.exists() and path.stat().st_size == want:
                return i, True, want
            _curl(["-r", f"{s}-{e}", URL, "-o", str(path)])
            if path.exists() and path.stat().st_size == want:
                return i, True, want
        return i, False, path.stat().st_size if path.exists() else -1

    ok = {}
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futs = [ex.submit(one, a) for a in ranges]
        for f in as_completed(futs):
            i, good, _ = f.result()
            ok[i] = good
    bad = [k for k, v in ok.items() if not v]
    if bad:
        # 清掉失败分片，下次重下
        for i in bad:
            (TMP / f"p{i:02d}").unlink(missing_ok=True)
        raise RuntimeError(f"分片下载失败: {bad}，请重跑")

    buf = bytearray()
    for i in range(SEGMENTS):
        buf.extend((TMP / f"p{i:02d}").read_bytes())
    if len(buf) != total:
        raise RuntimeError(f"合并后长度 {len(buf)} != {total}")
    raw = json.loads(buf.decode("utf-8"))
    if not isinstance(raw, dict) or "astronauts" not in raw:
        raise RuntimeError("JSON 结构异常")
    DATA.mkdir(parents=True, exist_ok=True)
    RAW.write_bytes(bytes(buf))
    log(f"[1/4] OK  {len(raw['astronauts'])} 位航天员 / {len(raw['missions'])} 个任务")
    return last_modified


# ---------------------------------------------------------------- 抓取查找表
def fetch_lookups():
    log("[2/4] 抓取 nations / crafts / agencies 查找表")
    pr = _curl([PAGE], 60)
    html = pr.stdout.decode("utf-8", "ignore")
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>',
                  html, re.S)
    if not m:
        # 区分两种降级：网络不通（常见，源站走 Cloudflare） vs 页面改版
        if LOOKUPS.exists():
            if pr.returncode != 0:
                log(f"     源站不可达（curl 退出码 {pr.returncode}），复用已有 lookups.json")
            else:
                log("     页面无内联数据（可能已改版），复用已有 lookups.json")
            return json.loads(LOOKUPS.read_text(encoding="utf-8"))
        raise RuntimeError("无法解析页面内联数据，且无本地查找表缓存")
    pp = json.loads(m.group(1))["props"]["pageProps"]
    keys = ["agencies", "nations", "crafts", "awardTypes"]
    lk = {k: pp.get(k, []) for k in keys}
    if not lk["nations"]:
        raise RuntimeError("页面内联数据缺少 nations")
    LOOKUPS.write_text(json.dumps(lk, ensure_ascii=False), encoding="utf-8")
    log(f"     nations={len(lk['nations'])} crafts={len(lk['crafts'])} agencies={len(lk['agencies'])}")
    return lk


# ---------------------------------------------------------------- 构建
def _year(v):
    """从 richDate / 字符串里抽 4 位年份"""
    if isinstance(v, dict):
        v = v.get("utc") or v.get("local") or ""
    if not isinstance(v, str):
        return None
    m = re.search(r"((?:19|20)\d{2})", v)
    return int(m.group(1)) if m else None


def _name_of(ref, table, field):
    if not isinstance(ref, dict):
        return None
    return table.get(ref.get("_id"), {}).get(field)


# 任务系列的中文译名（只翻能确定的主流系列，其余保持原名）
SERIES_ZH = {"Apollo": "阿波罗", "Gemini": "双子星", "Mercury": "水星",
             "Vostok": "东方号", "Voskhod": "上升号", "New Shepard": "新谢泼德",
             "SpaceShipTwo": "太空船二号", "SpaceShipOne": "太空船一号",
             "Starliner": "星际客机", "Orion": "猎户座", "X-15": "X-15"}

# 站别推定：数据源没有 station 字段，只能按飞船归属推定
STATION_BY_CRAFT = {"Shenzhou": "中国空间站", "Soyuz": "国际空间站", "Crew Dragon": "国际空间站"}
STATION_ORDER = ["中国空间站", "国际空间站", "其他/未定"]


def _mission_label(name, series, number):
    """返回 (中文标签, 英文标签)。中英并列展示，如 ('神舟23', 'Shenzhou-23')。"""
    nm = (name or "").strip()
    num = str(number).strip() if number not in (None, "") else ""
    if series == "Shenzhou":
        zh = f"神舟{num}" if num.isdigit() else nm
    elif series == "Soyuz":
        tail = num or re.sub(r"^Soyuz\s*", "", nm)
        zh = f"联盟{tail}"
    elif series == "Commercial Crew":
        zh = f"龙飞船{num}" if num else nm
    elif series == "Space Shuttle":
        m = re.match(r"(STS-[\w-]+)", nm)
        zh = f"航天飞机{m.group(1)}" if m else nm
    elif series in SERIES_ZH:
        zh = f"{SERIES_ZH[series]}{num}" if num else nm
    else:
        zh = nm or (series or "其他任务")
    return zh, nm


def build(last_modified=""):
    log("[3/4] join 引用 + 清洗 + 计算派生字段")
    adb = json.loads(RAW.read_text(encoding="utf-8"))
    if not LOOKUPS.exists():
        raise RuntimeError("缺少 data/lookups.json，请先跑一次完整刷新（不带 --build-only）")
    lk = json.loads(LOOKUPS.read_text(encoding="utf-8"))

    zh_names, zh_skip = {}, set()
    if NAMES_ZH.exists():
        try:
            _zh = json.loads(NAMES_ZH.read_text(encoding="utf-8"))
            zh_names = _zh.get("names", {})
            zh_skip = set(_zh.get("_not_taikonaut", []))
        except Exception:
            log("     ⚠ data/names_zh.json 解析失败，中文名降级为拼音")

    NATION = {n["_id"]: (n.get("abbreviatedName") or n.get("name") or "?") for n in lk["nations"]}
    NATION_FULL = {n["_id"]: (n.get("name") or n.get("abbreviatedName") or "?") for n in lk["nations"]}
    CRAFT = {c["_id"]: c.get("title") for c in lk["crafts"] if c.get("title")}
    AGENCY = {a["_id"]: a.get("name") for a in lk["agencies"] if a.get("name")}

    MISSION = {m["_id"]: m for m in adb["missions"]}

    # ── 逐人在轨事件流 ────────────────────────────────────────────
    # 在轨不是「任务是否着陆」的整组属性：乘组会分乘不同飞船返回。
    # 实例：神舟23 上去 3 人（朱杨柱/张智远/黎家盈），返回名单只有 2 人 + 1 名
    # 换乘返回的泽尚，朱杨柱留在站上等下一班 —— 按任务整组判会把他误判为已着陆。
    # 所以按「人」建事件：发射取任务 astronauts，返回优先取 landingCrew；
    # landingCrew 为空时才视为全体乘员随船返回。最后一条事件是发射 = 在轨。
    def _iso(v):
        if isinstance(v, dict):
            return v.get("utc") or v.get("date")
        return v if isinstance(v, str) and v.strip() else None

    def _dt(v):
        s = _iso(v)
        if not s:
            return None
        try:
            d = datetime.datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        except ValueError:
            return None
        return d if d.tzinfo else d.replace(tzinfo=datetime.timezone.utc)

    LAUNCH_CREW, RETURN_EVENT = {}, {}
    for _m in adb["missions"]:
        _mid = _m["_id"]
        _crew = {x["_id"] for x in (_m.get("astronauts") or []) if isinstance(x, dict)}
        LAUNCH_CREW[_mid] = _crew
        _ld = _iso(_m.get("landDate"))
        if not _ld:
            continue
        _landed = {x["_id"] for x in (_m.get("landingCrew") or []) if isinstance(x, dict)} or _crew
        for _aid in _landed:
            RETURN_EVENT.setdefault(_aid, []).append(_ld)
    for _v in RETURN_EVENT.values():
        _v.sort()
    NOW_PREFIX = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")

    # 「留守在轨」名单：任务已着陆、返回名单非空、但名单里没有他。
    # 这说明他是换乘别的飞船返回、或者留在站上等下一班（神舟23 的朱杨柱就是后者）。
    # 只在返回名单确实包含该任务发射乘员时才认，避免源站填了半截名单造成误判。
    STAYED_UP = {}
    _now = datetime.datetime.now(datetime.timezone.utc)
    for _m in adb["missions"]:
        _ld = _iso(_m.get("landDate"))
        _lv = _iso(_m.get("launchDate"))
        if not _ld or not _lv:
            continue
        _dtl = _dt(_ld)
        _dtv = _dt(_lv)
        if not _dtl or not _dtv or _dtl > _now:
            continue
        if (_now - _dtv) > datetime.timedelta(days=500):
            continue
        _crew = {x["_id"] for x in (_m.get("astronauts") or []) if isinstance(x, dict)}
        _back = {x["_id"] for x in (_m.get("landingCrew") or []) if isinstance(x, dict)}
        if not _back or not (_back & _crew):
            continue
        for _aid in _crew - _back:
            # 他若在这之后另有返回记录，说明已经下来了，不算留守
            if any(r > _ld for r in RETURN_EVENT.get(_aid, ())):
                continue
            STAYED_UP[_aid] = (_ld, _m["_id"])

    # 头像文件名索引：小写 stem → 实际文件名（跨平台大小写差异见下方注释）
    avatar_index = {}
    if AVATARS.exists():
        for p in AVATARS.iterdir():
            if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
                avatar_index.setdefault(p.stem.lower(), p.name)

    # 未命中引用自检：源站新增国家/飞船而本地查找表未更新时，名字会静默变成占位名
    miss_nation = {x.get("_id") for a in adb["astronauts"] if a.get("speciesGroup") == "human"
                   for x in (a.get("nations") or []) if isinstance(x, dict)} - set(NATION)
    miss_craft = {c.get("_id") for m in adb["missions"] for c in (m.get("spacecrafts") or [])
                  if isinstance(c, dict)} - set(CRAFT)
    if miss_nation or miss_craft:
        log(f"     ⚠ 查找表未覆盖引用：国籍 {len(miss_nation)} 个 / 飞船 {len(miss_craft)} 个"
            f" —— 这些名字会显示为占位，建议网络通畅时重跑完整刷新")

    def mission_info(mid):
        m = MISSION.get(mid)
        if not m:
            return None
        series = m.get("seriesName") or m.get("name") or "其他任务"
        crafts = []
        for c in (m.get("spacecrafts") or []):
            t = _name_of(c, {}, "title") or CRAFT.get(c.get("_id") if isinstance(c, dict) else None)
            if t and t not in crafts:
                crafts.append(t)
        y = _year(m.get("launchDate")) or _year(m.get("vagueLaunchDate"))
        # launchDate 是 {utc:...}，vagueLaunchDate 是纯日期字符串，两种都要接住
        launch = None
        v = m.get("launchDate")
        if isinstance(v, dict) and v.get("utc"):
            launch = v["utc"]
        if not launch:
            v = m.get("vagueLaunchDate")
            if isinstance(v, str) and v.strip():
                launch = v.strip()
            elif isinstance(v, dict):
                launch = v.get("utc") or v.get("date")
        zh, en = _mission_label(m.get("name"), series, m.get("seriesNumber"))
        # 着陆时间：任务表里唯一权威的「这趟回来了」信号，比乘员的 inSpace 标记可靠。
        # 注意源站会边编辑边发布，landDate 可能是只有 offset/timezone 没有 utc 的半成品，
        # 这种情况按「未着陆」处理并记入自检，不能当成已返回。
        land_raw = m.get("landDate")
        if isinstance(land_raw, dict):
            land = land_raw.get("utc")
        elif isinstance(land_raw, str):
            land = land_raw
        else:
            land = None
        land_partial = bool(land_raw) and not land
        return {"series": series, "name": m.get("name") or series,
                "crafts": crafts, "year": y, "launch": launch, "land": land,
                "land_partial": land_partial, "zh": zh, "en": en}

    records, nations, crafts, agencies, series_all, decades = [], set(), set(), set(), set(), set()
    for a in adb["astronauts"]:
        human = a.get("speciesGroup") == "human"
        ns = [NATION.get(x.get("_id")) for x in (a.get("nations") or []) if isinstance(x, dict)]
        ns = [x for x in ns if x]
        primary = ns[0] if ns else "未知"
        full = NATION_FULL.get((a.get("nations") or [{}])[0].get("_id"), primary) if a.get("nations") else primary
        ags = [AGENCY.get(x.get("_id")) for x in (a.get("agencies") or []) if isinstance(x, dict)]
        ags = [x for x in ags if x]

        aid = a.get("_id") or ""
        mids = [x.get("_id") for x in (a.get("missions") or []) if isinstance(x, dict)]
        # 只把「本人是发射乘员」的任务算作航班。仅出现在 landingCrew 里的任务
        # （换乘别人的飞船返回）不是他的一次飞行，不能拿来推定在轨。
        launch_mids = [mid for mid in mids if aid in LAUNCH_CREW.get(mid, ())]
        if not launch_mids:
            launch_mids = mids  # 兜底：源站未填 astronauts 时退回 missions
        pairs = [(mid, mission_info(mid)) for mid in launch_mids]
        pairs = [(mid, i) for mid, i in pairs if i]
        pairs.sort(key=lambda t: str(t[1].get("launch") or t[1].get("year") or ""))
        infos = [i for _, i in pairs]
        ms, cs, years = [], [], []
        for i in infos:
            if i["series"] not in ms:
                ms.append(i["series"])
            for c in i["crafts"]:
                if c not in cs:
                    cs.append(c)
            if i["year"]:
                years.append(i["year"])
        first_year = min(years) if years else _year(a.get("lastLaunchDate"))

        # 航班级序列（按发射时间升序），用于榜单标签与在轨站别推定。
        # x = 本人从这一班返回的时刻（不是任务的着陆时刻）。
        flights = [{"zh": i["zh"], "en": i["en"], "s": i["series"],
                    "c": i["crafts"][0] if i["crafts"] else None, "l": i["launch"],
                    "x": None}
                   for _, i in pairs]
        flight_by_mid = {mid: f for (mid, _), f in zip(pairs, flights)}
        for rd in RETURN_EVENT.get(aid, ()):
            cand = [f for f in flights if f.get("l") and f["l"] <= rd]
            if cand:
                cand[-1]["x"] = rd

        mins = a.get("totalMinutesInSpace")
        mins = mins if isinstance(mins, (int, float)) and mins > 0 else 0
        eva_sec = a.get("totalSecondsSpacewalking") or 0
        eva_cnt = a.get("spacewalkCount") or 0
        if not isinstance(eva_sec, (int, float)):
            eva_sec = 0
        if not isinstance(eva_cnt, (int, float)):
            eva_cnt = 0

        # 中文名：只认人工核对表，查不到就是 None（前端保留拼音 + 标注待补）
        nm_clean = (a.get("name") or "").strip()
        name_zh = zh_names.get(nm_clean)
        name_pending = bool(name_zh is None and human and "China" in ns
                            and nm_clean not in zh_skip
                            and not nm_clean.lower().startswith("unknown"))

        # ── 在轨判定 ────────────────────────────────────────────────
        # 基线用源站 inSpace：历史任务大多只有年份或没有精确着陆时刻，全量按事件流
        # 反推会把数百人误判成在轨。只对两类「可证伪」的情况做校正：
        #   A. 标在轨，但本人已有明确返回记录、且晚于本次发射 → 已返回
        #   B. 标不在轨，但所在任务已着陆、返回名单非空且明确没有他 → 留守在轨
        # B 就是神舟23：上去 3 人、回来 2 人（外加 1 名换乘），朱杨柱留在站上。
        in_space = bool(a.get("inSpace"))
        landed_at, cur_flight, station, active_utc = None, None, None, None
        last = flights[-1] if flights else None

        if in_space:
            recent = last
            if recent:
                cur_flight = recent
                active_utc = recent.get("l")
                station = STATION_BY_CRAFT.get(recent.get("c")) or "其他/未定"
            act = a.get("lastActiveLaunchDate")
            act_utc = act.get("utc") if isinstance(act, dict) else None
            if act_utc and flights:
                same = [f for f in flights if f.get("l") and f["l"][:10] == act_utc[:10]]
                cur_flight = same[-1] if same else cur_flight
                if cur_flight:
                    active_utc = cur_flight.get("l")
                    station = STATION_BY_CRAFT.get(cur_flight.get("c")) or "其他/未定"
            back = RETURN_EVENT.get(aid, ())
            if back and active_utc and back[-1] >= active_utc:
                in_space, landed_at = False, back[-1]
                cur_flight, station = None, None
        elif aid in STAYED_UP:
            ld, mid = STAYED_UP[aid]
            f = flight_by_mid.get(mid)
            if f and f.get("l") and f["l"][:19] <= NOW_PREFIX:
                in_space, cur_flight = True, f
                active_utc = f["l"]
                station = STATION_BY_CRAFT.get(f.get("c")) or "其他/未定"

        # 头像：优先本地缓存（dashboard/avatars/<id>.*），否则给 CDN 原图 + 缩放参数
        # 源图的文件名大小写和 id 不一定一致（561 张含大写），而 Linux 文件系统区分大小写，
        # 所以必须建一次小写索引来查；否则本地 Windows 全命中、CI 里会静默少 7 张。
        fname = avatar_index.get(aid.lower()) if aid else None
        local_av = f"avatars/{fname}" if fname else None
        remote_av = ((a.get("image") or {}).get("asset") or {}).get("url") or ""
        if remote_av:
            sep = "&" if "?" in remote_av else "?"
            remote_av = remote_av + SANITY_PARAMS.replace("?", sep, 1)

        rec = {
            "id": aid,
            "name": a.get("name") or f"{a.get('firstName','')} {a.get('lastName','')}".strip(),
            "nameZh": name_zh,
            "namePending": name_pending,
            "first": a.get("firstName") or "",
            "last": a.get("lastName") or "",
            "human": human,
            "species": a.get("species") or "",
            "gender": a.get("gender") or "unknown",
            "nations": ns,
            "nation": primary,
            "nationFull": full,
            "agencies": ags,
            "missions": ms,
            "crafts": cs,
            "flights": flights,
            "currentFlight": cur_flight,
            "station": station,
            "avatar": local_av,
            "avatarUrl": remote_av,
            "minutes": round(mins, 1),
            "days": round(mins / 1440, 2),
            "evaCount": int(eva_cnt),
            "evaHours": round(eva_sec / 3600, 2),
            "inSpace": in_space,
            "landedAt": landed_at,
            "activeSince": active_utc,
            "firstYear": first_year,
            "lastLaunch": (a.get("lastLaunchDate") or {}).get("utc") if isinstance(a.get("lastLaunchDate"), dict) else None,
            "birth": a.get("birthdate"),
            "death": a.get("deathdate"),
            "missionCount": len(infos),
            "overallNumber": a.get("overallNumber"),
            "bio": (a.get("overview") or a.get("bio") or ""),
        }
        if isinstance(rec["bio"], str) and len(rec["bio"]) > 400:
            rec["bio"] = rec["bio"][:400] + "…"
        records.append(rec)
        if human:
            nations.update(ns)
            crafts.update(cs)
            agencies.update(ags)
            series_all.update(ms)
            if first_year:
                decades.add((first_year // 10) * 10)

    # 快照日期：优先源站 Last-Modified，否则今天
    snap = ""
    if last_modified:
        try:
            import email.utils
            snap = email.utils.parsedate_to_datetime(last_modified).date().isoformat()
        except Exception:
            pass
    if not snap and META.exists():
        try:
            snap = json.loads(META.read_text(encoding="utf-8")).get("snapshotDate", "")
        except Exception:
            pass
    if not snap:
        snap = datetime.date.today().isoformat()

    # 在轨站别汇总（供「在轨实时」面板直接消费；站别由飞船推定）
    st_map = {}
    for r in records:
        if r["human"] and r["inSpace"] and r.get("station"):
            st = st_map.setdefault(r["station"],
                                   {"name": r["station"], "crew": [], "vehicles": [], "crafts": []})
            st["crew"].append(r["id"])
            cf = r.get("currentFlight") or {}
            if cf.get("en") and cf["en"] not in st["vehicles"]:
                st["vehicles"].append(cf["en"])
            if cf.get("c") and cf["c"] not in st["crafts"]:
                st["crafts"].append(cf["c"])
    stations = [st_map[k] for k in STATION_ORDER if k in st_map]

    # 源数据自检：在轨状态是「逐人事件流」推出来的，与源站 inSpace 标记互为交叉验证。
    # 不自洽之处写进 meta.warnings，界面角标上能看见，而不是悄悄按某一种口径渲染。
    warnings, swaps = [], []
    flag = {r["id"]: r for r in records}

    for m in adb["missions"]:
        ld = m.get("landDate")
        if ld and not (ld.get("utc") if isinstance(ld, dict) else ld):
            warnings.append(f"{m.get('name')} 的 landDate 只有时区没有时刻（源站疑似正在编辑），"
                            f"按未着陆处理")

    # 换乘返回（上去一班、回来另一班）不是错误，但值得在构建日志里显式说明
    for m in adb["missions"]:
        crew = {x["_id"] for x in (m.get("astronauts") or []) if isinstance(x, dict)}
        back = {x["_id"] for x in (m.get("landingCrew") or []) if isinstance(x, dict)}
        for aid in sorted(back - crew):
            if aid in flag:
                swaps.append(f"{flag[aid]['name']} 乘 {m.get('name')} 返回（非该任务发射乘员）")

    # 源站标记 vs 派生结果
    src_in = {a["_id"]: bool(a.get("inSpace")) for a in adb["astronauts"]}
    for r in records:
        if not r["human"]:
            continue
        src = src_in.get(r["id"])
        if src is None or src == r["inSpace"]:
            continue
        if src and not r["inSpace"]:
            warnings.append(f"{r['name']}：源站标在轨，但其最后一班已有本人返回记录"
                            f"（{r['landedAt'][:10] if r.get('landedAt') else '未知日期'}）—— 按已返回处理")
        else:
            warnings.append(f"{r['name']}：源站标不在轨，但最后一班"
                            f"（{(r.get('currentFlight') or {}).get('zh') or '未知任务'}）没有本人返回记录"
                            f"—— 按在轨处理")

    # 长时间没有着陆记录的在轨判定，属于源站数据缺口，不能默默当在轨
    now_dt = datetime.datetime.now(datetime.timezone.utc)
    for r in records:
        if not r["human"] or not r["inSpace"] or not r.get("activeSince"):
            continue
        since = _dt(r["activeSince"])
        if not since:
            continue
        if (now_dt - since) > datetime.timedelta(days=400):
            warnings.append(f"{r['name']} 的在轨起点是 {r['activeSince'][:10]}（超过 400 天），"
                            f"源站缺着陆记录 —— 建议人工核对")

    # 整组都已返回、任务却仍标记「未着陆」，会让人以为还有人在天上
    for m in adb["missions"]:
        crew = {x["_id"] for x in (m.get("astronauts") or []) if isinstance(x, dict)}
        if not crew or _iso(m.get("landDate")):
            continue
        lv = _iso(m.get("launchDate"))
        if not lv or lv[:19] > NOW_PREFIX:
            continue
        if all(flag.get(c, {}).get("landedAt") for c in crew if c in flag):
            warnings.append(f"{m.get('name')} 未填 landDate，但乘组已全部有返回记录 —— 源站待补")

    if swaps:
        log(f"     ℹ 换乘返回 {len(swaps)} 例（按本人返回记录判定，不整组下调）：")
        for s in swaps:
            log(f"       - {s}")
    if warnings:
        log(f"     ⚠ 源数据自检发现 {len(warnings)} 处不一致：")
        for w in warnings:
            log(f"       - {w}")

    payload = {
        "meta": {
            "snapshotDate": snap,
            "generatedAt": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "source": URL,
            "rawTotal": len(records),
            "humanTotal": sum(1 for r in records if r["human"]),
            "missionTotal": len(adb["missions"]),
            "humanWithAvatar": sum(1 for r in records if r["human"] and r["avatar"]),
            "humanWithZh": sum(1 for r in records if r["human"] and r["nameZh"]),
            "inSpaceTotal": sum(1 for r in records if r["human"] and r["inSpace"]),
            "landedCorrected": sum(1 for r in records if r["human"] and not r["inSpace"]
                                   and src_in.get(r["id"]) is True),
            "crewSwaps": len(swaps),
            "warnings": warnings,
        },
        "dimensions": {
            "nations": sorted(nations),
            "crafts": sorted(crafts),
            "agencies": sorted(agencies),
            "missions": sorted(series_all),
            "decades": sorted(decades),
            "genders": ["male", "female", "none", "unknown"],
            "status": ["在轨中", "不在轨"],
        },
        "astronauts": records,
        "stations": stations,
    }
    DASH.mkdir(parents=True, exist_ok=True)
    OUT.write_text("window.ADB = " + json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + ";\n",
                   encoding="utf-8")
    META.write_text(json.dumps(payload["meta"], ensure_ascii=False, indent=2), encoding="utf-8")
    log(f"[4/4] 输出 {OUT.name}  {OUT.stat().st_size:,} 字节")
    log(f"      人类 {payload['meta']['humanTotal']} / 全部 {payload['meta']['rawTotal']}，"
        f"国籍 {len(nations)}，飞船 {len(crafts)}，机构 {len(agencies)}，任务系列 {len(series_all)}")
    return payload


def run(force=True):
    lm = ""
    if force:
        lm = fetch_raw()
        fetch_lookups()
    return build(lm)


if __name__ == "__main__":
    try:
        run(force="--build-only" not in sys.argv)
        log("刷新完成。")
    except Exception as e:
        log(f"刷新失败：{e}")
        log("（已有 data.js 保持不变，可安全继续使用）")
        sys.exit(1)
