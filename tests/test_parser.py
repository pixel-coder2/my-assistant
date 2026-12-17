"""规则解析器测试（无模型兜底路径）。"""
import unittest
from datetime import date

from src.parser import parse_course, parse_due_date, parse_priority, parse_rule, parse_title

TODAY = date(2026, 12, 17)  # 周四


class ParserTests(unittest.TestCase):
    def test_explicit_iso_date(self):
        d, frag = parse_due_date("数据结构作业 2026-12-25 截止", TODAY)
        self.assertEqual(d, date(2026, 12, 25))
        self.assertEqual(frag, "2026-12-25")

    def test_chinese_month_day(self):
        d, _ = parse_due_date("12月20日交报告", TODAY)
        self.assertEqual(d, date(2026, 12, 20))

    def test_relative_days(self):
        self.assertEqual(parse_due_date("明天交", TODAY)[0], date(2026, 12, 18))
        self.assertEqual(parse_due_date("后天交", TODAY)[0], date(2026, 12, 19))

    def test_next_weekday(self):
        d, _ = parse_due_date("下周三截止", TODAY)
        self.assertEqual(d, date(2026, 12, 23))

    def test_days_later(self):
        self.assertEqual(parse_due_date("3天后提交", TODAY)[0], date(2026, 12, 20))

    def test_month_end(self):
        self.assertEqual(parse_due_date("月底前交", TODAY)[0], date(2026, 12, 31))

    def test_priority_and_course(self):
        text = "#线性代数 重要：下周三交作业"
        self.assertEqual(parse_priority(text), "high")
        self.assertEqual(parse_course(text), "线性代数")
        self.assertEqual(parse_priority("有空再做的选做题"), "low")
        self.assertEqual(parse_priority("普通作业"), "normal")

    def test_title_cleaning(self):
        title = parse_title("数据结构作业下周三截止，重要", "下周三")
        self.assertIn("数据结构作业", title)
        self.assertNotIn("周三", title)
        self.assertNotIn("重要", title)

    def test_rule_full_flow(self):
        result = parse_rule("#概率论 重要：明天提交大作业", TODAY)
        self.assertEqual(result["due_date"], date(2026, 12, 18))
        self.assertEqual(result["priority"], "high")
        self.assertEqual(result["course"], "概率论")
        self.assertFalse(result["date_inferred"])

    def test_no_date_infers(self):
        result = parse_rule("记得整理笔记", TODAY)
        self.assertTrue(result["date_inferred"])


if __name__ == "__main__":
    unittest.main()
