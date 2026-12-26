"""F07-B ledger on the same connection and transaction as simulation history."""
from dataclasses import dataclass
import json
from uuid import uuid4

from backend.intelligence.receipts import ExecutionReceipt


RECEIPT_SCHEMA = (
    """CREATE TABLE controller_sessions (
        session_id TEXT PRIMARY KEY,
        generation TEXT NOT NULL UNIQUE REFERENCES generations(generation),
        retired INTEGER NOT NULL DEFAULT 0 CHECK (retired IN (0, 1)))""",
    """CREATE TABLE command_receipts (
        id INTEGER PRIMARY KEY,
        session_id TEXT NOT NULL REFERENCES controller_sessions(session_id),
        machine_id TEXT NOT NULL, command_id TEXT NOT NULL,
        intent TEXT NOT NULL, mechanical INTEGER NOT NULL CHECK (mechanical IN (0, 1)),
        receipt_id TEXT NOT NULL UNIQUE, payload TEXT,
        delivery TEXT NOT NULL DEFAULT 'unresolved' CHECK (delivery IN
            ('unresolved', 'pending', 'in_flight', 'acknowledged', 'failed')),
        attempts INTEGER NOT NULL DEFAULT 0, next_attempt REAL NOT NULL DEFAULT 0,
        claim_token TEXT, lease_until REAL, last_error TEXT, acknowledged_at REAL,
        UNIQUE (session_id, machine_id, command_id))""",
    "CREATE INDEX command_receipt_delivery ON command_receipts(delivery, next_attempt, id)",
)


class ReceiptConflict(ValueError):
    """An existing identity or session prevents another execution."""


@dataclass(frozen=True)
class DeliveryClaim:
    receipt_id: str
    token: str
    payload: bytes
    attempt: int


