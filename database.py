import datetime
from sqlalchemy import create_engine, Column, Integer, String, Float, Date, Time
from sqlalchemy.orm import sessionmaker, declarative_base

SQLALCHEMY_DATABASE_URL = "sqlite:///./rapidpass.db"

def get_engine(url=None):
    return create_engine(
        url or SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False}
    )

engine = get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

class Station(Base):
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

def init_db(target_engine=None):
    target_engine = target_engine or engine
    Base.metadata.create_all(bind=target_engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def purge_expired_stations(db):
    today = datetime.date.today()
    db.query(Station).filter(Station.date < today).delete()
    db.commit()
