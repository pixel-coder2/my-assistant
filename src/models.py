"""任务数据模型与校验。零第三方依赖。"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict

VALID_PRIORITIES = ("low", "normal", "high")
MAX_TITLE_LEN = 120


class ValidationError(ValueError):
    """输入或模型输出不符合规格时抛出。"""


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
        if not isinstance(self.id, str) or not self.id.strip():
            raise ValidationError("id 不能为空")
        if not isinstance(self.title, str) or not self.title.strip():
            raise ValidationError("title 不能为空")
        if len(self.title) > MAX_TITLE_LEN:
            raise ValidationError(f"title 超过 {MAX_TITLE_LEN} 字符")
        if not isinstance(self.due_date, date):
            raise ValidationError("due_date 必须是 date 类型")
        if self.priority not in VALID_PRIORITIES:
            raise ValidationError(f"priority 必须是 {VALID_PRIORITIES} 之一")
        if not isinstance(self.course, str):
            raise ValidationError("course 必须是字符串")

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
        try:
            created = data.get("created_at")
            return cls(
                id=str(data["id"]),
                title=str(data["title"]),
                due_date=date.fromisoformat(str(data["due_date"])),
                course=str(data.get("course", "")),
                priority=str(data.get("priority", "normal")),
                done=bool(data.get("done", False)),
                created_at=datetime.fromisoformat(str(created)) if created else datetime.now(),
            )
        except (KeyError, ValueError, TypeError) as exc:
            raise ValidationError(f"无法从存储记录还原任务: {exc}") from exc

    def days_until(self, today: date) -> int:
        """距离截止日的天数；负数表示已逾期。"""
        return (self.due_date - today).days
