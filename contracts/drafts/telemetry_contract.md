# PROVISIONAL telemetry contract — joint approval required

Status: proposed only; neither a final schema nor an implemented API. AI4I is provisionally accepted as the statistical reference. Haridhar's confirmation and joint approval of this nested structure are outstanding.

Proposed nested message (illustrative values):

```json
{
  "schema_version": "1.0.0",
  "machine_id": "machine_001",
  "simulation_time": 120.5,
  "features": {
    "air_temperature": 298.0,
    "process_temperature": 310.0,
    "rotational_speed": 1500.0,
    "torque": 40.0,
    "tool_wear": 100.0,
    "product_type": "M"
  }
}
```

`schema_version` and `machine_id` are strings; `simulation_time` is a non-negative finite JSON number in simulation seconds. The five numerical measurements inside `features` are finite JSON numbers (not booleans or strings); `product_type` is exactly L, M or H. Machine ID, simulation time and schema version are metadata and must not enter the ML feature vector. This is a draft payload, not a validator or endpoint.

| Candidate model feature if AI4I is selected | Unit/domain | Proposed source |
|---|---|---|
| air_temperature | K, finite >=0 | Environment.ambient_temperature |
| process_temperature | K, finite >=0 | MachineState.process_temperature |
| rotational_speed | RPM, finite >=0 | MachineState.actual_rpm |
| torque | N m, finite >=0 | Derived quantity |
| tool_wear | dataset-compatible process wear minutes, finite >=0 | Separate proposed feature state; direct mapping from MachineState.tool_usage_minutes is invalid |
| product_type | L, M, H | External scenario input; not yet in model |

AI4I advances tool wear by 2/3/5 minutes per L/M/H process. F02-A tracks actual active cutting time in minutes. These must remain separate. A future adapter or process-cycle model requires approval; none is implemented here. Offline, stopping and maintenance states require explicit inference eligibility rules. Do not classify zero-speed machinery blindly with a model trained on active machining observations.

Proposed inference cadence: configurable 1 Hz of simulation time when eligible, using a coherent current snapshot. The CSV has no timestamp column, so this cadence is an engineering proposal rather than a measured sampling rate. Ordering, precision, missing values, state eligibility and versioning require joint approval.

Internal simulation data: commanded RPM, demand, engagement, cooling parameters, thermal capacity and heat rates. Do not automatically add these to the feature vector. Hidden fault labels and future injected-fault identifiers must never be ML inputs.

Timing issue to resolve: StepResult heat removal uses the old temperature; torque/power use endpoint RPM and current commands. A future telemetry adapter must recompute a coherent endpoint snapshot if required rather than treating every step quantity as a simultaneous measurement.

No learned predictions are generated here. Dataset selection is provisional; feature mapping, process-cycle semantics, preprocessing and realistic ranges remain open.
