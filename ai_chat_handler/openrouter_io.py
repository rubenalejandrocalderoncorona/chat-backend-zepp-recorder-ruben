import asyncio

import aiohttp
from aiohttp_socks import ProxyConnector
from mmk_internals.asyncio import reach_goal
from mmk_internals.utils import create_logger

from ai_chat_handler.exceptions import TokenExpired, AskRestartException, OpenAiException
from utils import rdb

log = create_logger("openrouter_io")

with open('data/list_proxies.txt', 'r') as f:
    proxies = [None if x == 'null' else x for x in f.read().split('\n')]


def get_proxy_connector(tindex: int):
    proxy_addr = proxies[tindex % len(proxies)]
    if proxy_addr == "":
        return None
    return ProxyConnector.from_url(proxy_addr)


async def handle_openrouter_error(message):
    if "free-models-per-day" in message:
        raise TokenExpired(6 * 3600)


async def _process_status(response):
    if response.status == 429:
        await asyncio.sleep(5)
        raise TokenExpired(60)
    elif response.status == 402:
        raise OpenAiException("Request can't be processed: AI model is paid")
    elif response.status == 404:
        raise OpenAiException("This model temporary unavailable")
    elif response.status == 502:
        log.info("OpenRouter ran into 502 error, sleep for a few seconds...")
        await asyncio.sleep(5)
        raise AskRestartException
    elif response.status != 200:
        raise OpenAiException(f"Unknown status code {response.status}, data {await response.json()}")


def with_token(library):
    def decorator(_func):
        async def _inner(*args, **kwargs):
            index = 0
            while True:
                # Check is out of tokens
                if index >= len(library):
                    await asyncio.sleep(5)
                    raise OpenAiException("Not enough resources to process your request. "
                                          "Try again later.")

                # Check is token delayed
                token = library[index]['api']
                if await rdb.exists(f"aichat:rate_limit_reached:{token}"):
                    index += 1
                    continue

                try:
                    return await _func(*args, **kwargs, token=token, tindex=index)
                except TokenExpired as e:
                    await rdb.set(f"aichat:rate_limit_reached:{token}", 1)
                    await rdb.expire(f"aichat:rate_limit_reached:{token}", e.delay)
                    # log.info(f"Expire {index} openrouter token for {e.delay}")
                    index += 1
                except AskRestartException:
                    continue

        _inner.__name__ = _func.__name__
        return _inner
    return decorator


async def do_openrouter_stream(url, body, token, tindex):
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Connection": "keep-alive"
    }

    try:
        async with aiohttp.ClientSession(connector=get_proxy_connector(tindex)) as session:
            async with session.post(f"https://openrouter.ai/api{url}", headers=headers, json=body) as response:
                await _process_status(response)
                async for line in response.content:
                    yield line
    except (aiohttp.ClientError, ConnectionResetError) as e:
        log.info(f"OpenRouter Connection failed error={e}. Retry in 5s...")
        await reach_goal("ai_chat", "error")
        await asyncio.sleep(5)
        raise AskRestartException
