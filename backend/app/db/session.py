
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings


# Step 1: Create database engine
engine = create_engine(
    settings.database_url,
    pool_pre_ping=True
)


# Step 2: Create session factory
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    autocommit=False
)


# Step 3: Create database dependency
def get_db():

    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()
