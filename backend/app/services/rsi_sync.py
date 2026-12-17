from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import PriceMonitor, RsiMonitor
from app.services.kline_provider import fetch_kline_closes
from app.services.rsi_calculator import calculate_wilder_rsi
from app.time_utils import now_bj


def ensure_rsi_for_price_monitor(
    db: Session,
    pm: PriceMonitor,
    *,
    compute_initial: bool = False,
) -> tuple[RsiMonitor, bool]:
    """Reuse an MA120-monitored stock in RSI(6) monitoring if not already tracked."""
    existing = db.query(RsiMonitor).filter(RsiMonitor.symbol == pm.symbol).first()
    if existing is not None:
        return existing, False

    now = now_bj()
    rsi_val = None
    kline_src = None
    last_status = "pending"
    last_err = None

    if compute_initial:
        try:
            closes, kline_src = fetch_kline_closes(
                pm.symbol,
                "1d",
                live_price=pm.last_price,
                count=160,
                dt=now,
            )
            rsi_val = calculate_wilder_rsi(closes, period=6)
            if rsi_val is not None:
                last_status = "ok"
        except Exception as exc:
            last_status = "error"
            last_err = str(exc)

    item = RsiMonitor(
        code=pm.code,
        symbol=pm.symbol,
        name=pm.name,
        timeframe="1d",
        oversold_threshold=20.0,
        overbought_threshold=80.0,
        synced_from_ma120=True,
        enabled=True,
        cooldown_mode=pm.cooldown_mode,
        cooldown_minutes=pm.cooldown_minutes,
        last_price=pm.last_price,
        last_change_pct=pm.last_change_pct,
        last_rsi6=rsi_val,
        last_kline_source=kline_src,
        last_status=last_status,
        last_error=last_err,
        last_updated_at=now if compute_initial else pm.last_updated_at,
        created_at=now,
    )
    db.add(item)
    db.flush()
    return item, True


def sync_all_ma120_to_rsi(db: Session, *, compute_initial: bool = False) -> int:
    """Backfill any MA120 stocks missing in RSI(6) monitoring."""
    added = 0
    for pm in db.query(PriceMonitor).order_by(PriceMonitor.id.asc()).all():
        _, created = ensure_rsi_for_price_monitor(db, pm, compute_initial=compute_initial)
        if created:
            added += 1
    return added


def remove_synced_rsi_for_symbol(db: Session, symbol: str) -> int:
    """Remove RSI monitor entries auto-synced from MA120 when the MA120 monitor is deleted."""
    return (
        db.query(RsiMonitor)
        .filter(RsiMonitor.symbol == symbol, RsiMonitor.synced_from_ma120.is_(True))
        .delete(synchronize_session=False)
    )
