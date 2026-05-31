# 本地数据目录说明

本目录只保存项目运行和建库需要的本地数据。

## raw

原始数据区。保留来源形态，不在这里做深度清洗。

- `raw/riot/`：Riot Data Dragon、Riot API 等官方来源。
- `raw/communitydragon/`：Community Dragon / CDragon 静态数据。
- `raw/manual/`：自己记录的对局、OCR 样本标注、手动整理数据。
- `raw/manual/public_snapshots/`：人工记录的公开网页可见数据快照。
- `raw/manual/public_snapshots/aramgg_hero_detail_chunks/`：aramgg 英雄详情页分批公开快照，已合并为 `2026-05-31_aramgg_hero_details.json`。
- `raw/manual/public_snapshots/2026-05-31_arammayhem_hero_details.json`：ARAM Mayhem 172 个英雄出装页的结构化公开统计快照。
- `raw/third_party_review/`：第三方站点人工审核材料。默认不做批量采集。

## processed

清洗后的结构化数据。

- `processed/static/`：英雄、装备、海克斯、套装等静态实体。
- `processed/stats/`：胜率、样本量、置信度、决策统计。
- `processed/ocr_samples/`：截图识别后的结构化样本。

## db

本地数据库文件。

- `db/sqlite/hextech_aram.db`：主 SQLite 数据库。
- `db/vector/hextech_aram/`：向量检索库。

当前主库已导入 Data Dragon 16.11.1、Community Dragon 16.11 静态数据，以及 aramgg/ARAM Mayhem 各 172 个英雄详情页公开可见统计快照。

## exports

导出的 CSV、JSON、报表或调试结果。

## 数据保存原则

- 每条外部来源数据必须保留 `source_id`、`source_url`、`retrieved_at`、`patch`。
- 第三方站点内容默认只保存短摘录和链接，不保存整页 HTML。
- 若截图里出现玩家名或聊天内容，进入训练/分享/样例库前需要脱敏。
