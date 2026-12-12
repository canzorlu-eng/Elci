"""GET /api/v1/catalog/categories: the staff form's category list (Roadmap Step 3.9)."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.config import Settings
from backend.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(models_dir=tmp_path / "models", database_path=tmp_path / "elci.db")
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_every_routed_category_comes_with_its_office_and_core_rules(client: TestClient) -> None:
    items = client.get("/api/v1/catalog/categories").json()["items"]
    lost = next(item for item in items if item["category"] == "kayip_esya")

    assert len(items) == 13
    assert [item["category"] for item in items] == sorted(item["category"] for item in items)
    assert lost["department"] == "Kayıp Eşya Bürosu"
    assert lost["default_urgency"] == "medium"
    assert any("Nüfus Müdürlüğü" in note for note in lost["notes"])
    assert "kaybolma zamanı" in lost["mandatory_fields"]
