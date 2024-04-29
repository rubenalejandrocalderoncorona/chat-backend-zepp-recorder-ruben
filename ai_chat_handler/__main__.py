import asyncio
import json

import redis.exceptions

from ai_chat_handler.openai_tools import do_openai_stream
from utils import secrets, statistics
from utils.asyncio import rdb
from utils.log_tools import create_logger

MAX_TOKEN_PER_MESSAGE = 600
PARTIAL_LENGTH = 50
COUNT_THREADS = 12

_crash_log = create_logger("ai_chat_handler")


async def handle_request(context_id):
    root = f"zapps:gpt:{context_id}"

    # Build previous messages stack
    messages = []
    for msg in await rdb.lrange(root, 0, -1):
        msg = json.loads(msg)
        if msg["role"] == "error":
            return
        messages.append({'role': msg["role"], "content": msg["content"]})
    if messages is None or len(messages) == 0:
        return

    # Build request data
    request_data = {
        "model": secrets["openai_model"],
        "stream": True,
        "max_tokens": MAX_TOKEN_PER_MESSAGE,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant"},
            *messages
        ]
    }

    # Start stream read
    current_part = ""
    role = "assistant"
    last_send_len = 0
    last_chunk = {}
    async for line in do_openai_stream("/v1/chat/completions", request_data):
        if not line.startswith(b"data: "):
            continue
        if b"[DONE]" in line:
            break

        # Parse chunks
        data = json.loads(line.decode("utf8").split("data: ", 1)[1])
        if "error" in data:
            message = str(data["error"]["message"])
            current_part = "OpenAI error: " + message[0:message.index(".")]
            role = "error"
            await statistics.increase_split_async("ai_chat", "error")
            break
        elif "choices" not in data:
            await statistics.increase_split_async("ai_chat", "error")
            raise Exception(f"Got unknown OpenAI stream block {data}")

        data = data["choices"]
        for part in data:
            last_chunk = part
            if "content" in part['delta']:
                current_part += part['delta']["content"]

        # Push to client
        if len(current_part) - last_send_len > PARTIAL_LENGTH:
            await rdb.rpush(f"zapps:gpt:{context_id}:partial", json.dumps({
                "role": "assistant",
                "content": f"{current_part}...",
                "finish_reason": None
            }))
            last_send_len = len(current_part)

    # Debug
    if "finish_reason" not in last_chunk:
        _crash_log.warning(f"Unsupported chunk: {json.dumps(last_chunk)}")

    # Task complete, push all to log
    return {
        "role": role,
        "content": current_part,
        "finish_reason": last_chunk["finish_reason"],
        "index": await rdb.llen(root)
    }


async def handler(name: str):
    print(f"Starting handler coro {name}...")
    while True:
        try:
            _, context_id = await rdb.blpop("zapps:gpt:queue")
        except redis.exceptions.ConnectionError:
            _crash_log.info(f"{name}: Can't connect to redis, sleep for 5s and retry...")
            await statistics.increase_split_async("ai_chat", "error")
            await asyncio.sleep(5)
            continue

        root = f"zapps:gpt:{context_id}"

        # noinspection PyBroadException
        try:
            full_message = await handle_request(context_id)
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
        await statistics.increase_split_async("ai_chat", "requests_handled")


async def main():
    handlers = [asyncio.create_task(handler(f"handler{i}")) for i in range(COUNT_THREADS)]
    await asyncio.gather(*handlers)


if __name__ == "__main__":
    asyncio.run(main())
