# vv666 Image MCP for Codex

A small, dependency-free MCP server that exposes vv666 `gpt-image-2.6` as a `generate_image` tool in Codex.

## Why this adapter exists

The integration notes report that `gpt-image-2.6` rejects `POST /v1/images/generations`. It accepts vv666's asynchronous media API instead. This server submits `POST /v1/media/generate`, polls `GET /v1/skills/task-status`, downloads the finished image, and returns it as MCP image content.

This first iteration supports text-to-image. It does not implement image editing, reference-image uploads, GIF, or SVG.

## Requirements

- Codex with support for local stdio MCP servers
- Python 3.10 or newer
- A valid vv666 API key with `gpt-image-2.6` enabled

The key must be rotated if it was included in any shared or published copy of the earlier integration notes. Store the replacement in the Windows user environment as `VV666_API_KEY`. Do not put the key in this folder, a TOML file, or Git.

## Install

1. Put this folder in a stable local path. For example, `D:\Codex\tools\vv666-codex-image-mcp`.
2. Set the Windows user environment variable `VV666_API_KEY` or `WANWANAI_API_KEY`. The server accepts either name, so an existing `WANWANAI_API_KEY` can be reused.
3. Add a server entry to `%USERPROFILE%\.codex\config.toml`, adjusting the Python and folder paths:

```toml
[mcp_servers.vv666_image]
command = "C:\\Path\\To\\python.exe"
args = ["D:\\Codex\\tools\\vv666-codex-image-mcp\\server.py"]
startup_timeout_sec = 10
tool_timeout_sec = 360
```

4. Fully quit and reopen Codex so it inherits the environment variable and reloads MCP configuration.
5. Check the MCP tools list for `generate_image`.

No API key is needed in `config.toml`. The server reads it from its process environment.

## Make image requests trigger automatically

Codex chooses tools based on the current conversation. To make image requests reliably select this tool, copy this repository's `AGENTS.md` instructions to `%USERPROFILE%\.codex\AGENTS.md` for user-wide behavior, or keep `AGENTS.md` in a project folder where you want the behavior. Restart Codex after changing global instructions. Tool use still depends on the MCP server being available and enabled.

## Example request

Ask Codex to use `generate_image` with a prompt. Optional arguments are `aspect_ratio`, `resolution`, `quality`, `version`, `complexity`, `output_format`, and `background`.

Defaults are 4K, maximum quality, high complexity, and the fast standard `flare` version. The request defaults to a square PNG with automatic background. The documented and measured per-call price is unchanged across these quality and resolution settings. A square 4K test returned a 2880 × 2880 PNG at the same 0.0231 per-call charge as the earlier 1K test. When a user explicitly asks for richer detail or the highest fidelity, choose the enhanced `sunburst` version. Supported output formats in this iteration are PNG, JPEG, and WebP.

The tool waits up to five minutes. If that limit is reached, it reports the task ID and warns against blindly retrying because the original task may still be running.

## Validate locally

Run `python server.py` from a terminal. It will wait for MCP JSON-RPC messages on standard input. Standard output is reserved for the protocol. No network call occurs until Codex invokes `generate_image`.

## Security

- Never commit API keys, `.env` files, request logs containing credentials, or key-bearing integration notes.
- The API key is sent only as a Bearer authorization header to `VV666_BASE_URL`.
- `VV666_BASE_URL` can optionally override the default `https://api.vv666.ai`.
- Treat image result URLs and generated images as potentially private data.