def canonical_bytes(model):
    return json.dumps(model.model_dump(mode="json"), sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


class ReceiptLedger:
    def __init__(self, connection, transaction, read):
        self._db = connection
        self._transaction = transaction
        self._read = read

    def open_session(self, generation):
        with self._transaction():
            if self._db.execute("SELECT 1 FROM controller_sessions WHERE generation = ?", (generation,)).fetchone():
                raise ReceiptConflict("generation_already_has_session")
            session = uuid4().hex
            self._db.execute("INSERT INTO controller_sessions (session_id, generation) VALUES (?, ?)",
                             (session, generation))
            return session

    def retire(self, session):
        with self._transaction():
            self._db.execute("UPDATE controller_sessions SET retired = 1 WHERE session_id = ?", (session,))

    def retire_other_generations(self, generation):
        with self._transaction():
            self._db.execute("UPDATE controller_sessions SET retired = 1 WHERE retired = 0 AND generation <> ?",
                             (generation,))

    def require_active(self, session, generation):
        if not self._read("SELECT 1 FROM controller_sessions WHERE session_id = ? AND generation = ? AND retired = 0",
                          (session, generation)):
            raise ReceiptConflict("inactive_controller_session")

    def last_acknowledged(self, session, machine):
        rows = self._read("""SELECT receipt_id FROM command_receipts
            WHERE session_id = ? AND machine_id = ? AND delivery = 'acknowledged' ORDER BY id DESC LIMIT 1""",
                          (session, machine))
        return rows[0]["receipt_id"] if rows else None

    def replay(self, session, correlation, command, intent):
        rows = self._read("""SELECT intent, payload FROM command_receipts
            WHERE session_id = ? AND machine_id = ? AND command_id = ?""",
                          (session, correlation.machine_id, command.command_id))
        if not rows:
            return None
        row = rows[0]
        if row["intent"] != intent:
            raise ReceiptConflict("conflicting_command_identity")
        if row["payload"] is None:
            raise ReceiptConflict("execution_unresolved")
        return ExecutionReceipt.model_validate_json(row["payload"])

    def reserve(self, session, correlation, command, intent, *, mechanical, limit):
        """Commit the intent before the caller can attempt the mechanical effect."""
        with self._transaction(outermost=True):
            self.require_active(session, correlation.generation)
            if self._db.execute("""SELECT 1 FROM command_receipts WHERE session_id = ? AND machine_id = ?
                AND (delivery = 'unresolved' OR (? AND mechanical = 1 AND delivery <> 'acknowledged')) LIMIT 1""",
                                (session, correlation.machine_id, mechanical)).fetchone():
                raise ReceiptConflict("prior_command_unreconciled")
            count = self._db.execute("SELECT COUNT(*) FROM command_receipts WHERE session_id = ?",
                                     (session,)).fetchone()[0]
            if count >= limit:
                raise ReceiptConflict("controller_ledger_full")
            receipt_id = uuid4().hex
            self._db.execute("""INSERT INTO command_receipts
                (session_id, machine_id, command_id, intent, mechanical, receipt_id) VALUES (?, ?, ?, ?, ?, ?)""",
                             (session, correlation.machine_id, command.command_id, intent, mechanical, receipt_id))
            return receipt_id

    def resolve(self, receipt):
        # Resolution participates in the caller's simulation and history transaction.
        with self._transaction(nested=True):
            row = self._db.execute("""SELECT intent FROM command_receipts
                WHERE receipt_id = ? AND session_id = ? AND machine_id = ? AND command_id = ?
                AND delivery = 'unresolved'""",
                (receipt.receipt_id, receipt.controller_session_id,
                 receipt.correlation.machine_id, receipt.command_id)).fetchone()
            if row is None or json.loads(row["intent"])["correlation"] != receipt.correlation.model_dump(mode="json"):
                raise ReceiptConflict("receipt_does_not_match_intent")
            cursor = self._db.execute("""UPDATE command_receipts SET payload = ?, delivery = 'pending'
                WHERE receipt_id = ? AND delivery = 'unresolved'""",
                (canonical_bytes(receipt).decode("ascii"), receipt.receipt_id))
            if cursor.rowcount != 1:
                raise ReceiptConflict("receipt_already_resolved_or_unknown")

    def claim(self, now, *, lease, max_attempts, include_retired):
        with self._transaction():
            # A crash before acknowledgement leaves a lease. It is durable across restarts.
            self._db.execute("""UPDATE command_receipts SET delivery = CASE WHEN attempts >= ? THEN 'failed'
                ELSE 'pending' END, claim_token = NULL, lease_until = NULL, last_error = 'delivery_lease_expired'
                WHERE delivery = 'in_flight' AND lease_until <= ?""", (max_attempts, now))
            row = self._db.execute("""SELECT c.id, c.receipt_id, c.payload, c.attempts
                FROM command_receipts c JOIN controller_sessions s ON s.session_id = c.session_id
                WHERE c.delivery = 'pending' AND c.next_attempt <= ? AND c.attempts < ? AND (? OR s.retired = 0)
                AND NOT EXISTS (SELECT 1 FROM command_receipts prior WHERE prior.session_id = c.session_id
                    AND prior.machine_id = c.machine_id AND prior.id < c.id AND prior.delivery <> 'acknowledged')
                ORDER BY c.id LIMIT 1""", (now, max_attempts, include_retired)).fetchone()
            if row is None:
                return None
            token = uuid4().hex
            self._db.execute("""UPDATE command_receipts SET delivery = 'in_flight', attempts = attempts + 1,
                claim_token = ?, lease_until = ? WHERE id = ?""", (token, now + lease, row["id"]))
            return DeliveryClaim(row["receipt_id"], token, row["payload"].encode("ascii"), row["attempts"] + 1)

    def finish_delivery(self, claim, now, *, error, retry_in):
        if error is None:
            state, acknowledged_at = "acknowledged", now
        else:
            state, acknowledged_at = ("failed" if retry_in is None else "pending"), None
        with self._transaction():
            cursor = self._db.execute("""UPDATE command_receipts SET delivery = ?, acknowledged_at = ?,
                last_error = ?, next_attempt = ?, claim_token = NULL, lease_until = NULL
                WHERE receipt_id = ? AND claim_token = ? AND delivery = 'in_flight'""",
                (state, acknowledged_at, error, now + (retry_in or 0), claim.receipt_id, claim.token))
            return cursor.rowcount == 1

    def delivery_status(self, receipt_id):
        rows = self._read("""SELECT c.delivery, c.attempts, c.last_error, c.acknowledged_at, s.retired
            FROM command_receipts c JOIN controller_sessions s ON s.session_id = c.session_id
            WHERE receipt_id = ?""", (receipt_id,))
        return rows[0] if rows else None

    def unresolved(self, session):
        return self._read("""SELECT receipt_id, machine_id, command_id, intent FROM command_receipts
            WHERE session_id = ? AND delivery = 'unresolved' ORDER BY id""", (session,))

    def prune_acknowledged(self, before, *, limit=100):
        """Clear archived payloads in batches. Keep command and receipt identity tombstones."""
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("retention batch must be between 1 and 1000")
        with self._transaction():
            return self._db.execute("""UPDATE command_receipts SET payload = NULL WHERE id IN (
                SELECT c.id FROM command_receipts c JOIN controller_sessions s ON s.session_id = c.session_id
                WHERE s.retired = 1 AND c.delivery = 'acknowledged' AND c.acknowledged_at < ?
                  AND c.payload IS NOT NULL ORDER BY c.id LIMIT ?)""", (before, limit)).rowcount
