# 离线改稿与档案版本规则

两位早班计划员常从同一版档案各领一份离线修改，再分别交回。系统用整版快照与
三方合并保证改动可追溯、并发可核对、冲突整份退回。

## 角色与对象

| 对象 | 表 | 含义 |
| --- | --- | --- |
| 档案 | `business_cases` | 一份团餐配方档案，`payload` 始终等于最新已入库整版 |
| 版本 | `archive_versions` | 每次成功交稿产生一个整版快照，单档案内版号从 1 递增 |
| 交稿单 | `archive_submissions` | 每次交稿的处理结果：`accepted` 或 `rejected`，退回原因随单保存 |
| 执行单 | `business_runs` | 排队时刻固化 `archive_version_no`，展算只用那一版整版 |

## 领稿与交稿

1. `POST /cases/{id}/checkout`（body `{"version": 0}` 可省略）领取一份离线档案，
   返回 `base_version`（基线版号）、`head_version`（当前最新版号）与整版 `payload`。
   指定 `version` 可领历史版本作为基线。
2. 计划员离线修改 `payload`。交稿 `POST /cases/{id}/submissions`，必须带回：
   - `client_token`：本次交稿的幂等令牌，重试保持不变；
   - `base_version`：领稿时拿到的基线版号；
   - `payload`：改后的整版档案；
   - `message`：可选改动说明。
3. 服务端在单个数据库事务内对档案行加锁，串行处理同一档案的并发交稿；后到者
   自动以当前最新已入库版本作为 `theirs` 与自己的基线、交稿做三方合并。

## 合并与退回规则

合并在 `src/services/merge.py` 内，是不依赖数据库的纯函数，便于单测。

- **互不冲突的修改自动合并**：两边改的是不同记录，或同一记录的不同栏位，
  各自保留；两边新增的不同记录都会保留；两边删除同一条记录则删除生效。
- **同栏不同值整份退回**：同一条记录的同一栏被两边改成不同值，记录冲突，
  整份交稿退回，不产生新版本。
- **删除与引用互斥**：一边删除某配方/原料，另一边新增对该编号的引用，
  合并后引用悬空，整份退回；一边删除记录、另一边仍在修改它，同样退回。
- **引用类型校验**：`components.parent` 只能引用配方，不能引用原料；
  合并后任何指向不存在编号的引用都会退回。
- **合并结果再校验**：自动合并出的整版仍需通过 `domain.validate`
  （份数、编号、比例、数量上限等），不通过也按退回处理，原因写入交稿单。

只要存在一处冲突，整份交稿退回；退回不会改动任何已入库版本。

## 幂等与版号

- 同一 `(case_id, client_token)` 的重复交稿直接回放首次结论，不再合并、
  不新增版本。成功交稿重试仍返回首次入库的 `result_version`，并标记
  `replayed=true`；退回重试返回首次的同一份 `conflicts`。
- 成功交稿才分配新的递增版号；退回不占版号。

## 展算口径

执行单在排队（`enqueue`）时固化当时的最新已入库版号。worker `claim` 时按该版号
读取整版快照展算，排队之后才入库的新版本不影响已排队的执行单；新建执行单才会
绑定更新的版本。执行记录与前端页面都会展示该单使用的档案版号。

## 退回原因查询

- `GET /cases/{id}/archive` 返回版本时间线和全部交稿单（含退回原因明细）；
- `GET /cases/{id}/submissions` 只看交稿记录；
- 前端「档案版本」页与编辑器在退回时展示按集合/记录/栏位归类的原因。

## 本地验证

```sh
cd backend
AUTH_KEY=test-key DB_DRIVER=sqlite DB_NAME=:memory: python -m pytest tests/ -q
```

合并引擎用例见 `tests/test_merge.py`，端到端用例见 `tests/test_archives_api.py`，
展算快照用例见 `tests/test_run_snapshot.py`。
