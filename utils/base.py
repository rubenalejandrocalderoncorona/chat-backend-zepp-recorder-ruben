import json
import os
import shutil

from redis.asyncio import Redis

_redis_host = os.environ.get("REDIS_HOST", "127.0.0.1")
_redis_db_index = int(os.environ.get("REDIS_DB_INDEX", "3"))
_secrets_path = os.environ.get("SECRETS_PATH", "data/secrets.json")

rdb = Redis(host=_redis_host,
            db=_redis_db_index,
            port=6379,
            encoding="utf-8",
            decode_responses=True)

if not os.path.isfile(_secrets_path):
    shutil.copy("secrets_example.json", _secrets_path)

with open(_secrets_path, "r") as f:
    secrets = json.loads(f.read())
