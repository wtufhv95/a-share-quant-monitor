from __future__ import annotations

import logging
import threading
import time
from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler
from sqlalchemy.orm import Session

from app.database import session_scope
from app.models import EtfMonitor, PriceMonitor, PushLog, RsiMonitor, RunLog, SystemSetting
from app.services.kline_provider import fetch_kline_closes, prefetch_kline_cache
from app.services.ma_calculator import MaSnapshot, fetch_ma_snapshot
from app.services.magicpush import send_magicpush
from app.services.market_hours import get_trading_session_status
from app.services.quote_provider import QuoteResult, fetch_realtime_quotes, resolve_etf_iopv
from app.services.rsi_calculator import calculate_wilder_rsi
from app.services.symbol_resolver import is_etf_code
from app.time_utils import format_bj, now_bj

logger = logging.getLogger(__name__)

_etf_lock = threading.Lock()
_price_lock = threading.Lock()
_rsi_lock = threading.Lock()


def add_run_log(
    db: Session,
    *,
    job_type: str,
    level: str,
    message: str,
    symbol: str | None = None,
    source: str | None = None,
    duration_ms: int | None = None,
) -> None:
    db.add(
        RunLog(
            job_type=job_type,
            level=level,
            symbol=symbol,
            source=source,
            message=message,
            duration_ms=duration_ms,
            created_at=now_bj(),
        )
    )


def can_trigger_alert(item: EtfMonitor | PriceMonitor | RsiMonitor, now: datetime) -> bool:
    """Evaluate anti-spam lock and cooldown rules."""
    if item.is_locked:
        return False
    if item.cooldown_mode == "cooldown" and item.last_triggered_at is not None:
        elapsed = (now - item.last_triggered_at).total_seconds()
        if elapsed < item.cooldown_minutes * 60:
            return False
    return True


def _mark_triggered(item: EtfMonitor | PriceMonitor | RsiMonitor, now: datetime, push_ok: bool) -> None:
    if not push_ok:
        return
    item.last_triggered_at = now
    if item.cooldown_mode == "lock_once":
        item.is_locked = True


def reset_all_monitor_locks(db: Session, model_cls) -> int:
    """Clear lock and cooldown state for all rows of a monitor table."""
    values = {"is_locked": False, "last_triggered_at": None}
    if hasattr(model_cls, "was_below_threshold"):
        values["was_below_threshold"] = False
    count = db.query(model_cls).update(values, synchronize_session=False)
    db.commit()
    return int(count)


def _should_run_job(db: Session, force: bool) -> tuple[bool, SystemSetting, str]:
    sys_cfg = db.get(SystemSetting, 1)
    assert sys_cfg is not None
    in_session, session_label = get_trading_session_status()
    if force or sys_cfg.ignore_trading_hours or in_session:
        return True, sys_cfg, session_label
    return False, sys_cfg, session_label


