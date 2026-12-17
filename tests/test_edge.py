"""边界用例与安全性测试：空输入、无日期、非法数据、密钥隔离。"""
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.ai import API_KEY_ENV, OpenAIModel
from src.models import ValidationError
from src.service import TaskService
from src.store import TaskStore

TODAY = date(2026, 12, 17)


class EdgeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.mkdtemp()
        self.service = TaskService(TaskStore(Path(tmp) / "tasks.json"), today=TODAY)

    def test_edge_empty_input(self):
        """边界1: 空输入必须拒绝。"""
        with self.assertRaises(ValidationError):
            self.service.add("   ")

    def test_edge_no_date_defaults_tomorrow(self):
        """边界2: 无日期时默认明天截止，核心功能不中断。"""
        task = self.service.add("整理一下笔记")
        self.assertEqual(task.due_date, date(2026, 12, 18))

    def test_edge_negative_days(self):
        """边界3: 提醒负数天数必须拒绝。"""
        with self.assertRaises(ValidationError):
            self.service.remind(days=-1)

    def test_corrupted_store(self):
        tmp = tempfile.mkdtemp()
        path = Path(tmp) / "bad.json"
        path.write_text("not json", encoding="utf-8")
        with self.assertRaises(ValidationError):
            TaskStore(path).load()

    def test_api_key_from_env_only(self):
        """安全: 密钥只从环境变量读取，未设置时明确报错且不泄漏。"""
        old = os.environ.pop(API_KEY_ENV, None)
        try:
            with self.assertRaises(ValidationError):
                OpenAIModel()
        finally:
            if old is not None:
                os.environ[API_KEY_ENV] = old


if __name__ == "__main__":
    unittest.main()
