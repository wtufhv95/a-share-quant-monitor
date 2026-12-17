from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from app.services.kline_provider import fetch_kline_closes, get_last_kline_bar_date
from app.time_utils import now_bj


@dataclass
class MaSnapshot:
    ma_value: float
    trigger_price: float
    diff_pct: float
    kline_source: str
    last_bar_date: str


def calculate_sma(closes: Sequence[float], period: int = 120) -> float | None:
    """Compute simple moving average (SMA) over the trailing `period` closes."""
    valid = [float(x) for x in closes if x is not None and math.isfinite(float(x)) and float(x) > 0]
    if len(valid) < period:
        return None
    window = valid[-period:]
    return round(sum(window) / float(period), 4)


def fetch_ma_snapshot(
    symbol: str,
    live_price: float,
    *,
    ma_period: int = 120,
    ratio: float = 0.88,
    dt: datetime | None = None,
) -> MaSnapshot:
    """Fetch 1d K-line closes, stitch live price into today's bar, and compute MA & trigger price."""
    bar_count = max(160, ma_period + 40)
    closes, kline_src = fetch_kline_closes(
        symbol,
        "1d",
        live_price=live_price,
        count=bar_count,
        dt=dt,
    )
    ma_val = calculate_sma(closes, period=ma_period)
    if ma_val is None:
        raise RuntimeError(f"日线 K 线样本不足 {ma_period} 根 (当前 {len(closes)} 根)，无法计算 MA{ma_period}")

    trigger_price = round(ma_val * ratio, 4)
    diff_pct = round(((live_price - ma_val) / ma_val) * 100.0, 2)
    last_bar_date = get_last_kline_bar_date(symbol, "1d") or (dt or now_bj()).strftime("%Y-%m-%d")
    return MaSnapshot(
        ma_value=ma_val,
        trigger_price=trigger_price,
        diff_pct=diff_pct,
        kline_source=kline_src,
        last_bar_date=last_bar_date,
    )
