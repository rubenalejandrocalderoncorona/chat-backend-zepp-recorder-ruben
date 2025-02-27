import json

from utils import rdb


async def is_overloaded():
    if await rdb.exists("aichat:queue_lock"):
        return True
    elif await rdb.llen(f"aichat:queue") > 30:
        await rdb.set("aichat:queue_lock", 1)
        await rdb.expire("aichat:queue_lock", 1200)
        return True
    else:
        return False


async def get_server_message(account_usage):
    if await rdb.llen(f"aichat:queue") > 10:
        server_message = {"role": "system", "content": "Note: current server load is very high, so handling of your "
                                                       "message may take some time..."}
    elif account_usage % 20 == 0:
        server_message = {"role": "donate", "content": "Like this app? Consider to make a donations: "
                                                       "https://mmk.pw/en/donate"}
    else:
        server_message = None

    return server_message


async def write_new_user_message(context_id, message_text, model_name):
    root = f"aichat:{context_id}"
    new_message = {"role": "user", "content": message_text}
    new_length = await rdb.rpush(root, json.dumps(new_message))
    if new_length == 1:
        await rdb.expire(root, 3600 * 2)

    await rdb.delete(f"{root}:partial")
    await rdb.rpush(f"{root}:partial", json.dumps({
        "role": "assistant",
        "content": "...",
        "finish_reason": None,
    }))
    await rdb.set(f"{root}:lock", "true")
    await rdb.expire(f"{root}:lock", 3600 * 2)
    await rdb.set(f"{root}:model", model_name)
    await rdb.expire(f"{root}:model", 3600 * 2)

    await rdb.rpush(f"aichat:queue", str(context_id))
    await rdb.expire(f"aichat:queue", 3600 * 2)
