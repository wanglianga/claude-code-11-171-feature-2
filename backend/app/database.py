"""SQLite 持久化与会话管理。"""
import os
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DB_PATH = os.environ.get("APP_DB_PATH", os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "app.db"))
os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
    future=True,
)
SessionLocal = sessionmaker(bind=engine, autoflush=True, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def run_light_migrations() -> None:
    """对既有 SQLite 库做 additive 迁移：create_all 只建新表，不会给旧表加列。

    新表（user_blocks）由 Base.metadata.create_all 建立；这里仅补齐
    replies.parent_reply_id 这一新增可空列，失败不阻断启动（全新库由 create_all 建全）。
    """
    try:
        inspector = inspect(engine)
        if "replies" in inspector.get_table_names():
            cols = {c["name"] for c in inspector.get_columns("replies")}
            if "parent_reply_id" not in cols:
                with engine.begin() as conn:
                    conn.execute(text(
                        "ALTER TABLE replies ADD COLUMN parent_reply_id INTEGER "
                        "REFERENCES replies(id)"))
    except Exception:
        # 迁移是 best-effort：全新库/其他后端下 create_all 已包含该列
        pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
