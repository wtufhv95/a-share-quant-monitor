from __future__ import annotations

from typing import Sequence

import pandas as pd


def calculate_wilder_rsi(closes: Sequence[float], period: int = 6) -> float | None:
    """Compute Wilder-smoothed RSI aligned with Tonghuashun / TDX formula.

    Formula:
        diff = close.diff(1)
        up = diff.clip(lower=0)
        down = (-diff).clip(lower=0)
        sma_up = up.ewm(alpha=1/period, adjust=False).mean()
        sma_down = down.ewm(alpha=1/period, adjust=False).mean()
        RSI = 100 * sma_up / (sma_up + sma_down)
    """
    if len(closes) < period + 1:
        return None

    series = pd.Series(list(closes), dtype="float64")
    if series.isna().any():
        series = series.dropna()
        if len(series) < period + 1:
            return None

    diff = series.diff(1)
    up = diff.clip(lower=0.0)
    down = (-diff).clip(lower=0.0)

    alpha = 1.0 / float(period)
    sma_up = up.ewm(alpha=alpha, adjust=False).mean()
    sma_down = down.ewm(alpha=alpha, adjust=False).mean()

    last_up = float(sma_up.iloc[-1])
    last_down = float(sma_down.iloc[-1])
    denom = last_up + last_down
    if denom <= 0.0:
        return 50.0

    rsi = 100.0 * last_up / denom
    return round(max(0.0, min(100.0, rsi)), 2)
