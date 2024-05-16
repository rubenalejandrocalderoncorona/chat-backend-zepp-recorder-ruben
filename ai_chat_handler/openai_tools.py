import asyncio

import aiohttp
from python_socks import ProxyConnectionError, ProxyError

from utils import statistics
from utils.log_tools import create_logger
from utils.token_rotation_tools import AskOpenAiRestart, generator_with_openai_token, process_openai_status

log = create_logger("openai_connection")


@generator_with_openai_token
async def do_openai_stream(url, body, token, proxy):
    """
    Send request to OpenAI with one of available API keys and get response lines

    :param url: Request path
    :param body: Request JSON bod

    :param token: Provided by wrapper, do not add
    :param proxy: Provided by wrapper, do not add

    :return: Generator of strings
    """
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Connection": "keep-alive"
    }

    try:
        async with aiohttp.ClientSession(connector=proxy) as session:
            async with session.post(f"https://api.openai.com/{url}", headers=headers, json=body) as response:
                await process_openai_status(response, token, log)

                # Per-line read
                async for line in response.content:
                    yield line

    except (ProxyConnectionError, ProxyError):
        log.info(f"Proxy connection failed, proxy={proxy}. Retry in 5s...")
        statistics.increase_split("ai_chat", "error")
        await asyncio.sleep(5)
        raise AskOpenAiRestart
    except (aiohttp.ClientError, ConnectionResetError) as e:
        log.info(f"OpenAI Connection failed error={e}. Retry in 5s...")
        statistics.increase_split("ai_chat", "error")
        await asyncio.sleep(5)
        raise AskOpenAiRestart
