from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth import require_auth
from app.database import get_db
from app.models import PushChannel, SystemSetting
from app.schemas import (
    ChannelKeyType,
    PushChannelOut,
    PushChannelUpdate,
    PushLogOut,
    SystemSettingOut,
    SystemSettingUpdate,
)
from app.services.magicpush import send_magicpush
from app.services.monitor_engine import monitor_scheduler
from app.time_utils import format_bj, now_bj

router = APIRouter(prefix="/api/settings", tags=["settings"], dependencies=[Depends(require_auth)])


@router.get("")
def get_settings_and_channels(db: Session = Depends(get_db)) -> dict:
    sys_cfg = db.get(SystemSetting, 1)
    channels = db.query(PushChannel).order_by(PushChannel.id.asc()).all()
    return {
        "settings": SystemSettingOut.model_validate(sys_cfg),
        "channels": [PushChannelOut.model_validate(ch) for ch in channels],
    }


@router.put("", response_model=SystemSettingOut)
def update_system_settings(payload: SystemSettingUpdate, db: Session = Depends(get_db)) -> SystemSetting:
    sys_cfg = db.get(SystemSetting, 1)
    if sys_cfg is None:
        raise HTTPException(status_code=404, detail="系统配置不存在")

    data = payload.model_dump(exclude_unset=True)
    intervals_changed = any(
        k in data for k in ("etf_poll_interval_sec", "price_poll_interval_sec", "rsi_poll_interval_sec")
    )
    for field, val in data.items():
        setattr(sys_cfg, field, val.strip() if isinstance(val, str) else val)
    sys_cfg.updated_at = now_bj()

    db.commit()
    db.refresh(sys_cfg)

    if intervals_changed:
        monitor_scheduler.reconfigure(
            sys_cfg.etf_poll_interval_sec,
            sys_cfg.price_poll_interval_sec,
            sys_cfg.rsi_poll_interval_sec,
        )

    return sys_cfg


@router.put("/channels/{channel_key}", response_model=PushChannelOut)
def update_push_channel(
    channel_key: ChannelKeyType,
    payload: PushChannelUpdate,
    db: Session = Depends(get_db),
) -> PushChannel:
    channel = db.query(PushChannel).filter(PushChannel.channel_key == channel_key).first()
    if channel is None:
        raise HTTPException(status_code=404, detail="推送通道不存在")

    data = payload.model_dump(exclude_unset=True)
    if "token" in data and data["token"] is not None:
        channel.token = data["token"].strip()
    if "enabled" in data and data["enabled"] is not None:
        channel.enabled = data["enabled"]
    channel.updated_at = now_bj()

    db.commit()
    db.refresh(channel)
    return channel


@router.post("/channels/{channel_key}/test", response_model=PushLogOut)
def test_push_channel(
    channel_key: ChannelKeyType,
    db: Session = Depends(get_db),
) -> PushLogOut:
    channel = db.query(PushChannel).filter(PushChannel.channel_key == channel_key).first()
    if channel is None:
        raise HTTPException(status_code=404, detail="推送通道不存在")

    now = now_bj()
    push_log = send_magicpush(
        db,
        channel_key=channel_key,
        monitor_type="test",
        title=f"[测试推送] {channel.name}连通性验证",
        content=(
            f"通道名称: {channel.name} ({channel_key})\n"
            f"测试状态: 通道配置连接验证消息 (纯文本无Emoji防400校验)\n"
            f"发送时间: {format_bj(now)}"
        ),
        force_even_disabled=True,
    )
    channel.last_test_status = push_log.status
    channel.last_test_at = now
    db.commit()
    db.refresh(push_log)
    return PushLogOut.model_validate(push_log)
