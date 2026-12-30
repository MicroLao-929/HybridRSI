# 本机实验与回放

## 边界

控制器、候选工作树、可信验收环境分别锁定。框架不内置机器清单，不安装设备服务。项目提供声明式合同、可信执行模板、独立验收器和外部资源客户端。代码变更与框架变更单独判决。旧模型兼容入口保留在原模块，通用核心目录不导入具体模型。

## 导入与回放

- `campaign import --history FILE --dest DIR` 读取单实验 JSONL，支持 v1 和 v2 事件。追加导入以 event_id 去重。相同 ID 不同内容会拒绝本批，旧快照不被修改。
- 使用 `campaign import --source LEGACY --history FILE --bundles DIR --dest REVIEW --paused` 在隔离目录重放包含已结算账本、活动策略凭据和归档的旧项目。只有在可定位相应本地文件时才启用。该导入不会启动模型、调用在线 Agent 或更新真实实验。不要把 REVIEW 指向原运行目录。
- `campaign replay --run REVIEW --no-dispatch` 核对收益和策略判决。`campaign dump --run REVIEW --out PRIVATE.jsonl` 会生成完整的私有数据，必须保存在受控目录，不得发布。事件库包含未脱敏的历史，默认只保存在本机私有目录。
- `campaign restore-sources --manifest CHECKPOINT --bundles DIR --dest EMPTY` 校验源码包、版本及 gitlink，离线恢复到新目录。模型权重、LFS 大对象、编译产物和部署验证需另行安排。原始七仓与新具名工具依赖分别识别。
- `onboard plan --spec FILE --catalog FILE --out DIR` 离线生成选择计划。发布时全自动接入仍为**未验证**。未来的明确授权项目可通过 `onboard apply` 使用受信 `--provider module:factory`，按步骤提供 perform 和 verify。应用前须审查实现、设备预算和授权范围。不会把历史命令当作可信执行入口。

## 运行看板

`dashboard serve --run REVIEW` 只在回环地址提供只读观察。可选 `--follow FILE` 用于一份持续追加的本地历史；按字节游标读取完整行，轮换后重放并去重。刷新约 2 秒，来源延迟单列。页面关闭不会关闭实验。导出固定单次读事务的截止序号，视图不受分页和筛选条件限制。

对**已登记、受信且已完成迁移的实验**，显式提供 `--controller PATH_TO_CONTROLLER.py` 才启用控制。服务只转发白名单操作，控制器接收 `HOME consume`，由单写锁裁决是否处理。任何修改必须带本机令牌、运行代次、命令 ID、期望 revision。不要在仅导入历史的目录或旧生产目录开启控制。

- 暂停阻止后续派发。运行中的组自然结束，未启动的预约撤销。立即暂停请求终止租约，整组中断后重测。只有确认所有回执后才记为已暂停。
- 恢复时先校验父版本、候选、制品和活动租约。已取消提交只能显式恢复并创建新代次；回执缺失时禁止重发。停止进入终态。
- 本机浏览器使用 `/api/runs/{id}/snapshot`、`events?after=N`、`commands`、`commands?id=…`、`rounds?id=…`、`evolution`、`exports` 和 `exports?id=…`。控制令牌不导出。禁止把服务反向代理到公网。
- `dashboard export --run REVIEW --out REPORT.html` 生成双视图单文件报告，授权事件、分类、过滤标记及来源内容摘要保留。源代码、凭据、主机、完整命令、私有原文或运行目录不得进入报告。脱敏不等于取得披露授权，分享前仍需人工核对。

## 校验

在源码目录执行 `python -m unittest discover -s tests -v`。独立的模拟提供者和临时回环端口不需要设备。若使用旧版 Git，既有同步用例需要支持 `git init -b` 的版本。

## 控制器恢复

使用受信控制入口启动单一看护进程。它只负责本机工作进程，不会选择设备。所有预约仍由原资源服务处理。看护锁和工作进程锁相互独立。进程意外退出时，恢复流程核对活动代次、版本、预算、提交意图和机池回执。尚在运行的预约继续跟踪，已完成的预约重新读取结果。缺失回执或多份在途记录会阻止派发。

| 配置项 | 默认值 | 用途 |
|---|---:|---|
| queue_interval | 60 s | 等待资源 |
| prepare_interval | 15 s | 编译、启动、等待首条请求证据 |
| measure_interval | 5 s | 当前请求臂的精度或计时采集 |
| heartbeat_interval | 10 s | 工作进程存活信息 |
| budget_checkpoint_interval | 60 s | 持续计费时的落盘间隔，状态改变立即落盘 |
| restart_limit / restart_window | 3 次 / 600 s | 防止连续重启 |

旧配置显式提供 receipt_interval 时，作为未单独设置的阶段的兼容值。状态命令写入本机事件库并唤醒控制器，通知丢失时等待逻辑最多每 2 秒复查控制表。唤醒不授予执行权限。优雅暂停等当前运行组结束。中断和停止先核对并取消所属的活动预约。大段不可中断的外部调用仍会延迟确认。

项目运行目录的 events.sqlite3 中，runtime_snapshots 保存状态、摘要、机时快照、心跳和看护状态。机池自身的数据库只读。state.json、status.json、budget.json 和 heartbeat.json 是兼容导出，写失败时以本地事务记录和资源服务为准。checkpoint、提交意图、候选与原始测量仍保留在各自的证据文件中。禁止以手改 JSON 代替恢复。

心跳超过四个周期未更新时记录迟到。看护进程不会仅因心跳过期就杀掉存活进程或同时启动另一名写入者。看护进程自身退出或计算机重启后，应重新接入看护入口。对明确阻断的错误先查证原因，再通过控制接口核对暂停状态并恢复。
