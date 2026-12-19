# 课程截止提醒助手 · 规格（v1）

> 一页纸规格：问题、功能范围、可检验的验收标准、边界和“不做什么”。
> 行为有变化时先改本文件和对应测试，再改实现。

## 1. 问题与目标

课程群里的“下周三前交实验报告”“明天记得交作业”很容易看过就忘，手动录入日历又要拆日期、填课程、设优先级。这个工具把一句自然语言转成一条结构化任务，按截止日展示，并列出未来 N 天内要交的事项。

- **目标用户**：我自己和身边同学（一人一组，命令行本地工具）。
- **要解决的真问题**：一句话 → 可排序、可倒计时、可标记完成的任务；核心功能离线可用。
- **成功标准**：新同学照 README 在 5 分钟内跑通；不配任何模型也能完成增、查、提醒、完成、删除；AI 只是可选增强。

## 2. 功能范围

| 命令 | 行为 | 输出 |
|---|---|---|
| `add "文本" [--ai]` | 从自然语言抽取标题、截止日、课程标签、优先级并保存 | 任务 ID、截止日、优先级、实际解析来源 |
| `list` | 列出全部任务（含已完成），按截止日升序；同日高优先级在前 | 倒计时、状态、标题、课程 |
| `remind --days N` | 只列出 **今天到今天+N 天（两端都含）** 未完成的任务；按截止日、优先级排序 | 提醒列表；N 默认 7，范围 0–3650 |
| `done <ID前缀>` | 标记完成；已完成的不会再出现在 `remind` | 成功/未找到 |
| `rm <ID前缀>` | 删除任务 | 成功/未找到 |
| `stats` | 总数、已完成、待办、逾期（未完成且截止日早于今天） | 四个数 |

任务 ID 是 8 位小写十六进制；命令可输入**唯一前缀**。空 ID 或同时匹配多条的前缀会报错，不修改数据。数据仅存本地 JSON，默认 `~/.deadline_assistant/tasks.json`，可用 `ASSISTANT_DB` 覆盖。

### 规则解析（无模型时的完整路径）

- **日期**：`2026-12-25`、`2026/12/25`、`2026年12月25日`、`12月25日`、`12/25`；`今天/明天/后天/大后天`；`N天后`、`N周后`；`周几/本周几/下周几/下下周几`；`月底/月末`。不带年份按当年，已过去的日期照实保存；无法解析的日期不猜测，末尾多出的数字也不截断（`2026-12-250` 不是合法日期）。
- **优先级**：出现“重要/紧急/必交/尽快/DDL”等为 high；“可选/有空/选做”等为 low；`不急/不着急/不重要` 是否定词，不会把“急/重要”误判为 high；否则 normal。
- **课程**：`#标签` 或 `【课程】`；未标注为空串。
- **兜底**：规则完全没找到日期时，按**明天**创建，并将 `date_inferred` 标为 true（不假装识别出了日期）。
- **清洗标题**：去掉日期、标签、优先级词和日期旁的“前/之前”，保留“交通/重点/分享”等正文用词。

## 3. AI 增强的边界

只有显式加 `--ai` 才尝试调用大模型；默认路径不联网。真实适配器使用 OpenAI 兼容的 Chat Completions，要求返回一个 JSON 对象：

```json
{"title": "实验报告", "due_date": "2026-12-23", "course": "编译原理", "priority": "high"}
```

模型输出一律视为**不可信输入**，逐字段校验：`title` 为非空字符串且 ≤120 字符；`priority` 只能是 `low/normal/high`；`course` 为字符串且 ≤40 字符；`due_date` 为严格 `YYYY-MM-DD` 的真实日期或 `null`；拒绝控制/格式字符。任一字段不合法、模型未配置、SDK 缺失或调用异常，都回退规则解析，并把 `source` 标为 `rule`、记录降级原因；CLI 如实显示来源，不把降级说成 AI。缺少 `ASSISTANT_API_KEY` 时即使带 `--ai` 也不应失败。

自动测试不联网、不需要真实密钥：用 `FakeModel` 注入合法/非法载荷，用假的 SDK client 验证真实适配器的调用参数与提示词。真实接口需自备密钥后手动验证，仓库不记录密钥。

## 4. 验收标准（可自动检查）

