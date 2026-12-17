from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_auth
from app.database import get_db
from app.models import RsiMonitor
from app.schemas import RsiMonitorCreate, RsiMonitorOut, RsiMonitorUpdate
from app.services.kline_provider import fetch_kline_closes
from app.services.monitor_engine import reset_all_monitor_locks, run_rsi_poll
from app.services.quote_provider import fetch_realtime_quotes
from app.services.rsi_calculator import calculate_wilder_rsi
from app.services.rsi_sync import sync_all_ma120_to_rsi
from app.services.symbol_resolver import normalize_code_and_symbol
from app.time_utils import now_bj

router = APIRouter(prefix="/api/rsi", tags=["rsi"], dependencies=[Depends(require_auth)])


@router.get("", response_model=list[RsiMonitorOut])
def list_rsi_monitors(db: Session = Depends(get_db)) -> list[RsiMonitor]:
    return db.query(RsiMonitor).order_by(RsiMonitor.id.desc()).all()


@router.post("", response_model=RsiMonitorOut, status_code=201)
def create_rsi_monitor(payload: RsiMonitorCreate, db: Session = Depends(get_db)) -> RsiMonitor:
    try:
        clean_code, symbol = normalize_code_and_symbol(payload.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    duplicate = (
        db.query(RsiMonitor)
        .filter(RsiMonitor.symbol == symbol, RsiMonitor.timeframe == payload.timeframe)
        .first()
    )
    if duplicate:
        raise HTTPException(status_code=409, detail=f"{symbol} [{payload.timeframe}] 已在 RSI 监控列表中")

    quotes = fetch_realtime_quotes([symbol])
    quote = quotes.get(symbol)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"未能识别或拉取 {symbol} 的实时行情")

    now = now_bj()
    live_price = quote.price if quote.price > 0 else None
    rsi_val = None
    kline_src = None
    last_status = "pending"
    last_err = None

    try:
        closes, kline_src = fetch_kline_closes(symbol, payload.timeframe, live_price=live_price, count=150, dt=now)
        rsi_val = calculate_wilder_rsi(closes, period=6)
        if rsi_val is not None:
            last_status = "ok"
    except Exception as exc:
        last_status = "error"
        last_err = str(exc)

    item = RsiMonitor(
        code=clean_code,
        symbol=symbol,
        name=quote.name,
        timeframe=payload.timeframe,
        oversold_threshold=payload.oversold_threshold,
        overbought_threshold=payload.overbought_threshold,
        enabled=payload.enabled,
        cooldown_mode=payload.cooldown_mode,
        cooldown_minutes=payload.cooldown_minutes,
        last_price=live_price,
        last_change_pct=quote.change_pct,
        last_rsi6=rsi_val,
        last_kline_source=kline_src,
        last_status=last_status,
        last_error=last_err,
        last_updated_at=now,
        created_at=now,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{monitor_id}", response_model=RsiMonitorOut)
def update_rsi_monitor(
    monitor_id: int,
    payload: RsiMonitorUpdate,
    db: Session = Depends(get_db),
) -> RsiMonitor:
    item = db.get(RsiMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")

    data = payload.model_dump(exclude_unset=True)
    new_tf = data.get("timeframe", item.timeframe)
    if new_tf != item.timeframe:
        conflict = (
            db.query(RsiMonitor)
            .filter(RsiMonitor.symbol == item.symbol, RsiMonitor.timeframe == new_tf, RsiMonitor.id != item.id)
            .first()
        )
        if conflict:
            raise HTTPException(status_code=409, detail=f"{item.symbol} [{new_tf}] 已存在")

    new_oversold = data.get("oversold_threshold", item.oversold_threshold)
    new_overbought = data.get("overbought_threshold", item.overbought_threshold)
    if new_oversold is None and new_overbought is None:
        raise HTTPException(status_code=400, detail="超卖阈值与超买阈值至少保留一项")
    if new_oversold is not None and new_overbought is not None and new_oversold >= new_overbought:
        raise HTTPException(status_code=400, detail="超卖阈值必须小于超买阈值")

    for field, val in data.items():
        setattr(item, field, val)

    db.commit()
    db.refresh(item)
    return item


@router.post("/reset-all")
def reset_all_rsi_locks(db: Session = Depends(get_db)) -> dict:
    return {"ok": True, "reset": reset_all_monitor_locks(db, RsiMonitor)}


@router.post("/{monitor_id}/reset-lock", response_model=RsiMonitorOut)
def reset_rsi_lock(monitor_id: int, db: Session = Depends(get_db)) -> RsiMonitor:
    item = db.get(RsiMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")
    item.is_locked = False
    item.last_triggered_at = None
    db.commit()
    db.refresh(item)
    return item


@router.post("/sync-from-ma120")
def sync_rsi_from_ma120(db: Session = Depends(get_db)) -> dict:
    added = sync_all_ma120_to_rsi(db, compute_initial=True)
    db.commit()
    return {"ok": True, "added": added}


@router.post("/refresh")
def refresh_rsi_monitors() -> dict:
    return {"ok": True, "result": run_rsi_poll(force=True, trigger_label="manual")}


@router.delete("/{monitor_id}")
def delete_rsi_monitor(monitor_id: int, db: Session = Depends(get_db)) -> dict:
    item = db.get(RsiMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")
    db.delete(item)
    db.commit()
    return {"ok": True}
