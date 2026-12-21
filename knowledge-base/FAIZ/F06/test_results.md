# F06 verification

The complete command `.venv/bin/python -m pytest tests/simulation backend/tests -q` passed 392 tests, with zero failures and skips. This includes all 361 simulation regressions and 31 backend cases.

Starlette 0.46.2 evaluates a TestClient type alias at import using `anyio.abc.BlockingPortal`. AnyIO 4.16.0 still resolves that name to `anyio.from_thread.BlockingPortal` and emits a deprecation warning. The warning appears in test collection. Tests and live serving passed with the same pins.

Four audit cases cover the 405 Allow header, malformed CORS configuration, rollback and 500 handling after response construction failure, and eligibility tied to the cached sample across a stop command. The demo now checks expected statuses and supports an alternate loopback port.

Backend coverage includes lifespan shutdown, independent applications, readiness, retrieval, unknown IDs, commands, strict controls and time validation, fault effects, maintenance, reset replay, cached read semantics, hidden feature exclusion, CORS, OpenAPI, concurrent start and step commands, partial-command rollback, numerical rejection and sanitized internal errors.

A new Python 3.11.15 virtual environment installed requirements-dev.txt successfully. Its pip check reported no broken requirements. All new direct and transitive dependencies are pinned.

The final Uvicorn HTTP demonstration used a fresh server on 127.0.0.1:18765. Health, listing, start, load change, stepping, telemetry, fault scheduling, stop, maintenance and reset returned 200. A duplicate start returned 409 and load 2 returned 422. At 2 seconds with load 0.6, machine_001 reported 948.1808382428364 RPM, 45 Nm torque, 310.01250014631296 K and 3 dataset wear minutes. Telemetry flagged RPM below the observed AI4I range. Uvicorn logged successful lifespan shutdown.

F06 is complete. F02-B joint approval remains pending. F07 is ready for separate authorization.
