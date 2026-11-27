# 离线优先，数据刷新不放进页面请求

看板默认以 `file://` 双击打开、全部资源本地化、零网络依赖；「更新数据」由本地 Python 脚本完成，只有当用户主动启动 `serve.py` 并用 localhost 打开时，页面内更新按钮才激活。

## Status
accepted

## Considered Options
- 页面内直接 fetch 数据源：不可行。该 S3 文件未返回 `Access-Control-Allow-Origin`（实测响应头无 CORS 字段），浏览器会拦截。
- 全部走在线服务、纯在线看板：牺牲用户要求的离线可用。
- 把数据 build 进单个 7MB HTML：可行但难维护，且刷新需要重写整个 HTML。

## Consequences
- 数据与页面分离为 `data.js`，刷新脚本只重写数据文件，HTML 永远不用动。
- 在轨中航天员的累计时长按打开当天实时计算，无需联网也会增长；刷新只影响结构性事实（新人、返航、新任务、新纪录）。
- 页面需判断 `location.protocol`：file:// 下按钮置灰并提示，http://localhost 下才启用代理刷新。
