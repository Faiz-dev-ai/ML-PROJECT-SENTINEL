# SENTINEL engineering reference for creative development

Engineering baseline `faiz-systems` at `a9a41e2c1213993c077a03d3f41c21326c278475`, plus the live visualization fields described below. The renderer can change its geometry, materials, camera, typography and interaction model. The authoritative simulation describes an abstract single-spindle machining process. It has no geometric dependency on any cabinet or factory scene. This reference records the engineering handoff for Claude's separate creative review.

## Heartbeat closeout

Compared the engineering checkpoint with the committed Stage 2 creative checkpoint `f92cd513c5f8b9543c5f0f2d6fc062619e0e9e29` using separate Git archive checkouts, builds, local services and in-memory databases. The heartbeat producer, stream schemas, client store, Playwright test and package lock are identical between those commits. The Stage 2 build changes presentation and adds the Kinetic route. The named test enters `/#/overview`. The creative worktree and its uncommitted changes were outside the comparison.

The reported failure was the poll for `connections > 1`. Its five-second default begins **after** the separate stale-state assertion. The actual test sequence is as follows.

1. Reset and connect. Wait up to 12 wall-clock seconds for four idle heartbeats. Confirm the authoritative snapshot receipt is unchanged and there is one connection.
2. Withhold incoming application frames through Playwright's WebSocket routing and advance the backend by two simulation seconds. The browser still has the paused zero-second snapshot.
3. Wait up to 10 wall-clock seconds for `Stream stale`. The browser expires contact seven seconds after its last valid state frame or heartbeat. It closes the old socket, marks retained readings stale and schedules the first reconnect after a nominal 400 ms.
4. Confirm retained snapshot receipt and displayed simulation time. Then poll for the second connection. Its snapshot is still being withheld. Confirm `Resynchronizing`, permit delivery, and use `Retry now` to verify that a fresh connection receives the authoritative two-second snapshot.

| Checkpoint | Named Chromium test | Stale visibility wait in passing traces | Time inside `connections > 1` poll |
|---|---|---|---|
| Engineering | 2 of 2 passed | 6.930–6.947 s | 0.353–0.354 s |
| Committed creative Stage 2 | 2 of 2 passed | 6.923–6.938 s | 0.353–0.354 s |

