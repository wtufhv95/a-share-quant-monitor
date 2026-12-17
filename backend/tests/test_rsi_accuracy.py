from __future__ import annotations

from datetime import datetime

from app.services.kline_provider import current_bar_key, merge_realtime_price_into_bars
from app.services.rsi_calculator import calculate_wilder_rsi


def _manual_wilder_rsi6(closes: list[float]) -> float:
    """Reference manual Wilder RSI(6) recurrence matching Tonghuashun/TDX."""
    alpha = 1.0 / 6.0
    diffs = [closes[i] - closes[i - 1] for i in range(1, len(closes))]
    ups = [max(0.0, d) for d in diffs]
    downs = [max(0.0, -d) for d in diffs]

    sma_up = ups[0]
    sma_down = downs[0]
    for u, d in zip(ups[1:], downs[1:]):
        sma_up = alpha * u + (1.0 - alpha) * sma_up
        sma_down = alpha * d + (1.0 - alpha) * sma_down
    return round(100.0 * sma_up / (sma_up + sma_down), 2)


def test_rsi6_matches_wilder_reference():
    closes = [10.0, 10.5, 10.2, 10.8, 11.0, 10.7, 11.3, 11.9, 11.5, 12.1, 11.8, 12.4]
    assert calculate_wilder_rsi(closes, period=6) == _manual_wilder_rsi6(closes)


def test_rsi6_edge_cases():
    assert calculate_wilder_rsi([10.0, 10.1, 10.2], period=6) is None
    assert calculate_wilder_rsi([10 + i * 0.2 for i in range(20)], period=6) == 100.0
    assert calculate_wilder_rsi([20 - i * 0.2 for i in range(20)], period=6) == 0.0
    assert calculate_wilder_rsi([10.0] * 15, period=6) == 50.0


def test_current_bar_key_buckets():
    assert current_bar_key("1d", datetime(2026, 12, 17, 10, 0)) == "20261217"
    assert current_bar_key("1d", datetime(2026, 12, 19, 10, 0)) is None  # Saturday
    assert current_bar_key("15m", datetime(2026, 12, 17, 14, 23)) == "202612171430"
    assert current_bar_key("60m", datetime(2026, 12, 17, 14, 23)) == "202612171500"
    assert current_bar_key("60m", datetime(2026, 12, 17, 10, 15)) == "202612171030"
    assert current_bar_key("60m", datetime(2026, 12, 17, 12, 0)) == "202612171130"


def test_merge_realtime_price_overwrite_and_append():
    bars_daily = [("20261216", 100.0), ("20261217", 101.0)]
    merged = merge_realtime_price_into_bars(bars_daily, "1d", 103.5, dt=datetime(2026, 12, 17, 14, 25))
    assert merged == [100.0, 103.5]

    bars_prev = [("20261215", 99.0), ("20261216", 100.0)]
    merged_append = merge_realtime_price_into_bars(bars_prev, "1d", 102.0, dt=datetime(2026, 12, 17, 14, 25))
    assert merged_append == [99.0, 100.0, 102.0]

    bars_15m = [("202612171415", 10.1), ("202612171430", 10.2)]
    merged_15m = merge_realtime_price_into_bars(bars_15m, "15m", 10.5, dt=datetime(2026, 12, 17, 14, 28))
    assert merged_15m == [10.1, 10.5]
