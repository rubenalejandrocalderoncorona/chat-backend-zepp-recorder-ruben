import os

from aiohttp_socks import ProxyConnector

proxy_addr = os.environ.get("SOCKS5_PROXY", "")
cache = None


def get_proxy_connector():
    global cache
    if proxy_addr is None:
        return None
    if cache is None:
        cache = ProxyConnector.from_url(proxy_addr)
    return cache
