#!/usr/bin/env python3
"""Small stdio MCP server that exposes vv666 gpt-image-2.6 as a Codex tool.

Uses only Python's standard library. The API key is read from VV666_API_KEY.
"""
from __future__ import annotations

import base64
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

BASE_URL = os.environ.get("VV666_BASE_URL", "https://api.vv666.ai").rstrip("/")
MODEL = "gpt-image-2.6"
POLL_INTERVAL = 4
MAX_WAIT = 300


class ApiError(Exception):
    pass


def api_request(path: str, method: str = "GET", body: dict[str, Any] | None = None,
                timeout: int = 60) -> tuple[dict[str, Any], dict[str, str]]:
    key = (os.environ.get("WANWANAI_API_KEY") or os.environ.get("VV666_API_KEY") or "").strip()
    if not key:
        raise ApiError("缺少 WANWANAI_API_KEY 或 VV666_API_KEY 环境变量。请在 Codex 进程环境中配置密钥后重启 Codex。")
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        BASE_URL + path,
        data=data,
        method=method,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = response.read()
            headers = {k.lower(): v for k, v in response.headers.items()}
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", "replace")
        raise ApiError(f"中转站 HTTP {exc.code}: {detail}") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise ApiError(f"连接中转站失败或超时: {exc}") from None
    try:
        result = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ApiError("中转站返回的内容不是有效 JSON。") from None
    return result, headers


