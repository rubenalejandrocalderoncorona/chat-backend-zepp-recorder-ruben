import asyncio
import os
import sys
import tempfile
import wave
from pathlib import Path

from mmk_internals.log_tools import create_logger
from opuslib import Decoder, OpusError
from pywhispercpp.model import Model

Path("./data/pywhispercpp").mkdir(exist_ok=True, parents=True)

log = create_logger("openai_voice")
model = Model(os.environ.get("WHISPER_MODEL", "small"))


async def recognize_zepp_opus(opus_data: bytes):
    try:
        decoder = Decoder(16000, 1)
        pos = 0
        pcm = b""
        while pos < len(opus_data):
            payload_len = int.from_bytes(opus_data[pos:pos + 4], byteorder="big")
            payload = opus_data[pos + 8:pos + 8 + payload_len]
            pcm += decoder.decode(payload, 1024)
            pos += 8 + payload_len
    except OpusError:
        return False, "Can't decode audio data, try again"

    # Create wav
    with tempfile.NamedTemporaryFile(suffix='.wav') as tmp:
        with wave.open(tmp.name, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm)

        # Process
        segments = await asyncio.get_event_loop().run_in_executor(
            None,
            model.transcribe,
            tmp.name
        )
        text = ''.join([s.text for s in segments])

        return True, text


if __name__ == "__main__":
    with open(sys.argv[1], "rb") as f:
        data = f.read()
    r = asyncio.run(recognize_zepp_opus(data))
    print(r)
