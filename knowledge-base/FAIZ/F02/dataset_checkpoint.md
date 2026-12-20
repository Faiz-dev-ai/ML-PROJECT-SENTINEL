# F02-B AI4I dataset checkpoint

Source: official UCI AI4I 2020 CSV, 10,000 rows, 14 columns, no empty cells. CSV SHA-256:
`dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e`.
The full reproducible analysis, including P1/P25/P75/P99, is in
`reports/ai4i_inspection.json`. The dataset is the current statistical
reference, subject to joint approval.

Sample standard deviation and linearly interpolated percentiles:

| Quantity | Min | Max | Mean | SD | P5 | Median | P95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Air temperature (K) | 295.3 | 304.5 | 300.00493 | 2.00026 | 297.1 | 300.1 | 303.5 |
| Process temperature (K) | 305.7 | 313.8 | 310.00556 | 1.48373 | 307.7 | 310.1 | 312.5 |
| Rotational speed (RPM) | 1168 | 2886 | 1538.7761 | 179.28410 | 1332 | 1503 | 1868.05 |
| Torque (Nm) | 3.8 | 76.6 | 39.98691 | 9.96893 | 23.5 | 40.1 | 56.1 |
| Tool wear (min) | 0 | 253 | 107.951 | 63.65415 | 9.95 | 108 | 206.05 |
| Mechanical power (W) | 1148.44 | 10469.92 | 6279.74 | 1067.42 | 4526.61 | 6271.03 | 8036.64 |
| Process minus air (K) | 7.6 | 12.1 | 10.00063 | 1.00109 | 8.4 | 9.8 | 11.4 |

RPM–torque Pearson correlation: **−0.8750270863**. Power is derived
row by row as torque × 2π × RPM / 60.

Class balance: 339 failures (3.39%) and 9,661 nonfailures (96.61%).
Mechanism flag counts: TWF 46, HDF 115, PWF 95, OSF 98, RNF 19.
Flags may overlap. **27 rows** disagree between Machine failure and the OR
of five flags; their UDI values are retained in the JSON report. Preserve raw
labels until Haridhar agrees on a data-quality policy. Product counts are
L 6,000, M 2,997 and H 1,003.

Adjacent-row wear changes confirm **L +2, M +3, H +5 minutes per
process**, apart from resets. F02-A's `tool_usage_minutes` measures elapsed
active cutting time. The proposed dataset-compatible `tool_wear` feature
must remain separate. Process-cycle accumulation is deferred.

Synthetic AI4I failure mechanisms: HDF uses temperature difference <8.6 K
and speed <1380 RPM; PWF uses power <3500 or >9000 W; OSF uses wear × torque
above 11,000/12,000/13,000 min·Nm for L/M/H; TWF is stochastic around
200–240 wear minutes; RNF is random. These are dataset generation rules,
**not validated industrial safety limits**. Rounded CSV fields reproduce
HDF/PWF/OSF flags exactly in this inspection. Published mechanism counts
can differ from actual CSV counts.

The nested proposal is in `contracts/drafts/telemetry_contract.md`.
Metadata stays outside `features`; numerical measurements are JSON numbers
and product type is L/M/H. Inference cadence of 1 Hz simulation time is
configurable and provisional. Offline, stopping and maintenance states
require explicit eligibility policy; the active-observation model must not
be applied blindly to zero-speed states. No timestamp column establishes
a dataset sampling rate.

The retained Naive Bayes baseline is explicitly exploratory: 2,001-row
holdout, TP 11, FP 22, TN 1,911, FN 57, recall 16.18%. It must not drive
interventions. Haridhar owns further ML development.
