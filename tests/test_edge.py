"""边界与持久化测试：空输入、无日期、非法窗口、损坏数据、密钥隔离。"""
import json
import os
import unittest
from datetime import date
from unittest import mock

from src.ai import API_KEY_ENV, FakeModel, OpenAIModel
from src.models import ValidationError
from src.store import TaskStore
from tests.support import TempDirMixin, make_service


class EdgeTests(TempDirMixin, unittest.TestCase):
    def setUp(self):
        self.root = self.new_temp_dir()
        self.store = TaskStore(self.root / "tasks.json")
        self.service = make_service(self.root)

    def test_edge_empty_input(self):
        """边界1: 空输入或纯空白必须拒绝，且不写入存储。"""
        for text in ("", "   ", "\t\n"):
            with self.subTest(text=repr(text)):
                with self.assertRaises(ValidationError):
                    self.service.add(text)
        self.assertEqual(self.service.stats()["total"], 0)
        self.assertFalse(self.store.path.exists())

    def test_edge_no_date_defaults_tomorrow(self):
        """边界2: 规则与模型都没给日期时，默认明天且标记为推断。"""
        task = self.service.add("整理一下笔记")
        self.assertEqual(task.due_date, date(2026, 12, 18))
        self.assertTrue(self.service.last_parse_result.date_inferred)

        payload = {
            "title": "模型也没识别出日期",
            "due_date": None,
            "course": "",
            "priority": "normal",
        }
        model_service = make_service(
            self.root, model=FakeModel(payload), filename="model-tasks.json"
        )
        model_task = model_service.add("有空的时候处理一下")
        self.assertEqual(model_task.due_date, date(2026, 12, 18))
        self.assertEqual(model_service.last_parse_result.source, "model")

    def test_edge_negative_days(self):
        """边界3: 提醒天数必须落在 0..3650。"""
        for days in (-1, -100, 3651):
            with self.subTest(days=days):
                with self.assertRaises(ValidationError):
                    self.service.remind(days=days)

    def test_corrupted_store_json(self):
        self.store.path.write_text("not json", encoding="utf-8")
        with self.assertRaises(ValidationError):
            self.store.load()

    def test_store_top_level_must_be_list(self):
        self.store.path.write_text('{"id": "x"}', encoding="utf-8")
        with self.assertRaises(ValidationError):
            self.store.load()

    def test_malformed_task_record_is_rejected(self):
        bad_records = [
            {"id": "abcd0001", "title": "缺日期"},
            {
                "id": "abcd0001", "title": "假完成", "due_date": "2026-12-18",
                "done": "false",
            },
            {
                "id": "abcd0001", "title": 123, "due_date": "2026-12-18",
            },
            {
                "id": "not-an-id", "title": "坏 ID", "due_date": "2026-12-18",
            },
        ]
        for record in bad_records:
            with self.subTest(record=record):
                self.store.path.write_text(
                    json.dumps([record], ensure_ascii=False),
                    encoding="utf-8",
                )
                with self.assertRaises(ValidationError):
                    self.store.load()

    def test_input_control_characters_are_removed_before_storage(self):
        task = self.service.add("明天提交\x1b[31m报告\x1b[0m")
        self.assertNotIn("\x1b", task.title)
        saved = self.store.path.read_text(encoding="utf-8")
        self.assertNotIn("\x1b", saved)

    def test_api_key_is_only_read_from_environment(self):
        """安全: 未设置环境变量时明确拒绝，不偷偷读取文件或写死默认密钥。"""
        env = dict(os.environ)
        env.pop(API_KEY_ENV, None)
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ValidationError):
                OpenAIModel()

    def test_atomic_save_leaves_no_temporary_file(self):
        self.service.add("明天提交报告")
        names = sorted(path.name for path in self.root.iterdir())
        self.assertEqual(names, ["tasks.json"])

    def test_missing_store_file_is_empty_not_an_error(self):
        self.assertEqual(TaskStore(self.root / "not-created.json").load(), [])
        self.assertEqual(self.service.remind(days=7), [])


if __name__ == "__main__":
    unittest.main()
