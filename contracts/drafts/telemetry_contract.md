# PROVISIONAL telemetry contract — joint approval required

Status: proposed only; neither a final schema nor an implemented API. Dataset selection and Haridhar's approval are outstanding.

| Candidate model feature if AI4I is selected | Unit/domain | Proposed source |
|---|---|---|
| air_temperature | K, finite >=0 | Environment.ambient_temperature |
| process_temperature | K, finite >=0 | MachineState.process_temperature |
| rotational_speed | RPM, finite >=0 | MachineState.actual_rpm |
| torque | N m, finite >=0 | Derived quantity |
| tool_wear | active usage minutes, finite >=0 | MachineState.tool_usage_minutes; not physical wear |
| product_type | L, M, H | External scenario input; not yet in model |

Metadata, excluded from feature vector: machine_id (non-empty identifier), simulation_time (non-negative elapsed seconds), schema_version (agreed version string). Ordering, precision, timestamp conventions and missing-value handling require joint approval.

Internal simulation data: commanded RPM, demand, engagement, cooling parameters, thermal capacity and heat rates. Do not automatically add these to the feature vector. Hidden fault labels and future injected-fault identifiers must never be ML inputs.

Timing issue to resolve: StepResult heat removal uses the old temperature; torque/power use endpoint RPM and current commands. A future telemetry adapter must recompute a coherent endpoint snapshot if required rather than treating every step quantity as a simultaneous measurement.

No learned predictions are generated here. Dataset selection, product-type meaning, feature mapping, sampling cadence, preprocessing and realistic ranges remain open.