def generate_image(args: dict[str, Any]) -> dict[str, Any]:
    prompt = str(args.get("prompt", "")).strip()
    if not prompt:
        raise ApiError("prompt 不能为空。")
    params = {
        "version": args.get("version", "flare"),
        "aspect_ratio": args.get("aspect_ratio", "1:1"),
        "resolution": args.get("resolution", "4K"),
        "quality": args.get("quality", "max"),
        "complexity": args.get("complexity", "high"),
        "output_format": args.get("output_format", "png"),
        "background": args.get("background", "auto"),
    }
    allowed = {
        "version": {"flare", "sunburst"},
        "aspect_ratio": {"auto", "1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "5:4", "4:5", "2:1", "1:2", "21:9", "9:21"},
        "resolution": {"auto", "1K", "2K", "4K"},
        "quality": {"auto", "low", "medium", "high", "xhigh", "max"},
        "complexity": {"low", "medium", "high"},
        "output_format": {"png", "jpeg", "webp"},
        "background": {"auto", "opaque", "transparent"},
    }
    for name, choices in allowed.items():
        if params[name] not in choices:
            raise ApiError(f"{name} 不合法，可选值为 {', '.join(sorted(choices))}。")
    request_body = {"model": MODEL, "prompt": prompt, "params": params}
    response, _ = api_request("/v1/media/generate", "POST", request_body, timeout=60)
    if response.get("code") != 200:
        raise ApiError(f"创建生图任务失败: {json.dumps(response, ensure_ascii=False)}")
    task_id = (response.get("data") or {}).get("task_id")
    if task_id is None:
        raise ApiError(f"中转站未返回 task_id: {json.dumps(response, ensure_ascii=False)}")

    deadline = time.monotonic() + MAX_WAIT
    status: dict[str, Any] = {}
    while time.monotonic() < deadline:
        query = urllib.parse.urlencode({"task_id": str(task_id)})
        status, _ = api_request("/v1/skills/task-status?" + query, timeout=45)
        if status.get("is_final") is True:
            break
        time.sleep(POLL_INTERVAL)
    else:
        raise ApiError(f"任务 {task_id} 超过 {MAX_WAIT} 秒仍未完成。任务可能仍在后台运行，请到中转站查询，避免盲目重试。")

    if status.get("state") != "success":
        raise ApiError(f"生图任务失败，task_id={task_id}: {status.get('error') or status.get('status') or '未知错误'}")
    result_url = status.get("result_url")
    if not result_url:
        raise ApiError(f"任务 {task_id} 成功但没有 result_url。")
    try:
        with urllib.request.urlopen(result_url, timeout=90) as response_file:
            image_bytes = response_file.read(30 * 1024 * 1024 + 1)
            mime = response_file.headers.get_content_type()
    except Exception as exc:
        raise ApiError(f"已生成但下载结果失败，task_id={task_id}: {exc}") from None
    if len(image_bytes) > 30 * 1024 * 1024:
        raise ApiError("生成图片超过 30 MB，当前工具不回传超大图片。")
    if not mime.startswith("image/"):
        fmt = params["output_format"]
        mime = {"jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[fmt]
    return {
        "task_id": task_id,
        "image_data": base64.b64encode(image_bytes).decode("ascii"),
        "mime_type": mime,
        "cost": status.get("cost"),
        "size": status.get("size"),
    }


TOOL = {
    "name": "generate_image",
    "description": "通过 vv666 的 gpt-image-2.6 生成图片。默认使用快速 flare 版、4K、最高画质和高复杂度，按次收费档位和尺寸不改变单价。用户明确要求增强细节或最高品质时使用 sunburst 版。工具会等待任务完成并返回图片。",
    "inputSchema": {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "图片内容描述"},
            "aspect_ratio": {"type": "string", "enum": ["auto", "1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "5:4", "4:5", "2:1", "1:2", "21:9", "9:21"], "default": "1:1"},
            "resolution": {"type": "string", "enum": ["auto", "1K", "2K", "4K"], "default": "4K"},
            "quality": {"type": "string", "enum": ["auto", "low", "medium", "high", "xhigh", "max"], "default": "max"},
            "version": {"type": "string", "enum": ["flare", "sunburst"], "default": "flare"},
            "complexity": {"type": "string", "enum": ["low", "medium", "high"], "default": "high"},
            "output_format": {"type": "string", "enum": ["png", "jpeg", "webp"], "default": "png"},
            "background": {"type": "string", "enum": ["auto", "opaque", "transparent"], "default": "auto"},
        },
        "required": ["prompt"],
    },
}


def send(message: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(message, ensure_ascii=False, separators=(",", ":")) + "\n")
    sys.stdout.flush()


def handle(message: dict[str, Any]) -> None:
    method = message.get("method")
    request_id = message.get("id")
    if method == "notifications/initialized" or method == "notifications/cancelled":
        return
    if method == "initialize":
        send({"jsonrpc": "2.0", "id": request_id, "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "vv666-codex-image", "version": "0.1.0"},
        }})
        return
    if method == "ping":
        send({"jsonrpc": "2.0", "id": request_id, "result": {}})
        return
    if method == "tools/list":
        send({"jsonrpc": "2.0", "id": request_id, "result": {"tools": [TOOL]}})
        return
    if method == "tools/call":
        params = message.get("params") or {}
        if params.get("name") != "generate_image":
            result = {"content": [{"type": "text", "text": "未知工具名。"}], "isError": True}
        else:
            try:
                output = generate_image(params.get("arguments") or {})
                text = f"图片已生成。task_id={output['task_id']}"
                if output.get("cost") is not None:
                    text += f"，费用={output['cost']}"
                result = {"content": [
                    {"type": "text", "text": text},
                    {"type": "image", "data": output["image_data"], "mimeType": output["mime_type"]},
                ]}
            except Exception as exc:
                result = {"content": [{"type": "text", "text": str(exc)}], "isError": True}
        send({"jsonrpc": "2.0", "id": request_id, "result": result})
        return
    if request_id is not None:
        send({"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": f"Method not found: {method}"}})


def main() -> None:
    # MCP stdio is UTF-8 even when the Windows console uses another code page.
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        try:
            request = json.loads(line)
            if isinstance(request, dict):
                handle(request)
        except Exception as exc:
            # Keep stdout strictly reserved for MCP JSON-RPC messages.
            print(f"MCP request error: {exc}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
