from __future__ import annotations

import os
import secrets
from pathlib import Path

PROXY_ENV_VARS = (
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
)

BASE_DIR = Path(__file__).resolve().parents[2]


def _parse_dotenv_if_present() -> None:
    """Load simple KEY=VALUE pairs from project .env without overriding real env vars."""
    env_file = BASE_DIR / ".env"
    if not env_file.is_file():
        return
    for raw_line in env_file.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_parse_dotenv_if_present()


def clear_system_proxies_if_needed() -> str:
    """Ignore residual proxy environment variables unless CUSTOM_PROXY is explicitly set."""
    custom_proxy = os.getenv("CUSTOM_PROXY", "").strip()
    if not custom_proxy:
        for var in PROXY_ENV_VARS:
            os.environ.pop(var, None)
    return custom_proxy


class Settings:
    """Runtime configuration loaded from environment variables."""

    def __init__(self) -> None:
        self.custom_proxy: str = clear_system_proxies_if_needed()
        self.port: int = int(os.getenv("PORT", "8000"))

        default_data_dir = Path("/app/data") if Path("/app").exists() and os.access("/app", os.W_OK) else (BASE_DIR / "data")
        self.data_dir: Path = Path(os.getenv("DATA_DIR", str(default_data_dir)))
        self.data_dir.mkdir(parents=True, exist_ok=True)

        db_override = os.getenv("DB_PATH", "").strip()
        self.db_path: Path = Path(db_override) if db_override else (self.data_dir / "quant_monitor.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        self.admin_password: str = os.getenv("ADMIN_PASSWORD", "admin123456").strip() or "admin123456"
        self.jwt_secret: str = self._resolve_jwt_secret()
        self.jwt_expire_hours: int = int(os.getenv("JWT_EXPIRE_HOURS", "168"))

        self.http_timeout_sec: int = max(5, min(60, int(os.getenv("HTTP_TIMEOUT_SEC", "15"))))
        self.http_max_retries: int = max(1, min(5, int(os.getenv("HTTP_MAX_RETRIES", "3"))))
        self.magicpush_default_url: str = (
            os.getenv("MAGICPUSH_DEFAULT_URL", "https://magic.98332566.xyz/api/push").strip()
            or "https://magic.98332566.xyz/api/push"
        )
        self.jisilu_cookie: str = os.getenv("JISILU_COOKIE", "").strip()

        frontend_dist = BASE_DIR / "frontend" / "dist"
        self.frontend_dist_dir: Path = frontend_dist

    def _resolve_jwt_secret(self) -> str:
        env_secret = os.getenv("JWT_SECRET", "").strip()
        if env_secret:
            return env_secret
        secret_file = self.data_dir / ".jwt_secret"
        if secret_file.is_file():
            stored = secret_file.read_text(encoding="utf-8").strip()
            if stored:
                return stored
        generated = secrets.token_urlsafe(48)
        secret_file.write_text(generated, encoding="utf-8")
        return generated


settings = Settings()
