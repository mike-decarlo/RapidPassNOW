"""Database models, session setup and maintenance queries.

Defines the SQLAlchemy tables and the shared engine and session factory. Data is
stored in the database named by ``settings.DATABASE_URL``: by default a SQLite file,
``rapidpass.db``, in the current working directory.
"""

import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, Time, DateTime
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base
from config import settings

SQLALCHEMY_DATABASE_URL = settings.DATABASE_URL

def get_engine(url=None):
    """Create a SQLAlchemy engine.

    Args:
        url: Connection string. Defaults to ``SQLALCHEMY_DATABASE_URL``.

    Returns:
        An engine. For SQLite the same-thread check is disabled, because FastAPI may
        use a session from a different thread than the one that created it. Other
        databases need their driver installed.
    """
    url = make_url(url or SQLALCHEMY_DATABASE_URL)
    connect_args = {}
    if url.get_backend_name() == "sqlite":
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args)

engine = get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class Station(Base):
    """A RapidPass station visit: one place, on one date, during set hours.

    A location that is visited on several dates has one row per date. Latitude and
    longitude are null when they could not be parsed from the Google Maps URL.
    """

    __tablename__ = "stations"

    id = Column(Integer, primary_key=True, index=True)
    date = Column(Date, index=True)
    start_time = Column(String)
    end_time = Column(String)
    county = Column(String)
    city = Column(String)
    description = Column(String)
    google_maps_url = Column(String)
    latitude = Column(Float)
    longitude = Column(Float)

class SystemMetadata(Base):
    """Key/value store for application state.

    Currently holds one key, ``last_successful_scrape``, whose value is a UTC
    timestamp string. ``main.lifespan`` reads it to detect stale data.
    """

    __tablename__ = "system_metadata"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True, index=True)
    value = Column(String)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow)

def init_db(target_engine=None):
    """Create any missing tables. Existing tables are not altered.

    Args:
        target_engine: Engine to use. Defaults to the module-level engine.
    """
    target_engine = target_engine or engine
    Base.metadata.create_all(bind=target_engine)

def get_db():
    """Yield a database session and close it afterwards.

    Used as a FastAPI dependency, giving each request its own session.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def purge_expired_stations(db):
    """Delete stations dated before today and commit.

    Args:
        db: Session to use.
    """
    today = datetime.date.today()
    db.query(Station).filter(Station.date < today).delete()
    db.commit()
