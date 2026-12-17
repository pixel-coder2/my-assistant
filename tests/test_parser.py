"""规则解析器测试（无模型兜底路径）。"""
import unittest
from datetime import date

from src.models import ValidationError
from src.parser import (
    parse_course,
    parse_due_date,
    parse_priority,
    parse_rule,
    parse_title,
)

TODAY = date(2026, 12, 17)  # 周四


class ParserTests(unittest.TestCase):
    def test_explicit_iso_date(self):
        d, frag = parse_due_date("数据结构作业 2026-12-25 截止", TODAY)
        self.assertEqual(d, date(2026, 12, 25))
        self.assertEqual(frag, "2026-12-25")

    def test_chinese_date_with_year_or_day_suffix(self):
        self.assertEqual(parse_due_date("2026年12月25日交", TODAY)[0], date(2026, 12, 25))
        self.assertEqual(parse_due_date("12月20号交报告", TODAY)[0], date(2026, 12, 20))
        self.assertEqual(parse_due_date("12/20 交报告", TODAY)[0], date(2026, 12, 20))

    def test_invalid_date_is_not_guessed(self):
        self.assertEqual(parse_due_date("2月30日交报告", TODAY), (None, ""))
        self.assertEqual(parse_due_date("2026-13-40交报告", TODAY), (None, ""))
        # 日期末尾多出的数字不能被当成无关文字而截成“12-25”。
        self.assertEqual(parse_due_date("2026-12-250交报告", TODAY), (None, ""))
        self.assertEqual(parse_due_date("2026年12月250日交报告", TODAY), (None, ""))

    def test_relative_days(self):
        self.assertEqual(parse_due_date("今天交", TODAY)[0], TODAY)
        self.assertEqual(parse_due_date("明天交", TODAY)[0], date(2026, 12, 18))
        self.assertEqual(parse_due_date("后天交", TODAY)[0], date(2026, 12, 19))

    def test_big_after_tomorrow_is_not_swallowed_by_after_tomorrow(self):
        d, frag = parse_due_date("大后天交报告", TODAY)
        self.assertEqual(d, date(2026, 12, 20))
        self.assertEqual(frag, "大后天")

    def test_next_weekday(self):
        d, _ = parse_due_date("下周三截止", TODAY)
        self.assertEqual(d, date(2026, 12, 23))

    def test_weekday_prefix_semantics(self):
        self.assertEqual(parse_due_date("周五交", TODAY)[0], date(2026, 12, 18))
        self.assertEqual(parse_due_date("本周五交", TODAY)[0], date(2026, 12, 18))
        self.assertEqual(parse_due_date("周四交", TODAY)[0], TODAY)
        self.assertEqual(parse_due_date("下下周三交", TODAY)[0], date(2026, 12, 30))

    def test_days_and_weeks_later(self):
        self.assertEqual(parse_due_date("3天后提交", TODAY)[0], date(2026, 12, 20))
        self.assertEqual(parse_due_date("2周后提交", TODAY)[0], date(2026, 12, 31))

    def test_absurd_relative_date_is_rejected(self):
        with self.assertRaises(ValidationError):
            parse_due_date("999999999天后交", TODAY)

    def test_month_end(self):
        self.assertEqual(parse_due_date("月底前交", TODAY)[0], date(2026, 12, 31))

    def test_priority_positive_and_default(self):
        self.assertEqual(parse_priority("#线性代数 重要：下周三交作业"), "high")
        self.assertEqual(parse_priority("紧急，DDL 是明天"), "high")
        self.assertEqual(parse_priority("普通作业"), "normal")

    def test_priority_low_and_negation(self):
        self.assertEqual(parse_priority("有空再做的选做题"), "low")
        self.assertEqual(parse_priority("不着急的选做作业"), "low")
        self.assertEqual(parse_priority("这不重要"), "low")
        # “不急”是否定词，但不能把后面的“重要”也一起否定掉。
        self.assertEqual(parse_priority("不急但很重要"), "high")

    def test_course_tags_and_colon_boundary(self):
        self.assertEqual(parse_course("#线性代数 重要：下周三交作业"), "线性代数")
        self.assertEqual(parse_course("#编译原理：下周三交报告"), "编译原理")
        self.assertEqual(parse_course("【数据结构】明天交报告"), "数据结构")
        self.assertEqual(parse_course("没有标签的作业"), "")

    def test_title_cleaning(self):
        title = parse_title("数据结构作业下周三截止，重要", "下周三")
        self.assertEqual(title, "数据结构作业")

    def test_title_keeps_meaningful_words(self):
        title = parse_title("重点复习交通规则，下周三前分享报告", "下周三")
        self.assertIn("重点复习交通规则", title)
        self.assertIn("分享报告", title)
        self.assertNotIn("下周三", title)
        self.assertNotIn("重复习", title)
        self.assertEqual(title.count("交通规则"), 1)

    def test_rule_full_flow(self):
        result = parse_rule("#编译原理 重要：下周三提交实验报告", TODAY)
        self.assertEqual(result["title"], "实验报告")
        self.assertEqual(result["due_date"], date(2026, 12, 23))
        self.assertEqual(result["priority"], "high")
        self.assertEqual(result["course"], "编译原理")
        self.assertFalse(result["date_inferred"])

    def test_no_date_infers(self):
        result = parse_rule("记得整理笔记", TODAY)
        self.assertTrue(result["date_inferred"])
        self.assertIsNone(result["due_date"])
        self.assertEqual(result["title"], "整理笔记")


if __name__ == "__main__":
    unittest.main()
