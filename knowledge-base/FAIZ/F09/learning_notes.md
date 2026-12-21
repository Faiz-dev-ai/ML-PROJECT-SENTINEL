# F09 learning notes and interview prompts

**Why separate live state from archived state?** Live state represents the newest full F08 frame. Archive data has its own query key and may describe a different run and generation. Keeping it separate prevents pagination from overwriting the operating console.

**What happens when the simulation resets while an inference request is in flight?** The backend can preserve a late outcome in its original generation. The console filters current charts and events by generation and uses the record's identity in History.

**Why validate both time and sequence?** Sequence describes delivery on one socket. Simulation time describes physical progression within a generation. A new socket starts at sequence 1, and reset can legitimately return simulation time to zero.

**Why keep the previous view after disconnect?** It gives context about the last confirmed state while the banner labels it stale and disables live controls. A new snapshot restores current state.

**How do you recover without duplicating persisted events?** Fetch after the durable cursor, validate the page and merge by ID. The same record can arrive over both REST and WebSocket without appearing twice.

**How do you prevent misleading charts?** Plot actual stored values and their simulation timestamps. Keep series units compatible and leave gaps between observations. Use null explicitly for missing live values.

**Why wait for a server acknowledgment?** A control can fail due to a lifecycle conflict, another client or validation. The UI keeps the old live state until the backend publishes an authoritative update.

**What is the distinction between class, anomaly, and intervention?** Classification estimates a class under the model's training context. The anomaly score measures unusual inputs. An intervention passes a separate backend authorization path with a recorded result.

**Why use a native dialog?** It creates modal focus containment, keeps the underlying content inert, and supports Escape. The least disruptive action receives initial focus and closing returns focus to the trigger.

**How can an F10 scene scale without re-rendering the console per animation frame?** Keep visual interpolation inside the renderer and subscribe to stable machine and generation selectors. The frame loop generates presentation state while F08 owns operational snapshots.
