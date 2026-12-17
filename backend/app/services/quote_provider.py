from __future__ import annotations

import math
import re
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.services.http_client import build_browser_headers, request_with_retry
from app.time_utils import now_bj

_TENCENT_LINE_RE = re.compile(r'v_([a-z]{2}\d{6})="([^"]*)";')
_SINA_LINE_RE = re.compile(r'var hq_str_([a-z0-9_]+)="([^"]*)";')


@dataclass
class QuoteResult:
    symbol: str
    code: str
    name: str
    price: float
    prev_close: float
    change_pct: float
    timestamp: str
    source: str
    tencent_iopv: float | None = None
    tencent_nav_t1: float | None = None


@dataclass
class IopvResult:
    iopv: float | None
    source: str | None
    errors: list[str]


class _TTLCache:
    def __init__(self, ttl_sec: float = 20.0) -> None:
        self._ttl = ttl_sec
        self._lock = threading.Lock()
        self._store: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        with self._lock:
            entry = self._store.get(key)
            if not entry:
                return None
            ts, value = entry
            if time.monotonic() - ts > self._ttl:
                del self._store[key]
                return None
            return value

    def set(self, key: str, value: Any) -> None:
        with self._lock:
            self._store[key] = (time.monotonic(), value)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


_batch_cache = _TTLCache(ttl_sec=20.0)
_em_circuit_cache = _TTLCache(ttl_sec=60.0)


def _to_float(raw: Any) -> float | None:
    if raw is None:
        return None
    text = str(raw).strip().replace("%", "")
    if not text or text in ("-", "--", "null", "None", "nan", "NaN"):
        return None
    try:
        val = float(text)
    except ValueError:
        return None
    if not math.isfinite(val):
        return None
    return val


def _is_valid_live_iopv(val: float | None, ref_price: float | None = None) -> bool:
    """Validate that an IOPV figure is positive, finite, and within sane bounds of market price."""
    if val is None or not math.isfinite(val) or val <= 0:
        return False
    if ref_price is not None and ref_price > 0:
        ratio = val / ref_price
        if ratio < 0.15 or ratio > 6.0:
            return False
    return True


def parse_tencent_quote_payload(text: str) -> dict[str, QuoteResult]:
    """Parse Tencent qt.gtimg.cn response text into QuoteResult mapping."""
    results: dict[str, QuoteResult] = {}
    for line in text.splitlines():
        match = _TENCENT_LINE_RE.search(line.strip())
        if not match:
            continue
        symbol, payload = match.groups()
        parts = payload.split("~")
        if len(parts) < 34:
            continue
        name = parts[1].strip()
        code = parts[2].strip() or symbol[2:]
        price = _to_float(parts[3]) or 0.0
        prev_close = _to_float(parts[4]) or 0.0
        change_pct = _to_float(parts[32])
        if change_pct is None:
            change_pct = round(((price - prev_close) / prev_close) * 100, 2) if (price > 0 and prev_close > 0) else 0.0
        timestamp = parts[30].strip() if len(parts) > 30 else ""

        # Field [78] is exchange intraday IOPV; field [81] is T-1/T-2 historical NAV (never use [81] as IOPV)
        raw_iopv = _to_float(parts[78]) if len(parts) > 78 else None
        raw_nav_t1 = _to_float(parts[81]) if len(parts) > 81 else None
        valid_iopv = raw_iopv if _is_valid_live_iopv(raw_iopv, price if price > 0 else prev_close) else None

        results[symbol] = QuoteResult(
            symbol=symbol,
            code=code,
            name=name,
            price=price,
            prev_close=prev_close,
            change_pct=change_pct,
            timestamp=timestamp,
            source="tencent",
            tencent_iopv=valid_iopv,
            tencent_nav_t1=raw_nav_t1,
        )
    return results


