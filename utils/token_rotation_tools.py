import asyncio
import time

from aiohttp_socks import ProxyConnector

from ai_chat_handler.exceptions import OpenAiException
from utils import secrets, rdb
from utils.asyncio import send_notify


def _get_api_token(index):
    if index >= len(secrets["openai_accounts"]):
        return ""
    return secrets["openai_accounts"][index]['api']


def _get_proxy(index):
    proxies = secrets["proxies"]
    p_index = index % len(proxies)
    return ProxyConnector.from_url(proxies[p_index])


class AskNextOpenAiToken(ValueError):
    pass


class AskOpenAiRestart(ValueError):
    pass


def generator_with_openai_token(_func):
    # noinspection DuplicatedCode
    async def _inner(*args, **kwargs):
        index = 0
        while True:
            token = _get_api_token(index)
            if token == "" and index > 0:
                await asyncio.sleep(2)
                index = 0
                continue
            elif token == "":
                raise Exception("No usable keys found")
            elif rdb.exists(f"zapps:gpt:rate_limit_reached:{token}"):
                index += 1
                continue

            try:
                async for y in _func(*args, **kwargs, token=token, proxy=_get_proxy(index)):
                    yield y
            except AskNextOpenAiToken:
                index += 1
            except AskOpenAiRestart:
                continue

    _inner.__name__ = _func.__name__
    return _inner


def with_openai_token(_func):
    # noinspection DuplicatedCode
    async def _inner(*args, **kwargs):
        index = 0
        while True:
            token = _get_api_token(index)
            if token == "" and index > 0:
                await asyncio.sleep(2)
                index = 0
                continue
            elif token == "":
                raise Exception("No usable keys found")
            elif rdb.exists(f"zapps:gpt:rate_limit_reached:{token}"):
                index += 1
                continue

            try:
                return await _func(*args, **kwargs, token=token, proxy=_get_proxy(index))
            except AskNextOpenAiToken:
                index += 1
            except AskOpenAiRestart:
                continue

    _inner.__name__ = _func.__name__
    return _inner


async def process_openai_status(response, token, log):
    if response.status == 429:
        await process_429_error(token, await response.json())
        raise AskOpenAiRestart
    elif response.status == 502:
        log.info("OpenAI ran into 502 error, sleep for a few seconds...")
        await asyncio.sleep(5)
        raise AskOpenAiRestart
    elif response.status != 200:
        raise OpenAiException(f"Unknown status code {response.status}, data {await response.json()}")


async def process_429_error(token, error_body):
    """
    Will check err code and perform all required timeout manipulations

    :param error_body: Error data body
    """

    if 'error' in error_body and error_body['error']['type'] in ["insufficient_quota", "account_deactivated"]:
        await send_notify(title=f"Ai Chat: one of keys was expired",
                          body=f"{token[0:8]}...",
                          tags=["warning"])
        rdb.set(f"zapps:gpt:rate_limit_reached:{token}", 1)
        rdb.expire(f"zapps:gpt:rate_limit_reached:{token}", 24 * 3600)
    elif "error" in error_body and error_body["error"]["code"] == "rate_limit_exceeded":
        rdb.set(f"zapps:gpt:rate_limit_reached:{token}", 1)
        rdb.expire(f"zapps:gpt:rate_limit_reached:{token}", 30)
        await asyncio.sleep(1)
        raise AskNextOpenAiToken()
    else:
        raise OpenAiException("Unknown 429 error reason")
