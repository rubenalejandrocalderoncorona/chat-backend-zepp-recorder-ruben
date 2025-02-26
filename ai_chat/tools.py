import json

from utils import rdb


def is_overloaded():
    if rdb.exists("aichat:queue_lock"):
        return True
    elif rdb.llen(f"aichat:queue") > 80:
        rdb.set("aichat:queue_lock", 1)
        rdb.expire("aichat:queue_lock", 1200)
        return True
    else:
        return False


def get_server_message(account_usage):
    if rdb.llen(f"aichat:queue") > 40:
        server_message = {"role": "system", "content": "Note: current server load is very high, so handling of your "
                                                       "message may take some time..."}
    elif account_usage % 20 == 0:
        server_message = {"role": "donate", "content": "Like this app? Consider to make a donations: "
                                                       "https://mmk.pw/en/donate"}
    else:
        server_message = None

    return server_message


def write_new_user_message(context_id, message_text, model_name):
    root = f"aichat:{context_id}"
    new_message = {"role": "user", "content": message_text}
    new_length = rdb.rpush(root, json.dumps(new_message))
    if new_length == 1:
        rdb.expire(root, 3600 * 2)

    rdb.delete(f"{root}:partial")
    rdb.rpush(f"{root}:partial", json.dumps({
        "role": "assistant",
        "content": "...",
        "finish_reason": None,
    }))
    rdb.set(f"{root}:lock", "true")
    rdb.expire(f"{root}:lock", 3600 * 2)
    rdb.set(f"{root}:model", model_name)
    rdb.expire(f"{root}:model", 3600 * 2)

    rdb.rpush(f"aichat:queue", str(context_id))
    rdb.expire(f"aichat:queue", 3600 * 2)
