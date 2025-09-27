import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

import aiohttp
from fastapi import FastAPI, HTTPException, Header, Depends, Request
from fastapi.exceptions import RequestValidationError
from fastapi_cache import FastAPICache
from fastapi_cache.backends.inmemory import InMemoryBackend
from fastapi_cache.decorator import cache
from fastapi_limiter import FastAPILimiter
from fastapi_limiter.depends import RateLimiter
from mmk_internals.fastapi import get_fastapi_args
from mmk_internals.utils import create_logger, get_env
from mmk_internals.utils import zepp_detect_os
from prometheus_client import make_asgi_app
from starlette.responses import JSONResponse, HTMLResponse

from ai_chat.account import DeviceAccount
from ai_chat.constants import QUEUE_FAILURE_SIZE
from ai_chat.metrics import c_new_users, c_app_launch, c_voice_recognized, c_rq_accepted
from ai_chat.server_config import CLIENT_NEWS, CLIENT_CONFIG, VOICE_INPUT_COMPATIBILITY
from ai_chat.tools import is_overloaded, write_new_user_message, get_server_message
from ai_chat.voice_recognition import zepp_recognize_voice, zepp_voice_endpoint
from ai_chat_handler import main as handler_process
from utils import rdb
from utils import secrets
from utils.time_based_auth import verify_token

private_prefix = get_env("PRIVATE_PREFIX", "", "Define to find /metrics")
allowed_models = list(secrets["openrouter"]["models"].keys())
available_models = [
    {"code": code, "label": label} for code, label in dict(secrets["openrouter"]["models"]).items()
]


@asynccontextmanager
async def lifespan(_: FastAPI):
    handler_task = asyncio.create_task(handler_process())
    await FastAPILimiter.init(rdb)
    FastAPICache.init(InMemoryBackend())
    yield
    handler_task.cancel()


app = FastAPI(lifespan=lifespan, **get_fastapi_args())
log = create_logger("api")

app.mount(f"{private_prefix}/metrics", make_asgi_app())

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc):
    return JSONResponse(
        content={
            "result": False,
            "error": exc.detail,
        },
        status_code=exc.status_code
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request, exc):
    return JSONResponse(
        content={
            "result": False,
            "error": str(exc),
        },
        status_code=400
    )


@app.get("/", response_class=HTMLResponse)
def index_page():
    with open("ai_chat/home.html", "r") as f:
        return f.read()


@app.api_route(
    "/health",
    summary="Check server health",
    methods = ["GET", "HEAD"],
)
@cache(expire=60)
async def health_check():
    if await rdb.llen("aichat:queue") > QUEUE_FAILURE_SIZE:
        raise HTTPException(status_code=500, detail="Server overloaded")

    async with aiohttp.ClientSession() as session:
        try:
            async with session.get(f"{zepp_voice_endpoint}/health") as rq:
                assert rq.status == 200
        except (AssertionError, aiohttp.ClientError):
            raise HTTPException(status_code=500, detail="Voice provider isn't healthy")

    return {"result": True}


@app.get(
    "/api/v2/init",
     dependencies=[
        Depends(RateLimiter(times=1, seconds=5)),
        Depends(verify_token),
    ],
    summary="Application init request",
    tags=["metadata"]
)
async def api_init(
        device: Annotated[str, Header()],
        x_ai_model: Annotated[str, Header()] = '',
):
    device_name, device_id = device.split(";", 2)
    result = {
        "result": True,
        "news": CLIENT_NEWS,
        "config": {
            "needChangeModel": x_ai_model not in allowed_models,
            **CLIENT_CONFIG
        }
    }

    if device_id == "0":
        # Generate new UUID
        c_new_users.inc()
        result["config"]["device_id"] = str(uuid.uuid4())

    c_app_launch.inc()
    return result


@app.get(
    "/api/v2/allowed_models",
    dependencies=[
        Depends(RateLimiter(times=1, seconds=5)),
        Depends(verify_token),
    ],
    summary="Application allowed models list",
    tags=["metadata"]
)
async def list_allowed_models():
    return {
        "result": True,
        "models": available_models
    }


