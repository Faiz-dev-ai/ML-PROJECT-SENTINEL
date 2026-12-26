# F07-B independent backend infrastructure

Faiz approved the internal infrastructure after engineering closeout. The [F02-B V2 specification](../../../contracts/drafts/f02b-v2.md) remains provisional and awaits joint approval. Actual F07-B integration remains pending. The shipped application uses the existing V1 client, request schemas, mode gates and proposal ledger. The durable execution path is an internal seam for isolated verification and later joint integration. There is no V2 route or background receipt sender in the application.

## Snapshot and command boundary

`SimulationService.inference_snapshot()` holds the simulation lock while it validates sample eligibility, generation, revision and simulation time and derives `OperationalContext` from the same cached sample. It captures requested load, commanded RPM and lifecycle. An explicitly selected controller session adds the last transport-acknowledged receipt identity for that session and machine. The six classifier features and V1 serialization retain their previous shape. Playback owns scheduling and epoch freshness. A coherent machine sample carries no authority to act after the playback epoch changes.

`DurableExecution.process()` requires a file-backed history store, an active session, a correlated snapshot, operator configuration permitting autonomy and a caller predicate covering prediction, mode and deadline authorization. It reuses Faiz's execution gates for warning, load reduction and controlled shutdown. It observes applied state under the simulation lock. A committed shutdown has zero commanded RPM and lifecycle `STOPPING`, with possibly positive actual RPM. Stale samples, a changed receipt reference and denied authorization produce no mechanical effect.

The ledger permits one controller session per generation. Retirement fences new submissions. Reset starts a fresh generation with its own session and receipt reference. A command key is controller session, machine and command ID. The intent binds the original correlation and normalized proposal. An identical replay in the active session returns the original result. A conflict or unresolved intent fails closed. A machine with an unacknowledged mechanical receipt cannot execute a subsequent mechanical proposal. Other machines reconcile independently.

## Transaction and crash recovery

History DB version 2 adds `controller_sessions` and `command_receipts` on the existing SQLite connection. Migration from v1 preserves the old rows. Take a DB backup before testing a downgrade because the earlier reader rejects the new version. The receipt ledger is separate from experiment persistence. The simulator and history remain single-process. A history database does not restore a plant checkpoint.

| Boundary | Guarantee |
|---|---|
| Intent write unavailable | The attempt has no mechanical effect. The intent and its receipt ID must first commit in a standalone transaction. |
| Recoverable failure during execution or receipt persistence | `recording_transaction()` rolls back SQLite writes and restores the simulator, sampled cache and revision under the mutation lock. The committed intent remains unresolved and blocks replay. |
| Process exits before receipt commit | The in-memory state disappears and SQLite rolls back the open transaction. The durable intent indicates that execution may have been attempted. Startup retires the old session. No terminal receipt is fabricated. |
| Process exits after receipt commit | The terminal receipt remains evidence for the original generation. Startup creates a fresh generation. Recovery never re-executes the original command to recreate the recorded state. |
| Reset storage fails | The generation and controller session remain current. Session retirement and new generation registration share the reset transaction. |

These guarantees apply to the current simulator and local SQLite. They do not establish crash-atomic control over an independent plant or exactly-once execution across process loss. A real restart must reconcile outcomes and unresolved intents before granting further command authority.

## Delivery and retention

`ReceiptOutbox.deliver_one()` claims one due receipt, releases the SQLite transaction and sends the stored immutable bytes through an injected transport. A matching `accepted` or `duplicate` acknowledgement commits separately. An expired lease enables a retry. Its token prevents an obsolete completion from overwriting a later claim. The default lease is 30 wall-clock seconds. Transient failures retry after 1, 2, 4 and 8 seconds, up to five attempts including the first. A conflicting receipt reply ends retries and preserves evidence. Exhausted receipts also remain for review.

Claims preserve receipt order per machine and session. One blocked machine does not prevent other machines from delivery. Pending retired receipts are held by default. Explicit historical mode can retry them under their original identity. An acknowledgement already in flight can close its old receipt after reset without updating the new generation's context. The ML receiver must durably enforce equivalent retirement and deduplication before real delivery is enabled.

Attempts, leases and acknowledgement timestamps survive restart. Production transport timeouts must be bounded and coordinated with the lease. A lost reply can cause the same bytes to arrive again. Retention clears only older acknowledged payloads from retired sessions in bounded batches, preserving identity, intent and acknowledgement metadata. Pending, failed and unresolved evidence is retained. Reservations are capped per session by `command_limit`. There is no automatic global compaction of retired identity records or automatic redrive after exhaustion.

## Scheduler findings and F11-C handoff

The scheduler allows one inference batch at a time. It rotates the first eligible machine and invalidates remaining candidates after a shared revision changes. The targeted test verifies rotation after candidate invalidation and rejects a batch after pause changes the epoch. Existing regressions cover slow service and reset during in-flight inference. Cadence stays at one simulated second by default, the batch window is 0.75 wall-clock seconds and HTTP timeout is 2 seconds. The timeout can outlast the acceptance window and later opportunities can be skipped. Rotation does not guarantee accepted predictions during sustained slowness. No scheduler algorithm changed. Verify fairness and contention with the real prediction and receipt traffic at the intended population. Keep receipt I/O outside the prediction batch and mutation lock.

F11-C remains locked. `backend/experiments/plans.py` keeps both weighted arms gated and already separates plant pairing identity from model/controller identity. Once F07-B is verified, pin model and policy digests per plan. Use `open_trial()` for isolated plant construction and a fresh controller session with a file-backed trial receipt ledger. Use `_run_trial()` and `_sampling_opportunities()` for deterministic candidate order and revalidation after each mutation. Record proposals, receipts, domain violations, abstentions, skipped inference and plant outcomes in the experiment ledger. Keep failure labels private to evaluation. Real paired trials require verified closed-loop behavior and a seed set chosen before execution.

## Verification and dependencies

The full backend and simulation suite passed **550 tests**, including 23 added cases, with no failures or skips. The existing Starlette/AnyIO deprecation warning remains. Disposable databases and labeled fixtures cover conflicting and duplicate submissions, lost acknowledgements, byte-identical retries, delayed delivery through reset, restart leases, retired sessions and storage failure before and after mutation. A subprocess test exits after observing the candidate mutation but before receipt persistence. Restart sees a fenced unresolved intent. The V1 regressions pass and the application has no V2 routes. No frontend paths changed and no real ML or weighted trials ran in this work.

Haridhar still needs authenticated session lifecycle, durable receipt acceptance, duplicate conflict detection, shutdown proof, bounded controller state and restart reconciliation. A trusted weighted release or a resolved rebuild/replay discrepancy and immutable serving identity are also required. The [joint review questions](../../../contracts/drafts/f02b-v2.md#questions-for-joint-review) cover the remaining decisions.
