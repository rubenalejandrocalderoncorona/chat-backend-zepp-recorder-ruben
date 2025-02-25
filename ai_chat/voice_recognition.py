import os

import aiohttp
from mmk_internals.log_tools import create_logger

from utils.time_based_auth import get_tba_token

zepp_voice_endpoint = os.environ.get("ZEPP_VOICE_ENDPOINT", "http://zepp_voice")
log = create_logger("zepp_voice_client")

if os.environ.get("ZEPP_VOICE_ENDPOINT") is None:
    print("[==] ZEPP_VOICE_ENDPOINT is not set, fallback to http://zepp_voice")


async def zepp_recognize_voice(opus_data: bytes):
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{zepp_voice_endpoint}/api/v1/recognize",
                headers={
                    "Content-Type": "audio/ogg",
                    "Authorization": f"Token {get_tba_token()}",
                },
                data=opus_data
            ) as r:
                if r.status == 200:
                    return True, (await r.json())['text']
                else:
                    return False, (await r.json())['detail']
    except Exception:
        log.exception("Unknown client error")
        return False, "Unknown error"
