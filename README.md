# 课程截止提醒助手

把课程群里的一句“下周三前交实验报告”变成一条能排序、能倒计时、能提醒的本地任务。
**核心零第三方依赖；大模型只是可选的解析增强，没有密钥也能完整使用。**

- 适合谁：课程作业、实验报告、小测等截止事项容易看漏的同学（命令行本地工具）。
- 一句话演示：`python -m src.cli add "#编译原理 重要：下周三提交实验报告"` → 截止 2026-12-23、优先级高、课程“编译原理”、标题“实验报告”。
- 诚信说明：自动测试不联网、不调用真实付费 API；真实模型适配器用桩 SDK 验证调用契约，没有虚构用户反馈或双模型对比数据。已完成三项加分项：自带零依赖 stdio MCP 服务器、终端控制字符安全案例、1 次真实同学试用。

## 5 分钟跑起来

环境：Python 3.8+（本机验证用 Python 3.14），核心与测试无需 `pip install`。以下 PowerShell 命令都在**仓库根目录**执行。

> **第一次用 PowerShell？** 按 Win 键，输入并打开 **Windows PowerShell**（普通窗口即可，**不需要管理员身份**）。下面的代码块第一行会进入本机项目目录；如果项目放在别处，只改那一行路径。看到 `PS C:\...\my-assistant>` 提示符后再继续。

```powershell
cd "C:\Users\20439\WorkBuddy\2026-12-17-12-11-17\my-assistant"

# 1) 自动测试：72 个，固定日期、独立临时目录、不需要密钥或网络
python -m unittest discover -s tests -v

# 2) 用单独的演示数据文件，避免碰真实任务（该 json 已被 .gitignore 忽略）
$env:ASSISTANT_DB = (Join-Path $PWD "demo-tasks.json")
Remove-Item Env:ASSISTANT_API_KEY -ErrorAction SilentlyContinue   # 确认演示规则路径

# 3) 添加三条任务
python -m src.cli add "#编译原理 重要：下周三提交实验报告"
python -m src.cli add "明天下午提交线性代数作业"
python -m src.cli add "今天交小测"

# 4) 查看、提醒、完成、统计
python -m src.cli list
python -m src.cli remind --days 7
python -m src.cli done <把这里换成 list 里的 ID 前 4 位>
python -m src.cli stats
```

2026-12-17 的实测片段（ID 每次生成都是随机值）：

```text
$ python -m src.cli remind --days 7
今天起 7 天内到期 3 条：
[2a3e2613] 2026-12-17 | 今天截止 | 中优先 | 待办 | 交小测
[ab057951] 2026-12-18 | 明天截止 | 中优先 | 待办 | 线性代数作业
[e5169dd0] 2026-12-23 | 还有6天 | 高优先 | 待办 | 实验报告 #编译原理

$ python -m src.cli done e5169dd0
已标记完成

$ python -m src.cli stats
总计 3 | 已完成 1 | 待办 2 | 逾期 0
```

> 数据默认保存到 `~/.deadline_assistant/tasks.json`；上面的 `ASSISTANT_DB` 只在当前终端会话生效。用完删除 `demo-tasks.json` 即可。

## 命令一览

| 命令 | 作用 |
|---|---|
| `add "自然语言" [--ai]` | 添加任务；不加 `--ai` 时只走规则解析，不联网 |
| `list` | 列出全部任务（含已完成），按截止日升序；同一天高优先级在前 |
| `remind --days N` | 今天到第 N 天（两端都含）内到期且未完成的任务；默认 7，范围 0–3650 |
| `done <ID前缀>` | 标记完成；完成后仍可在 `list` 中看到“已完成”，但不再提醒 |
| `rm <ID前缀>` | 删除任务；空 ID、歧义前缀会被拒绝且不改数据 |
| `stats` | 总数 / 已完成 / 待办 / 逾期（未完成且截止日早于今天） |

常用提醒示例（PowerShell）：

```powershell
python -m src.cli remind             # 默认看未来 7 天
python -m src.cli remind --days 3    # 只看未来 3 天
python -m src.cli remind --days 0    # 只看今天
python -m src.cli remind --days 30   # 看未来 30 天
```

支持的日期写法：`2026-12-25`、`2026/12/25`、`2026年12月25日`、`12月25日`、`12/25`、`今天/明天/后天/大后天`、`3天后`、`2周后`、`周五/本周五/下周三/下下周三`、`月底/月末`。无日期时默认**明天**并在内部标记 `date_inferred`；不带年份按当年处理。完整规则和边界见 [docs/spec.md](docs/spec.md)。

