from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock

from sqlalchemy import text

from app.database import engine, init_db, session_scope
from app.models import PriceMonitor, PushChannel, PushLog, RsiMonitor
from app.services import kline_provider, ma_calculator, magicpush, monitor_engine
from app.services.ma_calculator import calculate_sma
from app.services.quote_provider import QuoteResult
from app.services.rsi_sync import sync_all_ma120_to_rsi
from app.time_utils import now_bj


def test_calculate_sma_120():
    assert calculate_sma([10.0] * 119, period=120) is None
    closes = [100.0] * 120
    assert calculate_sma(closes, period=120) == 100.0
    closes_150 = [10.0] * 30 + [200.0] * 120
    assert calculate_sma(closes_150, period=120) == 200.0


def test_ma120_triggers_below_088_and_respects_custom_cooldown(monkeypatch):
    push_calls = []

    def mock_push(method, url, **kwargs):
        push_calls.append(kwargs["json"])
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"success": true}'
        resp.json.return_value = {"success": True}
        return resp

    monkeypatch.setattr(magicpush, "request_with_retry", mock_push)

    with session_scope() as db:
        ch = db.query(PushChannel).filter(PushChannel.channel_key == "price_alert").first()
        ch.token = "tok_ma120_123"
        db.add(
            PriceMonitor(
                code="600519",
                symbol="sh600519",
                name="贵州茅台",
                ma_period=120,
                ma_ratio_threshold=0.88,
                cooldown_mode="cooldown",
                cooldown_minutes=15,
                created_at=now_bj(),
            )
        )

    # Mock K-line where MA120 = 1000.0, so 0.88 * MA120 = 880.0
    monkeypatch.setattr(
        ma_calculator,
        "fetch_kline_closes",
        lambda *_args, **_kw: ([1000.0] * 120, "tencent_kline"),
    )

    # 1. Price = 890.0 (> 880.0): should NOT push
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519", code="600519", name="贵州茅台", price=890.0,
                prev_close=900.0, change_pct=-1.11, timestamp="", source="tencent",
            )
        },
    )
    res1 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res1["alerts"] == 0
    assert len(push_calls) == 0

    # 2. Price = 875.0 (<= 880.0): MUST push MA120 alert
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519", code="600519", name="贵州茅台", price=875.0,
                prev_close=900.0, change_pct=-2.78, timestamp="", source="tencent",
            )
        },
    )
    res2 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res2["alerts"] == 1
    assert len(push_calls) == 1
    content2 = push_calls[0]["content"]
    assert "巡检时间：" in content2 and "（北京时间）" in content2
    assert "条件：股价 ≤ MA120 × 0.88" in content2
    assert "- 【首次触发】贵州茅台（600519）：现价 875.00（MA120的 87.5%）；MA120 1000.00；触发线 880.00（88.0%）；MA数据至 " in content2
    assert "行情来源：公开实时行情与复权日线。仅供监控参考，不构成投资建议。" in content2
    assert "<" not in content2 and ">" not in content2

    # 3. Immediate re-poll within 15 min custom cooldown: updates price 870.0, skips duplicate push
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519", code="600519", name="贵州茅台", price=870.0,
                prev_close=900.0, change_pct=-3.33, timestamp="", source="tencent",
            )
        },
    )
    res3 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res3["alerts"] == 0
    assert len(push_calls) == 1

    # 4. Simulate 16 minutes elapsed (> custom 15m cooldown) while staying below: MUST show 【持续低于阈值】
    with session_scope() as db:
        pm = db.query(PriceMonitor).first()
        assert pm.last_price == 870.0
        assert pm.last_ma120 == 1000.0
        assert pm.last_trigger_price == 880.0
        pm.last_triggered_at = now_bj() - timedelta(minutes=16)

    res4 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res4["alerts"] == 1
    assert len(push_calls) == 2
    assert "- 【持续低于阈值】贵州茅台（600519）：现价 870.00（MA120的 87.0%）" in push_calls[1]["content"]

    # 5. Price recovers above trigger (895.0) then drops back below (879.0) after cooldown -> MUST show 【再次触发】
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519", code="600519", name="贵州茅台", price=895.0,
                prev_close=900.0, change_pct=-0.56, timestamp="", source="tencent",
            )
        },
    )
    assert monitor_engine.run_price_poll(force=True, trigger_label="test")["alerts"] == 0

    with session_scope() as db:
        pm = db.query(PriceMonitor).first()
        pm.last_triggered_at = now_bj() - timedelta(minutes=16)

    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sh600519": QuoteResult(
                symbol="sh600519", code="600519", name="贵州茅台", price=879.0,
                prev_close=900.0, change_pct=-2.33, timestamp="", source="tencent",
            )
        },
    )
    res6 = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res6["alerts"] == 1
    assert len(push_calls) == 3
    assert "- 【再次触发】贵州茅台（600519）：现价 879.00（MA120的 87.9%）" in push_calls[2]["content"]
    with session_scope() as db:
        assert db.query(PushLog).count() == 3