def run_etf_poll(*, force: bool = False, trigger_label: str = "scheduler") -> dict:
    """Poll all enabled ETF monitors, compute live IOPV & premium rate, and push alerts."""
    if not _etf_lock.acquire(blocking=False):
        return {"skipped": True, "reason": "ETF 轮询正在执行中"}

    started = time.perf_counter()
    now = now_bj()
    try:
        with session_scope() as db:
            should_run, sys_cfg, session_label = _should_run_job(db, force)
            if not should_run:
                return {"skipped": True, "reason": session_label}

            monitors = db.query(EtfMonitor).filter(EtfMonitor.enabled.is_(True)).all()
            if not monitors:
                add_run_log(db, job_type="etf", level="INFO", message=f"[{trigger_label}] ETF 监控列表为空，心跳正常")
                return {"processed": 0, "alerts": 0}

            symbols = [m.symbol for m in monitors]
            quotes = fetch_realtime_quotes(symbols)
            alerts_sent = 0
            errors_count = 0
            source_hits: dict[str, int] = {}

            for m in monitors:
                try:
                    quote: QuoteResult | None = quotes.get(m.symbol)
                    if quote is None:
                        raise RuntimeError(f"未能获取 {m.symbol} 实时成交价")

                    m.last_change_pct = quote.change_pct
                    if quote.price > 0:
                        m.last_price = quote.price
                    else:
                        m.last_status = "error"
                        m.last_error = "当前尚无有效成交价(集合竞价或停牌)"
                        m.last_updated_at = now
                        continue

                    iopv_res = resolve_etf_iopv(
                        symbol=m.symbol,
                        code=m.code,
                        quote=quote,
                        jisilu_cookie=sys_cfg.jisilu_cookie or "",
                        all_etf_symbols=symbols,
                    )

                    effective_iopv = iopv_res.iopv
                    effective_source = iopv_res.source
                    used_manual_fallback = False

                    if effective_iopv is None:
                        if m.manual_iopv and m.manual_iopv > 0:
                            effective_iopv = m.manual_iopv
                            effective_source = "manual_fallback"
                            used_manual_fallback = True
                        else:
                            err_msg = " | ".join(iopv_res.errors[-2:]) if iopv_res.errors else "IOPV 获取失败"
                            raise RuntimeError(err_msg)

                    premium_rate = round(((m.last_price - effective_iopv) / effective_iopv) * 100.0, 2)
                    m.last_iopv = effective_iopv
                    m.last_iopv_source = effective_source
                    m.last_premium_rate = premium_rate
                    m.last_updated_at = now
                    m.last_status = "fallback" if used_manual_fallback else "ok"
                    m.last_error = ("; ".join(iopv_res.errors[-1:])) if used_manual_fallback else None

                    source_hits[effective_source or "unknown"] = source_hits.get(effective_source or "unknown", 0) + 1

                    # Notify if manual fallback was invoked (throttled to once per 30 mins per ETF)
                    if used_manual_fallback:
                        add_run_log(
                            db,
                            job_type="etf",
                            level="WARN",
                            symbol=m.symbol,
                            source="manual_fallback",
                            message=f"{m.name}({m.code}) 外部 IOPV 全线受阻，已回退使用人工兜底净值 {effective_iopv:.4f}",
                        )
                        can_warn_fallback = (
                            m.last_fallback_alert_at is None
                            or (now - m.last_fallback_alert_at).total_seconds() >= 1800
                        )
                        if can_warn_fallback:
                            fb_log = send_magicpush(
                                db,
                                channel_key="etf_premium",
                                monitor_type="system",
                                monitor_id=m.id,
                                symbol=m.symbol,
                                title=f"[通道异常] {m.name}({m.code}) 已启用人工兜底 IOPV",
                                content=(
                                    f"标的: {m.name} ({m.symbol})\n"
                                    f"状态: 外部实时 IOPV 接口暂不可用，已切换人工校准净值\n"
                                    f"兜底 IOPV: {effective_iopv:.4f}\n"
                                    f"最新价: {m.last_price:.4f}\n"
                                    f"估算溢价率: {premium_rate:+.2f}%\n"
                                    f"时间: {format_bj(now)}"
                                ),
                            )
                            if fb_log.status == "success":
                                m.last_fallback_alert_at = now

                    # Check alert thresholds
                    reasons: list[str] = []
                    if m.high_premium_threshold is not None and premium_rate >= m.high_premium_threshold:
                        reasons.append(f"溢价率 {premium_rate:+.2f}% 达到上限 {m.high_premium_threshold:+.2f}%")
                    if m.low_premium_threshold is not None and premium_rate <= m.low_premium_threshold:
                        reasons.append(f"溢价率 {premium_rate:+.2f}% 低于下限 {m.low_premium_threshold:+.2f}%")

                    if reasons and can_trigger_alert(m, now):
                        reason_text = "；".join(reasons)
                        push_log = send_magicpush(
                            db,
                            channel_key="etf_premium",
                            monitor_type="etf",
                            monitor_id=m.id,
                            symbol=m.symbol,
                            title=f"[ETF溢价预警] {m.name}({m.code}) {premium_rate:+.2f}%",
                            content=(
                                f"标的: {m.name} ({m.symbol})\n"
                                f"触发条件: {reason_text}\n"
                                f"最新成交价: {m.last_price:.4f} ({m.last_change_pct:+.2f}%)\n"
                                f"实时 IOPV: {effective_iopv:.4f} (来源: {effective_source})\n"
                                f"实时溢价率: {premium_rate:+.2f}%\n"
                                f"触发时间: {format_bj(now)}"
                            ),
                        )
                        _mark_triggered(m, now, push_log.status == "success")
                        if push_log.status == "success":
                            alerts_sent += 1
                except Exception as exc:
                    errors_count += 1
                    m.last_status = "error"
                    m.last_error = str(exc)
                    m.last_updated_at = now
                    add_run_log(
                        db,
                        job_type="etf",
                        level="ERROR",
                        symbol=m.symbol,
                        message=f"{m.name}({m.code}) 抓取异常: {exc}",
                    )

            duration_ms = int((time.perf_counter() - started) * 1000)
            hit_summary = ", ".join(f"{k}:{v}" for k, v in source_hits.items()) or "无"
            add_run_log(
                db,
                job_type="etf",
                level="WARN" if errors_count else "INFO",
                source=hit_summary,
                duration_ms=duration_ms,
                message=(
                    f"[{trigger_label}] ETF 巡检完成: 共 {len(monitors)} 只, "
                    f"数据源命中[{hit_summary}], 触发推送 {alerts_sent} 次, 异常 {errors_count} 只"
                ),
            )
            return {"processed": len(monitors), "alerts": alerts_sent, "errors": errors_count}
    finally:
        _etf_lock.release()


