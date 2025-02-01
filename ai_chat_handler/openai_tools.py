import asyncio

import aiohttp
from mmk_internals import statistics

from utils import secrets
from utils.log_tools import create_logger
from utils.token_rotation_tools import AskOpenAiRestart, process_openai_status

log = create_logger("openai_connection")


# @generator_with_openai_token
async def do_openrouter_stream(url, body):
    token = secrets["openrouter"]["key"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Connection": "keep-alive"
    }

    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(f"https://openrouter.ai/api{url}", headers=headers, json=body) as response:
                await process_openai_status(response, log)

                # Per-line read
                async for line in response.content:
                    yield line

    except (aiohttp.ClientError, ConnectionResetError) as e:
        log.info(f"OpenRouter Connection failed error={e}. Retry in 5s...")
        statistics.reach_goal("ai_chat", "error")
        await asyncio.sleep(5)
        raise AskOpenAiRestart
