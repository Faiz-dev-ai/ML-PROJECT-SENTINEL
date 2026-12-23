"""SQLite ledger separate from the interactive history database."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from threading import RLock
from uuid import uuid4

from backend.services.simulation import ServiceError
from .metrics import summarize_trial
from .plans import MAX_ACTIVE, TrialPlan

_SCHEMA = (
    """CREATE TABLE experiments (
        seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE, name TEXT NOT NULL, arm TEXT NOT NULL,
        scenario_id TEXT NOT NULL, status TEXT NOT NULL, stopping TEXT NOT NULL,
        created_at TEXT NOT NULL, started_at TEXT, finished_at TEXT, error TEXT,
        cancel_requested INTEGER NOT NULL DEFAULT 0
    )""",
    """CREATE TABLE trials (
        id TEXT PRIMARY KEY, experiment_id TEXT NOT NULL REFERENCES experiments(id),
        ordinal INTEGER NOT NULL, status TEXT NOT NULL, plan TEXT NOT NULL, generation TEXT,
        steps_done INTEGER NOT NULL DEFAULT 0, steps_planned INTEGER NOT NULL,
        simulated_seconds REAL NOT NULL DEFAULT 0, trace_digest TEXT, metrics TEXT, error TEXT,
        started_at TEXT, finished_at TEXT, UNIQUE(experiment_id, ordinal)
    )""",
    """CREATE TABLE trial_events (
        trial_id TEXT NOT NULL REFERENCES trials(id), seq INTEGER NOT NULL,
        generation TEXT, machine_id TEXT, simulation_time REAL NOT NULL, kind TEXT NOT NULL, data TEXT NOT NULL,
        PRIMARY KEY(trial_id, seq)
    )""",
    "CREATE INDEX experiment_queue ON experiments(status, seq)",
    "CREATE INDEX trial_order ON trials(experiment_id, ordinal)",
)


class ExperimentStorageError(Exception):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _dump(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=False)


def event(kind, time, machine_id=None, data=None):
    return {"machine_id": machine_id, "simulation_time": time, "kind": kind, "data": data or {}}


class ExperimentStore:
    def __init__(self, path: str):
        self._lock = RLock()
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=2)
        self._db.row_factory = sqlite3.Row
        try:
            self._db.execute("PRAGMA foreign_keys=ON")
            with self._transaction():
                version = self._db.execute("PRAGMA user_version").fetchone()[0]
                if version == 0:
                    for command in _SCHEMA:
                        self._db.execute(command)
                    self._db.execute("PRAGMA user_version=1")
                elif version != 1:
                    raise ExperimentStorageError("Unsupported experiment database version")
        except BaseException:
            self._db.close()
            raise

    @contextmanager
    def _transaction(self):
        with self._lock:
            try:
                self._db.execute("BEGIN IMMEDIATE")
                yield
                self._db.execute("COMMIT")
            except BaseException as error:
                if self._db.in_transaction:
                    self._db.execute("ROLLBACK")
                if isinstance(error, sqlite3.Error):
                    raise ExperimentStorageError("Experiment storage transaction failed") from error
                raise

    def _experiment(self, experiment_id):
        row = self._db.execute("SELECT * FROM experiments WHERE id=?", (experiment_id,)).fetchone()
        if row is None:
            raise ServiceError(404, "experiment_not_found", "Experiment was not found")
        return dict(row) | {"cancel_requested": bool(row["cancel_requested"])}

    def _trial(self, experiment_id, trial_id):
        row = self._db.execute(
            "SELECT * FROM trials WHERE experiment_id=? AND id=?", (experiment_id, trial_id),
        ).fetchone()
        if row is None:
            raise ServiceError(404, "trial_not_found", "Trial was not found in this experiment")
        return dict(row)

    @staticmethod
    def _decode_trial(row, include_plan=False):
        result = dict(row)
        exact_plan = result.pop("plan")
        plan = json.loads(exact_plan)
        result.update(seed=plan["seed"], configuration_digest=plan["manifest"]["configuration_digest"],
                      pairing_key=plan["pairing_key"], source_revision=plan["manifest"]["specification"]["source_revision"])
        result["metrics"] = json.loads(result["metrics"]) if result["metrics"] is not None else None
        if include_plan:
            result["plan"] = plan
            result["exact_plan_json"] = exact_plan
        return result

    def _trials(self, experiment_id):
        return self._db.execute(
            "SELECT * FROM trials WHERE experiment_id=? ORDER BY ordinal", (experiment_id,),
        ).fetchall()

    def create(self, name, scenario_id, plans: tuple[TrialPlan, ...]):
        identifier = uuid4().hex
        with self._transaction():
            active = self._db.execute(
                "SELECT COUNT(*) FROM experiments WHERE status IN ('created','queued','running')",
            ).fetchone()[0]
            if active >= MAX_ACTIVE:
                raise ServiceError(409, "experiment_capacity", "Experiment capacity reached. Cancel or finish an existing experiment.")
            first = plans[0]
            self._db.execute(
                """INSERT INTO experiments(id, name, arm, scenario_id, status, stopping, created_at)
                   VALUES (?,?,?,?,?,?,?)""", (identifier, name, first.arm, scenario_id, "created", first.stopping, _now()),
            )
            self._db.executemany(
                """INSERT INTO trials(id, experiment_id, ordinal, status, plan, steps_planned)
                   VALUES (?,?,?,?,?,?)""",
                ((uuid4().hex, identifier, index, "created", plan.model_dump_json(), plan.manifest.specification.step_count)
                 for index, plan in enumerate(plans, start=1)),
            )
        return self.get(identifier)

    def queue(self, experiment_id):
        with self._transaction():
            row = self._experiment(experiment_id)
            if row["status"] != "created":
                raise ServiceError(409, "experiment_not_created", "Only a created experiment can start")
            self._db.execute("UPDATE experiments SET status='queued' WHERE id=?", (experiment_id,))
            self._db.execute("UPDATE trials SET status='queued' WHERE experiment_id=?", (experiment_id,))
        return self.get(experiment_id)

    def get(self, experiment_id):
        with self._lock:
            return self._experiment(experiment_id) | {
                "trials": [self._decode_trial(row) for row in self._trials(experiment_id)],
            }

    def list(self, before: int | None, limit: int):
        with self._lock:
            rows = self._db.execute(
                """SELECT seq, id, name, scenario_id, arm, status, created_at, finished_at FROM experiments
                   WHERE (? IS NULL OR seq < ?) ORDER BY seq DESC LIMIT ?""", (before, before, limit + 1),
            ).fetchall()
        return {"items": [dict(row) for row in rows[:limit]],
                "next_before": rows[limit - 1]["seq"] if len(rows) > limit else None}

    def trial(self, experiment_id, trial_id):
        with self._lock:
            return self._decode_trial(self._trial(experiment_id, trial_id), include_plan=True)

    def _events(self, trial_id, after=0, limit=-1):
        rows = self._db.execute(
            """SELECT seq, generation, machine_id, simulation_time, kind, data FROM trial_events
               WHERE trial_id=? AND seq>? ORDER BY seq LIMIT ?""", (trial_id, after, limit),
        )
        return [dict(row) | {"data": json.loads(row["data"])} for row in rows]

    def events(self, experiment_id, trial_id, after, limit):
        with self._lock:
            self._trial(experiment_id, trial_id)
            rows = self._events(trial_id, after, limit + 1)
        rows = [row | {"experiment_id": experiment_id, "trial_id": trial_id, "event_id": f"{trial_id}:{row['seq']}"}
                for row in rows]
        return {"items": rows[:limit], "next_after": rows[limit - 1]["seq"] if len(rows) > limit else None}

    def claim(self):
        with self._transaction():
            row = self._db.execute("SELECT id FROM experiments WHERE status='queued' ORDER BY seq LIMIT 1").fetchone()
            if row is None:
                return None
            self._db.execute("UPDATE experiments SET status='running', started_at=? WHERE id=?", (_now(), row["id"]))
            return row["id"]

    def pending_trials(self, experiment_id):
        with self._lock:
            return [self._decode_trial(row, include_plan=True) for row in self._trials(experiment_id)
                    if row["status"] == "queued"]

    def cancellation_pending(self, experiment_id):
        with self._lock:
            return self._experiment(experiment_id)["cancel_requested"]

    def cancel(self, experiment_id):
        with self._transaction():
            row = self._experiment(experiment_id)
            if row["status"] not in ("created", "queued", "running"):
                raise ServiceError(409, "experiment_terminal", "Experiment already finished")
            self._db.execute("UPDATE experiments SET cancel_requested=1 WHERE id=?", (experiment_id,))
            if row["status"] != "running":
                self._resolve_trials(experiment_id, "cancelled")
                self._finish_experiment(experiment_id)
        return self.get(experiment_id)

    def _append(self, trial_id, generation, events):
        last = self._db.execute("SELECT COALESCE(MAX(seq),0) FROM trial_events WHERE trial_id=?", (trial_id,)).fetchone()[0]
        self._db.executemany(
            "INSERT INTO trial_events VALUES (?,?,?,?,?,?,?)",
            ((trial_id, seq, generation, row["machine_id"], row["simulation_time"], row["kind"], _dump(row["data"]))
             for seq, row in enumerate(events, start=last + 1)),
        )

    def begin_trial(self, experiment_id, trial_id, generation, events):
        with self._transaction():
            if self._experiment(experiment_id)["cancel_requested"]:
                return False
            updated = self._db.execute(
                """UPDATE trials SET status='running', generation=?, started_at=?
                   WHERE experiment_id=? AND id=? AND status='queued'""", (generation, _now(), experiment_id, trial_id),
            )
            if updated.rowcount != 1:
                raise RuntimeError("Trial already started")
            self._append(trial_id, generation, events)
            return True

    def record_step(self, experiment_id, trial_id, step, elapsed, events, trace_digest=None):
        with self._transaction():
            row = self._trial(experiment_id, trial_id)
            if row["status"] != "running" or step != row["steps_done"] + 1 or step > row["steps_planned"]:
                raise RuntimeError("Invalid trial progress")
            self._append(trial_id, row["generation"], events)
            self._db.execute("UPDATE trials SET steps_done=?, simulated_seconds=?, trace_digest=? WHERE id=?",
                             (step, elapsed, trace_digest, trial_id))

    def _finish_trial(self, row, status, reason, error=None):
        if row["status"] not in ("running", "queued", "created"):
            return
        elapsed = row["simulated_seconds"]
        metrics = None
        if row["generation"] is not None:
            plan = json.loads(row["plan"])
            machines = [machine["machine_id"] for machine in plan["manifest"]["specification"]["machines"]]
            metrics = _dump(summarize_trial(machines, self._events(row["id"]), elapsed, status))
        self._append(row["id"], row["generation"], [event("TRIAL_" + status.upper(), elapsed, data={"reason": reason})])
        self._db.execute("UPDATE trials SET status=?, metrics=?, error=?, finished_at=? WHERE id=?",
                         (status, metrics, error, _now(), row["id"]))

    def finish_trial(self, experiment_id, trial_id, status, reason, error=None):
        with self._transaction():
            self._finish_trial(self._trial(experiment_id, trial_id), status, reason, error)
            self._finish_experiment(experiment_id)

    def _resolve_trials(self, experiment_id, status, error=None):
        for row in self._trials(experiment_id):
            self._finish_trial(row, status, error or status, error)

    def _finish_experiment(self, experiment_id):
        rows = self._trials(experiment_id)
        states = {row["status"] for row in rows}
        if states & {"created", "queued", "running"}:
            return
        status = "failed" if "failed" in states else "cancelled" if "cancelled" in states else "completed"
        failure = next((row["error"] for row in rows if row["error"]), None)
        self._db.execute("UPDATE experiments SET status=?, finished_at=?, error=? WHERE id=?",
                         (status, _now(), failure, experiment_id))

    def interrupt(self, experiment_id, *, shutdown=False):
        with self._transaction():
            row = self._experiment(experiment_id)
            if row["status"] not in ("queued", "running"):
                return
            if row["cancel_requested"]:
                self._resolve_trials(experiment_id, "cancelled")
            else:
                reason = "Process shut down during execution" if shutdown else "Execution interrupted by restart"
                self._resolve_trials(experiment_id, "failed", reason)
            self._finish_experiment(experiment_id)

    def recover_interrupted(self):
        with self._lock:
            ids = [row[0] for row in self._db.execute("SELECT id FROM experiments WHERE status IN ('queued','running')")]
        for identifier in ids:
            self.interrupt(identifier)

    def close(self):
        with self._lock:
            self._db.close()
