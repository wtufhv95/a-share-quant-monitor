from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from app.database import session_scope
from app.models import EtfMonitor, PriceMonitor, PushChannel, PushLog
from app.services import ma_calculator, magicpush, monitor_engine
from app.services.magicpush import sanitize_magicpush_text, send_magicpush
from app.services.quote_provider import IopvResult, QuoteResult
from app.time_utils import now_bj


def test_sanitize_strips_4byte_emojis_and_html_chars():
    raw = "🚀[预警] 标普500ETF(513500) <= 5% & >= 2% <tag> 🔥🎉👍🏽"
    clean = sanitize_magicpush_text(raw)
    assert clean == "[预警] 标普500ETF(513500) ≤ 5% ＆ ≥ 2% ＜tag＞"
    assert all(ord(ch) <= 0xFFFF for ch in clean)
    assert "<" not in clean and ">" not in clean and "&" not in clean


def test_send_magicpush_payload_format_and_logging(monkeypatch):
    captured = {}

    def mock_req(method, url, **kwargs):
        captured["method"] = method
        captured["url"] = url
        captured["headers"] = kwargs.get("headers")
        captured["json"] = kwargs.get("json")
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"success": true}'
        resp.json.return_value = {"success": True}
        return resp

    monkeypatch.setattr(magicpush, "request_with_retry", mock_req)

    with session_scope() as db:
        ch = db.query(PushChannel).filter(PushChannel.channel_key == "etf_premium").first()
        ch.token = "tok_etf_123"
        db.flush()

        log = send_magicpush(
            db,
            channel_key="etf_premium",
            monitor_type="etf",
            title="🚀ETF溢价预警 513500",
            content="当前溢价率 +5.20% 🔥",
        )
        assert log.status == "success"
        assert log.http_status == 200

    assert captured["method"] == "POST"
    assert captured["headers"]["Authorization"] == "Bearer tok_etf_123"
    assert captured["headers"]["Content-Type"] == "application/json"
    assert captured["json"]["type"] == "text"
    assert "🚀" not in captured["json"]["title"]
    assert "🔥" not in captured["json"]["content"]


def test_price_lock_once_refreshes_price_without_repushing(monkeypatch):
    push_calls = 0

    def mock_push_req(method, url, **kwargs):
        nonlocal push_calls
        push_calls += 1
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"success": true}'
        resp.json.return_value = {"success": True}
        return resp

    monkeypatch.setattr(magicpush, "request_with_retry", mock_push_req)

    with session_scope() as db:
        ch = db.query(PushChannel).filter(PushChannel.channel_key == "price_alert").first()
        ch.token = "tok_price_123"
        db.add(
            PriceMonitor(
                code="600519",
                symbol="sh600519",
                name="贵州茅台",
                ma_period=120,
                ma_ratio_threshold=0.88,
                cooldown_mode="lock_once",
                cooldown_minutes=60,
                created_at=now_bj(),
            )
        )

    # MA120 = 1800.0 -> trigger = 0.88 * 1800 = 1584.0
    monkeypatch.setattr(
        ma_calculator,
        "fetch_kline_closes",
        lambda *_args, **_kw: ([1800.0] * 120, "tencent_kline"),
    )
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519",
                code="600519",
                name="贵州茅台",
                price=1510.0,
                prev_close=1590.0,
                change_pct=-5.03,
                timestamp="20261217143000",
                source="tencent",
            )
        },
    )
    res1 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res1["alerts"] == 1
    assert push_calls == 1

    # Second poll with new price 1525.0: price MUST update even though locked, push MUST NOT fire again
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519",
                code="600519",
                name="贵州茅台",
                price=1525.0,
                prev_close=1590.0,
                change_pct=-4.09,
                timestamp="20261217143100",
                source="tencent",
            )
        },
    )
    res2 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res2["alerts"] == 0
    assert push_calls == 1

    with session_scope() as db:
        pm = db.query(PriceMonitor).first()
        assert pm.is_locked is True
        assert pm.last_price == 1525.0
        assert pm.last_change_pct == -4.09
        assert pm.last_ma120 == 1800.0
        assert pm.last_trigger_price == 1584.0


def test_etf_manual_fallback_triggers_channel_warning(monkeypatch):
    titles = []

    def mock_push_req(method, url, **kwargs):
        titles.append(kwargs["json"]["title"])
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"success": true}'
        resp.json.return_value = {"success": True}
        return resp

    monkeypatch.setattr(magicpush, "request_with_retry", mock_push_req)

    with session_scope() as db:
        ch = db.query(PushChannel).filter(PushChannel.channel_key == "etf_premium").first()
        ch.token = "tok_etf_123"
        db.add(
            EtfMonitor(
                code="513500",
                symbol="sh513500",
                name="标普500ETF博时",
                is_qdii=True,
                high_premium_threshold=5.0,
                manual_iopv=2.2000,
                created_at=now_bj() - timedelta(minutes=5),
            )
        )

    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh513500": QuoteResult(
                symbol="sh513500",
                code="513500",
                name="标普500ETF博时",
                price=2.500,
                prev_close=2.480,
                change_pct=0.81,
                timestamp="20261217143000",
                source="tencent",
            )
        },
    )
    monkeypatch.setattr(
        monitor_engine,
        "resolve_etf_iopv",
        lambda **_kw: IopvResult(iopv=None, source=None, errors=["All upstream blocked"]),
    )

    res = monitor_engine.run_etf_poll(force=True, trigger_label="test")
    assert res["alerts"] == 1
    assert len(titles) == 2
    assert "人工兜底" in titles[0]
    assert "ETF溢价预警" in titles[1]

    with session_scope() as db:
        etf = db.query(EtfMonitor).first()
        assert etf.last_status == "fallback"
        assert etf.last_iopv_source == "manual_fallback"
        assert etf.last_iopv == 2.2000
        assert db.query(PushLog).count() == 2
