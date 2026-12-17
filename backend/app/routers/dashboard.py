from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.auth import require_auth
from app.database import get_db
from app.models import EtfMonitor, PriceMonitor, PushLog, RsiMonitor, RunLog, SystemSetting
from app.schemas import DashboardSummaryOut, SymbolLookupResponse
from app.services.ma_calculator import fetch_ma_snapshot
from app.services.market_hours import get_trading_session_status
from app.services.monitor_engine import run_all_now
from app.services.quote_provider import fetch_realtime_quotes, resolve_etf_iopv
from app.services.symbol_resolver import is_etf_code, is_qdii_hint, normalize_code_and_symbol
from app.time_utils import format_bj, now_bj

router = APIRouter(prefix="/api", tags=["dashboard"], dependencies=[Depends(require_auth)])


@router.get("/dashboard/summary", response_model=DashboardSummaryOut)
def get_dashboard_summary(db: Session = Depends(get_db)) -> DashboardSummaryOut:
    now = now_bj()
    in_session, session_label = get_trading_session_status(now)
    sys_cfg = db.get(SystemSetting, 1)

    etf_count = db.query(EtfMonitor).count()
    price_count = db.query(PriceMonitor).count()
    rsi_count = db.query(RsiMonitor).count()

    locked_count = (
        db.query(EtfMonitor).filter(EtfMonitor.is_locked.is_(True)).count()
        + db.query(PriceMonitor).filter(PriceMonitor.is_locked.is_(True)).count()
        + db.query(RsiMonitor).filter(RsiMonitor.is_locked.is_(True)).count()
    )

    since_24h = now - timedelta(hours=24)
    push_success_24h = (
        db.query(PushLog).filter(PushLog.created_at >= since_24h, PushLog.status == "success").count()
    )
    push_failed_24h = (
        db.query(PushLog).filter(PushLog.created_at >= since_24h, PushLog.status == "failed").count()
    )

    last_log = db.query(RunLog).order_by(RunLog.id.desc()).first()

    return DashboardSummaryOut(
        server_time=format_bj(now) or "",
        is_trading_session=in_session,
        trading_session_label=session_label,
        ignore_trading_hours=bool(sys_cfg.ignore_trading_hours) if sys_cfg else False,
        etf_count=etf_count,
        price_count=price_count,
        rsi_count=rsi_count,
        locked_count=locked_count,
        push_success_24h=push_success_24h,
        push_failed_24h=push_failed_24h,
        last_heartbeat_at=last_log.created_at if last_log else None,
        last_heartbeat_msg=last_log.message if last_log else None,
    )


@router.post("/dashboard/refresh-all")
def refresh_all_monitors() -> dict:
    return {"ok": True, "results": run_all_now(trigger_label="manual")}


@router.get("/symbol/lookup", response_model=SymbolLookupResponse)
def lookup_symbol(
    code: str = Query(..., min_length=6, max_length=12),
    with_ma120: bool = Query(default=False),
    ratio: float = Query(default=0.88, gt=0.05, le=3.0),
    db: Session = Depends(get_db),
) -> SymbolLookupResponse:
    try:
        clean_code, symbol = normalize_code_and_symbol(code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    quotes = fetch_realtime_quotes([symbol])
    quote = quotes.get(symbol)
    if quote is None:
        raise HTTPException(status_code=404, detail=f"未查询到 {symbol} 的实时行情，请确认代码是否正确")

    etf_flag = is_etf_code(clean_code, quote.name)
    qdii_flag = is_qdii_hint(clean_code, quote.name)
    iopv_val = None
    iopv_src = None
    if etf_flag:
        sys_cfg = db.get(SystemSetting, 1)
        iopv_res = resolve_etf_iopv(
            symbol=symbol,
            code=clean_code,
            quote=quote,
            jisilu_cookie=(sys_cfg.jisilu_cookie if sys_cfg else ""),
        )
        iopv_val = iopv_res.iopv
        iopv_src = iopv_res.source

    display_price = quote.price if quote.price > 0 else quote.prev_close
    ma120_val = None
    ma_trigger_val = None
    kline_src = None
    if with_ma120 and display_price > 0:
        try:
            snap = fetch_ma_snapshot(symbol, display_price, ma_period=120, ratio=ratio)
            ma120_val = snap.ma_value
            ma_trigger_val = snap.trigger_price
            kline_src = snap.kline_source
        except Exception:
            pass

    return SymbolLookupResponse(
        code=clean_code,
        symbol=symbol,
        name=quote.name,
        price=display_price,
        prev_close=quote.prev_close,
        change_pct=quote.change_pct,
        is_etf=etf_flag,
        is_qdii_hint=qdii_flag,
        iopv=iopv_val,
        iopv_source=iopv_src,
        ma120=ma120_val,
        ma_trigger_price=ma_trigger_val,
        kline_source=kline_src,
    )
