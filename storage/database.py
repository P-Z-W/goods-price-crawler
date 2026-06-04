from contextlib import contextmanager
from pathlib import Path
from typing import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .models import Base

# 模块级单例，由 init_db() 初始化
_SessionFactory: sessionmaker | None = None
_current_db_path: str = ""


def init_db(db_path: str = "data/prices.db") -> None:
    """创建数据库引擎并建表（幂等：已初始化且路径相同时直接返回）"""
    global _SessionFactory, _current_db_path

    # 路径未变且已初始化，直接复用
    if _SessionFactory is not None and _current_db_path == db_path:
        return

    Path(db_path).parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(
        f"sqlite:///{db_path}",
        echo=False,
        # SQLite 默认不允许跨线程共享连接，关闭此限制以支持多线程调度
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    _SessionFactory = sessionmaker(bind=engine, expire_on_commit=False)
    _current_db_path = db_path


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """返回一个自动提交/回滚的 Session 上下文管理器"""
    if _SessionFactory is None:
        raise RuntimeError("数据库未初始化，请先调用 init_db()")

    session: Session = _SessionFactory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
