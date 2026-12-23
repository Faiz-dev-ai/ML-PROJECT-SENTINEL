# SENTINEL operations console

Use Node 22.22.2+, 24.15+, or 26+ within the versions listed in `package.json`. The audit used Node 26.4.0 with npm 11.17.0. Start the backend from the repository root:

```sh
.venv/bin/python -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8765 --workers 1
```

In a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173). The Factory opens by default. Select a machine through the scene or roster, then start it and play the simulation. Use **Guided demonstration** to review and launch a preset on an offline machine. Open Overview for the F09 fleet summary, Simulation Lab for fault and maintenance configuration, and History for persisted samples and events.

The console sends the reviewed generation in `X-Simulation-Generation` for mutations. For direct REST clients, read it from `GET /api/v1/scheduler`. If the server returns 412 after a reset or restart, review the new state before issuing another command. See the [F11-A API notes](../knowledge-base/FAIZ/F11/f11-a.md#generation-preconditions).

Set `VITE_BACKEND_URL` to a different HTTP(S) origin in `.env.local`. The default is `http://127.0.0.1:8765`. If serving the UI from another origin, set the backend's `SENTINEL_CORS_ORIGINS` to an explicit JSON list of allowed origins. Vite keeps port 5173 strict so startup cannot silently select a disallowed origin. Rebuild after changing the backend URL for a production bundle.

## Verification

```sh
npm run typecheck
npm run lint
npm test
npm run build
npx playwright install chromium
npm run test:browser
```

The regular browser suite expects an isolated backend with intelligence unconfigured. It issues real simulated controls, resets and maintenance. Use its own disposable `SENTINEL_HISTORY_DATABASE` and leave other clients disconnected during the run. Point `PLAYWRIGHT_BACKEND_URL` at that instance. The frontend test server must use the same backend URL. Set `PLAYWRIGHT_FRONTEND_URL` for a different UI origin and `PLAYWRIGHT_CHROME` for an installed Chrome executable. The screenshots are at `test-results/visual/`.

Set `PLAYWRIGHT_VERIFY_MODEL=1` to run the separate real-model browser test. Use a fresh backend with the ML URL configured, autonomous permission disabled, and an available Haridhar monitoring service. See the [F09 implementation notes](../knowledge-base/FAIZ/F09/implementation.md) for the API boundaries. This check writes `test-results-ml/visual/`.

The bundle is for local demonstration and engineering review. F12 owns deployment validation.

## Baseline experiments

Choose **Experiments** to configure a baseline, start or cancel execution, and inspect committed outcomes and manifests. The backend uses separate experiment storage. Set SENTINEL_EXPERIMENT_DATABASE to a fresh file for durable browser verification. Run PLAYWRIGHT_EXPERIMENTS=1 npm run test:browser against the isolated frontend and backend. [Experiment workflow and API](../knowledge-base/FAIZ/F11/f11-b.md)

## Live connection health

The console requires the F12-A heartbeat subprotocol. The connection indicator and last authoritative snapshot receipt are separate. When contact expires, controls stay disabled until a fresh snapshot arrives. [Heartbeat timings and state semantics](../knowledge-base/FAIZ/F12/f12-a.md)

## Factory inspection

Use the five named views or drag to orbit and scroll or pinch to zoom. The shared stream drives the displayed spindle motion and contextual telemetry. Machine Inspector and the roster remain available if WebGL fails. **Measure render** observes 1.6 seconds while paused or 12 seconds during playback. It displays observed frame, draw-call and resource counts. See the [Stage B implementation notes](../knowledge-base/FAIZ/F10/stage-b.md).

Use `PLAYWRIGHT_FACTORY=1 npm run test:browser` with the existing isolated frontend and backend setup for screenshots and WebGL, asset and fallback checks. Results are under `test-results-factory/`. The [Stage A notes](../knowledge-base/FAIZ/F10/stage-a.md) describe what is visual and what comes from live simulation.

For Stage C closeout, start a **fresh** isolated backend with `SENTINEL_MACHINE_COUNT=20`. Run `PLAYWRIGHT_FACTORY_CLOSEOUT=1 npm run test:browser` for the five functional workflows and `PLAYWRIGHT_FACTORY_PROFILE=1 npm run test:browser` for the separate 60-second rendering observation. Each audit run needs fresh storage because simulator reset preserves scheduled faults. See the [Stage C report](../knowledge-base/FAIZ/F10/stage-c.md).
