# F10 Stage C | Functional closeout

Faiz approved F10 Stages A–C for local, single-operator functional use after Stage C verification. Artistic approval is separate and remains pending. Factory is the primary route and F09 Overview, Machine Inspector, Simulation Lab, Intelligence and History remain available. F11 implementation remains locked pending joint integration and the atomic server-side generation guard. [Stage A rendering and materials](stage-a.md), [original asset register](assets.md), [Stage B controls and scenario parameters](stage-b.md)

## Architecture and corrections

| Area | Implementation |
|---|---|
| Rendering and assets | R3F mounts one demand-driven canvas on the Factory route. A locally generated CNC GLB supplies the enclosure, access doors and separate Y-axis spindle. Bays clone transforms and share geometry and materials. Hall sections are instanced. The loader owns the asset buffers and cancels fetch and its deadline on exit. No third-party model or texture is needed. |
| State and animation | The existing F09 WebSocket owns live snapshots and history recovery. The scene maps run, generation and machine identity to its local instances. Actual RPM × 2π / 60 drives spindle motion, scaled by playback speed and compressed visually at high speed. The displayed numerical RPM remains authoritative. Pause, disconnect, reduced motion and nonrotating lifecycle states hold motion. A visual time budget bounds extrapolation between updates. The renderer submits no commands. |
| Camera | At 20 bays the former exterior eye for a rear row could fall inside an adjacent cabinet. Inspection presets now place the eye inside the aisle. A clearance volume computed from the loaded GLB bounds blocks orbit segments through cabinets. Long or obstructed flights rise above the cabinets, traverse and descend. Reduced motion uses immediate transitions. The hall and floor bounds remain in force. Clearance is against conservative cabinet boxes rather than full scene mesh intersection. |
| Selection and telemetry | Spatial picks and the roster share stable backend IDs. Roster disappearance or a generation replacement clears selection. Contextual telemetry distinguishes observations, setpoints, missing values and dataset wear versus elapsed cutting time. F09 renders model scores, provenance and recorded intervention outcomes separately. |
| Controls and demonstrations | Commands reuse F09 REST validation and the one-console mutation lock. Each scenario confirms its setpoints, preserves existing schedules and history, and reports acknowledged operations. Reset and disconnect are rechecked even after the last Play response, so an old response cannot report the demo as current. Accepted requests remain applied when a later one fails or cancellation is requested. This is a multi-request sequence. |
| Fallback and cleanup | Context-loss handling is installed before rendering and skips draws while the context is lost. Retry rebuilds only the 3D stage and reads the current generation and selection. Controls and the roster remain usable. Route unmount removes OrbitControls handlers and local live-state subscriptions, disposes Three resources and terminates render activity. The shell retains the shared stream. |

## Deferred final refinement

Faiz remains dissatisfied with the visual quality. Functional and artistic approval are separate. The final refinement phase retains:

- Premium factory-first composition and less conventional dashboard styling, with consistent visual hierarchy across the site.
- Higher-quality industrial machine assets, more realistic mechanical geometry and improved factory architecture.
- Sophisticated physically based materials, cinematic light, carefully designed gradients, and warm/cool atmospheric balance.
- Premium typography, purposeful cinematic camera choreography and responsive visual polish.
- Sustained rendering optimization, asset tuning and full-population GPU profiling across representative devices.

The atomic server-side generation guard is still required before F11 or shared control. Browser-side checks cannot prevent a transmitted delayed command from reaching the subsequent generation. F02-B and F07-B remain pending, including operational context and execution receipts. The application-level WebSocket heartbeat is mandatory for F12.

## Engineering learning and interview notes

| Question | Answer |
|---|---|
| Why animate from actual rather than commanded RPM? | The plant can accelerate, decelerate or degrade while the command remains constant. Animation uses the measured state and leaves the numerical display unchanged. |
| Why compress high visual speeds? | A regularly sampled render can make fast motion look still or reversed. A monotonic visual compression preserves a useful motion cue while the console carries the true RPM. |
| What does simulation generation protect in the browser? | It scopes rotor state, live selection and pending feedback. Atomic rejection of cross-generation requests still belongs at the server mutation boundary. |
| Why avoid one renderer per machine? | A single canvas, shared GLB geometry and instanced hall reduce duplicate contexts and GPU resources while each machine keeps its own transform. |
| Why choose cabinet bounds for the camera? | Bounding boxes computed from the actual model are cheap and conservative. They cover the known cabinet collision without adding a physics engine. |
| How does the console keep working after context loss? | Selection and operations live outside the canvas. The scene unmounts and retries independently against current live state. |
| What makes demo acknowledgement trustworthy? | The steps are counted only after validated backend responses. Cancellation cannot retract an already transmitted command and the report shows which stages were acknowledged. |
| What do stable renderer counters establish? | They give bounded evidence about Three's tracked geometries and textures during the measured run. They provide no byte-level GPU leak guarantee. |

