# 安全案例：模型标题里的 ESC 控制序列

## 一句话

初版把大模型返回的 `title` 只做了“非空字符串、长度截断”检查就保存并打印到终端；
如果把 ESC 等控制字符放进标题，它会原样进入终端输出，形成**终端转义序列注入**
（CWE-150：Improper Neutralization of Escape, Meta, or Control Sequences）。
模型输出是不可信输入，不能因为“是我们自己调的 API”就信任。

## 1. 背景与来源

本项目的基础版本由 AI 协作生成（原始协作记录已归档在 `docs/ai-log.md`）。
其中 `src/ai.py` 的 `validate_model_output` 原本只检查：

- `title` 是否为字符串、去掉空白后是否非空，然后截断到 120 字符；
- `priority` 是否在 `low/normal/high` 中；
- `course` 是否为字符串；
- `due_date` 是否能被 `date.fromisoformat(raw_date[:10])` 解析。

它没有检查控制字符，`date` 检查还会接受 `2026-12-22garbage` 这种只看前 10 位的值。
命令行的 `format_task` 随后把标题直接交给 `print`，没有任何终端输出过滤。

## 2. 修改前可复现的证据

在修复前的代码上运行最小探针（真实输出）：

```text
控制字符标题是否被接受: '正常\x1b[31m红字'
带尾随垃圾的日期是否被接受: 2026-12-22
```

对应载荷：

```python
payload = {
    "title": "正常\x1b[31m红字",
    "due_date": "2026-12-22",
    "course": "操作系统",
    "priority": "high",
}
```

`validate_model_output(payload, "输入", date(2026, 12, 17))` 会成功返回，`title` 里的
`\x1b[31m` 完整保留。之后列表或提醒打印该任务时，终端会把它解释为“切换红色”，而不是
显示普通文字。

## 3. 影响

- 这是**终端输出注入**，不是“模型能直接执行任意代码”。
- 可能造成显示欺骗（隐藏/改写部分文字）、光标与清屏控制；支持 OSC 52 / OSC 8 的终端
  还可能被写入剪贴板或伪装链接。具体效果取决于终端模拟器。
- 根因是“不可信模型输出 → 存储 → 展示”这条路径缺少统一的控制字符校验，属于真实存在
  的安全缺口，而不是假设的威胁模型。

## 4. 根因

1. 校验只覆盖类型、空值和长度，没有覆盖 Unicode 控制/格式类别（`Cc/Cf/...`）。
2. 校验失败时虽然可以降级，但这个载荷被判定为“合法”，没有触发降级。
3. 用户输入清洗与模型输出校验各自为政，规则解析、任务模型和展示层缺少统一的文本约束。

## 5. 修复方式

- 在 `src/models.py` 新增共享的 `contains_control_chars` 与 `clean_text`：
  控制/格式字符（包括 ESC、换行、`\u202e` 双向覆盖符等）直接拒绝；
  同时折叠空白、限制长度。`Task` 构造和 `Task.from_dict` 都经过这套约束。
- `validate_model_output` 的标题/课程改走 `clean_text`，超长不再静默截断而是拒绝；
  日期只接受严格的 `YYYY-MM-DD` 且必须是真实日期；任一字段非法就抛 `ValidationError`，
  由 `parse_task` 回退规则解析并标记 `source="rule"`。
- `_rule_result` 同样经 `clean_text` 处理规则解析结果，避免“降级结果”绕过检查。
- `TaskService._normalize_input` 在进入解析前把用户输入中的控制/格式字符替换为空格并限长，
  避免用户粘贴的通知夹带控制序列进入后续路径。
- 展示层只负责打印已校验的 `Task` 字段，不再额外接受未过滤的模型原始文本。

修复后的调用链：

```text
模型 dict → validate_model_output（逐字段 + clean_text，失败抛错）
          ↘ 失败：parse_task 回退 → parse_rule → clean_text
          → Task.__post_init__ 再检查 → TaskStore JSON → format_task 打印安全字段
```

## 6. 回归测试与验证

```powershell
python -m unittest tests.test_ai.AITests.test_terminal_escape_in_model_title_is_rejected_and_never_survives -v
python -m unittest tests.test_ai.AITests.test_control_chars_in_course_are_rejected -v
python -m unittest tests.test_edge.EdgeTests.test_input_control_characters_are_removed_before_storage -v
python -m unittest discover -s tests -v    # 72 tests OK
```

- 带 ESC 的模型标题现在会让 `validate_model_output` 抛 `ValidationError`；
  `parse_task(..., FakeModel(payload))` 返回 `source == "rule"`，结果中不含 `\x1b`。
- `\n`、`\x00`、`\u202e` 放在 `course` 中同样被拒绝；规则路径输入夹带的 ESC 在入库前被清理。
- `test_malformed_task_record_is_rejected` 还验证了从 JSON 读入的 `title` 非字符串、`done`
  为字符串 `"false"` 等畸形记录会报错，不会静默纠正后写回。
- 这些测试不联网、不需要真实密钥；模型非法分支用 `FakeModel`，真实 SDK 适配器只用桩 client。

## 7. 残余风险与边界

- 控制字符被拒绝后，模型输出仍可能包含普通 Unicode 文字（例如看起来像系统提示的文案），
  这属于“不可信内容”的语义风险，需要人工判断；工具不会执行模型输出中的指令。
- 这个案例处理的是终端展示层注入；项目没有 HTML/JS 渲染，也没有把任务内容拼进 shell。
- 若未来加入 Web 界面，应继续做上下文相关的输出编码；当前修复不应被当作通用 XSS 防护。
- 本地数据文件由用户自己控制；但即使记录被手工改坏，`from_dict` 的严格类型校验也会拒绝。

## 8. 答辩时可用的一句话

“AI 初版把模型返回的标题只检查了非空和长度，所以我用带 `\x1b` 的假模型载荷证明它能被
接受；后来把控制字符校验放进共享的 `clean_text`，模型校验失败就回退规则，并用回归测试
钉死。这类问题提示我们：来自模型的内容和来自用户的内容一样，都不能直接进入输出端。”
