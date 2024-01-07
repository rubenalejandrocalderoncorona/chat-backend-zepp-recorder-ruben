import logging
import time
from logging.handlers import RotatingFileHandler

import requests

from utils import secrets, rdb, send_notify2

_log = logging.getLogger("gpt_network_log")
_log.setLevel(logging.DEBUG)
_log.addHandler(RotatingFileHandler("data/gpt_network.log",
                                    maxBytes=1048576,
                                    backupCount=10))


# _log.disabled = True


def _get_api_token(index=0):
    if index >= len(secrets["openai_accounts"]):
        return ""
    return secrets["openai_accounts"][index]['api']


def get_proxies(index):
    proxies = secrets["proxies"]
    p_index = index % len(proxies)
    return {"http": proxies[p_index], "https": proxies[p_index]}


def openai_stream_post(url, body=None):
    index = 0
    while True:
        token = _get_api_token(index)
        if token == "" and index > 0:
            time.sleep(2)
            index = 0
            continue
        elif token == "":
            raise Exception("No usable keys found")
        elif rdb.exists(f"zapps:gpt:rate_limit_reached:{token}"):
            index += 1
            continue
        session = requests.session()

        try:
            responds = session.post(f"https://api.openai.com/{url}",
                                    headers={
                                        "Authorization": f"Bearer {token}",
                                        "Content-Type": "application/json",
                                        "Connection": "keep-alive"
                                    },
                                    proxies=get_proxies(index),
                                    json=body,
                                    stream=True)
        except Exception as e:
            _log.info(f"OpenAI Connection failed: {e}. Timeout 10s...")
            time.sleep(10)
            continue

        if responds.status_code == 429:
            error_body = responds.json()
            if 'error' in error_body and error_body['error']['type'] in ["insufficient_quota", "account_deactivated"]:
                send_notify2(title=f"Ai Chat: one of keys was expired",
                             body=f"{token[0:8]}...",
                             tags=["warning"])
                rdb.set(f"zapps:gpt:rate_limit_reached:{token}", 1)
                rdb.expire(f"zapps:gpt:rate_limit_reached:{token}", 24 * 3600)
                continue
            elif "error" in error_body and error_body["error"]["code"] == "rate_limit_exceeded":
                rdb.set(f"zapps:gpt:rate_limit_reached:{token}", 1)
                rdb.expire(f"zapps:gpt:rate_limit_reached:{token}", 30)
                index += 1
                time.sleep(1)
                continue
        elif responds.status_code == 502:
            _log.info("OpenAI get 502 error, sleep for a few seconds...")
            time.sleep(5)
            continue
        return responds
