# F09 implementation and handoff

## Architecture

The standalone `frontend/` application uses React, strict TypeScript, Vite and hash routes. The entry starts one native WebSocket client. Lazy route modules render the dashboard. The typed REST client validates server responses and command bodies with Zod. The live store publishes selected slices through `useSyncExternalStore`. TanStack Query handles cancelable, cursor-based archive queries. The database and current machine state remain backend concerns.

| Area | Responsibility |
|---|---|
| `src/api/` | Runtime contracts, environment origin, request deadlines and structured errors |
| `src/live/` | Connection lifecycle, authoritative snapshots, record recovery and command submission guard |
| `src/features/` | Overview, machine inspection, intelligence monitoring, simulation controls and history |
| `src/ui/` | Shell, tokens, charts, formatters, accessibility and reusable controls |
| `e2e/` | Browser workflows against an isolated backend and an opt-in real-model check |

Hash routing supports direct links using a static Vite build. The neutral CSS palette uses `#101114` for the workspace, `#15171B` for the rail, `#1C1F24` for panels, and `#252930` for raised controls. Mint `#A4E5BD` identifies the brand, primary actions and positive states. Amber, red and blue identify warnings, failures and maintenance. Status labels accompany the colors. Locally hosted Manrope and IBM Plex Mono distinguish headings from readouts. Native controls and dialogs preserve keyboard interaction. SVG scatter plots use blue circles and amber squares to distinguish series by shape and color. The chart provides pointer labels, keyboard sample inspection, and a readout strip, and leaves gaps between observations.

## Backend behavior

Read the live OpenAPI schemas and the [F08 stream reference](../F08/frontend.md) alongside the frontend contract decoders. The console uses scheduler and simulation controls, machine start/stop and control changes, fault scheduling, maintenance, manual inference, and the four persistent history categories. The backend validates simulation-specific conditions and displays its rejection messages through the console.

The frontend sends no mode changes. Inference controls require monitoring mode with autonomous permission disabled. Unavailable ML leaves measurements and controls usable. Prediction panels identify model version, validity, source, age, compatibility warnings, class, anomaly output and ranked original features. The AI4I score describes a synthetic classification task. Command summaries display separately from recorded outcomes and applied state.

An operation is serialized within one tab while awaiting a backend response. The console waits for acknowledgment and takes displayed live state only from the stream. Feedback belongs to its observed generation and an external reset dismisses the previous reset confirmation. Timeouts warn the operator to verify state before retrying. The backend has no generation precondition for controls. The audit reproduced a delayed control reaching the next generation after another client reset the simulation. See the [refinement audit](refinement-audit.md) for the proposed server guard.

## Stream and history

Each frame contains full state. The first frame on a socket must be snapshot sequence 1. Later frames must advance sequence exactly once with nondecreasing history cursor. A clock reset is valid with a new generation. An unsupported schema halts retries until the operator requests reconnection. Invalid sequences cause resubscription. Disconnects mark retained data stale, disable commands and retry with exponential backoff capped at 8 seconds.

On a new run the client clears its connection records and reads a recent bounded cursor window. On reconnect or resync it fetches missed durable rows after the last cursor, merges by ID, and checks run identity before accepting recovered data. There is one recoverer with four pages per record category and a coalesced follow-up. Each live category retains 400 records. An incomplete range survives newer frames and can be retried without opening another socket. Older records remain available in History. Old-generation audit records stay out of current charts and event lists. Reset preserves persisted rows.

History has independent run, generation, machine and inclusive simulation time filters. Queries request 100-row pages with exclusive `next_after` and deduplicate by durable ID. Up to five pages are held per query, with a restart action for record tables. Charts plot one machine at a time. The shell shows connection state and local snapshot receipt time separately. F08 sends no periodic application frame during idle periods, so the UI cannot use silence to distinguish a pause from stalled snapshot delivery. The backend does not publish its configured step maximum. The UI accepts the global bounds and displays a rejection for a narrower server setting. Initial F05 stored samples can carry numeric zero even when the live F08 machine snapshot has null torque or power.

## F10 boundary

Keep the shell and routes. Mount the future scene in Factory and subscribe to stable live machine identity, lifecycle, actual RPM and generation. Reset visual interpolation on generation changes. Rendering can transform pose as a visual concern while readouts continue to show authoritative measured values. Existing REST controls remain the only route to simulation changes. Factory and Experiments currently provide roadmap destinations. F02-B and F07-B remain pending joint approval.

F10 is ready for separate authorization. F11 comparative experiments and shared control require the server-side generation precondition. F12 reliability validation requires an application-level WebSocket heartbeat. Both remain open in the [F09 refinement audit](refinement-audit.md).
