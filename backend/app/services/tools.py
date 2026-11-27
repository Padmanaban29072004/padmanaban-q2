import asyncio
import ast
import ipaddress
import json
import math
import operator
import socket
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlsplit

import httpx
import httpcore
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.confirmation import ToolConfirmation

CONFIRMATION_TTL_SECONDS = 600


def validate_outbound_url(url: str) -> str:
    """Validate an outbound tool URL before any backend network access."""
    if not isinstance(url, str) or len(url) > 2048:
        raise ValueError("URL is invalid or too long")
    parsed = urlsplit(url)
    if parsed.scheme not in {"http", "https"} or parsed.username or parsed.password:
        raise ValueError("Only unauthenticated HTTP(S) URLs are allowed")
    if not parsed.hostname:
        raise ValueError("URL must include a hostname")
    try:
        port = parsed.port
    except ValueError as exc:
        raise ValueError("URL port is invalid") from exc
    if port is not None and port not in {80, 443}:
        raise ValueError("Only ports 80 and 443 are allowed")
    hostname = parsed.hostname.rstrip(".").lower()
    if hostname in {"localhost", "metadata.google.internal"} or hostname.endswith(".local"):
        raise ValueError("Private hostnames are not allowed")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        address = None
    if address is not None and (
        address.is_private
        or address.is_loopback
        or address.is_link_local
        or address.is_multicast
        or address.is_reserved
        or address.is_unspecified
    ):
        raise ValueError("Private or reserved addresses are not allowed")
    return url


async def _validate_resolved_hostname(hostname: str) -> str:
    loop = asyncio.get_running_loop()
    try:
        results = await asyncio.wait_for(
            loop.run_in_executor(
                None,
                lambda: socket.getaddrinfo(hostname, None, type=socket.SOCK_STREAM),
            ),
            timeout=3.0,
        )
    except (socket.gaierror, asyncio.TimeoutError) as exc:
        raise ValueError("URL hostname could not be resolved") from exc
    addresses: list[str] = []
    for result in results:
        address = ipaddress.ip_address(result[4][0])
        addresses.append(str(address))
        if (
            address.is_private
            or address.is_loopback
            or address.is_link_local
            or address.is_multicast
            or address.is_reserved
            or address.is_unspecified
        ):
            raise ValueError("URL resolves to a private or reserved address")
    return addresses[0]


class _PinnedNetworkBackend(httpcore.AsyncNetworkBackend):
    def __init__(self, address: str):
        self.address = address
        self.backend = httpcore.AnyIOBackend()

    async def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: list[tuple[int, int, int]] | None = None,
    ) -> httpcore.AsyncNetworkStream:
        return await self.backend.connect_tcp(
            self.address,
            port,
            timeout=timeout,
            local_address=local_address,
            socket_options=socket_options,
        )

    async def connect_unix_socket(self, path: str, timeout: float | None = None):
        raise OSError("Unix sockets are not allowed")

    async def sleep(self, seconds: float) -> None:
        await self.backend.sleep(seconds)


class _PinnedTransport(httpx.AsyncBaseTransport):
    def __init__(self, address: str):
        self.pool = httpcore.AsyncConnectionPool(
            network_backend=_PinnedNetworkBackend(address),
            max_connections=10,
            max_keepalive_connections=5,
        )

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        core_request = httpcore.Request(
            request.method,
            str(request.url),
            headers=request.headers.raw,
            content=request.stream,
            extensions=request.extensions,
        )
        response = await self.pool.handle_async_request(core_request)
        return httpx.Response(
            response.status,
            headers=response.headers,
            stream=_CoreByteStream(response),
            extensions=response.extensions,
            request=request,
        )

    async def aclose(self) -> None:
        await self.pool.aclose()


class _CoreByteStream(httpx.AsyncByteStream):
    def __init__(self, response: httpcore.Response):
        self.response = response

    async def __aiter__(self):
        async for chunk in self.response.aiter_stream():
            yield chunk

    async def aclose(self) -> None:
        await self.response.aclose()


