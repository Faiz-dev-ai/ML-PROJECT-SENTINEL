# F07 verification

`.venv/bin/python -m pytest tests/simulation backend/tests -q` passed 445 tests with no failures or skips. This includes all 392 pre-F07 tests and 53 integration cases. The known Starlette TestClient warning from F06 remains.

`.venv/bin/python -m backend.tests.demo_intelligence` ran the actual FastAPI routes and HTTPX adapter against an explicitly labeled MockTransport test fixture. The fixture received exactly six observable features with no hidden fault state. At four simulated seconds, the submitted sample contained 1296.997075145081 RPM, 40 Nm and 6 tool wear minutes. Monitoring recorded a fixture prediction without changing controls. Autonomous mode then authorized a request to reduce load to 0.3. The next simulation step reduced torque from 40 to 30 Nm. The demo rejected a duplicate ID and a reduction below the configured envelope, returned HTTP 504 on a simulated read timeout, and preserved OFFLINE after a reset invalidated a pending response.

Tests also covered client URL and schema validation, correlation mismatches, bounded records and deduplication, malformed and oversized responses, transport and HTTP failures, invalid predictions, late or expired commands, current lifecycle and dataset-range restrictions, mode changes during inference, concurrent duplicate responses, rollback after an execution failure, and independent simulator failure during a pending request.

Five final audit cases cover repeated prediction and command JSON members, unsupported response encoding, and independent shutdown with the integration unconfigured or timed out. The audit also checked exact transmission of the cached telemetry payload and actual HTTPX closure at lifespan shutdown. The decoder now rejects repeated members before schema validation and requires identity encoding so decompression cannot occur before the body size check.

F07-A is complete. The demonstrated predictions came from synthetic fixtures. F07-B live integration with Haridhar was not tested. F02-B final joint approval remains pending. F08 is ready for separate authorization.
