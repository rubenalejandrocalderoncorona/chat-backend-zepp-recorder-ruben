import json
import os
import shutil

import redis
import requests
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

_secrets_path = os.environ.get("SECRETS_PATH", "data/secrets.json")
_redis_host = os.environ.get("REDIS_HOST", "127.0.0.1")

if not os.path.isfile(_secrets_path):
    shutil.copy("secrets_example.json", _secrets_path)

with open(_secrets_path, "r") as f:
    secrets = json.loads(f.read())


rdb = redis.Redis(host=_redis_host,
                  port=6379,
                  decode_responses=True)

limiter = Limiter(get_remote_address,
                  storage_uri=f"redis://{_redis_host}:6379",
                  key_prefix="zapps:limit")


def send_notify(channel: str, data: str, title: str = "", tags: list[str] = None):
    if tags is None:
        tags = []

    try:
        requests.post(f"http://ntfy.vpn/{channel}",
                      data=data.encode("utf8"),
                      headers={
                          "Title": title,
                          "Tags": ",".join(tags),
                          "Markdown": "yes"
                      })
    except requests.RequestException:
        pass

