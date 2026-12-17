from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_auth
from app.database import get_db
from app.models import PriceMonitor
from app.schemas import PriceMonitorCreate, PriceMonitorOut, PriceMonitorUpdate
from app.services.ma_calculator import fetch_ma_snapshot
from app.services.monitor_engine import reset_all_monitor_locks, run_price_poll
from app.services.quote_provider import fetch_realtime_quotes
from app.services.rsi_sync import ensure_rsi_for_price_monitor, remove_synced_rsi_for_symbol
from app.services.symbol_resolver import normalize_code_and_symbol
from app.time_utils import now_bj

router = APIRouter(prefix="/api/price", tags=["price"], dependencies=[Depends(require_auth)])


@router.get("", response_model=list[PriceMonitorOut])
def list_price_monitors(db: Session = Depends(get_db)) -> list[PriceMonitor]:
    return db.query(PriceMonitor).order_by(PriceMonitor.id.desc()).all()


@router.post("", response_model=PriceMonitorOut, status_code=201)
def create_price_monitor(payload: PriceMonitorCreate, db: Session = Depends(get_db)) -> PriceMonitor:
    try:
        clean_code, symbol = normalize_code_and_symbol(payload.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if db.query(PriceMonitor).filter(PriceMonitor.symbol == symbol).first():
        raise HTTPException(status_code=409, detail=f"{symbol} 已在 MA120 监控列表中")

    quotes = fetch_realtime_quotes([symbol])
    quote = quotes.get(symbol)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"未能识别或拉取 {symbol} 的实时行情")

    now = now_bj()
    live_price = quote.price if quote.price > 0 else quote.prev_close
    ma120_val = None
    trigger_price = None
    diff_pct = None
    kline_src = None
    kline_date = None
    last_status = "pending"
    last_err = None

    if live_price > 0:
        try:
            snap = fetch_ma_snapshot(
                symbol,
                live_price,
                ma_period=payload.ma_period,
                ratio=payload.ma_ratio_threshold,
                dt=now,
            )
            ma120_val = snap.ma_value
            trigger_price = snap.trigger_price
            diff_pct = snap.diff_pct
            kline_src = snap.kline_source
            kline_date = snap.last_bar_date
            last_status = "ok"
        except Exception as exc:
            last_status = "error"
            last_err = str(exc)

    item = PriceMonitor(
        code=clean_code,
        symbol=symbol,
        name=quote.name,
        ma_period=payload.ma_period,
        ma_ratio_threshold=payload.ma_ratio_threshold,
        target_price=trigger_price or 0.0,
        direction="below",
        enabled=payload.enabled,
        cooldown_mode=payload.cooldown_mode,
        cooldown_minutes=payload.cooldown_minutes,
        last_price=quote.price if quote.price > 0 else None,
        last_change_pct=quote.change_pct,
        last_ma120=ma120_val,
        last_trigger_price=trigger_price,
        last_ma_diff_pct=diff_pct,
        last_kline_source=kline_src,
        last_kline_date=kline_date,
        last_status=last_status,
        last_error=last_err,
        last_updated_at=now,
        created_at=now,
    )
    db.add(item)
    db.flush()
    # Directly reuse MA120 stock in RSI(6) monitoring (reuses cached K-line when available)
    ensure_rsi_for_price_monitor(db, item, compute_initial=(last_status == "ok"))
    db.commit()
    db.refresh(item)
    return item


@router.put("/{monitor_id}", response_model=PriceMonitorOut)
def update_price_monitor(
    monitor_id: int,
    payload: PriceMonitorUpdate,
    db: Session = Depends(get_db),
) -> PriceMonitor:
    item = db.get(PriceMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")

    data = payload.model_dump(exclude_unset=True)
    for field, val in data.items():
        setattr(item, field, val)

    if "ma_ratio_threshold" in data and item.last_ma120 and item.last_ma120 > 0:
        item.last_trigger_price = round(item.last_ma120 * item.ma_ratio_threshold, 4)
        item.target_price = item.last_trigger_price

    db.commit()
    db.refresh(item)
    return item


@router.post("/reset-all")
def reset_all_price_locks(db: Session = Depends(get_db)) -> dict:
    return {"ok": True, "reset": reset_all_monitor_locks(db, PriceMonitor)}


@router.post("/{monitor_id}/reset-lock", response_model=PriceMonitorOut)
def reset_price_lock(monitor_id: int, db: Session = Depends(get_db)) -> PriceMonitor:
    item = db.get(PriceMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")
    item.is_locked = False
    item.last_triggered_at = None
    item.was_below_threshold = False
    db.commit()
    db.refresh(item)
    return item


@router.post("/refresh")
def refresh_price_monitors() -> dict:
    return {"ok": True, "result": run_price_poll(force=True, trigger_label="manual")}


@router.delete("/{monitor_id}")
def delete_price_monitor(monitor_id: int, db: Session = Depends(get_db)) -> dict:
    item = db.get(PriceMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")
    symbol = item.symbol
    db.delete(item)
    remove_synced_rsi_for_symbol(db, symbol)
    db.commit()
    return {"ok": True}
