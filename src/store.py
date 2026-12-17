"""JSON 文件持久化：零依赖、原子写入，避免中途崩溃损坏数据。"""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import List

from .models import Task, ValidationError


class TaskStore:
    def __init__(self, path):
        self.path = Path(path)

    def load(self) -> List[Task]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValidationError(f"任务文件损坏: {exc}") from exc
        if not isinstance(raw, list):
            raise ValidationError("任务文件顶层必须是数组")
        tasks: List[Task] = []
        for index, item in enumerate(raw, start=1):
            try:
                tasks.append(Task.from_dict(item))
            except ValidationError as exc:
                raise ValidationError(f"第 {index} 条任务记录非法: {exc}") from exc
        return tasks

    def save(self, tasks: List[Task]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps([t.to_dict() for t in tasks], ensure_ascii=False, indent=2)
        fd, tmp = tempfile.mkstemp(dir=str(self.path.parent), suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload + "\n")
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self.path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)
