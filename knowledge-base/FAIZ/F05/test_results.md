# F05 final verification

Actual final commands:

- `.venv/bin/python -m pytest tests/simulation -q` reported **361 passed, 0 failed, 0 skipped**, including all 338 prior tests.
- `.venv/bin/python -m simulation.examples.run_telemetry` printed healthy, seeded noisy, fault affected, failed, coasting, maintenance and stopping samples. Both runs produced identical payloads and decisions, including the noisy sample.
- A fresh Python 3.11.15 virtual environment installed all pins from `requirements-dev.txt`. `pip check` reported no broken requirements.

The 23 F05 tests include five audit additions covering strict metadata and nested feature validation, fractional cadence, stale timestamp rejection, replay after resetting the same sampler, and offline or unloaded operation. Existing checks now compare all six serialized feature values and verify that a rejected noisy sample leaves every sensor stream and the cadence unchanged before recovery.

Observed example at simulation time 6 s: `{"schema_version":"1.0.0","machine_id":"affected","simulation_time":6.0,"features":{"air_temperature":298.0,"process_temperature":310.21352961213717,"rotational_speed":1425.3193974482042,"torque":52.603125000000006,"tool_wear":6.0,"product_type":"L"}}`. Compatibility was within observed marginal ranges and inference was eligible. At 10 s the same run was FAILED, reported zero torque and wear 10 min, and inference was ineligible. At 31 s maintenance was ineligible. The separate stopping machine was also ineligible.

No ML prediction was generated. The AI4I bounds are statistical reference values, not safety limits or proof of multivariate distribution compatibility. F02-B joint contract approval is still pending.
