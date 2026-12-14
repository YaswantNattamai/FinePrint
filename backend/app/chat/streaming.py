"""Encoder for the Vercel AI SDK "UI message stream" protocol (Server-Sent Events).

Each event is `data: <json>\\n\\n`; the stream ends with `data: [DONE]`. The response must
carry the `x-vercel-ai-ui-message-stream: v1` header so `useChat` parses it.
"""

import json
from typing import Any

STREAM_HEADERS = {
    "x-vercel-ai-ui-message-stream": "v1",
    "Cache-Control": "no-cache, no-transform",
    "X-Accel-Buffering": "no",  # stop proxies buffering the stream
}


def sse(payload: dict[str, Any] | str) -> str:
    data = payload if isinstance(payload, str) else json.dumps(payload, separators=(",", ":"))
    return f"data: {data}\n\n"


def start(message_id: str) -> str:
    return sse({"type": "start", "messageId": message_id})


def start_step() -> str:
    return sse({"type": "start-step"})


def finish_step() -> str:
    return sse({"type": "finish-step"})


def text_start(part_id: str) -> str:
    return sse({"type": "text-start", "id": part_id})


def text_delta(part_id: str, delta: str) -> str:
    return sse({"type": "text-delta", "id": part_id, "delta": delta})


def text_end(part_id: str) -> str:
    return sse({"type": "text-end", "id": part_id})


def data_part(name: str, data: Any, *, transient: bool = False) -> str:
    """Custom `data-<name>` part. Transient parts reach `onData` but aren't kept in the message."""
    event: dict[str, Any] = {"type": f"data-{name}", "data": data}
    if transient:
        event["transient"] = True
    return sse(event)


def error(message: str) -> str:
    return sse({"type": "error", "errorText": message})


def finish() -> str:
    return sse({"type": "finish"})


def done() -> str:
    return sse("[DONE]")
