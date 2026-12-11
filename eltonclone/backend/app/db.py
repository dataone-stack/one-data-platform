from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import DATABASE_URL

IS_SQLITE = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    # The API and the worker are separate processes: wait for SQLite's write lock instead of failing.
    connect_args={"check_same_thread": False, "timeout": 30} if IS_SQLITE else {},
    pool_pre_ping=not IS_SQLITE,
)

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(conn, _):
        conn.execute("PRAGMA journal_mode=WAL")  # readers don't block the writer
        conn.execute("PRAGMA busy_timeout=30000")

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def migrate():
    """create_all makes missing tables; columns added to existing tables later are added here."""
    from . import models  # noqa: F401  (registers the tables on Base.metadata)
    Base.metadata.create_all(engine)
    insp = inspect(engine)
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name):
                continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have:
                    continue
                ddl = col.type.compile(engine.dialect)
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                if isinstance(default, bool):
                    default = ("1" if default else "0") if IS_SQLITE else ("TRUE" if default else "FALSE")
                elif isinstance(default, (int, float)):
                    default = str(default)
                elif default is not None:
                    default = f"'{default}'"
                conn.execute(text(f'ALTER TABLE {table.name} ADD COLUMN {col.name} {ddl}'
                                  + (f" DEFAULT {default}" if default is not None else "")))
