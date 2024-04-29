from utils import rdb
from utils.asyncio import rdb as rdb_async


def increase_split(app, action, **kwargs):
    # Global
    redis_key = f"prometheus:app_{app}_{action}_total"
    rdb.incr(redis_key)

    # Tags
    for key in kwargs:
        redis_key = f"prometheus:app_{app}_{action}_per_{key}_count"
        redis_key += "{" + str(key) + "=\"" + str(kwargs[key]) + "\"}"
        rdb.incr(redis_key)


async def increase_split_async(app, action, **kwargs):
    # Global
    redis_key = f"prometheus:app_{app}_{action}_total"
    await rdb_async.incr(redis_key)

    # Tags
    for key in kwargs:
        redis_key = f"prometheus:app_{app}_{action}_per_{key}_count"
        redis_key += "{" + str(key) + "=\"" + str(kwargs[key]) + "\"}"
        await rdb_async.incr(redis_key)


def zepp_uagent2platform(user_agent):
    user_agent = str(user_agent)
    if "okhttp" in user_agent:
        return "Android"
    elif "iOS" in user_agent:
        return "iOS"
    return "Unknown"


def cf_country(headers):
    return "N/A" if "CF-IPCountry" not in headers else headers["CF-IPCountry"]
