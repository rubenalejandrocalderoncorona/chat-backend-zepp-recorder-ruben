import os

import aiohttp
from redis.asyncio import Redis

_redis_host = os.environ.get("REDIS_HOST", "127.0.0.1")
_redis_db_index = int(os.environ.get("REDIS_DB_INDEX", "3"))

rdb = Redis(host=_redis_host,
            db=_redis_db_index,
            port=6379,
            decode_responses=True)


async def send_notify(title: str = "", body: str = "", click_url: str = "", urls: dict[str, str] = None,
                      tags: list[str] = None):
    """
    Send notification to ntfy.sh compatible server

    :param title: Notification title
    :param body: Notification body
    :param click_url: On-click URL
    :param urls: additional button urls
    :param tags: Tags

    :return: Literally nothing
    """
    if tags is None:
        tags = []
    if urls is None:
        urls = {}

    actions = []
    for name, url in urls.items():
        actions.append({"action": "view", "label": name, "url": url})

    try:
        async with aiohttp.ClientSession() as session:
            notification_data = {
                "topic": "root",
                "message": body,
                "title": title,
                "click": click_url,
                "tags": tags,
                "actions": actions
            }
            async with session.post("http://ntfy.vpn", json=notification_data):
                pass
    except aiohttp.exceptions.ClientException:
        pass
