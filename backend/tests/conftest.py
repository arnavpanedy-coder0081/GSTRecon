"""Shared pytest fixtures creating isolated temp storage and SQLite DB per test."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.database.migrations import run_migrations
from app.database.session import dispose_engine, init_engine
from app.main import create_app


@pytest.fixture()
def isolated_env(tmp_path: Path):
    old_data_dir = os.environ.get("GSTRECON_DATA_DIR")
    old_db_path = os.environ.get("GSTRECON_DB_PATH")
    old_token = settings.auth_token

    data_dir = tmp_path / "gstrecon_test_data"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "test.db"

    os.environ["GSTRECON_DATA_DIR"] = str(data_dir)
    os.environ["GSTRECON_DB_PATH"] = str(db_path)
    settings.refresh_paths(data_dir)
    settings.db_path = db_path
    settings.auth_token = None
    settings.ensure_directories()

    engine = init_engine(db_path)
    run_migrations(engine)

    yield {"data_dir": data_dir, "db_path": db_path, "engine": engine}

    dispose_engine()
    if old_data_dir is None:
        os.environ.pop("GSTRECON_DATA_DIR", None)
    else:
        os.environ["GSTRECON_DATA_DIR"] = old_data_dir
    if old_db_path is None:
        os.environ.pop("GSTRECON_DB_PATH", None)
    else:
        os.environ["GSTRECON_DB_PATH"] = old_db_path
    settings.auth_token = old_token
    settings.refresh_paths()


@pytest.fixture()
def client(isolated_env):
    app = create_app()
    with TestClient(app) as tc:
        yield tc
