# 榆桥巡展双屏展签服务

榆桥社区巡展的布展员从展品资料表登记固定展签。编排员安排左右两屏，值班员试显和正式出画，讲解员给所见展品或屏位点标，下一班凭闭场件核对本场的实际出画与正式双屏。

## 运行

使用 Python 3.11 标准库。完整回归由交付环境提供的检查入口执行。演示从 `examples/exhibition.json` 读取样例，在临时数据库和环回 HTTP 服务中完成登记、试显、正式出画、换位、点标、撤销、补报和闭场。

```sh
python3 -B check_project.py
python3 -B demo.py
```

可单独初始化和启动服务。服务只监听 `127.0.0.1`。启动会补齐所需表，保留已有的展签、编排、出画回执、点标首执和闭场件。普通启动没有样例数据。

```sh
python3 -B -m app init --db ./exhibition.sqlite3
python3 -B -m app serve --db ./exhibition.sqlite3 --port 8080
```

## JSON HTTP

请求中的展品号、修订号、场次号和操作号使用 1 至 64 个英文字母、数字、下划线或连字符，首字符为字母或数字。正文需要至少一个非空白字符，原文按提交内容保存。展品修订键为 `(exhibit, revision)`。正式编排操作号在场次内使用，出画请求号、点标号和闭场号各自在其全库命名空间内使用。

| 请求 | 请求字段与返回 |
| --- | --- |
| `POST /exhibits` | `exhibit`、`revision`、`text`。返回原修订。相同修订键可同参重试。 |
| `POST /layouts` | `show`、`op_id`、`action`。`arrange` 或 `preview` 另含 `slots`，其中 `left`、`right` 各含 `exhibit`、`revision`。`swap` 交换两屏。`undo` 另含 `swap_id`，使用换位结果提供的号码。正式操作返回 `layout_id` 和 `slots`，试显返回 `screens`。 |
| `POST /presentations` | `show`、`request_id`、`screen`、`layout_id`，其中 `screen` 为 `left` 或 `right`。使用正式操作返回的 `layout_id`。可另传亮度 `level`（1、2 或 3）；持试调单时须同时传 `level` 和 `trial_id`。返回 `request_id` 和 `shown`，后者含 `shown_id`、出处、固定正文、实际出画时的点标以及该屏前一幅实显号，带 `level` 或持单时另含对应字段。 |
| `POST /balance-trials` | `show`、`trial_id`、`candidates`（`left`、`right` 各为档位数组）。两屏均已有实显且能签出符合档差保证的非空组合时返回 `show`、`trial_id`、`policy` 和 `tickets`。详见 `BALANCE_TRIALS.md`。 |
| `POST /marks` | `show`、`mark_id`、`shown_id`、`kind`、`content`。`kind` 为 `exhibit` 或 `screen`。返回固定首执，含 `shown`、`target` 和 `content`。 |
| `GET /views/{show}` | 返回正式 `layout_id` 及按左、右排列的 `screens`，每屏含展品、修订、正文和点标。 |
| `GET /marks/{id}` | 返回首次点标成功时的原首执。 |
| `POST /closeouts` | `show`、`closeout_id`。收齐后返回 `status: sealed`、`view`、按出画序排列的 `shown`、`marks` 与 `receipt`。待核时返回 `status: pending`、`missing_shown`、`missing_marks`。 |
| `GET /closeouts/{id}` | 返回已签的原固定件。待核时返回 `closeout_pending`，未知号返回 `closeout_not_found`。 |

成功为 200，闭场待核为 202。错误响应形如 `{"error":"revision_not_found"}`。字段、类型或 JSON 错误为 400，未知场次、正式编排或查询对象为 404，同号异参和不适用撤销为 409，未知修订、双屏重复展品或无同场实显证据为 422。

## 办理规则

1. 资料表的展品修订是固定来源。编排明确指定展品及修订，登记新版后，旧编排仍使用旧版。试显也校验两屏和修订，结果只在当次响应中使用。
2. 正式编排和实际出画分别记录。每次实际出画只推进请求屏位的指针，并保留旧画面。即使此后该屏已经出画，原出画号重试仍返回当时的画面。试显操作号无法用于正式出画。
3. 同场历史实显可作为延迟点标的依据。展品点标取原画面中的展品，屏位点标取原画面所在的屏。同号同参复领原执，同号改正文、种类、实显号或场次产生冲突。
4. 当前正式双屏使用两处正式占位、明确选中的修订和编排已收到的点标。同屏按点标号的文本顺序排列。展品点标随正式占位，屏位点标留在原屏。受理后的回报可以迟到，回报重投保持一条事实。
5. 一次换位可在它生成的编排仍为本场正式编排时撤销。撤销保存恢复后的位置。原实显、点标和首执继续按原号可查。
6. 闭场首次提交固定当时的正式编排号及应收实显、点标号。只有同场、同类的每一项都已收到才签件。更晚收到的回报无法代表此前的回报。已签件固定范围、实际出画序列、出处、点标与正式画面，可在继续出画或服务重开后按号复领。

本服务用 SQLite 的短事务分别提交正式编排、实显、点标受理、接收入账及闭场件。正常 HTTP 出画和点标在本端提交后尝试同步回报。遇到回报中断，可用相同请求重投，使已保存事实继续投递。读取原首执只读取记录。回归使用同一环回 HTTP 入口控制回报到达顺序和响应丢失，核对数据库重开后仍能续办。
