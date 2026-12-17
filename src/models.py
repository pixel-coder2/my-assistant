"""任务数据模型与校验。零第三方依赖。"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict

VALID_PRIORITIES = ("low", "normal", "high")
MAX_TITLE_LEN = 120
MAX_COURSE_LEN = 40
MAX_INPUT_LEN = 500


class ValidationError(ValueError):
    """输入、存储记录或模型输出不符合规格时抛出。"""


def contains_control_chars(text: str) -> bool:
    """是否含有控制/格式字符，例如 ESC 转义序列、换行、双向文本覆盖符。"""
    return any(unicodedata.category(ch).startswith("C") for ch in text)


def clean_text(value: str, field_name: str, max_len: int, allow_empty: bool = False) -> str:
    """校验并规范化一个单行文本字段；模型输出与任务对象共用这套规则。"""
    if not isinstance(value, str):
        raise ValidationError(f"{field_name} 必须是字符串")
    if contains_control_chars(value):
        raise ValidationError(f"{field_name} 不能包含控制字符")
    cleaned = " ".join(value.split())
    if not allow_empty and not cleaned:
        raise ValidationError(f"{field_name} 不能为空")
    if len(cleaned) > max_len:
        raise ValidationError(f"{field_name} 超过 {max_len} 字符")
    return cleaned


@dataclass
class Task:
    id: str
    title: str
    due_date: date
    course: str = ""
    priority: str = "normal"
    done: bool = False
    created_at: datetime = field(default_factory=datetime.now)

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not re.fullmatch(r"[0-9a-f]{8}", self.id):
            raise ValidationError("id 必须是 8 位小写十六进制字符")
        self.title = clean_text(self.title, "title", MAX_TITLE_LEN)
        self.course = clean_text(self.course, "course", MAX_COURSE_LEN, allow_empty=True)
        if not isinstance(self.due_date, date) or isinstance(self.due_date, datetime):
            raise ValidationError("due_date 必须是 date 类型")
        if self.priority not in VALID_PRIORITIES:
            raise ValidationError(f"priority 必须是 {VALID_PRIORITIES} 之一")
        if not isinstance(self.done, bool):
            raise ValidationError("done 必须是布尔值")
        if not isinstance(self.created_at, datetime):
            raise ValidationError("created_at 必须是 datetime 类型")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "due_date": self.due_date.isoformat(),
            "course": self.course,
            "priority": self.priority,
            "done": self.done,
            "created_at": self.created_at.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        """严格还原存储记录，不做“把任意值转成字符串”的静默纠错。"""
        if not isinstance(data, dict):
            raise ValidationError("任务记录必须是 JSON 对象")
        try:
            due_raw = data["due_date"]
            created_raw = data.get("created_at")
            if not isinstance(due_raw, str):
                raise ValidationError("due_date 必须是 ISO 日期字符串")
            try:
                due = date.fromisoformat(due_raw)
            except ValueError as exc:
                raise ValidationError(f"due_date 格式非法: {due_raw!r}") from exc
            if created_raw is None:
                created = datetime.now()
            elif isinstance(created_raw, str):
                try:
                    created = datetime.fromisoformat(created_raw)
                except ValueError as exc:
                    raise ValidationError("created_at 格式非法") from exc
            else:
                raise ValidationError("created_at 必须是字符串")
            return cls(
                id=data["id"],
                title=data["title"],
                due_date=due,
                course=data.get("course", ""),
                priority=data.get("priority", "normal"),
                done=data.get("done", False),
                created_at=created,
            )
        except KeyError as exc:
            raise ValidationError(f"存储记录缺少字段: {exc.args[0]}") from exc

    def days_until(self, today: date) -> int:
        """距离截止日的天数；负数表示已逾期。"""
        return (self.due_date - today).days
