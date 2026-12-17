"""模型适配器测试，包含评分要求的"假模型"测试。"""
import unittest
from datetime import date

from src.ai import FakeModel, parse_task, validate_model_output
from src.models import ValidationError

TODAY = date(2026, 12, 17)

VALID_PAYLOAD = {
    "title": "AI 解析出的任务",
    "due_date": "2026-12-22",
    "course": "操作系统",
    "priority": "high",
}


class AITests(unittest.TestCase):
    def test_fake_model_valid_output(self):
        """假模型测试：合法输出应被采用，来源标记为 model。"""
        result = parse_task("任意输入", TODAY, model=FakeModel(dict(VALID_PAYLOAD)))
        self.assertEqual(result.source, "model")
        self.assertEqual(result.title, "AI 解析出的任务")
        self.assertEqual(result.due_date, date(2026, 12, 22))

    def test_fake_model_invalid_priority_falls_back_to_rule(self):
        """假模型测试：非法 priority 触发校验失败，自动降级到规则解析。"""
        bad = dict(VALID_PAYLOAD, priority="urgent")
        result = parse_task("明天交作业", TODAY, model=FakeModel(bad))
        self.assertEqual(result.source, "rule")
        self.assertEqual(result.due_date, date(2026, 12, 18))

    def test_fake_model_invalid_date_rejected(self):
        bad = dict(VALID_PAYLOAD, due_date="not-a-date")
        with self.assertRaises(ValidationError):
            validate_model_output(bad, "输入", TODAY)

    def test_model_null_date_is_inferred(self):
        payload = dict(VALID_PAYLOAD, due_date=None)
        result = validate_model_output(payload, "输入", TODAY)
        self.assertTrue(result.date_inferred)
        self.assertIsNone(result.due_date)

    def test_no_model_uses_rule(self):
        result = parse_task("下周一交实验报告", TODAY, model=None)
        self.assertEqual(result.source, "rule")
        self.assertEqual(result.due_date, date(2026, 12, 21))


if __name__ == "__main__":
    unittest.main()
