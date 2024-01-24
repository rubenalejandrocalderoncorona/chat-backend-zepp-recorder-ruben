import json
import logging
import os
import signal
import threading
import time
import traceback
from logging.handlers import RotatingFileHandler

import redis.exceptions

from ai_chat_handler.stream import openai_stream_post
from utils import rdb, secrets, statistics

MAX_TOKEN_PER_MESSAGE = 600
PARTIAL_LENGTH = 50
COUNT_THREADS = 12

_crash_log = logging.getLogger("gpt_error_log")
_crash_log.setLevel(logging.DEBUG)
_crash_log.addHandler(RotatingFileHandler("data/gpt_error.log",
                                          maxBytes=1048576,
                                          backupCount=10))


def _get_messages_stack(context_id):
    root = f"zapps:gpt:{context_id}"
    messages = []
    for msg in rdb.lrange(root, 0, -1):
        msg = json.loads(msg)
        if msg["role"] == "error":
            return
        messages.append({'role': msg["role"], "content": msg["content"]})

    return messages


def _do_streamed_handle(context_id):
    root = f"zapps:gpt:{context_id}"

    messages = _get_messages_stack(context_id)
    if messages is None or len(messages) == 0:
        return

    request_data = {
        "model": secrets["openai_model"],
        "stream": True,
        "max_tokens": MAX_TOKEN_PER_MESSAGE,
        "messages": [
            {"role": "system", "content": "You are a helpful assistant"},
            *messages
        ]
    }

    responds = openai_stream_post("/v1/chat/completions",
                                  body=request_data)

    if responds.status_code != 200:
        raise Exception(f"While handling context_id {context_id}\n{responds.text}\n\n")

    current_part = ""
    role = "assistant"
    last_send_len = 0
    last_chunk = {}
    for line in responds.iter_lines():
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
            break
        elif "choices" not in data:
            raise Exception(f"Got unknown OpenAI stream block {data}")

        data = data["choices"]
        for part in data:
            last_chunk = part
            if "content" in part['delta']:
                current_part += part['delta']["content"]

        # Push to client
        if len(current_part) - last_send_len > PARTIAL_LENGTH:
            rdb.rpush(f"zapps:gpt:{context_id}:partial", json.dumps({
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
        "index": rdb.llen(root)
    }


def _handle_gpt_message(context_id):
    root = f"zapps:gpt:{context_id}"

    # noinspection PyBroadException
    try:
        full_message = _do_streamed_handle(context_id)
    except Exception:
        _crash_log.exception("Unknown error")
        full_message = {
            "role": "error",
            "content": "Server-side error",
            "finish_reason": "stop",
            "index": rdb.llen(root),
        }

    full_message = json.dumps(full_message)
    rdb.rpush(root, full_message)

    rdb.delete(f"{root}:partial")
    rdb.rpush(f"{root}:partial", full_message)

    rdb.delete(f"{root}:lock")


def _gpt_handler_loop():
    print(f"Starting handler thread {threading.current_thread().name}...", flush=True)
    while True:
        try:
            _, context_id = rdb.blpop("zapps:gpt:queue")
        except redis.exceptions.ConnectionError:
            _crash_log.info(f"Can't connect to redis, sleep for 5s and retry...")
            time.sleep(5)
            continue

        # noinspection PyBroadException
        try:
            _handle_gpt_message(context_id)
            statistics.increase("ai_chat", "requests_handled")
        except Exception:
            traceback.print_exc()
            statistics.increase("ai_chat", "requests_failed")
            _crash_log.exception(f"Unknown error on {context_id} handling")


def _gpt_start_threads():
    for i in range(COUNT_THREADS):
        threading.Thread(target=_gpt_handler_loop, name=f"gpt{i}").start()

    # noinspection PyUnresolvedReferences,PyProtectedMember
    signal.signal(signal.SIGINT, lambda _, __: os._exit(0))

    # Sleep forever
    threading.Event().wait()


if __name__ == "__main__":
    _gpt_start_threads()
