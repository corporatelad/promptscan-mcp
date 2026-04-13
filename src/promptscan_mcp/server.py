"""PromptScan MCP server.

Exposes a single `scan_text` tool that calls the PromptScan API
(https://promptscan.dev) to detect prompt injection attacks.

Configuration (environment variables):
    PROMPTSCAN_API_KEY  — your PromptScan API key (required)
    PROMPTSCAN_API_URL  — override base URL (default: https://promptscan.dev)
"""

import os
import json
import urllib.request
import urllib.error
from typing import Any

import mcp.server.stdio
import mcp.types as types
from mcp.server import Server

API_URL = os.environ.get("PROMPTSCAN_API_URL", "https://promptscan.dev").rstrip("/")
API_KEY = os.environ.get("PROMPTSCAN_API_KEY", "")

app = Server("promptscan")


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name="scan_text",
            description=(
                "Scan text for prompt injection attacks before passing it to an LLM. "
                "Returns a risk score (0.0–1.0), an injection_detected flag, the "
                "detected attack type (if any), and the layer that triggered detection. "
                "Use this tool to validate untrusted user input, retrieved documents, "
                "or any text that will be included in an LLM prompt."
            ),
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "The text to scan for prompt injection.",
                    },
                    "sensitivity": {
                        "type": "string",
                        "enum": ["low", "medium", "high"],
                        "description": (
                            "Detection sensitivity. 'low' reduces false positives, "
                            "'high' catches more subtle attacks. Default: 'medium'."
                        ),
                    },
                },
                "required": ["text"],
            },
        )
    ]


@app.call_tool()
async def call_tool(name: str, arguments: dict[str, Any]) -> list[types.TextContent]:
    if name != "scan_text":
        raise ValueError(f"Unknown tool: {name}")

    api_key = API_KEY
    if not api_key:
        return [
            types.TextContent(
                type="text",
                text=json.dumps({
                    "error": "PROMPTSCAN_API_KEY environment variable is not set. "
                             "Get a free key at https://promptscan.dev"
                }),
            )
        ]

    text = arguments.get("text", "")
    sensitivity = arguments.get("sensitivity", "medium")

    payload = json.dumps({"text": text, "sensitivity": sensitivity}).encode()
    req = urllib.request.Request(
        f"{API_URL}/v1/scan",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "X-API-Key": api_key,
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            result = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        try:
            detail = json.loads(body).get("detail", body)
        except Exception:
            detail = body
        return [
            types.TextContent(
                type="text",
                text=json.dumps({"error": f"HTTP {exc.code}: {detail}"}),
            )
        ]
    except Exception as exc:
        return [
            types.TextContent(
                type="text",
                text=json.dumps({"error": str(exc)}),
            )
        ]

    return [types.TextContent(type="text", text=json.dumps(result))]


def main() -> None:
    import asyncio

    async def _run() -> None:
        async with mcp.server.stdio.stdio_server() as (read_stream, write_stream):
            await app.run(
                read_stream,
                write_stream,
                app.create_initialization_options(),
            )

    asyncio.run(_run())


if __name__ == "__main__":
    main()
