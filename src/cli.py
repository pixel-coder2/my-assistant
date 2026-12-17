"""命令行入口：add / list / remind / done / rm / stats。"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from .ai import API_KEY_ENV, ModelClient, OpenAIModel
from .models import ValidationError
from .service import TaskService
from .store import TaskStore

DEFAULT_DB = Path.home() / ".deadline_assistant" / "tasks.json"
PRIORITY_MARK = {"high": "!!", "normal": "--", "low": "  "}


def build_model(use_ai: bool) -> Optional[ModelClient]:
    if not use_ai:
        return None
    return OpenAIModel()


def format_task(task, today: date) -> str:
    days = (task.due_date - today).days
    if days < 0:
        countdown = f"逾期{-days}天"
    elif days == 0:
        countdown = "今天截止"
    elif days == 1:
        countdown = "明天截止"
    else:
        countdown = f"还剩{days}天"
    course = f" [{task.course}]" if task.course else ""
    status = "OK" if task.done else "  "
    return f"{status} {PRIORITY_MARK[task.priority]} {task.id} {task.due_date} {countdown:>8} {task.title}{course}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="assistant", description="课程作业 / 任务提交提醒助手")
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="添加任务（自然语言）")
    add.add_argument("text", nargs="+", help='例如：数据结构作业下周三截止，重要')
    add.add_argument("--ai", action="store_true", help="使用大模型解析（需配置密钥）")

    sub.add_parser("list", help="列出全部任务")

    remind = sub.add_parser("remind", help="查看近期提醒")
    remind.add_argument("--days", type=int, default=7, help="未来天数，默认 7")

    done = sub.add_parser("done", help="标记完成")
    done.add_argument("id", help="任务 ID（前缀即可）")

    rm = sub.add_parser("rm", help="删除任务")
    rm.add_argument("id", help="任务 ID（前缀即可）")

    sub.add_parser("stats", help="统计概览")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    db_path = Path(os.environ.get("ASSISTANT_DB", str(DEFAULT_DB)))
    store = TaskStore(db_path)
    today = date.today()

    try:
        model = build_model(getattr(args, "ai", False))
        service = TaskService(store, model=model, today=today)

        if args.command == "add":
            task = service.add(" ".join(args.text))
            mode = "AI 优先" if model else "规则解析"
            print(f"已添加 [{task.id}] {task.title}")
            print(f"  截止: {task.due_date}  优先级: {task.priority}  解析模式: {mode}")
        elif args.command == "list":
            tasks = service.list_all()
            print(f"共 {len(tasks)} 条任务：")
            for t in tasks:
                print(format_task(t, today))
        elif args.command == "remind":
            tasks = service.remind(args.days)
            if not tasks:
                print(f"未来 {args.days} 天内没有到期任务。")
            else:
                print(f"未来 {args.days} 天内到期 {len(tasks)} 条：")
                for t in tasks:
                    print(format_task(t, today))
        elif args.command == "done":
            print("已标记完成" if service.mark_done(args.id) else "未找到该任务")
        elif args.command == "rm":
            print("已删除" if service.remove(args.id) else "未找到该任务")
        elif args.command == "stats":
            s = service.stats()
            print(f"总计 {s['total']} | 已完成 {s['done']} | 待办 {s['pending']} | 逾期 {s['overdue']}")
    except ValidationError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