def test_ma120_batch_digest_consolidates_multiple_stocks(monkeypatch):
    push_calls = []

    def mock_push(method, url, **kwargs):
        push_calls.append(kwargs["json"])
        resp = MagicMock()
        resp.status_code = 200
        resp.text = '{"success": true}'
        resp.json.return_value = {"success": True}
        return resp

    monkeypatch.setattr(magicpush, "request_with_retry", mock_push)

    with session_scope() as db:
        ch = db.query(PushChannel).filter(PushChannel.channel_key == "price_alert").first()
        ch.token = "tok_ma120_batch"
        db.add_all([
            PriceMonitor(
                code="002555", symbol="sz002555", name="三七互娱",
                ma_period=120, ma_ratio_threshold=0.88,
                cooldown_mode="cooldown", cooldown_minutes=60,
                was_below_threshold=True,
                last_triggered_at=now_bj() - timedelta(minutes=65),
                created_at=now_bj(),
            ),
            PriceMonitor(
                code="000937", symbol="sz000937", name="冀中能源",
                ma_period=120, ma_ratio_threshold=0.88,
                cooldown_mode="cooldown", cooldown_minutes=60,
                was_below_threshold=False,
                last_triggered_at=now_bj() - timedelta(minutes=65),
                created_at=now_bj(),
            ),
        ])

    def fake_klines(sym, *_args, **_kw):
        if sym == "sz002555":
            return [17.17] * 120, "tencent_kline"
        return [4.44] * 120, "tencent_kline"

    monkeypatch.setattr(ma_calculator, "fetch_kline_closes", fake_klines)
    monkeypatch.setattr(
        monitor_engine,
        "fetch_realtime_quotes",
        lambda _syms: {
            "sz002555": QuoteResult(
                symbol="sz002555", code="002555", name="三七互娱", price=14.47,
                prev_close=14.60, change_pct=-0.89, timestamp="", source="tencent",
            ),
            "sz000937": QuoteResult(
                symbol="sz000937", code="000937", name="冀中能源", price=3.90,
                prev_close=3.92, change_pct=-0.51, timestamp="", source="tencent",
            ),
        },
    )

    res = monitor_engine.run_price_poll(force=True, trigger_label="test")
    assert res["alerts"] == 2
    assert len(push_calls) == 1
    body = push_calls[0]["content"]
    assert "【持续低于阈值】三七互娱（002555）：现价 14.47（MA120的 84.3%）；MA120 17.17" in body
    assert "【再次触发】冀中能源（000937）：现价 3.90（MA120的 87.8%）；MA120 4.44" in body


def test_sqlite_legacy_price_monitors_migration():
    with engine.begin() as conn:
        conn.execute(text("DROP TABLE IF EXISTS price_monitors"))
        conn.execute(
            text(
                """
                CREATE TABLE price_monitors (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code VARCHAR(16) NOT NULL,
                    symbol VARCHAR(16) NOT NULL,
                    name VARCHAR(128) NOT NULL,
                    target_price FLOAT NOT NULL,
                    direction VARCHAR(16) NOT NULL,
                    enabled BOOLEAN NOT NULL DEFAULT 1,
                    cooldown_mode VARCHAR(32) NOT NULL DEFAULT 'cooldown',
                    cooldown_minutes INTEGER NOT NULL DEFAULT 60,
                    is_locked BOOLEAN NOT NULL DEFAULT 0,
                    last_triggered_at DATETIME,
                    last_price FLOAT,
                    last_change_pct FLOAT,
                    last_status VARCHAR(32) NOT NULL DEFAULT 'pending',
                    last_error TEXT,
                    last_updated_at DATETIME,
                    created_at DATETIME NOT NULL
                )
                """
            )
        )
    init_db()
    with engine.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(price_monitors)")).fetchall()}
    assert {"ma_period", "ma_ratio_threshold", "last_ma120", "last_trigger_price", "last_ma_diff_pct"}.issubset(cols)


def test_kline_cache_shared_between_ma120_and_rsi(monkeypatch):
    calls = 0

    def fake_tencent_klines(symbol, timeframe, count=150):
        nonlocal calls
        calls += 1
        return [(f"2026{(i // 30) + 1:02d}{(i % 28) + 1:02d}", 100.0 + i * 0.1) for i in range(160)]

    monkeypatch.setattr(kline_provider, "_fetch_tencent_klines", fake_tencent_klines)

    closes1, src1 = kline_provider.fetch_kline_closes("sh600519", "1d", live_price=120.0, count=160)
    closes2, src2 = kline_provider.fetch_kline_closes("sh600519", "1d", live_price=120.0, count=150)
    assert calls == 1
    assert src1 == "tencent_kline" and src2 == "tencent_kline"
    assert len(closes1) == len(closes2)


def test_init_db_and_sync_all_backfill_existing_ma120_to_rsi():
    with session_scope() as db:
        db.add(
            PriceMonitor(
                code="000858",
                symbol="sz000858",
                name="五粮液",
                ma_period=120,
                ma_ratio_threshold=0.88,
                cooldown_mode="cooldown",
                cooldown_minutes=90,
                created_at=now_bj(),
            )
        )
    with session_scope() as db:
        added = sync_all_ma120_to_rsi(db, compute_initial=False)
        assert added == 1
        rsi = db.query(RsiMonitor).filter(RsiMonitor.symbol == "sz000858").first()
        assert rsi is not None
        assert rsi.synced_from_ma120 is True
        assert rsi.cooldown_minutes == 90
