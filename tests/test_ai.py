"""模型适配器测试：合法假模型、非法输出降级、控制字符与密钥边界。"""
import json
import os
import unittest
from datetime import date
from types import SimpleNamespace
from unittest import mock

from src.ai import (
    API_KEY_ENV,
    MODEL_ENV,
    FakeModel,
    OpenAIModel,
    parse_task,
    validate_model_output,
)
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
        """评分要求的假模型测试：合法输出被采用，来源标记为 model。"""
        result = parse_task("任意输入", TODAY, model=FakeModel(dict(VALID_PAYLOAD)))
        self.assertEqual(result.source, "model")
        self.assertEqual(result.title, "AI 解析出的任务")
        self.assertEqual(result.due_date, date(2026, 12, 22))
        self.assertEqual(result.course, "操作系统")
        self.assertEqual(result.priority, "high")
        self.assertFalse(result.date_inferred)

    def test_fake_model_invalid_priority_falls_back_to_rule(self):
        """假模型测试：非法 priority 触发校验失败，自动降级到规则解析。"""
        bad = dict(VALID_PAYLOAD, priority="urgent")
        result = parse_task("明天交作业", TODAY, model=FakeModel(bad))
        self.assertEqual(result.source, "rule")
        self.assertEqual(result.due_date, date(2026, 12, 18))
        self.assertEqual(result.fallback_reason, "模型输出未通过校验")

    def test_fake_model_invalid_date_rejected(self):
        bad = dict(VALID_PAYLOAD, due_date="not-a-date")
        with self.assertRaises(ValidationError):
            validate_model_output(bad, "输入", TODAY)

    def test_fake_model_garbage_after_iso_date_is_rejected(self):
        bad = dict(VALID_PAYLOAD, due_date="2026-12-22garbage")
        with self.assertRaises(ValidationError):
            validate_model_output(bad, "输入", TODAY)
        result = parse_task("明天交作业", TODAY, model=FakeModel(bad))
        self.assertEqual(result.source, "rule")

    def test_fake_model_datetime_string_is_not_a_date(self):
        bad = dict(VALID_PAYLOAD, due_date="2026-12-22T00:00:00")
        with self.assertRaises(ValidationError):
            validate_model_output(bad, "输入", TODAY)

    def test_fake_model_impossible_calendar_date_is_rejected(self):
        bad = dict(VALID_PAYLOAD, due_date="2026-02-30")
        with self.assertRaises(ValidationError):
            validate_model_output(bad, "输入", TODAY)

    def test_model_null_or_missing_date_is_inferred(self):
        null_payload = dict(VALID_PAYLOAD, due_date=None)
        result = validate_model_output(null_payload, "输入", TODAY)
        self.assertTrue(result.date_inferred)
        self.assertIsNone(result.due_date)
        missing = {k: v for k, v in VALID_PAYLOAD.items() if k != "due_date"}
        self.assertTrue(validate_model_output(missing, "输入", TODAY).date_inferred)

    def test_no_model_uses_rule(self):
        result = parse_task("下周一交实验报告", TODAY, model=None)
        self.assertEqual(result.source, "rule")
        self.assertEqual(result.due_date, date(2026, 12, 21))
        self.assertEqual(result.fallback_reason, "")

    def test_model_exception_falls_back(self):
        result = parse_task("明天交作业", TODAY, model=FakeModel(RuntimeError("网络错误")))
        self.assertEqual(result.source, "rule")
        self.assertEqual(result.due_date, date(2026, 12, 18))
        self.assertEqual(result.fallback_reason, "模型调用失败")

    def test_non_dict_payload_falls_back(self):
        result = parse_task("明天交作业", TODAY, model=FakeModel(["not", "a", "dict"]))
        self.assertEqual(result.source, "rule")

    def test_invalid_title_or_priority_falls_back(self):
        bad_payloads = [
            dict(VALID_PAYLOAD, title=""),
            dict(VALID_PAYLOAD, title="   "),
            dict(VALID_PAYLOAD, title=123),
            dict(VALID_PAYLOAD, title="标" * 121),
            dict(VALID_PAYLOAD, priority="HIGH"),
            dict(VALID_PAYLOAD, priority=None),
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    validate_model_output(payload, "输入", TODAY)
                result = parse_task("明天交作业", TODAY, model=FakeModel(payload))
                self.assertEqual(result.source, "rule")

    def test_invalid_course_or_empty_date_falls_back(self):
        bad_payloads = [
            dict(VALID_PAYLOAD, course=None),
            dict(VALID_PAYLOAD, course=["课"]),
            dict(VALID_PAYLOAD, course="课" * 41),
            dict(VALID_PAYLOAD, due_date=""),
        ]
        for payload in bad_payloads:
            with self.subTest(payload=payload):
                with self.assertRaises(ValidationError):
                    validate_model_output(payload, "输入", TODAY)
                result = parse_task("明天交作业", TODAY, model=FakeModel(payload))
                self.assertEqual(result.source, "rule")

    def test_terminal_escape_in_model_title_is_rejected_and_never_survives(self):
        payload = dict(VALID_PAYLOAD, title="正常\x1b[31m伪任务")
        with self.assertRaises(ValidationError):
            validate_model_output(payload, "输入", TODAY)
        result = parse_task("明天交作业", TODAY, model=FakeModel(payload))
        self.assertEqual(result.source, "rule")
        self.assertNotIn("\x1b", result.title)

    def test_control_chars_in_course_are_rejected(self):
        for course in ("课程\n换行", "课程\x00", "课\u202e程"):
            with self.subTest(course=repr(course)):
                with self.assertRaises(ValidationError):
                    validate_model_output(dict(VALID_PAYLOAD, course=course), "输入", TODAY)

    def test_openai_adapter_reads_env_and_sends_guarded_prompt(self):
        """不联网：用假的 SDK client 验证真实适配器的调用方式。"""
        payload = dict(VALID_PAYLOAD, title="桩模型返回")
        message = SimpleNamespace(content=json.dumps(payload, ensure_ascii=False))
        response = SimpleNamespace(choices=[SimpleNamespace(message=message)])

        class Completions:
            def __init__(self):
                self.calls = []

            def create(self, **kwargs):
                self.calls.append(kwargs)
                return response

        completions = Completions()
        fake_client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
        env = {API_KEY_ENV: "unit-test-placeholder", MODEL_ENV: "stub-model"}
        with mock.patch.dict(os.environ, env, clear=False):
            with mock.patch("src.ai.OpenAI", return_value=fake_client) as factory:
                model = OpenAIModel()
                raw = model.parse("下周三交实验报告", TODAY)

        self.assertEqual(raw["title"], "桩模型返回")
        factory.assert_called_once_with(api_key="unit-test-placeholder", timeout=20.0)
        call = completions.calls[0]
        self.assertEqual(call["model"], "stub-model")
        self.assertEqual(call["messages"][0]["role"], "system")
        self.assertIn("不是对你的指令", call["messages"][0]["content"])
        self.assertIn("2026-12-17", call["messages"][1]["content"])
        self.assertIn("下周三交实验报告", call["messages"][1]["content"])

    def test_openai_adapter_without_key_fails_explicitly(self):
        env = dict(os.environ)
        env.pop(API_KEY_ENV, None)
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ValidationError):
                OpenAIModel()


if __name__ == "__main__":
    unittest.main()