def parse_sina_quote_payload(text: str) -> dict[str, QuoteResult]:
    """Parse Sina hq.sinajs.cn equity/ETF quote lines into QuoteResult mapping."""
    results: dict[str, QuoteResult] = {}
    for line in text.splitlines():
        match = _SINA_LINE_RE.search(line.strip())
        if not match:
            continue
        symbol, payload = match.groups()
        if symbol.endswith("_iopv") or not payload:
            continue
        parts = payload.split(",")
        if len(parts) < 32:
            continue
        name = parts[0].strip()
        prev_close = _to_float(parts[2]) or 0.0
        price = _to_float(parts[3]) or 0.0
        change_pct = round(((price - prev_close) / prev_close) * 100, 2) if (price > 0 and prev_close > 0) else 0.0
        ts = f"{parts[30].strip()} {parts[31].strip()}".strip()
        results[symbol] = QuoteResult(
            symbol=symbol,
            code=symbol[2:],
            name=name,
            price=price,
            prev_close=prev_close,
            change_pct=change_pct,
            timestamp=ts,
            source="sina",
        )
    return results


def _fetch_tencent_quotes(symbols: list[str]) -> dict[str, QuoteResult]:
    results: dict[str, QuoteResult] = {}
    for idx in range(0, len(symbols), 40):
        chunk = symbols[idx : idx + 40]
        url = f"http://qt.gtimg.cn/q={','.join(chunk)}"
        resp = request_with_retry("GET", url, headers=build_browser_headers("https://gu.qq.com/"))
        resp.raise_for_status()
        text = resp.content.decode("gbk", errors="replace")
        results.update(parse_tencent_quote_payload(text))
    return results


def _fetch_sina_quotes(symbols: list[str]) -> dict[str, QuoteResult]:
    results: dict[str, QuoteResult] = {}
    for idx in range(0, len(symbols), 40):
        chunk = symbols[idx : idx + 40]
        url = f"https://hq.sinajs.cn/list={','.join(chunk)}"
        resp = request_with_retry("GET", url, headers=build_browser_headers("https://finance.sina.com.cn/"))
        resp.raise_for_status()
        text = resp.content.decode("gbk", errors="replace")
        results.update(parse_sina_quote_payload(text))
    return results


def _fetch_eastmoney_single_quote(symbol: str) -> QuoteResult | None:
    market_num = "1" if symbol.startswith("sh") else "0"
    code = symbol[2:]
    url = "https://push2delay.eastmoney.com/api/qt/stock/get"
    params = {
        "fltt": "2",
        "invt": "2",
        "secid": f"{market_num}.{code}",
        "fields": "f43,f57,f58,f60,f170",
    }
    resp = request_with_retry("GET", url, params=params, headers=build_browser_headers("https://quote.eastmoney.com/"))
    resp.raise_for_status()
    data = resp.json().get("data")
    if not isinstance(data, dict):
        return None
    price = _to_float(data.get("f43")) or 0.0
    prev_close = _to_float(data.get("f60")) or 0.0
    change_pct = _to_float(data.get("f170")) or 0.0
    name = str(data.get("f58") or "").strip()
    if not name:
        return None
    return QuoteResult(
        symbol=symbol,
        code=code,
        name=name,
        price=price,
        prev_close=prev_close,
        change_pct=change_pct,
        timestamp="",
        source="eastmoney",
    )


def fetch_realtime_quotes(symbols: list[str]) -> dict[str, QuoteResult]:
    """Fetch real-time quotes prioritizing Tencent qt.gtimg.cn with Sina and Eastmoney fallbacks."""
    unique_symbols = list(dict.fromkeys(symbols))
    if not unique_symbols:
        return {}

    quotes: dict[str, QuoteResult] = {}
    try:
        quotes.update(_fetch_tencent_quotes(unique_symbols))
    except Exception:
        pass

    missing = [s for s in unique_symbols if s not in quotes]
    if missing:
        try:
            quotes.update(_fetch_sina_quotes(missing))
        except Exception:
            pass

    missing = [s for s in unique_symbols if s not in quotes]
    for sym in missing:
        try:
            em_quote = _fetch_eastmoney_single_quote(sym)
            if em_quote:
                quotes[sym] = em_quote
        except Exception:
            continue

    return quotes


