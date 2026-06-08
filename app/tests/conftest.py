import os
from typing import Dict

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Set env vars before importing app modules
os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("OPENAI_API_KEY", "test-key")

from database import Base, get_db  # noqa: E402
from main import app  # noqa: E402


class FakeStorage:
    """Simple in-memory object store for router tests."""

    def __init__(self):
        self._data: Dict[str, str] = {}

    def put_file(self, key: str, content: str, metadata=None):
        self._data[key] = content

    def get_file(self, key: str) -> str:
        if key not in self._data:
            raise FileNotFoundError(key)
        return self._data[key]

    def file_exists(self, key: str) -> bool:
        return key in self._data

    def list_entries(self, prefix: str):
        files = []
        dirs = set()
        for key, content in self._data.items():
            if not key.startswith(prefix):
                continue
            rest = key[len(prefix):]
            if not rest:
                continue
            if "/" in rest:
                dirs.add(rest.split("/", 1)[0])
            else:
                files.append(
                    {
                        "name": rest,
                        "type": "file",
                        "path": f"/{key}",
                        "size": len(content.encode('utf-8')),
                    }
                )
        dir_entries = [
            {"name": d, "type": "directory", "path": f"/{(prefix + d).rstrip('/')}"}
            for d in sorted(dirs)
        ]
        return dir_entries + files

    def list_all_files(self, prefix: str = ""):
        return [k for k in self._data.keys() if k.startswith(prefix)]


@pytest.fixture(scope="session")
def test_engine():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def db_session(test_engine):
    testing_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    conn = test_engine.connect()
    transaction = conn.begin()
    session = testing_session_local(bind=conn)

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        conn.close()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def fake_storage():
    return FakeStorage()
