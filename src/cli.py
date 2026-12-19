"""命令行入口：add / list / remind / done / rm / stats。"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import date
from pathlib import Path
from typing import Optional

from .ai import ModelClient, OpenAIModel, ParseResult
from .models import ValidationError
from .service import TaskService
from .store import TaskStore

DEFAULT_DB = Path.home() / ".deadline_assistant" / "tasks.json"
PRIORITY_LABEL = {"high": "高", "normal": "中", "low": "低"}


def build_model(use_ai: bool) -> Optional[ModelClient]:
    """需要 AI 时尝试构造模型；缺少密钥或 SDK 时不报错，交由规则路径兜底。"""
    if not use_ai:
        return None
    try:
        return OpenAIModel()
    except ValidationError:
        return None


def describe_parse(parsed: ParseResult, ai_requested: bool, model_available: bool) -> str:
    """如实告诉用户这次字段来自模型还是规则，避免“选了 --ai 就假装用了 AI”。"""
    if parsed.source == "model":
        return "AI 模型"
    if not ai_requested:
        return "规则解析"
    if not model_available:
        return (
            "规则解析（未检测到可用 AI 配置，已自动降级；"
            "设置 ASSISTANT_API_KEY 并安装 openai 后重试，"
            "详见 README 的“配置 AI（可选）”）"
        )
    if parsed.fallback_reason:
        return f"规则解析（{parsed.fallback_reason}，已自动降级）"
    return "规则解析（AI 不可用，已自动降级）"


def format_task(task, today: date) -> str:
    days = task.days_until(today)
    if days < 0:
        countdown = f"逾期{-days}天"
    elif days == 0:
        countdown = "今天截止"
    elif days == 1:
        countdown = "明天截止"
    else:
        countdown = f"还有{days}天"
    status = "已完成" if task.done else "待办"
    course = f" #{task.course}" if task.course else ""
    return (
        f"[{task.id}] {task.due_date} | {countdown} | "
        f"{PRIORITY_LABEL[task.priority]}优先 | {status} | {task.title}{course}"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="assistant", description="课程作业 / 任务提交提醒助手（命令行）"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    add = sub.add_parser("add", help="添加任务（自然语言）")
    add.add_argument("text", nargs="+", help='例如："#数据结构 重要：下周三提交实验报告"')
    add.add_argument(
        "--ai", action="store_true", help="尝试用大模型解析；不可用时自动降级到规则"
    )

    sub.add_parser("list", help="列出全部任务（按截止日期）")

    remind = sub.add_parser("remind", help="查看近期提醒")
    remind.add_argument("--days", type=int, default=7, help="未来天数（0-3650），默认 7")

    done = sub.add_parser("done", help="标记完成")
    done.add_argument("id", help="任务 ID（唯一前缀即可）")

    rm = sub.add_parser("rm", help="删除任务")
    rm.add_argument("id", help="任务 ID（唯一前缀即可）")

    sub.add_parser("stats", help="统计概览")
    return parser


def db_path_from_env() -> Path:
    configured = os.environ.get("ASSISTANT_DB", "").strip()
    return Path(configured) if configured else DEFAULT_DB


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    store = TaskStore(db_path_from_env())
    today = date.today()

    try:
        model = build_model(getattr(args, "ai", False))
        service = TaskService(store, model=model, today=today)

        if args.command == "add":
            task = service.add(" ".join(args.text))
            parsed = service.last_parse_result
            print(f"已添加 [{task.id}] {task.title}")
            print(
                f"截止: {task.due_date} | 优先级: "
                f"{PRIORITY_LABEL[task.priority]} | 课程: {task.course or '未标注'}"
            )
            print("解析: " + describe_parse(parsed, args.ai, model is not None))
        elif args.command == "list":
            tasks = service.list_all()
            if not tasks:
                print("还没有任务。先运行 add 添加一条。")
            else:
                print(f"共 {len(tasks)} 条任务：")
                for task in tasks:
                    print(format_task(task, today))
        elif args.command == "remind":
            tasks = service.remind(args.days)
            if not tasks:
                print(f"今天起 {args.days} 天内没有未完成的到期任务。")
            else:
                print(f"今天起 {args.days} 天内到期 {len(tasks)} 条：")
                for task in tasks:
                    print(format_task(task, today))
        elif args.command == "done":
            if not service.mark_done(args.id):
                print("未找到该任务", file=sys.stderr)
                return 1
            print("已标记完成")
        elif args.command == "rm":
            if not service.remove(args.id):
                print("未找到该任务", file=sys.stderr)
                return 1
            print("已删除")
        elif args.command == "stats":
            s = service.stats()
            print(
                f"总计 {s['total']} | 已完成 {s['done']} | "
                f"待办 {s['pending']} | 逾期 {s['overdue']}"
            )
    except ValidationError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
