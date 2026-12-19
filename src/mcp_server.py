"""项目专属 MCP stdio 服务器（零第三方依赖）。

MCP 客户端通过 stdin/stdout 逐行收发 JSON-RPC 2.0。本模块实现工具调用所需
的最小 MCP 子集：initialize / ping / tools/list / tools/call，工具内部复用
TaskService，因此不会重复业务逻辑，也不接触任何密钥值。

启动：python -m src.mcp_server
"""
from __future__ import annotations

import json
import sys
from datetime import date
from typing import Callable, Dict, List, Optional, TextIO

from .cli import build_model, db_path_from_env, describe_parse, format_task
from .models import ValidationError
from .service import TaskService
from .store import TaskStore

SERVER_NAME = "deadline-assistant"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOL_VERSIONS = ("2025-06-18", "2025-03-26", "2024-11-05")
LATEST_PROTOCOL_VERSION = SUPPORTED_PROTOCOL_VERSIONS[0]

TOOLS: List[Dict] = [
    {
        "name": "add_task",
        "description": (
            "把一句自然语言课程通知保存为任务。默认只用规则解析；"
            "use_ai=true 时尝试调用大模型，不可用则自动降级并如实返回来源。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "自然语言任务描述"},
                "use_ai": {
                    "type": "boolean",
                    "default": False,
                    "description": "是否尝试大模型解析",
                },
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_tasks",
        "description": "列出全部任务（含已完成），按截止日升序，同日高优先级在前。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
    {
        "name": "remind_tasks",
        "description": "列出今天到第 days 天（两端都含）到期且未完成的任务。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "days": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 3650,
                    "default": 7,
                }
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "complete_task",
        "description": "按唯一 ID 前缀把任务标记为完成。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id_prefix": {"type": "string", "description": "任务 ID 或其唯一前缀"}
            },
            "required": ["id_prefix"],
            "additionalProperties": False,
        },
    },
    {
        "name": "remove_task",
        "description": "按唯一 ID 前缀删除任务。此操作不可撤销。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "id_prefix": {"type": "string", "description": "任务 ID 或其唯一前缀"}
            },
            "required": ["id_prefix"],
            "additionalProperties": False,
        },
    },
    {
        "name": "stats",
        "description": "返回任务总数、已完成、待办和逾期数量。",
        "inputSchema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    },
]


class RpcError(Exception):
    """协议层错误，最终写成 JSON-RPC 的 error 对象。"""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def _text_result(text: str, is_error: bool = False) -> Dict:
    result: Dict = {"content": [{"type": "text", "text": text}]}
    if is_error:
        result["isError"] = True
    return result


def _error(request_id, code: int, message: str) -> Dict:
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def _require_string(arguments: Dict, name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str):
        raise ValidationError(f"参数 {name} 必须是字符串")
    return value


