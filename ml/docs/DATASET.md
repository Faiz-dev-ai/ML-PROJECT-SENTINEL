# H02 | Dataset selection and simulator review

2026-12-21. Only AI4I was downloaded. Other candidates were reviewed from documentation. Complexity estimates assume the proposed six-field simulator.

| Source | Measurements and time structure | Objective | Fit and cost |
|---|---|---|---|
| [UCI AI4I, S. Matzka, 2020, CC BY 4.0](https://doi.org/10.24432/C5HS5C) | Synthetic machining observations with evolving temperatures and wear, no reliable per-machine timed lifetimes | Current failure classification | Low complexity, six proposed inputs match conceptually. Synthetic rules may transfer poorly. |
| [NASA C-MAPSS](https://data.nasa.gov/dataset/cmapss-jet-engine-simulated-data) | Simulated engine sensors and settings ordered by engine cycle | Remaining cycles from degradation histories | High complexity, would require engine trajectories and matching sensor definitions |
| [University of Cincinnati IMS via NASA](https://data.nasa.gov/dataset/ims-bearings) | Physical bearing vibration records over degradation runs | Derive condition or degradation targets from runs | High complexity, requires vibration windows and failure timing |
| [CWRU](https://engineering.case.edu/bearingdatacenter/welcome) | Motor accelerometer signals under varying loads with seeded defects | Diagnose known fault classes | High complexity, needs waveform processing. Seeded defects do not establish lifetime trajectories. |

## Reproduce from ml/ in PowerShell

On a fresh checkout create data/raw and run py -3.14 -m venv .venv. Skip download if the archive exists.

```powershell
curl.exe -fLsS https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip -o data/raw/uci.zip
.\.venv\Scripts\python inspect_ai4i.py
.\.venv\Scripts\python -m unittest -v test_inspect_ai4i
```

## Observed CSV and proposed mapping

10,000 rows × 14 columns. No blank cells, duplicate rows or repeated six-input tuples. Types below describe parsing. Observed ranges are evidence for discussion, never safety limits.

| CSV field | Proposed name | Type and observations |
|---|---|---|
| Type | product_type | string, L 6000, M 2997, H 1003 |
| Air temperature [K] | air_temperature | decimal 295.3–304.5 |
| Process temperature [K] | process_temperature | decimal 305.7–313.8 |
| Rotational speed [rpm] | rotational_speed | integer 1168–2886 |
| Torque [Nm] | torque | decimal 3.8–76.6 |
| Tool wear [min] | tool_wear | integer 0–253 |

Exclude UDI (integer) and Product ID (string), both unique. Machine failure is binary with 339 positives and 9661 negatives. Binary diagnostics TWF 46, HDF 115, PWF 95, OSF 98 and RNF 19 must stay outside model inputs.

## Label checks against [UCI methodology](https://archive.ics.uci.edu/dataset/601/ai4i)

Power outside 3500–9000 W and wear × torque above 11000/12000/13000 min·Nm for L/M/H reproduce PWF and OSF exactly. The heat rule (process minus air below 8.6 K and RPM below 1380) disagrees on 12 rows despite matching total counts. Original unrounded values are unavailable. Cause unresolved.

UCI describes random wear outcomes at 200–240 minutes and independent random failures. These cannot be reconstructed from inputs alone. UCI describes 51 wear failures and 5 random failures, versus 46 and 19 flags in this CSV. The documented OR rule gives 330 shared positives, 9643 shared negatives, 18 flag-only positives and 9 target-only positives. Keep original target and report these differences.

## Compatibility review with Faiz

Faiz's report references 3d97b70. This review covers his report and F05 sample, without independent source or live service verification. All six feature names matched, units agreed as documented, L was valid and all five numeric values fell within observed ranges. Recomputed CSV RPM–torque correlation −0.875027, mean power 6279.74 W and mean temperature gap 10.00063 K agree with the report. These describe AI4I. One simulator sample cannot establish distribution agreement.

- Accept fractional RPM and wear at inference. Preserve raw readings and range flags. Keep machine ID, simulation seconds, schema version and F07 correlation metadata outside model inputs.
- Use dataset wear, incremented by 2/3/5 minutes per completed L/M/H process and reset on replacement. Elapsed seconds and physical degradation are separate. Default 1 Hz sampling during cutting may repeat a process state or have gaps.
- Faiz reports pre-failure event snapshots and separate physical and synthetic mechanisms. Confirm which samples reach inference before failure. Evaluate mirrored AI4I rules separately from physical scenarios and compare against a direct rule baseline. Keep hidden causes out of inputs.
- Before integration, check F07 request and response schemas, command authorization and correlation handling. Maintenance and replacement are manual. No shared contract changed.