## 配置 AI（可选）

只有显式加 `--ai` 才会尝试调用大模型；没密钥、没装 SDK、网络或输出异常都会**自动降级**到规则解析，添加任务仍然成功。适合演示时断网、答辩现场没有 API Key 的情况。

```powershell
pip install "openai>=1.0"        # 可选依赖，核心与测试不需要
$env:ASSISTANT_API_KEY = Read-Host "粘贴 API Key（只进当前终端环境变量，不写入仓库）"
$env:ASSISTANT_MODEL = "gpt-4o-mini"   # 可选，默认即 gpt-4o-mini
python -m src.cli add "下周五前把机器学习作业交了，重要" --ai
```

- 密钥只从环境变量 `ASSISTANT_API_KEY` 读取，不提供命令行密钥参数，不写进任何文件、日志或异常信息。
- `.env.example` 只是变量清单且值为空；程序**不会**自动读取 `.env`，请在终端或系统环境变量里设置。
- 模型必须返回一个 JSON 对象，字段为 `title / due_date / course / priority`。落库前逐字段校验：标题非空且 ≤120 字、课程 ≤40 字、优先级只能是 `low/normal/high`、日期只收严格 `YYYY-MM-DD` 或 `null`；任何控制/格式字符（如 ESC）直接拒绝并回退规则。
- 无密钥时实跑 `--ai` 的真实输出：

```text
$ python -m src.cli add "明天提交英语作文" --ai
已添加 [01ea10df] 英语作文
截止: 2026-12-18 | 优先级: 中 | 课程: 未标注
解析: 规则解析（未检测到可用 AI 配置，已自动降级；设置 ASSISTANT_API_KEY 并安装 openai 后重试，详见 README 的“配置 AI（可选）”）
```

真实的 OpenAI 调用需要你自备密钥后手动验证；自动测试用 `FakeModel` 和假 SDK client 验证代码路径，不把未跑过的网络调用写成已验证。

## 加分项一：项目专属 MCP 服务器（零第三方依赖）

`src/mcp_server.py` 是一个可被 MCP 客户端启动的 stdio 服务器：stdin/stdout 逐行收发 JSON-RPC 2.0，只实现工具调用所需的 `initialize / ping / tools/list / tools/call` 子集。它不需要官方 MCP SDK，也没有复制业务逻辑；每个工具调用都复用同一个 `TaskService`，所以提醒窗口、ID 前缀、输入校验和 AI 降级规则与 CLI 完全一致。

启动方式（由 MCP 客户端执行，不需要你手动一直开着；手动直接运行会等待 stdin 输入）：

```powershell
python -m src.mcp_server
```

工具：`add_task`（可选 `use_ai=true`）、`list_tasks`、`remind_tasks(days=7)`、`complete_task(id_prefix)`、`remove_task(id_prefix)`、`stats`。无密钥时 `add_task(use_ai=true)` 同样降级；校验失败以工具结果 `isError: true` 返回，未知工具是 JSON-RPC `-32602`；stdout 只写协议消息，不打印日志。

客户端配置示例（把 `cwd` 换成你的项目实际绝对路径；可选的 `use_ai` 需要密钥时，把密钥放在环境变量中，不要写进 JSON）：

```json
{
  "mcpServers": {
    "deadline-assistant": {
      "command": "python",
      "args": ["-m", "src.mcp_server"],
      "cwd": "C:/path/to/my-assistant",
      "env": {"ASSISTANT_DB": "D:/deadline-data/tasks.json"}
    }
  }
}
```

验证：`python -m unittest tests.test_mcp -v`（8 个测试，覆盖初始化、协议版本、工具列表、全流程、错误参数、未知工具与坏 JSON）。另用真实子进程通过 stdin/stdout 冒烟验证了初始化和 `add_task` / `list_tasks`；未在 Claude Desktop、Cursor 等具体第三方客户端里实测。

## 加分项二：终端控制字符安全案例

初始 AI 协作代码里的 `validate_model_output` 只检查了标题非空和长度，带 ESC 的模型标题会被接受并原样打印到终端。修复前探针输出、根因、修复方式、回归测试和残余风险都整理在 [docs/security-case.md](docs/security-case.md)；这不是虚构案例，`test_terminal_escape_in_model_title_is_rejected_and_never_survives` 等测试可以复跑。

