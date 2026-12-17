from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import threading
import time
from datetime import datetime, time as dt_time

from app.services.http_client import build_browser_headers, request_with_retry
from app.time_utils import now_bj

_kline_lock = threading.Lock()
_kline_cache: dict[tuple[str, str], tuple[float, int, list[tuple[str, float]], str]] = {}
_KLINE_CACHE_TTL_SEC = 20.0


def clear_kline_cache() -> None:
    """Clear short-lived K-line bar cache (used by tests)."""
    with _kline_lock:
        _kline_cache.clear()


def get_last_kline_bar_date(symbol: str, timeframe: str = "1d") -> str | None:
    """Return latest bar date (YYYY-MM-DD) from cached K-line bars if available."""
    with _kline_lock:
        cached = _kline_cache.get((symbol, timeframe))
        if not cached:
            return None
        bars = cached[2]
        if not bars:
            return None
        ts = bars[-1][0]
        if len(ts) >= 8 and ts[:8].isdigit():
            return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        return None

# A-share 15m bar close timestamps (HHMM)
_15M_SLOTS = (
    (dt_time(9, 45), "0945"),
    (dt_time(10, 0), "1000"),
    (dt_time(10, 15), "1015"),
    (dt_time(10, 30), "1030"),
    (dt_time(10, 45), "1045"),
    (dt_time(11, 0), "1100"),
    (dt_time(11, 15), "1115"),
    (dt_time(11, 30), "1130"),
    (dt_time(13, 15), "1315"),
    (dt_time(13, 30), "1330"),
    (dt_time(13, 45), "1345"),
    (dt_time(14, 0), "1400"),
    (dt_time(14, 15), "1415"),
    (dt_time(14, 30), "1430"),
    (dt_time(14, 45), "1445"),
    (dt_time(15, 0), "1500"),
)

# A-share 60m bar close timestamps (HHMM)
_60M_SLOTS = (
    (dt_time(10, 30), "1030"),
    (dt_time(11, 30), "1130"),
    (dt_time(14, 0), "1400"),
    (dt_time(15, 0), "1500"),
)


def current_bar_key(timeframe: str, dt: datetime | None = None) -> str | None:
    """Compute the normalized timestamp key of the active intraday K-line bar.

    Returns None when outside active trading day/window (weekends or pre-09:25).
    """
    current = dt or now_bj()
    if current.weekday() >= 5:
        return None
    t = current.time()
    date_prefix = current.strftime("%Y%m%d")

    if timeframe == "1d":
        if t < dt_time(9, 25):
            return None
        return date_prefix

    if t < dt_time(9, 30):
        return None
    if dt_time(11, 30) < t < dt_time(13, 0):
        return f"{date_prefix}1130"
    if t >= dt_time(15, 0):
        return f"{date_prefix}1500"

    slots = _15M_SLOTS if timeframe == "15m" else _60M_SLOTS
    for cutoff, label in slots:
        if t <= cutoff:
            return f"{date_prefix}{label}"
    return f"{date_prefix}1500"


def merge_realtime_price_into_bars(
    bars: list[tuple[str, float]],
    timeframe: str,
    live_price: float | None,
    dt: datetime | None = None,
) -> list[float]:
    """Align latest real-time price with historical K-line bars without duplicating the current bar."""
    closes = [close for _, close in bars]
    if not closes or live_price is None or live_price <= 0:
        return closes

    target_key = current_bar_key(timeframe, dt)
    if target_key is None:
        return closes

    last_key = bars[-1][0]
    if last_key == target_key:
        closes[-1] = float(live_price)
    elif last_key < target_key:
        closes.append(float(live_price))
    return closes


def _normalize_bar_ts(raw_ts: str, timeframe: str) -> str:
    digits = "".join(ch for ch in raw_ts if ch.isdigit())
    if timeframe == "1d":
        return digits[:8]
    return digits[:12]


def _fetch_tencent_klines(symbol: str, timeframe: str, count: int = 150) -> list[tuple[str, float]]:
    if timeframe == "1d":
        data: dict = {}
        last_exc: Exception | None = None
        for host in ("ifzq.gtimg.cn", "web.ifzq.gtimg.cn"):
            url = f"https://{host}/appstock/app/fqkline/get?param={symbol},day,,,{count},qfq"
            try:
                resp = request_with_retry(
                    "GET",
                    url,
                    headers=build_browser_headers("https://gu.qq.com/"),
                    max_retries=2,
                )
                resp.raise_for_status()
                data = resp.json().get("data", {}).get(symbol, {})
                if data:
                    break
            except Exception as exc:
                last_exc = exc
        if not data and last_exc is not None:
            raise last_exc
        raw_rows = data.get("qfqday") or data.get("day") or []
    else:
        tf_param = "m60" if timeframe == "60m" else "m15"
        url = f"https://ifzq.gtimg.cn/appstock/app/kline/mkline?param={symbol},{tf_param},,{count}"
        resp = request_with_retry("GET", url, headers=build_browser_headers("https://gu.qq.com/"))
        resp.raise_for_status()
        data = resp.json().get("data", {}).get(symbol, {})
        raw_rows = data.get(tf_param) or []

    bars: list[tuple[str, float]] = []
    for row in raw_rows:
        if not isinstance(row, list) or len(row) < 3:
            continue
        ts = _normalize_bar_ts(str(row[0]), timeframe)
        try:
            close_val = float(row[2])
        except (TypeError, ValueError):
            continue
        if ts and close_val > 0:
            bars.append((ts, close_val))
    return bars