| 编号 | 验收条件 | 对应测试（`tests/`） |
|---|---|---|
| AC1 | 输入 `#编译原理 重要：下周三提交实验报告`（以 2026-12-17 周四为今天）：标题为“实验报告”，截止 2026-12-23，优先级 high，课程“编译原理”，来源 rule | `test_ac1_add_task_with_rule` |
| AC2 | `list` 包含全部任务，按截止日升序，同日 high 在 normal 前 | `test_ac2_list_all_sorted`；CLI: `test_full_command_flow` |
| AC3 | `remind --days 7` 只返回今天至第 7 天（含边界）内、未完成的任务；第 8 天、逾期、已完成均排除；按日期/优先级排序；N=0 只含今天；负数、>3650、非整数拒绝 | `test_ac3_remind_window`、`test_ac3_zero_days_means_today`、`test_remind_days_upper_bound_and_type`、`test_edge_negative_days` |
| AC4 | `done` 后不再提醒但仍可 `list`；`rm` 彻底删除；未知 ID 返回未找到；空/歧义前缀报错且不改数据 | `test_ac4_mark_done_then_remind_and_remove`、`test_ac4_unknown_id_returns_false`、`test_ac4_empty_id_is_rejected_without_touching_tasks`、`test_ac4_ambiguous_prefix_is_rejected_without_change` |
| AC5 | `stats` 的 total/done/pending/overdue 与构造的数据一致 | `test_ac5_stats` |
| AC6 | 假模型返回合法载荷时，任务字段来自模型且来源为 model；非法载荷回退规则 | `test_ac6_ai_enhanced_add`、`test_ac6_invalid_model_falls_back_to_rule`、`test_fake_model_valid_output`、`test_fake_model_invalid_priority_falls_back_to_rule` |

## 5. 边界与失败路径（至少 3 条，实际覆盖更多）

| 编号 | 边界 | 期望行为 | 测试 |
|---|---|---|---|
| B1 | 输入为空或纯空白 | `ValidationError`，不创建任务文件 | `test_edge_empty_input` |
| B2 | 文本里没有日期 | 规则或模型给 null 时都默认明天，并标记推断 | `test_edge_no_date_defaults_tomorrow` |
| B3 | `remind --days -1` 或过大/布尔值 | `ValidationError`，不返回提醒 | `test_edge_negative_days`、`test_remind_days_upper_bound_and_type` |
| B4 | “大后天”/“不急但重要”/“重点交通规则”/`2026-12-250` | 分别得到 +3 天、high、保留正文、不把末尾多一位的日期截成合法日期（不被短词、单字清洗或部分匹配误伤） | `test_big_after_tomorrow_is_not_swallowed_by_after_tomorrow`、`test_priority_low_and_negation`、`test_title_keeps_meaningful_words`、`test_invalid_date_is_not_guessed` |
| B5 | 空 ID 前缀、歧义前缀、未知 ID | 空/歧义报错且数据和完成状态不变；未知返回 False/非零退出 | `test_ac4_empty_id_is_rejected_without_touching_tasks`、`test_ac4_ambiguous_prefix_is_rejected_without_change`、`test_unknown_done_and_remove_return_nonzero` |
| B6 | JSON 损坏、顶层不是数组、记录字段类型不对 | 明确 `ValidationError`，不静默把 `"false"` 当成布尔值 | `test_corrupted_store_json`、`test_store_top_level_must_be_list`、`test_malformed_task_record_is_rejected` |
| B7 | 模型输出不是对象、标题空/超长、priority/date/course 非法、夹带 ESC 或双向控制符、调用异常 | 校验失败或调用异常，自动回退规则且结果无控制字符 | `test_invalid_title_or_priority_falls_back`、`test_invalid_course_or_empty_date_falls_back`、`test_fake_model_garbage_after_iso_date_is_rejected`、`test_terminal_escape_in_model_title_is_rejected_and_never_survives`、`test_model_exception_falls_back` |
| B8 | 带 `--ai` 但没密钥/没装 SDK | 仍然按规则创建成功，退出码 0，并显示已降级 | `test_add_ai_without_key_degrades_and_still_saves`、`test_build_model_without_key_returns_none` |
| B9 | 用户输入夹带 ESC、换行、超过 500 字 | 控制字符被清理、空白折叠；超长拒绝；模型字段里的控制字符直接拒绝 | `test_input_control_characters_are_removed_before_storage`、`test_input_is_normalized_and_limited`、`test_control_chars_in_course_are_rejected` |
| B10 | 原子写入中途或成功后的临时文件 | 成功保存后目录只留下 `tasks.json`，不残留 `.tmp` | `test_atomic_save_leaves_no_temporary_file` |

## 6. 约束、安全与依赖

