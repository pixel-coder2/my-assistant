"""验收标准测试：逐条对应 docs/spec.md 中的 AC1-AC6。"""
import unittest
from datetime import date, datetime

from src.ai import FakeModel
from src.models import Task, ValidationError
from src.service import MAX_REMIND_DAYS
from src.store import TaskStore
from tests.support import TODAY, TempDirMixin, make_service

VALID_AI_PAYLOAD = {
    "title": "AI 任务",
    "due_date": "2026-12-22",
    "course": "AI课程",
    "priority": "high",
}


class ServiceTests(TempDirMixin, unittest.TestCase):
    def setUp(self):
        self.root = self.new_temp_dir()
        self.service = make_service(self.root)

    def test_ac1_add_task_with_rule(self):
        """AC1: 自然语言添加任务，抽出标题、日期、优先级和课程。"""
        task = self.service.add("#编译原理 重要：下周三提交实验报告")
        self.assertEqual(task.title, "实验报告")
        self.assertEqual(task.due_date, date(2026, 12, 23))
        self.assertEqual(task.priority, "high")
        self.assertEqual(task.course, "编译原理")
        self.assertEqual(self.service.last_parse_result.source, "rule")

    def test_ac2_list_all_sorted(self):
        """AC2: list 包含全部任务，按截止日升序，同日高优先级在前。"""
        later = self.service.add("后天交报告")
        today = self.service.add("今天交小测")
        normal = self.service.add("明天交普通作业")
        high = self.service.add("明天交重要作业，重要")
        ids = [task.id for task in self.service.list_all()]
        self.assertEqual(ids, [today.id, high.id, normal.id, later.id])

    def test_ac3_remind_window(self):
        """AC3: 只提醒今天到第 N 天（含边界）未完成的任务，按日期/优先级排序。"""
        overdue = self.service.add("12月16日交逾期作业")
        today_normal = self.service.add("今天交普通作业")
        today_high = self.service.add("今天交重要作业，重要")
        boundary = self.service.add("7天后交边界作业")
        outside = self.service.add("8天后交范围外作业")
        done = self.service.add("今天交已完成作业")
        self.assertTrue(self.service.mark_done(done.id))

        result = self.service.remind(days=7)
        self.assertEqual(
            [task.id for task in result],
            [today_high.id, today_normal.id, boundary.id],
        )
        all_ids = {task.id for task in result}
        self.assertNotIn(overdue.id, all_ids)
        self.assertNotIn(outside.id, all_ids)
        self.assertNotIn(done.id, all_ids)

    def test_ac3_zero_days_means_today(self):
        self.service.add("明天交作业")
        today_task = self.service.add("今天交作业")
        self.assertEqual([t.id for t in self.service.remind(days=0)], [today_task.id])

    def test_ac4_mark_done_then_remind_and_remove(self):
        """AC4: done 后不再提醒但仍可 list；rm 后彻底删除。"""
        task = self.service.add("明天交实验报告")
        self.assertTrue(self.service.mark_done(task.id[:4]))
        self.assertEqual(self.service.remind(days=7), [])
        listed = self.service.list_all()
        self.assertEqual(len(listed), 1)
        self.assertTrue(listed[0].done)

        self.assertTrue(self.service.remove(task.id[:4]))
        self.assertEqual(self.service.list_all(), [])
        self.assertFalse(self.service.remove(task.id))

    def test_ac4_unknown_id_returns_false(self):
        self.service.add("明天交作业")
        self.assertFalse(self.service.mark_done("deadbeef"))
        self.assertFalse(self.service.remove("deadbeef"))
        self.assertEqual(len(self.service.list_all()), 1)

    def test_ac4_empty_id_is_rejected_without_touching_tasks(self):
        self.service.add("明天交作业A")
        self.service.add("后天交作业B")
        before = [task.id for task in self.service.list_all()]
        for prefix in ("", "   "):
            with self.assertRaises(ValidationError):
                self.service.remove(prefix)
            with self.assertRaises(ValidationError):
                self.service.mark_done(prefix)
        self.assertEqual([task.id for task in self.service.list_all()], before)

    def test_ac4_ambiguous_prefix_is_rejected_without_change(self):
        store = TaskStore(self.root / "ambiguous.json")
        store.save([
            Task(id="abcd0001", title="任务1", due_date=TODAY),
            Task(id="abcd0002", title="任务2", due_date=TODAY),
            Task(id="ffff0003", title="任务3", due_date=TODAY),
        ])
        service = make_service(self.root, filename="ambiguous.json")
        with self.assertRaises(ValidationError):
            service.mark_done("abcd")
        with self.assertRaises(ValidationError):
            service.remove("abcd")
        self.assertEqual(len(service.list_all()), 3)
        self.assertTrue(all(not task.done for task in service.list_all()))

    def test_ac5_stats(self):
        """AC5: total / done / pending / overdue 四个数都算对。"""
        self.service.add("12月16日交逾期作业")
        self.service.add("今天交今天作业")
        self.service.add("明天交已完成作业")
        done = self.service.add("后天交也会完成")
        self.service.mark_done(done.id)
        self.service.add("10天后交远期作业")
        self.assertEqual(
            self.service.stats(),
            {"total": 5, "done": 1, "pending": 4, "overdue": 1},
        )

    def test_ac6_ai_enhanced_add(self):
        """AC6: 注入假模型时使用模型返回的字段，并标记实际来源为 model。"""
        service = make_service(self.root, model=FakeModel(dict(VALID_AI_PAYLOAD)))
        task = service.add("随便一句话")
        self.assertEqual(task.title, "AI 任务")
        self.assertEqual(task.course, "AI课程")
        self.assertEqual(task.due_date, date(2026, 12, 22))
        self.assertEqual(task.priority, "high")
        self.assertEqual(service.last_parse_result.source, "model")

    def test_ac6_invalid_model_falls_back_to_rule(self):
        bad = dict(VALID_AI_PAYLOAD, priority="urgent")
        service = make_service(self.root, model=FakeModel(bad))
        task = service.add("明天交作业")
        self.assertEqual(task.due_date, date(2026, 12, 18))
        self.assertEqual(task.priority, "normal")
        self.assertEqual(service.last_parse_result.source, "rule")

    def test_persistence_roundtrip(self):
        """数据持久化：重新加载后字段与完成状态仍在。"""
        task = self.service.add("后天交持久化测试")
        self.service.mark_done(task.id)
        reloaded = make_service(self.root)
        loaded = reloaded.list_all()
        self.assertEqual(len(loaded), 1)
        self.assertEqual(loaded[0].id, task.id)
        self.assertTrue(loaded[0].done)

    def test_input_is_normalized_and_limited(self):
        task = self.service.add("  明天\t提交\n报告  ")
        self.assertEqual(task.title, "报告")
        self.assertEqual(task.due_date, date(2026, 12, 18))
        self.assertEqual(self.service.stats()["total"], 1)
        with self.assertRaises(ValidationError):
            self.service.add("学" * 501)
        self.assertEqual(self.service.stats()["total"], 1)

    def test_remind_days_upper_bound_and_type(self):
        with self.assertRaises(ValidationError):
            self.service.remind(days=MAX_REMIND_DAYS + 1)
        with self.assertRaises(ValidationError):
            self.service.remind(days=True)  # bool 是 int 的子类，也要拒绝


if __name__ == "__main__":
    unittest.main()
