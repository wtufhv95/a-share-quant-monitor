from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

CooldownMode = Literal["lock_once", "cooldown"]
DirectionType = Literal["above", "below"]
TimeframeType = Literal["1d", "60m", "15m"]
ChannelKeyType = Literal["etf_premium", "price_alert", "rsi_signal"]


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_hours: int


class SymbolLookupResponse(BaseModel):
    code: str
    symbol: str
    name: str
    price: float
    prev_close: float
    change_pct: float
    is_etf: bool = False
    is_qdii_hint: bool = False
    iopv: float | None = None
    iopv_source: str | None = None
    ma120: float | None = None
    ma_trigger_price: float | None = None
    kline_source: str | None = None


class EtfMonitorCreate(BaseModel):
    code: str = Field(min_length=6, max_length=10)
    is_qdii: bool | None = None
    enabled: bool = True
    high_premium_threshold: float | None = Field(default=None, ge=-50, le=200)
    low_premium_threshold: float | None = Field(default=None, ge=-50, le=200)
    manual_iopv: float | None = Field(default=None, gt=0)
    cooldown_mode: CooldownMode = "cooldown"
    cooldown_minutes: int = Field(default=60, ge=1, le=10080)

    @model_validator(mode="after")
    def _validate_thresholds(self) -> "EtfMonitorCreate":
        if (
            self.high_premium_threshold is not None
            and self.low_premium_threshold is not None
            and self.low_premium_threshold >= self.high_premium_threshold
        ):
            raise ValueError("溢价率下限必须小于溢价率上限")
        return self


class EtfMonitorUpdate(BaseModel):
    is_qdii: bool | None = None
    enabled: bool | None = None
    high_premium_threshold: float | None = Field(default=None, ge=-50, le=200)
    low_premium_threshold: float | None = Field(default=None, ge=-50, le=200)
    manual_iopv: float | None = Field(default=None, gt=0)
    clear_manual_iopv: bool = False
    cooldown_mode: CooldownMode | None = None
    cooldown_minutes: int | None = Field(default=None, ge=1, le=10080)


class EtfMonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    symbol: str
    name: str
    is_qdii: bool
    enabled: bool
    high_premium_threshold: float | None
    low_premium_threshold: float | None
    manual_iopv: float | None
    manual_iopv_updated_at: datetime | None
    cooldown_mode: str
    cooldown_minutes: int
    is_locked: bool
    last_triggered_at: datetime | None
    last_price: float | None
    last_change_pct: float | None
    last_iopv: float | None
    last_iopv_source: str | None
    last_premium_rate: float | None
    last_status: str
    last_error: str | None
    last_updated_at: datetime | None
    created_at: datetime


class PriceMonitorCreate(BaseModel):
    code: str = Field(min_length=6, max_length=10)
    ma_period: int = Field(default=120, ge=5, le=500)
    ma_ratio_threshold: float = Field(default=0.88, gt=0.05, le=3.0)
    enabled: bool = True
    cooldown_mode: CooldownMode = "cooldown"
    cooldown_minutes: int = Field(default=60, ge=1, le=10080)


class PriceMonitorUpdate(BaseModel):
    ma_ratio_threshold: float | None = Field(default=None, gt=0.05, le=3.0)
    enabled: bool | None = None
    cooldown_mode: CooldownMode | None = None
    cooldown_minutes: int | None = Field(default=None, ge=1, le=10080)


class PriceMonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    symbol: str
    name: str
    ma_period: int
    ma_ratio_threshold: float
    target_price: float
    direction: str
    enabled: bool
    cooldown_mode: str
    cooldown_minutes: int
    is_locked: bool
    last_triggered_at: datetime | None
    last_price: float | None
    last_change_pct: float | None
    last_ma120: float | None
    last_trigger_price: float | None
    last_ma_diff_pct: float | None
    last_kline_source: str | None
    last_kline_date: str | None = None
    last_status: str
    last_error: str | None
    last_updated_at: datetime | None
    created_at: datetime


class RsiMonitorCreate(BaseModel):
    code: str = Field(min_length=6, max_length=10)
    timeframe: TimeframeType = "1d"
    oversold_threshold: float | None = Field(default=20.0, ge=0, le=100)
    overbought_threshold: float | None = Field(default=80.0, ge=0, le=100)
    enabled: bool = True
    cooldown_mode: CooldownMode = "cooldown"
    cooldown_minutes: int = Field(default=60, ge=1, le=10080)

    @model_validator(mode="after")
    def _validate_rsi_bounds(self) -> "RsiMonitorCreate":
        if self.oversold_threshold is None and self.overbought_threshold is None:
            raise ValueError("超卖阈值与超买阈值至少设置一项")
        if (
            self.oversold_threshold is not None
            and self.overbought_threshold is not None
            and self.oversold_threshold >= self.overbought_threshold
        ):
            raise ValueError("超卖阈值必须小于超买阈值")
        return self


class RsiMonitorUpdate(BaseModel):
    timeframe: TimeframeType | None = None
    oversold_threshold: float | None = Field(default=None, ge=0, le=100)
    overbought_threshold: float | None = Field(default=None, ge=0, le=100)
    enabled: bool | None = None
    cooldown_mode: CooldownMode | None = None
    cooldown_minutes: int | None = Field(default=None, ge=1, le=10080)


class RsiMonitorOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    symbol: str
    name: str
    timeframe: str
    oversold_threshold: float | None
    overbought_threshold: float | None
    synced_from_ma120: bool
    enabled: bool
    cooldown_mode: str
    cooldown_minutes: int
    is_locked: bool
    last_triggered_at: datetime | None
    last_price: float | None
    last_change_pct: float | None
    last_rsi6: float | None
    last_kline_source: str | None
    last_status: str
    last_error: str | None
    last_updated_at: datetime | None
    created_at: datetime


class SystemSettingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    magicpush_url: str
    etf_poll_interval_sec: int
    price_poll_interval_sec: int
    rsi_poll_interval_sec: int
    ignore_trading_hours: bool
    jisilu_cookie: str
    updated_at: datetime


class SystemSettingUpdate(BaseModel):
    magicpush_url: str | None = Field(default=None, min_length=8, max_length=512)
    etf_poll_interval_sec: int | None = Field(default=None, ge=10, le=3600)
    price_poll_interval_sec: int | None = Field(default=None, ge=10, le=3600)
    rsi_poll_interval_sec: int | None = Field(default=None, ge=15, le=3600)
    ignore_trading_hours: bool | None = None
    jisilu_cookie: str | None = None


class PushChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel_key: str
    name: str
    token: str
    enabled: bool
    last_test_status: str | None
    last_test_at: datetime | None
    updated_at: datetime


class PushChannelUpdate(BaseModel):
    token: str | None = Field(default=None, max_length=512)
    enabled: bool | None = None


class PushLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    channel_key: str
    monitor_type: str
    monitor_id: int | None
    symbol: str | None
    title: str
    content: str
    status: str
    http_status: int | None
    response_body: str | None
    error_message: str | None
    duration_ms: int | None
    created_at: datetime


class RunLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_type: str
    level: str
    symbol: str | None
    source: str | None
    message: str
    duration_ms: int | None
    created_at: datetime


class DashboardSummaryOut(BaseModel):
    server_time: str
    is_trading_session: bool
    trading_session_label: str
    ignore_trading_hours: bool
    etf_count: int
    price_count: int
    rsi_count: int
    locked_count: int
    push_success_24h: int
    push_failed_24h: int
    last_heartbeat_at: datetime | None
    last_heartbeat_msg: str | None
