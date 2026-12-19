# AI 协作日志

> 日期：2026-12-17（基础交付）、2026-12-19（追加 MCP 与安全案例加分项）。本项目是一人组，所有验证都在仓库根目录执行。
> 只记录实际发生、可复跑的事：不编造用户试用、模型对比或真实付费 API 调用。
> 自动测试不联网；真实 OpenAI 适配器用桩 SDK 验证调用契约，模型分支用 `FakeModel`。

## 一、逐次记录

| # | 我让 AI 做什么 | AI 给了什么 | 我怎么验证 | 结果（含失败与修正） |
|---|---|---|---|---|
| 1 | 对照 4 张作业要求截图和现有 17 个文件，先找会丢分的硬伤，不要直接重写 | 缺口清单：缺 `AGENTS.md`、`.env.example`、`docs/spec.md`；原有测试断言太弱；并给出几处可复现的边界缺陷 | 先读源码，再用最小 Python 探针在**修改前**实跑（结果见下方“修改前探针”），不靠猜 | 采纳为任务清单。后续每条都先变成回归测试；没有把“看起来能跑”当作通过 |
| 2 | 修规则解析：日期、优先级、课程标签和标题清洗 | `parser.py`：先长后短匹配相对日期；否定词先移除；冒号作为标签边界；标题只删日期助词和整词，不再全局删“交/点/分” | 修改前：`大后天` 得 12-19、`不着急的选做作业` 得 high、标题变成“重 复习 通规则 享报告”。修改后跑 `python -m unittest tests.test_parser -v`；最后又探针发现规则日期 `2026-12-250` 会被截成 12-25，补上尾部数字边界 | 17/17 通过。首跑 2 条失败：日期片段多吞了后面的空格，改为只吞“日/号”；一条断言把“通规则”当独立串，但它是“交通规则”的子串，改为统计完整词出现 1 次；尾部数字边界补进同一测试（测试方法数仍 17） |
| 3 | 修任务服务：ID 前缀、排序、提醒天数和输入边界 | `service.py`：空前缀/歧义前缀抛 `ValidationError`；`list` 按截止日、同日高优先级在前；`remind` 范围为 0–3650；输入折叠空白、去控制字符、限 500 字 | 修改前 `remove("")` 把 2 条任务变成 0 条；修改后 `python -m unittest tests.test_service -v`，并检查拒绝后任务仍在 | 14/14 通过。首跑 1 条失败：我把“交 报告”期望成“报告”，但实现有意不删单字“交”以免误伤“交通”；改用含“提交”的规范化样本，并保留该取舍 |
| 4 | 收紧模型输出这道“不可信输入”的关口 | `ai.py`：逐字段校验 title/priority/course/date；日期只收严格 `YYYY-MM-DD` 或 null；拒绝空值、超长、ESC/换行/双向控制符；非法即回退规则并记录原因 | 修改前探针：带 ESC 的标题和 `2026-12-22garbage` 都被接受。修改后 `python -m unittest tests.test_ai -v`；另用假 SDK client 验证提示词、模型名和超时参数 | 16/16 通过。`FakeModel` 覆盖合法、非法 priority/date/course、非 dict、异常五类；伪日期与 ESC 现在都会校验失败并 `source=rule` |
| 5 | 修 CLI：没有密钥时带 `--ai` 会不会直接失败？如何不谎称用了 AI？ | `cli.py`：`build_model` 捕获配置缺失并返回 None；添加后用实际 `ParseResult.source` 显示“AI 模型”或“规则解析（…已自动降级）”；未知 ID 返回非零 | 清空 `ASSISTANT_API_KEY` 后实跑 `python -m src.cli add "明天提交英语作文" --ai`；再跑 `python -m unittest tests.test_cli -v` | 7/7 通过。实跑退出码 0，新增成功，输出含“规则解析（AI 未配置或缺少 SDK，已自动降级）”；修复了原来构造模型就抛错、核心路径被 AI 配置拖垮的问题 |
| 6 | 让存储和边界测试更严格、可重复：损坏数据、原子写、密钥隔离 | `store.py` 对损坏 JSON/非数组/畸形记录报错；新增 `tests/support.py` 为每个用例建独立临时目录；补边界测试 | `python -m unittest tests.test_edge -v`（10 个）后跑当时全套 `python -m unittest discover -s tests -v` | 边界 10/10、当时全套 **64 tests OK**（加分项后最终为 72 tests OK）。首跑 CLI 测试有 1 条把“今天交今日小测”的标题写死，实际“今日”被当作日期词清洗；样本改成“今天交小测”，没有为了测试去破坏清洗规则 |
| 7 | 按评分表重写一页规格、README、AGENTS.md 和配置模板，并逐条核对测试名 | `docs/spec.md`、`README.md`、`AGENTS.md`、`.env.example`；含 AC1–AC6、边界 B1–B10、降级边界、8 问安全清单 | 用 `unittest` 实际列出当时的 64 个测试名逐一对照文档；实跑 README 的演示命令；`git grep` 查硬编码密钥 | AI 初稿写过不存在的 `test_absent_key_cli`，还说“核心模块不 import 模型客户端”；我核对后改成真实的 `test_add_ai_without_key_degrades_and_still_saves`，精确表述为“`openai` 导入失败也不影响核心”。当时 README 的 64 个测试与套件一致；加分项后同步为 72 |
| 8 | 整理 Git 历史；把改好的仓库写回原目录并做最终验收 | 按“模型→解析→服务→AI→存储→CLI→规格→规则→配置→README→日志→解析补查”的逻辑提交；每条提交只做一件事 | `git log --oneline`、`git status --short`、`git fsck`；在原目录再跑全套测试和无密钥现场命令；最后补查 `2026-12-250` 解析并同步文档计数 | 基础交付共 13 条提交（超过要求的 8 条），工作区干净；原目录复测通过，未提交任何任务 JSON、密钥或临时文件 |
| 9（12-19） | 按评分表追加“自己写 MCP 服务器”加分项，不引入第三方 MCP SDK | `src/mcp_server.py`：零依赖 stdio JSON-RPC 2.0 适配层，`initialize/ping/tools/list/tools/call`，6 个工具全部复用 `TaskService`；`tests/test_mcp.py` 8 个协议/工具测试；`src/cli.py` 只把 `db_path_from_env` 公开供复用 | 先跑 `python -m unittest tests.test_mcp -v` → 8/8；再跑全套 → **72 tests OK**；另用 `subprocess` 真启动 `python -m src.mcp_server`，从 stdin 发 initialize/tools/list/add_task/list_tasks，从 stdout 收到预期 JSON，stderr 为空、退出码 0 | 首跑即通过；真实子进程冒烟也通过（ID `d829a7ff`、截止 2026-12-23、标题“实验报告”）。未在 Claude Desktop/Cursor 等第三方客户端实测，文档按这个边界写 |
| 10（12-19） | 把已修复的模型输出 ESC 问题整理成可复核的安全案例，并同步全仓库测试与提交计数 | `docs/security-case.md`：修改前探针、影响、根因、`clean_text`/严格日期修复、回归测试和残余风险；README/AGENTS/规格/本日志把 64 改为 72、13 改为 14 并链接案例 | 用 `unittest` 实际列出 72 个测试名逐一对照文档；重跑全套 `python -m unittest discover -s tests -v`；执行 `git diff --check` 与 `git status --short` | 采纳。只整理真实发生并已修复的问题；该次完成时共有 14 条提交，当时未做真实用户试用、双模型对比或 Skill，也没有把这些写成已完成 |
| 11（12-19） | 整理同学 A 的真实试用反馈，并按反馈改进文档与降级提示 | 原始记录写入 `docs/user-trial.md`（已同意匿名、演示数据）；README 增加普通 PowerShell 打开说明和 `remind --days 0/3/30` 示例；`cli.describe_parse` 的无 AI 配置提示补充 `ASSISTANT_API_KEY`、`openai` 与 README 指引；没有采纳“必须用管理员打开 PowerShell”的错误因果，改为核实后写成“普通 PowerShell 即可，不需要管理员” | 逐条对照实际行为核实管理员说法；扩展 `test_add_ai_without_key_degrades_and_still_saves` 断言输出含 `ASSISTANT_API_KEY` 和 `README`；重跑全套 **72 tests OK**；再次检查 README 示例与 CLI 真实输出一致 | 采纳建议 2、3；建议 1 只采纳其真实困惑，不采纳错误原因。没有在修改后再次请同学 A 复测，不把未发生的回访写成已验证；最终 15 条提交 |

