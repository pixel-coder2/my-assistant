# AGENTS.md — 给 AI 编程助手的项目规则

> 这是本项目真实使用的 AI 协作规则：开始改代码前先读 `docs/spec.md`、`README.md`
> 和 `docs/ai-log.md`（涉及输出安全时再读 `docs/security-case.md`，涉及用户反馈时再读 `docs/user-trial.md`）。如果用户要求与这些规则冲突，先说清影响并取得确认，不要默默越界。

## 1. 不可妥协的项目边界

- 这是 **Python 3.8+ 的命令行本地工具**，核心与测试只用标准库。不要为了“高级”加数据库、Web 框架或测试框架。
- **AI 是可选增强**：只有 `add --ai` 才尝试调用模型。没有密钥、没装 `openai`、模型异常或输出非法时，必须回退到 `parser.py` 并成功完成任务。
- **密钥只在环境变量** `ASSISTANT_API_KEY` 中读取（模型名 `ASSISTANT_MODEL`）。不得写进源码、测试、文档、示例、提交历史、日志或异常消息；不得新增接收密钥的命令行参数。
- **模型输出是 untrusted input**：必须在 `ai.validate_model_output` 逐字段校验后再转成任务；不能直接 `Task(**payload)`，也不能绕过校验“先跑通”。
- **业务核心不依赖模型**：增删改查、排序、提醒窗口、统计都在 `service.py`/`store.py`；不要把模型调用塞进这些路径。
- **MCP 只是适配层**：`src/mcp_server.py` 的六个工具必须复用 `TaskService`，不要复制一套业务规则；stdio 的 stdout 只能写协议 JSON，不能混入 `print` 日志。协议层错误走 JSON-RPC error，工具参数/业务校验错误放工具结果的 `isError: true`。
- 数据只写本地 JSON；不允许为了让演示好看而提交真实任务数据、`.env`、密钥或用户隐私。
- 保持范围小。新增功能前先看 `docs/spec.md` 的 Non-goals；超出范围的想法写进建议，不直接做。

## 2. 不可破坏的数据与安全约束

- 任务字段：`id` 8 位小写十六进制、`title` 1–120 字符、`course` ≤40、`priority ∈ {low, normal, high}`、`done` 必须是布尔值、`due_date` 必须是真实日期。
- `title/course` 不允许控制/格式字符（含 ESC、换行、双向覆盖符）；展示前需要过滤。用户文本先折叠空白并限长 500。
- 保存用同目录临时文件 + `fsync` + `os.replace`；读取损坏 JSON、非数组顶层、畸形记录时应抛 `ValidationError`，不要静默修正或覆盖。
- ID 匹配只接受**唯一前缀**；空 ID、有歧义的前缀必须拒绝且不修改数据。不要让空串的 `startswith("")` 匹配所有任务。
- 模型日期只接受严格的 `YYYY-MM-DD` 或 `null`；`2026-12-22garbage`、带时间的字符串、`2026-02-30` 都不合法。
- 任何依赖必须是真实、必要的；`.env.example` 只列变量名并留空；`.gitignore` 必须覆盖 `.env*`、`*.key`、任务 `*.json`、缓存与临时文件。
- MCP 工具输入同样经过 `TaskService`/`Task` 校验，不能因为“调用方是 AI”就跳过长度、控制字符、ID 前缀或提醒窗口限制。

## 3. 改代码的固定流程

1. 读相关模块、`docs/spec.md` 和已有测试，明确对应 AC/边界编号。
2. 若是 bug，先用最小 Python 探针或一条会失败的测试复现；不要凭感觉改。
3. 小步修改；新行为先补/改测试，再改实现。修复后重跑全部 `python -m unittest discover -s tests -v`。
4. 更新 `docs/spec.md`（验收或边界变化时）、`README.md`（命令/配置变化时）；若做了有意义的 AI 协作，当晚在 `docs/ai-log.md` 如实加一行。
5. 一个提交只做一件有意义的逻辑事；提交信息用 `fix(parser): ...`、`test(cli): ...`、`docs(spec): ...` 这类格式。不要补造历史、改作者、写假日期或批量堆无意义提交。

