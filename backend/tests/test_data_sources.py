from __future__ import annotations

import os
from unittest.mock import MagicMock

import pytest

from app.config import clear_system_proxies_if_needed
from app.services import quote_provider
from app.services.http_client import create_clean_session
from app.services.kline_provider import fetch_kline_closes
from app.services.ma_calculator import calculate_sma
from app.services.quote_provider import (
    QuoteResult,
    fetch_realtime_quotes,
    parse_tencent_quote_payload,
    resolve_etf_iopv,
)
from app.services.rsi_calculator import calculate_wilder_rsi
from app.services.symbol_resolver import is_qdii_hint, normalize_code_and_symbol


def test_symbol_normalization():
    assert normalize_code_and_symbol("513500") == ("513500", "sh513500")
    assert normalize_code_and_symbol("159941.SZ") == ("159941", "sz159941")
    assert normalize_code_and_symbol("SH600519") == ("600519", "sh600519")
    assert normalize_code_and_symbol("920001") == ("920001", "bj920001")
    assert is_qdii_hint("513500", "标普500ETF博时") is True
    assert is_qdii_hint("159941", "纳指ETF广发") is True
    assert is_qdii_hint("510300", "沪深300ETF") is False

    with pytest.raises(ValueError):
        normalize_code_and_symbol("INVALID")


def test_proxy_isolation(monkeypatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:9999")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:9999")
    monkeypatch.setenv("CUSTOM_PROXY", "")
    assert clear_system_proxies_if_needed() == ""
    assert "HTTP_PROXY" not in os.environ
    assert "HTTPS_PROXY" not in os.environ

    sess = create_clean_session()
    assert sess.trust_env is False
    assert sess.proxies == {}

    monkeypatch.setenv("CUSTOM_PROXY", "http://10.0.0.2:7890")
    sess_custom = create_clean_session()
    assert sess_custom.proxies["https"] == "http://10.0.0.2:7890"


def test_parse_tencent_quote_distinguishes_iopv_from_t1_nav():
    # Synthetic payload mirroring real qt.gtimg.cn structure: [3]=2.516, [78]=2.2111 (IOPV), [81]=2.1860 (T-1 NAV)
    fields = [""] * 88
    fields[0] = "1"
    fields[1] = "标普500ETF博时"
    fields[2] = "513500"
    fields[3] = "2.516"
    fields[4] = "2.511"
    fields[30] = "20261217142223"
    fields[32] = "0.20"
    fields[78] = "2.2111"
    fields[81] = "2.1860"
    payload = f'v_sh513500="{"~".join(fields)}";'

    parsed = parse_tencent_quote_payload(payload)
    q = parsed["sh513500"]
    assert q.price == 2.516
    assert q.tencent_iopv == 2.2111
    assert q.tencent_nav_t1 == 2.1860


def test_iopv_failover_chain_and_anti_t1_guard(monkeypatch):
    quote = QuoteResult(
        symbol="sh513500",
        code="513500",
        name="标普500ETF博时",
        price=2.516,
        prev_close=2.511,
        change_pct=0.20,
        timestamp="20261217142223",
        source="tencent",
        tencent_iopv=2.2111,
        tencent_nav_t1=2.1860,
    )

    # Case 1: Jisilu returns '-' for iopv/estimate_value (only fund_nav present) -> MUST NOT use fund_nav!
    def mock_req(method, url, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        if "jisilu.cn" in url:
            resp.json.return_value = {
                "rows": [
                    {
                        "id": "513500",
                        "cell": {
                            "fund_id": "513500",
                            "iopv": None,
                            "estimate_value": "-",
                            "fund_nav": "2.1860",
                        },
                    }
                ]
            }
        elif "eastmoney.com" in url:
            resp.status_code = 502
        elif "hq.sinajs.cn" in url:
            resp.content = b'var hq_str_sh513500_iopv="2026-12-17,14:24:26,2.2115";'
        return resp

    monkeypatch.setattr(quote_provider, "request_with_retry", mock_req)
    res = resolve_etf_iopv(symbol="sh513500", code="513500", quote=quote)
    assert res.source == "sina_iopv"
    assert res.iopv == 2.2115

    # Case 2: Eastmoney returns sane f441 on clist -> uses eastmoney, ignores bogus negative values
    quote_provider._batch_cache.clear()
    quote_provider._em_circuit_cache.clear()

    def mock_req_em(method, url, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        if "jisilu.cn" in url:
            resp.json.return_value = {"rows": []}
        elif "eastmoney.com" in url:
            resp.json.return_value = {
                "data": {
                    "diff": [
                        {"f12": "513500", "f2": 2.516, "f441": 2.2120},
                        {"f12": "159941", "f2": 1.565, "f441": -208705008.0},
                    ]
                }
            }
        return resp

    monkeypatch.setattr(quote_provider, "request_with_retry", mock_req_em)
    res_em = resolve_etf_iopv(symbol="sh513500", code="513500", quote=quote)
    assert res_em.source == "eastmoney"
    assert res_em.iopv == 2.212

    # Bogus negative f441 for 159941 must be rejected and fall back to Sina/Tencent
    quote_159941 = QuoteResult(
        symbol="sz159941",
        code="159941",
        name="纳指ETF广发",
        price=1.565,
        prev_close=1.534,
        change_pct=2.02,
        timestamp="20261217142221",
        source="tencent",
        tencent_iopv=1.3097,
        tencent_nav_t1=1.2839,
    )
    res_159941 = resolve_etf_iopv(symbol="sz159941", code="159941", quote=quote_159941)
    assert res_159941.source == "tencent_iopv"
    assert res_159941.iopv == 1.3097


@pytest.mark.live
def test_live_market_sources_connectivity():
    quotes = fetch_realtime_quotes(["sh513500", "sz159941", "sh600519"])
    assert "sh513500" in quotes and quotes["sh513500"].prev_close > 0
    assert "sz159941" in quotes and quotes["sz159941"].prev_close > 0
    assert "sh600519" in quotes and quotes["sh600519"].prev_close > 0

    iopv_513500 = resolve_etf_iopv(
        symbol="sh513500",
        code="513500",
        quote=quotes["sh513500"],
        all_etf_symbols=["sh513500", "sz159941"],
    )
    assert iopv_513500.iopv is not None and iopv_513500.iopv > 0
    assert iopv_513500.source in {"jisilu", "eastmoney", "sina_iopv", "tencent_iopv"}

    for tf in ("1d", "60m", "15m"):
        closes, src = fetch_kline_closes("sh600519", tf, live_price=quotes["sh600519"].price or None, count=160)
        assert len(closes) >= 30
        rsi_val = calculate_wilder_rsi(closes, period=6)
        assert rsi_val is not None and 0.0 <= rsi_val <= 100.0
        assert src in {"tencent_kline", "eastmoney_kline", "sina_kline"}
        if tf == "1d":
            ma120 = calculate_sma(closes, period=120)
            assert ma120 is not None and ma120 > 0
