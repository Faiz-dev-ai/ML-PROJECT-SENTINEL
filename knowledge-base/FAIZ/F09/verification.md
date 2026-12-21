# F09 verification

Status: complete. Faiz approved F09 for local, single-operator development.

This page records the original implementation pass. See the [refinement audit](refinement-audit.md) for the current results and revised screenshots.

Faiz's starting commit was `5d3b457152c2ba0c1ad0aacb0c50f5bb22d9008c` on `faiz-systems`. The live OpenAPI document was read from a separate backend on port 18765 because port 8765 was occupied. Tests used isolated databases and left backend, simulation and Haridhar source unchanged.

| Check | Result |
|---|---|
| Baseline Python suite | 460 passed, 0 failed or skipped, 2.67 s |
| Final Python suite | 460 passed, 0 failed or skipped, 2.83 s |
| Frontend unit and component suite | 14 passed, 0 failed or skipped |
| Clean lockfile install | npm ci succeeded in a fresh temporary directory |
| TypeScript and ESLint | Passed |
| Vite production build | Passed, 410.39 kB entry JavaScript and 127.99 kB gzip |
| Playwright on production build | 3 passed, 0 failed or skipped, 13.3 s |
| Separate real-ML browser check | 1 passed, 0 failed or skipped, 5.0 s |

The Python suite still emits the historical Starlette/AnyIO deprecation warning. Rollup reports and removes two optional Zod annotation comments while generating the bundle. The measured initial navigation to a rendered overview and first live snapshot took 369 ms on the local browser run. This is one loopback measurement, without a long-duration load test or browser performance budget.

The desktop workflow verified machine discovery, missing measurements, load and RPM changes, start, decelerating stop, play, pause, resume, manual stepping, fault scheduling and activation, maintenance, reset, filtering, and saved history from the previous generation. Mobile checks covered five primary screens and found zero axe violations in the selected WCAG 2.0/2.1 A and AA rules. They also verified the keyboard skip link, reduced motion and document width. Desktop and mobile workflows checked browser console and uncaught errors. The reconnect case forced a real browser WebSocket to close and verified stale labeling followed by a fresh snapshot.

Chrome captures covered 1440 × 1000 desktop, 820 × 1100 tablet and 390 × 844 mobile viewports. Review corrected native dialog focus, keyboard access to scrolling tables, distorted chart labels, and skip-link visibility in full-page captures. Dense history tables scroll within their named regions on narrow screens. Screenshots are generated under `frontend/test-results/visual/`, with the real prediction capture under `frontend/test-results-ml/visual/`.

The real-ML check used Haridhar's locally rebuilt `ai4i-1.0.0` artifact, the live Faiz backend and disabled autonomous permission. The frontend displayed an accepted external-service normal classification with rounded score 0.01 at simulation time 4 s, presented ranked features, and retrieved the prediction from persisted history. No intervention outcome was recorded. This monitoring check does not close the joint F02-B wire contract or F07-B acceptance.