## 加分项三：真实用户试用（2026-12-19）

非项目成员同学 A（已同意匿名记录）按 README 实际完成了添加、列表、提醒、完成、统计和无密钥 `--ai`；认为提醒结果正确，也愿意继续使用。原始反馈、卡住的地方、我们逐条核实后的处理都记录在 [docs/user-trial.md](docs/user-trial.md)。

反馈后实际做了三处改进：README 写明普通 PowerShell 即可、**不需要管理员**并提供进入项目目录的说明；`--ai` 未配置时提示 `ASSISTANT_API_KEY` 和 README 的配置章节；README 补充 `remind --days 0/3/30` 示例。没有在修改后再次请同学 A 复测，也不把没有发生的回访写成已验证。

## 测试与验收

```powershell
python -m unittest discover -s tests -v    # 72 tests OK
```

| 验收 | 覆盖内容 | 主要测试 |
|---|---|---|
| AC1 | 自然语言添加，抽取标题/截止日/优先级/课程 | `test_ac1_add_task_with_rule` |
| AC2 | `list` 包含全部任务，按截止日排序、同日高优先级在前 | `test_ac2_list_all_sorted`、`test_full_command_flow` |
| AC3 | 提醒窗口含两端，排除逾期/已完成/超窗；排序；非法天数 | `test_ac3_remind_window`、`test_ac3_zero_days_means_today`、`test_remind_days_upper_bound_and_type` |
| AC4 | 完成、删除、未知 ID、空/歧义前缀不改数据 | `test_ac4_*` 四个、`test_unknown_done_and_remove_return_nonzero` |
| AC5 | 总数/完成/待办/逾期统计 | `test_ac5_stats` |
| AC6 | 假模型合法字段被采用、非法输出降级 | `test_ac6_*`、`test_fake_model_*` |

评分要求的“至少 3 个边界”实际写了 **10 组**（B1–B10），见 [docs/spec.md](docs/spec.md) 第 5 节；假模型测试覆盖合法载荷、非法 priority/date/course、非对象、异常、控制字符等。所有测试不联网、不依赖真实密钥，日期固定为 2026-12-17，每个用例使用独立临时目录。

## 安全与质量审查 8 问

1. **有没有密钥或令牌可能进入仓库？** 没有。只从环境变量 `ASSISTANT_API_KEY` 读取；`.env.example` 值为空；`.gitignore` 排除 `.env*`、`*.key`、任务 `*.json`、缓存和临时文件；提交前用 `git grep` 与 `git status` 复核。
2. **AI 不可用时核心还能用吗？** 能。无密钥、缺 SDK、调用异常、模型输出非法都回退到规则解析；CLI 的 `test_add_ai_without_key_degrades_and_still_saves` 实跑无密钥 `--ai` 仍创建成功，并如实显示“已自动降级”。
3. **模型输出逐字段校验了吗？** 是。`validate_model_output` 检查 title/priority/course/date；拒绝空值、超长、伪日期、`2026-12-22garbage`、带时间字符串、ESC/双向控制符，失败回退规则且 `source=rule`。
4. **用户输入有边界保护吗？** 有。空/纯空白、非字符串、>500 字、控制字符、负数/过大提醒天数、空或歧义 ID 都有测试；空 ID 不再可能匹配全部任务。
5. **数据损坏会不会静默写坏？** 不会。损坏 JSON、非数组顶层、字段类型错误都明确抛 `ValidationError`；保存用同目录临时文件 + `fsync` + `os.replace`；测试确认没有 `.tmp` 残留。
6. **依赖真实且最小吗？** 是。核心只用标准库；`openai>=1.0` 只供真实 `--ai` 适配器可选使用；测试用 `FakeModel` 和桩 SDK，不靠 mock 网络假装真实集成。
7. **测试独立可重复吗？** 是。72 个 `unittest`（含 8 个 MCP 协议/工具测试），固定日期 `2026-12-17`、独立临时目录、不联网、不需要真实 key；一条命令全绿。
8. **文档与提交诚实一致吗？** 是。AC1–AC6、B1–B10 与实际测试名逐条对应；`docs/ai-log.md` 保留修改前探针输出、失败断言和修正；当前 Git 历史为 15 条按逻辑拆分的提交，没有虚构用户反馈或模型对比数据。

完整的 AI 协作规则和 8 问清单在 [AGENTS.md](AGENTS.md)；逐条协作记录与 200 字反思在 [docs/ai-log.md](docs/ai-log.md)。

