"""service_requests storage (Roadmap Step 3.8, DATA_MODEL §3). Parameterised SQL only.

`apply_transition` reads, changes and writes one request inside a single `BEGIN IMMEDIATE`
transaction, so two staff windows can never both approve, and a refused transition
leaves the stored row exactly as it was.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path
from typing import Any

from backend.db.sqlite import connect
from backend.schemas.request import ServiceRequest, Status

_COLUMNS = tuple(ServiceRequest.model_fields)
_JSON_COLUMNS = ("source_glosses", "rag_references")
_INSERT = (
    f"INSERT INTO service_requests ({', '.join(_COLUMNS)}) "  # noqa: S608 — fixed column names
    f"VALUES ({', '.join(':' + c for c in _COLUMNS)})"
)
_UPDATE = (
    "UPDATE service_requests SET "  # noqa: S608 — fixed column names
    + ", ".join(f"{c} = :{c}" for c in _COLUMNS if c != "id")
    + " WHERE id = :id"
)
_SELECT = f"SELECT {', '.join(_COLUMNS)} FROM service_requests"  # noqa: S608


def _to_row(request: ServiceRequest) -> dict[str, Any]:
    row = request.model_dump(mode="json")
    for column in _JSON_COLUMNS:
        row[column] = None if row[column] is None else json.dumps(row[column], ensure_ascii=False)
    return {k: int(v) if isinstance(v, bool) else v for k, v in row.items()}


def _from_row(row: sqlite3.Row) -> ServiceRequest:
    values = dict(row)
    for column in _JSON_COLUMNS:
        values[column] = None if values[column] is None else json.loads(values[column])
    return ServiceRequest.model_validate(values)


def insert_request(database: Path, request: ServiceRequest) -> None:
    with closing(connect(database)) as connection, connection:
        connection.execute(_INSERT, _to_row(request))


def get_request(database: Path, request_id: str) -> ServiceRequest | None:
    with closing(connect(database)) as connection:
        row = connection.execute(f"{_SELECT} WHERE id = ?", (request_id,)).fetchone()
    return _from_row(row) if row else None


def list_requests(database: Path, *, status: Status, limit: int) -> list[ServiceRequest]:
    query = f"{_SELECT} WHERE status = ? ORDER BY created_at DESC, rowid DESC LIMIT ?"
    with closing(connect(database)) as connection:
        rows = connection.execute(query, (status, limit)).fetchall()
    return [_from_row(row) for row in rows]


def apply_transition(
    database: Path, request_id: str, change: Callable[[ServiceRequest], ServiceRequest]
) -> ServiceRequest | None:
    """Apply `change` atomically; None if there is no such request. Errors roll back."""
    with closing(connect(database)) as connection:
        connection.isolation_level = None  # manual transaction control
        connection.execute("BEGIN IMMEDIATE")
        try:
            row = connection.execute(f"{_SELECT} WHERE id = ?", (request_id,)).fetchone()
            if row is None:
                connection.execute("ROLLBACK")
                return None
            updated = change(_from_row(row))
            connection.execute(_UPDATE, _to_row(updated))
            connection.execute("COMMIT")
            return updated
        except BaseException:
            connection.execute("ROLLBACK")
            raise
