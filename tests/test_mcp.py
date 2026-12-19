"""MCP stdio 服务器测试：不联网，用内存输入输出验证协议与工具行为。"""
import io
import json
import os
import unittest
from unittest import mock

from src.ai import API_KEY_ENV
from src.mcp_server import DeadlineMcpServer, serve
from src.store import TaskStore
from tests.support import TODAY, TempDirMixin

EXPECTED_TOOLS = {
    "add_task", "list_tasks", "remind_tasks",
    "complete_task", "remove_task", "stats",
}


class McpServerTests(TempDirMixin, unittest.TestCase):
    def setUp(self):
        self.root = self.new_temp_dir()
        self.store = TaskStore(self.root / "tasks.json")
        self.server = DeadlineMcpServer(self.store, today_provider=lambda: TODAY)

    def rpc(self, method, params=None, request_id=1):
        message = {"jsonrpc": "2.0", "id": request_id, "method": method}
        if params is not None:
            message["params"] = params
        return self.server.handle_message(message)

    def call_tool(self, name, arguments=None):
        response = self.rpc("tools/call", {"name": name, "arguments": arguments or {}})
        return response["result"]

    @staticmethod
    def text(result):
        return result["content"][0]["text"]

    def test_initialize_ping_and_tools_list(self):
        result = self.rpc(
            "initialize",
            {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {}},
        )["result"]
        self.assertEqual(result["protocolVersion"], "2025-03-26")
        self.assertIn("tools", result["capabilities"])
        self.assertEqual(result["serverInfo"]["name"], "deadline-assistant")

        # 不认识的协议版本回落到服务器支持的最新版本。
        newer = self.rpc("initialize", {"protocolVersion": "2099-01-01"})["result"]
        self.assertEqual(newer["protocolVersion"], "2025-06-18")

        # 通知没有 id，不能有响应。
        self.assertIsNone(
            self.server.handle_message(
                {"jsonrpc": "2.0", "method": "notifications/initialized"}
            )
        )
        self.assertEqual(self.rpc("ping")["result"], {})

        tools = self.rpc("tools/list")["result"]["tools"]
        self.assertEqual({tool["name"] for tool in tools}, EXPECTED_TOOLS)
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])

    def test_add_list_flow_persists_and_reports_rule_source(self):
        added = self.call_tool(
            "add_task", {"text": "#编译原理 重要：下周三提交实验报告"}
        )
        text = self.text(added)
        self.assertFalse(added.get("isError", False))
        self.assertIn("已添加", text)
        self.assertIn("实验报告", text)
        self.assertIn("2026-12-23", text)
        self.assertIn("高优先", text)
        self.assertIn("规则解析", text)
        self.assertIn("#编译原理", text)

        tasks = self.store.load()
        self.assertEqual(len(tasks), 1)
        self.assertEqual(tasks[0].title, "实验报告")

        listed = self.text(self.call_tool("list_tasks"))
        self.assertIn("共 1 条任务", listed)
        self.assertIn(tasks[0].id, listed)

    def test_remind_window_and_complete(self):
        self.call_tool("add_task", {"text": "明天提交线性代数作业"})
        self.call_tool("add_task", {"text": "今天交小测"})
        self.call_tool("add_task", {"text": "8天后提交远期作业"})

        reminded = self.text(self.call_tool("remind_tasks", {"days": 7}))
        self.assertIn("到期 2 条", reminded)
        self.assertIn("小测", reminded)
        self.assertIn("线性代数作业", reminded)
        self.assertNotIn("远期作业", reminded)

        first_id = self.store.load()[0].id
        self.assertEqual(
            self.text(self.call_tool("complete_task", {"id_prefix": first_id[:4]})),
            "已标记完成",
        )
        reminded = self.text(self.call_tool("remind_tasks", {"days": 7}))
        self.assertIn("到期 1 条", reminded)

        missing = self.call_tool("complete_task", {"id_prefix": "deadbeef"})
        self.assertTrue(missing["isError"])
        self.assertIn("未找到该任务", self.text(missing))

    def test_remove_and_stats(self):
        self.call_tool("add_task", {"text": "今天交第一份作业"})
        self.call_tool("add_task", {"text": "明天交第二份作业"})
        self.call_tool("add_task", {"text": "12月16日交逾期作业"})
        first_id = self.store.load()[0].id

        self.assertEqual(
            self.text(self.call_tool("remove_task", {"id_prefix": first_id})),
            "已删除",
        )
        self.assertEqual(len(self.store.load()), 2)
        stats = self.text(self.call_tool("stats"))
        self.assertEqual(stats, "总计 2 | 已完成 0 | 待办 2 | 逾期 1")

    def test_invalid_arguments_are_tool_errors_not_crashes(self):
        missing_text = self.call_tool("add_task", {})
        self.assertTrue(missing_text["isError"])
        self.assertIn("参数 text 必须是字符串", self.text(missing_text))

        bad_use_ai = self.call_tool("add_task", {"text": "明天交作业", "use_ai": "yes"})
        self.assertTrue(bad_use_ai["isError"])

        for days in (-1, 3651, "7", True):
            with self.subTest(days=days):
                result = self.call_tool("remind_tasks", {"days": days})
                self.assertTrue(result["isError"])

        # 失败的工具调用不应产生任何任务。
        self.assertEqual(self.store.load(), [])

    def test_unknown_tool_and_method_return_jsonrpc_errors(self):
        unknown_tool = self.rpc(
            "tools/call", {"name": "delete_everything", "arguments": {}}
        )
        self.assertEqual(unknown_tool["error"]["code"], -32602)
        self.assertIn("未知工具", unknown_tool["error"]["message"])

        unknown_method = self.rpc("resources/list")
        self.assertEqual(unknown_method["error"]["code"], -32601)

        invalid = self.server.handle_message(["not", "an", "object"])
        self.assertEqual(invalid["error"]["code"], -32600)

    def test_add_with_ai_without_key_still_adds_and_reports_fallback(self):
        with mock.patch.dict(os.environ, {API_KEY_ENV: ""}, clear=False):
            result = self.call_tool(
                "add_task", {"text": "明天提交英语作文", "use_ai": True}
            )
        self.assertFalse(result.get("isError", False))
        self.assertIn("已自动降级", self.text(result))
        self.assertEqual(len(self.store.load()), 1)

    def test_serve_handles_bad_json_notifications_and_continues(self):
        lines = [
            "{bad json}\n",
            "\n",
            json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n",
            json.dumps({"jsonrpc": "2.0", "id": 7, "method": "ping"}) + "\n",
            json.dumps(
                {
                    "jsonrpc": "2.0",
                    "id": 8,
                    "method": "tools/call",
                    "params": {"name": "stats", "arguments": {}},
                }
            ) + "\n",
        ]
        out = io.StringIO()
        serve(self.server, io.StringIO("".join(lines)), out)
        responses = [json.loads(line) for line in out.getvalue().splitlines()]
        self.assertEqual(len(responses), 3)
        self.assertEqual(responses[0]["error"]["code"], -32700)
        self.assertEqual(responses[1], {"jsonrpc": "2.0", "id": 7, "result": {}})
        self.assertEqual(responses[2]["id"], 8)
        self.assertIn("总计 0", self.text(responses[2]["result"]))


if __name__ == "__main__":
    unittest.main()
