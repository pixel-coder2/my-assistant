"""业务服务：任务增删改查 + 提醒。核心逻辑与模型适配器解耦。"""
from __future__ import annotations

import unicodedata
import uuid
from datetime import date, timedelta
from typing import Dict, List, Optional

from .ai import ModelClient, ParseResult, parse_task
from .models import MAX_INPUT_LEN, Task, ValidationError
from .store import TaskStore

MAX_REMIND_DAYS = 3650
PRIORITY_ORDER = {"high": 0, "normal": 1, "low": 2}


class TaskService:
    def __init__(
        self,
        store: TaskStore,
        model: Optional[ModelClient] = None,
        today: Optional[date] = None,
    ):
        self.store = store
        self.model = model
        self.today = today or date.today()
        self.last_parse_result: Optional[ParseResult] = None

    @staticmethod
    def _normalize_input(text: str) -> str:
        """校验用户输入：去掉控制字符、折叠空白，并限制长度。"""
        if not isinstance(text, str):
            raise ValidationError("任务描述必须是字符串")
        no_controls = "".join(
            " " if unicodedata.category(ch).startswith("C") else ch for ch in text
        )
        cleaned = " ".join(no_controls.split())
        if not cleaned:
            raise ValidationError("任务描述不能为空")
        if len(cleaned) > MAX_INPUT_LEN:
            raise ValidationError(f"任务描述不能超过 {MAX_INPUT_LEN} 字符")
        return cleaned

    @staticmethod
    def _sort_key(task: Task):
        return (task.due_date, PRIORITY_ORDER[task.priority], task.id)

    @staticmethod
    def _new_id(existing: set) -> str:
        task_id = uuid.uuid4().hex[:8]
        while task_id in existing:
            task_id = uuid.uuid4().hex[:8]
        return task_id

    @staticmethod
    def _resolve(tasks: List[Task], task_id: str) -> Optional[Task]:
        """按唯一前缀查任务；空前缀与有歧义的前缀必须拒绝。"""
        if not isinstance(task_id, str) or not task_id.strip():
            raise ValidationError("任务 ID 不能为空")
        prefix = task_id.strip().lower()
        matches = [task for task in tasks if task.id.startswith(prefix)]
        if len(matches) > 1:
            raise ValidationError("任务 ID 前缀有歧义，请多输入几位")
        return matches[0] if matches else None

    def add(self, text: str) -> Task:
        """添加任务；模型可用就用模型结果，否则由 parse_task 自动回退规则解析。"""
        cleaned = self._normalize_input(text)
        tasks = self.store.load()
        parsed = parse_task(cleaned, self.today, self.model)
        self.last_parse_result = parsed
        task = Task(
            id=self._new_id({t.id for t in tasks}),
            title=parsed.title,
            due_date=parsed.due_date or (self.today + timedelta(days=1)),
            course=parsed.course,
            priority=parsed.priority,
        )
        tasks.append(task)
        self.store.save(tasks)
        return task

    def list_all(self) -> List[Task]:
        """全部任务（含已完成），按截止日升序；同日先高优先级。"""
        return sorted(self.store.load(), key=self._sort_key)

    def remind(self, days: int = 7) -> List[Task]:
        """返回今天到 today+days（两端都含）到期且未完成的任务。"""
        if isinstance(days, bool) or not isinstance(days, int):
            raise ValidationError("days 必须是整数")
        if days < 0 or days > MAX_REMIND_DAYS:
            raise ValidationError(f"days 必须在 0 到 {MAX_REMIND_DAYS} 之间")
        end = self.today + timedelta(days=days)
        tasks = [
            task
            for task in self.store.load()
            if not task.done and self.today <= task.due_date <= end
        ]
        return sorted(tasks, key=self._sort_key)

    def mark_done(self, task_id: str) -> bool:
        tasks = self.store.load()
        task = self._resolve(tasks, task_id)
        if task is None:
            return False
        task.done = True
        self.store.save(tasks)
        return True

    def remove(self, task_id: str) -> bool:
        tasks = self.store.load()
        task = self._resolve(tasks, task_id)
        if task is None:
            return False
        tasks.remove(task)
        self.store.save(tasks)
        return True

    def stats(self) -> Dict[str, int]:
        tasks = self.store.load()
        return {
            "total": len(tasks),
            "done": sum(1 for task in tasks if task.done),
            "pending": sum(1 for task in tasks if not task.done),
            "overdue": sum(
                1 for task in tasks if not task.done and task.due_date < self.today
            ),
        }
