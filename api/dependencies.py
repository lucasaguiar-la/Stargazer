from typing import Generator
from sqlalchemy.orm import Session
from db.session import SessionLocal


def get_db() -> Generator[Session, None, None]:
    """One session per request (FastAPI dependency), closed when the request ends."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