def _fetch_jisilu_iopv_map(jisilu_cookie: str = "", include_regular: bool = True) -> tuple[dict[str, float], str | None]:
    """Fetch intraday IOPV / real-time estimate from Jisilu QDII & ETF endpoints.

    Strictly ignores historical T-1/T-2 `fund_nav` / `nav` fields.
    """
    cache_key = f"jisilu:{bool(jisilu_cookie.strip())}:{include_regular}"
    cached = _batch_cache.get(cache_key)
    if cached is not None:
        return cached, None

    iopv_map: dict[str, float] = {}
    errors: list[str] = []

    endpoints = [("https://www.jisilu.cn/data/qdii/qdii_list/E", "https://www.jisilu.cn/data/qdii/")]
    if include_regular:
        endpoints.append(("https://www.jisilu.cn/data/etf/etf_list/", "https://www.jisilu.cn/data/etf/"))

    for url, referer in endpoints:
        try:
            extra_headers = {
                "X-Requested-With": "XMLHttpRequest",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            }
            if jisilu_cookie.strip():
                extra_headers["Cookie"] = jisilu_cookie.strip()
            resp = request_with_retry(
                "POST",
                url,
                data={"rp": "200", "page": "1"},
                headers=build_browser_headers(referer, extra_headers),
                timeout=15,
                max_retries=2,
            )
            resp.raise_for_status()
            payload = resp.json()
            for row in payload.get("rows", []):
                cell = row.get("cell") or {}
                code = str(cell.get("fund_id") or row.get("id") or "").strip()
                if not code:
                    continue
                # Prefer live exchange IOPV if present, else Jisilu real-time estimate_value; NEVER use fund_nav
                iopv_val = _to_float(cell.get("iopv"))
                est_val = _to_float(cell.get("estimate_value"))
                chosen = iopv_val if (iopv_val and iopv_val > 0) else est_val
                if chosen and chosen > 0:
                    iopv_map[code] = chosen
        except Exception as exc:
            errors.append(f"Jisilu({url.rsplit('/', 2)[-2]}): {exc}")

    if iopv_map:
        _batch_cache.set(cache_key, iopv_map)
    return iopv_map, ("; ".join(errors) if errors else None)


def _fetch_eastmoney_iopv_map() -> tuple[dict[str, float], str | None]:
    """Fetch ETF intraday IOPV from Eastmoney clist boards (MK0827 cross-border, MK0105 commodity, regular ETFs)."""
    cached = _batch_cache.get("eastmoney_iopv_map")
    if cached is not None:
        return cached, None

    if _em_circuit_cache.get("tripped"):
        return {}, "Eastmoney 处于海外熔断保护期(近期请求失败)"

    iopv_map: dict[str, float] = {}
    errors: list[str] = []
    boards = ("b:MK0827", "b:MK0105", "m:1+t:2,m:2+t:2")
    hosts = ("push2.eastmoney.com", "push2delay.eastmoney.com")

    for fs_param in boards:
        fetched_board = False
        for host in hosts:
            url = f"https://{host}/api/qt/clist/get"
            params = {
                "pn": "1",
                "pz": "300",
                "po": "1",
                "np": "1",
                "ut": "bd1d9ddb04089700cf9c27f6f7426281",
                "fltt": "2",
                "invt": "2",
                "fid": "f12",
                "fs": fs_param,
                "fields": "f12,f14,f2,f3,f441",
            }
            try:
                resp = request_with_retry(
                    "GET",
                    url,
                    params=params,
                    headers=build_browser_headers("https://quote.eastmoney.com/"),
                    timeout=12,
                    max_retries=1,
                )
                if resp.status_code >= 400:
                    errors.append(f"Eastmoney({host}/{fs_param}) HTTP {resp.status_code}")
                    continue
                data = resp.json().get("data") or {}
                diff = data.get("diff") or []
                for item in diff:
                    code = str(item.get("f12") or "").strip()
                    price = _to_float(item.get("f2"))
                    val = _to_float(item.get("f441"))
                    if code and _is_valid_live_iopv(val, price):
                        iopv_map[code] = float(val)  # type: ignore[arg-type]
                fetched_board = True
                break
            except Exception as exc:
                errors.append(f"Eastmoney({host}/{fs_param}): {exc}")
        if not fetched_board:
            continue

    if iopv_map:
        _batch_cache.set("eastmoney_iopv_map", iopv_map)
        return iopv_map, None

    _em_circuit_cache.set("tripped", True)
    return {}, ("; ".join(errors) if errors else "Eastmoney 未返回有效 IOPV")


