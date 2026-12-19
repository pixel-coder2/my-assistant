"""命令行入口测试：不启动子进程，直接调用 main() 覆盖真实命令流程。"""
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date
from unittest import mock

from src.ai import API_KEY_ENV
from src.cli import build_model, format_task, main
from src.models import Task
from tests.support import TODAY, TempDirMixin


class CliTests(TempDirMixin, unittest.TestCase):
    def setUp(self):
        self.root = self.new_temp_dir()
        self.db = self.root / "tasks.json"

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        env = {API_KEY_ENV: "", "ASSISTANT_DB": str(self.db)}
        with mock.patch.dict(os.environ, env, clear=False):
            with mock.patch("src.cli.date") as date_cls:
                date_cls.today.return_value = TODAY
                with redirect_stdout(out), redirect_stderr(err):
                    code = main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def read_db(self):
        return json.loads(self.db.read_text(encoding="utf-8"))

    def test_full_command_flow(self):
        code, out, err = self.run_cli("add", "#编译原理 重要：下周三提交实验报告")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("已添加", out)
        self.assertIn("2026-12-23", out)
        self.assertIn("解析: 规则解析", out)
        first_id = self.read_db()[0]["id"]

        self.run_cli("add", "明天下午交线性代数作业")
        self.run_cli("add", "8天后交远期作业")
        self.run_cli("add", "今天交小测")

        code, out, _ = self.run_cli("list")
        self.assertEqual(code, 0)
        self.assertIn("共 4 条任务", out)
        self.assertLess(out.index("交小测"), out.index("实验报告"))

        code, out, _ = self.run_cli("remind", "--days", "7")
        self.assertEqual(code, 0)
        self.assertIn("到期 3 条", out)
        self.assertNotIn("远期作业", out)

        code, out, _ = self.run_cli("done", first_id[:4])
        self.assertEqual((code, out.strip()), (0, "已标记完成"))
        code, out, _ = self.run_cli("remind", "--days", "7")
        self.assertNotIn("实验报告", out)
        code, out, _ = self.run_cli("list")
        self.assertIn("已完成", out)
        code, out, _ = self.run_cli("stats")
        self.assertEqual(out.strip(), "总计 4 | 已完成 1 | 待办 3 | 逾期 0")

        code, out, _ = self.run_cli("rm", first_id[:4])
        self.assertEqual((code, out.strip()), (0, "已删除"))
        self.assertEqual(len(self.read_db()), 3)

    def test_add_ai_without_key_degrades_and_still_saves(self):
        code, out, err = self.run_cli("add", "明天交作业", "--ai")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("已添加", out)
        self.assertIn("已自动降级", out)
        self.assertIn("ASSISTANT_API_KEY", out)
        self.assertIn("README", out)
        self.assertEqual(len(self.read_db()), 1)

    def test_describe_parse_never_pretends_model_was_used(self):
        self.run_cli("add", "明天交作业", "--ai")
        self.assertIn("规则解析", self.run_cli("add", "后天交作业", "--ai")[1])

    def test_unknown_done_and_remove_return_nonzero(self):
        code, _, err = self.run_cli("done", "deadbeef")
        self.assertEqual(code, 1)
        self.assertIn("未找到该任务", err)
        code, _, err = self.run_cli("rm", "deadbeef")
        self.assertEqual(code, 1)
        self.assertIn("未找到该任务", err)

    def test_invalid_input_and_negative_days_show_error(self):
        code, _, err = self.run_cli("add", "   ")
        self.assertEqual(code, 1)
        self.assertIn("任务描述不能为空", err)
        self.assertFalse(self.db.exists())

        code, _, err = self.run_cli("remind", "--days", "-1")
        self.assertEqual(code, 1)
        self.assertIn("days 必须在 0 到 3650 之间", err)

    def test_build_model_without_key_returns_none(self):
        with mock.patch.dict(os.environ, {API_KEY_ENV: ""}, clear=False):
            self.assertIsNone(build_model(True))
        self.assertIsNone(build_model(False))

    def test_format_task_statuses(self):
        def task(due, done=False, priority="normal", course=""):
            return Task(
                id="abcd0001", title="实验报告", due_date=due,
                done=done, priority=priority, course=course,
            )

        overdue = format_task(task(date(2026, 12, 16)), TODAY)
        today_text = format_task(task(TODAY), TODAY)
        tomorrow_text = format_task(task(date(2026, 12, 18)), TODAY)
        future = format_task(
            task(date(2026, 12, 23), done=True, priority="high", course="编译原理"),
            TODAY,
        )
        self.assertIn("逾期1天", overdue)
        self.assertIn("今天截止", today_text)
        self.assertIn("明天截止", tomorrow_text)
        self.assertIn("还有6天", future)
        self.assertIn("已完成", future)
        self.assertIn("高优先", future)
        self.assertIn("#编译原理", future)


if __name__ == "__main__":
    unittest.main()