def _fetch_eastmoney_klines(symbol: str, timeframe: str, count: int = 150) -> list[tuple[str, float]]:
    market_num = "1" if symbol.startswith("sh") else "0"
    code = symbol[2:]
    klt = {"1d": "101", "60m": "60", "15m": "15"}[timeframe]
    url = "https://push2his.eastmoney.com/api/qt/stock/kline/get"
    params = {
        "secid": f"{market_num}.{code}",
        "fields1": "f1,f2,f3,f4,f5,f6",
        "fields2": "f51,f52,f53,f54,f55,f56",
        "klt": klt,
        "fqt": "1",
        "end": "20500101",
        "lmt": str(count),
    }
    resp = request_with_retry("GET", url, params=params, headers=build_browser_headers("https://quote.eastmoney.com/"))
    resp.raise_for_status()
    data = resp.json().get("data") or {}
    raw_lines = data.get("klines") or []

    bars: list[tuple[str, float]] = []
    for item in raw_lines:
        parts = str(item).split(",")
        if len(parts) < 3:
            continue
        ts = _normalize_bar_ts(parts[0], timeframe)
        try:
            close_val = float(parts[2])
        except (ValueError, TypeError):
            continue
        if ts and close_val > 0:
            bars.append((ts, close_val))
    return bars


def _fetch_sina_klines(symbol: str, timeframe: str, count: int = 150) -> list[tuple[str, float]]:
    scale = {"1d": "240", "60m": "60", "15m": "15"}[timeframe]
    url = "https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData"
    params = {"symbol": symbol, "scale": scale, "ma": "no", "datalen": str(count)}
    resp = request_with_retry(
        "GET",
        url,
        params=params,
        headers=build_browser_headers("https://finance.sina.com.cn/"),
        max_retries=2,
    )
    resp.raise_for_status()
    rows = resp.json()
    if not isinstance(rows, list):
        return []
    bars: list[tuple[str, float]] = []
    for item in rows:
        if not isinstance(item, dict):
            continue
        ts = _normalize_bar_ts(str(item.get("day") or ""), timeframe)
        try:
            close_val = float(item.get("close", 0))
        except (TypeError, ValueError):
            continue
        if ts and close_val > 0:
            bars.append((ts, close_val))
    return bars


def fetch_kline_closes(
    symbol: str,
    timeframe: str,
    *,
    live_price: float | None = None,
    count: int = 150,
    dt: datetime | None = None,
) -> tuple[list[float], str]:
    """Fetch K-line closes for 1d/60m/15m and merge live intraday price into current bar."""
    fetch_count = max(count, 160) if timeframe == "1d" else count
    cache_key = (symbol, timeframe)
    with _kline_lock:
        cached = _kline_cache.get(cache_key)
        if cached is not None:
            ts_mono, cached_count, cached_bars, cached_src = cached
            if (time.monotonic() - ts_mono) <= _KLINE_CACHE_TTL_SEC and cached_count >= fetch_count:
                closes = merge_realtime_price_into_bars(list(cached_bars), timeframe, live_price, dt=dt)
                return closes, cached_src

    errors: list[str] = []
    for source_name, fetcher in (
        ("tencent_kline", _fetch_tencent_klines),
        ("eastmoney_kline", _fetch_eastmoney_klines),
        ("sina_kline", _fetch_sina_klines),
    ):
        try:
            bars = fetcher(symbol, timeframe, fetch_count)
            if len(bars) >= 10:
                with _kline_lock:
                    _kline_cache[cache_key] = (time.monotonic(), fetch_count, bars, source_name)
                closes = merge_realtime_price_into_bars(list(bars), timeframe, live_price, dt=dt)
                return closes, source_name
            errors.append(f"{source_name} 返回 K 线数量不足 ({len(bars)})")
        except Exception as exc:
            errors.append(f"{source_name}: {exc}")

    raise RuntimeError(" ; ".join(errors) if errors else "K 线数据获取失败")


def prefetch_kline_cache(requests_list: list[tuple[str, str, int]]) -> None:
    """Warm the short-lived K-line bar cache concurrently before sequential DB updates."""
    unique_items = list(dict.fromkeys(requests_list))
    if len(unique_items) < 2:
        return

    def _warm(item: tuple[str, str, int]) -> None:
        sym, tf, cnt = item
        try:
            fetch_kline_closes(sym, tf, live_price=None, count=cnt)
        except Exception:
            pass

    with ThreadPoolExecutor(max_workers=min(6, len(unique_items))) as pool:
        list(pool.map(_warm, unique_items))