def _format_ma_price(val: float, code: str, name: str) -> str:
    return f"{val:.3f}" if is_etf_code(code, name) else f"{val:.2f}"


def _build_ma120_digest_message(
    now: datetime,
    entries: list[tuple[PriceMonitor, float, MaSnapshot, str]],
) -> tuple[str, str]:
    """Build consolidated MA120 push notification matching user's preferred format."""
    ratios = {round(m.ma_ratio_threshold or 0.88, 4) for m, _, _, _ in entries}
    ratio_cond = f"{next(iter(ratios)):.2f}" if len(ratios) == 1 else "自定义比例"

    lines: list[str] = [
        f"巡检时间：{format_bj(now)}（北京时间）",
        f"条件：股价 ≤ MA120 × {ratio_cond}",
        "",
    ]

    for m, price, snap, status_tag in entries:
        ratio = m.ma_ratio_threshold or 0.88
        pct_of_ma = (price / snap.ma_value) * 100.0
        ratio_pct = ratio * 100.0
        p_str = _format_ma_price(price, m.code, m.name)
        ma_str = _format_ma_price(snap.ma_value, m.code, m.name)
        trig_str = _format_ma_price(snap.trigger_price, m.code, m.name)
        lines.append(
            f"- 【{status_tag}】{m.name}（{m.code}）："
            f"现价 {p_str}（MA120的 {pct_of_ma:.1f}%）；"
            f"MA120 {ma_str}；"
            f"触发线 {trig_str}（{ratio_pct:.1f}%）；"
            f"MA数据至 {snap.last_bar_date}"
        )

    lines.extend([
        "",
        "行情来源：公开实时行情与复权日线。仅供监控参考，不构成投资建议。",
    ])
    title = f"[MA120预警] {len(entries)}只标的跌破触发线"
    return title, "\n".join(lines)


