"""业务服务：任务增删改查 + 提醒。核心逻辑，AI 只参与解析环节。"""
from __future__ import annotations

import uuid
from datetime import date, timedelta
from typing import Dict, List, Optional

from .ai import ModelClient, ParseResult, parse_task
from .models import Task, ValidationError
from .store import TaskStore


class TaskService:
    def __init__(self, store: TaskStore, model: Optional[ModelClient] = None, today: Optional[date] = None):
        self.store = store
        self.model = model
        self.today = today or date.today()

    def add(self, text: str) -> Task:
        if not text or not text.strip():
            raise ValidationError("任务描述不能为空")
        parsed: ParseResult = parse_task(text.strip(), self.today, self.model)
        due_date = parsed.due_date or (self.today + timedelta(days=1))
        task = Task(
            id=uuid.uuid4().hex[:8],
            title=parsed.title or text.strip()[:120],
            due_date=due_date,
            course=parsed.course,
            priority=parsed.priority,
        )
        tasks = self.store.load()
        tasks.append(task)
        self.store.save(tasks)
        return task

    def list_all(self) -> List[Task]:
        tasks = self.store.load()
        return sorted(tasks, key=lambda t: (t.done, t.due_date, t.priority != "high"))

    def remind(self, days: int = 7) -> List[Task]:
        """返回未来 N 天内（含今天）到期且未完成的任务，按截止日升序。"""
        if days < 0:
            raise ValidationError("days 不能为负数")
        end = self.today + timedelta(days=days)
        tasks = [
            t for t in self.store.load()
            if not t.done and self.today <= t.due_date <= end
        ]
        return sorted(tasks, key=lambda t: (t.due_date, t.priority != "high"))

    def mark_done(self, task_id: str) -> bool:
        tasks = self.store.load()
        for task in tasks:
            if task.id.startswith(task_id):
                task.done = True
                self.store.save(tasks)
                return True
        return False

    def remove(self, task_id: str) -> bool:
        tasks = self.store.load()
        remaining = [t for t in tasks if not t.id.startswith(task_id)]
        if len(remaining) == len(tasks):
            return False
        self.store.save(remaining)
        return True

    def stats(self) -> Dict[str, int]:
        tasks = self.store.load()
        return {
            "total": len(tasks),
            "done": sum(1 for t in tasks if t.done),
            "pending": sum(1 for t in tasks if not t.done),
            "overdue": sum(1 for t in tasks if not t.done and t.due_date < self.today),
        }