## 二、修改前探针（真实输出节选）

在尚未改动实现时，直接用 `python -` 调原函数，得到：

```text
大后天 = (datetime.date(2026, 12, 19), '后天')          # 应为 12-20，片段应为“大后天”
不着急选做 = high                                      # 应为 low
title = '重 复习 通规则 享报告'                         # 原意是“重点复习交通规则…分享报告”
course with colon = '编译原理：下周三交报告'            # 应为“编译原理”
control title accepted = '正常\x1b[31m红字'             # ESC 未拦
trailing garbage date accepted = 2026-12-22            # '2026-12-22garbage' 被截断接受
remove("") before = 2 -> True remaining= 0             # 空 ID 清空全部任务
```

这些探针后来都固化成了回归测试；修改前后行为都有记录，不是事后补写的“我验证过”。

## 三、200 字反思

这次 AI 最有用的不是多写代码，而是帮我发现“测试全绿”之外的风险：大后天被后天截胡、不着急被判成高优先级、空 ID 会让任务全被删、模型输出中的 ESC 能控制终端。原有 27 个测试没覆盖这些路径。我先用最小探针复现，再把边界写成回归测试，最后才改实现；过程中还发现 AI 写错过断言和测试名，我靠实跑和核对测试清单改正。最终保留零依赖核心与失败可降级的 AI 边界，没加好看却讲不清的功能。

