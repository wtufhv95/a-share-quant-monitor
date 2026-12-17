from __future__ import annotations

import random
import time
from typing import Any

import requests

from app.config import clear_system_proxies_if_needed, settings

USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def build_browser_headers(referer: str | None = None, extra: dict[str, str] | None = None) -> dict[str, str]:
    """Build realistic browser headers to mitigate overseas datacenter IP blocking."""
    headers = {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
    }
    if referer:
        headers["Referer"] = referer
    if extra:
        headers.update(extra)
    return headers


def create_clean_session() -> requests.Session:
    """Create a requests.Session that ignores residual OS proxy variables unless CUSTOM_PROXY is set."""
    custom_proxy = clear_system_proxies_if_needed()
    session = requests.Session()
    session.trust_env = False
    if custom_proxy:
        session.proxies = {"http": custom_proxy, "https": custom_proxy}
    return session


def request_with_retry(
    method: str,
    url: str,
    *,
    params: dict[str, Any] | None = None,
    data: Any = None,
    json: Any = None,
    headers: dict[str, str] | None = None,
    timeout: int | None = None,
    max_retries: int | None = None,
    retry_on_statuses: set[int] | None = RETRYABLE_STATUS_CODES,
) -> requests.Response:
    """Execute HTTP request with proxy isolation, explicit timeout, and exponential backoff."""
    req_timeout = timeout or settings.http_timeout_sec
    retries = max_retries if max_retries is not None else settings.http_max_retries
    last_exc: Exception | None = None

    with create_clean_session() as session:
        for attempt in range(retries):
            try:
                resp = session.request(
                    method=method.upper(),
                    url=url,
                    params=params,
                    data=data,
                    json=json,
                    headers=headers,
                    timeout=req_timeout,
                )
                if retry_on_statuses and resp.status_code in retry_on_statuses and attempt < retries - 1:
                    time.sleep((0.5 * (2**attempt)) + random.uniform(0.05, 0.25))
                    continue
                return resp
            except requests.RequestException as exc:
                last_exc = exc
                if attempt < retries - 1:
                    time.sleep((0.5 * (2**attempt)) + random.uniform(0.05, 0.25))
                    continue
                raise

    if last_exc:
        raise last_exc
    raise RuntimeError(f"Unexpected HTTP failure for {url}")
