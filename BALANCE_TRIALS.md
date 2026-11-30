# 双屏亮度试调办理约定

`README.md` 记录既有业务接口和样例。亮度档是 JSON 整数 `1`、`2`、`3`。省略档位的普通出画以及既有实显记录按 2 档参与亮度核对。

## 领单

`POST /balance-trials` 接收 `show`、`trial_id` 和 `candidates`。`candidates` 是含 `left`、`right` 的对象，各屏用数组提交档位。数组中的同档视为同一个候选。示例请求为 `{"show":"S","trial_id":"pair","candidates":{"left":[2],"right":[1,2]}}`。两屏已经实际出画且都能领到符合题面保证的非空集合时返回 200。响应包括 `show`、`trial_id`、`policy` 和 `tickets`。`policy` 为非空文字，标明全服务公布的选档口径。`tickets` 以 `left` 和 `right` 分别给出准选档位数组。示例的 2/2 起点须签出 `{"left":[2],"right":[1,2]}`。

签发时以两屏各自最新实显为起点，试调从签发成功起受档差限制。缺一屏的实显、无可签组合或该场已签过另一组时返回 409。无可签组合仍可另行申请。试调号全库使用，成功后同号同参返回原响应，即使已有一屏或两屏兑现。请求字段值或候选数组顺序变化视为改参，返回 409。格式错误沿用 400，未知场次沿用 404。

## 出画与复领

`POST /presentations` 沿用 `show`、`request_id`、`screen`、`layout_id`。普通出画可另传 `level`。持单要同时传 `level` 和 `trial_id`，用本场、本屏尚未兑现的档位。同一组的两屏都用签发返回的 `trial_id`，由 `screen` 选择该屏单据。例 `{"show":"S","request_id":"try-right","screen":"right","layout_id":"L.open","level":1,"trial_id":"pair"}`。无效持单出画返回 409，既有请求字段和编排校验继续适用。

一屏持单出画后，本屏单据退出尚可兑现的范围，另一屏仍可按原单办理。试调之外的普通出画沿原办理范围，不受试调档差限制。出画冲突返回 409，成功请求按原号和原参数复领，包括试调已结束后。对成功号改档、改试调号或改原字段均返回 409。

传入 `level` 的成功出画在原响应 `shown` 中带实际 `level`。持单实显另在 `shown` 中带 `trial_id`。同一实显进入原范围的闭场件时，`shown` 列表中的画面带同样的字段。省略新字段的普通出画保持原响应形状，先前已签件原样可领。闭场继续以原应收范围点收，补报可沿相同出画请求进行。

## 运行与演练

运行清单 `.pointwise-runtime.json` 用版本 1 的 API 类型，无需安装依赖。`start` 在 `127.0.0.1` 启动已有 HTTP 服务，`GET /ready` 用于确认已启动。`verify` 执行原回归并保留退出状态，`demo` 办理并展示原巡展样例。

`python3 -B balance_exercise.py legacy` 可在基线演练出画成功后失答、回报未到以及补报后的闭场。`python3 -B balance_exercise.py trial` 用于功能完成后演练题面的试调。演练沿已有 HTTP 路径使用纸面档位，不需要屏幕硬件。两个演练均使用独立临时库。