## 四、答辩速记（2 分钟：AI 犯过的最有意思的错）

我选“空的 ID 前缀会把所有任务删光”。原来的 `remove` 直接写：

```python
remaining = [t for t in tasks if not t.id.startswith(task_id)]
```

当 `task_id == ""` 时，`startswith("")` 对每条任务都为真，第一次让 AI 生成的代码看起来很简洁，测试却只测了正常 ID。我没有靠“读代码感觉不对”，而是用两条探针任务调用 `remove("")`，看到存储从 2 条变成 0 条。修复不是加一个特判，而是把所有按 ID 的操作收口到 `_resolve`：先拒绝空串，再要求前缀只命中一条，歧义时抛 `ValidationError`，并补两条“不改变数据”的回归测试。这让我明白：AI 生成的核心操作要自己问“最坏输入是什么”，并用测试钉死。

## 五、加分项怎么讲（各 30 秒）

- **MCP 服务器**：它是适配层，不是第二个业务系统。`serve` 从 stdin 逐行读 JSON-RPC，`handle_message` 分发 `initialize / tools/list / tools/call`，每个工具最终调用 `TaskService`，所以业务校验与 CLI 一致。stdout 必须只写协议 JSON，日志不能混入；未知工具返回 JSON-RPC `-32602`，参数/业务校验失败写到工具结果的 `isError: true`。
- **安全案例**：原 `validate_model_output` 只检查非空和长度，带 ESC 的 title 被接受后直接 `print` 到终端。修复是 `clean_text` 共享校验 + 模型校验失败回退规则；`docs/security-case.md` 里有修改前证据、根因、修复和回归测试。
- **真实用户试用**：同学 A 本人完成主流程，认可提醒并愿意继续用，同时暴露了 PowerShell 入门和 `--ai` 配置指引的文档缺口；我们照实记录在 `docs/user-trial.md`，纠正“需要管理员”的错误建议，补文档、改提示并加测试，没有编造回访。

## 六、答辩前自查（能脱稿讲再勾）

- [ ] 能解释 `parse_due_date` 为什么先匹配“大后天”、再匹配“后天”
- [ ] 能解释 `validate_model_output` 为什么不直接信任模型的 JSON，失败为什么要降级
- [ ] 能讲清 `_resolve` 如何同时防住空 ID、误删多条和未知 ID
- [ ] 能解释 `TaskStore.save` 的临时文件 + `fsync` + `os.replace` 为什么不会留下半截 JSON
- [ ] 能说清“规则解析 / AI 模型 / 降级”三种结果在 `ParseResult.source` 里如何区分
- [ ] 能说清 `mcp_server.py` 中协议层错误（JSON-RPC error）和工具层错误（`isError`）的区别
- [ ] 能复述安全案例：哪个字段、什么输入、修复前后行为、回归测试叫什么
