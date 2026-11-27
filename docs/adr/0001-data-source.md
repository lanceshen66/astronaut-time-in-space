# 采用 Supercluster 公开静态数据文件作为唯一数据源

看板直接读取 `https://supercluster-iadb.s3.us-east-2.amazonaws.com/adb_mobile.json`（6.4 MB，1139 条航天员 + 549 条任务），并在构建期与页面内联的 nations/crafts/agencies 查找表 join，而非自行爬取 HTML 或改用 Wikidata / Kaggle 数据集。

## Status
accepted

## Considered Options
- 爬取渲染后的 HTML：数据是客户端 JS 动态加载的，HTML 里只有筛选选项，没有航天员本体。
- Sanity GROQ API（`2vtv415l.api.sanity.io`）：可行但字段分散、需要多条查询拼接。
- Wikidata / Kaggle / CORGIS 公开数据集：人数与字段口径不一致，且缺少「任务 / 飞船 / 在轨状态」三者齐备的关联。

## Consequences
- 该静态文件本身就是参考站前端的数据源，所以口径与参考站天然一致（含其脏数据）。
- 文件无 CORS 头，浏览器不能直连，见 ADR-0002。
- 需要本地 join 才能把 `_id` 引用还原成国名 / 飞船名 / 机构名。
