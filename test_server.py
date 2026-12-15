import base64
import io
import os
import unittest
from email.message import Message
from unittest.mock import patch

import server


class FakeImageResponse(io.BytesIO):
    def __init__(self, payload: bytes):
        super().__init__(payload)
        self.headers = Message()
        self.headers["Content-Type"] = "image/png"


class McpServerTests(unittest.TestCase):
    def test_initialize_and_tool_discovery(self):
        requests = []
        with patch.object(server, "send", side_effect=requests.append):
            server.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
            server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual(requests[0]["result"]["serverInfo"]["name"], "vv666-codex-image")
        self.assertEqual(requests[1]["result"]["tools"][0]["name"], "generate_image")

    def test_default_generation_settings_are_4k_maximum_quality(self):
        properties = server.TOOL["inputSchema"]["properties"]
        self.assertEqual(properties["resolution"]["default"], "4K")
        self.assertEqual(properties["quality"]["default"], "max")
        self.assertEqual(properties["complexity"]["default"], "high")
        self.assertEqual(properties["version"]["default"], "flare")

    def test_missing_key_fails_before_network(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(server.ApiError, "VV666_API_KEY"):
                server.api_request("/v1/media/status")

    def test_async_image_generation_returns_mcp_image(self):
        image = b"fake-png-bytes"
        api_results = [
            ({"code": 200, "data": {"task_id": 321}}, {}),
            ({"task_id": 321, "state": "success", "is_final": True,
              "result_url": "https://example.invalid/image.png", "cost": 0.03}, {}),
        ]
        with patch.dict(os.environ, {"VV666_API_KEY": "test-key"}), \
             patch.object(server, "api_request", side_effect=api_results) as api_call, \
             patch("server.urllib.request.urlopen", return_value=FakeImageResponse(image)):
            result = server.generate_image({"prompt": "a simple test image"})

        self.assertEqual(base64.b64decode(result["image_data"]), image)
        self.assertEqual(result["mime_type"], "image/png")
        self.assertEqual(result["task_id"], 321)
        self.assertEqual(api_call.call_args_list[0].args[0], "/v1/media/generate")
        submitted_params = api_call.call_args_list[0].args[2]["params"]
        self.assertEqual(submitted_params["resolution"], "4K")
        self.assertEqual(submitted_params["quality"], "max")
        self.assertEqual(submitted_params["complexity"], "high")

        self.assertIn("task_id=321", api_call.call_args_list[1].args[0])

    def test_tool_call_returns_image_content(self):
        output = {"task_id": 12, "cost": 0.03, "image_data": base64.b64encode(b"x").decode(), "mime_type": "image/png"}
        replies = []
        with patch.object(server, "generate_image", return_value=output), patch.object(server, "send", side_effect=replies.append):
            server.handle({"jsonrpc": "2.0", "id": 7, "method": "tools/call",
                           "params": {"name": "generate_image", "arguments": {"prompt": "test"}}})
        content = replies[0]["result"]["content"]
        self.assertEqual(content[1]["type"], "image")
        self.assertEqual(content[1]["mimeType"], "image/png")


if __name__ == "__main__":
    unittest.main()
