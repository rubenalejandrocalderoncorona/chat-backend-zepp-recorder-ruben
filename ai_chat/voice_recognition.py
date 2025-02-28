import os

import aiohttp
from fastapi import HTTPException
from aiohttp.client_exceptions import ClientError
from mmk_internals.log_tools import create_logger
from mmk_internals.time_based_auth import tba_crc32_token

from utils import secrets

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
                    "Authorization": f"Token {tba_crc32_token(secrets['app_secret'])}",
                },
                data=opus_data
            ) as r:
                if r.status == 200:
                    return (await r.json())['text']
                raise HTTPException(status_code=401, detail=(await r.json())['detail'])
    except ClientError:
        log.exception("Unknown voice client error")
        raise HTTPException(status_code=401, detail="Unknown voice recognition error")
