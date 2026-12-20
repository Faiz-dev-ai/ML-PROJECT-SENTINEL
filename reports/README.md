# Verified AI4I inspection and exploratory baseline

Source: UCI AI4I 2020 Predictive Maintenance Dataset, DOI 10.24432/C5HS5C,
https://archive.ics.uci.edu/dataset/601/ai4i (CC BY 4.0).
Downloaded official ZIP:
https://archive.ics.uci.edu/static/public/601/ai4i%2B2020%2Bpredictive%2Bmaintenance%2Bdataset.zip

Commands executed successfully:

- .venv/bin/python scripts/inspect_ai4i.py /private/tmp/sentinel-ai4i2020.zip
- .venv/bin/python scripts/train_ai4i_baseline.py /private/tmp/sentinel-ai4i2020.zip
- .venv/bin/python -m pytest tests/simulation -q (282 passed in 0.06s)

The ZIP is a temporary download, not committed. Supply its path to either script.
ai4i_inspection.json records CSV SHA-256, sample standard deviations, linearly
interpolated percentiles, counts, correlation and row IDs with label disagreements.
ai4i_baseline.json records the trained naive Bayes parameters and holdout metrics.
Repeated training produced identical results; confusion totals, row count and
HDF/PWF/OSF rule agreement assertions passed.

The 27 label disagreements must be investigated without silently overwriting
the original labels. Mechanism flags and IDs are excluded from baseline features.
The exploratory random holdout does not establish temporal or real-machine
generalization. Recall is only 16.18%; this model is not an intervention policy.

CSV transitions show L/M/H increments of 2/3/5 before the next observation,
except resets. This differs from our simulator's elapsed active minutes.
Keep these quantities separate until an adapter and process-cycle semantics
are approved. There is no timestamp column from which to infer hertz.

Proposed initial online inference cadence: 1 Hz of simulation time, configurable,
with a fresh coherent snapshot and separate safety handling. This is an
engineering proposal, not a dataset-derived rate.

Faiz supplied a nested telemetry proposal for this checkpoint. It is now
recorded in contracts/drafts/telemetry_contract.md with metadata separate
from features. Haridhar's confirmation and joint approval are outstanding.
Tool wear is a separate dataset-compatible quantity; it cannot be mapped
directly from the simulator's active cutting time. CSV RPM and wear are
integer-valued, while proposed JSON numerical measurements may be fractional.
No telemetry service, schema validator or endpoint exists.

At the initial inspection, local branch faiz-systems was at
9ca4c49c6ed65067e94975935b4c5cbd55d762d8. The contemporaneous GitHub
comparison found feature/haridhar-ml identical to initial commit
b44a3385f4cf11ff961eaab589c53ff56b940f95. These are dated observations,
not a claim about Haridhar's current private work. The baseline script and
trained parameters are retained solely as exploratory research artifacts.