def run_price_poll(*, force: bool = False, trigger_label: str = "scheduler") -> dict:
    """Poll all enabled MA120 monitors, update live prices & MA120 even when locked, and push consolidated alerts."""
    if not _price_lock.acquire(blocking=False):
        return {"skipped": True, "reason": "MA120 轮询正在执行中"}

    started = time.perf_counter()
    now = now_bj()
    try:
        with session_scope() as db:
            should_run, _sys_cfg, session_label = _should_run_job(db, force)
            if not should_run:
                return {"skipped": True, "reason": session_label}

            monitors = db.query(PriceMonitor).filter(PriceMonitor.enabled.is_(True)).all()
            if not monitors:
                add_run_log(db, job_type="price", level="INFO", message=f"[{trigger_label}] MA120 监控列表为空，心跳正常")
                return {"processed": 0, "alerts": 0}

            symbols = list(dict.fromkeys(m.symbol for m in monitors))
            quotes = fetch_realtime_quotes(symbols)
            prefetch_kline_cache([(m.symbol, "1d", max(160, (m.ma_period or 120) + 40)) for m in monitors])
            alerts_sent = 0
            errors_count = 0
            source_hits: dict[str, int] = {}
            triggered_entries: list[tuple[PriceMonitor, float, MaSnapshot, str]] = []

            for m in monitors:
                try:
                    quote = quotes.get(m.symbol)
                    if quote is None:
                        raise RuntimeError(f"未能获取 {m.symbol} 实时行情")

                    m.last_change_pct = quote.change_pct
                    if quote.price <= 0:
                        m.last_status = "error"
                        m.last_error = "当前尚无有效成交价(集合竞价或停牌)"
                        m.last_updated_at = now
                        continue

                    # Always refresh market & MA120 display fields regardless of lock/cooldown status
                    m.last_price = quote.price
                    period = m.ma_period or 120
                    ratio = m.ma_ratio_threshold or 0.88
                    snap = fetch_ma_snapshot(m.symbol, quote.price, ma_period=period, ratio=ratio, dt=now)

                    m.last_ma120 = snap.ma_value
                    m.last_trigger_price = snap.trigger_price
                    m.target_price = snap.trigger_price
                    m.direction = "below"
                    m.last_ma_diff_pct = snap.diff_pct
                    m.last_kline_source = snap.kline_source
                    m.last_kline_date = snap.last_bar_date
                    m.last_status = "ok"
                    m.last_error = None
                    m.last_updated_at = now
                    source_hits[snap.kline_source] = source_hits.get(snap.kline_source, 0) + 1

                    prev_was_below = bool(m.was_below_threshold)
                    is_below_now = quote.price <= snap.trigger_price
                    m.was_below_threshold = is_below_now

                    if is_below_now and can_trigger_alert(m, now):
                        if m.last_triggered_at is None:
                            status_tag = "首次触发"
                        elif prev_was_below:
                            status_tag = "持续低于阈值"
                        else:
                            status_tag = "再次触发"
                        triggered_entries.append((m, quote.price, snap, status_tag))
                except Exception as exc:
                    errors_count += 1
                    m.last_status = "error"
                    m.last_error = str(exc)
                    m.last_updated_at = now
                    add_run_log(
                        db,
                        job_type="price",
                        level="ERROR",
                        symbol=m.symbol,
                        message=f"{m.name}({m.code}) MA120 计算异常: {exc}",
                    )

            if triggered_entries:
                title, content = _build_ma120_digest_message(now, triggered_entries)
                summary_sym = (
                    triggered_entries[0][0].symbol
                    if len(triggered_entries) == 1
                    else f"{triggered_entries[0][0].symbol}等{len(triggered_entries)}只"
                )
                push_log = send_magicpush(
                    db,
                    channel_key="price_alert",
                    monitor_type="price",
                    monitor_id=triggered_entries[0][0].id if len(triggered_entries) == 1 else None,
                    symbol=summary_sym,
                    title=title,
                    content=content,
                )
                push_ok = push_log.status == "success"
                for m, _, _, _ in triggered_entries:
                    _mark_triggered(m, now, push_ok)
                if push_ok:
                    alerts_sent = len(triggered_entries)

            duration_ms = int((time.perf_counter() - started) * 1000)
            hit_summary = ", ".join(f"{k}:{v}" for k, v in source_hits.items()) or "无"
            add_run_log(
                db,
                job_type="price",
                level="WARN" if errors_count else "INFO",
                source=hit_summary,
                duration_ms=duration_ms,
                message=(
                    f"[{trigger_label}] MA120 巡检完成: 共 {len(monitors)} 条, "
                    f"数据源命中[{hit_summary}], 触发标的 {alerts_sent} 只, 异常 {errors_count} 条"
                ),
            )
            return {"processed": len(monitors), "alerts": alerts_sent, "errors": errors_count}
    finally:
        _price_lock.release()


