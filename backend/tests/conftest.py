from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

from .fixtures import FixtureFactory


def make_settings(tmp: Path, **overrides: Any) -> Settings:
    base: dict[str, Any] = {
        "environment": "test",
        "temp_dir": tmp,
        "rate_limit_requests": 100_000,
        "max_concurrent_jobs": 4,
        "max_queued_jobs": 200,
        "cleanup_interval_seconds": 3600,
        "delete_after_download_seconds": 300,
    }
    base.update(overrides)
    return Settings(_env_file=None, **base)  # type: ignore[call-arg]


@pytest.fixture(scope="session")
def fixtures(tmp_path_factory: pytest.TempPathFactory) -> FixtureFactory:
    return FixtureFactory(tmp_path_factory.mktemp("fixtures"))


@pytest.fixture(scope="session")
def jobs_root(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("jobs")


@pytest.fixture(scope="session")
def client(jobs_root: Path) -> Iterator[TestClient]:
    app = create_app(make_settings(jobs_root))
    with TestClient(app) as c:
        yield c


def wait_for(client: TestClient, job_id: str, timeout: float = 300) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        r = client.get(f"/api/jobs/{job_id}")
        assert r.status_code == 200, r.text
        data: dict[str, Any] = r.json()
        if data["status"] not in ("queued", "processing"):
            return data
        time.sleep(0.15)
    raise AssertionError("job did not finish in time")


def submit(
    client: TestClient,
    operation: str,
    files: list[tuple[str, bytes]],
    options: dict[str, Any] | None = None,
    paths: list[str] | None = None,
) -> Any:
    import json

    data: dict[str, Any] = {"operation": operation, "options": json.dumps(options or {})}
    if paths:
        data["paths"] = paths
    return client.post("/api/jobs", data=data, files=[("files", (n, b, "application/octet-stream")) for n, b in files])