## Functional verification

- Used fresh SQLite storage and the unchanged backend at its configured maximum of 20 machines. Compared every browser roster ID against the REST roster, selected front and distant bays, inspected far exterior and spindle views, and checked return to overview and reset. Roster removal and rediscovery used an explicitly filtered WebSocket test fixture because the backend does not offer a live remove command. All other roster entries and observations in that test came from the backend.
- All five presets ran through real controls, optional fault scheduling, start and play. Requested load and 1,500 commanded RPM matched the presets. Four faults activated, normal operation showed no active fault, and a separately scheduled fault survived. Separate tests verified a browser-injected error response, interruption after the first acknowledged command, reset during preparation, cancellation, and duplicate prevention.
- Chrome's actual `WEBGL_lose_context` extension reproduced loss once while paused and once while active. Retry restored the selected machine and its current state. Unsupported startup WebGL and GLB failure/retry also passed. Five remounts covered Machine Inspector, Intelligence, Simulation Lab, History and Overview. One WebSocket stayed open. All 16 observed WebGL contexts, including capability probes, emitted loss by the end. Repeated wide-view measurements retained 53 geometries and 6 textures, with 673 draw calls and 350,106 triangles.
- Browser-emulated touch selected a cabinet directly and pinched the camera. Tests covered reduced motion, roster keyboard selection, the selected-controls focus target, confirmation focus, and no horizontal overflow. Axe reported no violations for the tested WCAG 2.0/2.1 A and AA rules at 1440 × 1000, 820 × 1100 and 390 × 844. Physical mobile hardware was unavailable.
- The existing active two-bay test showed actual-RPM animation, speed and load changes, pause holding the rendered frame, stopping deceleration and generation isolation. An unconfigured intelligence service did not block machine or playback operations.

Screenshots are in `frontend/test-results-factory-closeout/visual/` and `frontend/test-results-factory/visual/`. Representative files include `full-population-overview.png`, `full-population-far-exterior.png`, `full-population-far-spindle.png`, and `touch-inspection.png`.

## Regression and sustained rendering results

| Verification | Final result |
|---|---|
| Backend and simulation | 460 passed, 0 failed or skipped. Existing Starlette/AnyIO deprecation warning. |
| Frontend | 34 passed, 0 failed or skipped. New coverage checks camera endpoints for every population from 1 to 20, representative full-factory flights, and a reset overtaking the last demo response. |
| Production browsers | Six existing Factory, five Stage C functional, five F09 and one H10 monitoring workflow passed. One separate sustained benchmark passed. Final results were 18 passed, 0 failed or skipped. |
| Real model | The H10 service returned an accepted external-service classification score of 0.01. Factory and Intelligence displayed the result, History retained it, and no intervention executed. |
| Static and build | TypeScript, ESLint, Vite production build and `git diff --check` passed. The known Zod annotations and lazy-chunk size warnings remain. Entry JavaScript was 128.50 kB gzip and the lazy Factory chunk 282.42 kB gzip, up 0.42 kB from Stage B. The original GLB remains 461.13 KiB. |

Pinned Chrome for Testing 161 on Apple M5 and ANGLE Metal submitted **3,620 frames in 60.35 seconds**, averaging **60.0 FPS**. The largest observed submission interval was **17 ms**. The desktop viewport was **1440 × 1000**, Standard quality in Overview, **20 real bays**, one running spindle, and 1× playback. The panel check remained responsive during playback. Start and end samples each reported **692 draw calls**, **353,902 triangles**, **53 geometries**, and **6 textures**. Frame submissions are a browser observation. GPU frame time, byte-level GPU memory, other hardware and a population with all spindles running remain unverified.

Earlier attempts are retained as qualification evidence. The installed Chrome session closed before 60 seconds. The pinned headless shell completed the interval with SwiftShader and submitted only 274 frames, below the 600-frame benchmark threshold. The pinned full browser completed on Metal and passed. A touch harness retry corrected the Axe context setup, and a repeated demo test correctly hit the persisted fault identifier when it reused its database. The final workflow ran in fresh storage.
