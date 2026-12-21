# F09 refinement and engineering audit

## Visual decisions

The original green-tinted workspace, rail, panels, borders and status banner gave positive-state color too much visual weight. The design now uses neutral workspace (`#101114`), rail (`#15171B`), panel (`#1C1F24`), raised surface (`#252930`) and divider (`#363B44`) tokens. Text uses `#F0F2F5`, with secondary text at `#A4ACB8`. Mint `#A4E5BD` is reserved for brand, primary actions and positive states. Amber `#E5B567` signals warnings, red `#F19A9A` signals failures, and blue `#A3C4EA` identifies maintenance and informational context. The neutral keyboard focus ring stays visible over colored controls.

The overview now has a compact playback strip instead of a decorative banner. Navigation selection uses a neutral fill and thin brand indicator. Measured values are visually separated from requested setpoints in the machine inspector. Charts use blue circles and amber squares, quiet gridlines, a shared inspection readout and responsive axis labels. A chart with one observation marks its exact timestamp. Numeric selections, tooltips, tables, dialogs, and statuses reuse the same tokens. Playback, terminology and chart data sources are unchanged.

## Corrected frontend defects

| Finding | Root cause | Correction and coverage |
|---|---|---|
| **Medium.** A backfill failure could leave a permanent gap behind the moving stream cursor. | The cursor tracked accepted frames independently of failed recovery queries. The failed range was discarded. | Keep the incomplete range, combine it with later recovery, and allow a direct retry on the existing socket. A test fails a gap query, advances the stream and verifies recovery still starts at the original cursor. Durable IDs deduplicate replay. |
| **Medium.** A reset confirmation could survive a remote reset. | The open dialog was a boolean, and its callback used the newest render's generation. | Capture generation when opening. Dismiss the dialog when that generation changes. A browser test resets from another client while the dialog is open. |
| **Low.** Feedback could outlive its generation. | Route feedback had no generation identity. | Bind feedback to the generation. A browser test holds a command across reset and checks that its old acknowledgment never appears as success in the new generation. The new state still comes from the stream. |
| **Low.** A large finite chart value could cause invalid SVG coordinates. | Scaling multiplied a finite value by pixel dimensions before normalizing. | Normalize before scaling and bound the axis domain. Unit tests cover the maximum finite input and a single timestamp. |

One store owns the native socket and detaches obsolete handlers. Sequence, snapshot and run checks reject stale deliveries. Recovery has one in-flight plan, at most four pages per category per attempt, and 400 retained rows per category. Archive queries consume their cancellation signals, validate exclusive pagination cursors and retain at most five pages. Test coverage also exercises malformed frames, mobile overflow, keyboard focus, null live torque and power, and prediction provenance. Simulator values and authorized intervention outcomes stay backend-owned.

## Backend findings and approval impact

| Finding | Reproduction and present impact | Mandatory follow-up |
|---|---|---|
| **Application heartbeat absent. Medium.** | Paused sockets can legitimately be silent. An isolated browser test withheld real application frames while leaving the connection open, advanced the backend by 2 s, and observed that the browser still showed the last 0 s snapshot. Receipt time stayed fixed. Closing the transport showed stale state and disabled live controls. Reconnect restored 2 s. The header now says “Stream connected” and shows local receipt time instead of asserting data freshness. | **Mandatory for F12 reliability validation.** One option is to periodically send an unchanged full-state update during idle periods, with the next sequence and unchanged durable cursor. Require that a healthy paused simulation stay connected and that withheld application frames trigger the freshness deadline. |
| **Generation precondition absent. Medium locally, high for shared control.** | A live browser PATCH initiated in generation A was held before reaching the backend. A second client reset to generation B. Releasing the PATCH returned HTTP 200 and changed B's requested load to 62%. The tab's busy gate prevents overlapping local commands, and the frontend withholds old feedback. It cannot prevent execution of an already transmitted request. | **Mandatory before F11 comparative experiments or shared control.** One option is to send the visible generation as a conditional request header such as `If-Match`. Compare it under the same backend lock as the mutation. An obsolete request must be rejected without changing the new generation. Coordinate the contract and CORS support before enforcing the header. |

Uvicorn's installed `websockets` transport uses protocol ping and pong, with 20 s defaults for ping interval and timeout. It can help uncover transport loss. Browser JavaScript does not receive those frames, and a responding transport cannot establish application snapshot freshness. This audit controlled frame delivery and a real socket close. It did not measure packet-blackhole detection across real network intermediaries. [WebSocket standard, ping and pong frames](https://websockets.spec.whatwg.org/#ping-and-pong-frames)

## Evidence

**Closed out. Faiz approved F09 for local, single-operator development with the two documented follow-ups.**

| Current check | Result |
|---|---|
| Complete backend regression | 460 passed, 0 failed, 0 skipped, 2.68 s |
| Frontend unit and component suite | 18 passed, 0 failed, 0 skipped |
| TypeScript and ESLint | Passed |
| Production build | Passed, 411.01 kB entry JavaScript and 128.22 kB gzip |
| Production-build browser suite | 5 passed, 0 failed, 0 skipped, 18.2 s |
| Real-model monitoring browser suite | 1 passed, 0 failed, 0 skipped, 4.5 s |

The prior entry bundle was 127.99 kB gzip, so the measured entry increased by 0.23 kB. The local initial overview plus snapshot took 390 ms in the final browser run versus the previous single sample of 369 ms. These are individual observations, without throughput or long-session claims. The known Starlette/AnyIO deprecation and optional Zod annotation build warnings remain. The mobile browser audit reported no failures in the selected WCAG A and AA axe checks. The real model produced an accepted prediction at 4 s with a displayed score of 0.01, which was recoverable in History.

All audit backends used temporary SQLite files and separate ports. The real-model test used the existing locally rebuilt Haridhar artifact with proposals disabled and no autonomous permission. The backend and ML sources remain unchanged. F10 is ready for separate authorization. F02-B and F07-B remain pending. F11 and F12 remain locked.

Screenshots are under `frontend/test-results/visual/` for Desktop 1440 × 1000, Tablet 820 × 1100 and Mobile 390 × 844. They include idle and playing factory states, a running machine, Simulation Lab, Intelligence and History. The original overview captures are under `frontend/audit-captures/`. The real monitoring screenshot is under `frontend/test-results-ml/visual/`. Captures are local ignored artifacts.
