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

Open [http://localhost:5173](http://localhost:5173). The backend starts paused. In Machine Inspector, start a machine with positive commanded RPM. In Simulation Lab, advance manually or play. Open History to inspect persisted samples and events.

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
