# F07 integration infrastructure

F07-A, Faiz's integration infrastructure, is complete. F07-B live integration with Haridhar and F02-B final joint contract approval remain pending.

## Architecture and wire contract

F06's application lifespan creates the integration service and its HTTPX client. The client sends a single POST to the operator-configured service endpoint. It uses connection pooling, bounded HTTPX phase timeouts and a 64 KiB response limit. The service must return uncompressed UTF-8 JSON with unique member names. Redirect following and environment proxies are disabled. Application shutdown closes the client. There is no periodic polling.

The request has `schema_version: "1.0.0"`, a `correlation` object, and the unchanged nested F05 `telemetry` object. Correlation contains `request_id`, `machine_id`, `sample_id`, `simulation_time`, `generation`, and `state_revision`. The upstream must echo that entire object. The request excludes actual failures, fault parameters, internal state and intervention history.

The response uses `schema_version: "1.0.0"`, the echoed correlation, `prediction_valid`, `predicted_class`, `model_score`, `anomaly_detected`, `anomaly_score`, `risk_level`, `contributing_features`, `model_version` and optional `intervention`. Classes are `normal` or `failure`, with null allowed for invalid results. Model and anomaly scores are finite values in [0,1] or null where permitted. The score is an uncalibrated model output. Risk levels are `low`, `medium`, `high`, or `unknown`. Contributing feature names must come from the six transmitted features. Strict schemas reject unsupported versions, extra fields, unknown commands, invalid values and inconsistent outputs.

Prediction describes model output. The external controller chooses the requested command. Faiz's service validates that command against local simulator state and either applies it through F06 or records the rejection. The backend never selects a command from the class, score or risk level.

## Authorization and concurrency

The backend captures an eligible cached sample at the current endpoint, including its simulation generation, revision and mode revision. HTTP runs outside the F06 mutation lock. Before any action, the same lock protects checks of the echoed correlation, prediction validity, generation, revision, maximum elapsed wall time, mode, command time window, duplicate ID, lifecycle, compatibility and controls. Every successful state change invalidates old snapshots. A newly due sample is required after such a change. Zero-length steps preserve the unchanged snapshot. The revision covers the whole simulation, so even a mutation to another machine can conservatively invalidate an outstanding request.

Monitoring is the startup mode even when the operator permits autonomous execution. Enabling it requires explicit server configuration and a mode PATCH. A change away from a mode and back invalidates the authorization context of an outstanding response. Rejected upstream responses only update availability. Valid but stale responses can be inspected in prediction history. Latest prediction shows a historical observation from the current generation and carries no current authorization.

Commands contain `command_id`, `issued_at`, `expires_at`, `command`, and `parameters`. Issue and expiry use simulation seconds. A command must be valid at the captured endpoint. No action can follow a reset, step, manual command, maintenance or failure that occurred during inference.

| Command | Parameters | Backend behavior |
|---|---|---|
| CONTINUE | Empty object | Records no change. Independent failure handling continues. |
| WARN | `reason`, `severity` of info or warning | Records an advisory. |
| REDUCE_LOAD | `target_load` | Requires a strict reduction to at least the configured minimum load and an existing RPM request inside the configured range. |
| ADJUST_SPEED | `target_rpm` | Allows a strict reduction inside the configured RPM range when load is at least its configured minimum. |
| CONTROLLED_SHUTDOWN | `reason` | Invokes the F06 stop command. Actual deceleration occurs on later steps. |
| START_MAINTENANCE | `reason`, `kind`, `duration_seconds` | Denied by this running-machine inference workflow. Use the F06 maintenance API after the spindle stops. |
| REPLACE_TOOL | `reason`, `duration_seconds` | Denied by this workflow. Use the F06 REPLACE_TOOL maintenance plan on a stopped machine. |
| RESUME_OPERATION | `target_load`, `target_rpm` | Denied by this workflow. Use F06 controls and start only after manual review and simulator checks. |

The gates require a current running and cutting state. Machine-changing commands are denied when any feature falls outside the observed dataset ranges. Monitoring and non-mutating advisories can still use such observations. Limits are illustrative simulation settings and the AI4I marginal ranges and synthetic failure rules have no industrial certification. The integration cannot clear a failure, restart a stopped spindle, disable simulation assessment, or bypass the F06 command transaction. Subsequent simulation steps still apply independent checks to the actual machine dynamics.

Prediction and intervention histories are bounded and retain old-generation records for audit until eviction. The latest endpoint excludes stale responses and old generations. Duplicate command IDs are scoped by machine and generation. A separate bounded ledger remembers processed IDs even after history eviction. At capacity, further commands are rejected until reset creates a new generation. Histories and deduplication are volatile and process-local.

## API

| Method and path under /api/v1 | Result |
|---|---|
| GET /intelligence/status | Last observed availability, provenance, and mode. No upstream probe. |
| GET /intelligence/mode | Current mode and server permission. |
| PATCH /intelligence/mode | Set mode with `{"mode":"monitoring_only"}` or `{"mode":"autonomous"}`. |
| POST /machines/{machine_id}/inference | Run one inference cycle. Returns a prediction record and any action outcome. |
| GET /machines/{machine_id}/predictions/latest | Latest correlated nonstale result in this generation, or null. |
| GET /machines/{machine_id}/predictions | Bounded prediction history, newest completed request first. |
| GET /machines/{machine_id}/interventions | Bounded requested-command history, with authorization, reason and actual applied control state when executed. |

Inference precondition conflicts return 409. Upstream outages or absent configuration return 503, timeouts return 504 and invalid or incompatible upstream responses return 502. A successfully decoded prediction with a denied command returns its record and reason. Cache reads and status/history reads consume no samples and make no upstream calls. Model output is never synthesized on failure.

## Configuration and outstanding work

Set `SENTINEL_INTELLIGENCE` to a JSON object in the backend environment or pass `IntelligenceSettings` to the app factory. Keys include `base_url` (an HTTP(S) origin), `endpoint` (default `/predict`), `timeout` (2 s per HTTPX phase by default), `max_response_age` (5 s authorization deadline), `allow_autonomous` (false), `min_load` (0.1), `min_rpm` (1200), `max_rpm` (1800), `history_limit` (100 per history), and `command_limit` (1000 per generation). The age check denies late execution even when the service responds successfully. It does not cancel an in-progress HTTP read. Without an origin, inference is disabled and status is unconfigured.

The application assumes one local development process. Public authentication, runtime operator identity, persistence, scheduling and multi-worker coordination are separate work. The current development mode endpoint relies on server permission and the local operator boundary. Autonomous mode should remain disabled until the real service contract and simulator envelope have been reviewed.

Haridhar and Faiz still need to agree on the service origin and endpoint, correlation/version envelope, class and score semantics, calibration claims, feature preprocessing, controller command parameters and identifiers, and model version format. F02-B approval and live end-to-end integration remain pending.
