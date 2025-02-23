import asyncio
import json

import redis.exceptions

from ai_chat_handler.exceptions import OpenAiException
from ai_chat_handler.openai_tools import do_openrouter_stream
from mmk_internals import statistics
from utils.asyncio import rdb
from utils.log_tools import create_logger

MAX_TOKEN_PER_MESSAGE = 1200
PARTIAL_LENGTH = 50
COUNT_THREADS = 12

_crash_log = create_logger("ai_chat_handler")


async def handle_request(context_id):
    root = f"aichat:{context_id}"

    # Build previous messages stack
    messages = []
    for msg in await rdb.lrange(root, 0, -1):
        msg = json.loads(msg)
        if msg is None or msg["role"] == "error":
            continue
        messages.append({'role': msg["role"], "content": msg["content"]})
    if messages is None or len(messages) == 0:
        return

    # Build request data
    request_data = {
        "model": await rdb.get(f"{root}:model"),
        "stream": True,
        "max_tokens": MAX_TOKEN_PER_MESSAGE,
        "messages": [
            *messages
        ]
    }

    # Start stream read
    current_part = ""
    role = "assistant"
    last_send_len = 0
    last_chunk = {}
    async for line in do_openrouter_stream("/v1/chat/completions", request_data):
        if not line.startswith(b"data: "):
            continue
        if b"[DONE]" in line:
            break

        # Parse chunks
        data = json.loads(line.decode("utf8").split("data: ", 1)[1])
        if "error" in data:
            message = str(data["error"]["message"])
            current_part = "Provider error: " + message
            role = "error"
            statistics.reach_goal("ai_chat", "error")
            break
        elif "choices" not in data:
            statistics.reach_goal("ai_chat", "error")
            raise Exception(f"Got unknown AI stream block {data}")

        data = data["choices"]
        for part in data:
            last_chunk = part
            if "content" in part['delta']:
                current_part += part['delta']["content"]

        # Push to client
        if len(current_part) - last_send_len > PARTIAL_LENGTH:
            await rdb.rpush(f"aichat:{context_id}:partial", json.dumps({
                "role": "assistant",
                "content": f"{current_part}...",
                "finish_reason": None
            }))
            last_send_len = len(current_part)

    # Empty response check
    if role != "error" and 'delta' not in last_chunk:
        _crash_log.error(f"Empty response, {last_chunk}, full={current_part}")
        role = "error"
        current_part = "Unknown provider error (empty response)"

    # Finish reason check
    finish_reason = 'error' if role == 'error' else last_chunk.get("finish_reason")
    if finish_reason is None and last_chunk['delta']['content'] == '':
        finish_reason = 'stop'

    # Task complete, push all to log
    return {
        "role": role,
        "content": current_part,
        "finish_reason": finish_reason,
        "index": await rdb.llen(root)
    }


async def handler(name: str):
    print(f"Starting handler coro {name}...")
    while True:
        try:
            _, context_id = await rdb.blpop("aichat:queue")
        except redis.exceptions.ConnectionError:
            _crash_log.info(f"{name}: Can't connect to redis, sleep for 5s and retry...")
            statistics.reach_goal("ai_chat", "error")
            await asyncio.sleep(5)
            continue

        root = f"aichat:{context_id}"

        # noinspection PyBroadException
        try:
            full_message = await handle_request(context_id)
        except OpenAiException as e:
            _crash_log.error(str(e))
            full_message = {
                "role": "error",
                "content": e.args[0],
                "finish_reason": "stop",
                "index": await rdb.llen(root),
            }
        except Exception:
            _crash_log.exception("Unknown error")
            full_message = {
                "role": "error",
                "content": "Server-side error",
                "finish_reason": "stop",
                "index": await rdb.llen(root),
            }

        # Write full message, cleanup
        full_message = json.dumps(full_message)
        await rdb.rpush(root, full_message)
        await rdb.delete(f"{root}:partial")
        await rdb.rpush(f"{root}:partial", full_message)
        await rdb.expire(f"{root}:partial", 3600)
        await rdb.delete(f"{root}:lock")

        # Statistics
        statistics.reach_goal("ai_chat", "requests_handled")


async def main():
    handlers = [asyncio.create_task(handler(f"handler{i}")) for i in range(COUNT_THREADS)]
    await asyncio.gather(*handlers)


if __name__ == "__main__":
    asyncio.run(main())
