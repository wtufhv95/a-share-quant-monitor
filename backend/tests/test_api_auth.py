from __future__ import annotations

from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.routers import etf as etf_router
from app.routers import price as price_router
from app.routers import rsi as rsi_router
from app.services import ma_calculator, magicpush
from app.services.quote_provider import IopvResult, QuoteResult


def test_health_and_auth_protection(client: TestClient):
    h = client.get("/health")
    assert h.status_code == 200
    assert h.json()["status"] == "ok"

    assert client.get("/api/etf").status_code == 401
    assert client.get("/api/settings").status_code == 401

    bad_login = client.post("/api/auth/login", json={"password": "wrong"})
    assert bad_login.status_code == 401

    ok_login = client.post("/api/auth/login", json={"password": "test_secret_pwd"})
    assert ok_login.status_code == 200
    token = ok_login.json()["access_token"]
    assert client.get("/api/auth/verify", headers={"Authorization": f"Bearer {token}"}).status_code == 200


def test_crud_etf_price_rsi_and_channel_test(client: TestClient, auth_headers: dict, monkeypatch):
    def fake_quotes(symbols):
        out = {}
        for s in symbols:
            if s == "sh513500":
                out[s] = QuoteResult(
                    symbol=s, code="513500", name="标普500ETF博时", price=2.516,
                    prev_close=2.511, change_pct=0.20, timestamp="", source="tencent", tencent_iopv=2.2111,
                )
            elif s == "sh600519":
                out[s] = QuoteResult(
                    symbol=s, code="600519", name="贵州茅台", price=1506.97,
                    prev_close=1514.02, change_pct=-0.47, timestamp="", source="tencent",
                )
        return out

    monkeypatch.setattr(etf_router, "fetch_realtime_quotes", fake_quotes)
    monkeypatch.setattr(etf_router, "resolve_etf_iopv", lambda **_kw: IopvResult(iopv=2.2111, source="sina_iopv", errors=[]))
    monkeypatch.setattr(price_router, "fetch_realtime_quotes", fake_quotes)
    monkeypatch.setattr(
        ma_calculator,
        "fetch_kline_closes",
        lambda *_args, **_kw: ([1600.0] * 120, "tencent_kline"),
    )
    monkeypatch.setattr(rsi_router, "fetch_realtime_quotes", fake_quotes)
    monkeypatch.setattr(
        rsi_router,
        "fetch_kline_closes",
        lambda *_args, **_kw: ([1490.0 + i for i in range(40)], "tencent_kline"),
    )

    # 1. Create ETF monitor
    r_etf = client.post(
        "/api/etf",
        json={"code": "513500", "high_premium_threshold": 15.0, "low_premium_threshold": 2.0},
        headers=auth_headers,
    )
    assert r_etf.status_code == 201
    etf_data = r_etf.json()
    assert etf_data["symbol"] == "sh513500"
    assert etf_data["is_qdii"] is True
    assert etf_data["last_iopv"] == 2.2111

    # Update manual IOPV & reset lock
    r_upd = client.put(f"/api/etf/{etf_data['id']}", json={"manual_iopv": 2.205}, headers=auth_headers)
    assert r_upd.status_code == 200
    assert r_upd.json()["manual_iopv"] == 2.205

    # 2. Create MA120 monitor with default 0.88 ratio and custom 45m cooldown -> auto-reused in RSI(6)
    r_price = client.post(
        "/api/price",
        json={"code": "600519", "cooldown_mode": "cooldown", "cooldown_minutes": 45},
        headers=auth_headers,
    )
    assert r_price.status_code == 201
    p_data = r_price.json()
    assert p_data["ma_period"] == 120
    assert p_data["ma_ratio_threshold"] == 0.88
    assert p_data["last_ma120"] == 1600.0
    assert p_data["last_trigger_price"] == 1408.0
    assert p_data["cooldown_minutes"] == 45

    # Verify auto-synced 1d RSI monitor was created with inherited cooldown
    rsi_list = client.get("/api/rsi", headers=auth_headers).json()
    assert len(rsi_list) == 1
    assert rsi_list[0]["symbol"] == "sh600519"
    assert rsi_list[0]["timeframe"] == "1d"
    assert rsi_list[0]["synced_from_ma120"] is True
    assert rsi_list[0]["cooldown_minutes"] == 45

    r_price_upd = client.put(
        f"/api/price/{p_data['id']}",
        json={"ma_ratio_threshold": 0.90, "cooldown_minutes": 30},
        headers=auth_headers,
    )
    assert r_price_upd.status_code == 200
    assert r_price_upd.json()["last_trigger_price"] == 1440.0
    assert r_price_upd.json()["cooldown_minutes"] == 30

    # 3. Create additional 60m RSI monitor for the same stock
    r_rsi = client.post(
        "/api/rsi",
        json={"code": "600519", "timeframe": "60m", "oversold_threshold": 20, "overbought_threshold": 80},
        headers=auth_headers,
    )
    assert r_rsi.status_code == 201
    assert r_rsi.json()["last_rsi6"] == 100.0
    assert r_rsi.json()["synced_from_ma120"] is False

    # Bulk reset endpoint works cleanly
    r_reset_all = client.post("/api/price/reset-all", headers=auth_headers)
    assert r_reset_all.status_code == 200
    assert r_reset_all.json()["ok"] is True

    # Deleting MA120 monitor removes only synced_from_ma120 row, keeping manual 60m row
    assert client.delete(f"/api/price/{p_data['id']}", headers=auth_headers).status_code == 200
    rsi_after_del = client.get("/api/rsi", headers=auth_headers).json()
    assert len(rsi_after_del) == 1
    assert rsi_after_del[0]["timeframe"] == "60m"

    # 4. Settings & MagicPush channel test
    r_ch = client.put("/api/settings/channels/etf_premium", json={"token": "tok_abc"}, headers=auth_headers)
    assert r_ch.status_code == 200

    def mock_push(method, url, **kwargs):
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"success": true}'
        resp.json.return_value = {"success": True}
        return resp

    monkeypatch.setattr(magicpush, "request_with_retry", mock_push)
    r_test = client.post("/api/settings/channels/etf_premium/test", headers=auth_headers)
    assert r_test.status_code == 200
    assert r_test.json()["status"] == "success"


def test_spa_static_serving_and_api_404(client: TestClient):
    root = client.get("/")
    assert root.status_code == 200
    assert "A-Share Quant Monitor" in root.text

    missing_api = client.get("/api/nonexistent", headers={"Authorization": "Bearer dummy"})
    assert missing_api.status_code == 404
