# F11-A verification record

Starting checkpoint `73ae54767b31ad58bbfb387cc5e4fbb50bca27cf` on `faiz-systems`. Pre-change baseline was 460 passing backend and simulation tests. An isolated request with a generation A header reached generation B and moved requested load to 0.80 and RPM to 1,700. The corrected backend returned 412 for both mutations and left the new state and history intact. This was also verified in a production browser with an intercepted load request released after reset.

Closeout reproduced all twelve reference trajectories and reran the complete Python suite (511 passed), including all 51 focused generation and experiment cases. The review found no blocking defect.

## Isolated baselines

All twelve trajectories reproduced exactly after reset and in a fresh trial. Unless noted, one RUNNING grade-M machine started at 1,500 actual and commanded RPM, 310 K process and 298 K air, load 0.50, zero dataset wear, a two-second cycle, seed 7, a one-second timestep and a twelve-second horizon. Planned sample cadence was two simulated seconds. Only the listed failure mechanism was enabled. The four degradation fixtures inject at 2 s with severity 0.20 and progression 0.03 per active cutting second.

| Scenario and changes | Observed outcome | Pre-failure eligible sample |
|---|---|---|
| Normal | Six cycles, 18 dataset wear min, 1,500 RPM, 40 Nm, 310.389 K at 12 s. | First at 2 s. |
| HDF, initial and requested 1,300 RPM, 305 K process | HDF at 1 s, 1,300 RPM and a 7.037 K temperature difference. | None before failure. |
| PWF startup, zero actual RPM | PWF at 1 s, 590.204 RPM and 2,472.241 W. | None before failure. |
| PWF initialized at commanded speed | 6,283.185 W at 1 s. No PWF through 12 s. | First at 2 s. |
| OSF, initial wear 299 min | OSF at 2 s on first completed cycle, 302 min × 40 Nm. | None before failure. |
| TWF, initial wear 199 min, seed 0, 40 s horizon | TWF at 10 s on cycle five, 214 dataset wear min. | Four in-range observations, first at 2 s. |
| RNF, seed 62 | RNF at 4 s on the second completed cycle. | One in-range observation at 2 s. No precursor is implied. |
| Overload | 51.750 Nm at 12 s. Requested load stayed at 0.50. | First at 2 s. |
| Cooling | 310.491 K at 12 s, above the normal control. | First at 2 s. |
| Tool | 40.394 Nm at 12 s. Dataset wear matched the normal control. | First at 2 s. |
| Rotational | 1,201.964 actual RPM at 12 s with 1,500 commanded. | First at 2 s. |
| Requested load profile | Applied 0.60 at 2 s and 0.70 at 4 s. Torque finished at 50 Nm. | First at 2 s. |

The selected stochastic seeds exercise known draw paths. They do not estimate event rates, machine reliability or model effectiveness. Synthetic failure conditions were unchanged. Fractional assessment grids previously could select the grid point already reached when division rounded down. Tests reproduce the corrected advance and verify constant numerical steps at the cooling stability limit.

## Regression results

| Check | Final result |
|---|---|
| Backend and simulation | 511 passed, 0 failed, 0 skipped. The existing Starlette/AnyIO deprecation warning remains. |
| Frontend | 35 passed, 0 failed, 0 skipped. |
| Production browser | 5 F09, 6 Factory, 5 full-population Factory closeout and 1 archived H10 monitoring workflow passed. The H10 score 0.01 was displayed and persisted in monitoring with no intervention. This was not a weighted-model trial. The delayed-reset workflow also passed a separate rerun on the final build and verified the visible stale-command notice. |
| Static checks | TypeScript, ESLint and production build passed. Vite retained the known Zod annotation and lazy Factory chunk warnings. |
| Diff and boundaries | `git diff --check` passed. The work uses the existing Faiz-owned simulation and API, and leaves the shared ML contract and Haridhar's implementation untouched. |

The browser suites ran against disposable instances on separate loopback ports. The full-population suite used 20 machines. The standalone F10 sustained GPU benchmark was outside this transport and simulator verification.
