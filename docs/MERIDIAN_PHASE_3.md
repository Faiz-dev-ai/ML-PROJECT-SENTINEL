# MERIDIAN — Phase 3 Live Integration

Phase 3 integrates the MERIDIAN Three.js experience into the existing React console on `creative/meridian`, building on the Phase 2C foundation (`2c22e5380ba9bd4d85aa5cb050bd6a4a19e2110c`). F02-B remains pending joint approval, F07-B live ML integration remains pending, and F11-C remains locked.

## React and Three.js integration

- **Router integration:** `src/ui/shell.tsx` lazily mounts `src/meridian/live.tsx` at the `#/meridian` route inside the existing `HashRouter` and `liveStore` lifecycle owned by `src/main.tsx`. No second WebSocket client or polling loop is created.
- **Renderer lifecycle and disposal:** `src/meridian/live.tsx` mounts the Three.js scene once via `stage(element, arc)` (`src/meridian/stage.ts`), reads live state via a `current` ref inside the `requestAnimationFrame` loop, and cancels animation frames, detaches `webglcontextlost`, and calls `view?.dispose()` on unmount.
- **Accessibility:** Mode content (`film`, `station`, `operations`) and the render status `<output>` are wrapped in a `<main>` landmark alongside the `<header>` navigation landmark, resolving the `axe` `region` finding with 0 violations across all three modes.

## Authoritative telemetry bindings

- **Dynamic fleet discovery:** `Meridian` subscribes to `useLive(s => s.state)` and discovers `roster` from `snapshot.machines`, clearing `selected` if a machine leaves the roster.
- **Independent selection & telemetry rail:** Selecting a machine updates `SelectedMachine` (`src/features/factory/operations.tsx`), `Scenario` (`src/features/simulation.tsx`), `GuidedDemo`, and the 10-field `.meridian-rail` telemetry readout (`actual_rpm`, `commanded_rpm`, `operating_load`, `torque_nm`, `mechanical_power_w`, `ambient_temperature_k`, `process_temperature_k`, `tool_wear_minutes`, `completed_cycles`, `physics_sample_time_seconds`).
- **Mechanical rotation:** `visualSpindleRate` and `advanceSpindle` (`src/features/factory/bindings.ts`) drive rotor rotation in `operations` mode strictly from authoritative `actual_rpm`, connection freshness (`connection === 'live'`), scheduler play state, speed multiplier, and `prefers-reduced-motion`, resetting local rotor angle on `run_id:generation` or `selectedId` changes.

## Command safeguards

- **Guarded operations:** All machine start/stop/control, playback play/pause/resume/step/reset, fault scheduling, maintenance, and guided demonstration actions route through `useOperation()` (`src/live/operation.ts`) and `api` (`src/api/client.ts`), enforcing `X-Simulation-Generation` headers, confirmation dialogs (`Confirm`), and `connection === 'live'` freshness checks.
- **Stale state handling:** When `connection !== 'live'`, `.meridian-stale` alerts the operator that retained values are stale and commands/motion are suspended, with a `Retry connection` trigger calling `liveStore.retry()`.

## Maintenance issue root cause and resolution

- **Symptom:** In the live browser workflow, `Review maintenance` remained disabled after `machine_001` stopped and returned to `OFFLINE` at `0.0` RPM.
- **Root cause:** In `src/meridian/live.tsx`, `<Scenario>` and `<SelectedMachine>` were rendered as siblings inside `.meridian-live-panels` with the identical React key `key={identity+selectedId}`. Switching between `machine_001` and `machine_002` caused React to emit a duplicate-key warning and retain unmounted/stale `<Scenario>` DOM nodes. `check-meridian-live.mjs`'s `.first()` selector clicked the stale first `<Scenario>` button whose fieldset was disabled.
- **Resolution:** Assigned distinct sibling keys (`'scenario:' + identity + selectedId` and `'machine:' + identity + selectedId`) in `src/meridian/live.tsx` and removed `.first()` from the `Review maintenance` assertion in `frontend/tools/check-meridian-live.mjs` so uniqueness is enforced.

## Regression results

- **Full Python suite (`python -m pytest`):** `553 passed` in `8.95s` (`192` in `backend/tests` + `361` in `tests/simulation`), matching the approved engineering checkpoint count (`553`). (The earlier `192`-test run only targeted `backend/tests`.)
- **Frontend unit tests (`npm test`):** `9` files, `52` tests passed.
- **Static checks & build:** `npm run typecheck` (`tsc -b`), `npm run lint` (`eslint .`), `npm run build` (`vite build`), and `git diff --check` all passed with 0 errors.
- **Live browser verification (`node tools/check-meridian-live.mjs` on isolated `127.0.0.1:8768` / `localhost:5185` with `:memory:` DBs):** Passed end-to-end — machine discovery, independent selection, startup/RPM/cycles, controlled stop (`Running` → `Stopping` → `Offline`), authoritative maintenance eligibility and completion, pause/resume/manual step, fault scheduling and activation, generation reset and `412` stale-command rejection, guided `overload` degradation scenario (`0.65` load, `Running`, `Active fault`), mobile (`390×844`) zero-overflow check, keyboard `Tab`, renderer disposal/re-mount across `#/` ↔ `#/meridian`, and `maxConcurrentSockets === 1`.
- **Accessibility & reconnect checks:** `@axe-core/playwright` reported `0` violations across `film`, `station`, and `operations` modes; simulated WebSocket drop via `routeWebSocket` triggered `.meridian-stale` and recovered to `Connected` via `Retry connection`.

## Performance measurements

Measured in headed Chrome (`1440×900`) against `vite preview` production build (`VITE_BACKEND_URL=http://127.0.0.1:8768`) over a 4-second live operation window with active telemetry updates, mechanical rotation, and machine switching (`machine_001` ↔ `machine_002`):

| Metric | Phase 2C | Phase 3 Live | Notes |
| --- | --- | --- | --- |
| Live FPS / median / p95 | ~60.0 FPS / 16.7 ms / 17.2 ms | **60.1 FPS / 16.7 ms / 17.3 ms** (`241` samples) | Short 4 s active window; no thermal equilibrium claim |
| Draw calls / triangles (operations) | 76 calls / 182,812 triangles | **76 calls / 182,812 triangles** | Initial shot-0 hero frame is frustum-culled to 35 calls / 131,980 triangles |
| Initial production transfer | 3.66 MB | **3.81 MB** (`3,812,347` bytes) | +0.15 MB from integrated React console & operations modules |
| Production WebSocket count | N/A | **1** total | `React.StrictMode` dev mode opens/closes 1 extra sequential socket on mount; max concurrent is always 1 |

## Remaining limitations

- All machines currently share the single `arc.glb` visual asset; per-machine asset mapping is deferred.
- Performance was measured over a short 4-second live window rather than a long-duration thermal run.
- `vite preview` / `npm run build` still emits Vite's pre-existing chunk-size warning for the shared `GLTFLoader` bundle (`810.87 kB`).
- F02-B, F07-B, and F11-C remain gated pending joint approval.

## Phase 4 implementation requirements

- Map discovered `machine_id`s to per-machine visual definitions or station camera presets if distinct assemblies are introduced, without breaking `stage.ts` isolation.
- Preserve single-owner `liveStore`, `X-Simulation-Generation` guards, and `F02-B` / `F07-B` / `F11-C` boundaries when integrating any future approved ML monitoring overlays.
- Keep `check-meridian-live.mjs`, `pytest`, `vitest`, `tsc -b`, `eslint`, and `axe` checks green on any Phase 4 changes.
