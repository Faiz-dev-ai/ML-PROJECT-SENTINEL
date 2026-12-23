# F11-B verification

The isolated runner exercised 12 scenarios, with two explicit seeds per scenario. Each batch was rerun from new machines and storage state, for 48 total trial executions. All 24 corresponding pairs had equal configuration digests, observation trace digests and computed metrics. Reproduce with the following command.

    .venv/bin/python -m backend.experiments.run_baselines

| Scenario | Seeds | Observed baseline results |
|---|---|---|
| Normal | 7, 8 | Six cycles each in 12 s, 1,500 RPM, 40 Nm, no failure. |
| HDF | 7, 8 | HDF at 1 s, no completed cycles, 11 s unplanned downtime per trial. |
| PWF startup | 7, 8 | PWF at 1 s, no completed cycles and no eligible sample before failure. Model cadence was 2 s. |
| PWF at operating speed | 7, 8 | Six cycles each and no failure through 12 s. |
| OSF | 7, 8 | OSF at 2 s after one cycle, with 10 s unplanned downtime. |
| TWF | 0, 1 | Seed 0 failed at 10 s on cycle five. Seed 1 requested a tool replacement after cycle four and stopped without failure through 40 s. |
| RNF | 62, 63 | Seed 62 failed at 4 s on cycle two. Seed 63 completed six cycles without failure. The earlier sample in seed 62 establishes no precursor. |
| Overload | 7, 8 | Ended at 51.75 Nm with requested load fixed at 0.50. |
| Cooling | 7, 8 | Ended at 310.491 K versus 310.389 K in normal operation. |
| Tool degradation | 7, 8 | Ended at 40.394 Nm. Six cycles produced the same 18 dataset wear minutes as normal operation. |
| Rotational degradation | 7, 8 | Ended at 1,201.964 actual RPM with 1,500 commanded RPM. |
| Requested demand | 7, 8 | Load changed at 2 and 4 s, then ended at 0.70 and 50 Nm. |

These engineering verification seeds include deliberately selected stochastic outcomes. Final evaluation seeds remain to be selected and recorded before comparative runs. They give no model comparison or population reliability estimate. The direct RNG distribution check uses a separate fixed audit seed and reference probabilities over 50,000 TWF draws and 200,000 RNF draws.

Independent metric checks use a constructed 9 s event stream with three seconds of cutting, two seconds failed, four seconds under maintenance and one completed cycle. Three cause tags belonged to one episode. Computed availability was 3/9 and open maintenance was unresolved. The actual OSF service trial independently checked a failure at 2 s, maintenance beginning at 17 s once stationary, finishing at 19.5 s, RUNNING at 20 s, and the first recovered cycle at 22 s. The trial ledger reported 15 s unplanned and 2.5 s planned downtime.

Tests also check assignment and preservation of exact seed and configuration identities, plant isolation, progress monotonicity and atomic rollback, cancellation after a real committed step, interruption across restart, completed-history retrieval, multiple causes, censoring, resource enforcement and unavailable-arm rejection. Production browser verification covers saved history after browser and server restart, actual progress and results, failure causes, cancellation, invalid configuration and returning to an untouched live factory.

## Engineering closeout

Faiz approved F11-B for baseline experiments. Closeout reran the backend and frontend suites and confirmed the 20 production browser workflows from the saved results. The aggregate includes two Experiments checks, five F09 checks, six F10 Factory checks, five full-population Factory checks, one archived H10 monitoring check and one sustained Factory benchmark. The separate Experiments rerun is outside that count.

## Regression results

| Verification | Result |
|---|---|
| F11-A checkpoint review | 511 backend and simulation tests passed, including all 51 focused cases. Twelve reference trajectories replayed. The staged diff check passed and the remote SHA matched the local checkpoint. |
| F11-B backend and simulation | 523 passed, 0 failed and 0 skipped. The existing Starlette/AnyIO deprecation warning remains. |
| Frontend | 37 passed, 0 failed and 0 skipped. |
| Production browser workflows | Two Experiments, five F09 console, six F10 Factory and five full-population Factory workflows passed. The Experiments workflows also passed a final desktop and mobile rerun. The separate 20-bay sustained benchmark passed with 3,621 submissions in 60.37 s on Apple M5 / Chrome ANGLE Metal. The initial and final samples each recorded 692 draw calls, 353,902 triangles, 53 geometries and 6 textures. The browser checks had zero failures or skips. |
| Existing real-model monitoring | One archived H10 monitoring workflow passed and displayed classification score 0.01 without an intervention. No weighted-model trial ran. |
| Static checks | TypeScript, ESLint, production build and git diff --check passed. The build retains known Zod annotation and Factory chunk warnings. |

The F11-B smoke test created fresh ignored databases at the default development path. Verification confirmed the databases contained only the smoke run and moved them to temporary storage. The browser matrix used separate loopback instances and temporary databases throughout.
