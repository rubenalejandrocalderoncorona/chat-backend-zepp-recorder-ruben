import asyncio
import logging
import time
from logging.handlers import RotatingFileHandler

import aiohttp
from aiohttp_socks import ProxyConnector

from ai_chat_handler_async.exceptions import OpenAiException
from utils import secrets
from utils.asyncio import rdb, send_notify

_log = logging.getLogger("gpt_network_log")
_log.setLevel(logging.DEBUG)
_log.addHandler(RotatingFileHandler("data/gpt_network.log",
                                    maxBytes=1048576,
                                    backupCount=10))


def _get_api_token(index):
    if index >= len(secrets["openai_accounts"]):
        return ""
    return secrets["openai_accounts"][index]['api']


def _get_proxy(index):
    proxies = secrets["proxies"]
    p_index = index % len(proxies)
    return ProxyConnector.from_url(proxies[p_index])


async def _process_429_error(index, error_body):
    """
    Will check err code and perform all required timeout manipulations

    :param index: Current token array index
    :param error_body: Error data body
    :return: New token array index
    """
    token = _get_api_token(index)

    if 'error' in error_body and error_body['error']['type'] in ["insufficient_quota", "account_deactivated"]:
        await send_notify(title=f"Ai Chat: one of keys was expired",
                          body=f"{token[0:8]}...",
                          tags=["warning"])
        await rdb.set(f"zapps:gpt:rate_limit_reached:{token}", 1)
        await rdb.expire(f"zapps:gpt:rate_limit_reached:{token}", 24 * 3600)
    elif "error" in error_body and error_body["error"]["code"] == "rate_limit_exceeded":
        await rdb.set(f"zapps:gpt:rate_limit_reached:{token}", 1)
        await rdb.expire(f"zapps:gpt:rate_limit_reached:{token}", 30)
        index += 1
        await asyncio.sleep(1)
    else:
        raise OpenAiException("Unknown 429 error reason")

    return index


async def do_openai_stream(url, body):
    """
    Send request to OpenAI with one of available API keys and get response lines

    :param url: Request path
    :param body: Request JSON body
    :return: Generator of strings
    """
    index = 0
    while True:
        token = _get_api_token(index)
        if token == "" and index > 0:
            time.sleep(2)
            index = 0
            continue
        elif token == "":
            raise Exception("No usable keys found")
        elif await rdb.exists(f"zapps:gpt:rate_limit_reached:{token}"):
            index += 1
            continue

        headers = {
             "Authorization": f"Bearer {token}",
             "Content-Type": "application/json",
             "Connection": "keep-alive"
        }

        try:
            async with aiohttp.ClientSession(connector=_get_proxy(index)) as session:
                async with session.post(f"https://api.openai.com/{url}", headers=headers, json=body) as response:

                    # Status code processing
                    if response.status == 429:
                        index = await _process_429_error(index, await response.json())
                        continue
                    elif response.status == 502:
                        _log.info("OpenAI ran into 502 error, sleep for a few seconds...")
                        await asyncio.sleep(5)
                        continue
                    elif response.status != 200:
                        raise OpenAiException(f"Unknown status code {response.status}")

                    # Per-line read
                    async for line in response.content:
                        yield line

        except aiohttp.ClientError as e:
            _log.info(f"OpenAI Connection failed: {e}. Timeout 10s...")
            await asyncio.sleep(10)
            continue