def _fetch_sina_iopv_map(symbols: list[str]) -> tuple[dict[str, float], str | None]:
    """Fetch live exchange IOPV via Sina hq.sinajs.cn/list={symbol}_iopv."""
    if not symbols:
        return {}, None

    iopv_syms = [f"{s}_iopv" for s in symbols]
    cache_key = "sina_iopv:" + ",".join(sorted(iopv_syms))
    cached = _batch_cache.get(cache_key)
    if cached is not None:
        return cached, None

    iopv_map: dict[str, float] = {}
    today = now_bj().date()
    oldest_allowed = today - timedelta(days=14)

    try:
        for idx in range(0, len(iopv_syms), 40):
            chunk = iopv_syms[idx : idx + 40]
            url = f"https://hq.sinajs.cn/list={','.join(chunk)}"
            resp = request_with_retry(
                "GET",
                url,
                headers=build_browser_headers("https://finance.sina.com.cn/"),
                timeout=12,
                max_retries=2,
            )
            resp.raise_for_status()
            text = resp.content.decode("gbk", errors="replace")
            for line in text.splitlines():
                match = _SINA_LINE_RE.search(line.strip())
                if not match:
                    continue
                key, payload = match.groups()
                if not key.endswith("_iopv") or not payload:
                    continue
                parts = payload.split(",")
                if len(parts) < 3:
                    continue
                date_str = parts[0].strip()
                val = _to_float(parts[2])
                if val is None or val <= 0:
                    continue
                try:
                    dt_parsed = datetime.strptime(date_str, "%Y-%m-%d").date()
                    if dt_parsed < oldest_allowed:
                        continue
                except ValueError:
                    continue
                base_sym = key[:-5]
                iopv_map[base_sym] = val
    except Exception as exc:
        return {}, f"Sina IOPV: {exc}"

    if iopv_map:
        _batch_cache.set(cache_key, iopv_map)
    return iopv_map, None


def resolve_etf_iopv(
    *,
    symbol: str,
    code: str,
    quote: QuoteResult | None,
    jisilu_cookie: str = "",
    all_etf_symbols: list[str] | None = None,
) -> IopvResult:
    """Resolve live intraday IOPV via multi-tier failover:

    L1: Jisilu QDII/ETF live IOPV/estimate_value
    L2: Eastmoney clist boards (b:MK0827, b:MK0105, regular ETFs)
    L3: Sina `*_iopv` & Tencent `qt.gtimg.cn` field [78]
    (L4 Manual fallback is applied by the caller if this returns None)
    """
    ref_price = quote.price if (quote and quote.price > 0) else (quote.prev_close if quote else None)
    errors: list[str] = []

    # L1: Jisilu
    jsl_map, jsl_err = _fetch_jisilu_iopv_map(jisilu_cookie=jisilu_cookie)
    if jsl_err:
        errors.append(jsl_err)
    jsl_val = jsl_map.get(code)
    if _is_valid_live_iopv(jsl_val, ref_price):
        return IopvResult(iopv=round(float(jsl_val), 4), source="jisilu", errors=errors)  # type: ignore[arg-type]

    # L2: Eastmoney clist
    em_map, em_err = _fetch_eastmoney_iopv_map()
    if em_err:
        errors.append(em_err)
    em_val = em_map.get(code)
    if _is_valid_live_iopv(em_val, ref_price):
        return IopvResult(iopv=round(float(em_val), 4), source="eastmoney", errors=errors)  # type: ignore[arg-type]

    # L3a: Sina *_iopv
    sina_map, sina_err = _fetch_sina_iopv_map(all_etf_symbols or [symbol])
    if sina_err:
        errors.append(sina_err)
    sina_val = sina_map.get(symbol)
    if _is_valid_live_iopv(sina_val, ref_price):
        return IopvResult(iopv=round(float(sina_val), 4), source="sina_iopv", errors=errors)  # type: ignore[arg-type]

    # L3b: Tencent field [78] (strictly distinct from [81] historical NAV)
    if quote and _is_valid_live_iopv(quote.tencent_iopv, ref_price):
        return IopvResult(iopv=round(float(quote.tencent_iopv), 4), source="tencent_iopv", errors=errors)  # type: ignore[arg-type]

    errors.append(f"{symbol} 未能从集思录/东财/新浪/腾讯获取到有效盘中 IOPV")
    return IopvResult(iopv=None, source=None, errors=errors)
