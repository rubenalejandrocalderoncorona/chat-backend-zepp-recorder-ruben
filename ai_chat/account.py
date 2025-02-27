import json
import os
from datetime import date

from redis import Redis

_redis_host = os.environ.get("REDIS_HOST", "127.0.0.1")
_redis_db_index = int(os.environ.get("REDIS_DB_INDEX", "3"))

rdb = Redis(host=_redis_host,
            db=_redis_db_index,
            port=6379,
            decode_responses=True)

DEFAULT_LIMITS = {
    "total": 50,
    "text": 50,
    "voice": 10,
}


class DeviceAccount:
    # TODO: Migrate to PostgresSQL
    def __init__(self, uuid: str):
        self.uuid = uuid
        self.daily_limits = DEFAULT_LIMITS
        self.data = {}  # type: dict[str, any]
        try:
            self.data = json.loads(rdb.get(f"aichat:account:{uuid}"))
        except (json.JSONDecodeError, TypeError):
            pass

        # Reset day if required
        today = str(date.today())
        if self.data.get("today_date") != today:
            self.data["today"] = {}
            self.data["today_date"] = today
            self._save()

    def can_send_message(self, msg_type: str):
        total_used = self.data["today"].get("total") or 0
        type_used = self.data["today"].get(msg_type) or 0
        return total_used < self.daily_limits["total"] and type_used < self.daily_limits[msg_type]

    def increase_message_send(self, msg_type: str):
        self.data["today"] = {
            **(self.data["today"]),
            "total": (self.data["today"].get("total") or 0) + 1,
            msg_type: (self.data["today"].get(msg_type) or 0) + 1,
        }
        self.data["total"] = (self.data.get("total") or 0) + 1
        self._save()
        return self.data["total"]

    def _save(self):
        rdb.set(f"aichat:account:{self.uuid}", json.dumps(self.data))
