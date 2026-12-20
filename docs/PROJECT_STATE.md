# Project state

Current: F01 and F02-A complete. F02-B dataset inspection complete using the official AI4I CSV (10,000 rows; reproducible statistics in reports/). F02-B shared telemetry and intervention contracts remain provisional pending Haridhar's confirmation and joint approval. F03 is authorized independently and must remain free of dataset-specific assumptions; no F03 implementation was performed at this checkpoint. F04–F12 remain locked. Faiz authorized committing and pushing this research checkpoint to faiz-systems; no merge into main was authorized.

Historical F01 completion record (F02 was subsequently authorized):

F01: complete following Faiz's engineering review. The final verification reran `.venv/bin/python -m pytest tests/simulation -v`: 133 collected, 133 passed, zero failed or skipped. Seven earlier direct numerical checks also passed. Pytest is installed in the ignored local .venv; requirements-dev.txt records the verified dependencies. No verification blockers remain. No machine ranges, dataset or telemetry contract finalized. F02 is ready for planning and requires separate authorization before implementation. F03–F12 remain locked. No merge into main authorized.
