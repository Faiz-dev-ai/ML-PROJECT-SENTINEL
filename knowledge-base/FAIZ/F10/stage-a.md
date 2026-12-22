# F10 Stage A | Machining hall

## Visual direction

The factory opens on a vertical CNC machining bay. Warm ceiling fixtures and a cool clerestory frame two depths of machinery against neutral steel and concrete. Painted enclosure shells, dark seals, satin side panels, machined surfaces and tinted glass use different material responses. The viewport uses an obsidian lower gradient so overlay labels stay readable over the floor. Mint remains in the product identity and state badges. Amber identifies the current camera preset and the decorative physical safety markings.

The close inspection presents the window, door guides, operator controls and the chamber. The cutaway removes the two access-door branches for inspection and shows the spindle holder, cutter, clearance above the billet, vise and slotted bed. The illustrated stack light and HMI are parts of the model. Use the roster for live lifecycle and fault information.

## Implementation

| Area | Implementation |
|---|---|
| Route | Factory is a lazy route in the existing SENTINEL shell. The F09 overview remains the default. |
| Renderer | Three.js 0.188.0, React Three Fiber 9.8.2 and matching Three types. Use native Three GLTFLoader, PMREM and OrbitControls. Fiber 9 matches the existing React 19 runtime. [Fiber compatibility](https://r3f.docs.pmnd.rs/getting-started/introduction) |
| Assets | One checked-in, locally authored GLB. Its assemblies and materials are reproducible from the Node generator. Geometry is indexed and batched per material and assembly. |
| Lighting | Linear-light reflection panels converted by PMREM, warm key and practical lights, cool side fill, PCF sun shadow, soft floor-contact textures, ACES tone mapping and sRGB output. There is no post-processing chain. |
| Camera | Wide, operational overview, exterior and spindle presets. Orbit and zoom constrain distance, elevation, azimuth and side/rear wall clearance, with no panning or automatic motion. A reset button restores the preset. |
| Quality | Demand rendering, shared GLB buffers, instanced hall elements, per-mesh culling, 1.5 DPR cap at desktop and DPR 1 on narrow viewports. The narrow profile uses smaller shadows and a smaller reflection environment. Antialiasing is selected when the renderer is created. |
| Fallback | Unsupported WebGL 2, initialization or context loss, and failed or timed-out asset loads offer Retry and a link to the machine inspector. Asset fetch aborts on unmount. The loader disposes its shared model buffers and materials once. Camera, floor texture and reflection resources have separate cleanup. |

Drei was omitted because the three required addons are already available in Three.js. Node and the npm lockfile reproduce the procedural model without Blender or a hosted asset service. Background documentation and installed project source were used to evaluate the tooling.

## What the simulator represents

The simulator models a generic rotating cutting process, with effective torque and thermal response. A vertical machining center is an illustrative enclosure for that process. Geometry is in approximate metres and is not derived from a machine specification. The scene does not simulate CNC paths, material removal, coolant or vibration. Cutting time and dataset wear remain different backend measurements.

- **`machine_id` and generation** key the bay instances. The first two sorted IDs occupy staggered front positions. Further machines fill rows of four in a deeper hall, up to the existing backend population limit of 20. The layout is a visualization convention. A disconnected roster is labeled last known. A missing roster produces empty bays.
- **Lifecycle and actual RPM** come from the F09 live store and appear beside machine links. The spindle pivot and a tested adapter for actual RPM in radians per second provide the next stage's animation boundary. Stage A keeps the geometry stationary.
- **Commanded RPM, load, torque, power, temperatures, wear, fault, maintenance and prediction** remain available through the existing machine inspector, live contracts and history. They are not inferred from the geometry. Commanded RPM is distinct from actual RPM and unavailable measurements stay null.

F10 consumes the existing F08 WebSocket through F09. Opening and leaving Factory creates no second subscription. The renderer never submits machine commands.

## Visual review and measurements

Headless Chrome used ANGLE Metal on Apple M5 and a local production build with two real discovered machines. Desktop was 1440 × 1000 and the reduced profile used a 390 × 844 viewport in the same browser. The renderer ran continuously for the 1.6 s diagnostic window and on demand outside it.

| Measurement | Observed result |
|---|---|
| Factory navigation to first frame | 884 ms in one final loopback sample |
| Machine asset | 472,192 bytes (461.13 KiB), 10 ms fetch plus decode in the final sample, 22 material batches and 10,876 asset triangles |
| Wide view rendering | 60 FPS observed, 96 frames in both profiles |
| Per-frame renderer counters | 99 draw calls and 50,750 triangles in the measured wide view |
| Resident WebGL resource counts | 35 geometries and 6 textures. Byte-level GPU memory was not measured. |
| Build impact | 128.29 kB gzip app entry, up 0.07 kB from F09. Lazy factory JavaScript 276.17 kB gzip and route CSS 1.17 kB gzip. The factory entry is outside the ordinary overview requests. |

The short observation is not a sustained-load result. Desktop and reduced captures do not establish performance on physical phones, different graphics stacks or a full factory population. Vite reported its chunk size warning for the lazy renderer and retained the existing Zod annotation warnings.

Review corrected visible floor-grain repetition, the enclosure roof seam, cutter clearance and an overhead camera hidden behind the roof. The final review covered the website, wide hall, exterior, cutaway, alternative orbit angle, operational overview and reduced view. Captures are in `frontend/test-results-factory/visual/`.

| Verification | Result |
|---|---|
| Existing backend regression | 460 passed, 0 failed or skipped |
| Frontend unit tests | 24 passed, 0 failed or skipped. Includes six new Stage A tests. |
| TypeScript, ESLint and production build | Passed |
| Stage A production browser | 3 passed, 0 failed or skipped. Covers live IDs, camera presets, route loading and leaving, disabled WebGL and GLB retry. |
| F09 production browser | 5 passed, 0 failed or skipped |
| Existing real-model monitoring browser | 1 passed, 0 failed or skipped using the previously rebuilt bundle |

## Stage B handoff

- Interpolate between the authored camera targets with reduced-motion support. Add explicit camera ownership when selection or interruption occurs. Stage A bounds the orbit inside the floor, ceiling and wall envelope. It has no per-machine or gantry collision.
- Build spatial selection from the ID attached to each scene group, with a keyboard equivalent and a contextual inspection panel. The Stage A detail presets target the first discovered bay.
- Animate only `SpindleRotor` from backend actual RPM and measured simulation time. Gate on generation, freshness and lifecycle. Design a visual treatment for high-speed aliasing. Keep illustrative doors, coolant and toolpaths separate from modeled behavior.
- Read contextual null-aware measurements directly from the existing store. Use the F09 machine inspector and controls as the operational path. Integrate the factory-first website navigation in its separately authorized stage.
- Validate more than two machines visually, test representative low-power hardware and add longer GPU and route-remount profiling. The default wide shot prioritizes the front pair, and the overview is the multi-bay perspective. The model uses stylized surface finish and procedural textures. It is not a photorealistic manufacturer replica.
- F02-B and F07-B remain pending. Generation preconditions are mandatory before shared control or F11. The application heartbeat remains mandatory for F12. F10 Stage A does not change those boundaries.