BUILTIN_TOOLS = [
    {
        "name": "get_current_time",
        "display_name": "Get Current Time",
        "description": "Returns the current UTC date and time.",
        "parameters_schema": json.dumps(
            {"type": "object", "properties": {}, "additionalProperties": False}
        ),
        "requires_confirmation": False,
    },
    {
        "name": "calculator",
        "display_name": "Calculator",
        "description": "Evaluate a basic arithmetic expression like '2 + 2 * 3'.",
        "parameters_schema": json.dumps(
            {
                "type": "object",
                "properties": {
                    "expression": {"type": "string", "description": "Arithmetic expression"}
                },
                "required": ["expression"],
            }
        ),
        "requires_confirmation": False,
    },
    {
        "name": "http_request",
        "display_name": "HTTP Request",
        "description": "Perform an HTTP GET/POST to an external API URL.",
        "parameters_schema": json.dumps(
            {
                "type": "object",
                "properties": {
                    "url": {"type": "string"},
                    "method": {"type": "string", "enum": ["GET", "POST"]},
                    "body": {"type": "string", "description": "Optional JSON body for POST"},
                },
                "required": ["url"],
            }
        ),
        "requires_confirmation": True,
    },
    {
        "name": "create_reminder",
        "display_name": "Create Reminder",
        "description": "Create a reminder note for the user (simulated action).",
        "parameters_schema": json.dumps(
            {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "when": {"type": "string", "description": "When the reminder is due"},
                },
                "required": ["title"],
            }
        ),
        "requires_confirmation": True,
    },
]


def safe_eval_arithmetic(expression: str) -> str:
    allowed = set("0123456789+-*/().% ")
    if not expression or len(expression) > 500 or any(c not in allowed for c in expression):
        return "Error: only basic arithmetic is allowed"

    operators = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
    }

    def evaluate(node: ast.AST, depth: int = 0) -> int | float:
        if depth > 50:
            raise ValueError("expression is too complex")
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            if isinstance(node.value, bool) or abs(node.value) > 1_000_000:
                raise ValueError("number is out of range")
            return node.value
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = evaluate(node.operand, depth + 1)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and type(node.op) in operators:
            left = evaluate(node.left, depth + 1)
            right = evaluate(node.right, depth + 1)
            value = operators[type(node.op)](left, right)
            if not math.isfinite(value) or abs(value) > 1_000_000_000_000:
                raise ValueError("result is out of range")
            return value
        raise ValueError("only basic arithmetic is allowed")

    try:
        tree = ast.parse(expression, mode="eval")
        value = evaluate(tree.body)
        return str(value)
    except Exception as exc:  # noqa: BLE001
        return f"Error: {exc}"


def validate_tool_arguments(name: str, arguments: dict[str, Any]) -> None:
    if not isinstance(arguments, dict):
        raise ValueError("Tool arguments must be an object")
    if name == "calculator":
        if not isinstance(arguments.get("expression"), str):
            raise ValueError("Calculator expression is required")
    elif name == "create_reminder":
        if not isinstance(arguments.get("title"), str) or not arguments["title"].strip():
            raise ValueError("Reminder title is required")
        if len(arguments["title"]) > 500:
            raise ValueError("Reminder title is too long")
    elif name == "http_request":
        url = arguments.get("url")
        if not isinstance(url, str):
            raise ValueError("HTTP request URL is required")
        validate_outbound_url(url)
        method = (arguments.get("method") or "GET").upper()
        if method not in {"GET", "POST"}:
            raise ValueError("HTTP method is not allowed")
        body = arguments.get("body")
        if body is not None and not isinstance(body, str):
            raise ValueError("HTTP request body must be text")


