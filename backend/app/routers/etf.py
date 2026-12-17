from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_auth
from app.database import get_db
from app.models import EtfMonitor, SystemSetting
from app.schemas import EtfMonitorCreate, EtfMonitorOut, EtfMonitorUpdate
from app.services.monitor_engine import reset_all_monitor_locks, run_etf_poll
from app.services.quote_provider import fetch_realtime_quotes, resolve_etf_iopv
from app.services.symbol_resolver import is_qdii_hint, normalize_code_and_symbol
from app.time_utils import now_bj

router = APIRouter(prefix="/api/etf", tags=["etf"], dependencies=[Depends(require_auth)])


@router.get("", response_model=list[EtfMonitorOut])
def list_etf_monitors(db: Session = Depends(get_db)) -> list[EtfMonitor]:
    return db.query(EtfMonitor).order_by(EtfMonitor.id.desc()).all()


@router.post("", response_model=EtfMonitorOut, status_code=201)
def create_etf_monitor(payload: EtfMonitorCreate, db: Session = Depends(get_db)) -> EtfMonitor:
    try:
        clean_code, symbol = normalize_code_and_symbol(payload.code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if db.query(EtfMonitor).filter(EtfMonitor.code == clean_code).first():
        raise HTTPException(status_code=409, detail=f"ETF {clean_code} 已在监控列表中")

    quotes = fetch_realtime_quotes([symbol])
    quote = quotes.get(symbol)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"未能识别或拉取 {symbol} 的实时行情")

    now = now_bj()
    qdii_flag = payload.is_qdii if payload.is_qdii is not None else is_qdii_hint(clean_code, quote.name)

    sys_cfg = db.get(SystemSetting, 1)
    iopv_res = resolve_etf_iopv(
        symbol=symbol,
        code=clean_code,
        quote=quote,
        jisilu_cookie=(sys_cfg.jisilu_cookie if sys_cfg else ""),
    )

    eff_iopv = iopv_res.iopv or payload.manual_iopv
    eff_src = iopv_res.source or ("manual_fallback" if payload.manual_iopv else None)
    premium = (
        round(((quote.price - eff_iopv) / eff_iopv) * 100.0, 2)
        if (quote.price > 0 and eff_iopv and eff_iopv > 0)
        else None
    )

    item = EtfMonitor(
        code=clean_code,
        symbol=symbol,
        name=quote.name,
        is_qdii=qdii_flag,
        enabled=payload.enabled,
        high_premium_threshold=payload.high_premium_threshold,
        low_premium_threshold=payload.low_premium_threshold,
        manual_iopv=payload.manual_iopv,
        manual_iopv_updated_at=now if payload.manual_iopv else None,
        cooldown_mode=payload.cooldown_mode,
        cooldown_minutes=payload.cooldown_minutes,
        last_price=quote.price if quote.price > 0 else None,
        last_change_pct=quote.change_pct,
        last_iopv=eff_iopv,
        last_iopv_source=eff_src,
        last_premium_rate=premium,
        last_status="ok" if iopv_res.iopv else ("fallback" if payload.manual_iopv else "pending"),
        last_updated_at=now,
        created_at=now,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@router.put("/{monitor_id}", response_model=EtfMonitorOut)
def update_etf_monitor(
    monitor_id: int,
    payload: EtfMonitorUpdate,
    db: Session = Depends(get_db),
) -> EtfMonitor:
    item = db.get(EtfMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")

    data = payload.model_dump(exclude_unset=True)
    clear_manual = data.pop("clear_manual_iopv", False)

    new_high = data.get("high_premium_threshold", item.high_premium_threshold)
    new_low = data.get("low_premium_threshold", item.low_premium_threshold)
    if new_high is not None and new_low is not None and new_low >= new_high:
        raise HTTPException(status_code=400, detail="溢价率下限必须小于溢价率上限")

    for field, val in data.items():
        setattr(item, field, val)

    if clear_manual:
        item.manual_iopv = None
        item.manual_iopv_updated_at = None
    elif "manual_iopv" in data and data["manual_iopv"] is not None:
        item.manual_iopv_updated_at = now_bj()

    db.commit()
    db.refresh(item)
    return item


@router.post("/reset-all")
def reset_all_etf_locks(db: Session = Depends(get_db)) -> dict:
    return {"ok": True, "reset": reset_all_monitor_locks(db, EtfMonitor)}


@router.post("/{monitor_id}/reset-lock", response_model=EtfMonitorOut)
def reset_etf_lock(monitor_id: int, db: Session = Depends(get_db)) -> EtfMonitor:
    item = db.get(EtfMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")
    item.is_locked = False
    item.last_triggered_at = None
    db.commit()
    db.refresh(item)
    return item


@router.post("/refresh")
def refresh_etf_monitors() -> dict:
    return {"ok": True, "result": run_etf_poll(force=True, trigger_label="manual")}


@router.delete("/{monitor_id}")
def delete_etf_monitor(monitor_id: int, db: Session = Depends(get_db)) -> dict:
    item = db.get(EtfMonitor, monitor_id)
    if item is None:
        raise HTTPException(status_code=404, detail="监控记录不存在")
    db.delete(item)
    db.commit()
    return {"ok": True}
