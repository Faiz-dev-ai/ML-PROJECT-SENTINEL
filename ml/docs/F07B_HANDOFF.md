# Haridhar → Faiz | H12 and F07-B coordination
22 December 2026 · feature/haridhar-ml · local review draft

**Monitoring is available. Closed-loop execution remains unverified.** No shared schema change, trial authorization or model promotion is implied. Faiz reports F01–F09 complete and F10 underway. These results concern the earlier [F07 snapshot](https://github.com/Faiz-dev-ai/ML-PROJECT-SENTINEL/tree/3d97b7032d0cd2244357f07cb20216e1e1b2753f) only.

## Evidence package
- [Original trace](h12_original.csv) contains all 1,440 original two-second snapshots including baseline, lifecycle, completed cycles and ineligible rows. Key by case, arm and second. Machine machine_001. Original correlation UUIDs, revision history and raw HTTP envelopes were not retained. Do not reconstruct those as measured data.
- [Annotated telemetry](h12_ranges.csv) contains all 854 eligible model readings, the exact offending features and directions, scores, controller outputs and latency. No clipping. [Paired outcomes](h12_results.csv) and [trial report](../H12.md) retain the original run.
- [Manifest](h12_manifest.json) records SHA-256 of both model containers, original trace, simulator archive and both input CSVs, plus environment, package versions and policy. These are current local fingerprints verified against archived outputs. Both weighted estimators share the weighted-v1.joblib digest and are distinguished by key and version. The separate ai4i-1.0.0.joblib supplies Isolation Forest and SHAP background. Python 3.14.6 on Windows 11. See [pins](../requirements.txt).
- From ml/ run .venv/Scripts/python audit_h12.py with the original local artifacts. Replay matched all 427 scores per arm exactly (maximum absolute difference 0) and 854/854 classifications. This verifies inference on recorded inputs, not a repeat of simulator physics or command execution.

## Configurations and evidence
| Version / key | Model | Score cutoff | Calibration |
|---|---|---:|---|
| weighted-v1-Forest / Forest | 300 trees, default leaf size 1 | 0.33 | None |
| weighted-v1-XGBoost / XGBoost | 180 rounds, depth 4, rate .07, minimum child weight 5, L2 3 | 0.32 | None |

Both use seed 711 and one inference thread in the harness. Source weights give AI4I and Kaggle equal aggregate weight. Use six original inputs only. Power, temperature difference, strain and margins are derived internally. Five stratified folds per source, seed 711, maximized equal-source mean F1 over 99 thresholds. [Grid](weighted_grid.csv) peaks at 0.6862 and 0.6816 respectively. [Comparison](weighted_comparison.csv). The original AI4I split with seed 42 was 7,000 training / 1,500 validation / 1,500 final. The final split was previously consumed at other operating points. No final holdout tuning here. After duplicate removal Kaggle split with seed 711 was 67,482 fit / 33,741 prior tuning / 33,742 comparison. Neither classifier score is a calibrated risk estimate. The default H10 API still uses its isotonic forest at 0.25.

H11 settings unchanged. Watch at 0.25, clear at 0.15, high at 0.75. Require in-range power above 9,000 W, 3 consecutive samples for reduction to 0.75 and 6 for escalation. Maximum gap 2 s, cooldown 10 s, validity 1 s. These are demonstration settings without evidence of optimal intervention. Original peak scores 0.437 and 0.670 precluded escalation. The controller now requires fresh persistence after confirmed execution. Anomaly threshold 0.6109411245645243. Six-field SHAP and anomaly scoring retained.

## Original schedule and range audit
All runs used backend default machine index/seed 0, grade M, initial process 310 K, ambient 298 K, commanded 1,500 RPM, two-second process cycles and two-second stepping through 160 s. One new simulator per arm and case, no recovery. Only OSF enabled, M threshold 12,000 min·Nm. Each named injection occurred at 20 s with zero progression rate. Same schedule for baseline and both models.

| Case | Initial load | Injection / severity | Eligible per model | High process K | Low RPM |
|---|---:|---|---:|---:|---:|
| Normal | .50 | none | 80 | 11 | 1 |
| High load | .95 | none | 64 | 33 | 1 |
| Overload | .50 | OVERLOAD .90 | 64 | 29 | 1 |
| Cooling | .50 | COOLING .80 | 80 | 41 | 1 |
| Tool | .80 | TOOL .60 | 59 | 24 | 1 |
| Rotation | .50 | ROTATIONAL .60 | 80 | 0 | 69 |
| Total | | | 427 | 138 | 74 |

Per model 212/427 (49.65%) were outside AI4I reference ranges. Process temperature above 313.8 K accounts for 138 (32.32%, peak 318.198 K). Net heating raises temperature even on the normal run. Reduced heat removal and higher torque are consistent with earlier crossings. Speed below 1,168 RPM accounts for 74 (17.33%, minimum 948.181 RPM). Six startup samples at 2 s reflect acceleration. The remaining 68 are in the rotation case, consistent with the 0.5 speed loss factor × 0.6 severity reducing the target to 1,050 RPM. No overlap, no other violations. These are finite, simulator-accepted readings. Faiz should confirm physical plausibility and operating envelopes. Observed extrema are not machinery safety limits.

Invalid inputs fail validation. Plausible out-of-range telemetry stays visible with unknown risk and no machinery changes. Model uncertainty within range is a different question. Neither a high anomaly score nor class confidence establishes physical failure. Existing unknown risk can also mean missing feedback or stale context. In this archival dataset all unknown rows matched range violations.

## Draft for joint approval only
Preserve F07 1.0.0 monitoring. Its strict validators reject extras. Negotiate a separate version or transport before adding fields. No delivery route has been added. Internal Context and Receipt in controller/__init__.py exercise the following proposal.

1. Context carries request_id, machine_id, generation, sample_id, state_revision, simulation_time in seconds, requested_load in [0,1], commanded_rpm and lifecycle. Bind to the same authoritative snapshot as telemetry. Keep last outcome separate, via a receipt delivered before the next decision. Missing context permits warnings only. Require RUNNING, positive RPM and load, matching identities and time, and target strictly below current load. Backend must still validate the actual controls and authorization at execution.
2. Receipt echoes command_id and originating request, machine, generation, sample and revision. Include outcome (executed, rejected, expired or unknown), event_time, result_revision, applied_load and applied_rpm. Execution requires a later revision, event within validity and applied values. For reduction require the proposed load and positive RPM. Confirm with Faiz how to map recorded warnings, failed attempts, revisions and applied versus commanded RPM.
3. Proposed means constructed locally. Only transport confirmation via dispatched marks pending. Unsent proposals expire. Pending timeout becomes unknown because absence of acknowledgement cannot establish non-execution. Block escalation until reconciliation. Matching late evidence may resolve unknown. Ignore duplicates and mismatched receipts. New generations have independent history. Backend must reject retired generations and supply authoritative state on restart. Single-process memory is not a durable ledger.
4. Recommend authenticated receipt delivery with idempotent retries and reconciliation by generation, machine and command ID. Agree on delivery timing, resets, stale events, revision ordering, OOD handling and immutable model IDs before connecting. Confirm no action after a reset or an ambiguous outcome in end-to-end tests.

## Mechanism evaluation and next dependencies
[Offline helpers](../mechanisms.py) compute HDF temperature and speed margins, PWF power margin, OSF grade-specific strain margin and TWF wear. The OSF shadow check projects one additional grade-specific wear increment at constant torque. It can suggest review analytically but cannot act. No physical thresholds changed. Supply single-mechanism event times separately from inference, one machine generation and model per series. Count preceding alerts in [event−10 s,event) and windows lacking samples. TWF is stochastic, report separately across seeds. For RNF record exposure and event counts only, without attributing foresight. Mixed mechanisms require independent cause tags.

Faiz to supply configurable isolated runs, paired random streams, event causes, eligibility, acknowledgements, resets, recovery, downtime and production instrumentation. Agree on cost assumptions before estimating savings. No fresh autonomous run, UI verification or cost claim. Original arms each had three failures and 430 cycles. [Regression tests](../test_coordination.py) plus controller and API suites passed 58 tests and four subtests on 22 December. These include local receipt simulations, legacy HTTP, range replay and event timing. Actual backend receipt delivery and closed-loop effectiveness remain open.
