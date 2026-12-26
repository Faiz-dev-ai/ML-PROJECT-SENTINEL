"""Single-process SQLite history. Rows describe observations, not engine checkpoints."""
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from threading import RLock
from uuid import uuid4

from .models import HistoryQuery, RecordKind
from .receipt_ledger import RECEIPT_SCHEMA, ReceiptLedger

_SCHEMA_VERSION = 2
_SCHEMA = (
    """CREATE TABLE runs (
        id INTEGER PRIMARY KEY, run_id TEXT NOT NULL UNIQUE,
        started_at TEXT NOT NULL, ended_at TEXT)""",
    """CREATE TABLE generations (
        id INTEGER PRIMARY KEY, generation TEXT NOT NULL UNIQUE, run_id TEXT NOT NULL REFERENCES runs(run_id),
        started_at TEXT NOT NULL, reason TEXT NOT NULL CHECK (reason IN ('startup', 'reset')))""",
    """CREATE TABLE records (
        id INTEGER PRIMARY KEY, generation TEXT NOT NULL REFERENCES generations(generation),
        machine_id TEXT NOT NULL, kind TEXT NOT NULL CHECK (kind IN ('telemetry', 'prediction', 'intervention', 'event')),
        record_key TEXT NOT NULL, simulation_time REAL NOT NULL CHECK (simulation_time >= 0), payload TEXT NOT NULL,
        UNIQUE (generation, machine_id, kind, record_key))""",
    "CREATE INDEX generation_run ON generations(run_id, id)",
    "CREATE INDEX record_kind ON records(kind, id)",
    "CREATE INDEX record_machine ON records(machine_id, kind, id)",
    "CREATE INDEX record_generation ON records(generation, kind, id)",
)


@dataclass(frozen=True)
class Record:
    generation: str
    machine_id: str
    kind: RecordKind
    key: str
    simulation_time: float
    payload: dict


class HistoryError(Exception):
    """Storage failed without committing the attempted operation."""


def _now():
    return datetime.now(timezone.utc).isoformat()


class HistoryStore:
    def __init__(self, database: str):
        self._lock = RLock()
        self._in_transaction = False
        self.persistent = database not in ("", ":memory:")
        self.run_id = uuid4().hex
        try:
            if database != ":memory:":
                Path(database).parent.mkdir(parents=True, exist_ok=True)
            self._db = sqlite3.connect(database, check_same_thread=False, isolation_level=None, timeout=.5)
        except (sqlite3.Error, OSError) as error:
            raise HistoryError("Cannot open history database") from error
        try:
            self._db.row_factory = sqlite3.Row
            self._db.execute("PRAGMA foreign_keys = ON")
            with self.transaction():
                version = self._db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    for statement in _SCHEMA:
                        self._db.execute(statement)
                if version in (0, 1):
                    for statement in RECEIPT_SCHEMA:
                        self._db.execute(statement)
                    self._db.execute("PRAGMA user_version = 2")
                elif version != _SCHEMA_VERSION:
                    raise HistoryError("Unsupported history database version")
                self._db.execute("INSERT INTO runs (run_id, started_at) VALUES (?, ?)", (self.run_id, _now()))
            self.receipts = ReceiptLedger(self._db, self.transaction, self._read)
        except Exception:
            self._db.close()
            raise

    @contextmanager
    def transaction(self, *, outermost=False, nested=False):
        with self._lock:
            if (outermost and self._in_transaction) or (nested and not self._in_transaction):
                raise HistoryError("Unexpected history transaction boundary")
            if self._in_transaction:
                self._db.execute("SAVEPOINT history_write")
                try:
                    yield
                except BaseException as error:
                    self._db.execute("ROLLBACK TO history_write")
                    if isinstance(error, sqlite3.Error):
                        raise HistoryError("History transaction failed") from error
                    raise
                finally:
                    self._db.execute("RELEASE history_write")
                return
            try:
                self._db.execute("BEGIN IMMEDIATE")
                self._in_transaction = True
                yield
                self._db.commit()
            except BaseException as error:
                self._db.rollback()
                if isinstance(error, sqlite3.Error):
                    raise HistoryError("History transaction failed") from error
                raise
            finally:
                self._in_transaction = False

    def add_generation(self, generation: str, reason: str):
        with self.transaction():
            self._db.execute(
                "INSERT INTO generations (generation, run_id, started_at, reason) VALUES (?, ?, ?, ?)",
                (generation, self.run_id, _now(), reason),
            )
            self.receipts.retire_other_generations(generation)

    def append(self, records):
        with self.transaction():
            self._db.executemany(
                """INSERT INTO records (generation, machine_id, kind, record_key, simulation_time, payload)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT (generation, machine_id, kind, record_key) DO NOTHING""",
                ((row.generation, row.machine_id, row.kind, row.key, row.simulation_time,
                  json.dumps(row.payload, allow_nan=False)) for row in records),
            )

    def _read(self, sql, values=()):
        with self._lock:
            try:
                return [dict(row) for row in self._db.execute(sql, values)]
            except sqlite3.Error as error:
                raise HistoryError("History query failed") from error

    def runs(self, after, limit):
        return self._read("SELECT * FROM runs WHERE id > ? ORDER BY id LIMIT ?", (after, limit))

    def generations(self, run_id, after, limit):
        return self._read("SELECT * FROM generations WHERE run_id = ? AND id > ? ORDER BY id LIMIT ?",
                          (run_id, after, limit))

    def records(self, query: HistoryQuery, kind: RecordKind | None = None):
        clauses = ["id > ?"]
        values = [query.after]
        for condition, value in (
            ("kind = ?", kind), ("machine_id = ?", query.machine_id), ("generation = ?", query.generation),
            ("simulation_time >= ?", query.from_time), ("simulation_time <= ?", query.to_time),
        ):
            if value is not None:
                clauses.append(condition)
                values.append(value)
        # Clauses come from the fixed list above. All user values are bound.
        rows = self._read(
            "SELECT id, generation, machine_id, kind, simulation_time, payload FROM records WHERE "
            + " AND ".join(clauses) + " ORDER BY id LIMIT ?", (*values, query.limit),
        )
        for row in rows:
            row["payload"] = json.loads(row["payload"])
        return rows

    def cursor(self):
        return self._read("SELECT COALESCE(MAX(id), 0) AS cursor FROM records")[0]["cursor"]

    def close(self):
        try:
            with self.transaction():
                self._db.execute("UPDATE runs SET ended_at = ? WHERE run_id = ?", (_now(), self.run_id))
        finally:
            self._db.close()
