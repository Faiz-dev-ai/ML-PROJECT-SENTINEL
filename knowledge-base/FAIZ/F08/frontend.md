# Frontend integration reference

Install with `.venv/bin/python -m pip install -r requirements-dev.txt`. Start the backend with:

```sh
.venv/bin/python -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8765 --workers 1
```

HTTP schemas are published at `/openapi.json` and browsable at `/docs`. The default browser origin is `http://localhost:5173`. Configure other development origins with the existing `SENTINEL_CORS_ORIGINS` list. The WebSocket accepts configured browser origins and also supports clients with no Origin header.

| Method and path | Request | Response |
|---|---|---|
| GET `/api/v1/scheduler` | None | Scheduler status |
| POST `/api/v1/scheduler/play` | None | Starts automatic steps and returns scheduler status |
| POST `/api/v1/scheduler/pause` | None | Pauses and returns scheduler status |
| POST `/api/v1/scheduler/resume` | None | Resumes and returns scheduler status |
| PATCH `/api/v1/scheduler` | JSON with one or more of `speed` (0.1–16), `step_seconds` (0.01 through the configured maximum), `inference_enabled` (boolean), `inference_interval` (0.01–3600 simulated seconds) | Updated scheduler status |
| GET `/api/v1/simulation` | None | Current `simulation_time` and machine views |
| POST `/api/v1/simulation/step` | `{"seconds":1}` | Simulation view. Requires playback paused |
| POST `/api/v1/simulation/reset` | None | Simulation view at zero. Pauses and creates a generation |
| POST `/api/v1/machines/{machine_id}/start` | None | Machine view. Playback alone does not start an offline machine |
| POST `/api/v1/machines/{machine_id}/stop` | None | Machine view. Stopping decelerates during subsequent steps |
| PATCH `/api/v1/machines/{machine_id}/controls` | `{"load":0.5,"rpm":1500}` or either field alone | Updated machine view |
| GET `/api/v1/history/runs` | Optional `after`, `limit` | Run page |
| GET `/api/v1/history/runs/{run_id}/generations` | Optional `after`, `limit` | Generation page |
| GET `/api/v1/history/telemetry` | History filters | Telemetry page |
| GET `/api/v1/history/prediction` | History filters | Prediction page |
| GET `/api/v1/history/intervention` | History filters | Intervention page |
| GET `/api/v1/history/event` | History filters | Fault, failure and maintenance event page |

Scheduler status contains `playing`, `speed`, `step_seconds`, `simulation_time`, `generation`, `inference_enabled`, `inference_interval`, `inference_in_flight`, `inference_status` and nullable `last_error`. Treat the clock and all duration and interval readings as seconds. Status describes whether the loop is running and when inference is unavailable, waiting or invalidated.

All pages return `{"items":[...],"next_after":null}`. When present, use the numeric `next_after` as the exclusive `after` on the next request. Pages are oldest first by ID, default to 100 rows and permit up to 200. History filters additionally accept `machine_id`, `generation`, and inclusive `from_time` and `to_time`. Run rows contain `id`, `run_id`, `started_at`, and nullable `ended_at`. Generation rows contain `id`, `generation`, `run_id`, `started_at`, and `reason` (`startup` or `reset`). Dates are UTC ISO strings.

History rows contain `id`, `generation`, `machine_id`, `kind`, `simulation_time`, and `payload`. Telemetry payloads have the existing F05 `telemetry` and `operational` objects. Prediction and intervention payloads use the F07 models and retain `provenance`. Event payloads contain `type` and may have `maintenance_kind` or `injection_time`. Event types include `FAULT_SCHEDULED`, `FAULT_INJECTED`, `FAILURE`, `FAILURE_CONDITION`, `MAINTENANCE_STARTED`, `MAINTENANCE_COMPLETED`, `TOOL_REPLACEMENT_DUE` and `RECOVERED`. F07 status and direct inference remain at `GET /api/v1/intelligence/status` and `POST /api/v1/machines/{machine_id}/inference`.

## WebSocket

This describes the original state frame format. The [F12-A heartbeat extension](../F12/f12-a.md) adds optional connection health frames through explicit WebSocket subprotocol negotiation.

Connect to `ws://127.0.0.1:8765/api/v1/stream`. Each JSON message has these fields:

| Field | Meaning |
|---|---|
| `schema_version` | `"1.0.0"` |
| `type` | `snapshot` on connect, `update` on change, or `resync` when more than 100 history records accumulated |
| `sequence` | Integer starting at 1 per connection and increasing by one for each transmitted message |
| `history_cursor` | Highest durable history row ID visible at the time of the message |
| `state` | Full current state with `run_id`, `generation`, `simulation_time`, `scheduler`, `intelligence`, and `machines` |
| `records` | Rows since the last frame's history cursor, in ascending ID order. Empty on snapshot and resync |

Each machine has `machine_id`, `lifecycle`, `actual_rpm`, `commanded_rpm`, `operating_load` (requested demand in [0,1]), `torque_nm`, `mechanical_power_w`, `process_temperature_k`, `ambient_temperature_k`, `tool_wear_minutes` (dataset process wear), `active_cutting_minutes`, `fault_active`, `maintenance_active`, and nullable `latest_prediction`. Torque and power are null until the first physics step. Lifecycle values are `OFFLINE`, `RUNNING`, `STOPPING`, `FAILED` and `MAINTENANCE`. Use **actual RPM** and lifecycle to animate the machine. Display commanded RPM separately. Provenance is `external_service` or `test_fixture` for predictions with a source.

Apply each message's full state. Messages can coalesce several simulation steps. When generation changes, replace the active timeline and clear interpolation state because simulation time can reset to zero. An old-generation audit row can arrive after reset if an in-flight inference completed late. Use that row's generation to keep it out of the current timeline. A slow client never blocks simulator advancement. The backend can close a blocked connection with code 1013. Reconnect with backoff and accept a fresh snapshot, then query history using the last saved cursor if intermediate records matter. Apply the same history recovery on `resync` and deduplicate rows by ID. The stream does not accept control commands.

REST errors use `{"error":{"code":"...","message":"..."}}`. Common statuses are 409 for state conflicts, 422 for invalid parameters and 503 for unavailable history or service. The scheduler pauses on a failed automatic step and exposes the reason as `last_error`. The backend currently assumes a local development process with one worker.