- Python 3.8+；核心与自动测试只用标准库。只有 `add --ai` 需要可选依赖 `openai>=1.0`，不装也不影响任何核心命令。
- 密钥只通过环境变量 `ASSISTANT_API_KEY` 读取，模型名用 `ASSISTANT_MODEL`（默认 `gpt-4o-mini`）；不接收命令行密钥、不写入任务文件、日志或 `.env.example`。`.env.example` 的值留空，`.gitignore` 排除 `.env*`、`*.key`、任务 JSON、缓存与临时文件。
- 依赖是真实的：`requirements.txt` 不列核心不需要的包；测试不联网、不需要真实 key，固定日期 `2026-12-17` 并用假模型/桩 SDK 隔离外部服务。
- 存储用“同目录临时文件 + fsync + `os.replace`”原子替换；读取严格校验，损坏文件明确报错而非覆盖。
- 输入上限 500 字符；标题 120、课程 40；终端展示字段统一过滤/拒绝控制字符，降低终端转义注入风险。

## 7. 不做什么（Non-goals）

不做 GUI/网页/移动端，不做多用户、云同步或数据库；不做后台常驻、系统通知、邮件/微信推送（提醒只在运行 `remind` 时打印）；不自动读取课程群，用户手动把一句话交给 `add`；不解析具体时刻、时区、农历或节假日；不做编辑、延后、重复任务、搜索、导出、撤销；不做通用问答。以上都留给后续迭代，不进入本次范围。

## 8. 加分项（v1 附加交付）

### 8.1 项目专属 MCP stdio 服务器

- 入口 `python -m src.mcp_server`，零第三方依赖；stdin/stdout 逐行收发 JSON-RPC 2.0，stdout 只写协议消息。
- 支持 `initialize`、`ping`、`tools/list`、`tools/call`；声明并实现 6 个工具：`add_task`、`list_tasks`、`remind_tasks`、`complete_task`、`remove_task`、`stats`。
- 每个工具复用 `TaskService`，不复制业务规则；`add_task` 的 `use_ai=true` 沿用同一模型校验/降级边界；缺密钥也仍按规则添加。
- 错误分层：未知工具/非法协议请求走 JSON-RPC `error`（如 `-32602`、`-32601`）；工具参数或业务校验失败写进工具结果 `isError: true`，不能导致服务器崩溃。
- 自动测试 `tests/test_mcp.py` 共 8 个：初始化与协议版本、工具列表、全流程、提醒窗口/完成、删除/统计、错误参数、未知工具、坏 JSON 后继续服务；另用真实子进程 `python -m src.mcp_server` 通过 stdin/stdout 冒烟验证。未在 Claude Desktop/Cursor 等第三方 GUI 客户端实测，不写成已验证。
- 不实现 resources、prompts、sampling、HTTP/SSE 传输；这是有边界的“工具型 MCP 服务器”，不是完整 MCP 平台。

### 8.2 终端控制字符安全案例

- `docs/security-case.md` 记录从初版 AI 协作代码中复现的“模型标题夹带 ESC 控制序列并原样进入终端输出”问题，包含修改前真实探针、影响、根因、修复、回归测试和残余风险。
- 回归测试：`test_terminal_escape_in_model_title_is_rejected_and_never_survives`、`test_control_chars_in_course_are_rejected`、`test_input_control_characters_are_removed_before_storage` 等。

### 8.3 真实用户试用

- 2026-12-19，非项目成员同学 A（已同意匿名记录）按 README 实际跑通 `add`、`list`、`remind --days 7`、`done`、`stats` 和无密钥 `--ai`；全程使用演示数据，没有写入真实任务。
- 同学 A 认可提醒结果并愿意继续使用，原始卡点、反馈原话与建议记录在 `docs/user-trial.md`。
- 按反馈落地的改动：README 补充普通 PowerShell 打开方式（明确**不需要管理员**）、`remind --days` 多个示例；CLI 的无可用 AI 配置提示增加 `ASSISTANT_API_KEY`、`openai` 和 README 指引，并在 CLI 测试中断言。
- 没有在修改后再次请同学 A 复测；未做双模型对比或自写 Skill。这些奖励项需要真实模型调用或额外产物，不虚构数据。

## 9. 完成定义

从仓库根目录运行 `python -m unittest discover -s tests -v`，**72 个测试**全绿（含 8 个 MCP 测试）；按 README 的无密钥流程现场跑通 `add → list → remind → done → rm → stats`；`python -m unittest tests.test_mcp -v` 全绿；`git log --oneline` 至少有 8 条有意义的提交；文档中的验收编号、测试名和实际行为一致，加分项只记录真实完成的 MCP 服务器、安全案例和 1 次真实用户试用。
