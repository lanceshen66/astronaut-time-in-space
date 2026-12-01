# SPACETIME · 全球航天员在轨时长看板

把「人类在太空待了多久」这件事做成一块可交互的任务控制台：**798 位航天员、549 次任务、累计 77,000+ 人天**，支持按国籍、任务系列、飞船、机构、在轨状态、性别、首飞年代多维度**多选**筛选，10 张统计图联动。

参考了 [supercluster.com/astronauts](https://supercluster.com/astronauts) 的数据与信息组织方式，但补上了它没有的两件事：**多选筛选** 和 **可聚合的统计图**。

![看板预览](docs/preview.png)

> 在线演示：<https://lanceshen66.github.io/astronaut-time-in-space/>
> （静态快照，只读；筛选与图表全部可用，数据更新需本地运行脚本）

---

## 它能回答什么

- **谁在太空待得最久？** 累计生涯时长 TOP 20，带国旗、当前/末次任务、头像，可切换时长 / EVA / 任务数三种排序口径。
- **现在天上都有谁？** 按空间站分组的实时在轨卡片：国际空间站 / 中国空间站 / 其他，含飞船号、发射时间、已驻留天数。
- **哪些国家、哪些机构把人送上天？** 国籍 TOP 15、机构 treemap、可点击的国旗墙。
- **航天史的时间节奏？** 首飞年份 × 累计人天、逐年代上天人数。
- **任务越多就一定待得越久吗？** 任务数 × 累计时长气泡图，以及性别构成、在轨状态、EVA 排行、飞船使用人次。

所有图表都跟随筛选实时重绘；底部名录可按姓名/中文名搜索、分页查看，含头像列。

## 技术特征

| | |
|---|---|
| 前端 | 原生 JS + CSS，无构建步骤；ECharts 5.5.1 本地化（不依赖 CDN） |
| 数据管道 | Python 3.9+ 标准库 + 系统 `curl`，零第三方依赖 |
| 交付形态 | 离线优先：双击 `dashboard/index.html` 即可用（`file://` 无需起服务） |
| 刷新 | 一键脚本 / 本地代理页面按钮 / Windows 每日计划任务，三条路径任选 |
| 快照 | 全部数据编译进 `dashboard/data.js`，规避 `file://` 下的 CORS 限制 |

## 快速开始

```bash
git clone https://github.com/lanceshen66/astronaut-time-in-space.git
cd astronaut-time-in-space
```

**方式一 · 直接打开（最简单）**

双击 `dashboard/index.html`。所有数据已内置，完全离线可用。
此时页面上的「更新数据」按钮会置灰并提示如何刷新。

**方式二 · 本地服务（页面内可刷新）**

```bash
python tools/serve.py          # → http://localhost:8765
```

以 `http://` 打开后，「更新数据」按钮会 POST 到 `/api/refresh`，由服务端发起下载，绕过源站未开放 CORS 的限制。

**刷新数据快照**

```bash
python tools/update_data.py              # 完整刷新：下载 + 重建
python tools/update_data.py --build-only # 只重建（复用本地 data/adb_raw.json，不联网）
```

Windows 上也可以直接双击 `update_data.bat`。

> `data/adb_raw.json` 是可再生的本地缓存，不入库（6.4 MB 且天天变，会让 git 历史膨胀）。
> 首次拿到仓库时它不存在，跑一次完整刷新即可；`--build-only` 要先有这份缓存。

**自动刷新：不用管，GitHub 每天帮你跑**

仓库自带 [`.github/workflows/refresh.yml`](.github/workflows/refresh.yml)，每天北京时间 09:00 抓一次源数据。
只有数据真的变了（返航、新任务、新乘组）才会产生提交，Pages 随之重建，在线演示自动更新。
也可以在 Actions 页面手动点 `Run workflow` 立刻刷一次。

> 注意：GitHub 会在仓库连续 60 天没有任何提交后自动暂停定时任务。真暂停了会发邮件，去 Actions 里点一下 Enable 即可恢复。

**本地每日刷新（可选，仅 Windows）**

```bat
install_daily_task.bat     :: 注册每天 09:00 的计划任务，日志写 data\refresh.log
uninstall_daily_task.bat   :: 卸载
```

计划任务在本机执行，电脑关机/休眠会漏跑；漏跑后双击一次 `update_data.bat` 即可补齐。

## 数据口径

口径都写在 [`CONTEXT.md`](CONTEXT.md)（术语表）和 [`docs/adr/`](docs/adr/)（8 份决策记录）里，这里列关键几条——**看数之前先看这几条，否则容易误读**：

- **统计单位是人，不是任务。** 「累计生涯时长」= 该航天员全部任务在轨时长之和；跨多国籍、多任务只计一次，各国之和等于总人数。
- **在轨者按当天实时累加。** `inSpace == true` 的人，时长从末次发射时刻算到今天，明天打开会更长——所以顶部「累计人天」每天都会变，这不是 bug。
- **只统计人类。** 源数据 1139 条记录里有 341 条是狗、鼠、果蝇、机器人等，默认全部排除，只留 `speciesGroup == "human"` 的 798 条。
- **在轨状态看「返回名单」，不看任务是否着陆。** 乘组会分乘不同飞船回来：神舟23 上去 3 人，返回名单只有 2 人 + 1 名换乘的，留守的朱杨柱仍在轨。所以判据是「本人是否在该任务的 `landingCrew` 里」；源站 `inSpace` 标记只作基线，出现硬证据时做双向校正。构建后由 `tools/verify_data.py` 硬校验，不通过就不发布。见 [ADR-0008](docs/adr/0008-in-space-by-landing-crew.md)（取代 ADR-0007）。
- **筛选是「组内 OR、组间 AND」。** 国籍里勾美国+俄罗斯 = 美或俄；再勾飞船 = 且。
- **国籍多值。** 38 人有双重国籍：筛选时任一国籍命中即可，分组统计取第一国籍 `primaryNation`，避免重复计数。
- **站别是推定值。** 源数据没有空间站字段，只能按当前乘次的飞船推：神舟 → 中国空间站；联盟 / 龙飞船 → 国际空间站；其余归「其他/未定」。见 [ADR-0005](docs/adr/0005-station-inference.md)。
- **中文名只收录确认过的。** 34 条含中国国籍的记录里只有 28 位能查到官方汉字写法，其余保留拼音并标「待补」——不凭音译猜字。见 [ADR-0004](docs/adr/0004-chinese-names.md)。
- **脏值清洗。** 源数据 `totalMinutesInSpace` 有 1 条负值、21 条 0、6 条 null，构建期按「非正数视为 0 / 未知」处理。

## 目录结构

```
.
├── dashboard/              # 看板本体（可直接双击 index.html）
│   ├── index.html          # 页面结构
│   ├── app.css             # 深空任务控制台主题
│   ├── app.js              # 渲染、筛选、图表、头像回退
│   ├── data.js             # 构建产物：window.ADB = {...}（不要手改）
│   ├── avatars/            # 798 位航天员头像（本地缓存，8 MB）
│   ├── flags/              # 53 面 SVG 国旗
│   └── vendor/echarts.min.js
├── data/
│   ├── adb_raw.json        # 源数据缓存（6.4 MB，不入库，首刷自动下载）
│   ├── lookups.json        # 国籍/飞船/机构 的 id → 名称映射
│   ├── names_zh.json       # 人工核对的中国航天员中文名
│   └── meta.json           # 本次快照的元信息（人数、任务数、生成时间）
├── tools/
│   ├── update_data.py      # 数据管道：分段并发下载 → join → 清洗 → 生成 data.js
│   ├── serve.py            # 本地服务 + /api/refresh 代理
│   ├── fetch_avatars.py    # 头像批量下载
│   ├── fetch_flags.py      # 国旗 SVG 下载
│   ├── verify_data.py      # 构建后硬校验（人数/站别/航班一致性）
│   └── refresh_silent.py   # 计划任务用的静默刷新入口
├── docs/
│   ├── adr/                # 架构决策记录 0001–0008
│   └── preview.png
├── CONTEXT.md              # 领域术语表（先读这个再看代码）
├── update_data.bat         # 一键刷新
└── install_daily_task.bat  # 注册每日计划任务
```

## 已知局限

- **数据源不是公开 API。** 用的是参考站前端加载的静态文件 `adb_mobile.json`，未文档化、字段可能变动。管道对下载长度和 JSON 结构做了校验，源站改结构时会报错并保留旧快照，不会写出半成品。
- **头像来自第三方 CDN。** 原图托管在 Sanity，本机命令行直连会被重置，仓库里的头像是用无头 Chrome 批量取回落盘的。CDN 不可达时回退到「姓名首字 + 国籍色」的合成头像，不影响其余界面。见 [ADR-0006](docs/adr/0006-avatar-fallback.md)。
- **`--build-only` 需要 `data/adb_raw.json`。** 它是本地缓存、不入库，克隆后先跑一次完整刷新才会生成。
- **在线演示是只读的。** GitHub Pages 没有后端，页面会明确提示当前为快照模式。
- **线上快照每天 09:00（北京时间）由 GitHub Actions 刷新一次。** 只在本机 `git pull` 之后才会看到同样的数字；两边对不上时，先看页面右上角的快照日期。

## 数据来源与版权

- **航天员数据** 来自 Supercluster Astronaut Database（`https://supercluster-iadb.s3.us-east-2.amazonaws.com/adb_mobile.json`）。这份 JSON 就是 supercluster.com 前端自己加载的数据文件（bucket 名 `supercluster-iadb`，IADB = International Astronaut Database），不是第三方抓取，也不是镜像。核对方法：`curl -sI <上面的URL>` 看 `Last-Modified`，或在浏览器 DevTools → Network 里搜 `adb_mobile.json`。本仓库只是把它整理成可视化形态，**数据本身的版权归原权利人**，请勿商用或大规模再分发。
- **航天员肖像** 原始托管于 Supercluster 的 Sanity CDN，版权归 NASA / 各航天机构及原摄影师。
- **国旗** 来自 [flag-icons](https://github.com/lipis/flag-icons)（MIT）。
- **ECharts** 采用 Apache-2.0。
- **本仓库代码** 采用 [MIT](LICENSE)。注意 MIT 只覆盖代码，不覆盖上述数据与图片。

如果权利人认为本仓库的缓存内容不妥，开 issue 即可，会立刻移除对应资源。

## 开发文档

- [`CONTEXT.md`](CONTEXT.md) —— 领域术语表：航天员 / 乘次 / 累计生涯时长 / 站别 / 数据快照 …… 把「在太空待的时间」到底指什么钉死。
- [`docs/adr/`](docs/adr/) —— 为什么只统计人类、为什么离线优先、为什么站别靠推定、为什么中文名不能猜，都有记录。

改代码前建议先扫一眼这两份，很多「看起来奇怪」的实现是被明确决策过的。
