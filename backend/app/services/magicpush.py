from __future__ import annotations

import re
import time

from sqlalchemy.orm import Session

from app.models import PushChannel, PushLog, SystemSetting
from app.services.http_client import request_with_retry
from app.time_utils import now_bj

# Strip 4-byte supplementary Unicode (emojis) plus variation selectors & zero-width joiners
# to prevent HTTP 400 from MagicPush backend databases using 3-byte utf8mb3 charset.
_NON_BMP_AND_JOINERS_RE = re.compile(r"[\U00010000-\U0010FFFF\u200d\ufe0e\ufe0f]")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_magicpush_text(text: str) -> str:
    """Sanitize MagicPush payload for 3-byte MySQL utf8mb3 and Telegram HTML parse_mode.

    - Removes 4-byte supplementary Unicode (emojis) and control chars.
    - Replaces raw `<`, `>`, `&` (e.g. `<=`, `>=`) so MagicPush TelegramChannel
      (`parse_mode: HTML`) will not fail with HTTP 400 entity parse errors.
    """
    cleaned = _NON_BMP_AND_JOINERS_RE.sub("", text or "")
    cleaned = _CONTROL_CHARS_RE.sub("", cleaned)
    cleaned = (
        cleaned.replace("<=", "≤")
        .replace(">=", "≥")
        .replace("<", "＜")
        .replace(">", "＞")
        .replace("&", "＆")
    )
    return cleaned.strip()


def send_magicpush(
    db: Session,
    *,
    channel_key: str,
    monitor_type: str,
    title: str,
    content: str,
    monitor_id: int | None = None,
    symbol: str | None = None,
    force_even_disabled: bool = False,
) -> PushLog:
    """Send notification to a dedicated MagicPush channel and persist PushLog."""
    clean_title = sanitize_magicpush_text(title) or "Quant Monitor Alert"
    clean_content = sanitize_magicpush_text(content) or clean_title

    sys_cfg = db.get(SystemSetting, 1)
    push_url = sys_cfg.magicpush_url.strip() if sys_cfg and sys_cfg.magicpush_url else ""
    channel = db.query(PushChannel).filter(PushChannel.channel_key == channel_key).first()

    if not push_url:
        log = PushLog(
            channel_key=channel_key,
            monitor_type=monitor_type,
            monitor_id=monitor_id,
            symbol=symbol,
            title=clean_title,
            content=clean_content,
            status="failed",
            error_message="未配置 MagicPush API 地址",
            created_at=now_bj(),
        )
        db.add(log)
        db.flush()
        return log

    if channel is None:
        log = PushLog(
            channel_key=channel_key,
            monitor_type=monitor_type,
            monitor_id=monitor_id,
            symbol=symbol,
            title=clean_title,
            content=clean_content,
            status="failed",
            error_message=f"未知推送通道: {channel_key}",
            created_at=now_bj(),
        )
        db.add(log)
        db.flush()
        return log

    if not channel.enabled and not force_even_disabled:
        log = PushLog(
            channel_key=channel_key,
            monitor_type=monitor_type,
            monitor_id=monitor_id,
            symbol=symbol,
            title=clean_title,
            content=clean_content,
            status="failed",
            error_message=f"推送通道 [{channel.name}] 已禁用",
            created_at=now_bj(),
        )
        db.add(log)
        db.flush()
        return log

    token = (channel.token or "").strip()
    if not token:
        log = PushLog(
            channel_key=channel_key,
            monitor_type=monitor_type,
            monitor_id=monitor_id,
            symbol=symbol,
            title=clean_title,
            content=clean_content,
            status="failed",
            error_message=f"推送通道 [{channel.name}] 未填写 Token",
            created_at=now_bj(),
        )
        db.add(log)
        db.flush()
        return log

    payload = {
        "title": clean_title,
        "content": clean_content,
        "type": "text",
    }
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

    started = time.perf_counter()
    http_status: int | None = None
    response_body: str | None = None
    error_message: str | None = None
    status_str = "failed"

    try:
        resp = request_with_retry(
            "POST",
            push_url,
            json=payload,
            headers=headers,
            retry_on_statuses={429, 502, 503, 504},
        )
        http_status = resp.status_code
        response_body = (resp.text or "")[:1000]
        if 200 <= resp.status_code < 300:
            # Check JSON-level failure if MagicPush wraps error in 200 body
            is_ok = True
            try:
                body_json = resp.json()
                if isinstance(body_json, dict):
                    if body_json.get("success") is False:
                        is_ok = False
                    elif "code" in body_json and body_json.get("code") not in (0, 200, "0", "200", None):
                        is_ok = False
            except ValueError:
                pass
            if is_ok:
                status_str = "success"
            else:
                error_message = f"服务端返回业务异常: {response_body}"
        else:
            error_message = f"HTTP {resp.status_code}: {response_body}"
    except Exception as exc:
        error_message = f"请求异常: {exc}"

    duration_ms = int((time.perf_counter() - started) * 1000)
    log = PushLog(
        channel_key=channel_key,
        monitor_type=monitor_type,
        monitor_id=monitor_id,
        symbol=symbol,
        title=clean_title,
        content=clean_content,
        status=status_str,
        http_status=http_status,
        response_body=response_body,
        error_message=error_message,
        duration_ms=duration_ms,
        created_at=now_bj(),
    )
    db.add(log)
    db.flush()
    return log
