"""Inspect the official AI4I CSV ZIP without third-party dependencies.

Usage: python scripts/inspect_ai4i.py /path/to/download.zip
Statistics use sample standard deviation and linear (n-1) percentiles.
Identifiers and failure labels are excluded from any candidate feature set.
"""
import collections
import csv
import hashlib
import io
import json
import math
import statistics
import sys
import zipfile


def summarize(values):
    ordered = sorted(values)
    def percentile(p):
        index = (len(ordered) - 1) * p
        lower = int(index)
        upper = min(lower + 1, len(ordered) - 1)
        return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)
    return dict(min=min(values), max=max(values), mean=statistics.mean(values),
                std=statistics.stdev(values),
                **{f"p{p}": percentile(p / 100) for p in (1, 5, 25, 50, 75, 95, 99)})


def inspect(path):
    with zipfile.ZipFile(path) as archive:
        raw = archive.read("ai4i2020.csv")
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    names = ["Air temperature [K]", "Process temperature [K]",
             "Rotational speed [rpm]", "Torque [Nm]", "Tool wear [min]"]
    columns = {name: [float(row[name]) for row in rows] for name in names}
    if not all(math.isfinite(v) for values in columns.values() for v in values):
        raise ValueError("Non-finite feature")
    rpm, torque = columns[names[2]], columns[names[3]]
    power = [r * t * 2 * math.pi / 60 for r, t in zip(rpm, torque)]
    difference = [p - a for p, a in zip(columns[names[1]], columns[names[0]])]
    flags = ("TWF", "HDF", "PWF", "OSF", "RNF")
    transitions = collections.defaultdict(collections.Counter)
    for current, following in zip(rows, rows[1:]):
        delta = int(following["Tool wear [min]"]) - int(current["Tool wear [min]"])
        transitions[current["Type"]][str(delta) if delta >= 0 else "reset"] += 1
    mismatches = {}
    for flag, predicted in {
        "HDF": [d < 8.6 and r < 1380 for d, r in zip(difference, rpm)],
        "PWF": [p < 3500 or p > 9000 for p in power],
        "OSF": [float(row["Tool wear [min]"]) * float(row["Torque [Nm]"]) >
                {"L":11000, "M":12000, "H":13000}[row["Type"]] for row in rows],
    }.items():
        mismatches[flag] = sum(int(row[flag]) != int(value) for row, value in zip(rows, predicted))
    return {
        "source": "UCI AI4I 2020, DOI 10.24432/C5HS5C, CC BY 4.0",
        "csv_sha256": hashlib.sha256(raw).hexdigest(),
        "rows": len(rows), "headers": list(rows[0]),
        "empty_cells": sum(v == "" for row in rows for v in row.values()),
        "statistics": {name:summarize(values) for name, values in columns.items()},
        "power_W": summarize(power), "process_minus_air_K": summarize(difference),
        "rpm_torque_pearson": statistics.correlation(rpm, torque),
        "product_counts": dict(collections.Counter(row["Type"] for row in rows)),
        "failure_counts": {name:sum(int(row[name]) for row in rows) for name in ("Machine failure",) + flags},
        "label_or_disagreements": [row["UDI"] for row in rows if
            bool(int(row["Machine failure"])) != any(int(row[f]) for f in flags)],
        "mechanism_mismatches_using_rounded_csv": mismatches,
        "usage_transitions_by_current_product": dict(transitions),
    }


if __name__ == "__main__":
    print(json.dumps(inspect(sys.argv[1]), indent=2))
