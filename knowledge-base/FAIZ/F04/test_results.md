# F04 final verification

Actual commands and results:

- `.venv/bin/python -m pytest tests/simulation -q`: **338 passed in 0.09s**, 0 failed, 0 skipped.
- `.venv/bin/python -m pytest tests/simulation --ignore=tests/simulation/test_faults.py -q`: **298 prior F01/F02/F03 tests passed in 0.07s**, 0 failed, 0 skipped.
- `.venv/bin/python -m simulation.examples.run_fault_simulation`: completed successfully; two seeded runs returned identical snapshots and event histories.

The 40 F04 tests include the prior 35 plus five audit cases: pre-shutdown event evidence, large-versus-small startup failure detection, cycle/fault boundary partition consistency, atomic failed preview involving maintenance and events, and interval validation with simultaneous synthetic and physical conditions. They also cover fault progression/effects, independent machines, AI4I boundaries, per-process stochastic draws, process wear, targeted maintenance, reset and numerical validation.

Measured demonstration highlights (illustrative coefficients and thresholds):

| Time | State | RPM | Torque Nm | Power W | Temp K | Active min | Dataset wear min | Degradation |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 2 s, cooling injected | RUNNING | 948.18 | 40.00 | 3971.73 | 310.004 | 0.033 | 2 | 0 |
| 4 s, overload/tool injected | RUNNING | 1297.00 | 40.00 | 5432.85 | 310.084 | 0.067 | 4 | 0 |
| 6 s, fault progression | RUNNING | 1425.32 | 52.60 | 7851.50 | 310.214 | 0.100 | 6 | 0.0115 |
| 10 s, OSF | FAILED | 1489.89 | 0 | 0 | 310.491 | 0.167 | 10 | 0.0405 |
| 30 s, coast/cooling | FAILED | 0 | 0 | 0 | 310.244 | 0.167 | 10 | 0.0405 |
| 36 s, repairs finished | OFFLINE | 0 | 0 | 0 | 310.134 | 0.167 | 0 | 0 |
| 38 s, resumed | RUNNING | 948.18 | 40.00 | 3971.73 | 310.138 | 0.200 | 2 | 0 |

The unaffected reference machine remained RUNNING, with 0.633 active minutes and 311.142 K at 38 s. The OSF event at 10 s preserved pre-shutdown RPM 1489.89, torque 53.11 Nm, power 8286.19 W, temperature 310.491 K and wear 10 min. The demonstration recorded process completions, fault injections, maintenance start/completion and recovery. No ML prediction was generated.

Audit corrections: the failure event previously lost its triggering measurements when output was zeroed. A long step could also skip the startup PWF detected by shorter steps. The event now stores pre-shutdown evidence, and a configurable assessment grid defaults to 1 second. Different grid intervals or sub-grid call partitions can still give different endpoint/Euler values; exact continuous-time detection is not claimed. Coefficients and thresholds are illustrative, AI4I rules are synthetic, and the inspected CSV has 27 overall-label/flag disagreements. F02-B shared contract approval remains pending. F04 is complete; F05 requires separate authorization.