class DeadlineMcpServer:
    """不依赖网络或第三方 SDK，只围绕一个 TaskStore 处理 JSON-RPC 消息。"""

    def __init__(
        self,
        store: TaskStore,
        today_provider: Optional[Callable[[], date]] = None,
    ) -> None:
        self.store = store
        self.today_provider = today_provider or date.today

    def _today(self) -> date:
        return self.today_provider()

    def _service(self, use_ai: bool = False) -> TaskService:
        # build_model 在缺密钥/缺 SDK 时返回 None，随后由 parse_task 自动走规则。
        return TaskService(
            self.store,
            model=build_model(use_ai),
            today=self._today(),
        )

    @staticmethod
    def _task_lines(tasks: List, today: date) -> str:
        return "\n".join(format_task(task, today) for task in tasks)

    def _call_add(self, arguments: Dict) -> str:
        text = _require_string(arguments, "text")
        use_ai = arguments.get("use_ai", False)
        if not isinstance(use_ai, bool):
            raise ValidationError("参数 use_ai 必须是布尔值")
        service = self._service(use_ai)
        task = service.add(text)
        parsed = service.last_parse_result
        mode = describe_parse(parsed, use_ai, service.model is not None)
        return "\n".join(
            [
                f"已添加：{format_task(task, self._today())}",
                f"解析: {mode}",
            ]
        )

    def _call_list(self, arguments: Dict) -> str:
        del arguments
        service = self._service()
        tasks = service.list_all()
        if not tasks:
            return "还没有任务。"
        return f"共 {len(tasks)} 条任务：\n" + self._task_lines(tasks, self._today())

    def _call_remind(self, arguments: Dict) -> str:
        days = arguments.get("days", 7)
        service = self._service()
        tasks = service.remind(days)
        if not tasks:
            return f"今天起 {days} 天内没有未完成的到期任务。"
        return (
            f"今天起 {days} 天内到期 {len(tasks)} 条：\n"
            + self._task_lines(tasks, self._today())
        )

    def _call_complete(self, arguments: Dict) -> str:
        prefix = _require_string(arguments, "id_prefix")
        if not self._service().mark_done(prefix):
            raise ValidationError("未找到该任务")
        return "已标记完成"

    def _call_remove(self, arguments: Dict) -> str:
        prefix = _require_string(arguments, "id_prefix")
        if not self._service().remove(prefix):
            raise ValidationError("未找到该任务")
        return "已删除"

    def _call_stats(self, arguments: Dict) -> str:
        del arguments
        stats = self._service().stats()
        return (
            f"总计 {stats['total']} | 已完成 {stats['done']} | "
            f"待办 {stats['pending']} | 逾期 {stats['overdue']}"
        )

    def _dispatch(self, name: str, arguments: Dict) -> str:
        handlers = {
            "add_task": self._call_add,
            "list_tasks": self._call_list,
            "remind_tasks": self._call_remind,
            "complete_task": self._call_complete,
            "remove_task": self._call_remove,
            "stats": self._call_stats,
        }
        handler = handlers.get(name)
        if handler is None:
            raise RpcError(-32602, f"未知工具: {name}")
        return handler(arguments)

    def _call_tool(self, params: Dict) -> Dict:
        name = params.get("name")
        arguments = params.get("arguments", {})
        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise RpcError(-32602, "tools/call 需要 name 字符串和 arguments 对象")
        if name not in {tool["name"] for tool in TOOLS}:
            raise RpcError(-32602, f"未知工具: {name}")
        try:
            return _text_result(self._dispatch(name, arguments))
        except ValidationError as exc:
            # 参数或业务校验失败放在工具结果里，让调用方能看到并修正。
            return _text_result(f"错误: {exc}", is_error=True)

    def handle_message(self, message) -> Optional[Dict]:
        """处理一条 JSON-RPC 消息；通知（没有 id）不返回响应。"""
        if not isinstance(message, dict):
            return _error(None, -32600, "Invalid Request")
        if "id" not in message:
            # notifications/initialized 等通知不需要回包。
            return None
        request_id = message.get("id")
        method = message.get("method")
        if not isinstance(method, str):
            return _error(request_id, -32600, "Invalid Request")
        params = message.get("params", {})
        if not isinstance(params, dict):
            return _error(request_id, -32602, "params 必须是对象")

        try:
            if method == "initialize":
                requested = params.get("protocolVersion")
                version = (
                    requested
                    if requested in SUPPORTED_PROTOCOL_VERSIONS
                    else LATEST_PROTOCOL_VERSION
                )
                result = {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                result = self._call_tool(params)
            else:
                return _error(request_id, -32601, f"Method not found: {method}")
        except RpcError as exc:
            return _error(request_id, exc.code, exc.message)
        except Exception:
            # 不把内部异常细节暴露给调用方，也不向 stdout 打日志（会破坏协议）。
            return _error(request_id, -32603, "Internal error")
        return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(server: DeadlineMcpServer, instream: TextIO, outstream: TextIO) -> None:
    """从 instream 逐行读 JSON-RPC，并把响应逐行写到 outstream。"""
    for raw_line in instream:
        if not raw_line.strip():
            continue
        try:
            message = json.loads(raw_line)
        except json.JSONDecodeError:
            response = _error(None, -32700, "Parse error")
        else:
            response = server.handle_message(message)
        if response is not None:
            outstream.write(
                json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n"
            )
            outstream.flush()


def main() -> int:
    """MCP 客户端通常这样启动：python -m src.mcp_server。"""
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    server = DeadlineMcpServer(TaskStore(db_path_from_env()))
    try:
        serve(server, sys.stdin, sys.stdout)
    except (KeyboardInterrupt, BrokenPipeError):
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