These are durations of the test assertions, rather than direct measurements of the JavaScript timer. A separate ASGI probe received an idle heartbeat after about 2.016 wall-clock seconds. No engineering or committed Stage 2 regression was reproduced. A five-second limit from the start of silence would conflict with the negotiated seven-second deadline, but the committed assertion starts later. The original failing trace was unavailable, so a delayed browser task, test routing issue or other environment condition remains unconfirmed. The test also observes transient stale and resynchronizing UI states. If the failure recurs, capture the trace, document visibility, last validated application frame, socket close, retry timer and second socket creation before changing any timeout. Physical packet blackholing and suspended-tab timing remain unverified. No timer, guard or production test behavior changed in this audit. [Browser test](../frontend/e2e/console.spec.ts#L193) · [Client watchdog](../frontend/src/live/store.ts#L127) · [Server heartbeat](../backend/api/realtime.py#L124) · [F12-A protocol](../knowledge-base/FAIZ/F12/f12-a.md)

## Simulation time and defaults

- A manual step or the playback scheduler advances **simulation seconds** for all machines atomically. Machine physics has no independent wall clock. Playback defaults to a one-second step at 1×. Its next wall-clock delay derives from `step_seconds / speed`; delayed ticks may be skipped instead of producing a catch-up burst. A stopped scheduler still accepts guarded controls and manual steps. The default maximum step is 60 seconds.
- Within a step, fault-aware integration splits at an absolute assessment grid, future fault activation, process completion and maintenance completion. The default assessment interval is one simulation second. Shorter substeps are possible. The base cooling ratio `K Δt / C` must be at most one for an accepted step. Thermal integration and threshold detection are discrete.
- The default interactive instance has two independently modeled machines, configurable from 1 to 20. Discover IDs dynamically. Each is grade M, initially `OFFLINE`, actual RPM 0, commanded RPM 1,500, requested load 0.5, process temperature 310 K and ambient temperature 298 K. Default coefficients are baseline torque 15 N·m, load coefficient 50 N·m, speed response 2 s, heat fraction 0.1, thermal capacity 10,000 J/K and cooling conductance 25 W/K. Only OSF is enabled in this interactive configuration. The isolated baseline experiment catalogue can configure the five implemented rules.
- Durable telemetry is sampled on a nominal one-simulation-second grid. At most one sample is taken at a step endpoint when due. Skipped slots are never backfilled. The live WebSocket checks for changes about every 50 ms in wall-clock time and can coalesce state updates. It is not a 20 Hz physical sensor or a guaranteed per-step clock. [Factory and revision](../backend/services/simulation.py#L38) · [Manager](../simulation/engine/manager.py#L34) · [Substeps](../simulation/faults/fault_engine.py#L390) · [Sampler](../simulation/telemetry/service.py#L22) · [Playback](../backend/realtime/playback.py#L97)

## Simulation capability matrix

**Cadence key:** **step** means each simulated substep described above, **command** means an accepted mutation at the current simulation time, and **cycle** means completion of the configured active process duration. WS means the public live stream. Sampled history may lag the current live state. Symbols `n` and `n*` denote actual and effective target RPM, `τ` is the speed response time in seconds, `L` is requested load, `T` is process temperature, `Ta` is ambient temperature, `K` is conductance and `C` is heat capacity.

| Capability | Implemented rule and authoritative state | Cadence | Public signal and controls | Limit and source |
|---|---|---|---|---|
| Rotation and acceleration | `n_next = n* + (n − n*) exp(−Δt/τ)`. The spindle has actual RPM and a separate commanded RPM. In `RUNNING`, the effective target starts from the command and can be reduced by a rotational fault. Raises or lowers speed toward the target. | Step | WS `actual_rpm`, `commanded_rpm`. `start` or `controls.rpm` requests operation. | No solved motor current, angular momentum, rotational phase, direction or torque-driven acceleration. [Speed model](../simulation/physics/rotational_dynamics.py#L1) |
| Stop and deceleration | `stop` enters `STOPPING`, disengages cutting and sets commanded RPM to zero immediately. Actual RPM decays during later steps. At or below the 1 RPM default tolerance it snaps to zero and becomes `OFFLINE`. | Command, then step | WS lifecycle and both RPM values. Use `stop`, then continue advancing time. | Pause freezes the decay. Torque/power can still be from the last step immediately after stop. [Machine transitions](../simulation/machines/machine.py#L90) |
| Operating load and cutting | `requested_load` is normalized demand `[0,1]`. Cutting is credited at a `RUNNING` endpoint with positive demand and positive actual RPM. Zero load can stop production while the spindle continues rotating. | Command for demand, step for engagement | WS `operating_load`, lifecycle and RPM. `controls.load`. REST exposes `requested_load`. | Demand is neither measured force nor percentage of rated power. No independently modeled cutter contact. [Inputs](../simulation/models/state.py#L20) · [Coupled step](../simulation/models/coupled_physics.py#L21) |
| Torque | Endpoint torque in N·m is `baseline + effective_load_coefficient × L` during cutting, baseline torque while spinning without cutting, zero at zero RPM. The fault layer zeros drive output on failure/maintenance. | Step | WS `torque_nm`, REST `observation.latest.torque`, and classifier sample `torque`. Influenced by load and overload/tool faults. | No axis-resolved forces, torque ripple, measured friction or calibrated cutting-force law. [Torque law](../simulation/physics/operating_load.py#L1) · [Fault wrapper](../simulation/faults/fault_engine.py#L237) |
| Shaft power | `P = torque × 2π n / 60`, in watts. Uses the latest endpoint actual RPM and torque. | Step | WS `mechanical_power_w`, REST `observation.latest.mechanical_power`. No independent power command. | Mechanical shaft power carries no electrical consumption or motor efficiency claim. [Power law](../simulation/physics/mechanics.py#L27) |
| Thermal state | One node. `Qgen = heat_fraction × P`, `Qout = K × (T_old − Ta)`, `T_next = T_old + (Qgen − Qout) Δt / C`. Kelvin state and watts for heat rates. Ambient can warm a cooler node. | Step | WS process and ambient K. REST latest heat generated/removed in W. Load, RPM and cooling faults influence the result. | One process temperature, with no component temperatures, gradients, spatial hotspots or fluid model. Heat removal uses the old node temperature. No ordinary ambient control route. [Energy](../simulation/physics/energy.py#L1) · [Thermal](../simulation/physics/thermal.py#L1) · [Coupling](../simulation/models/coupled_physics.py#L34) |
| Production cycles | Active spans accumulate process progress. At the configured duration, increment completed cycles and reset fractional progress. Default duration is two active simulation seconds. Zero demand pauses partial progress. Stop/failure abandons it. Maintenance clears it. | Step and cycle | WS and REST `completed_cycles`, telemetry history `operational.completed_process_cycles`. `start`, `stop`, load and timing controls affect credit. | Cycle duration does not scale with positive RPM or load. `PROCESS_COMPLETED` is an internal/experiment event and is absent from public live events. A cycle is no guarantee of a manufactured part. [Cycle accounting](../simulation/faults/fault_engine.py#L292) · [Substep accounting](../simulation/faults/fault_engine.py#L419) |
| Tool use and wear | Active cutting minutes add `Δt / 60` during active spans. Dataset wear adds 2/3/5 process minutes per cycle for L/M/H. The separately injected tool effect grows an internal proxy by `0.01 × Σ(tool severity) × active Δt` by default. It scales torque coefficient by `1 + 0.5 × proxy`. | Step for active time and proxy, cycle for dataset wear | WS `active_cutting_minutes`, `tool_wear_minutes`, torque and power. `TOOL` fault and `REPLACE_TOOL` maintenance. | Dataset wear is a process feature. It is neither elapsed cutting time nor dimensional tool loss. No tool edge mesh state or wear proxy on public telemetry. [Usage](../simulation/models/coupled_physics.py#L46) · [Fault rates](../simulation/faults/definitions.py#L44) · [Tool accumulation](../simulation/faults/fault_engine.py#L262) |
| Fault scheduling and progression | Four kinds. Faults activate at their absolute simulation timestamp on a step boundary. Active severity evolves as `min(1, severity + progression_rate × active Δt)` in the cutting state. The next substep uses the updated coefficients. | Command to schedule, steps for progression | WS `fault_active`; public `FAULT_SCHEDULED` with `injection_time`, and `FAULT_INJECTED` events. `POST faults`. | The boolean only indicates at least one active fault. No active type, ID, severity, component attribution or progress is published. Reset replays retained schedules. [Lifecycle](../simulation/faults/fault_engine.py#L155) · [Progression](../simulation/faults/fault_engine.py#L262) · [Public events](../backend/services/simulation.py#L77) |
| Cooling degradation | Effective `K = K_base × Π(1 − cooling_loss_fraction × severity)` for active cooling faults. Default loss fraction is 1. Lower conductance reduces exchange with ambient. | Step | Temperatures and REST heat removal. Inject `COOLING`; use `REPAIR_COOLING` at rest. | No flow, coolant level, plume, heat map or direct active coefficient in the wire payload. [Effective parameters](../simulation/faults/fault_engine.py#L211) |
| Mechanical overload | Scales load torque coefficient by `Π(1 + overload_gain × severity)` before the tool multiplier. Default gain is 1. Requested load remains the value set by the operator. | Step | Torque/power rise at comparable demand and speed. Inject `OVERLOAD`; `REPAIR_MECHANICAL` at rest. | Higher torque is represented. No deformation, vibration amplitude, mechanical stress field or material loss is computed. [Effective parameters](../simulation/faults/fault_engine.py#L211) |
| Rotational degradation | Effective target is commanded RPM × `Π(1 − speed_loss_fraction × severity)` and effective `τ` is base `τ × Π(1 + response_slowdown × severity)`. Defaults are loss fraction 0.5 and slowdown 1. | Step | Compare actual and commanded RPM over time. Inject `ROTATIONAL`; `REPAIR_MECHANICAL` at rest. | Ordinary acceleration and stoppage also produce RPM gaps. The gap alone cannot identify fault kind. [Effective parameters](../simulation/faults/fault_engine.py#L211) |
| Failure detection | During cutting, HDF when `T−Ta < 8.6 K` and actual `<1,380 RPM`; PWF when shaft power `<3,500 W` or `>9,000 W`; OSF when dataset wear × torque `>11,000/12,000/13,000 min·N·m` for L/M/H. TWF uses a per-tool threshold in `200–240` dataset wear minutes and failure probability `51/120` on the eligible crossing. Otherwise request tool replacement and stop. RNF probability `0.001` per eligible completed cycle. Optional independent overheat limit is unset by default. | Step for deterministic rules, cycle for stochastic rules | WS `FAILED`, zero drive torque/power, possible positive actual RPM while coasting, public failure/replacement events. Interactive factory enables only OSF. | These are synthetic rules. Real machinery safety or model predictions cannot be inferred from them. Public history omits failure tags and pre-shutdown measurements. [Thresholds](../simulation/faults/failure_rules.py#L8) · [Detection and coast](../simulation/faults/fault_engine.py#L292) |
| Maintenance and recovery | Start timed maintenance only from zero-RPM `FAILED` or `OFFLINE`. Expiry on a simulated boundary returns to `OFFLINE`. Cooling repair fixes active cooling faults. Mechanical repair fixes active overload/rotation. Tool replacement fixes active tool faults and resets dataset wear and internal proxy, retaining accumulated cutting time. General recovery clears failure state without repairing latent injected faults. | Command, then step | WS `maintenance_active` and lifecycle, public start/completion/recovered events with maintenance kind. `maintenance` takes kind and simulated seconds. | `RECOVERED` requires no remaining blocking fault or replacement need. No progress, countdown or automatic restart. For resuming, set positive requested RPM, then `start`. [Maintenance](../simulation/faults/fault_engine.py#L188) · [Recovery](../simulation/faults/fault_engine.py#L357) |
| Lifecycle and reset | `OFFLINE → RUNNING → STOPPING → OFFLINE`. Rule detection enters `FAILED` and commands zero RPM. `FAILED/OFFLINE → MAINTENANCE → OFFLINE`. Start requires positive commanded RPM and no blocking active fault/replacement. Reset restores initial lifecycle, clock, seeded state and the scheduled faults of the instance. | Command and boundaries | REST/WS lifecycle. Guarded start/stop/maintenance/reset. | Lifecycle can change before physical speed does. The playback scheduler and machine lifecycle are independent. Reset is neither a repair shortcut nor a way to erase scheduled injections. [Lifecycle](../simulation/machines/machine.py#L11) · [Fault-aware reset](../simulation/faults/fault_engine.py#L90) |

## Compatible machine architectures

| Architecture | A. Direct backend binding | B. Explicitly illustrative design | C. Requires new physics |
|---|---|---|---|
| Open-architecture precision machining | A visible motor/spindle with actual RPM, requested load, power, scalar thermal readout and process cycles. Show service access during observed maintenance. | Static fixtures and tool geometry, camera cutaway and inspection staging. | Axis travel, feed force, toolpath execution, workpiece contact and material removal. |
| Exposed spindle test rig | A single rotor, speed and load response, power and heat readouts, failure and maintenance transitions. High freedom in bearings, supports, instruments and scale. | Static shaft assembly and visually readable rotational representation. A graphic or light can encode one scalar. | Bearing loads/life, balancing, vibration, electrical drive current, rotor deformation and multi-shaft dynamics. |
| Rotary manufacturing system | Continuous spindle rotation and cycle-count changes. Convey operating state per module. | Static fixtures or carriers, with UI markers for completed process cycles. | Table indexing, conveyor flow, transfers, station occupancy, synchronized multi-axis motion and product inventory. |
| Advanced mechanical research platform | A machine per experimental object, with its own rotor, demand, process temperature and fault response. | Unconventional geometry, transparent panels, sectional views and abstract instruments. | Fluid or turbine propulsion, thrust, gear train behavior, fluid dynamics and component-specific thermodynamics. |
| Robotic machining cell | The spindle/end-effector's RPM, load and lifecycle. The rest of the cell can provide context for the spindle model. | Static or explicitly posed enclosure/robot geometry and view selection. | Forward/inverse kinematics, joint states, grasping, collisions, tool trajectories and workpiece updates. |

The exposed spindle rig and the research platform give the most freedom while keeping the main motion authoritative. Open-architecture machining offers the strongest recognizable machining context. A rotary machine or robotic cell is credible when its extra mechanisms remain static or clearly separate from the simulated spindle.

## Animation and visualization bindings

- **Spindle motion.** Use `actual_rpm × 2π / 60` for radians per simulated second. Key the physics samples by `(run_id, generation, machine_id, physics_sample_time_seconds)`. Update controls and lifecycle immediately from current state, and use a change of timestamp as the signal for a new physical sample. If smoothing, blend between observed speeds from the same generation. Keep the original telemetry values for numerical readouts. Advance geometry only while play is active and the connection is current. A manual step while paused updates the readouts and the sample key. Respect reduced motion. Reset render phase and sample buffers on a run, generation or machine change. Rotor phase is local render state. The existing binding visually limits spindle rotation to avoid aliasing and caps render-frame catch-up. A failed drive may still be coasting with positive actual RPM and zero drive power. [Existing motion binding](../frontend/src/features/factory/bindings.ts#L33)
- **Load and acceleration.** Distinguish a control request from the measured response and label a derived acceleration or speed gap accordingly. Use torque, power and temperature as independent readouts. An arbitrary geometry wobble, shape change or new moving part would not represent measured load.
- **Thermal and fault state.** Use a machine-level color scale, numeric marker or curve for process temperature. This scalar cannot justify locating a hot spot. Treat fault flags and events as observations. If presenting a named scenario, label the fault command as the operator's scenario and show actual outcomes separately. Preserve physically valid out-of-domain readings.
- **Maintenance and production.** Drive an indicator or status transition from maintenance start/completion, actual zero speed and `completed_cycles`. Use the first snapshot after connecting or changing generation as a baseline. Compute the delta between consecutive observations of the same machine in that generation. A delta above one is valid when steps coalesce. Show the aggregate count and time of observation. The stream supplies no individual cycle timestamps. Use history times for supported events. Models of door/tool motion can be illustrative and must not imply those motions occur in the simulator.
- **Interventions.** Distinguish requested command, accepted execution and applied state. `recorded` has no mechanical effect, and a `rejected` or `failed` outcome changes no authoritative operating display. For an executed command, follow the authoritative state and actual shaft response. Never use heuristic visual effects to imply an ML diagnosis or executed action.

A sampled `productive` flag, maintenance countdown and operator-visible scenario details remain potential additions for separate review. Keep private failure labels, stochastic state and fault-progression internals outside classifier features and the general scene contract.

## Frontend integration contract in use

Use the running API's `/openapi.json` and `/docs`. Local development uses one backend worker and an explicit browser CORS origin. Default ports are `8765` for the API and `5173` for the frontend. Bind the browser API location through configuration instead of assuming a deployment URL.

| Method and path, relative to `/api/v1` | Purpose and payload |
|---|---|
| `GET /simulation`, `GET /machines`, `GET /machines/{id}` | Current observable state. A machine view has `observation` (configuration, mathematical state, requested load, commanded speed, environment, lifecycle and nullable `latest` step result), grade, dataset wear, completed cycles and simulation time. |
| `GET /machines/{id}/telemetry` | Cached six-feature sample, compatibility and inference eligibility. `payload.simulation_time` is the sample time, while the outer `simulation_time` is current plant time. |
| `PATCH /machines/{id}/controls` | One or both of `{"load":0.6,"rpm":1800}`. Load `[0,1]`. RPM nonnegative and strictly positive when running. Set controls only when `OFFLINE` or `RUNNING`. |
| `POST /machines/{id}/start`, `POST /machines/{id}/stop` | No JSON body needed. Return current machine view. |
| `POST /machines/{id}/faults` | `{"fault_id":"reference_cooling","kind":"COOLING","injection_time":6,"severity":0.4,"progression_rate":0.04}`. ID unique per machine. Injection time is absolute simulation seconds, severity `[0,1]` and rate nonnegative per active second. |
| `POST /machines/{id}/maintenance` | `{"kind":"REPAIR_COOLING","duration_seconds":3}`. Allowed kinds also include `REPLACE_TOOL`, `REPAIR_MECHANICAL`, `GENERAL_RECOVERY`. |
| `GET /scheduler`, `PATCH /scheduler` | Status plus generation. PATCH accepts `speed` (0.1–16), `step_seconds` (0.01 to the configured max), `inference_enabled` and `inference_interval` (0.01–3600 simulated seconds). |
| `POST /scheduler/play`, `/scheduler/pause`, `/scheduler/resume` | No JSON body. Advance or hold simulation time. Play leaves offline machines offline. |
| `POST /simulation/step`, `/simulation/reset` | Step with `{"seconds":4}` while paused. Reset pauses and creates a new generation at zero seconds. Reset does not delete history. |
| `GET /history/runs`, `/history/runs/{run_id}/generations`, `/history/{kind}` | `kind` is telemetry, prediction, intervention or event. Page by exclusive `after` and `next_after`. Per-kind filters include machine, generation and inclusive time limits. Durable ID order can differ from simulated event-time order. |
| `GET /intelligence/status`, `/intelligence/mode`; `POST /machines/{id}/inference`; `GET /machines/{id}/predictions`, `/predictions/latest`, `/interventions` | V1 availability, monitoring and recorded actions. Treat inference as an explicit guarded request. Existing `PATCH /intelligence/mode` is gated by server configuration. Do not enable autonomous mode. |

`GET /health` is outside `/api/v1`. Find the current `generation` in `GET /api/v1/scheduler` or WS state. Send `X-Simulation-Generation: <token>` on every live mutation. It is an opaque 32-character lowercase token under the atomic server-side guard. Missing gets `428`, malformed gets `400`, stale gets `412`. On stale rejection, reload state and ask the operator to retry in the new context. Do not replay the mutation. Internal revision advances on committed simulation mutations and protects inference freshness with generation and sample time. Public WS sequence is connection-scoped ordering and is not a state revision or authorization token. Stored prediction correlation can contain `state_revision`, but general WS state does not expose it. [REST](../backend/api/routes.py) · [Generation guard](../backend/api/dependencies.py#L15) · [Revision](../backend/services/simulation.py#L265) · [Intelligence REST](../backend/api/intelligence.py)

### Read-only real-time connection

Open `/api/v1/stream` as a WebSocket and offer `sentinel.heartbeat.v1`. The browser origin must be permitted. The accepted subprotocol carries the same `schema_version: "1.0.0"` as the state stream. The server still has a legacy mode for clients without an offer. A new frontend should negotiate the heartbeat.

| Frame | Contents and handling |
|---|---|
| `snapshot` | Sequence 1 on connect, `history_cursor`, full `state` and empty `records`. Adopt state before enabling controls. |
| `update` | Next sequence, full `state`, highest `history_cursor`, and a bounded delta of history `records`. Replace state atomically. |
| `resync` | Next sequence, full `state` and current cursor, but no records. Query history if more than 100 records were missed. Deduplicate by record ID. |
| `heartbeat` | `{schema_version,type,sequence}` only. Confirms contact, using the last state sequence as a watermark. It does not advance sequence, time, history cursor or authoritative snapshot age. Reject a heartbeat that refers to an unseen state. |

`state` holds `run_id`, `generation`, `simulation_time`, `scheduler`, `intelligence` and `machines`. On change of run or generation, discard the active timeline and any interpolation state for the previous generation. Keep previous history separate. Check every history record's generation, even if it arrives alongside a newer state. A slow or disconnected view should show retained values as stale, stop state-driven motion and disable control requests until fresh contact and authoritative state are restored. The reference transport allows five seconds to obtain an initial snapshot, expires validated contact after seven seconds and reconnects with bounded backoff starting at 400 ms. A paused simulation can have current contact even when the last rendered snapshot is old. [Stream models](../backend/realtime/models.py#L89) · [Collection](../backend/api/realtime.py#L85) · [Protocol and recovery](../knowledge-base/FAIZ/F12/f12-a.md)

### Cycle count and physics sample clock

Both are additive members of each `state.machines[]` object in `snapshot`, `update` and `resync` frames. V1 envelope version, sequence rules, REST payloads and classifier features keep their existing shape. Older consumers that ignore unknown members can still parse the frame. The current frontend accepts both members as optional so it also accepts older backends. On those backends an absent value is unavailable. The existing cycle total can be read from the REST machine view as a fallback.

| Field | Source and units | Timeline semantics |
|---|---|---|
| `completed_cycles` | Nonnegative integer. The authoritative completed process cycle count on the same locked machine observation used by REST `completed_cycles`. | Cumulative per machine through the current generation. Only actual process completions add to it. Reset clears it to zero. Reconnect returns the current total. |
| `physics_sample_time_seconds` | Nonnegative number or `null`. The authoritative machine simulation endpoint in **elapsed simulation seconds** when the observation has a committed `latest` physics result. It accompanies the observed actual RPM, process temperature and latest-step torque and power. | `null` at startup and after reset until the first positive committed physics step in that generation. A positive manual step updates it even while paused and even when the telemetry sampling grid has not emitted a new record. Reconnect and resync report the latest committed endpoint for the current generation. |

Commands and zero-duration, rejected or rolled-back steps cannot advance sample time or add completed cycles. An offline machine that receives a thermal step gets a physics timestamp even though it completes no cycles. While paused, a heartbeat only confirms contact. A state update can report a changed command or lifecycle at the same physics timestamp. The timestamp does not represent receipt time, the cached telemetry time, individual substeps, a cycle completion time or a unique command revision. A new sequence-one snapshot may repeat the physics time from before reconnect. When the clock changes generation, clear previous render samples and reset the cycle baseline. [Stream projection](../backend/api/realtime.py#L85) · [Committed machine observation](../backend/services/simulation.py#L183)

### Captured payloads and command example

The following values came from the updated backend with a fresh two-machine in-memory instance. Machine 001 was set to load 0.6 and 1,800 RPM, started, then stepped by one and three seconds. This is the actual machine entry from the paused WS snapshot at `t=4`.

```json
{
  "machine_id": "machine_001",
  "lifecycle": "RUNNING",
  "actual_rpm": 1556.396490174097,
  "commanded_rpm": 1800.0,
  "operating_load": 0.6,
  "torque_nm": 45.0,
  "mechanical_power_w": 7334.345669405821,
  "process_temperature_k": 310.10600056567495,
  "ambient_temperature_k": 298.0,
  "tool_wear_minutes": 6.0,
  "active_cutting_minutes": 0.06666666666666667,
  "completed_cycles": 2,
  "physics_sample_time_seconds": 4.0,
  "fault_active": false,
  "maintenance_active": false,
  "latest_prediction": null
}
```

The reset test observed `{"completed_cycles":0,"physics_sample_time_seconds":null}` in the new generation. In the runtime probe, the offline second machine reported zero cycles and a `4.0` sample timestamp after the same four seconds of thermal stepping.

The matching `GET /api/v1/machines/machine_001/telemetry` response was as follows.

```json
{
  "cached": true,
  "simulation_time": 4.0,
  "payload": {
    "schema_version": "1.0.0",
    "machine_id": "machine_001",
    "simulation_time": 4.0,
    "features": {
      "air_temperature": 298.0,
      "process_temperature": 310.10600056567495,
      "rotational_speed": 1556.396490174097,
      "torque": 45.0,
      "tool_wear": 6.0,
      "product_type": "M"
    }
  },
  "compatibility": {"status": "WITHIN_OBSERVED_RANGES", "warnings": []},
  "inference": {"eligible": true, "reason": "active machining", "warnings": []}
}
```

The following idle frame reused state sequence 1 while the backend remained paused.

```json
{"schema_version":"1.0.0","type":"heartbeat","sequence":1}
```

Use an isolated backend for the example. In one terminal, run the API from the repository root.

```sh
SENTINEL_HISTORY_DATABASE=:memory: SENTINEL_EXPERIMENT_DATABASE=:memory: \
  SENTINEL_INTELLIGENCE='{"allow_autonomous":false}' SENTINEL_SCHEDULED_INFERENCE=false \
  .venv/bin/python -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8765 --workers 1
```

In a second terminal, issue the same guarded operations exercised by the isolated probe.

```sh
API=http://127.0.0.1:8765/api/v1
GEN=$(curl -fsS "$API/scheduler" | jq -er '.generation')
curl -fsS -X PATCH "$API/machines/machine_001/controls" \
  -H "X-Simulation-Generation: $GEN" -H 'Content-Type: application/json' \
  -d '{"load":0.6,"rpm":1800}'
curl -fsS -X POST "$API/machines/machine_001/start" -H "X-Simulation-Generation: $GEN"
for seconds in 1 3; do
  curl -fsS -X POST "$API/simulation/step" -H "X-Simulation-Generation: $GEN" \
    -H 'Content-Type: application/json' -d "{\"seconds\":$seconds}"
done
curl -fsS "$API/machines/machine_001/telemetry"
```

Other captured observations distinguish command receipt from the next physics update. At `t=0`, starting produced `RUNNING`, 0 actual RPM and null torque/power. At `t=1`, actual RPM was 708.245. At `t=4`, the machine had two cycles and six dataset wear minutes. The cooling fault scheduled then was observed to activate at `t=6`. Stop at `t=12` set commanded RPM to zero while actual speed remained 1,795.538 RPM and the wire still reported the prior 45 N·m. At `t=13`, speed fell to 1,089.049 RPM, latest torque was 15 N·m and cutting minutes were unchanged. The machine was observed `OFFLINE` at `t=33`, after which three seconds of cooling repair produced `MAINTENANCE_COMPLETED` and `RECOVERED` at `t=36`. Another machine at 0.95 load and 1,700 commanded RPM recorded `FAILURE` at `t=166` in the OSF-only interactive configuration. After reset, an old-generation start returned `412 stale_generation`.

### Guided demonstration presets

The existing presets are frontend data and are not a separate backend endpoint. Their reviewed flow sets controls, optionally schedules a fault at current simulation time plus the delay, starts the machine, then starts playback. Use fresh state, a paused scheduler, a stationary offline target without an active fault and monitoring-only mode with autonomy disabled. A previously scheduled but inactive fault can still exist. Recheck context between commands. The sequence is not a single transaction, so an accepted intermediate step can survive a later failure or cancellation. Scenario intent should stay visibly separate from measured outcome.

| Preset | Load | Commanded RPM | Fault kind | Delay (s) | Initial severity | Progression per active second |
|---|---:|---:|---|---:|---:|---:|
| Normal operation | 0.50 | 1,500 | None | — | — | — |
| Progressive overload | 0.65 | 1,500 | `OVERLOAD` | 8 | 0.15 | 0.02 |
| Cooling degradation | 0.50 | 1,500 | `COOLING` | 8 | 0.20 | 0.015 |
| Tool degradation | 0.55 | 1,500 | `TOOL` | 8 | 0.15 | 0.02 |
| Rotational degradation | 0.50 | 1,500 | `ROTATIONAL` | 8 | 0.15 | 0.025 |

[Preset values](../frontend/src/features/factory/demo-presets.ts#L8) · [Setup and command sequence](../frontend/src/features/factory/demo.ts#L14)

An isolated plant-only probe used the same preset load, RPM and fault settings with paused one-second manual steps through `t=20`. Each programmed fault activated at `t=8`. All five machines remained `RUNNING` at the endpoint, with ten completed cycles and 30 dataset wear minutes. At the same demand and elapsed time, the overload increased torque by **12.025 N·m** over a run without the fault. Cooling added **0.104 K** to process temperature, the tool proxy added **0.408 N·m** to torque and rotational degradation reduced actual speed by **275.855 RPM**. These are measured effects at one simulated instant. They are useful for choosing readable scales and do not establish expected failure or calibrated real-world magnitudes.

### ML boundary and verification scope

V1 monitoring is available when a compatible model service is configured. Default status is `unconfigured`, `monitoring_only`, `autonomous_permitted: false` and no prediction. Availability can also be `untested`, `available` or `degraded`. The latest prediction can be null or refer to an earlier sample. Check correlation and provenance. Show a score as a model score and dataset warnings as coverage information. State from different revisions or generations cannot authorize a response. Public intervention records carry `authorized`, `outcome`, `reason`, nullable `applied_state`, command, correlation and provenance. The internal durable V2 receipt ledger has no live V2 publisher or frontend endpoint. In the isolated verification, unconfigured inference returned `503` and an attempt to select autonomy returned `403`.

The original capability review passed 550 backend and 22 targeted frontend tests, plus four committed-checkpoint Chromium runs. With the visualization fields, **553 backend and 52 frontend tests passed**. The unchanged heartbeat browser test passed against the updated backend with both the previously approved console bundle and the updated bundle. TypeScript, lint and the production build passed. The API/stream sample probe used default physics and disposable storage. Live V2, weighted models, physical packet blackholing, suspended-tab timing and the uncommitted creative implementation remain outside those results.

F02-B remains provisional pending joint approval. F07-B still requires Haridhar's authenticated session lifecycle, durable receipt acknowledgements, restart reconciliation and isolated live closed-loop verification. A trusted weighted model release or resolution of its rebuild discrepancy is still required. F11-C remains locked. [Contract draft](../contracts/drafts/f02b-v2.md) · [F07-B boundary](../knowledge-base/FAIZ/F07/f07-b-infrastructure.md)
