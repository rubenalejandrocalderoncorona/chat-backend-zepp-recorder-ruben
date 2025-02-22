import asyncio
import io
import sys
import wave

import aiohttp
from aiohttp_socks import ProxyConnector
from mmk_internals import statistics
from opuslib import Decoder

from ai_chat_handler.exceptions import OpenAiException
from utils import secrets
from utils.log_tools import create_logger
from utils.token_rotation_tools import AskOpenAiRestart, process_openai_status

log = create_logger("openai_voice")


async def _do_openai_recognize(wav_data):
    token = secrets["whisper"]["key"]
    proxy = ProxyConnector.from_url(url=secrets["whisper"]["proxy"])
    try:
        async with aiohttp.ClientSession(connector=proxy) as session:
            headers = {
                "Authorization": f"Bearer {token}",
            }

            body = aiohttp.FormData()
            body.add_field("model", "whisper-1")
            body.add_field("file", wav_data, filename="voice.wav", content_type="audio/x-wav")

            async with session.post("https://api.openai.com/v1/audio/transcriptions",
                                    headers=headers, data=body) as response:
                await process_openai_status(response, log)
                response_status = response.status
                response_data = await response.json()

    except aiohttp.ClientError as e:
        print(f"OpenAI Connection failed: {e}. Timeout 10s...")
        await asyncio.sleep(10)
        raise AskOpenAiRestart
    except OpenAiException as e:
        statistics.reach_goal("ai_chat", "error")
        return False, e.args[0]

    if response_status == 200:
        statistics.reach_goal("ai_chat", "voice_recognize")
        return True, response_data["text"]
    else:
        statistics.reach_goal("ai_chat", "error")
        log.warning(f"Failed request status={response_status}, data={response_data}")
        return False, ""


async def recognize_zepp_opus(opus_data: bytes):
    decoder = Decoder(16000, 1)
    pos = 0
    pcm = b""
    while pos < len(opus_data):
        payload_len = int.from_bytes(opus_data[pos:pos + 4], byteorder="big")
        payload = opus_data[pos + 8:pos + 8 + payload_len]
        pcm += decoder.decode(payload, 1024)
        pos += 8 + payload_len

    # Create wav
    wav_buffer = io.BytesIO()
    with wave.open(wav_buffer, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)

    # Process
    return await _do_openai_recognize(wav_buffer.getvalue())


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        data = f.read()
    r = asyncio.run(recognize_zepp_opus(data))
    print(r)