## 4. 测试要求

- 所有验收标准 AC1–AC6、至少 3 条边界、至少 1 条假模型测试必须存在且可重复；当前完整套件 **72 个测试**（其中 8 个 `test_mcp.py` 覆盖 MCP 协议和工具）。
- 日期相关断言固定 `TODAY = 2026-12-17`；每个用例使用独立临时目录，禁止读写真实的 `~/.deadline_assistant/tasks.json`。
- 自动测试不联网、不需要真实密钥；真实 OpenAI 适配器用桩 client 测调用契约，模型分支用 `FakeModel` 测合法、非法与异常。
- MCP 测试用 `io.StringIO` 覆盖 stdio 行协议，并至少用真实子进程冒烟验证 `python -m src.mcp_server`；没有第三方客户端实测时不能写成“已在 Cursor/Claude Desktop 验证”。
- 测试必须检查**行为结果**（字段值、顺序、数量、不变量），不要只断言“函数不报错”。

## 5. AI 协作日志规则

`docs/ai-log.md` 只写实际发生的事：让 AI 做了什么、它给了什么、**怎么验证**、结果中哪些被采纳、哪些被改掉或拒绝。保留真实错误和复现命令；没有验证过的“我测试过”不能写。不得抄组外代码或虚构用户试用、模型对比数据。

真实用户试用原始反馈在 `docs/user-trial.md`：只能整理和引用真实记录，不能补写成没发生的回访或好评；用户建议中的事实错误（例如“必须用管理员 PowerShell”）要先核实，再决定怎么改文档。

## 6. 提交前审查清单（8 问，全部要有答案）

1. **有没有密钥或令牌可能进入仓库？** 没有。只有 `ASSISTANT_API_KEY` 变量名；`.env.example` 值为空；日志不记录真实值；提交前用 `git grep -nE "(sk-|api_key\\s*=)"` 和 `git status` 复核。
2. **AI 不可用时核心还能用吗？** 能。`parse_task` 捕获模型缺失/异常/非法输出并回退规则；`test_add_ai_without_key_degrades_and_still_saves` 实跑无密钥 `--ai` 仍创建成功；`openai` 导入失败也不影响核心模块导入。
3. **模型输出逐字段校验了吗？** 是。title/priority/course/due_date 全在 `validate_model_output` 检查；控制字符、空值、超长、伪日期均拒绝并降级。
4. **用户输入有边界保护吗？** 有。空/纯空白、非字符串、>500 字、控制字符、非法天数、负数、空/歧义 ID 都有校验与测试。
5. **数据损坏会不会静默写坏？** 不会。损坏 JSON/非数组/畸形记录抛 `ValidationError`；保存走临时文件原子替换；测试确认不残留 `.tmp`。
6. **依赖真实且最小吗？** 是。核心零第三方依赖；`openai` 只在真实 `--ai` 适配器可选使用；测试用假模型和桩 SDK，不靠 mock 网络假装集成。
7. **测试独立可重复吗？** 是。72 个 unittest（含 8 个 MCP 测试）；固定日期、独立临时目录、无网络/无真实密钥；`python -m unittest discover -s tests -v` 全绿。
8. **文档和提交诚实一致吗？** 是。AC/边界编号逐一对应实际测试名；README 写实际命令和降级行为；`git log` 是真实的递增提交，不写虚构的用户反馈、模型对比或未实测的第三方客户端；加分项只写真正做完的 MCP、安全案例和真实用户试用。

## 7. 常用验证命令（仓库根目录）

```powershell
python -m unittest discover -s tests -v
python -m unittest tests.test_mcp -v
python -m src.cli list
python -m src.cli remind --days 7
git log --oneline
git status --short
```

需要 AI 时才设置 `$env:ASSISTANT_API_KEY`，并且只在当前终端会话里设置，不写入文件。
