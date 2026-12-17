from __future__ import annotations

from datetime import datetime
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.time_utils import now_bj


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    magicpush_url: Mapped[str] = mapped_column(
        String(512), nullable=False, default="https://magic.98332566.xyz/api/push"
    )
    etf_poll_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    price_poll_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    rsi_poll_interval_sec: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    ignore_trading_hours: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    jisilu_cookie: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)


class PushChannel(Base):
    __tablename__ = "push_channels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    channel_key: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    token: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    last_test_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)


class EtfMonitor(Base):
    __tablename__ = "etf_monitors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), unique=True, nullable=False)
    symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    is_qdii: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    high_premium_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    low_premium_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    manual_iopv: Mapped[float | None] = mapped_column(Float, nullable=True)
    manual_iopv_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cooldown_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="cooldown")
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_fallback_alert_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_change_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_iopv: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_iopv_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_premium_rate: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)


class PriceMonitor(Base):
    __tablename__ = "price_monitors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    ma_period: Mapped[int] = mapped_column(Integer, nullable=False, default=120)
    ma_ratio_threshold: Mapped[float] = mapped_column(Float, nullable=False, default=0.88)
    target_price: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="below")
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cooldown_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="cooldown")
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    was_below_threshold: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_change_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_ma120: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_trigger_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_ma_diff_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_kline_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_kline_date: Mapped[str | None] = mapped_column(String(16), nullable=True)
    last_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)


class RsiMonitor(Base):
    __tablename__ = "rsi_monitors"
    __table_args__ = (UniqueConstraint("symbol", "timeframe", name="uq_rsi_symbol_timeframe"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    timeframe: Mapped[str] = mapped_column(String(16), nullable=False, default="1d")
    oversold_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    overbought_threshold: Mapped[float | None] = mapped_column(Float, nullable=True)
    synced_from_ma120: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    cooldown_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="cooldown")
    cooldown_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_change_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_rsi6: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_kline_source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)


class PushLog(Base):
    __tablename__ = "push_logs"
    __table_args__ = (Index("idx_push_logs_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    channel_key: Mapped[str] = mapped_column(String(64), nullable=False)
    monitor_type: Mapped[str] = mapped_column(String(32), nullable=False)
    monitor_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False)  # success / failed
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    response_body: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)


class RunLog(Base):
    __tablename__ = "run_logs"
    __table_args__ = (Index("idx_run_logs_created_at", "created_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_type: Mapped[str] = mapped_column(String(32), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="INFO")
    symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    source: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=now_bj)
