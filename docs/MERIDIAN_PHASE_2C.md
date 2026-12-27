# MERIDIAN — The Long Shift

Phase 2C is ready for artistic and engineering review on creative/meridian, based on 996587053aaf648bff06e5d55ef415d6bc32118b. No Phase 3 integration has begun. F02-B awaits joint approval, F07-B awaits live integration and F11-C remains locked.

## Launch and reproduce

From ~/Projects/SENTINEL-MERIDIAN/frontend run npm ci on a fresh checkout, then npm run dev -- --port 5182. Open http://localhost:5182/meridian.html. The original React console remains at /. The Evidence links open its existing hash routes. The console needs a separately configured backend for live data.

Use Pause, Skip intro or Operations during the five-second reveal. Scroll in steps, swipe vertically, use arrows or select a station directly. Escape returns to the hero. The circular arrow replays. Reduced motion opens on the stationary hero and changes views immediately. Operations offers a clearly labelled illustrative rotation only. No machine identity, reading, fault, diagnosis, command or execution receipt is invented.

## Source and design decisions

From frontend run the following command with the sibling LOOKDEV workspace present.

```sh
/Applications/Blender.app/Contents/MacOS/Blender -b -t 2 --factory-startup --disable-autoexec --python-exit-code 1 -P tools/export_arc.py
```

Blender 5.3.1 evaluates the Phase 2B scene containing the original Phase 2A assembly. The script copies evaluated meshes and curves into temporary batches, groups by mechanical role and motion, and writes public/arc.glb and tools/arc.json. No source save or offline render is needed. The inventory lists source members, materials and triangles per batch. The local X rotation axis passes through Blender (0,0,1.18), exported to (0,1.18,0). The cutter, toolholder, inner race, shaft, coupling, encoder wheel and motor rotor are isolated from stationary parts. Housings, workpiece, lubrication lines and the stator stay fixed. This grouping is a visual assumption.

The source has 182,804 evaluated triangles. The GLB has 15 named groups and 25 materials. Joining small parts by assembly and sharing material slots kept submission cost low. Retaining bevels and full macro geometry met the budget without decimation, instancing or a geometry decoder. Procedural object-space surface variation, a generated reflection map, soft contact planes and a cached directional shadow replace offline texture work. The cached shadow does not follow individual rotating details. There is no image texture set requiring ORM packing, baked AO, normal maps or KTX2. Reconsider those options if later art changes increase transfer or shading cost.

The independent Vite entry keeps the engineering WebSocket and mutation handlers out of this disconnected experience. src/meridian/arc.ts defines the visual asset, camera poses and station metadata. stage.ts loads one model and owns rendering, projection, quality and cleanup. main.ts owns the navigation, input, motion and disconnected view. style.css defines desktop and portrait layouts. A depth-tested transparent typography plane sits behind the machine. The native animation loop interpolates camera positions, targets and lenses and stops when idle. Discrete scroll stations and explicit interruption did not require GSAP or ScrollTrigger. The fallback JPEG is a capture of the browser canvas without controls.

## Verification

Run npm test, npm run lint and npm run build. With the local development server running, node tools/check-meridian.mjs uses installed desktop Chrome and Playwright. Capture files and performance.json are in ../review relative to frontend. The silent H.264 clip uses timestamped Chrome screencast frames. It shows the reveal, wheel navigation, operations transition and illustrative rotation. Its capture cadence is independent of the performance run.

52 tests passed, lint and the TypeScript production build passed. Vite reported a shared Three.js loader chunk over 500 kB and removed misplaced pure annotations in Zod. The browser probe checked the six stations, pause, skip, keyboard, menu, disabled commands, reduced motion, touch, portrait width and context loss. Portrait browser emulation is not physical phone testing. Screenshots and the MP4 remain in the local review directory and are excluded from the Git checkpoint. The tracked performance.json retains the numerical browser evidence.

Headed Chrome on the Apple M5 Metal renderer, 1440 × 900 CSS pixels, requested DPR 2 capped at 1.5. Active animation-frame intervals, excluding idle periods and recording overhead, measured 59.2 FPS during the reveal, 60.0 during station movement and 60.0 during operations. Median 16.7 ms throughout. P95 was 17.3 / 17.1 / 17.2 ms. The 30-second operations window returned 25.83 seconds of sampled intervals. Unsampled time is excluded. This short run does not establish thermal equilibrium or long-session stability.

A separate production preview at DPR 1 transferred 3,660,584 bytes including navigation. GLB 3,396,500 bytes, local fetch 16.9 ms, parse 5.5 ms and first draw submission 125.4 ms from asset request. Hero steady frame 76 calls and 182,812 submitted triangles, including shadow planes and text. This excludes initial shadow generation. A synthetic permanent pagehide probe counted 215/215 buffer and 142/142 vertex array deletions. Explicit deletes covered 8/12 textures, 9/13 programs and 43/46 framebuffers before context release. WebGL reported isContextLost true. This checks teardown, not OS memory reclamation.

## Phase 3 proposal

After approval, discover machine IDs dynamically from the engineering store and bind a selected instance to its own visual definition. Keep fleet rows lightweight and load only the selected asset. Preserve freshness guards and the existing generation-aware command and receipt paths. Key physical samples by run, generation, machine and physics_sample_time_seconds. Reset interpolation on identity changes and freeze on stale data. Treat completed_cycles as an aggregate. Keep any angular phase illustrative and independent from scroll. Verify recovery, coasting, reset and paused stepping before introducing live controls. Maintain all joint integration gates.

### React integration requirements

The separate meridian.html entry is the Phase 2C isolation boundary, not a second production application. In Phase 3, move the scene and interaction lifecycle into a React feature mounted by the existing HashRouter in src/ui/shell.tsx. Keep the existing root providers and the single liveStore.start()/stop() owner in src/main.tsx. The MERIDIAN component must subscribe through the existing store and use the established API client, contracts and operation handlers. It must not open another WebSocket, start another polling loop, create its own API client, copy generation guards or implement physics.

Keep the scene renderer independent of machine state. A visual definition should map a discovered machine instance to an asset URL, named assemblies, camera presets and supported bindings. Load the detailed GLB only for the selected machine. Retain the existing Overview, Machines, Intelligence, Simulation, Experiments and History routes and preserve their functional behavior. The current Evidence links are navigation to those routes, not replacement pages.

The operations stage currently displays unavailable values and disabled commands by design. When connected, show authoritative values only from a fresh store snapshot and label stale retained values. Route control requests through the existing generation-aware operation layer. Show the command result and confirmed state separately. Keep ML predictions and intervention outcomes tied to their real provenance. The visual rotor angle remains local illustrative state because the stream contains no absolute phase. Animation can use observed actual RPM only under the documented freshness and simulation-time rules. On run, generation or selected-machine changes, clear render interpolation and any cycle baseline. Do not let cinematic scroll change simulation time.

For verification, exercise dynamic machine counts, disconnect and resync, paused manual steps, coasting after stop or failure, reset, rejected and stale-generation commands, reduced motion and asset disposal. Run the existing frontend test suite and browser tests alongside new MERIDIAN integration checks. Live closed-loop work and comparative trials remain subject to F07-B and F11-C gates.
