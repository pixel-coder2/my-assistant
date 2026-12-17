"""测试辅助：每个用例使用独立的临时目录，绝不碰真实用户的 task 数据。"""
from __future__ import annotations

import shutil
import tempfile
import uuid
from datetime import date
from pathlib import Path

from src.service import TaskService
from src.store import TaskStore

TODAY = date(2026, 12, 17)  # 周四，固定日期让“下周几”等断言可复现


class TempDirMixin:
    """为 unittest.TestCase 提供一个用后自动清理的独立目录。"""

    def new_temp_dir(self) -> Path:
        base = Path(tempfile.gettempdir()) / "my-assistant-tests"
        base.mkdir(parents=True, exist_ok=True)
        path = base / uuid.uuid4().hex
        path.mkdir()
        self.addCleanup(shutil.rmtree, path, ignore_errors=True)
        return path


def make_service(
    root: Path, model=None, today: date = TODAY, filename: str = "tasks.json"
) -> TaskService:
    return TaskService(TaskStore(Path(root) / filename), model=model, today=today)
