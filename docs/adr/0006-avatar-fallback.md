# 头像三级回退：本地缓存 → 远程 CDN → 合成字母头像

看板是离线优先的（ADR-0002，双击 `index.html` 即可用），但美人头像是远程资源：原图托管在 Sanity CDN（`cdn.sanity.io`），站点自己也是走这条链路。

## Status
accepted

## Considered Options
- **只放远程 `<img>`**：本机命令行（curl / TCP 443）访问 CDN 会被重置，无代理时整墙破图，违背离线底线。
- **只做合成头像**：永远见不到真人，与「小头像」需求不符。
- **让用户手工准备 798 张图**：不现实。

## Decision
`avatarOf()` 按三级取用：① `dashboard/avatars/<id>.jpg` 本地缓存；② `image.asset.url` + Sanity 缩放参数 `?w=200&h=200&fit=crop&auto=format` 的远程图；③ 姓名首字 + 由国籍哈希出的色相，做成圆角字母头像。远程 `<img>` 始终压在字母头像之上，`onerror` 只删掉自己，所以任何一级失败都不会留破图。

**远程是否可用先探测一次**：启动时用一张样图试加载（2.5 秒超时），不通就把 `remoteAvOk` 置 false，之后不再逐张发请求。否则一台连不上 CDN 的机器，每开一次页面会刷出十几条 `ERR_CONNECTION_RESET`，既吵又拖慢渲染。

## Consequences
- 首次批量落地是通过无头 Chrome 完成的（页面内 `fetch` → base64 → 落盘）：curl 走 TCP 被代理重置，Chrome 走 QUIC 能通，这条差异只在特定网络下成立，不能当成通用方案。工具仍保留 `tools/fetch_avatars.py`（走 curl + 环境变量代理），网络通畅时可增量补新航天员。
- 头像缺失只影响观感，不影响任何数字；`meta.humanWithAvatar` 记录已本地化的张数，便于判断缓存是否完整。
- 图片版权归原站（Supercluster / 各航天机构），此处仅作个人看板离线缓存，不对外分发。