def run_rsi_poll(*, force: bool = False, trigger_label: str = "scheduler") -> dict:
    """Poll all enabled RSI(6) monitors, stitch intraday ticks, and alert on oversold/overbought."""
    if not _rsi_lock.acquire(blocking=False):
        return {"skipped": True, "reason": "RSI 轮询正在执行中"}

    started = time.perf_counter()
    now = now_bj()
    try:
        with session_scope() as db:
            should_run, _sys_cfg, session_label = _should_run_job(db, force)
            if not should_run:
                return {"skipped": True, "reason": session_label}

            monitors = db.query(RsiMonitor).filter(RsiMonitor.enabled.is_(True)).all()
            if not monitors:
                add_run_log(db, job_type="rsi", level="INFO", message=f"[{trigger_label}] RSI(6) 监控列表为空，心跳正常")
                return {"processed": 0, "alerts": 0}

            symbols = list(dict.fromkeys(m.symbol for m in monitors))
            quotes = fetch_realtime_quotes(symbols)
            prefetch_kline_cache([(m.symbol, m.timeframe, 150) for m in monitors])
            alerts_sent = 0
            errors_count = 0
            source_hits: dict[str, int] = {}

            for m in monitors:
                try:
                    quote = quotes.get(m.symbol)
                    live_price = quote.price if (quote and quote.price > 0) else None
                    if quote:
                        m.last_change_pct = quote.change_pct
                        if quote.price > 0:
                            m.last_price = quote.price

                    closes, kline_src = fetch_kline_closes(
                        m.symbol,
                        m.timeframe,
                        live_price=live_price,
                        count=150,
                        dt=now,
                    )
                    rsi_val = calculate_wilder_rsi(closes, period=6)
                    if rsi_val is None:
                        raise RuntimeError("K 线样本数不足以计算 RSI(6)")

                    m.last_rsi6 = rsi_val
                    m.last_kline_source = kline_src
                    m.last_status = "ok"
                    m.last_error = None
                    m.last_updated_at = now
                    source_hits[kline_src] = source_hits.get(kline_src, 0) + 1

                    reasons: list[str] = []
                    if m.oversold_threshold is not None and rsi_val <= m.oversold_threshold:
                        reasons.append(f"超卖信号: RSI(6)={rsi_val:.2f} ≤ {m.oversold_threshold:.2f}")
                    if m.overbought_threshold is not None and rsi_val >= m.overbought_threshold:
                        reasons.append(f"超买信号: RSI(6)={rsi_val:.2f} ≥ {m.overbought_threshold:.2f}")

                    if reasons and can_trigger_alert(m, now):
                        reason_text = "；".join(reasons)
                        price_text = f"{m.last_price:.3f}" if m.last_price is not None else "-"
                        chg_text = f"{m.last_change_pct:+.2f}%" if m.last_change_pct is not None else "-"
                        push_log = send_magicpush(
                            db,
                            channel_key="rsi_signal",
                            monitor_type="rsi",
                            monitor_id=m.id,
                            symbol=m.symbol,
                            title=f"[RSI(6)预警] {m.name}({m.code}) [{m.timeframe}] RSI={rsi_val:.2f}",
                            content=(
                                f"标的: {m.name} ({m.symbol})\n"
                                f"K线周期: {m.timeframe}\n"
                                f"触发条件: {reason_text}\n"
                                f"当前价格: {price_text} ({chg_text})\n"
                                f"实时 RSI(6): {rsi_val:.2f} (数据源: {kline_src})\n"
                                f"触发时间: {format_bj(now)}"
                            ),
                        )
                        _mark_triggered(m, now, push_log.status == "success")
                        if push_log.status == "success":
                            alerts_sent += 1
                except Exception as exc:
                    errors_count += 1
                    m.last_status = "error"
                    m.last_error = str(exc)
                    m.last_updated_at = now
                    add_run_log(
                        db,
                        job_type="rsi",
                        level="ERROR",
                        symbol=m.symbol,
                        message=f"{m.name}({m.code}) [{m.timeframe}] RSI 计算异常: {exc}",
                    )

            duration_ms = int((time.perf_counter() - started) * 1000)
            hit_summary = ", ".join(f"{k}:{v}" for k, v in source_hits.items()) or "无"
            add_run_log(
                db,
                job_type="rsi",
                level="WARN" if errors_count else "INFO",
                source=hit_summary,
                duration_ms=duration_ms,
                message=(
                    f"[{trigger_label}] RSI(6) 巡检完成: 共 {len(monitors)} 条, "
                    f"数据源命中[{hit_summary}], 触发推送 {alerts_sent} 次, 异常 {errors_count} 条"
                ),
            )
            return {"processed": len(monitors), "alerts": alerts_sent, "errors": errors_count}
    finally:
        _rsi_lock.release()


