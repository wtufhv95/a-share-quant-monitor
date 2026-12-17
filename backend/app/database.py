from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from app.config import settings
from app.time_utils import now_bj

SQLALCHEMY_DATABASE_URL = f"sqlite:///{settings.db_path}"

engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False, "timeout": 15},
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL;")
    cursor.execute("PRAGMA synchronous=NORMAL;")
    cursor.execute("PRAGMA foreign_keys=ON;")
    cursor.execute("PRAGMA busy_timeout=5000;")
    cursor.close()


SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db() -> Iterator[Session]:
    """FastAPI dependency yielding a scoped SQLAlchemy session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    """Transactional context manager for background jobs."""
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


DEFAULT_CHANNELS = (
    ("etf_premium", "ETF 溢价预警通道"),
    ("price_alert", "MA120 股价预警通道"),
    ("rsi_signal", "RSI(6) 信号预警通道"),
)

_PRICE_MONITOR_MIGRATIONS = (
    ("ma_period", "INTEGER NOT NULL DEFAULT 120"),
    ("ma_ratio_threshold", "REAL NOT NULL DEFAULT 0.88"),
    ("last_ma120", "REAL"),
    ("last_trigger_price", "REAL"),
    ("last_ma_diff_pct", "REAL"),
    ("last_kline_source", "TEXT"),
    ("last_kline_date", "TEXT"),
    ("was_below_threshold", "BOOLEAN NOT NULL DEFAULT 0"),
)

_RSI_MONITOR_MIGRATIONS = (
    ("synced_from_ma120", "BOOLEAN NOT NULL DEFAULT 0"),
)


def _migrate_sqlite_columns() -> None:
    """Apply lightweight idempotent ALTER TABLE migrations for existing SQLite files."""
    with engine.begin() as conn:
        price_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(price_monitors)")).fetchall()}
        was_below_added = "was_below_threshold" not in price_cols
        for col_name, col_def in _PRICE_MONITOR_MIGRATIONS:
            if col_name not in price_cols:
                conn.execute(text(f"ALTER TABLE price_monitors ADD COLUMN {col_name} {col_def}"))
        if was_below_added:
            conn.execute(
                text(
                    "UPDATE price_monitors SET was_below_threshold = 1 "
                    "WHERE last_triggered_at IS NOT NULL AND last_price IS NOT NULL "
                    "AND last_trigger_price IS NOT NULL AND last_price <= last_trigger_price"
                )
            )

        rsi_cols = {row[1] for row in conn.execute(text("PRAGMA table_info(rsi_monitors)")).fetchall()}
        for col_name, col_def in _RSI_MONITOR_MIGRATIONS:
            if col_name not in rsi_cols:
                conn.execute(text(f"ALTER TABLE rsi_monitors ADD COLUMN {col_name} {col_def}"))


def init_db() -> None:
    """Create tables and seed default singleton settings and push channels."""
    from app.models import PushChannel, SystemSetting  # noqa: F401
    from app.services.rsi_sync import sync_all_ma120_to_rsi

    Base.metadata.create_all(bind=engine)
    _migrate_sqlite_columns()
    now = now_bj()
    with session_scope() as db:
        sys_cfg = db.get(SystemSetting, 1)
        if sys_cfg is None:
            db.add(
                SystemSetting(
                    id=1,
                    magicpush_url=settings.magicpush_default_url,
                    etf_poll_interval_sec=60,
                    price_poll_interval_sec=60,
                    rsi_poll_interval_sec=120,
                    ignore_trading_hours=False,
                    jisilu_cookie=settings.jisilu_cookie,
                    updated_at=now,
                )
            )
        existing_channels = {row.channel_key: row for row in db.query(PushChannel).all()}
        for idx, (key, name) in enumerate(DEFAULT_CHANNELS, start=1):
            if key not in existing_channels:
                db.add(
                    PushChannel(
                        id=idx,
                        channel_key=key,
                        name=name,
                        token="",
                        enabled=True,
                        updated_at=now,
                    )
                )
            elif key == "price_alert" and existing_channels[key].name == "A 股价格预警通道":
                existing_channels[key].name = name
        sync_all_ma120_to_rsi(db, compute_initial=False)
