# F06 backend implementation

F06 is complete. F02-B joint contract approval remains pending.

The application factory in backend/main.py creates a FastAPI application with its own lifespan-owned SimulationService. Routes validate HTTP inputs with Pydantic and invoke the service. The service holds a SimulationManager, TelemetryService and cached samples under a reentrant lock. Each mutation operates on a deep copy, builds and serializes its response, then commits the candidate state. Failure discards the candidate, including simulation clock and sensor draws.

The demonstration factory registers two independent F04 machines by default. Both use product M, two-second process cycles and the existing illustrative physics configuration. Only the synthetic OSF rule is enabled, allowing startup inspection before faults are injected. Controls are accepted during OFFLINE and RUNNING. Registration is performed during application initialization. Runtime registration is outside the HTTP endpoint set.

GET requests read observable state or cached telemetry. Initialization and reset populate time-zero samples. Explicit stepping consumes due samples. A cached payload can have an older timestamp and eligibility decision than the current simulation clock, especially after a command or sub-cadence step. Clients must inspect payload.simulation_time. F05 range warnings remain visible. Inference eligibility grants no autonomous intervention authority.

Reset replays injected fault schedules, as defined by F04, and resets the sampler and cache. A new application instance creates a fresh factory. The service bounds each step to 60 seconds by default, configurable up to 400 seconds for this factory's cooling stability limit. The simulation remains responsible for numerical validation.

Use a single Uvicorn worker. The in-memory lock coordinates requests within one process. Multiple workers each own an independent factory. State and event history consume memory, and transactional copies cost progressively more as history grows. This local development backend has no authentication or deployment hardening and is unsuitable for public exposure. F07 must separately evaluate prediction validity, warnings and control safety.

Install and start from the repository root.

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8765 --workers 1
```

Open http://127.0.0.1:8765/docs for interactive OpenAPI documentation or /openapi.json for the schema. Run `.venv/bin/python -m backend.demo` against a fresh running instance to print and check actual request results. Use `--port` to match Uvicorn if it uses a different port.

Settings can be passed to create_app(Settings(...)) or loaded from SENTINEL_MACHINE_COUNT, SENTINEL_SAMPLE_INTERVAL, SENTINEL_MAX_STEP_SECONDS and SENTINEL_CORS_ORIGINS. The origins variable is a JSON array of explicit HTTP origins. The default permits http://localhost:5173 with GET, POST and PATCH and no credentials.

| Method | Path | Behavior |
|---|---|---|
| GET | /health | Initialized service readiness |
| GET | /api/v1/simulation | Clock and observable snapshots |
| POST | /api/v1/simulation/step | Atomic explicit advancement and due sampling |
| POST | /api/v1/simulation/reset | Reset clock, state, sensor streams and replay schedules |
| GET | /api/v1/machines | Observable machine list |
| GET | /api/v1/machines/{machine_id} | Current observable machine details |
| POST | /api/v1/machines/{machine_id}/start | Start eligible offline machine |
| POST | /api/v1/machines/{machine_id}/stop | Request deceleration |
| PATCH | /api/v1/machines/{machine_id}/controls | Apply load and RPM together |
| GET | /api/v1/machines/{machine_id}/telemetry | Cached payload and sample-time decisions |
| POST | /api/v1/machines/{machine_id}/faults | Schedule explicit synthetic fault |
| POST | /api/v1/machines/{machine_id}/maintenance | Begin timed targeted maintenance |

Example request bodies include `{"seconds":2}`, `{"load":0.6,"rpm":1500}`, `{"fault_id":"f1","kind":"OVERLOAD","severity":0.5,"injection_time":2}` and `{"kind":"REPAIR_MECHANICAL","duration_seconds":2}`.

Health returns `{"status":"ok"}`. Errors consistently return `{"error":{"code":"command_conflict","message":"Command conflicts with current machine state"}}`. Invalid schemas return 422, unknown machines 404, lifecycle conflicts 409, unsupported HTTP methods 405, unavailable lifespan 503 and unexpected internal failures 500. Rejected numerical steps return 422 with a simulation_rejected code. Internal tracebacks are restricted to server logging.