def cleanup_old_logs(max_run_logs: int = 2000, max_push_logs: int = 1000) -> None:
    """Keep SQLite database compact by retaining recent logs."""
    with session_scope() as db:
        run_cutoff = (
            db.query(RunLog.id)
            .order_by(RunLog.id.desc())
            .offset(max_run_logs)
            .limit(1)
            .scalar()
        )
        if run_cutoff is not None:
            db.query(RunLog).filter(RunLog.id <= run_cutoff).delete(synchronize_session=False)

        push_cutoff = (
            db.query(PushLog.id)
            .order_by(PushLog.id.desc())
            .offset(max_push_logs)
            .limit(1)
            .scalar()
        )
        if push_cutoff is not None:
            db.query(PushLog).filter(PushLog.id <= push_cutoff).delete(synchronize_session=False)


def run_all_now(trigger_label: str = "manual") -> dict:
    """Execute all three monitoring loops immediately (ignores market hours restriction)."""
    return {
        "etf": run_etf_poll(force=True, trigger_label=trigger_label),
        "price": run_price_poll(force=True, trigger_label=trigger_label),
        "rsi": run_rsi_poll(force=True, trigger_label=trigger_label),
    }


class MonitorScheduler:
    """Wrapper around APScheduler BackgroundScheduler with dynamic interval reconfiguration."""

    def __init__(self) -> None:
        self._scheduler = BackgroundScheduler(timezone="Asia/Shanghai")
        self._started = False

    def start(self) -> None:
        if self._started:
            return
        with session_scope() as db:
            sys_cfg = db.get(SystemSetting, 1)
            etf_sec = sys_cfg.etf_poll_interval_sec if sys_cfg else 60
            price_sec = sys_cfg.price_poll_interval_sec if sys_cfg else 60
            rsi_sec = sys_cfg.rsi_poll_interval_sec if sys_cfg else 120
            add_run_log(
                db,
                job_type="scheduler",
                level="INFO",
                message=f"系统启动: 调度器就绪 (ETF={etf_sec}s, 股价={price_sec}s, RSI={rsi_sec}s)",
            )

        self._register_jobs(etf_sec, price_sec, rsi_sec)
        self._scheduler.start()
        self._started = True

    def _register_jobs(self, etf_sec: int, price_sec: int, rsi_sec: int) -> None:
        self._scheduler.add_job(
            run_etf_poll,
            "interval",
            seconds=max(10, etf_sec),
            id="etf_poll_job",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.add_job(
            run_price_poll,
            "interval",
            seconds=max(10, price_sec),
            id="price_poll_job",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.add_job(
            run_rsi_poll,
            "interval",
            seconds=max(15, rsi_sec),
            id="rsi_poll_job",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )
        self._scheduler.add_job(
            cleanup_old_logs,
            "interval",
            hours=6,
            id="log_cleanup_job",
            replace_existing=True,
            max_instances=1,
            coalesce=True,
        )

    def reconfigure(self, etf_sec: int, price_sec: int, rsi_sec: int) -> None:
        if not self._started:
            return
        self._register_jobs(etf_sec, price_sec, rsi_sec)
        with session_scope() as db:
            add_run_log(
                db,
                job_type="scheduler",
                level="INFO",
                message=f"调度间隔已热更新 (ETF={etf_sec}s, 股价={price_sec}s, RSI={rsi_sec}s)",
            )

    def shutdown(self) -> None:
        if self._started:
            self._scheduler.shutdown(wait=False)
            self._started = False


monitor_scheduler = MonitorScheduler()
