"""The same immutable records in SQLite and DynamoDB. No raw capability stored."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import astuple, dataclass
from pathlib import Path
from typing import Any, Protocol

from .district import cloud
from .models import Problem


@dataclass(frozen=True)
class Record:
    pk: str
    revision: int
    expires: int
    digest: str
    payload: bytes
    parent: str
    owner: str


class Repository(Protocol):
    def get(self, pk: str) -> Record | None: ...
    def create(self, row: Record, at: int, parent: Record | None = None) -> None: ...
    def remove(self, row: Record, at: int) -> None: ...


def conflict() -> Problem:
    return Problem(
        "RECORD_CHANGED", "The record expired or changed. Open a fresh copy and retry.", 409
    )


@contextmanager
def boundary() -> Iterator[None]:
    try:
        yield
    except Problem:
        raise
    except Exception as exc:
        if (
            getattr(exc, "response", {}).get("Error", {}).get("Code")
            == "ConditionalCheckFailedException"
        ):
            raise conflict() from None
        raise Problem(
            "STORAGE_UNAVAILABLE",
            "Saved scenarios are unavailable. Retry when storage reconnects.",
            503,
        ) from None


class Sqlite:
    """Open short-lived, independent transactions for FastAPI's worker threads."""

    def __init__(self, path: Path):
        self.path = path

    @contextmanager
    def connection(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        with boundary():
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=2)) as db, db:
                db.execute("PRAGMA secure_delete=ON")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version > 1:
                    raise Problem(
                        "DATABASE_VERSION",
                        "Use the server version matching the saved database.",
                        503,
                    )
                if write or version == 0:
                    db.execute("BEGIN IMMEDIATE")
                if version == 0:
                    db.execute("""CREATE TABLE IF NOT EXISTS records(
                        pk TEXT PRIMARY KEY, revision INTEGER NOT NULL, expires INTEGER NOT NULL,
                        digest TEXT NOT NULL, payload BLOB NOT NULL, parent TEXT NOT NULL,
                        owner TEXT NOT NULL)""")
                    db.execute("CREATE INDEX IF NOT EXISTS expiry ON records(expires)")
                    db.execute("CREATE INDEX IF NOT EXISTS children ON records(parent)")
                    db.execute("PRAGMA user_version=1")
                yield db

    def get(self, pk: str) -> Record | None:
        with self.connection() as db:
            row = db.execute(
                "SELECT pk,revision,expires,digest,payload,parent,owner FROM records WHERE pk=?",
                (pk,),
            ).fetchone()
            return Record(*row) if row else None

    def create(self, row: Record, at: int, parent: Record | None = None) -> None:
        with self.connection(write=True) as db:
            db.execute("DELETE FROM records WHERE expires<=?", (at,))
            if (
                parent
                and not db.execute(
                    "SELECT 1 FROM records WHERE pk=? AND revision=? AND digest=? AND expires>?",
                    (parent.pk, parent.revision, parent.digest, at),
                ).fetchone()
            ):
                raise conflict()
            cursor = db.execute(
                "INSERT OR IGNORE INTO records VALUES (?,?,?,?,?,?,?)", astuple(row)
            )
            if cursor.rowcount != 1:
                raise conflict()

    def remove(self, row: Record, at: int) -> None:
        with self.connection(write=True) as db:
            cursor = db.execute(
                "DELETE FROM records WHERE pk=? AND revision=? AND digest=? AND expires>?",
                (row.pk, row.revision, row.digest, at),
            )
            if not cursor.rowcount:
                raise conflict()
            db.execute("DELETE FROM records WHERE parent=?", (row.pk,))


class Dynamo:
    """A single table. Only hash-key reads, conditional writes and deletes."""

    def __init__(self, table: str):
        import boto3
        from botocore.config import Config

        self.table = table
        self.db = boto3.client(
            "dynamodb",
            config=Config(connect_timeout=2, read_timeout=4, retries={"total_max_attempts": 2}),
        )

    def get(self, pk: str) -> Record | None:
        with boundary():
            item = self.db.get_item(
                TableName=self.table, Key={"pk": {"S": pk}}, ConsistentRead=True
            ).get("Item")
            if not item:
                return None
            return Record(
                item["pk"]["S"],
                int(item["revision"]["N"]),
                int(item["expiresAt"]["N"]),
                item["checksum"]["S"],
                item["payload"]["B"],
                item["parent"]["S"],
                item["ownerHash"]["S"],
            )

    def condition(self, row: Record, at: int) -> dict[str, Any]:
        return {
            "TableName": self.table,
            "Key": {"pk": {"S": row.pk}},
            "ConditionExpression": "#rev = :rev AND #check = :check AND #expiry > :now",
            "ExpressionAttributeNames": {
                "#rev": "revision",
                "#check": "checksum",
                "#expiry": "expiresAt",
            },
            "ExpressionAttributeValues": {
                ":rev": {"N": str(row.revision)},
                ":check": {"S": row.digest},
                ":now": {"N": str(at)},
            },
        }

    def create(self, row: Record, at: int, parent: Record | None = None) -> None:
        entry = {
            "pk": {"S": row.pk},
            "revision": {"N": str(row.revision)},
            "expiresAt": {"N": str(row.expires)},
            "checksum": {"S": row.digest},
            "payload": {"B": row.payload},
            "parent": {"S": row.parent},
            "ownerHash": {"S": row.owner},
        }
        put = {
            "TableName": self.table,
            "Item": entry,
            "ConditionExpression": "attribute_not_exists(pk)",
        }
        with boundary():
            if parent is None:
                self.db.put_item(**put)
            else:
                self.db.transact_write_items(
                    TransactItems=[{"ConditionCheck": self.condition(parent, at)}, {"Put": put}]
                )

    def remove(self, row: Record, at: int) -> None:
        # Orphaned links lack a snapshot and resolve as missing until TTL cleanup.
        with boundary():
            self.db.delete_item(**self.condition(row, at))


def store() -> Repository:
    with boundary():
        if cloud():
            return Dynamo(os.environ["HELIOS_TABLE"])
        home = Path(os.getenv("LOCALAPPDATA") or Path.home() / ".local" / "share")
        path = Path(os.getenv("HELIOS_DB_PATH") or home / "HELIOS" / "scenarios.sqlite3")
        return Sqlite(path)
