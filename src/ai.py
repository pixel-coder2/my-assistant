"""大模型适配器：密钥只在环境变量，输出强制校验，失败可降级。

核心原则：AI 是增强，不是依赖。任何异常都不应让核心功能失效。
"""
from __future__ import annotations

import json
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date
from typing import Dict, Optional

try:
    from openai import OpenAI
except ImportError:  # 未安装 SDK 时不影响核心功能
    OpenAI = None  # type: ignore

from .models import MAX_TITLE_LEN, VALID_PRIORITIES, ValidationError
from .parser import parse_rule

API_KEY_ENV = "ASSISTANT_API_KEY"
MODEL_ENV = "ASSISTANT_MODEL"


@dataclass
class ParseResult:
    title: str
    due_date: Optional[date]
    course: str
    priority: str
    date_inferred: bool
    source: str  # "model" 或 "rule"


class ModelClient(ABC):
    @abstractmethod
    def parse(self, text: str, today: date) -> Dict:
        """返回模型原始结构化输出（dict），可能不合法。"""


class FakeModel(ModelClient):
    """假模型：测试用，返回预设输出，不联网、不消耗密钥。"""

    def __init__(self, payload: Dict):
        self.payload = payload

    def parse(self, text: str, today: date) -> Dict:
        return self.payload


class OpenAIModel(ModelClient):
    """真实模型：调用 OpenAI 兼容接口，密钥仅从环境变量读取。"""

    def __init__(self) -> None:
        api_key = os.environ.get(API_KEY_ENV, "").strip()
        if not api_key:
            raise ValidationError(f"环境变量 {API_KEY_ENV} 未设置，AI 功能不可用")
        if OpenAI is None:
            raise ValidationError("未安装 openai SDK，AI 功能不可用；核心功能不受影响")
        self.client = OpenAI(api_key=api_key)
        self.model = os.environ.get(MODEL_ENV, "gpt-4o-mini")

    def parse(self, text: str, today: date) -> Dict:
        system = (
            "你是任务解析器。把用户输入解析为 JSON，字段："
            "title(字符串), due_date(YYYY-MM-DD 或 null), "
            "course(字符串), priority(low/normal/high)。只输出 JSON，不要解释。"
        )
        resp = self.client.chat.completions.create(
            model=self.model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": f"今天是 {today.isoformat()}。用户说：{text}"},
            ],
        )
        return json.loads(resp.choices[0].message.content)


def validate_model_output(payload: Dict, text: str, today: date) -> ParseResult:
    """校验模型输出。任何字段非法都抛 ValidationError，交由上层降级。"""
    if not isinstance(payload, dict):
        raise ValidationError("模型输出不是 JSON 对象")

    title = payload.get("title")
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("模型输出 title 非法")
    title = title.strip()[:MAX_TITLE_LEN]

    priority = payload.get("priority", "normal")
    if priority not in VALID_PRIORITIES:
        raise ValidationError(f"模型输出 priority 非法: {priority!r}")

    course = payload.get("course", "")
    if not isinstance(course, str):
        raise ValidationError("模型输出 course 非法")

    raw_date = payload.get("due_date")
    date_inferred = False
    if raw_date in (None, "", "null"):
        due_date = None
        date_inferred = True
    elif isinstance(raw_date, str):
        try:
            due_date = date.fromisoformat(raw_date[:10])
        except ValueError as exc:
            raise ValidationError(f"模型输出 due_date 格式非法: {raw_date!r}") from exc
    else:
        raise ValidationError("模型输出 due_date 类型非法")

    return ParseResult(
        title=title,
        due_date=due_date,
        course=course,
        priority=priority,
        date_inferred=date_inferred,
        source="model",
    )


def parse_task(text: str, today: date, model: Optional[ModelClient] = None) -> ParseResult:
    """解析主入口：优先模型，模型不可用或输出非法则降级到规则解析。"""
    if model is not None:
        try:
            payload = model.parse(text, today)
            return validate_model_output(payload, text, today)
        except Exception:
            # 模型不可用、输出非法、网络异常一律降级，保证核心功能可用
            pass

    rule = parse_rule(text, today)
    return ParseResult(
        title=rule["title"],
        due_date=rule["due_date"],
        course=rule["course"],
        priority=rule["priority"],
        date_inferred=rule["date_inferred"],
        source="rule",
    )
