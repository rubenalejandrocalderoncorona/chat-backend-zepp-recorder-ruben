from typing import Annotated

from fastapi import Request, HTTPException, Header
from mmk_internals.time_based_auth import tba_crc32_token

from utils.base import secrets

if len(secrets["app_secret"]) == 0:
    print('[==] Auth disabled, please define app_secret', flush=True)


def verify_token(authorization: Annotated[str | None, Header()] = None):
    if len(secrets["app_secret"]) == 0:
        return
    if authorization is None or "Token" not in authorization:
        raise HTTPException(status_code=401, detail="Please, update application")

    try:
        token = int(authorization.split(" ")[1])
        assert token == tba_crc32_token(secrets["app_secret"])
    except (ValueError, AssertionError):
        raise HTTPException(
            status_code=401,
            detail="Validation failed, check that date-time is valid"
        )
