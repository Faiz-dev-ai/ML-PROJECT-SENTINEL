# F03 actual verification

Finalization rerun: `.venv/bin/python -m pytest tests/simulation -v` collected **298 tests and passed all 298 in 0.07s**; 0 failed, 0 skipped. `.venv/bin/python -m simulation.examples.run_simulation` succeeded and reproduced the printed results below. Four additional edge tests cover offline cooling, stopping before the first running step, rejected running commands and historical snapshots, zero-target start rejection, and manager zero-step snapshot preservation (the grouped test functions total four). No functional changes to Machine, Clock or Manager were needed.

Executed in the existing virtual environment:

- `.venv/bin/python -m pytest tests/simulation -v`: **294 collected, 294 passed in 0.07s**, 0 failed, 0 skipped.
- `.venv/bin/python -m pytest tests/simulation/test_mechanics.py tests/simulation/test_thermal.py tests/simulation/test_degradation.py -q`: **133 passed in 0.03s** (F01 regression).
- `.venv/bin/python -m pytest tests/simulation/test_coupled_physics.py tests/simulation/test_energy.py tests/simulation/test_operating_load.py tests/simulation/test_rotational_dynamics.py -q`: **149 passed in 0.04s** (F02-A regression).
- `.venv/bin/python -m simulation.examples.run_simulation`: succeeded with actual output below, rounded as printed.
- `git diff --check`: passed.

The initial 12 F03 tests plus four finalization tests cover lifecycle, command validation, independent states, acceleration/deceleration, positive stopping tolerance, offline cooling, usage while stopped, load reduction, zero time, stability, reset, duplicate IDs, clock validation/overflow, manager atomic failure and deterministic replay. The 133 F01 and 149 F02-A tests remained unchanged and passed in the full 298-test run.

| Time (s) | Machine | Lifecycle | RPM | Torque (Nm) | Power (W) | Temp (K) | Active min |
|---:|---|---|---:|---:|---:|---:|---:|
| 0 | mill_A | OFFLINE | 0.000 | 0.000 | 0.000 | 310.000 | 0.0000 |
| 0 | drill_B | OFFLINE | 0.000 | 0.000 | 0.000 | 306.000 | 0.0000 |
| 0 | spindle_C | OFFLINE | 0.000 | 0.000 | 0.000 | 312.000 | 0.0000 |
| 10 | mill_A | RUNNING | 1489.893 | 40.000 | 6240.850 | 310.324 | 0.1667 |
| 10 | drill_B | RUNNING | 1489.893 | 50.000 | 7801.062 | 306.580 | 0.1667 |
| 10 | spindle_C | RUNNING | 1489.893 | 30.000 | 4680.637 | 312.118 | 0.1667 |
| 20 | mill_A | RUNNING | 1499.932 | 60.000 | 9424.350 | 310.958 | 0.3333 |
| 20 | drill_B | RUNNING | 1499.932 | 30.000 | 4712.175 | 306.837 | 0.3333 |
| 20 | spindle_C | RUNNING | 1499.932 | 30.000 | 4712.175 | 312.236 | 0.3333 |
| 30 | mill_A | RUNNING | 1500.000 | 60.000 | 9424.775 | 311.577 | 0.5000 |
| 30 | drill_B | RUNNING | 1500.000 | 30.000 | 4712.388 | 307.087 | 0.5000 |
| 30 | spindle_C | STOPPING | 10.106 | 15.000 | 15.875 | 311.882 | 0.3333 |

Reset returned time to 0 and all machines to initial OFFLINE states and temperatures of 310/306/312 K, zero RPM, power, torque and usage.

No failures or known test blockers. Numerical stopping tolerance and F02 endpoint integration are documented model approximations, not calibrated physical behavior.