async def execute_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    validate_tool_arguments(name, arguments)
    if name == "get_current_time":
        return {"ok": True, "result": datetime.now(timezone.utc).isoformat()}
    if name == "calculator":
        return {"ok": True, "result": safe_eval_arithmetic(arguments.get("expression", ""))}
    if name == "http_request":
        url = arguments.get("url", "")
        validate_outbound_url(url)
        hostname = urlsplit(url).hostname
        if hostname is None:
            raise ValueError("URL must include a hostname")
        resolved_address = await _validate_resolved_hostname(hostname)
        method = (arguments.get("method") or "GET").upper()
        if method not in {"GET", "POST"}:
            raise ValueError("HTTP method is not allowed")
        body = arguments.get("body")
        if body is not None and (not isinstance(body, str) or len(body.encode()) > 64 * 1024):
            raise ValueError("HTTP request body is too large")
        async with httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=False,
            trust_env=False,
            transport=_PinnedTransport(resolved_address),
        ) as client:
            headers = {"Content-Type": "application/json"} if method == "POST" else None
            # `client.send` is awaitable, not an async context manager; `stream`
            # owns the response lifecycle and guarantees the connection closes.
            async with client.stream(method, url, content=body, headers=headers) as resp:
                chunks: list[bytes] = []
                size = 0
                async for chunk in resp.aiter_bytes():
                    remaining = 2000 - size
                    if remaining <= 0:
                        break
                    chunks.append(chunk[:remaining])
                    size += len(chunks[-1])
                    if size >= 2000:
                        break
                response_text = b"".join(chunks).decode("utf-8", errors="replace")
                return {
                    "ok": resp.is_success,
                    "status_code": resp.status_code,
                    "result": response_text,
                }
    if name == "create_reminder":
        return {
            "ok": True,
            "result": {
                "id": str(uuid.uuid4()),
                "title": arguments.get("title"),
                "when": arguments.get("when"),
                "status": "created",
            },
        }
    return {"ok": False, "result": f"Unknown tool: {name}"}


async def request_confirmation(
    db: AsyncSession,
    *,
    tool_name: str,
    tool_call_id: str,
    arguments: dict[str, Any],
    user_id: int | None,
    agent_id: int,
    conversation_id: int,
    session_id: str,
    source: str,
) -> dict[str, Any]:
    confirmation_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    db.add(
        ToolConfirmation(
            id=confirmation_id,
            user_id=user_id,
            agent_id=agent_id,
            conversation_id=conversation_id,
            session_id=session_id,
            source=source,
            tool_name=tool_name,
            tool_call_id=tool_call_id,
            arguments_json=json.dumps(arguments),
            created_at=now,
            expires_at=now + timedelta(seconds=CONFIRMATION_TTL_SECONDS),
        )
    )
    await db.flush()
    return {
        "needs_confirmation": True,
        "confirmation_id": confirmation_id,
        "tool_name": tool_name,
        "arguments": arguments,
        "message": f"Confirm action: {tool_name}?",
    }


async def confirm_and_execute(
    db: AsyncSession,
    *,
    confirmation_id: str,
    approved: bool,
    user_id: int | None,
    agent_id: int,
    conversation_id: int,
    session_id: str,
    source: str,
) -> dict[str, Any]:
    result = await db.execute(
        select(ToolConfirmation)
        .where(ToolConfirmation.id == confirmation_id)
        .with_for_update()
    )
    pending = result.scalar_one_or_none()
    if not pending:
        return {"ok": False, "result": "Confirmation expired or not found"}
    now = datetime.now(timezone.utc)
    expires_at = pending.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if pending.consumed_at is not None or expires_at <= now:
        return {"ok": False, "result": "Confirmation expired or already used"}
    if (
        pending.user_id != user_id
        or pending.agent_id != agent_id
        or pending.conversation_id != conversation_id
        or pending.session_id != session_id
        or pending.source != source
    ):
        return {"ok": False, "result": "Confirmation scope does not match this session"}
    pending.consumed_at = now
    await db.flush()
    if not approved:
        return {"ok": False, "result": "Action cancelled by user"}
    try:
        arguments = json.loads(pending.arguments_json or "{}")
    except (TypeError, json.JSONDecodeError):
        return {"ok": False, "result": "Stored tool arguments are invalid"}
    if not isinstance(arguments, dict):
        return {"ok": False, "result": "Stored tool arguments are invalid"}
    return await execute_tool(pending.tool_name, arguments)


def tools_to_openai_schema(tools: list[Any]) -> list[dict[str, Any]]:
    schemas = []
    for tool in tools:
        params = json.loads(tool.parameters_schema or "{}")
        schemas.append(
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": params,
                },
            }
        )
    return schemas