@app.get(
    "/api/v2/my_limits",
    dependencies=[
        Depends(RateLimiter(times=1, seconds=1)),
        Depends(verify_token),
    ],
    summary="Limits status",
    tags=["account"]
)
async def get_account_limits(device: Annotated[str, Header()]):
    device_name, device_id = device.split(";", 2)
    account = DeviceAccount(device_id)

    return {
        "result": True,
        "usage": account.data["today"],
        "limits": account.daily_limits,
    }


@app.get(
    "/api/v2/voice/prepare",
    dependencies=[
        Depends(RateLimiter(times=1, seconds=1)),
        Depends(verify_token),
    ],
    summary="Application voice recognition init request",
    tags=["metadata"]
)
async def check_voice_recognition_available(
        device: Annotated[str, Header()],
        device_firmware: Annotated[str, Header()] = '0',
):
    device_name, device_id = device.split(";", 2)
    device_firmware = float(device_firmware.rsplit(".", 2)[0])
    account = DeviceAccount(device_id)

    if ("voice" in account.data["today"]
            and account.data["today"]["voice"] >= account.daily_limits["voice"]):
        raise HTTPException(status_code=401, detail="Daily usage limit reached")

    if (device_name in VOICE_INPUT_COMPATIBILITY
            and device_firmware < VOICE_INPUT_COMPATIBILITY[device_name]):
        raise HTTPException(status_code=401, detail="Update device firmware to use this feature")

    return {"result": True}


@app.get(
    "/api/v2/chat/{context_id}/last",
    summary = "Get last chat message or message part",
    tags = ["chat"]
)
async def get_last_dialog_message(context_id: str):
    root = f"aichat:{context_id}"
    if not await rdb.exists(root):
        raise HTTPException(status_code=404, detail="Chat closed due to timeout")

    if await rdb.get(f"{root}:lock") is None:
        ret = json.loads(await rdb.lindex(root, -1))
        return ret

    ret = await rdb.blpop(f"{root}:partial", 0)
    return json.loads(ret[1])


@app.post(
    "/api/v2/chat",
    dependencies=[
        Depends(RateLimiter(times=1, seconds=15)),
        Depends(verify_token),
    ],
    summary="Send message to AI model",
    tags=["chat"]
)
async def send_message(
        request: Request,
        device: Annotated[str, Header()],
        user_agent: Annotated[str, Header()],
        content_type: Annotated[str, Header()],
        context_id: Annotated[str, Header()],
        x_ai_model: Annotated[str, Header()] = allowed_models[0],
):
    # Ignore requests if server is overloaded
    if await is_overloaded():
        raise HTTPException(status_code=400,
                            detail="Server is overloaded, try again after ~10 minutes")

    # Get main parameters
    device_name, device_id = device.split(";", 2)

    # Change ContextID, if required
    if context_id == "0":
        context_id = uuid.uuid4()

    # Is model allowed
    if x_ai_model not in allowed_models:
        raise HTTPException(status_code=400, detail="Please, choose another AI model in settings")

    # Is chat locked?
    root = f"aichat:{context_id}"
    if await rdb.get(f"{root}:lock") == "true":
        raise HTTPException(status_code=400, detail="Already processing")

    # Parse message
    payload = await request.body()
    if "text/plain" in content_type:
        message = payload.decode("utf-8")
        message_type = "text"
    elif "audio/ogg" in content_type:
        message = await zepp_recognize_voice(payload)
        message_type = "voice"
        c_voice_recognized.labels("device_name", device_name).inc()
    else:
        raise HTTPException(status_code=400, detail="Unknown payload type")

    # Account rate limits
    account = DeviceAccount(device_id)
    if not account.can_send_message(message_type):
        return {"result": False, "error": "Rate limit reached, return later"}, 401

    # Process
    await write_new_user_message(context_id, message, x_ai_model)
    account_usage = account.increase_message_send(message_type)
    c_rq_accepted.labels(
        device_name=device_name,
        platform=zepp_detect_os(user_agent)
    ).inc()

    return {
        "result": True,
        "message": message,
        "context_id": context_id,
        "server_message": await get_server_message(account_usage)
    }
