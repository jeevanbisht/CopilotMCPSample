#!/usr/bin/env python3
"""
MCP Server for Microsoft Copilot Studio
Uses Streamable HTTP transport (required by Copilot Studio; SSE deprecated Aug 2025).
Endpoint: POST/GET /mcp
"""

import contextlib
import logging
from collections.abc import AsyncIterator

from mcp.server import Server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.types import Tool, TextContent
from starlette.applications import Starlette
from starlette.routing import Mount
import uvicorn

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create MCP server instance
app_server = Server("hello-world-server")

@app_server.list_tools()
async def list_tools() -> list[Tool]:
    """List available tools."""
    return [
        Tool(
            name="say_hello",
            description="Returns a hello world greeting. Optionally accepts a name to personalize the greeting.",
            inputSchema={
                "type": "object",
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "Optional name to personalize the greeting (defaults to 'World')"
                    }
                },
                "required": []
            }
        )
    ]

@app_server.call_tool()
async def call_tool(name: str, arguments: dict) -> list[TextContent]:
    """Handle tool calls."""
    if name == "say_hello":
        person_name = arguments.get("name", "World")
        greeting = f"Hello, {person_name}!"
        logger.info(f"say_hello called with name: {person_name}")
        return [TextContent(type="text", text=greeting)]
    raise ValueError(f"Unknown tool: {name}")

# Create Streamable HTTP session manager
session_manager = StreamableHTTPSessionManager(app_server)

@contextlib.asynccontextmanager
async def lifespan(app: Starlette) -> AsyncIterator[None]:
    """Manage session manager lifecycle."""
    async with session_manager.run():
        logger.info("MCP Streamable HTTP session manager running")
        yield

# Starlette app used only for lifespan management (session_manager.run())
_lifespan_app = Starlette(lifespan=lifespan)

class MCPApp:
    """
    Top-level ASGI app:
    - Lifespan events → Starlette (manages session_manager lifecycle)
    - HTTP /mcp       → session_manager.handle_request directly (no Starlette routing)
    """
    async def __call__(self, scope, receive, send):
        if scope["type"] == "lifespan":
            await _lifespan_app(scope, receive, send)
        elif scope["type"] == "http":
            path = scope.get("path", "")
            if path == "/mcp" or path.startswith("/mcp/"):
                await session_manager.handle_request(scope, receive, send)
            else:
                from starlette.responses import Response
                await Response("Not Found", status_code=404)(scope, receive, send)

starlette_app = MCPApp()

if __name__ == "__main__":
    logger.info("Starting MCP Hello World Server on http://localhost:80")
    logger.info("MCP Streamable HTTP endpoint: http://localhost:80/mcp")
    uvicorn.run(starlette_app, host="0.0.0.0", port=80)