## 项目结构

```text
my-assistant/
├── README.md                 五分钟上手、验收、8 问清单
├── AGENTS.md                 给 AI 助手和后续维护者的项目规则
├── requirements.txt          核心零依赖，仅说明可选 openai
├── .env.example              变量清单（密钥值留空）
├── .gitignore                 密钥、任务 JSON、缓存、临时文件
├── docs/
│   ├── spec.md               一页纸规格：范围 / 非目标 / AC / 边界
│   ├── ai-log.md             AI 协作日志、真实探针、200 字反思、答辩速记
│   ├── security-case.md      ESC 终端转义漏洞的复现、根因、修复与验证
│   └── user-trial.md         同学 A 的真实试用原始记录、建议与处理
├── src/
│   ├── models.py             Task 数据模型、字段校验、控制字符检查
│   ├── parser.py             规则解析器（无模型兜底）
│   ├── ai.py                 模型适配器 + 严格输出校验 + FakeModel
│   ├── store.py              JSON 原子持久化与严格加载
│   ├── service.py            业务逻辑：增删、排序、提醒、统计
│   ├── cli.py                命令行参数、格式化、降级提示
│   └── mcp_server.py         零依赖 stdio MCP 服务器（复用 TaskService）
└── tests/
    ├── support.py            独立临时目录与固定测试日期
    ├── test_parser.py        17 个规则解析测试
    ├── test_service.py       14 个 AC 与排序/边界测试
    ├── test_ai.py            16 个假模型、校验与适配器契约测试
    ├── test_edge.py          10 个边界、存储与密钥隔离测试
    ├── test_cli.py           7 个真实命令流程测试
    └── test_mcp.py           8 个 MCP 协议、工具与错误路径测试
```

## 设计取舍与代码导览（答辩用）

- **为什么不用 Web 前端？** 命令行范围可控、零部署、每行都讲得清；这个问题的核心是“快速记下 + 不忘记”，不是界面。
- **AI 放哪、不放哪？** 只在 `add --ai` 的字段抽取边界用模型，`parse_task` 校验失败就回退规则。增、查、提醒、完成、删除、统计完全不依赖模型。
- **数据怎么保证不丢？** `TaskStore.save` 先写同目录临时文件并 `fsync`，再用 `os.replace` 原子替换；`load` 对损坏 JSON 和畸形记录明确报错，不擅自覆盖用户数据。
- **为什么 `list` 不把已完成挪到最后？** AC2 明确要按截止日升序；完成状态用“已完成”标出，`remind` 才过滤。两件事分开，行为可检验。
- **为什么空 ID 会出大事？** Python 中 `"abcd".startswith("")` 为真，空串会匹配所有任务；现在所有 ID 操作统一走 `_resolve`：空串报错，命中多条报歧义，找不到才返回未找到。
- **加分项 MCP 怎么讲？** 它是标准协议的适配层，不是第二个业务系统：stdio 读写 JSON-RPC，`tools/call` 找到工具处理函数后调用 `TaskService`；错误分协议层（未知工具 → JSON-RPC error）和工具层（参数/业务校验 → `isError: true`）。协议消息在 stdout，诊断日志不能混入 stdout。
- **读代码顺序**：`models.py`（字段约束）→ `parser.py`（无模型时怎么抽）→ `ai.py`（模型边界与降级）→ `service.py`（业务与窗口）→ `store.py`（原子写）→ `cli.py`（命令和展示）→ `mcp_server.py`（MCP 适配层）。
- **答辩故事**：`docs/ai-log.md` 的“答辩速记”里写了“空 ID 前缀把任务删光”的发现、探针、修复和回归测试，可以直接用 2 分钟讲。

## 已知边界（诚实说明）

- 提醒只在运行 `remind` 时打印，没有后台常驻、系统通知或微信/邮件推送；不自动读课程群，需要用户把一句话交给 `add`。
- 只解析**日期**，不解析具体时刻/时区/农历/节假日；同一天内的排序用优先级，不按钟点。
- 不写年份的日期按当年处理，已过去的日期照实保存（可用于补记逾期任务），不自动跨年。
- 自动测试不调用真实大模型；真实 API 需要自备密钥手动验证。已完成自有 MCP stdio 服务器、安全案例和 1 次真实同学试用；没有做 Skill 和双模型对比，也不虚构这些证据。MCP 只覆盖 tools 子集，未实现 resources/prompts/HTTP 传输，未在第三方 GUI 客户端实测。
