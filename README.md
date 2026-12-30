# HybridRSI

让 Coding Agent 主持优化时，优先使用 [模式 A](MODE_A.md)。运行 `python -m hybridrsi agent --help` 查看监控、补采、提交、复核和停止命令。Agent 需保持会话并持续读取反馈直到终态。

[DeepSeek TP8 反馈实验](RSI.md) 使用 campaign.py 采集设备计时，按热点和历史收益组合已编译的算子变体及流水深度。设置 RSI_AGENT=1 交由 Agent 决策，默认保留自动搜索。下方 optimize 命令用于静态计划。

HybridRSI 是推理引擎的开发与实验框架。从一个可运行的最小引擎起步，用本地进程验证策略更新、状态迁移和回退，再通过配对实验选择下一轮基线。框架使用 Python 3.10+ 标准库，硬件与模型依赖由具体引擎提供。

## 多仓优化与影子建议

控制器以项目本地 SQLite 事务保存运行状态、账本快照和心跳，机时以资源服务回执为准。JSON 兼容导出失败时保留旧快照。独立看护进程在工作进程意外退出后核对原预约并尝试恢复。手动暂停、停止、预算耗尽和证据不明都会阻止继续派发。详见 [运行与恢复](CAMPAIGNS.md#控制器恢复)。

受信项目适配器可用 v2 变更集在隔离工作树中增删、修改多个文件，准备全部 Git 对象后最后更新主仓。验证失败会回滚已更新的子仓引用。旧的单文件记录仍可重放。分析建议只提供参考，真实配对与受保护的判决器独立决定是否晋级。详见 [运行指南](CAMPAIGNS.md)。

## 持续优化与本机看板

从已有的单实验事件文件开始。以下操作只用本机 CPU，归档默认只读。选机、模型与业务脚本由项目适配器提供。当前新模型自动接入能力标记为**未验证**。

```sh
python -m hybridrsi campaign import --history out/optimization_history.jsonl --dest out/review
python -m hybridrsi campaign replay --run out/review --no-dispatch
python -m hybridrsi dashboard export --run out/review --out out/history.html
python -m hybridrsi dashboard serve --run out/review
```

服务绑定本机回环地址，默认分配空闲端口。输入文件持续追加时，可传 `--follow out/optimization_history.jsonl`。按输出地址打开页面。完整 HTML 含全部授权事件和两个视图，可以脱机查看。不要对外分发未经核验的运行数据。接入受信控制器与数据格式见 [运行指南](CAMPAIGNS.md)。

在看板“实验总览”中，TPOT 横轴使用优化轮次。绿色表示接受，橙红色表示丢弃。蓝色实线表示 C0 初始值，紫色虚线表示原生基线。横轴省略数字，悬浮或聚焦圆点可查看轮次、TPOT、同组收益、相对两条参考线的差异和 TTFT。点击测量点或刻度可跳转至该轮的“方案与收益”，展开候选改动、对照耗时和判决依据。无有效计时的轮次只保留入口。

## 测试输出长度

新测试的输出下限为每个请求 **1K（1024 个 token，含首 token）**。预热、参考、正式测量和精度探针采用相同约定。多批次按每个请求计算，原有 32K 等长输出保留。输出上限属于调用方的测试配置，在线请求仍可以更短。

- 用 `examples/decode_plans.py` 生成计划时，`--decode-tokens 1023` 表示首 token 之后再交付 1023 个。计划中 `output_tokens` 表示总数。
- AgentX 实验保留 `trace_output` 记录原始长度。`prepare_agentx.py` 和 `campaign.py` 在回放时把短请求补到 1024，并核验实际长度。输入、缓存命中和原始 trace 不变。
- 固定长度的生成请求忽略提前 EOS。不能交付目标长度的请求应单独记录失败。设备算子微测的回放次数、接口单测和服务调用示例独立于输出长度。旧结果保留原标记，重新测量同长度基线后再比较。

## 等待设备时继续优化

从 `python -m hybridrsi cycle examples/campaign.json --waiting` 开始。该命令只读本地文件，输出 CPU 工作清单、可比失败场景、各候选的下一步和知识来源。无需启动设备。实际运行时换成自己的实验计划，例如 `python -m hybridrsi cycle work/tiny/optimization.json --waiting`。用 `--history` 指定实验根目录，用 `--upstream` 指向已同步源码。

按[外环操作手册](hybridrsi/skills/outer-loop/SKILL.md)复现失败样例，核验知识适用条件，执行 CPU 测试并记录本轮变更。资源可用后按原有实验计划完成实测。复盘工具不会执行历史命令或替换基线。

## 从空目录跑通

在仓库根目录运行。也可先 `python -m pip install -e .` 并在其他目录调用。工作区目标必须是新路径。

```console
python -m hybridrsi init work/tiny
python -m hybridrsi smoke work/tiny
python -m hybridrsi optimize work/tiny/optimization.json
python -m hybridrsi history work/tiny/.hybridrsi
python -m hybridrsi cycle work/tiny/optimization.json --waiting
python -m hybridrsi optimize work/tiny/optimization.json --resume
```

使用 `timeline` 生成的 HTML、Markdown 和 CSV 会同时展示 TPOT、首 token 后的平均每轮耗时 ITL、逐 token 交付间隔分位数、每包有效输出数以及可选的投机接受率。输入格式与计时边界见[证据手册](hybridrsi/skills/evidence/SKILL.md)。

工作区包含 `adapter.py`、`bench.py`、`service.json`、`policy.py` 和 `optimization.json`。示例用小型整数输出层逐 token 贪心生成，对比稠密与预打包稀疏乘加。`smoke` 实际执行推理、策略更新与撤销、切换进程、回退原代，检查输出、前缀命中和进程身份。这个示例只证明工程流程。

## 导入 HybridInfer

将 [HybridInfer](https://github.com/HiC4Sh1e/HybridInfer) 放在同级目录，按其说明准备 PyTorch。下列操作复制 `hybridinfer/` 中的源文件与配置，并记下每个文件的 SHA-256。它不移动原仓库、不自动下载权重。原仓库变更后可创建新的工作区再次导入。

```console
python -m hybridrsi init work/boot --engine ../HybridInfer
python -m hybridrsi smoke work/boot
python -m hybridrsi optimize work/boot/optimization.json
python -m hybridrsi history work/boot/.hybridrsi
python -m hybridrsi serve --root work/boot
```

默认 CPU 计划执行 128 token 输入、batch 2、96% 目标前缀命中的重复序列。对比普通解码与 --packed。先做 4 对 A/A，再做 2 轮各 4 对独立 A/B。收益区间下界需超过 2% 与 A/A 绝对区间上界中的较大值，每轮及合并结果均需通过。旧计划默认不启用校准，设置 aa_pairs、cycles 开启。preflight 检查 CPU 实际计算，可加 --smi 检查管理接口。`serve` 按行读取本地 JSON。启动时先输出一条状态，随后可粘贴以下请求。

```jsonl
{"op":"infer","request":{"token_ids":[1,2,3],"max_new_tokens":4}}
{"op":"apply","path":"policy.py"}
{"op":"undo"}
{"op":"restart"}
{"op":"infer","request":{"token_ids":[1,2,3],"max_new_tokens":4}}
{"op":"rollback"}
{"op":"status"}
{"op":"exit"}
```

### 适配与恢复边界

`service.json` 指定工厂与配置，例如 `{"factory":"hybridinfer.adapter:create","config":{"device":"cpu"}}`。工厂接收字典，返回具备 `infer(dict)`、`health() -> True` 的对象。可选 `close()` 清理资源。迁移需要成对的 `export_state()` 和 `import_state(state)`。引擎负责 JSON 可序列化、版本与权重兼容检查。

| 操作 | 何时使用 | 结果与限制 |
| --- | --- | --- |
| `apply` / `undo` | 单文件请求策略 | 在同一进程执行 `selftest()` 后切换 `infer(engine, request)`。保留上个策略。任意全局副作用无法撤销。 |
| `restart` | 更换引擎实现或配置 | 拉起新进程，验证健康，在请求边界导出、导入并切换。默认保留旧进程。新进程使用默认策略。 |
| `rollback` | 已切换但需退回 | 默认将最新状态送回旧进程。`transfer:false` 保留切换前旧状态，放弃新代写入。 |

`restart` 可传 `spec`（`root`、`factory`、`config`），也可传 `probe`（`request` 与预期完整 `expected`）。探测在导入旧状态前执行。候选启动、校验或导入失败时保持原代。上一次备用代在准备下一次重启前释放，`keep_previous:false` 切换后释放旧代。`transfer:false` 可启动独立会话。进程超时会被停止，如有存活备用代可显式无迁移回退。

Python 接口支持一个线程准备候选、其他线程继续推理。快照切换会暂停新请求。标准输入命令按顺序执行。使用 `spawn` 时将入口放在 `if __name__ == "__main__":` 下。

```python
from hybridrsi import EngineSpec, Supervisor

if __name__ == "__main__":
    spec = EngineSpec("work/boot", "hybridinfer.adapter:create", {"device": "cpu"})
    with Supervisor(spec, timeout=120) as service:
        print(service.infer({"token_ids": [1, 2, 3], "max_new_tokens": 4}))
        print(service.restart())
        print(service.rollback())
```

仅加载审查过的本地代码和计划。工厂、策略及实验命令会以当前进程权限执行。控制面没有网络监听、身份认证、沙箱或分布式一致性协议。重启需要两份进程驻留和临时快照空间。大模型使用前评估内存、可迁移 KV 页及通信组共存条件。

## 昇腾验证

`python -m hybridrsi doctor` 仅读取 Python 包版本。先完成共享设备预约并确认逻辑设备映射，之后才执行以下命令。`--probe` 会在逻辑 0 号 NPU 上计算并同步。

```console
python -m hybridrsi doctor --probe
python -m hybridrsi optimize examples/hybridinfer-ascend.json
```

[昇腾示例计划](examples/hybridinfer-ascend.json) 直接从同级 HybridInfer 目录分别运行 eager 和图重放，覆盖 6K、16K、64K、128K、256K、512K 与 batch 2、4、8 的 18 组场景。K 取 1024，目标前缀命中 96%，逐 token 同步主机，候选必须观测到图重放。计划要求所有用例通过，并设置了每次运行超时。请按预约窗口调整矩阵、配对次数和超时。要使用已导入的快照，把两个 `cwd` 改成相对计划文件的 `../work/boot`。

该计划评估 HybridInfer 的小型本地模型。完整 TPOT41 模型、真实权重、多卡通信与生产负载需要独立证据。主机调度和分块传输会影响 TPOT，分块均摊值不代表逐 token 尾延迟。

### 复测逐 token 图重放和批次 KV 复用

从仓库根目录调用 [计划生成器](examples/decode_plans.py)。生成过程不使用设备，目标目录须为新路径。生成的 JSON 包含运行机器的本地路径，请留在工作区。可指定 `--length 524288` 单独复现一档长度。默认矩阵为 6 档长度和 1、2、4、8 四档批量。AgentX 路径指向 HybridInfer 提取的统计文件。

```console
python examples/decode_plans.py ../HybridInfer .hybridrsi/repeat --device npu:0
python examples/decode_plans.py ../HybridInfer .hybridrsi/chinese --case chinese
python examples/decode_plans.py ../HybridInfer .hybridrsi/agentx --case agentx --agentx ../upstream/AgentX/cases.json
```

确认已获得设备使用权，审查计划和代码，再按顺序运行。两个阶段分别比较普通执行与图重放、图重放与增加批次 KV 复用的图重放。每个阶段独立测量基线，固定 4 对进程，每进程预热 1 次并计时 3 次。逐次检查输出、命中与计时范围，拒绝没有实际重放的图。若要分卡执行，应为每个设备生成单独的输出目录和计划，按各自的基线比较。

```console
python -m hybridrsi optimize .hybridrsi/repeat/stage-0.json
python -m hybridrsi optimize .hybridrsi/repeat/stage-1.json
```

## 持续优化与验收

`optimization.json` 保存场景、门槛、基线和候选集。`cmd` 为参数列表，替换 `{python}` 和 `{output}`。`cwd` 相对计划目录，`env` 为环境覆盖，`sources` 可覆盖源码指纹的 glob 列表。默认包含普通目录下的 Python、Ascend C、C++ 和头文件。请单独记录权重、驱动、编译参数、固件和拓扑版本。敏感值通过进程环境传递，实验目录会存储完整计划与日志。

1. 为每个候选记录假设及变化。每对使用独立进程，按 AB、BA 交替顺序执行。至少三对，正式结论应按观测方差预设足够的重复次数。
2. 基准写 UTF-8 JSON，根字段含 `model`、`device`、`passed`、`accuracy`、`results`。每项包含 `case`、`length`、`batch_size`、`tokens`、`tpot_ms`、`p95_ms`、`prefix_hit_rate`、`output_digest`、`passed`、`accuracy`。正确率要求 1，计数和时延必须为正。不同计时范围、输入摘要、命中率、提交 token 或输出摘要会阻断推荐。提供的 dtype、种子、拓扑和预热设置也参与一致性检查。
3. 每个用例的收益为 `1 − 候选总 TPOT / 基线总 TPOT`。使用 2,000 次配对自助重采样，95% 区间下界必须高于 `min_gain`。p95 中位数增幅不得超过 `max_p95_growth`。`max_tpot_ms`、`max_p95_ms` 约束每轮绝对值，`min_prefix_hit` 限制实际命中率，`required` 固定完整用例集合。少量配对的区间只适合筛选。
4. 全部用例通过后，按最差场景收益选择推荐。没有合格候选时保留基线。命令失败或证据无效时返回非零状态，纯性能门槛未通过时仍正常归档。查看 `decisions`、`rejections` 和 `reason`。
5. 每次运行在 `.hybridrsi/<场景摘要>/<运行编号>/` 下保存计划、逐次日志、报告和决策。`--out` 可改根目录。`--resume` 仅在当前可信计划中找到同名、命令及源码摘要一致且门槛相同的方案时，沿用上次推荐。协议相同时跳过已测版本，没有新候选返回 no_new_candidate。需要主动复测可省略 --resume。没有自动修改部署。

## 推理报告与综合时间线

使用内置的[八节 Markdown 模板](hybridrsi/templates/timeline.md.tpl)和[离线交互模板](hybridrsi/templates/timeline.html.tpl)生成一份可复查的报告。以下示例假定两个仓库位于同级目录。

```bash
python -m hybridrsi timeline ../HybridInfer/benchmarks/ds41-timeline.jsonl.gz --baseline eager128 --extra ../HybridInfer/benchmarks/ds41-ablation.jsonl.gz --out results/prefill
```

打开 `results/prefill/index.html`，按场景比较方案，或展开全部场景。综合图仅使用正式轮次的算术平均。逐批视图保留独立参考、预热和诊断。配套生成 `report.md`、`mean-timeline.csv`、`matrix.csv` 和 `requests.csv`。纯解码回放另存为 `replays.csv`，补充实验单独输出，文件名以 `extra-` 开头。报告的输出目录应按实验分开。

输入为按时间顺序记录的 JSONL 或 JSONL.GZ。每次调用写一个 `event=timeline`，包含整数 `serial`、`case`、`arm`（也可用 `kind` 或 `variant`）、`phase`、整数 `rep`、`begin`、`end` 和按槽位排列的 `rows`。同一批的时刻使用同一单调时钟，单位 ms。各行含 `slot,length,hit,begin,ready,first,last,tokens,errors,chunks,packets`。后两个数组按时序记录每次完成的时刻和实际 token 数，首 token 单列。推荐提供 `input_digest,output_digest,reference_digest`，检查输入和参考漂移、输出与错误数矛盾。参考实现见 [HybridInfer 的采集器](https://github.com/HiC4Sh1e/HybridInfer/blob/main/hybridinfer/ds41_timeline.py)。

正式轮次使用 `phase=measure`，从 1 连续编号。可用 `timeline_setup.repeats` 和 `timeline_complete.trials` 声明预期轮数和总批次。工具检查顺序、命中、分块与包计数、捕获污染和基线完整性。混合长度按槽位对齐，先减去本轮整批提交时刻，再平均各段时间。保留有偏差的结果并标红。跨方案结论需核对实际验证范围和尾时延，报告自身不执行策略切换。

对记录了 `prefix_install.kv` 和 `pages_end.kv` 的分页实验，报告单列按物理页去重后的显存、别名、前缀安装和场景内新增映射数。若同一场景的 `page_replay` 同时提供连续与分页、原策略与调优四组记录，还会生成独立的 TPOT 对比表，帮助区分分页和解码策略的影响。

## 归因与知识检索

```console
python -m hybridrsi diagnose examples/counters.json
python -m hybridrsi diagnose device.csv --length 6144
python tools/sync_upstreams.py --if-due
python -m hybridrsi knowledge "热重启" --source RSInfer
python -m hybridrsi knowledge "roofline" --source RedRSI-Serve
python -m hybridrsi knowledge "profiler" --source mindie-agent
python -m hybridrsi knowledge "chunked_prefill" --source DeepInfer
python -m hybridrsi knowledge "CANN HCCL" --mindie
```

[计数器示例](examples/counters.json) 使用合成数据，分析名义命中、实际复用、回放、提交吞吐、各卡到达偏斜和理想时延下界。使用相同时钟域、十进制 GB/s 及 TFLOP/s。TPOT41 CSV 读取 `layer=all` 事件，区分索引等待、双组投影与 KV 物化，保留角色和样本量。重叠窗口和跨角色时间不可相加。

[同步工具](tools/sync_upstreams.py) 读取 RSInfer、RedRSI-Serve、mindie-agent 和 [DeepInfer](https://github.com/deepseek-ai/DeepInfer) 四个仓库的默认分支，使用同级 `../upstream`，记录 `sources.json`。仅快进，拒绝覆盖本地修改或切换来源。周期调度器可每三天直接运行脚本。更频繁的检查可加 `--if-due`，来源清单不变且上次成功不足 72 小时则跳过。新增来源无需等满三天。

`knowledge` 默认只读本地目录，通过 `--upstream` 可调整路径。DeepInfer 的索引覆盖分块预填调度、序列进度、配置和缓存。每项保留相对路径、提交、文件摘要和有限片段。`--mindie` 额外向已安装的 MindIE Agent CLI 传递查询以获取知识引用。上游代码仅作参考，同步和检索均不执行上游脚本。

## 可复用流程与测试

- [引擎与昇腾接入](hybridrsi/skills/ascend-build/SKILL.md)
- [热更新、重启与回退](hybridrsi/skills/hot-restart/SKILL.md)
- [实验与 SLO](hybridrsi/skills/continuous-optimization/SKILL.md)
- [设备事件与归因](hybridrsi/skills/evidence/SKILL.md)
- [工程演进与设计来源](EVOLUTION.md)

```console
python -m unittest discover -s tests -v
```

框架单元测试使用 CPU 和临时目录。同步测试另需 Git。

## 大模型常驻回放

八卡权重常驻时，用 `hybridrsi.experiment.evaluate_replays(pairs, gates)` 检查交替回放。每对按基线、候选的顺序传入。报告写入从零开始的 `rep` 和实际运行顺序 `order`，偶数组先运行基线，奇数组先运行候选。每个 case 还要给出输入摘要 `input_digest`、计时范围 `timing_scope` 和已检查的 token 数 `checked_tokens`。至少三对，输入、输出、命中率和计时范围必须一致。

结果 `screen_passed` 只反映当前进程中的重复波动，不能据此推断跨重启收益。该接口不写入冷启动晋级历史。完整例子见 [HybridInfer 的 DeepSeek 八卡验证器](https://github.com/HiC4Sh1e/HybridInfer/blob/main/hybridinfer/ds41_report.py)。


### GLM-5.4 C1

`hybridrsi.glm54.Epoch` uses the Mode A Board and a revisioned inbox. Each
attempt has a separate directory. A controller may submit a validated
multi-repository proposal but cannot use the DS41 inner-loop evaluator as a
GLM correctness oracle. Cold arms use independently validated native and
candidate streams with 16 x 1024 output IDs. Promotion requires three or more
paired observations and an improvement above the calibrated A/A interval.
Only the separate native comparison checks the final 50% TPOT goal and 10%
TTFT guard. Hot switches and strategy changes have separate receipts.
`glm54_policy_host.shadow` checks a proposed source policy in a separate
process without device or promotion authority. Run the CPU suite with
`python -m unittest discover -s tests -v`.

## 分级搜索验收

`hybridrsi.evaluation.adaptive` 提供与旧终验隔离的配对判决、阶段切换、候选保留与去重。项目适配器显式选择 `adaptive-v1` 后生效。旧版活动仍依据原合同执行。参见 [验收与恢复](CAMPAIGNS.md)。


## 根据机池准入分段验收

使用 `hybridrsi.scheduler.segments` 的活动可将一个验收计划拆成多个独立预约。控制器用项目、任务、架构及如实估计的时长请求机池预判，设备选择和派发仍由机池完成。预计超过 `max_group_minutes`（默认 120 分钟）的可拆任务直接拆开。其余任务可立即准入时整组运行，繁忙、预判不可用或快照过期时只排队申请下一段。未获准的长组每隔 `replan_after_seconds`（默认 300 秒）复核一次，只有仍在排队且从未执行、任务归属和队列版本匹配，才允许条件撤换。已经运行的组保持原计划。

首段成功后固定主机。段间关闭进程并释放设备，后续段重新预约相同主机。没有窗口时由机池持久排队，不在设备上等待。复用的是已经结束并复核的测量结果，常驻进程的状态只在当前租约内有效。若设备、镜像、依赖、数据、代码或原始回执不符，拒绝跨段判决。首对早停后不预约下一对。单次常驻热切换、完整对照和独立精度检查各自保持完整。

控制器在活动的 `intents` 和每组的 `segments` 中保存选择、每段输入、约束、回执和原始证据摘要。恢复时重新核对已结束的段，继续尚未完成的段。用最终的实际租约总时长评估开销，队列等待和重复加载单独分析。相关背景见 [演进记录](EVOLUTION.md)。


## 并行准备与验证

活动设置 lookahead 后，可在候选测试期间生成下一批建议。只采纳当前父版本、静态复核通过且未出现过的变更。候选数量用于观察效率，高收益候选优先。项目适配器负责判定哪些变更能共享同一常驻进程，未认证版本走冷启动。

快速筛选每版使用四个固定输入。若两个输入长度组与总体未同时超过退化保护带，重新按完整工作量测试。精度始终由完整独立参考提供。相同主机、部署环境、模式、代码及绑定均匹配，且已完成的原始精度记录可回读，才允许免去重复精度请求。记录不足时重新验证，不将短测结果拼入完整对照。

elastic_screens 仅对独立候选首筛开放两路。主路运行、预算充足、有另一台可准入机器且并行预估优于串行时才可启动副路。双路各有工作树、预约、输入合同、原始回执和时限。控制器统一处理暂停、恢复和版本晋级。终验保持独立三对完整原生比较。
