# 课程任务截止提醒助手

把"下周三交实验报告"这样的一句话记成结构化任务，并在临近截止时提醒你。大模型只做自然语言解析的增强，**不配密钥也能完整使用**。

## 5 分钟跑起来

环境：Python 3.8+，无需安装任何依赖即可运行核心功能和测试。

```bash
# 1. 进入目录
cd my-assistant

# 2. 跑测试（27 个，零依赖）
python -m unittest discover -s tests

# 3. 添加任务（数据默认存 ~/.deadline_assistant/tasks.json）
python -m src.cli add "#数据结构 重要：下周三提交实验报告"
python -m src.cli add "明天下午交线性代数作业"

# 4. 查看与提醒
python -m src.cli list
python -m src.cli remind --days 7
```

## 命令一览

| 命令 | 作用 |
|---|---|
| `add "自然语言描述" [--ai]` | 添加任务，`--ai` 启用大模型解析 |
| `list` | 列出全部任务 |
| `remind --days N` | 未来 N 天内到期提醒（默认 7） |
| `done <id前4位>` | 标记完成 |
| `rm <id前4位>` | 删除任务 |
| `stats` | 统计概览 |

## 配置模型（可选）

```bash
# Windows PowerShell
$env:ASSISTANT_API_KEY = "你的密钥"
$env:ASSISTANT_MODEL = "gpt-4o-mini"   # 可选

# 安装 SDK
pip install openai

# 使用 AI 解析
python -m src.cli add "下周五前把机器学习作业交了，重要" --ai
```

密钥只从环境变量读取，不会写入代码或仓库。模型输出非法时自动降级到规则解析。

自定义数据文件位置：`ASSISTANT_DB` 环境变量。

## 项目结构

```
my-assistant/
├── spec.md              一页纸规格 + 验收标准
├── docs/ai-log.md       AI 协作日志
├── src/
│   ├── models.py        数据模型与校验
│   ├── parser.py        规则解析器（无模型兜底）
│   ├── ai.py            模型适配器 + 输出校验 + 假模型
│   ├── store.py         JSON 持久化（原子写入）
│   ├── service.py       业务逻辑
│   └── cli.py           命令行入口
└── tests/               27 个测试，覆盖 AC + 边界 + 假模型
```

## 设计取舍

- **命令行而非前端**：AI 能生成前端代码，但答辩时需要逐行解释，命令行范围可控、可测试。
- **规则兜底**：AI 是增强不是依赖，断网或无密钥时核心功能照常工作。
- **输出校验**：模型给的任何字段都校验，非法即降级，防止"幻觉"污染数据。
