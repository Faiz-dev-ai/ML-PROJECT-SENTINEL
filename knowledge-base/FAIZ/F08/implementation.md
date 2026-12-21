# F08 implementation

F08 is complete after engineering audit. F02-B final joint approval and F07-B live integration with Haridhar remain pending.

## SQLite and transactions

The app lifespan owns a SQLite connection with foreign keys enabled and schema version 1 set through `PRAGMA user_version`. Initialization creates the schema in one transaction and rejects unknown versions. There are no migrations beyond initial creation.

| Table | Contents and keys |
|---|---|
| `runs` | Integer pagination ID, unique run ID, and UTC start and clean shutdown timestamps. Each app startup creates a run. |
| `generations` | Integer pagination ID, unique generation ID, run foreign key, UTC timestamp and startup or reset reason. |
| `records` | Integer history cursor, generation foreign key, machine ID, kind, simulation time, internal record key and JSON payload. A unique key on generation, machine, kind and record key prevents duplicate inserts. |

Indexes serve run, kind, machine and generation queries. SQL binds all user values. A sample key identifies its timestamp within a machine and generation. A request ID identifies a prediction and associated intervention, including rejected requests. Each observable simulator event uses its ordinal within the generation, while each scheduled fault uses a separate deduplication key. Durable event payloads expose event types, maintenance kind when applicable, and scheduled time without internal fault severity, failure labels or diagnostic measurements.

The simulation commits SQLite writes before publishing a candidate machine state. An inference cycle wraps the simulator command and audit rows in one transaction. Failure rolls back both, including the live revision and cache. A storage error returns HTTP 503 and pauses automatic playback on a failed step. Reset creates a new generation and keeps the old rows. A restart records a new run with a fresh simulator. The database does not restore live machine state. Records grow with use and have no automatic retention policy.

## Playback and inference

A paused app owns one asyncio playback task. Play and resume are idempotent. Step size advances simulation time, while speed controls wall time between steps using a monotonic clock. Playback does not take a larger numerical step or run a burst of steps after falling behind. Existing numerical limits still apply. Manual steps return 409 while playback is active. Reset pauses playback and initializes a fresh generation. One simulation lock protects manual commands, automatic steps, and inference decisions. Sleeps, external HTTP, and WebSocket writes happen outside it.

Scheduled inference defaults to disabled. Enable it with the scheduler PATCH and set a cadence in simulation seconds. The scheduler only considers eligible current F05 samples and attempts a sample at most once per machine. Each due step can give one inference batch a bounded wall time window before stepping again. If the response misses that window, playback continues and F07 records a stale response without applying it. There is no queue of missed batches. The first eligible machine rotates to avoid repeatedly giving it priority when an intervention invalidates the shared revision. A pause, reset or playback configuration change invalidates scheduled authorization. F07 also checks simulation generation, revision, mode, data compatibility, and safety limits. Monitoring remains the default even when the operator permits autonomous mode.

Shutdown wakes and joins the loop, revokes scheduled authorization and drains an in-flight HTTP request through the existing client transport timeouts before closing the intelligence client and the database. A read timeout is a transport inactivity limit. The inference authorization window does not cancel the upstream request. Manual inference and the F07 integration API remain available independently of the playback toggle.

## Configuration and verification

Use one Uvicorn worker. The development app assumes one process owns the active simulation. The history path defaults to `.sentinel/history.sqlite3` for the Uvicorn factory and can be set with `SENTINEL_HISTORY_DATABASE`. Programmatic `Settings()` defaults to an isolated in-memory database. Other environment settings are `SENTINEL_PLAYBACK_STEP` (1 second), `SENTINEL_SCHEDULED_INFERENCE` (false), `SENTINEL_INFERENCE_INTERVAL` (1 simulated second) and `SENTINEL_INFERENCE_WINDOW` (0.75 wall seconds). Upstream connection and autonomous permission remain under F07 intelligence settings.

`.venv/bin/python -m pytest tests/simulation backend/tests -q` passed 460 tests with zero failures and skips. This includes all 445 pre-F08 tests and 15 F08 tests. The known Starlette TestClient AnyIO alias deprecation warning remains and does not affect execution. `pip check` found no broken requirements. F08 tests cover restart and reset history, deduplication, rollback after database errors including two-machine atomicity, unsupported schema versions, playback and manual conflicts, clean shutdown, multiple sockets, slow-client resync, reconnect, scheduled inference, reset during an outstanding response, staleness, and observable data boundaries. The audit found no implementation defect requiring correction.

`.venv/bin/python -m backend.realtime.demo` ran real loopback Uvicorn, HTTP and WebSocket clients against a temporary SQLite file. The first frame was at 0.00 s. At 1.00 s it showed 590.20 RPM and 40.00 Nm. Pause held at 1.00 s. Resume reached 791.45 RPM at 1.50 s. After clean shutdown, the second server retrieved seven telemetry records from the old generation while its live clock was at zero, then shut down cleanly. Scheduled inference tests use a labeled F07 fixture. Haridhar's live service was not used.
