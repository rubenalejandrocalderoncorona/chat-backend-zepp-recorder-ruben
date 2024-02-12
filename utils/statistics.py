from utils import rdb
from utils.asyncio import rdb as rdb_async


async def increase_async(app, action, **kwargs):
    redis_key = "mmk_statistics{"
    for key in kwargs:
        redis_key += str(key) + "=\"" + str(kwargs[key]) + "\","
    redis_key += f"app=\"{app}\",action=\"{action}\"" + "}"
    await rdb_async.incr(redis_key)


def increase(app, action, **kwargs):
    redis_key = "mmk_statistics{"
    for key in kwargs:
        redis_key += str(key) + "=\"" + str(kwargs[key]) + "\","
    redis_key += f"app=\"{app}\",action=\"{action}\"" + "}"
    rdb.incr(redis_key)


def zepp_uagent2platform(user_agent):
    user_agent = str(user_agent)
    if "okhttp" in user_agent:
        return "Android"
    elif "iOS" in user_agent:
        return "iOS"
    return "Unknown"


def cf_country(headers):
    return "N/A" if "CF-IPCountry" not in headers else headers["CF-IPCountry"]
