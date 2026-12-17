"""验收标准测试：逐条对应 spec.md 中的 AC1-AC6。"""
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.ai import FakeModel
from src.models import ValidationError
from src.service import TaskService
from src.store import TaskStore

TODAY = date(2026, 12, 17)


def make_service(model=None):
    tmp = tempfile.mkdtemp()
    store = TaskStore(Path(tmp) / "tasks.json")
    return TaskService(store, model=model, today=TODAY)


class ServiceTests(unittest.TestCase):
    def test_ac1_add_task_with_rule(self):
        """AC1: 自然语言添加任务，抽取标题/日期/优先级。"""
        service = make_service()
        task = service.add("#编译原理 重要：下周三提交实验报告")
        self.assertIn("实验报告", task.title)
        self.assertEqual(task.due_date, date(2026, 12, 23))
        self.assertEqual(task.priority, "high")
        self.assertEqual(task.course, "编译原理")

    def test_ac2_list_all(self):
        """AC2: 列出全部任务。"""
        service = make_service()
        service.add("明天交作业A")
        service.add("后天交作业B")
        self.assertEqual(len(service.list_all()), 2)

    def test_ac3_remind_window(self):
        """AC3: 提醒未来 N 天内到期任务，不含已完成。"""
        service = make_service()
        t1 = service.add("明天交高优先任务，重要")
        service.add("10天后交远期任务")
        service.add("1天后交的任务")  # 第二条
        service.mark_done(t1.id)
        reminders = service.remind(days=7)
        titles = [t.title for t in reminders]
        self.assertEqual(len(reminders), 1)
        self.assertIn("任务", titles[0])

    def test_ac4_mark_done_and_remove(self):
        """AC4: 完成与删除任务。"""
        service = make_service()
        task = service.add("明天交作业")
        self.assertTrue(service.mark_done(task.id[:4]))
        self.assertFalse(service.mark_done("notexist"))
        self.assertTrue(service.remove(task.id[:4]))

    def test_ac5_stats(self):
        """AC5: 统计概览含逾期数。"""
        service = make_service()
        service.add("明天交作业")
        stats = service.stats()
        self.assertEqual(stats["total"], 1)
        self.assertEqual(stats["pending"], 1)

    def test_ac6_ai_enhanced_add(self):
        """AC6: 接入假模型时走 AI 解析路径。"""
        payload = {
            "title": "AI 任务",
            "due_date": "2026-12-22",
            "course": "AI课程",
            "priority": "high",
        }
        service = make_service(model=FakeModel(payload))
        task = service.add("随便一句话")
        self.assertEqual(task.title, "AI 任务")
        self.assertEqual(task.course, "AI课程")

    def test_persistence_roundtrip(self):
        """数据持久化：重新加载后任务仍在。"""
        service = make_service()
        task = service.add("后天交持久化测试")
        path = service.store.path
        reloaded = TaskService(TaskStore(path), today=TODAY)
        self.assertEqual(len(reloaded.list_all()), 1)
        self.assertEqual(reloaded.list_all()[0].id, task.id)


if __name__ == "__main__":
    unittest.main()
