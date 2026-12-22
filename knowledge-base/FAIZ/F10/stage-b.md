# F10 Stage B | Live factory

## Local operation

Start the existing backend from the repository root, then the frontend in a second terminal.

```sh
.venv/bin/python -m uvicorn backend.main:create_app --factory --host 127.0.0.1 --port 8765 --workers 1
```

```sh
cd frontend
npm ci
npm run dev
```

The default Factory route at http://localhost:5173 connects through the single F09 stream. The Stage A `#/factory` bookmark opens the same route. The F09 Overview is at `#/overview`. Use the canvas or the keyboard-accessible roster to select a bay. Scene hover and selection are marked on the floor and in the viewport. Select a camera preset or drag to orbit and scroll or pinch to zoom. The selected machine panel provides measurements, controls, prediction provenance and intervention outcomes. Its links open the detailed charts in Machine Inspector or select the relevant machine in Simulation Lab for supported fault and maintenance operations. WebGL or asset failure leaves the roster and controls usable.

## Rendering and state

| Area | Implementation |
|---|---|
| Mechanical motion | The Stage A `SpindleRotor` turns about local Y. `bindings.ts` converts actual RPM to radians per simulated second using RPM × 2π / 60. `viewport.tsx` multiplies by playback speed and integrates rendering time. Rates above one visual revolution per wall second compress monotonically toward 2.5 per second. Numeric RPM always comes from the backend. |
| Lifecycle and freshness | Running and stopping machines with positive actual RPM rotate during playback. Paused, offline, failed, maintenance, reduced-motion and disconnected states hold the spindle. The renderer stops extrapolating the displayed phase after one expected scheduler interval plus 350 ms without a new endpoint. That budget bounds visual motion and does not classify an idle socket as disconnected. An already-received snapshot may remain last known. |
| Reset and cleanup | Run plus generation key the rotor transforms and animation budget. Selection and detailed control instances are scoped to that timeline. Motion reads the F09 store without writing state. Canvas, asset cleanup and camera event handlers are released on route exit. Stage A shared resources and the same local GLB are reused. |
| Camera | A single OrbitControls instance owns input. The rig eases to each preset from the current pose. A new preset or bay replaces the previous transition. Pointer or wheel input interrupts it. Reduced motion jumps to the destination. Wider moves rise to clear enclosures and obey hall bounds. There is no per-mesh collision solver. |
| Telemetry and intelligence | Observations retain actual and commanded RPM, load, torque, power, Kelvin temperatures, dataset wear and separate cutting time. Null readings have an unavailable label. The shared prediction renderer distinguishes validity, provenance, clock age, score, anomaly and ranked features. An earlier audit outcome remains distinct from the current proposal. No estimate of real-world failure probability is generated. |
| Controls | Factory issues existing validated REST mutations through F09's operation guard. The stream remains authoritative for display. Reset uses confirmation. Factory playback does not start scheduled inference if it is configured with autonomous permission or mode. F09 routes remain available. |

The visualization does not implement cutting trajectories, material removal, coolant flow, vibration, deformation, or internal temperature fields. The cutaway is illustrative; door removal is an inspection presentation.

## Guided demonstrations

Select an offline machine at zero actual RPM with no active fault, pause playback, and use monitoring-only mode with autonomous permission disabled. Review the current and proposed setpoints before launching. All presets command 1,500 RPM and preserve the current playback speed. Faults schedule against the reviewed simulation clock at +8 seconds, with severity progression per active cutting second.

| Preset | Requested load | Fault | Initial severity | Progression |
|---|---:|---|---:|---:|
| Normal | 50% | None | — | — |
| Progressive overload | 65% | OVERLOAD | 0.15 | 0.02 |
| Cooling degradation | 50% | COOLING | 0.20 | 0.015 |
| Tool degradation | 55% | TOOL | 0.15 | 0.02 |
| Rotational degradation | 50% | ROTATIONAL | 0.15 | 0.025 |

The sequence is `PATCH controls → POST fault (optional) → POST start → POST play`. It rechecks live context between requests and reports acknowledged steps. Cancel stops future requests after the current response. Leaving the route also stops future requests. Previously accepted changes remain applied. Pause playback or use Stop machine to interrupt an already running scenario. Demos do not reset the simulation, remove historical schedules, choose a physical failure, enable inference, or guarantee a prediction. Reset is a separate confirmed operation and replays existing schedules.

One UI operation lock prevents duplicate launches and conflicting operations from this browser. No atomic multi-request backend transaction or server-side generation guard is implied. External controls, disconnects, a delayed transmitted request, or previous schedules can affect the result. Review current state after any partial failure.

## Verification

| Check | Result |
|---|---|
| Backend and simulation | 460 passed, 0 failed or skipped. Existing Starlette/AnyIO deprecation warning. |
| Frontend | 32 passed, 0 failed or skipped. Eight Stage B cases cover rate conversion and compression, bay focus, camera interpolation, scenario sequencing, failure, cancellation, changed generation or permission, and invalid initial state. |
| Production browser | Six Factory and five F09 workflows passed, with 0 failures or skips. Factory coverage includes canvas raycasting, keyboard and touch roster selection, null readings, camera switching and orbit, actual motion and paused frames, control changes, stop/deceleration, reset, progressive fault observation, duplicate prevention, cancellation and asset/WebGL fallback. F09 covers existing fault/maintenance, history, navigation, connectivity, and the known generation-precondition race. |
| Real-model browser | One passed, 0 failed or skipped. The calibrated H10 forest returned an accepted external-service AI4I score of 0.01. The Factory and F09 displayed it, History persisted it, and no intervention occurred. |
| Static checks | TypeScript, ESLint and Vite production build passed. Vite retained the Zod annotation and large lazy chunk warnings. |
| Sustained observation | Apple M5, headless Chrome with ANGLE Metal, two discovered machines, 1440 × 1000, one active spindle, playback at 8×. Measured 60 FPS over 12 s with 720 frames, 64 draw calls, 37,880 triangles, 36 geometries, 6 textures and 6 ms local GLB fetch/decode. This sample does not establish physical-phone or full-population performance. |
| Build | Entry JavaScript 128.50 kB gzip. Lazy factory JavaScript 282.00 kB gzip, up from 276.17 kB in Stage A. Factory CSS 1.48 kB gzip. GLB unchanged at 461.13 KiB. |

The real rotation demo scheduled at 0 s and injected at 8 s. At 25 s, persisted telemetry reported **1,134.49 actual RPM**, **310.55 K**, and **1,500 RPM commanded**. Pause preserved the displayed rotor frame during inspection. Earlier combined browser runs ended with Chrome closing during the sustained case. The final suite passed with the sustained case in its own worker. Desktop and reduced mobile screenshots were inspected. Captures are in `frontend/test-results-factory/visual/`, including `stage-b-fault-telemetry.png` and `mobile-reduced.png`. The real-model capture is in `frontend/test-results-ml/visual/`.

## Stage C and deferred work

Review desktop and touch workflows, camera collision and framing across a full population, actual graphics context loss, and longer sustained rendering and resource retention across repeated route changes. The Stage B scope is local and single operator. No approval of F10 or its artistic direction has been granted.

The backlog retains higher-quality industrial assets, improved factory architecture, photorealistic materials, cinematic lighting, environmental gradients, premium typography, final website composition, advanced camera choreography, cross-screen visual consistency, sustained GPU optimization, full-population rendering, and final responsive visual polish.

F02-B joint approval and F07-B closed-loop integration remain pending. The atomic backend generation guard remains mandatory before F11 or shared control. The application-level heartbeat remains mandatory for F12. F11 and F12 remain locked.
