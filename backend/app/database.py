"""Local SQLite by default. Never silently substitute SQLite for a hosted database."""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env", interpolate=False)
HOSTED = bool(os.getenv("RENDER") or os.getenv("CHATFLOW_PRODUCTION") == "1")
FRONTEND = (os.getenv("FRONTEND_ORIGIN") or "http://localhost:8000").strip().rstrip("/")


QR_ORIGIN = (os.getenv("FRONTEND_ORIGIN") or os.getenv("APP_BASE_URL") or FRONTEND).strip().rstrip("/")


def database_engine():
    value = (os.getenv("DATABASE_URL") or os.getenv("MYSQL_PUBLIC_URL") or "").strip()
    if not value:
        if HOSTED:
            raise RuntimeError("Set DATABASE_URL to the public MySQL URL on Render.")
        value = f"sqlite:///{ROOT / 'chatflow.sqlite3'}"
    url = make_url(value)
    if url.get_backend_name() == "sqlite" and not HOSTED:
        return create_engine(url, connect_args={"check_same_thread": False, "timeout": 15})
    if url.drivername not in ("mysql", "mysql+pymysql") or not url.host or not url.database:
        raise RuntimeError("Use a mysql:// URL including host, port and database.")
    if HOSTED and url.host.endswith(".railway.internal"):
        raise RuntimeError("Use Railway's public MySQL URL from outside Railway.")
    url = url.set(drivername="mysql+pymysql").update_query_dict({"charset": "utf8mb4"})
    return create_engine(url, pool_pre_ping=True, pool_recycle=240, pool_timeout=10,
                         pool_size=5, max_overflow=3, hide_parameters=True,
                         connect_args={"connect_timeout": 10, "read_timeout": 20, "write_timeout": 20})


engine = database_engine()
SessionLocal = sessionmaker(autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    with SessionLocal() as db:
        yield db
