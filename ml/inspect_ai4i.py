"""H02 reproducible audit of the pinned UCI download. Standard library only."""
import csv
import hashlib
import math
import zipfile
from collections import Counter
from decimal import Decimal
from pathlib import Path

RAW = Path(__file__).resolve().parent / "data" / "raw"
SHA256 = "f601f14294bcf190f9d720676b7f0aea46a26cde9ab8ebc7b4f8174d9d26b252"
FIELDS = ("UDI,Product ID,Type,Air temperature [K],Process temperature [K],"
          "Rotational speed [rpm],Torque [Nm],Tool wear [min],Machine failure,"
          "TWF,HDF,PWF,OSF,RNF").split(",")
TYPES = [int, str, str, Decimal, Decimal, int, Decimal, int] + [int] * 6


def parse(row):
    if any(not cell.strip() for cell in row):
        raise ValueError("Missing value")
    values = tuple(t(x) for t, x in zip(TYPES, row, strict=True))
    if values[2] not in {"L", "M", "H"} or not set(values[8:]) <= {0, 1}:
        raise ValueError("Invalid category or indicator")
    return values


def audit():
    archive = RAW / "uci.zip"
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Archive differs from H02 snapshot. Review before use.")
    with zipfile.ZipFile(archive) as z:
        data = z.read("ai4i2020.csv")
    path = RAW / "ai4i2020.csv"
    if not path.exists():
        path.write_bytes(data)
    if path.read_bytes() != data:
        raise ValueError("Local CSV differs from archive")
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        if next(reader) != FIELDS:
            raise ValueError("Unexpected schema")
        rows = [parse(row) for row in reader]
    print("rows, blank cells, duplicate rows, repeated feature tuples:",
          len(rows), 0, len(rows)-len(set(rows)), len(rows)-len({r[2:8] for r in rows}))
    for i, col in enumerate(zip(*rows)):
        summary = Counter(col) if i == 2 or i >= 8 else (min(col), max(col), len(set(col)))
        print(FIELDS[i], TYPES[i].__name__, summary)
    print("target vs any flag", Counter((r[8], int(any(r[9:]))) for r in rows))
    errors = Counter()
    for _, _, kind, air, process, rpm, torque, wear, _, _, h, p, o, _ in rows:
        power = float(torque) * rpm * math.tau / 60
        errors["HDF"] += h != (process-air < Decimal("8.6") and rpm < 1380)
        errors["PWF"] += p != (power < 3500 or power > 9000)
        errors["OSF"] += o != (wear * torque > {"L":11000,"M":12000,"H":13000}[kind])
    print("published rule disagreements", errors)


if __name__ == "__main__":
    audit()
